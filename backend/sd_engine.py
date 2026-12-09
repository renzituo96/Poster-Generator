"""Stable Diffusion 1.5 + LoRA inference engine optimized for 8 GB GPU."""

from __future__ import annotations

import base64
import io
import logging
import threading
import time
from pathlib import Path
from typing import Any, Callable

from PIL import Image, ImageDraw

from backend.config import LORA_SEARCH_DIRS, MOCK_ENGINE, SD_MODEL_DIR
from backend.schemas import LoraInfo

logger = logging.getLogger("poster")

ProgressCallback = Callable[[int, str, int, int], None]


class SdEngine:
    """Singleton wrapper around SD1.5 pipeline with DPM++ 2M Karras and dynamic LoRA."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._pipe = None
        self._img2img_pipe = None
        self._device = "cpu"
        self._loaded = False
        self._loaded_lora: str | None = None
        self._mock = MOCK_ENGINE

    @property
    def is_loaded(self) -> bool:
        return self._loaded

    @property
    def device(self) -> str:
        return self._device

    def list_loras(self) -> list[LoraInfo]:
        """Discover available LoRA weights across configured search directories."""
        found: list[LoraInfo] = []
        seen: set[str] = set()
        for root in LORA_SEARCH_DIRS:
            if not root.exists():
                continue
            for item in sorted(root.iterdir()):
                if item.is_dir():
                    weight_file = item / "pytorch_lora_weights.safetensors"
                    if weight_file.exists() and item.name not in seen:
                        seen.add(item.name)
                        found.append(
                            LoraInfo(
                                name=item.name,
                                path=str(weight_file),
                                description=f"Diffusers LoRA ({item.name})",
                            )
                        )
                elif item.is_file() and item.suffix == ".safetensors":
                    stem = item.stem
                    if stem not in seen:
                        seen.add(stem)
                        found.append(
                            LoraInfo(
                                name=stem,
                                path=str(item),
                                description=f"Safetensors LoRA ({item.name})",
                            )
                        )
        return found

    def load(self) -> None:
        """Load SD1.5 base model once at startup and keep resident in GPU memory."""
        with self._lock:
            if self._loaded:
                return
            if self._mock:
                self._device = "mock"
                self._loaded = True
                logger.info("MOCK_ENGINE=1 active; skipping SD1.5 weight load.")
                return

            import torch
            from diffusers import (
                DPMSolverMultistepScheduler,
                StableDiffusionImg2ImgPipeline,
                StableDiffusionPipeline,
            )

            self._device = "cuda" if torch.cuda.is_available() else "cpu"
            dtype = torch.float16 if self._device == "cuda" else torch.float32
            logger.info("Loading SD1.5 from %s on %s (%s)", SD_MODEL_DIR, self._device, dtype)

            pipe = StableDiffusionPipeline.from_pretrained(
                str(SD_MODEL_DIR),
                torch_dtype=dtype,
                safety_checker=None,
                feature_extractor=None,
                requires_safety_checker=False,
            )
            pipe.scheduler = DPMSolverMultistepScheduler.from_config(
                pipe.scheduler.config,
                use_karras_sigmas=True,
            )
            pipe = pipe.to(self._device)
            pipe.set_progress_bar_config(disable=True)
            if hasattr(pipe, "enable_attention_slicing"):
                pipe.enable_attention_slicing()
            if hasattr(pipe, "enable_vae_slicing"):
                pipe.enable_vae_slicing()

            self._pipe = pipe
            self._img2img_pipe = StableDiffusionImg2ImgPipeline(**pipe.components)
            self._img2img_pipe.set_progress_bar_config(disable=True)
            self._loaded = True
            logger.info("SD1.5 pipeline loaded successfully.")

    def _apply_lora(self, lora_name: str | None, lora_scale: float) -> float:
        """Load or unload LoRA adapter safely before inference."""
        if self._pipe is None:
            return 0.0

        want_name = (lora_name or "").strip()
        if not want_name or want_name.lower() in ("none", "不使用") or lora_scale <= 0.0:
            if self._loaded_lora is not None:
                try:
                    self._pipe.unload_lora_weights()
                except Exception as exc:
                    logger.warning("Failed to unload LoRA %s: %s", self._loaded_lora, exc)
                self._loaded_lora = None
            return 0.0

        available = {item.name: Path(item.path) for item in self.list_loras()}
        target_path = available.get(want_name)
        if target_path is None:
            logger.warning("Requested LoRA '%s' not found; falling back to base model.", want_name)
            return 0.0

        if self._loaded_lora != want_name:
            if self._loaded_lora is not None:
                try:
                    self._pipe.unload_lora_weights()
                except Exception:
                    pass
                self._loaded_lora = None
            try:
                if target_path.name == "pytorch_lora_weights.safetensors":
                    self._pipe.load_lora_weights(
                        str(target_path.parent),
                        weight_name="pytorch_lora_weights.safetensors",
                    )
                else:
                    self._pipe.load_lora_weights(str(target_path.parent), weight_name=target_path.name)
                self._loaded_lora = want_name
            except Exception as exc:
                logger.warning("Failed to load LoRA %s: %s; using base model.", want_name, exc)
                self._loaded_lora = None
                return 0.0

        try:
            self._pipe.set_adapters(["default_0"], adapter_weights=[float(lora_scale)])
        except Exception:
            pass
        return float(lora_scale)

    def generate(
        self,
        *,
        task_id: str,
        task_type: str,
        params: dict[str, Any],
        out_dir: Path,
        progress_cb: ProgressCallback | None = None,
    ) -> tuple[list[str], list[int]]:
        """Execute txt2img or img2img sequentially across `num_images` seeds."""
        if not self._loaded:
            self.load()

        out_dir.mkdir(parents=True, exist_ok=True)
        num_images = int(params.get("num_images", 4))
        steps = int(params.get("steps", 24))
        base_seed = int(params.get("seed") or 42)
        seeds = [base_seed + idx for idx in range(num_images)]
        total_steps = max(1, num_images * steps)

        if self._mock:
            return self._generate_mock(
                task_id=task_id,
                seeds=seeds,
                width=int(params.get("width", 512)),
                height=int(params.get("height", 768)),
                total_steps=total_steps,
                out_dir=out_dir,
                progress_cb=progress_cb,
            )

        import torch

        with self._lock:
            assert self._pipe is not None and self._img2img_pipe is not None
            effective_lora = self._apply_lora(params.get("lora_name"), float(params.get("lora_scale", 0.7)))
            cross_kwargs = {"scale": effective_lora} if (self._loaded_lora and effective_lora > 0) else None

            init_img = None
            if task_type == "img2img":
                b64 = params["init_image_base64"].split(",")[-1]
                raw_bytes = base64.b64decode(b64)
                init_img = Image.open(io.BytesIO(raw_bytes)).convert("RGB").resize(
                    (int(params["width"]), int(params["height"])),
                    Image.Resampling.LANCZOS,
                )

            last_bucket = -1
            saved_paths: list[str] = []

            for img_idx, seed in enumerate(seeds):
                generator = torch.Generator(device=self._device).manual_seed(seed)

                def on_step_end(_pipe: Any, step_idx: int, _timestep: Any, callback_kwargs: dict[str, Any]) -> dict[str, Any]:
                    nonlocal last_bucket
                    done_steps = img_idx * steps + (step_idx + 1)
                    pct = min(90, int((done_steps / total_steps) * 90))
                    bucket = (pct // 10) * 10
                    if bucket > last_bucket and bucket >= 10:
                        last_bucket = bucket
                        if progress_cb:
                            progress_cb(bucket, "sampling", done_steps, total_steps)
                    return callback_kwargs

                common_kwargs: dict[str, Any] = {
                    "prompt": params["prompt"],
                    "negative_prompt": params.get("negative", ""),
                    "num_inference_steps": steps,
                    "guidance_scale": float(params.get("cfg", 7.0)),
                    "generator": generator,
                    "callback_on_step_end": on_step_end,
                }
                if cross_kwargs is not None:
                    common_kwargs["cross_attention_kwargs"] = cross_kwargs

                with torch.inference_mode():
                    if task_type == "img2img" and init_img is not None:
                        result = self._img2img_pipe(
                            image=init_img,
                            strength=float(params.get("strength", 0.65)),
                            **common_kwargs,
                        )
                    else:
                        result = self._pipe(
                            width=int(params.get("width", 512)),
                            height=int(params.get("height", 768)),
                            **common_kwargs,
                        )

                if progress_cb and img_idx == len(seeds) - 1:
                    progress_cb(94, "decoding", total_steps, total_steps)

                filename = f"{task_id}_s{seed}.png"
                dest = out_dir / filename
                result.images[0].save(dest, format="PNG")
                saved_paths.append(f"/outputs/candidates/{filename}")

            if self._device == "cuda":
                torch.cuda.empty_cache()

            return saved_paths, seeds

    def _generate_mock(
        self,
        *,
        task_id: str,
        seeds: list[int],
        width: int,
        height: int,
        total_steps: int,
        out_dir: Path,
        progress_cb: ProgressCallback | None,
    ) -> tuple[list[str], list[int]]:
        """Lightweight test fallback only used when MOCK_ENGINE=1."""
        for bucket in range(10, 100, 10):
            time.sleep(0.05)
            if progress_cb:
                progress_cb(bucket, "sampling", int(total_steps * bucket / 100), total_steps)
        if progress_cb:
            progress_cb(94, "decoding", total_steps, total_steps)

        urls: list[str] = []
        for idx, seed in enumerate(seeds):
            img = Image.new("RGB", (width, height), (42 + idx * 18, 128, 134))
            draw = ImageDraw.Draw(img)
            draw.rectangle([width // 4, height // 3, width * 3 // 4, height * 2 // 3], fill=(245, 244, 240))
            filename = f"{task_id}_s{seed}.png"
            img.save(out_dir / filename, format="PNG")
            urls.append(f"/outputs/candidates/{filename}")
        return urls, seeds

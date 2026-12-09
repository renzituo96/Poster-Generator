"""Generate real SD1.5 template covers and 4 campus coffee candidate images via the live backend API."""

from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

import httpx

BASE_URL = "http://127.0.0.1:8000"
ROOT_DIR = Path(__file__).resolve().parent.parent
TEMPLATES_JSON = ROOT_DIR / "frontend" / "src" / "data" / "templates.json"
TEMPLATES_OUT = ROOT_DIR / "outputs" / "templates"
CANDIDATES_OUT = ROOT_DIR / "outputs" / "candidates"


def wait_for_health(client: httpx.Client, timeout_s: int = 120) -> dict:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            resp = client.get(f"{BASE_URL}/api/health", timeout=3.0)
            if resp.status_code == 200:
                data = resp.json()
                if data.get("model_loaded"):
                    return data
        except Exception:
            pass
        time.sleep(2.0)
    raise RuntimeError("Backend did not become healthy in time.")


def submit_and_wait(client: httpx.Client, payload: dict) -> dict:
    resp = client.post(f"{BASE_URL}/api/txt2img", json=payload, timeout=15.0)
    resp.raise_for_status()
    task_id = resp.json()["task_id"]
    while True:
        poll = client.get(f"{BASE_URL}/api/tasks/{task_id}", timeout=10.0)
        poll.raise_for_status()
        data = poll.json()
        if data["status"] in ("succeeded", "failed"):
            if data["status"] == "failed":
                raise RuntimeError(f"Task {task_id} failed: {data.get('error')}")
            return data
        time.sleep(1.0)


def main() -> int:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--indices", type=int, nargs="*", default=None, help="0-based template indices to regenerate")
    args = ap.parse_args()
    selected = set(args.indices) if args.indices else None

    TEMPLATES_OUT.mkdir(parents=True, exist_ok=True)
    CANDIDATES_OUT.mkdir(parents=True, exist_ok=True)
    templates = json.loads(TEMPLATES_JSON.read_text(encoding="utf-8"))

    with httpx.Client() as client:
        health = wait_for_health(client)
        print("Backend healthy:", json.dumps(health, ensure_ascii=False))

        # 1. Generate 4 candidate images for Campus Coffee
        if selected is None or 0 in selected:
            coffee = templates[0]
            for old_f in CANDIDATES_OUT.glob("cand_seed*.png"):
                old_f.unlink()
            print(f"Generating 4 candidates for {coffee['name']} (seed {coffee['seed']}..{coffee['seed']+3})...")
            task = submit_and_wait(
                client,
                {
                    "prompt": coffee["prompt"],
                    "negative": coffee["negative"],
                    "steps": coffee["steps"],
                    "cfg": coffee["cfg"],
                    "width": coffee["width"],
                    "height": coffee["height"],
                    "seed": coffee["seed"],
                    "num_images": 4,
                    "template_id": coffee["id"],
                    "lora_name": coffee.get("lora_name") or None,
                    "lora_scale": coffee.get("lora_scale", 0.0),
                },
            )
            print(f"Campus coffee task {task['task_id']} succeeded in {task['duration_ms']} ms")
            for idx, rel_url in enumerate(task["image_urls"]):
                seed = task["seeds"][idx]
                src = ROOT_DIR / rel_url.lstrip("/")
                cand_dst = CANDIDATES_OUT / f"cand_seed{seed}.png"
                shutil.copy2(src, cand_dst)
                if idx == 0:
                    shutil.copy2(src, TEMPLATES_OUT / "tpl_01.png")

        # 2. Generate cover images for templates 2..8
        for idx, tpl in enumerate(templates[1:], start=2):
            if selected is not None and (idx - 1) not in selected:
                continue
            cover_name = f"tpl_{idx:02d}.png"
            print(f"Generating {cover_name} for {tpl['name']}...")
            t_res = submit_and_wait(
                client,
                {
                    "prompt": tpl["prompt"],
                    "negative": tpl["negative"],
                    "steps": tpl["steps"],
                    "cfg": tpl["cfg"],
                    "width": tpl["width"],
                    "height": tpl["height"],
                    "seed": tpl["seed"],
                    "num_images": 1,
                    "template_id": tpl["id"],
                    "lora_name": tpl.get("lora_name") or None,
                    "lora_scale": tpl.get("lora_scale", 0.0),
                },
            )
            src = ROOT_DIR / t_res["image_urls"][0].lstrip("/")
            shutil.copy2(src, TEMPLATES_OUT / cover_name)
            print(f"  -> saved {cover_name} ({t_res['duration_ms']} ms)")

    print("All selected assets generated successfully.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

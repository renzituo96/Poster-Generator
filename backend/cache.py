"""Result cache using Redis with automatic in-memory LRU fallback."""

from __future__ import annotations

import hashlib
import json
import threading
from collections import OrderedDict
from typing import Any

from backend.config import REDIS_URL


class PosterCache:
    """Deterministic parameter-hashed result cache (Redis + in-memory fallback)."""

    def __init__(self, redis_url: str = REDIS_URL, max_memory_items: int = 256) -> None:
        self._redis = None
        self._backend_name = "memory-fallback"
        self._mem: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self._max_items = max_memory_items
        self._lock = threading.Lock()

        try:
            import redis

            client = redis.Redis.from_url(
                redis_url,
                decode_responses=True,
                socket_connect_timeout=0.4,
                socket_timeout=0.4,
            )
            client.ping()
            self._redis = client
            self._backend_name = "redis"
        except Exception:
            self._redis = None

    @property
    def backend_name(self) -> str:
        return self._backend_name

    @staticmethod
    def build_key(task_type: str, params: dict[str, Any]) -> str:
        """Hash every parameter that affects generated images; exclude non-deterministic nulls."""
        normalized = {
            "task_type": task_type,
            "prompt": params.get("prompt", ""),
            "negative": params.get("negative", ""),
            "steps": params.get("steps"),
            "cfg": round(float(params.get("cfg", 7.0)), 3),
            "width": params.get("width"),
            "height": params.get("height"),
            "seed": params.get("seed"),
            "num_images": params.get("num_images", 4),
            "lora_name": params.get("lora_name") or "",
            "lora_scale": round(float(params.get("lora_scale", 0.0)), 3),
            "strength": round(float(params.get("strength", 0.65)), 3)
            if task_type == "img2img"
            else None,
            "init_hash": hashlib.sha256(
                str(params.get("init_image_base64", "")).encode("utf-8")
            ).hexdigest()[:16]
            if task_type == "img2img"
            else None,
        }
        raw = json.dumps(normalized, sort_keys=True, ensure_ascii=False)
        return "poster:cache:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def get(self, key: str) -> dict[str, Any] | None:
        if self._redis is not None:
            try:
                raw = self._redis.get(key)
                return json.loads(raw) if raw else None
            except Exception:
                pass
        with self._lock:
            val = self._mem.get(key)
            if val is not None:
                self._mem.move_to_end(key)
            return val

    def set(self, key: str, value: dict[str, Any], ttl_sec: int = 3600) -> None:
        """Store succeeded generation result; never cache failed/in-progress items."""
        if self._redis is not None:
            try:
                self._redis.setex(key, ttl_sec, json.dumps(value, ensure_ascii=False))
                return
            except Exception:
                pass
        with self._lock:
            self._mem[key] = value
            self._mem.move_to_end(key)
            while len(self._mem) > self._max_items:
                self._mem.popitem(last=False)

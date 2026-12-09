"""Concurrency benchmark (1 / 2 / 4 / 8) and queue-overflow (409) test against live FastAPI backend."""

from __future__ import annotations

import asyncio
import json
import math
import time
from pathlib import Path

import httpx

BASE_URL = "http://127.0.0.1:8000"
OUT_PATH = Path(__file__).resolve().parent.parent / "outputs" / "benchmark_results.json"


def percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = int(math.ceil((pct / 100.0) * len(sorted_vals))) - 1
    idx = max(0, min(len(sorted_vals) - 1, idx))
    return float(sorted_vals[idx])


async def run_one_request(client: httpx.AsyncClient, seed: int) -> tuple[bool, int, float]:
    t0 = time.perf_counter()
    resp = await client.post(
        f"{BASE_URL}/api/txt2img",
        json={
            "prompt": "minimal ceramic coffee cup on wooden desk, clean studio lighting, sharp focus",
            "negative": "lowres, blurry, text, watermark",
            "steps": 16,
            "cfg": 7.0,
            "width": 512,
            "height": 768,
            "seed": seed,
            "num_images": 1,
        },
        timeout=15.0,
    )
    if resp.status_code != 202:
        return False, resp.status_code, time.perf_counter() - t0

    task_id = resp.json()["task_id"]
    while True:
        poll = await client.get(f"{BASE_URL}/api/tasks/{task_id}", timeout=10.0)
        data = poll.json()
        if data["status"] == "succeeded":
            return True, 200, time.perf_counter() - t0
        if data["status"] == "failed":
            return False, 500, time.perf_counter() - t0
        await asyncio.sleep(0.4)


async def run_concurrency_level(concurrency: int, total_reqs: int, seed_base: int) -> dict:
    sem = asyncio.Semaphore(concurrency)
    limits = httpx.Limits(max_keepalive_connections=0)
    async with httpx.AsyncClient(limits=limits) as client:
        async def worker(idx: int):
            async with sem:
                return await run_one_request(client, seed_base + idx)

        wall_start = time.perf_counter()
        results = await asyncio.gather(*(worker(i) for i in range(total_reqs)))
        wall_s = time.perf_counter() - wall_start

    ok_latencies = sorted(lat for ok, _code, lat in results if ok)
    err_count = sum(1 for ok, _code, _lat in results if not ok)
    err_rate = round((err_count / len(results)) * 100.0, 2)
    throughput_per_min = round((len(ok_latencies) / wall_s) * 60.0, 2) if wall_s > 0 else 0.0

    return {
        "concurrency": concurrency,
        "requests": total_reqs,
        "succeeded": len(ok_latencies),
        "failed_or_409": err_count,
        "error_rate_pct": err_rate,
        "wall_time_s": round(wall_s, 2),
        "throughput_per_min": throughput_per_min,
        "p50_s": round(percentile(ok_latencies, 50), 2),
        "p95_s": round(percentile(ok_latencies, 95), 2),
    }


async def test_queue_overflow(seed_base: int) -> dict:
    """Burst 12 concurrent requests at once to verify maxsize=8 returns 409 gracefully."""
    limits = httpx.Limits(max_keepalive_connections=0)
    async with httpx.AsyncClient(limits=limits) as client:
        coros = [
            client.post(
                f"{BASE_URL}/api/txt2img",
                json={
                    "prompt": "campus poster queue test coffee mug on desk",
                    "steps": 16,
                    "cfg": 7.0,
                    "width": 512,
                    "height": 768,
                    "seed": seed_base + i,
                    "num_images": 1,
                },
                timeout=15.0,
            )
            for i in range(12)
        ]
        responses = await asyncio.gather(*coros)
        codes = [r.status_code for r in responses]
        accepted_ids = [r.json()["task_id"] for r in responses if r.status_code == 202]

        # Wait for accepted tasks to drain cleanly so backend returns to idle
        while accepted_ids:
            remaining = []
            for tid in accepted_ids:
                st = (await client.get(f"{BASE_URL}/api/tasks/{tid}", timeout=10.0)).json()["status"]
                if st not in ("succeeded", "failed"):
                    remaining.append(tid)
            accepted_ids = remaining
            if remaining:
                await asyncio.sleep(0.6)

    return {
        "burst_requests": 12,
        "accepted_202": codes.count(202),
        "rejected_409": codes.count(409),
    }


async def main_async() -> None:
    run_offset = (int(time.time()) % 100000) * 100
    levels = [
        (1, 3, run_offset + 100),
        (2, 4, run_offset + 200),
        (4, 6, run_offset + 400),
        (8, 8, run_offset + 800),
    ]
    rows = []
    for conc, total, seed_base in levels:
        print(f"Running cold-inference concurrency={conc} ({total} requests)...")
        row = await run_concurrency_level(conc, total, seed_base)
        print(" ", row)
        rows.append(row)

    print("Running cache-hit verification (concurrency=4, repeated seeds)...")
    cache_row = await run_concurrency_level(4, 6, run_offset + 400)
    print(" ", cache_row)

    print("Running queue overflow test (12 simultaneous burst)...")
    overflow = await test_queue_overflow(run_offset + 900)
    print(" ", overflow)

    async with httpx.AsyncClient() as client:
        mon = (await client.get(f"{BASE_URL}/api/monitor/summary", timeout=5.0)).json()

    payload = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "gpu": mon.get("gpu", {}),
        "levels": rows,
        "cache_hit_bench": cache_row,
        "overflow_test": overflow,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Benchmark saved to {OUT_PATH}")


if __name__ == "__main__":
    asyncio.run(main_async())

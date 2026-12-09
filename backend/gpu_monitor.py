"""GPU telemetry reader using official NVIDIA NVML Python bindings (pynvml)."""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger("poster")


class GpuMonitor:
    """Reads GPU utilization, memory, and temperature via pynvml without spawning nvidia-smi."""

    def __init__(self, device_index: int = 0) -> None:
        self._available = False
        self._handle = None
        self._name = "Unknown GPU"
        self._pynvml = None
        try:
            import pynvml

            pynvml.nvmlInit()
            handle = pynvml.nvmlDeviceGetHandleByIndex(device_index)
            name = pynvml.nvmlDeviceGetName(handle)
            if isinstance(name, bytes):
                name = name.decode("utf-8", errors="replace")
            self._pynvml = pynvml
            self._handle = handle
            self._name = name
            self._available = True
        except Exception as exc:
            logger.warning("pynvml unavailable, GPU stats fallback active: %s", exc)

    @property
    def available(self) -> bool:
        return self._available

    @property
    def device_name(self) -> str:
        return self._name

    def snapshot(self) -> dict[str, Any]:
        """Collect real-time GPU metrics matching report specification."""
        if not self._available or self._handle is None or self._pynvml is None:
            return {
                "name": self._name,
                "gpu_util": 0,
                "mem_used_mb": 0,
                "mem_total_mb": 8151,
                "mem_percent": 0.0,
                "temp_c": 0,
                "available": False,
            }
        try:
            nv = self._pynvml
            u = nv.nvmlDeviceGetUtilizationRates(self._handle)
            m = nv.nvmlDeviceGetMemoryInfo(self._handle)
            t = nv.nvmlDeviceGetTemperature(self._handle, nv.NVML_TEMPERATURE_GPU)
            used_mb = int(m.used // (1024**2))
            total_mb = int(m.total // (1024**2))
            mem_pct = round((used_mb / total_mb) * 100.0, 1) if total_mb else 0.0
            return {
                "name": self._name,
                "gpu_util": int(u.gpu),
                "mem_used_mb": used_mb,
                "mem_total_mb": total_mb,
                "mem_percent": mem_pct,
                "temp_c": int(t),
                "available": True,
            }
        except Exception:
            return {
                "name": self._name,
                "gpu_util": 0,
                "mem_used_mb": 0,
                "mem_total_mb": 8151,
                "mem_percent": 0.0,
                "temp_c": 0,
                "available": False,
            }

    def shutdown(self) -> None:
        if self._available and self._pynvml is not None:
            try:
                self._pynvml.nvmlShutdown()
            except Exception:
                pass

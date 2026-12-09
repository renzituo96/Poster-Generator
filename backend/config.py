"""Central configuration and filesystem paths for the poster generation backend."""

from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = BASE_DIR / "backend"
OUTPUTS_DIR = BASE_DIR / "outputs"
CANDIDATES_DIR = OUTPUTS_DIR / "candidates"
TEMPLATES_DIR = OUTPUTS_DIR / "templates"
SCREENSHOTS_DIR = OUTPUTS_DIR / "screenshots"
LOGS_DIR = BASE_DIR / "logs"
DB_PATH = BACKEND_DIR / "tasks.db"

SD_MODEL_DIR = Path(os.environ.get("SD_MODEL_DIR", r"F:\webui\project\weights\sd15"))
LORA_SEARCH_DIRS = [
    Path(os.environ.get("LORA_DIR", r"F:\webui\project\lora")),
    Path(r"F:\webui\ComfyUI\models\loras"),
]

QUEUE_MAX_SIZE = int(os.environ.get("QUEUE_MAX_SIZE", "8"))
ZOMBIE_TIMEOUT_SEC = int(os.environ.get("ZOMBIE_TIMEOUT_SEC", "600"))
REDIS_URL = os.environ.get("REDIS_URL", "redis://127.0.0.1:6379/0")
MOCK_ENGINE = os.environ.get("MOCK_ENGINE", "0") == "1"


def ensure_directories() -> None:
    """Create required runtime directories if missing."""
    for directory in (
        OUTPUTS_DIR,
        CANDIDATES_DIR,
        TEMPLATES_DIR,
        SCREENSHOTS_DIR,
        LOGS_DIR,
        BACKEND_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)

"""Pydantic v2 request/response contracts and state machine enums."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

TaskStatus = Literal["queued", "running", "succeeded", "failed"]
TaskStage = Literal["queued", "sampling", "decoding", "succeeded", "failed"]


class Txt2ImgRequest(BaseModel):
    """Text-to-image poster illustration generation request."""

    prompt: str = Field(..., min_length=1, max_length=300)
    negative: str = Field(
        "lowres, blurry, worst quality, text, watermark, signature, extra limbs, bad anatomy, deformed",
        max_length=300,
    )
    steps: int = Field(24, ge=8, le=40)
    cfg: float = Field(7.0, ge=1.0, le=15.0)
    width: int = Field(512, ge=384, le=768)
    height: int = Field(768, ge=384, le=768)
    seed: int | None = Field(None, ge=0, le=2147483647)
    num_images: int = Field(4, ge=1, le=4)
    template_id: str | None = Field(None, max_length=64)
    lora_name: str | None = Field(None, max_length=64)
    lora_scale: float = Field(0.7, ge=0.0, le=1.5)

    @field_validator("width", "height")
    @classmethod
    def must_be_multiple_of_eight(cls, value: int) -> int:
        if value % 8 != 0:
            raise ValueError("width and height must be multiples of 8 for SD1.5 VAE")
        return value


class Img2ImgRequest(Txt2ImgRequest):
    """Image-to-image style transfer / refinement request."""

    init_image_base64: str = Field(..., min_length=16)
    strength: float = Field(0.65, ge=0.1, le=0.95)


class TaskSubmitResponse(BaseModel):
    """202 Accepted response when a task is validated and enqueued."""

    task_id: str
    status: TaskStatus
    queue_position: int = 0
    cached: bool = False
    message: str = "Task accepted"


class TaskResponse(BaseModel):
    """Full persisted task state returned by query endpoints."""

    task_id: str
    task_type: Literal["txt2img", "img2img"]
    status: TaskStatus
    stage: TaskStage
    progress: int = Field(0, ge=0, le=100)
    queue_position: int = 0
    params: dict[str, Any]
    image_urls: list[str] = Field(default_factory=list)
    seeds: list[int] = Field(default_factory=list)
    error: str | None = None
    created_at: float
    started_at: float | None = None
    finished_at: float | None = None
    duration_ms: float | None = None


class TaskListResponse(BaseModel):
    """Paginated task history listing."""

    items: list[TaskResponse]
    total: int


class LoraInfo(BaseModel):
    """Available LoRA adapter metadata."""

    name: str
    path: str
    description: str


class ErrorResponse(BaseModel):
    """Unified API error payload."""

    code: str
    message: str
    detail: Any | None = None

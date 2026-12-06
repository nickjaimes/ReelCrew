# reelcrew/core.py
from __future__ import annotations
import asyncio, json, uuid, time
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Protocol, Any


class ShotStatus(str, Enum):
    PENDING = "pending"
    STORYBOARDED = "storyboarded"
    KEYFRAMED = "keyframed"
    ANIMATED = "animated"
    APPROVED = "approved"
    FAILED = "failed"


@dataclass
class Shot:
    index: int
    description: str
    duration_s: float
    camera: str = ""
    dialogue: str = ""
    style_prompt: str = ""
    negative_prompt: str = ""
    seed: int | None = None
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    keyframe: str | None = None
    clip: str | None = None
    attempts: int = 0
    status: ShotStatus = ShotStatus.PENDING
    scores: dict[str, float] = field(default_factory=dict)
    revisions: list[str] = field(default_factory=list)


@dataclass
class Project:
    brief: str
    title: str = ""
    aspect: str = "16:9"
    target_duration_s: float = 60.0
    treatment: str = ""
    style_bible: str = ""
    style_prompt: str = ""
    negative_prompt: str = ""
    refs: list[str] = field(default_factory=list)
    shots: list[Shot] = field(default_factory=list)
    vo_path: str | None = None
    music_path: str | None = None
    timeline: list[dict] = field(default_factory=list)
    final_path: str | None = None
    exports: dict[str, str] = field(default_factory=dict)
    spend_usd: float = 0.0
    budget_usd: float = 50.0
    log: list[dict] = field(default_factory=list)

    def charge(self, usd: float, what: str) -> None:
        if self.spend_usd + usd > self.budget_usd:
            raise BudgetExceeded(f"{what}: ${usd:.2f} would exceed ${self.budget_usd:.2f}")
        self.spend_usd += usd

    def emit(self, agent: str, event: str, **kw: Any) -> None:
        self.log.append({"t": time.time(), "agent": agent, "event": event, **kw})


class BudgetExceeded(RuntimeError): ...


class Agent(Protocol):
    name: str
    async def run(self, p: Project, ctx: "Context") -> None: ...


@dataclass
class Context:
    """Shared services handed to every agent (tools, semaphore, critic)."""
    image: "ImageModel"
    video: "VideoModel"
    tts: "TTS"
    music: "MusicGen"
    renderer: "Renderer"
    critic: "Critic"
    sem: asyncio.Semaphore = field(default_factory=lambda: asyncio.Semaphore(4))

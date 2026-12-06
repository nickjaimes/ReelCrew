# reelcrew/agents/critic.py
import json
from dataclasses import dataclass
from reelcrew.critic_rubric import RUBRIC, GATES, PASS_THRESHOLD, NEAR_MISS_THRESHOLD, weighted_score, passes
from reelcrew.prompts.critic import CRITIC_SYSTEM, build_critic_prompt

@dataclass
class ShotVerdict:
    passed: bool
    scores: dict[str, int]
    weighted: float
    weaknesses: list[dict]
    revision_prompt: str | None
    retry_worthy: bool

class Critic:
    def __init__(self, vision_llm):
        self.v = vision_llm

    async def review_shot(self, shot, style_bible: str) -> ShotVerdict:
        raw = await self.v.json(
            system=CRITIC_SYSTEM,
            prompt=build_critic_prompt(
                shot_intent={
                    "description": shot.description,
                    "camera": shot.camera,
                    "dialogue": shot.dialogue,
                    "duration_s": shot.duration_s,
                },
                style_bible=style_bible,
            ),
            temperature=0.2,
        )
        scores = {d.key: int(raw["scores"][d.key]) for d in RUBRIC}
        w = weighted_score(scores)
        ok = passes(scores)
        rev = raw.get("revision_prompt")
        if rev and not isinstance(rev, str):
            rev = None
        if ok:
            rev = None
        near_miss = (not ok) and (w >= NEAR_MISS_THRESHOLD)
        return ShotVerdict(
            passed=ok, scores=scores, weighted=w,
            weaknesses=raw.get("weaknesses", []),
            revision_prompt=rev,
            retry_worthy=near_miss and rev is not None,
        )

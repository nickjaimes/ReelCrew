# reelcrew/critic.py
from dataclasses import dataclass

@dataclass
class ShotVerdict:
    passed: bool
    metrics: dict          # e.g. {"subject": 0.91, "style": 0.77, "motion": 0.6}
    revision: str | None   # a NEW compiled prompt, not just a complaint

class Critic:
    """Vision-LLM + CLIP-style scoring. Must return a patchable revision."""
    def __init__(self, vision_llm, style_ref_embedder):
        self.v, self.embed = vision_llm, style_ref_embedder

    async def review_shot(self, p, s) -> ShotVerdict:
        m = await self.v.score(
            clip=s.clip, intent=s.description, style=p.style_prompt,
            rubric={"subject_fidelity": 0.35, "style_match": 0.35, "motion_quality": 0.30})
        passed = m["total"] >= 0.75 and m["subject_fidelity"] >= 0.6
        revision = None
        if not passed and m["total"] >= 0.45:      # only revise near-misses
            revision = await self.v.rewrite_prompt(
                current=s.style_prompt, weaknesses=m["weaknesses"])
        return ShotVerdict(passed, m, revision)

    async def review_film(self, p) -> dict:
        return await self.v.score_film(clip=p.final_path, brief=p.brief)

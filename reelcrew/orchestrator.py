# reelcrew/orchestrator.py
import asyncio
from .core import Project, Context, Shot, ShotStatus, BudgetExceeded

MAX_SHOT_ATTEMPTS = 3
SHOT_COST_ESTIMATE = 0.60  # USD, tune per model

class Orchestrator:
    """The Producer. Runs phases in order; parallelizes shots."""

    def __init__(self, agents: dict, ctx: Context):
        self.a, self.ctx = agents, ctx

    async def run(self, p: Project) -> Project:
        # ---- 1. pre-production (sequential, cheap, human-reviewable) ----
        for key in ("director", "writer", "storyboarder", "art_director"):
            await self.a[key].run(p, self.ctx)
            p.emit(key, "done")

        if not p.shots:
            raise RuntimeError("Storyboarder produced no shots")
        _fit_duration(p)
        p.emit("producer", "shotlist_ready", n=len(p.shots),
               est_cost=len(p.shots) * SHOT_COST_ESTIMATE)

        # ---- 2. generation (parallel per shot) ----
        await asyncio.gather(*(self._produce_shot(p, s) for s in p.shots))

        # ---- 3. audio + edit ----
        await asyncio.gather(
            self.a["voice_actor"].run(p, self.ctx),
            self.a["composer"].run(p, self.ctx),
        )
        await self.a["editor"].run(p, self.ctx)

        # ---- 4. final QC, then publish ----
        verdict = await self.ctx.critic.review_film(p)
        p.emit("critic", "final_review", **verdict)
        if verdict["score"] < 0.6:
            p.emit("producer", "escalate", reason="final QC below threshold")
            return p  # hand back to human; do NOT silently re-render the film

        await self.a["publisher"].run(p, self.ctx)
        return p

    async def _produce_shot(self, p: Project, s: Shot) -> None:
        async with self.ctx.sem:
            for attempt in range(MAX_SHOT_ATTEMPTS):
                p.charge(SHOT_COST_ESTIMATE, f"shot {s.index}")
                s.attempts += 1
                try:
                    await self.a["dp"].compile(p, s)
                    s.keyframe = await self.ctx.image.still(
                        prompt=s.style_prompt, seed=s.seed, aspect=p.aspect)
                    s.status = ShotStatus.KEYFRAMED

                    s.clip = await self.ctx.video.animate(
                        image=s.keyframe, prompt=s.style_prompt,
                        negative=s.negative_prompt,
                        duration=s.duration_s, seed=s.seed)
                    s.status = ShotStatus.ANIMATED

                    score = await self.ctx.critic.review_shot(p, s)
                    s.scores = score.metrics
                    if score.passed:
                        s.status = ShotStatus.APPROVED
                        p.emit("generator", "shot_approved",
                               shot=s.index, attempts=s.attempts)
                        return

                    revision = score.revision
                    if not revision:
                        p.emit("critic", "unactionable_fail", shot=s.index)
                        break
                    s.revisions.append(revision)
                    s.style_prompt = revision  # compiled prompt is patched
                except BudgetExceeded:
                    s.status = ShotStatus.FAILED
                    p.emit("producer", "budget_stop", shot=s.index)
                    return
            s.status = ShotStatus.FAILED
            p.emit("generator", "shot_failed", shot=s.index, attempts=s.attempts)


def _fit_duration(p: Project) -> None:
    """Scale shot durations proportionally to hit the target runtime."""
    total = sum(s.duration_s for s in p.shots) or 1.0
    k = p.target_duration_s / total
    for s in p.shots:
        s.duration_s = round(max(1.5, s.duration_s * k), 2)

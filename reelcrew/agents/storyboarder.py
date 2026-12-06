# reelcrew/agents/storyboarder.py

from reelcrew.core import Project, Shot
from reelcrew.prompts.storyboarder import STORYBOARDER_SYSTEM, build_storyboard_prompt

class StoryboardValidationError(ValueError): ...

class Storyboarder:
    name = "storyboarder"

    def __init__(self, llm, schema_validator):
        self.llm = llm
        self.validate = schema_validator

    async def run(self, p: Project, ctx) -> None:
        prompt = build_storyboard_prompt(
            treatment=p.treatment,
            style_bible=p.style_bible,
            target_duration_s=p.target_duration_s,
            characters=getattr(p, "characters", []),
        )
        raw = await self.llm.json(
            system=STORYBOARDER_SYSTEM, prompt=prompt, temperature=0.4,
        )
        self._assert_valid(raw, p)
        p.shots = [
            Shot(
                index=s["index"],
                description=s["visual_prompt"],
                duration_s=float(s["duration_s"]),
                camera=f'{s["shot_size"]} / {s["camera_angle"]} / {s["camera_move"]}',
                dialogue=s.get("dialogue", ""),
                seed=100_000 + s["index"],
                negative_prompt=s.get("negative_prompt", p.negative_prompt),
            )
            for s in raw["shots"]
        ]
        p.emit("storyboarder", "ok", n=len(p.shots))

    def _assert_valid(self, raw: dict, p: Project) -> None:
        shots = raw.get("shots", [])
        if not shots:
            raise StoryboardValidationError("no shots")
        total = sum(float(s["duration_s"]) for s in shots)
        if abs(total - p.target_duration_s) > 0.5:
            raise StoryboardValidationError(
                f"duration drift: {total:.1f} vs {p.target_duration_s:.1f}")
        required = {"index", "duration_s", "shot_size", "camera_move",
                    "visual_prompt", "continuity_from_prev"}
        for s in shots:
            missing = required - s.keys()
            if missing:
                raise StoryboardValidationError(f"shot {s.get('index')} missing {missing}")
            if float(s["duration_s"]) > 8.0:
                raise StoryboardValidationError(
                    f"shot {s['index']} exceeds 8s cap")
        for a, b in zip(shots, shots[1:]):
            if (a["shot_size"] == b["shot_size"]
                    and a["camera_move"] == b["camera_move"]):
                raise StoryboardValidationError(
                    f"shots {a['index']}/{b['index']} identical grammar")

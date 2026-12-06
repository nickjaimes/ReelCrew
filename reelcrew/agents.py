# reelcrew/agents.py  (condensed: the text-only agents)
from .core import Project, Context, Shot, ShotStatus

class Director:
    name = "director"
    def __init__(self, llm): self.llm = llm
    async def run(self, p: Project, ctx: Context) -> None:
        t = await self.llm.json(
            system="You are a film director. Reply as JSON.",
            prompt=f"""Brief: {p.brief}
Produce: treatment (120 words), style_bible (look, palette, lens, grain, mood),
style_prompt (a single dense 40-word prompt fragment used for EVERY shot),
negative_prompt, and target_duration_s.""")
        p.treatment, p.style_bible = t["treatment"], t["style_bible"]
        p.style_prompt, p.negative_prompt = t["style_prompt"], t["negative_prompt"]
        p.target_duration_s = t.get("target_duration_s", p.target_duration_s)

class Storyboarder:
    name = "storyboarder"
    def __init__(self, llm): self.llm = llm
    async def run(self, p: Project, ctx: Context) -> None:
        t = await self.llm.json(
            prompt=f"""Treatment: {p.treatment}
Split into 6-12 shots covering {p.target_duration_s}s.
Each: description, duration_s, camera (framing + movement), dialogue ('' if none).""")
        p.shots = [Shot(index=i, **s) for i, s in enumerate(t["shots"])]
        for s in p.shots:
            s.seed = 100_000 + s.index          # locked for reproducibility
            s.negative_prompt = p.negative_prompt

class ArtDirector:
    name = "art_director"
    def __init__(self, llm, image): self.llm, self.image = llm, image
    async def run(self, p: Project, ctx: Context) -> None:
        p.refs = [await ctx.image.still(
            prompt=f"character sheet, {p.style_prompt}", seed=7, aspect="1:1")]
        # refs are passed to every keyframe call for identity consistency

class DP:
    name = "dp"
    def __init__(self, llm): self.llm = llm
    async def compile(self, p: Project, s: Shot) -> None:
        s.style_prompt = await self.llm.text(
            prompt=f"""Base style: {p.style_prompt}
Shot: {s.description} | camera: {s.camera}
Write ONE prompt line (<=60 words) for a text-to-video model.
Include subject, action, camera motion, lighting, lens.""")

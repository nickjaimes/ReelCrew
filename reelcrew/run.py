# reelcrew/run.py
import asyncio
from reelcrew.core import Project, Context
from reelcrew.orchestrator import Orchestrator
from reelcrew.agents.storyboarder import Storyboarder
from reelcrew.agents.critic import Critic
from reelcrew.adapters.veo import Veo3Model
from reelcrew.adapters.kling import Kling4Model
from reelcrew.adapters.runway import RunwayGen4Turbo
from reelcrew.adapters.elevenlabs import ElevenV3
from reelcrew.adapters.suno import SunoV6
from reelcrew.adapters.render import FFmpegRenderer

async def main():
    project = Project(
        brief="A woman discovers her phone is recording her before she speaks.",
        target_duration_s=60.0,
        aspect="16:9",
        budget_usd=60.0,
    )
    ctx = Context(
        image=None,                    # your keyframe model adapter
        video=Veo3Model(api_key="..."), # swap RunwayGen4Turbo for drafts
        tts=ElevenV3(api_key="..."),
        music=SunoV6(api_key="...", base_url="https://api.reapi.ai"),
        renderer=FFmpegRenderer(),
        critic=Critic(vision_llm=None), # your vision LLM adapter
    )
    agents = {
        "storyboarder": Storyboarder(llm=None, schema_validator=None),
        "critic": ctx.critic,
        # director, writer, art_director, dp, generator, voice_actor,
        # composer, editor, publisher wired here
    }
    orch = Orchestrator(agents=agents, ctx=ctx)
    result = await orch.run(project)
    print(f"spend=${result.spend_usd:.2f} final={result.final_path}")

if __name__ == "__main__":
    asyncio.run(main())

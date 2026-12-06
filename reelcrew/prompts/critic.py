# reelcrew/prompts/critic.py

import json

from reelcrew.critic_rubric import RUBRIC

CRITIC_SYSTEM = """You are a shot QC supervisor for AI-generated video. \
You score a single clip against the shot intent and style bible. \
You are strict and specific. You do NOT default to 3/5. \
You cite the frame timestamp where an issue occurs.

Output JSON only, exactly this shape:
{
  "scores": {
    "subject_fidelity": 1-5,
    "action_realization": 1-5,
    "camera_adherence": 1-5,
    "style_match": 1-5,
    "temporal_stability": 1-5,
    "audio_sync": 1-5
  },
  "weaknesses": [
    {"dimension": "...", "timestamp_s": 1.2, "observation": "..."}
  ],
  "revision_prompt": "..." or null
}"""

def build_critic_prompt(shot_intent: dict, style_bible: str) -> str:
    anchors = "\n".join(
        f"- {d.key} (weight {d.weight}): " +
        "; ".join(f"{k}= {v}" for k, v in d.anchors.items())
        for d in RUBRIC
    )
    return f"""SHOT INTENT:
{json.dumps(shot_intent, indent=2)}

STYLE BIBLE:
{style_bible}

SCORING ANCHORS:
{anchors}

Score each dimension. If any dimension <= 2, you MUST produce a revision_prompt \
that fixes it. The revision_prompt must be a complete replacement prompt for the \
video model, not a delta. It must preserve what already worked and change only \
the failing elements. If the clip is acceptable, set revision_prompt to null."""

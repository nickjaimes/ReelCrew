# reelcrew/prompts/storyboarder.py

import json

STORYBOARDER_SYSTEM = """You are a storyboard supervisor for an AI video production. \
You split a treatment into shots that a text-to-video or image-to-video model can \
actually generate. You are ruthlessly literal about durations, field names, and \
the constraints below. You do not write prose outside the JSON.

CONSTRAINTS (violations are rejected):
1. Output EXACTLY the requested number of shots. Do not add establishing shots, \
transitions, or title cards.
2. Sum of duration_s MUST equal target_duration_s ± 0.5s. Adjust individual \
durations to make this true.
3. One camera movement per shot. Never stack (no "dolly-in while orbiting").
4. No shot exceeds 8s if the downstream model caps at 8s (Veo) and no shot is \
below 2s.
5. dialogue is verbatim text the character speaks, or "" if none. Do not write \
"Character says:". The TTS layer handles delivery.
6. visual_prompt describes ONLY what is in frame: subject, action, environment, \
lighting, lens. Do NOT re-describe the input image for i2v shots.
7. continuity_from_prev explains the visual thread from the previous shot in one \
clause ("same character, same jacket, wider framing"). This is the continuity anchor.
8. No two adjacent shots may use the same shot_size and camera_move. Vary grammar.
"""


def build_storyboard_prompt(
    treatment: str,
    style_bible: str,
    target_duration_s: float,
    min_shots: int = 6,
    max_shots: int = 12,
    max_shot_duration_s: float = 8.0,
    characters: list[dict] | None = None,
) -> str:
    avg = max_shot_duration_s * 0.75
    suggested = max(min_shots, min(max_shots, round(target_duration_s / avg)))
    payload = {
        "treatment": treatment,
        "style_bible": style_bible,
        "target_duration_s": target_duration_s,
        "shot_count": suggested,          # fixes the count before the LLM sees it
        "max_shot_duration_s": max_shot_duration_s,
        "characters": characters or [],
        "output_schema": {
            "shots": [{
                "index": "int, 0-based",
                "duration_s": "float, 2.0–8.0",
                "shot_size": "ECU|CU|MCU|MS|MWS|WS|EWS",
                "camera_angle": "eye_level|low|high|overhead|dutch|OTS|POV",
                "camera_move": "static|pan_left|pan_right|tilt_up|tilt_down|"
                               "dolly_in|dolly_out|track_left|track_right|"
                               "crane_up|crane_down|orbit_left|orbit_right|handheld",
                "subject": "who/what is on screen",
                "action": "what happens in this shot (one beat)",
                "environment": "location, time of day, weather if relevant",
                "lighting": "key light direction + quality + color temp",
                "lens": "wide|normal|telephoto|macro + DOF note",
                "visual_prompt": "one dense 35–55 word prompt for the model, "
                                 "starting with shot grammar then subject/action",
                "negative_prompt": "comma-separated exclusions",
                "dialogue": "verbatim spoken line or ''",
                "speaker": "character name or ''",
                "continuity_from_prev": "one clause linking to previous shot",
                "sfx": "ambient/SFX description for the audio pass",
            }]
        },
        "rules": [
            f"Output exactly {suggested} shots.",
            f"Sum durations to {target_duration_s}s ± 0.5s.",
            "visual_prompt must NOT repeat the style_bible verbatim; "
            "style is injected globally by the DP agent.",
            "front-load dialogue in shots with dialogue: "
            "line must be speakable in < 60% of the shot duration.",
        ],
    }
    return json.dumps(payload, indent=2)

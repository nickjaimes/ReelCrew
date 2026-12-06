# ReelCrew — Implementation Packages

Filed December 6, 2026. These packages turn the founding design (see the [README](../README.md)) into implementable pieces: a constrained storyboarder, a weighted critic, real provider adapters, and a runnable entrypoint.

Founder & author: **Nicolas E. Santiago** — QUENNE Initiative

---

## Package map

| Package | Files | What it does |
|---|---|---|
| 1 — Storyboarder | `reelcrew/prompts/storyboarder.py`, `reelcrew/agents/storyboarder.py`, `examples/storyboard-example.json` | Shot-splitting system prompt with anti-drift constraints, a structured prompt builder with a pre-computed shot count, and a validation layer that rejects bad storyboards before any spend |
| 2 — Critic | `reelcrew/critic_rubric.py`, `reelcrew/prompts/critic.py`, `reelcrew/agents/critic.py` | Weighted rubric (subject fidelity 0.30, action 0.25, camera 0.15, style 0.15, temporal stability 0.10, audio sync 0.05), hard gates, pass threshold 0.72, near-miss window 0.45–0.72, and a revision contract that returns a patched prompt, not a complaint |
| 3 — Provider adapters | `reelcrew/adapters/veo.py`, `kling.py`, `runway.py`, `elevenlabs.py`, `suno.py`, `render.py` | Veo 3 (native audio, 8s cap), Kling 4.0 via fal, Runway Gen-4 Turbo (draft tier), ElevenLabs v3 TTS, Suno v6 music, and the FFmpeg renderer with VO/music ducking |
| 4 — Wiring | `reelcrew/run.py` | Runnable entrypoint assembling Project, Context, agents, and the Orchestrator |

Provider notes kept with the code: Veo audio roughly doubles cost — turn it off when VO is generated separately. Kling accepts multi-shot prompts ("Shot 1 (3s): … Shot 2 (2s): …", up to 6 shots / 15s) for micro-sequences, but never combine multi-shot with both start and end frames. Runway Turbo is the draft tier: generate cheap, score with the critic, escalate only approved shots to a production tier. ElevenLabs v3 takes inline delivery tags ([whispers], [laughs], [sighs]) billed as characters. Suno is billed per successful task, not per second; generate one instrumental bed at final runtime and duck it under dialogue in FFmpeg.

## Cost & latency budget (60s film, 8 shots)

| Tier | Video model | Approx. video cost | Approx. audio cost | Wall clock (sem=4) |
|---|---|---|---|---|
| Draft | Runway Gen-4 Turbo @720p | 8×5s×$0.05 = $2.00 | $0.20 | ~6–8 min |
| Production | Kling 4.0 @720p | 8×5s×$0.157 = $6.28 | $0.20 | ~8–12 min |
| Premium | Veo 3 Standard @720p w/ audio | 8×5s×$0.60 = $24.00 | $0.00 (native) | ~10–15 min |

The draft tier exists so you can run the critic loop cheaply: generate all 8 shots at Turbo, score them, revise only the near-misses, then re-render approved shots at the production tier. This cuts total spend by 60–70% versus generating everything at Premium on the first pass.

## Rubric design notes (why these weights)

The weights reflect what video models fail at most often, not aesthetic preference. Subject fidelity gets 0.30 because identity drift across shots is the primary consistency failure; action realization gets 0.25 because most retries are triggered by the action not completing or physics being wrong. Camera adherence is 0.15 because models follow camera grammar well when it is a single move; style match is 0.15 because the style bible is injected globally and only fails when the prompt dilutes it. Temporal stability is 0.10 with a hard gate at 2 because a flickering clip is unusable regardless of other scores. Audio sync is 0.05 because voice is generated separately in this pipeline and is scored only when native audio is on.

The near-miss window (0.45–0.72) is deliberate. Below 0.45, the clip is structurally wrong (wrong subject, no action) and a prompt revision will not save it — regenerate with a new seed or escalate. Above 0.72 but gated, the clip is close and one dimension is dragging it down; revision is cheap and likely to succeed. This prevents the common failure mode of retrying garbage three times.

## What is still stubbed and why

The image model adapter (keyframe generation) and the vision_llm / llm adapters are left as protocols in core.py because they are the most provider-volatile pieces. The keyframe model should be image-first — generate character sheets, locations, and props as stills, iterate there, then animate. Image iteration is roughly 100x cheaper than video iteration, and the first-frame conditioning is what carries identity consistency across shots. Plug in GPT Image 2, Nano Banana Pro, or your preferred still model behind the ImageModel protocol; the critic's vision LLM can be the same model family as long as it accepts video frames or a sampled frame grid.

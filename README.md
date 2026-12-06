# ReelCrew — a multi-agent video production studio

**Primary name: ReelCrew** — the metaphor is a film crew, which makes the agent roster self-documenting (Director, Writer, Storyboarder, DP, Editor, etc.).

Shortlist considered:

| Name | Vibe |
|---|---|
| **ReelCrew** | film-crew metaphor, clearest mental model ✅ |
| CineSwarm | technical, agent-forward |
| ShotCaller | punchy, "who calls the shots" |
| StudioLoom | weaving shots into a film |
| FrameForge | asset-generation focus |

Founder & author: **Nicolas E. Santiago** — QUENNE Initiative

---

## 1. Agent roster

| Agent | Responsibility | Output (blackboard keys) |
|---|---|---|
| Producer (orchestrator) | Owns the run, budget, retries, human gates | project.status, spend |
| Director | Turns brief → treatment, tone, target duration, aspect | treatment, style_bible |
| Scriptwriter | Beats → timed screenplay, VO lines | script, vo_script |
| Storyboarder | Script → shot list (the atomic unit of work) | shots[] |
| ArtDirector | Character/set reference sheets, seed + style token locking | refs[], style_prompt |
| DP (prompt compiler) | Shot → structured prompt (camera, lens, motion, negative) | shot.compiled_prompt |
| Generator | Keyframe image → video clip, parallel per shot | shot.keyframe, shot.clip |
| VoiceActor | TTS per line, timing to shot | vo.wav, shot.vo_offset |
| Composer | Music bed + SFX, ducked under VO | music.wav, sfx[] |
| Editor | EDL, transitions, captions, render | timeline, final.mp4 |
| Critic | Per-shot and final QC; writes the retry prompt | shot.scores, shot.revisions |
| Publisher | Platform variants (9:16, 1:1), metadata, thumbnail | exports[] |

---

## 2. Control loop

The key design decision: **the shot is the unit of parallelism and retry, not the video.** That gives you cheap, isolated re-rolls instead of regenerating a whole film.

```
Brief
  └─ Director → Scriptwriter → Storyboarder → ArtDirector
        └─ for each shot (parallel, semaphore-bounded):
              DP.compile → Generator(keyframe→clip) → Critic.score
                   ↳ fail & attempts < 3 → Critic.revise → retry (budget-guarded)
        └─ VoiceActor ∥ Composer
        └─ Editor → Critic(final) → Publisher
```

Three invariants that keep this from becoming a slot machine:

1. **Style bible + locked seed** — one style_prompt and character reference sheet injected into every shot prompt; same model version pinned per project.
2. **Budget ledger** — each shot has a max_cost; the Producer hard-stops before spending.
3. **Critic must emit a revision, not just a score** — a failing score that can't produce an actionable prompt diff is retried as-is at most once.

---

## 3. Core code

The package lives in [`reelcrew/`](reelcrew/):

| File | Contents |
|---|---|
| [`reelcrew/core.py`](reelcrew/core.py) | Shot / Project dataclasses, budget ledger, agent protocol, shared Context |
| [`reelcrew/orchestrator.py`](reelcrew/orchestrator.py) | The Producer — phase order, per-shot parallel production, retry loop |
| [`reelcrew/agents/`](reelcrew/agents/) | The agents package: Director, ArtDirector, DP (`__init__.py`), the validated Storyboarder (`storyboarder.py`), the Critic (`critic.py`) |
| [`reelcrew/tools.py`](reelcrew/tools.py) | Provider adapter protocols (image / video / TTS / music) + the original FFmpeg renderer sketch |
| [`reelcrew/critic_rubric.py`](reelcrew/critic_rubric.py) | The Critic's rubric — weighted dimensions, hard gates, pass / near-miss thresholds |
| [`reelcrew/prompts/`](reelcrew/prompts/) | Prompt library: the constrained Storyboarder prompt + schema builder, the Critic scoring prompt |
| [`reelcrew/adapters/`](reelcrew/adapters/) | Real provider adapters: Veo 3, Kling 4.0, Runway Gen-4 Turbo, ElevenLabs v3, Suno v6, FFmpeg render |
| [`reelcrew/run.py`](reelcrew/run.py) | Runnable entrypoint wiring Project, Context, agents, and the Orchestrator |
| [`docs/IMPLEMENTATION.md`](docs/IMPLEMENTATION.md) | The implementation packages: package map, cost & latency budget, rubric design notes, what is still stubbed |
| [`examples/storyboard-example.json`](examples/storyboard-example.json) | A worked storyboard example — what good Storyboarder output looks like |

---

## 4. What separates a demo from a product

### Consistency

- Lock seed per shot; pass the character reference sheet as an image-conditioning input to every keyframe call.
- Image→video (first-frame conditioning) beats pure text→video for shot-to-shot continuity.
- Pin the model version per project; a mid-project provider upgrade silently breaks your style bible.

### Cost & latency

- Semaphore of 4–8 on generation; shots are independent, so wall-clock ≈ slowest shot, not sum.
- Cache by hash(prompt + seed + model_version). Retries on identical inputs are pure waste.
- Estimate cost before the run and gate above a threshold with a human approval step.

### Quality control

- Per-shot critic threshold ≥ 0.75, max 3 attempts, and a revision string required to retry.
- Escalate the whole film to a human below 0.6 — never auto-re-render 12 shots because one score dipped.
- Log every prompt/seed/score: your only defence against "it looked better yesterday."

### Human-in-the-loop gates (cheap to add, high value)

1. After storyboard — approve the shot list (kills most bad runs before spend).
2. Before final render — approve the rough cut.
3. On any shot_failed or budget stop.

---

## 5. Suggested build order

1. **Week 1** — Director → Storyboarder → single-shot generator → ffmpeg concat. One shot, end to end.
2. **Week 2** — parallel shots, seed locking, reference sheets, prompt compiler.
3. **Week 3** — Critic loop + budget ledger + human gate #1.
4. **Week 4** — Audio (VO/ducking/music), captions, aspect-ratio variants, publish.

Skip the Critic until you have a working happy path — a critic judging bad generations just burns budget faster.

---

**Naming note:** ReelCrew also gives you clean sub-branding — `reelcrew run`, `reelcrew shots`, and each agent is a "crew member," which makes the logs readable at a glance (`[dp] shot 3 rejected: motion_quality 0.41`).

## License

MIT — see [LICENSE](LICENSE). © 2026 Nicolas E. Santiago.

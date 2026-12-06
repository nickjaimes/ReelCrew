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
| [`reelcrew/agents.py`](reelcrew/agents.py) | The text-only agents: Director, Storyboarder, ArtDirector, DP |
| [`reelcrew/tools.py`](reelcrew/tools.py) | Provider adapters (image / video / TTS / music protocols) + the FFmpeg renderer |
| [`reelcrew/critic.py`](reelcrew/critic.py) | The Critic — per-shot verdicts with patchable revisions, final-film review |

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

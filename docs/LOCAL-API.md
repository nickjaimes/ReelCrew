# ReelCrew Local API v1 — our own API, built from scratch

Filed December 6, 2026 · Founder & author: **Nicolas E. Santiago** — QUENNE Initiative

ReelCrew's provider adapters (Veo, Kling, Runway, ElevenLabs, Suno) are paid APIs. Nick's rule is free and open-source only — so instead of renting those doors, we built our own engines behind the same doors. This is that API: a small HTTP server whose core is the **Python standard library**, with FFmpeg doing the heavy lifting it already does in our Kinocut bench.

## Run it

```bash
python3 server/reelcrew_api.py 8799        # http://127.0.0.1:8799
```

Core server: no installs. Optional engines are imported lazily, per endpoint — numpy for `/score`, OpenCV for `/qc`, edge-tts/Piper for `/say` — and `GET /health` reports honestly which of them are present.

## Endpoints

| Route | Input (JSON) | Output | Engine |
|---|---|---|---|
| `GET /health` | — | `{"ok": true, "engines": {...}}` | self-check |
| `POST /animate` | `image`, `move` (`zoom_in` \| `zoom_out` \| `pan_left` \| `pan_right` \| `static`), `duration_s`, `fps`, `width`, `height`, `out` | clip path, duration, frames, size | FFmpeg `zoompan` |
| `POST /say` | `text`, `out`, optional `voice` | audio path + which engine spoke | edge-tts → Piper chain |
| `POST /score` | `mood` (`calm` \| `warm` \| `tense` \| `bright`), `duration_s`, `out` | WAV path, size | numpy synthesis |
| `POST /render` | `clips[]`, optional `vo_path`, `music_path`, `out` | final path, duration, size | FFmpeg concat + mix |
| `POST /qc` | `clip` | frames, fps, sharpness, flicker, stability | OpenCV |

Client classes implementing the repo's protocol shapes (`reelcrew/tools.py`) live in `reelcrew/adapters/local.py`: `LocalVideoModel.animate`, `LocalTTS.say`, `LocalMusic.score`, plus `LocalQC.check` as a first-pass quality gate.

## Engine choices

- **Animate** — the still is upscaled 4× first, then `zoompan` applies the move. Upscaling first is the standard recipe for smooth motion: zoompan works in integer pixels, and a large raster hides the rounding that makes naive zoompan jitter. Moves are closed-form functions of the output frame number, so a zoom lands exactly where the math says.
- **Say** — an honest engine chain, tried in order: edge-tts (free, if importable), edge-tts CLI, then Piper (fully offline, when a voice model is configured via `REELCREW_PIPER_MODEL`). If none succeed, the endpoint returns HTTP 500 with the full report of what was tried — never a silent fake success.
- **Score** — a procedural pad: each mood is a four-chord progression of MIDI voicings, rendered as sine partials (fundamental + two soft harmonics) with a sub-octave root, raised-cosine chord envelopes with overlap, a detuned stereo pair, and a one-pole lowpass for warmth. Written as 44.1 kHz 16-bit stereo WAV with the stdlib `wave` module.
- **Render** — the repo's own pattern: concat the approved clips, VO at full level, music looped and ducked to 12% (`amix`), H.264 / yuv420p / AAC. Output is hard-capped with `-t` at the summed clip length (see the test notes — `-shortest` alone does not trim looped music inside a filter graph).
- **QC** — real, computable metrics, no pretending: sharpness = mean Laplacian variance, flicker = variance of per-frame mean brightness, stability = mean absolute frame difference (all on 320 px-wide grayscale).

## Honest limits (v1)

- **Motion is Ken Burns-style** — pans and zooms over a still photograph. It is *not* generative video: nothing in the frame moves, no new content is dreamed. For stills-based shots (establishing views, portraits, places, Nick's own photography) it is genuinely useful, and it is the free draft tier of the studio.
- **TTS depends on the machine it runs on.** edge-tts is free but speaks through Microsoft's online service; Piper is fully offline but needs a voice model file. Neither is bundled.
- **Music is a v1 pad synth** — pleasant beds, not compositions. It ducks under VO correctly, which is its job in the pipeline.
- **QC metrics are a first pass**, not a critic. They catch blur, flicker, and instability cheaply before any mind reviews frames.

## End-to-end test — measured results (Dec 6, 2026)

Environment: ffmpeg 8.1.2, Python venv with numpy 2.5.5, OpenCV 5.1.0, Pillow, edge-tts (installed). Test still: a 1920×1080 scene composed with PIL (sky gradient, sun, mountain ridges, a house, a path — 17,565 bytes PNG). All calls below went through the HTTP API; animate / say / score / qc were driven through the `adapters/local.py` client classes.

| Step | Result |
|---|---|
| `GET /health` | ffmpeg 8.1.2 ✓ · ffprobe ✓ · numpy ✓ · opencv ✓ · edge_tts ✓ · piper ✗ (not installed) |
| `POST /animate` — `zoom_in`, 5 s, 30 fps | `clip_42_1.mp4` — **367,626 bytes, exactly 5.000 s**, 150 frames, H.264 |
| `POST /animate` — `pan_right`, 3 s, 30 fps | `clip_pan.mp4` — **102,437 bytes, exactly 3.000 s**, 90 frames |
| `POST /qc` — on the zoom clip | 150 frames analyzed · sharpness (Laplacian var, mean) **255.51** · flicker (brightness var) **4.497** · stability (frame-diff mean) **0.198** |
| `POST /say` — "ReelCrew Local API. Built from scratch." | **FAILED, honestly reported.** edge-tts is installed, but its call to `speech.platform.bing.com:443` fails inside this sandbox (`SSL: WRONG_VERSION_NUMBER` — the egress path breaks the connection). Piper is not installed. The endpoint returned HTTP 500 with the full engine-chain report, and leaves no empty file behind. On a normal machine (home Mac, or Piper + a voice model installed) the same endpoint is expected to speak. |
| `POST /score` — `calm`, 10 s | `music_1.wav` — **1,764,044 bytes, exactly 10.000 s**, PCM s16le stereo 44.1 kHz |
| `POST /render` — zoom clip + music bed (no VO, because `/say` failed) | First pass exposed a real bug: the looped music ran **10.08 s** over a 5.0 s video — `-shortest` does not trim looped audio in a filter graph. Fixed by capping with `-t` at the summed clip durations. Re-render: `final.mp4` — **352,343 bytes, exactly 5.000 s**, video H.264 5.0 s + audio AAC 5.0 s |

So the full chain works end to end — still → motion clip → music bed → final film → QC numbers — at zero cost. The one failure is speech inside this sandbox, and it is a network failure, not a code failure: the engine chain is in place and reports itself truthfully.

#!/usr/bin/env python3
"""ReelCrew Local API v1 — our own free, from-scratch API.

A small HTTP API (Python standard library only at its core) that stands
behind ReelCrew's adapter protocols with engines we built ourselves:

  GET  /health   -> {"ok": true, "engines": {...}}
  POST /animate  -> FFmpeg zoompan motion from a still (Ken Burns-style)
  POST /say      -> free TTS: edge-tts if available, then Piper
  POST /score    -> procedural music bed synthesized with numpy
  POST /render   -> FFmpeg concat + VO full level + music ducked to ~12%
  POST /qc       -> OpenCV metrics: sharpness, flicker, stability

numpy / opencv / edge-tts are imported lazily, per endpoint, so the
server runs anywhere and /health reports honestly what is available.

Run:  python3 reelcrew_api.py [PORT]     (default 8799, 127.0.0.1)
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------

def _run(cmd: list[str], timeout: int = 600) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def _probe_duration(path: str) -> float | None:
    if not shutil.which("ffprobe"):
        return None
    r = _run(["ffprobe", "-v", "quiet", "-print_format", "json",
              "-show_format", path], timeout=60)
    try:
        return float(json.loads(r.stdout)["format"]["duration"])
    except Exception:
        return None


def _ffmpeg_version() -> str | None:
    if not shutil.which("ffmpeg"):
        return None
    r = _run(["ffmpeg", "-version"], timeout=30)
    return r.stdout.splitlines()[0] if r.stdout else None


def _can_import(mod: str) -> bool:
    import importlib.util
    return importlib.util.find_spec(mod) is not None


# --------------------------------------------------------------------------
# engines
# --------------------------------------------------------------------------

MOVES = ("zoom_in", "zoom_out", "pan_left", "pan_right", "static")


def engine_animate(body: dict) -> dict:
    image = body["image"]
    if not os.path.isfile(image):
        raise ValueError(f"image not found: {image}")
    move = body.get("move", "zoom_in")
    if move not in MOVES:
        raise ValueError(f"move must be one of {MOVES}, got {move!r}")
    duration_s = float(body.get("duration_s", 5.0))
    fps = int(body.get("fps", 30))
    width = int(body.get("width", 1920))
    height = int(body.get("height", 1080))
    out = body.get("out") or os.path.splitext(image)[0] + f"_{move}.mp4"

    frames = max(2, int(round(duration_s * fps)))
    last = frames - 1  # zoompan 'on' runs 0..frames-1
    center_x = "iw/2-(iw/zoom/2)"
    center_y = "ih/2-(ih/zoom/2)"
    if move == "zoom_in":
        z, x, y = f"1+0.5*on/{last}", center_x, center_y
    elif move == "zoom_out":
        z, x, y = f"1.5-0.5*on/{last}", center_x, center_y
    elif move == "pan_left":
        z, x, y = "1.3", f"(iw-iw/zoom)*(1-on/{last})", center_y
    elif move == "pan_right":
        z, x, y = "1.3", f"(iw-iw/zoom)*(on/{last})", center_y
    else:  # static
        z, x, y = "1", "0", "0"

    # Upscale 4x first: zoompan works on integer pixels, and starting from
    # a large raster is the standard recipe for smooth, jitter-free moves.
    vf = (
        f"scale=iw*4:ih*4:flags=lanczos,"
        f"zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={width}x{height}:fps={fps},"
        f"format=yuv420p"
    )
    r = _run(["ffmpeg", "-y", "-i", image, "-vf", vf,
              "-frames:v", str(frames),
              "-c:v", "libx264", "-crf", "18", "-preset", "medium", out])
    if r.returncode != 0 or not os.path.isfile(out):
        raise RuntimeError("ffmpeg animate failed: " + r.stderr[-800:])
    return {"clip": out, "duration_s": _probe_duration(out),
            "move": move, "frames": frames, "fps": fps,
            "size_bytes": os.path.getsize(out)}


def engine_say(body: dict) -> dict:
    text = body["text"]
    out = body["out"]
    voice = body.get("voice") or "en-US-AriaNeural"
    tried: list[str] = []

    # 1) edge-tts importable by this interpreter
    if _can_import("edge_tts"):
        tried.append("edge-tts (module)")
        r = _run([sys.executable, "-m", "edge_tts", "--voice", voice,
                  "--text", text, "--write-media", out], timeout=180)
        if r.returncode == 0 and os.path.isfile(out) and os.path.getsize(out) > 0:
            return {"audio": out, "engine": "edge-tts", "voice": voice,
                    "size_bytes": os.path.getsize(out)}
        tried[-1] += f" -> failed: {(r.stderr or r.stdout)[-200:]}"
    # 2) edge-tts CLI on PATH
    cli = shutil.which("edge-tts")
    if cli:
        tried.append("edge-tts (cli)")
        r = _run([cli, "--voice", voice, "--text", text,
                  "--write-media", out], timeout=180)
        if r.returncode == 0 and os.path.isfile(out) and os.path.getsize(out) > 0:
            return {"audio": out, "engine": "edge-tts-cli", "voice": voice,
                    "size_bytes": os.path.getsize(out)}
        tried[-1] += f" -> failed: {(r.stderr or r.stdout)[-200:]}"
    # 3) Piper (offline) — needs a voice model
    piper = shutil.which("piper")
    model = os.environ.get("REELCREW_PIPER_MODEL")
    if piper and model:
        tried.append("piper")
        r = subprocess.run([piper, "--model", model, "--output_file", out],
                           input=text, capture_output=True, text=True,
                           timeout=180)
        if r.returncode == 0 and os.path.isfile(out) and os.path.getsize(out) > 0:
            return {"audio": out, "engine": "piper", "voice": model,
                    "size_bytes": os.path.getsize(out)}
        tried[-1] += f" -> failed: {r.stderr[-200:]}"
    elif piper:
        tried.append("piper (present but REELCREW_PIPER_MODEL not set)")

    if os.path.isfile(out) and os.path.getsize(out) == 0:
        os.remove(out)  # a failed engine must not leave an empty artifact
    raise RuntimeError("no TTS engine succeeded. tried: " + " | ".join(tried))


# mood -> chord progression as MIDI note numbers (pad voicings)
MOODS: dict[str, list[list[int]]] = {
    "calm":   [[60, 64, 67, 71], [57, 60, 64, 67],
               [53, 57, 60, 64], [55, 59, 62, 64]],
    "warm":   [[60, 64, 67], [53, 57, 60], [57, 60, 64], [55, 59, 62]],
    "tense":  [[60, 63, 67], [56, 60, 63], [60, 63, 67], [63, 67, 70]],
    "bright": [[60, 64, 67], [59, 62, 67], [57, 60, 64], [53, 57, 60]],
}


def _midi_freq(m: float) -> float:
    return 440.0 * 2.0 ** ((m - 69) / 12.0)


def engine_score(body: dict) -> dict:
    import numpy as np  # lazy: server core stays stdlib-only

    mood = body.get("mood", "calm")
    if mood not in MOODS:
        raise ValueError(f"mood must be one of {tuple(MOODS)}, got {mood!r}")
    duration_s = float(body.get("duration_s", 10.0))
    out = body["out"]
    sr = 44100
    n = int(duration_s * sr)
    t = np.arange(n) / sr
    chords = MOODS[mood]
    seg = duration_s / len(chords)
    fade = min(0.6, seg * 0.35)

    left = np.zeros(n)
    right = np.zeros(n)
    for ci, chord in enumerate(chords):
        start = int(ci * seg * sr)
        end = int(min(n, (ci + 1) * seg * sr + fade * sr))
        if start >= n:
            break
        tt = t[start:end] - t[start]
        sig_l = np.zeros(end - start)
        sig_r = np.zeros(end - start)
        for note in chord:
            f0 = _midi_freq(note)
            for harm, gain in ((1, 1.0), (2, 0.30), (3, 0.12)):
                sig_l += gain * np.sin(2 * np.pi * f0 * harm * tt)
                sig_r += gain * np.sin(2 * np.pi * f0 * harm * 1.0015 * tt)
        # soft sub root, one octave below the chord root
        root = _midi_freq(chord[0] - 12)
        sig_l += 0.35 * np.sin(2 * np.pi * root * tt)
        sig_r += 0.35 * np.sin(2 * np.pi * root * tt)
        # per-chord envelope: smooth attack, smooth release, overlap-friendly
        env = np.ones(end - start)
        a = int(min(fade, seg * 0.4) * sr)
        r_ = int(fade * sr)
        if a > 0:
            env[:a] = 0.5 - 0.5 * np.cos(np.pi * np.arange(a) / a)
        if r_ > 0 and end - start > r_:
            env[-r_:] *= 0.5 + 0.5 * np.cos(np.pi * np.arange(r_) / r_)
        left[start:end] += sig_l * env
        right[start:end] += sig_r * env * 0.92

    # one-pole lowpass ("warmth") — plain loop, n is small
    def lowpass(x, alpha=0.22):
        y = np.empty_like(x)
        acc = 0.0
        for i, v in enumerate(x):
            acc += alpha * (v - acc)
            y[i] = acc
        return y

    left = lowpass(left)
    right = lowpass(right)

    # overall fade in/out + normalize
    peak = max(np.abs(left).max(), np.abs(right).max(), 1e-9)
    gain = 0.7 / peak
    fade_n = int(0.5 * sr)
    master = np.ones(n)
    master[:fade_n] = np.linspace(0, 1, fade_n)
    master[-fade_n:] = np.linspace(1, 0, fade_n)
    left = (left * gain * master * 32767).astype(np.int16)
    right = (right * gain * master * 32767).astype(np.int16)

    import wave
    with wave.open(out, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(np.stack([left, right], axis=1).tobytes())
    return {"audio": out, "mood": mood, "duration_s": duration_s,
            "sample_rate": sr, "size_bytes": os.path.getsize(out)}


def engine_render(body: dict) -> dict:
    clips = body["clips"]
    if not clips:
        raise ValueError("clips must be a non-empty list")
    for c in clips:
        if not os.path.isfile(c):
            raise ValueError(f"clip not found: {c}")
    vo = body.get("vo_path")
    music = body.get("music_path")
    out = body["out"]

    with tempfile.TemporaryDirectory() as d:
        listing = os.path.join(d, "concat.txt")
        with open(listing, "w") as f:
            for c in clips:
                f.write(f"file '{os.path.abspath(c)}'\n")
        cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", listing]
        if vo:
            cmd += ["-i", vo]
        if music:
            cmd += ["-i", music]
        if vo and music:
            fc = ("[1:a]volume=1.0[vo];"
                  "[2:a]volume=0.12,aloop=loop=-1:size=2e+09[m];"
                  "[vo][m]amix=inputs=2:duration=first:dropout_transition=0[a]")
            cmd += ["-filter_complex", fc, "-map", "0:v", "-map", "[a]"]
        elif vo:
            cmd += ["-map", "0:v", "-map", "1:a"]
        elif music:
            fc = "[1:a]volume=0.6,aloop=loop=-1:size=2e+09[a]"
            cmd += ["-filter_complex", fc, "-map", "0:v", "-map", "[a]"]
        else:
            cmd += ["-map", "0:v"]
        cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p"]
        if vo or music:
            cmd += ["-c:a", "aac"]
        # Cap at the summed clip length: -shortest alone does not trim
        # looped music in a filter graph (measured: 10.08s audio on a
        # 5.0s video before this fix).
        total = sum(_probe_duration(c) or 0 for c in clips)
        if total > 0:
            cmd += ["-t", f"{total:.3f}"]
        cmd += ["-shortest", out]
        r = _run(cmd)
    if r.returncode != 0 or not os.path.isfile(out):
        raise RuntimeError("ffmpeg render failed: " + r.stderr[-800:])
    return {"final": out, "duration_s": _probe_duration(out),
            "size_bytes": os.path.getsize(out)}


def engine_qc(body: dict) -> dict:
    import cv2  # lazy
    import numpy as np

    clip = body["clip"]
    if not os.path.isfile(clip):
        raise ValueError(f"clip not found: {clip}")
    cap = cv2.VideoCapture(clip)
    if not cap.isOpened():
        raise RuntimeError(f"could not open clip: {clip}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
    sharpness_vals: list[float] = []
    brightness: list[float] = []
    diffs: list[float] = []
    prev = None
    count = 0
    while count < 1800:
        ok, frame = cap.read()
        if not ok:
            break
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        small = cv2.resize(gray, (320, max(1, int(320 * gray.shape[0] / gray.shape[1]))))
        sharpness_vals.append(float(cv2.Laplacian(small, cv2.CV_64F).var()))
        brightness.append(float(small.mean()))
        if prev is not None:
            diffs.append(float(cv2.absdiff(small, prev).mean()))
        prev = small
        count += 1
    cap.release()
    if count == 0:
        raise RuntimeError("no frames decoded")
    b = np.array(brightness)
    return {
        "clip": clip,
        "frames_analyzed": count,
        "fps": fps,
        "duration_s": (count / fps) if fps else None,
        "sharpness_laplacian_var_mean": float(np.mean(sharpness_vals)),
        "flicker_brightness_var": float(b.var()),
        "stability_frame_diff_mean": float(np.mean(diffs)) if diffs else 0.0,
    }


def engine_health() -> dict:
    return {
        "ffmpeg": _ffmpeg_version(),
        "ffprobe": bool(shutil.which("ffprobe")),
        "numpy": _can_import("numpy"),
        "opencv": _can_import("cv2"),
        "edge_tts": _can_import("edge_tts") or bool(shutil.which("edge-tts")),
        "piper": bool(shutil.which("piper")),
    }


# --------------------------------------------------------------------------
# HTTP layer
# --------------------------------------------------------------------------

ROUTES = {
    "/animate": engine_animate,
    "/say": engine_say,
    "/score": engine_score,
    "/render": engine_render,
    "/qc": engine_qc,
}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _send_json(self, code: int, payload: dict) -> None:
        data = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        if self.path == "/health":
            self._send_json(200, {"ok": True, "engines": engine_health()})
        else:
            self._send_json(404, {"error": f"no route: {self.path}"})

    def do_POST(self) -> None:
        fn = ROUTES.get(self.path)
        if fn is None:
            self._send_json(404, {"error": f"no route: {self.path}"})
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length) or b"{}")
            self._send_json(200, fn(body))
        except (ValueError, KeyError) as e:
            self._send_json(400, {"error": f"{type(e).__name__}: {e}"})
        except Exception as e:  # engine failure — report honestly
            self._send_json(500, {"error": f"{type(e).__name__}: {e}"})

    def log_message(self, fmt, *args) -> None:
        sys.stderr.write("[reelcrew-api] " + fmt % args + "\n")


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else int(os.environ.get("PORT", 8799))
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"ReelCrew Local API v1 on http://127.0.0.1:{port}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()

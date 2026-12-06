# reelcrew/adapters/local.py
"""Local adapters — our own free engines behind the ReelCrew protocols.

These classes implement the ImageModel / VideoModel / TTS / MusicGen
protocol shapes from reelcrew/tools.py by calling the ReelCrew Local API
(server/reelcrew_api.py) instead of a paid provider:

  LocalVideoModel  -> POST /animate  (FFmpeg zoompan motion from a still)
  LocalTTS         -> POST /say      (edge-tts, then Piper)
  LocalMusic       -> POST /score    (procedural numpy music bed)
  LocalQC          -> POST /qc       (OpenCV sharpness / flicker / stability)

Honest scope: /animate produces Ken Burns-style camera motion over a
still photograph. It is not generative video. It is free, it runs
anywhere, and for stills-based shots it is genuinely useful — the draft
tier of the studio.
"""

from __future__ import annotations

import asyncio
import json
import os
import urllib.request


class _LocalClient:
    def __init__(self, base_url: str = "http://127.0.0.1:8799",
                 workdir: str = "reelcrew_out"):
        self.base = base_url.rstrip("/")
        self.workdir = workdir
        os.makedirs(workdir, exist_ok=True)

    def _post(self, route: str, payload: dict) -> dict:
        data = json.dumps(payload).encode()
        req = urllib.request.Request(
            self.base + route, data=data, method="POST",
            headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=900) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")
            raise RuntimeError(f"Local API {route} -> HTTP {e.code}: {detail}")

    async def _call(self, route: str, payload: dict) -> dict:
        return await asyncio.to_thread(self._post, route, payload)


class LocalVideoModel(_LocalClient):
    """VideoModel protocol: image-to-video via the local motion engine.

    The protocol carries no camera-move field, so the move comes from
    this instance's default, overridden by a plain hint in the prompt
    text ("zoom out", "pan left", "pan right", "static") when present.
    """

    def __init__(self, *a, move: str = "zoom_in", fps: int = 30, **kw):
        super().__init__(*a, **kw)
        self.move = move
        self.fps = fps
        self._n = 0

    async def animate(self, *, image: str, prompt: str, negative: str,
                      duration: float, seed: int) -> str:
        move = self.move
        low = (prompt or "").lower()
        for hint, name in (("zoom out", "zoom_out"), ("pan left", "pan_left"),
                           ("pan right", "pan_right"), ("static", "static"),
                           ("zoom in", "zoom_in")):
            if hint in low:
                move = name
                break
        self._n += 1
        out = os.path.join(self.workdir, f"clip_{seed}_{self._n}.mp4")
        res = await self._call("/animate", {
            "image": os.path.abspath(image), "move": move,
            "duration_s": duration, "fps": self.fps, "out": out,
        })
        return res["clip"]


class LocalTTS(_LocalClient):
    """TTS protocol: free speech via the local /say engine chain."""

    async def say(self, *, text: str, voice: str = "", out: str) -> str:
        res = await self._call("/say", {
            "text": text, "voice": voice or None,
            "out": os.path.abspath(out),
        })
        return res["audio"]


class LocalMusic(_LocalClient):
    """MusicGen protocol: procedural bed via the local /score engine."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._n = 0

    async def score(self, *, mood: str, duration: float) -> str:
        self._n += 1
        out = os.path.join(self.workdir, f"music_{self._n}.wav")
        res = await self._call("/score", {
            "mood": mood, "duration_s": duration,
            "out": os.path.abspath(out),
        })
        return res["audio"]


class LocalQC(_LocalClient):
    """First-pass quality gate: real, computable clip metrics."""

    async def check(self, clip: str) -> dict:
        return await self._call("/qc", {"clip": os.path.abspath(clip)})

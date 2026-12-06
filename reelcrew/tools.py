# reelcrew/tools.py  (adapters — swap in Veo/Runway/Kling/ElevenLabs/Suno)
from typing import Protocol

from .core import ShotStatus

class ImageModel(Protocol):
    async def still(self, *, prompt: str, seed: int, aspect: str) -> str: ...

class VideoModel(Protocol):
    async def animate(self, *, image: str, prompt: str, negative: str,
                      duration: float, seed: int) -> str: ...

class TTS(Protocol):
    async def say(self, *, text: str, voice: str, out: str) -> str: ...

class MusicGen(Protocol):
    async def score(self, *, mood: str, duration: float) -> str: ...


class FFmpegRenderer:
    """EDL -> final cut, with VO/music mix and burned-in captions."""

    async def render(self, p) -> str:
        import subprocess, tempfile, os
        d = tempfile.mkdtemp()
        listing = os.path.join(d, "concat.txt")
        with open(listing, "w") as f:
            for s in p.shots:
                if s.status is ShotStatus.APPROVED:
                    f.write(f"file '{os.path.abspath(s.clip)}'\n")
        out = os.path.join(d, "final.mp4")
        filt = ("[1:a]volume=1.0[vo];"
                "[2:a]volume=0.12[m];"
                "[vo][m]amix=inputs=2:duration=first:dropout_transition=0[a]")
        subprocess.run([
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", listing,
            "-i", p.vo_path, "-i", p.music_path,
            "-filter_complex", filt, "-map", "0:v", "-map", "[a]",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-shortest", out,
        ], check=True, capture_output=True)
        return out

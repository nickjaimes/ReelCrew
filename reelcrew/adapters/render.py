# reelcrew/adapters/render.py
class FFmpegRenderer:
    def render(self, project) -> str:
        import subprocess, tempfile, os
        d = tempfile.mkdtemp()
        concat = os.path.join(d, "concat.txt")
        approved = [s for s in project.shots if s.status.value == "approved"]
        with open(concat, "w") as f:
            for s in approved:
                f.write(f"file '{os.path.abspath(s.clip)}'\n")
        out = os.path.join(d, "final.mp4")
        # VO full level, music ducked to 12%, mixed and trimmed to video length.
        fc = (
            "[1:a]volume=1.0[vo];"
            "[2:a]volume=0.12,aloop=loop=-1:size=2e+09[m];"
            "[vo][m]amix=inputs=2:duration=first:dropout_transition=0[a]"
        )
        subprocess.run([
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0", "-i", concat,
            "-i", project.vo_path,
            "-i", project.music_path,
            "-filter_complex", fc,
            "-map", "0:v", "-map", "[a]",
            "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest", out,
        ], check=True, capture_output=True)
        return out

# reelcrew/adapters/suno.py
class SunoV6:
    """Suno v6 via a provider API. Billed per request (~$0.06–0.18)."""
    def __init__(self, api_key: str, base_url: str):
        self.key, self.base = api_key, base_url.rstrip("/")

    async def score(self, *, mood: str, duration: float) -> str:
        import httpx
        async with httpx.AsyncClient(timeout=120) as c:
            r = await c.post(
                f"{self.base}/v1/music/generate",
                headers={"Authorization": f"Bearer {self.key}"},
                json={
                    "prompt": mood,
                    "make_instrumental": True,
                    "model": "suno-v6",
                    "duration": int(min(duration, 240)),
                },
            )
            r.raise_for_status()
            task = r.json()["task_id"]
            for _ in range(40):
                await asyncio.sleep(3)
                s = await c.get(
                    f"{self.base}/v1/music/{task}",
                    headers={"Authorization": f"Bearer {self.key}"},
                )
                d = s.json()
                if d["status"] == "complete":
                    return d["audio_url"]
                if d["status"] == "failed":
                    raise RuntimeError("Suno generation failed")
        raise TimeoutError("Suno timeout")

# reelcrew/adapters/runway.py
class RunwayGen4Turbo:
    """Runway Gen-4 Turbo. 5 or 10s, 720p. ~$0.25 per 5s / $0.50 per 10s."""
    def __init__(self, api_key: str):
        self.key = api_key

    async def animate(self, *, image: str, prompt: str, negative: str,
                      duration: float, seed: int) -> str:
        import httpx
        async with httpx.AsyncClient(timeout=120) as c:
            r = await c.post(
                "https://api.dev.runwayml.com/v1/image_to_video",
                headers={
                    "Authorization": f"Bearer {self.key}",
                    "X-Runway-Version": "2024-11-06",
                },
                json={
                    "model": "gen4_turbo",
                    "promptImage": image,
                    "promptText": prompt,
                    "ratio": "1280:720",
                    "duration": 5 if duration <= 5 else 10,
                    "seed": seed,
                },
            )
            r.raise_for_status()
            task = r.json()["id"]
            for _ in range(40):
                await asyncio.sleep(3)
                s = await c.get(
                    f"https://api.dev.runwayml.com/v1/tasks/{task}",
                    headers={"Authorization": f"Bearer {self.key}"},
                )
                d = s.json()
                if d["status"] == "SUCCEEDED":
                    return d["output"][0]
                if d["status"] in ("FAILED", "CANCELLED"):
                    raise RuntimeError(f"Runway task {d['status']}")
        raise TimeoutError("Runway task timeout")

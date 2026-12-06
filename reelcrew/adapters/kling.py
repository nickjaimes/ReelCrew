# reelcrew/adapters/kling.py
class Kling4Model:
    """Kling 4.0 on fal. $0.235/s at 1080p, $0.157/s at 720p."""
    def __init__(self, fal_key: str, resolution: str = "720p"):
        self.key, self.res = fal_key, resolution

    async def animate(self, *, image: str, prompt: str, negative: str,
                      duration: float, seed: int) -> str:
        import fal_client
        result = await fal_client.subscribe_async(
            "fal-ai/kling-video/v4/image-to-video",
            arguments={
                "prompt": prompt,
                "negative_prompt": negative,
                "image_url": image,
                "duration": str(int(duration)),
                "cfg_scale": 0.5,
                "seed": seed,
            },
            with_logs=False,
        )
        return result["video"]["url"]

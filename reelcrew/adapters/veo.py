# reelcrew/adapters/veo.py
import asyncio, httpx

class Veo3Model:
    """Google Veo 3 via Gemini API / Vertex AI. Native audio, 8s max per clip."""
    def __init__(self, api_key: str, model: str = "veo-3.0-generate-preview"):
        self.key, self.model = api_key, model
        self.base = "https://generativelanguage.googleapis.com/v1beta"

    async def animate(self, *, image: str, prompt: str, negative: str,
                      duration: float, seed: int) -> str:
        duration = 4 if duration <= 4 else (6 if duration <= 6 else 8)
        body = {
            "instances": [{
                "prompt": prompt,
                "negativePrompt": negative,
                "image": {"bytesBase64Encoded": image},
            }],
            "parameters": {
                "aspectRatio": "16:9",
                "durationSeconds": duration,
                "sampleCount": 1,
                "personGeneration": "allow_adult",
            },
        }
        async with httpx.AsyncClient(timeout=180) as c:
            r = await c.post(
                f"{self.base}/models/{self.model}:predictLongRunning",
                headers={"x-goog-api-key": self.key},
                json=body,
            )
            r.raise_for_status()
            op = r.json()["name"]
            for _ in range(60):
                await asyncio.sleep(5)
                s = await c.get(
                    f"{self.base}/{op}",
                    headers={"x-goog-api-key": self.key},
                )
                s.raise_for_status()
                data = s.json()
                if data.get("done"):
                    return data["response"]["videos"][0]["uri"]
        raise TimeoutError("Veo operation did not complete")

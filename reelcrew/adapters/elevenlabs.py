# reelcrew/adapters/elevenlabs.py
class ElevenV3:
    """ElevenLabs v3. Billed per character. ~$0.08–0.15/1K chars."""
    def __init__(self, api_key: str, default_voice: str = "JBFqnCBsd6RMkjVDRZzb"):
        self.key, self.voice = api_key, default_voice

    async def say(self, *, text: str, voice: str | None = None, out: str) -> str:
        from openai import AsyncOpenAI
        client = AsyncOpenAI(
            base_url="https://api.elevenlabs.io/v1",
            api_key=self.key,
        )
        async with client.audio.speech.with_streaming_response.create(
            model="eleven_v3",
            voice=voice or self.voice,
            input=text,
            response_format="mp3",
            voice_settings={
                "stability": 0.5,          # lower = more expressive
                "similarity_boost": 0.75,
                "style": 0.0,
                "use_speaker_boost": True,
                "speed": 1.0,
            },
        ) as resp:
            await resp.stream_to_file(out)
        return out

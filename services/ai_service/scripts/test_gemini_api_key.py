import asyncio
import os
import sys
from dotenv import load_dotenv
from google import genai
load_dotenv()


async def main() -> int:
    api_key = os.getenv("GEMINI_API_KEY")
    model = os.getenv("GEMINI_EMBEDDING_MODEL", "gemini-embedding-001")

    if not api_key:
        print("GEMINI_API_KEY is not set")
        return 2

    client = genai.Client(api_key=api_key)

    try:
        response = await client.aio.models.embed_content(
            model=model,
            contents="Cartord API key connectivity test",
        )
        values = getattr(response.embeddings[0], "values", None)
        print(f"Gemini API key is valid; received {len(values or [])} embedding values")
        return 0
    except Exception as exc:  # noqa: BLE001 - diagnostic script should show API errors
        print(f"Gemini API request failed: {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))

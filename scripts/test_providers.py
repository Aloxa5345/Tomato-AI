"""
Quick provider test — runs without Postgres/Redis.
Tests both OpenAI and Anthropic directly using keys from .env
"""
import asyncio
import os
import sys
from pathlib import Path

# Load .env manually
env_path = Path(__file__).parent.parent / ".env"
for line in env_path.read_text().splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())

OPENAI_KEY    = os.environ.get("OPENAI_API_KEY", "")
ANTHROPIC_KEY = os.environ.get("ANTHROPIC_API_KEY", "")


async def test_openai():
    if not OPENAI_KEY or OPENAI_KEY == "your-openai-key-here":
        print("  SKIP  OpenAI — no key set")
        return False
    from openai import AsyncOpenAI
    client = AsyncOpenAI(api_key=OPENAI_KEY)
    try:
        resp = await client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": "Reply with exactly: OPENAI_OK"}],
            max_tokens=10,
        )
        answer = resp.choices[0].message.content.strip()
        ok = "OPENAI_OK" in answer
        print(f"  {'OK  ' if ok else 'FAIL'} OpenAI  → '{answer}' | "
              f"tokens: {resp.usage.total_tokens} | "
              f"model: {resp.model}")
        return ok
    except Exception as e:
        print(f"  FAIL OpenAI  → {type(e).__name__}: {e}")
        return False


async def test_anthropic():
    if not ANTHROPIC_KEY or ANTHROPIC_KEY == "your-anthropic-key-here":
        print("  SKIP  Anthropic — no key set")
        return False
    import anthropic
    client = anthropic.AsyncAnthropic(api_key=ANTHROPIC_KEY)
    try:
        resp = await client.messages.create(
            model="claude-3-haiku-20240307",
            max_tokens=10,
            messages=[{"role": "user", "content": "Reply with exactly: ANTHROPIC_OK"}],
        )
        answer = resp.content[0].text.strip()
        ok = "ANTHROPIC_OK" in answer
        print(f"  {'OK  ' if ok else 'FAIL'} Anthropic → '{answer}' | "
              f"tokens: {resp.usage.input_tokens}+{resp.usage.output_tokens} | "
              f"model: {resp.model}")
        return ok
    except Exception as e:
        print(f"  FAIL Anthropic → {type(e).__name__}: {e}")
        return False


async def test_openai_stream():
    if not OPENAI_KEY or OPENAI_KEY == "your-openai-key-here":
        return False
    from openai import AsyncOpenAI
    client = AsyncOpenAI(api_key=OPENAI_KEY)
    try:
        chunks = []
        stream = await client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": "Count: 1,2,3"}],
            max_tokens=20, stream=True,
        )
        async for chunk in stream:
            if chunk.choices and chunk.choices[0].delta.content:
                chunks.append(chunk.choices[0].delta.content)
        text = "".join(chunks)
        ok = len(text) > 0
        print(f"  {'OK  ' if ok else 'FAIL'} OpenAI stream → '{text[:40]}'")
        return ok
    except Exception as e:
        print(f"  FAIL OpenAI stream → {e}")
        return False


async def main():
    print("\n=== Tomato AI — Provider Connection Test ===\n")
    r1 = await test_openai()
    r2 = await test_anthropic()
    r3 = await test_openai_stream()

    passed = sum([r1, r2, r3])
    total  = sum([bool(OPENAI_KEY and OPENAI_KEY != "your-openai-key-here"),
                  bool(ANTHROPIC_KEY and ANTHROPIC_KEY != "your-anthropic-key-here"),
                  bool(OPENAI_KEY and OPENAI_KEY != "your-openai-key-here")])

    print(f"\n  {passed}/{total} tests passed")
    if passed == total and total > 0:
        print("  ✓ Both providers working — ready to run the full gateway\n")
    elif total == 0:
        print("  ✗ No keys found in .env\n")
    else:
        print("  ✗ Some providers failed — check the errors above\n")
    return passed == total


if __name__ == "__main__":
    ok = asyncio.run(main())
    sys.exit(0 if ok else 1)

"""
MIRA Backend - Manual Live AI Provider Verification Script
Usage:
  python manual_test_ai.py --provider groq --api-key <YOUR_KEY> [--model llama-3.3-70b-versatile]
  python manual_test_ai.py --provider gemini --api-key <YOUR_KEY> [--model gemini-2.0-flash]
  python manual_test_ai.py --provider openrouter --api-key <YOUR_KEY>
"""
import sys
import os
import asyncio
import argparse

# Ensure backend root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.services.ai.provider_factory import AIProviderFactory
from app.services.ai.system_prompt import get_system_prompt


async def run_manual_test(provider_name: str, api_key: str, model: str = None, message: str = "Hello MIRA, introduce yourself in one sentence."):
    print("=" * 60)
    print(f"Testing Provider: {provider_name.upper()}")
    print("=" * 60)

    try:
        adapter = AIProviderFactory.get_provider(
            provider=provider_name,
            api_key=api_key,
            model=model,
        )
        print(f"Instantiated Adapter: {adapter.__class__.__name__}")
        print(f"Target Model: {adapter.model}")

        print("\n1. Testing live connectivity...")
        conn_res = await adapter.test_connection()
        print(f"   [SUCCESS] Latency: {conn_res['latency_ms']}ms")
        print(f"   Message: {conn_res['message']}")

        print(f"\n2. Generating test response for: '{message}'")
        system_prompt = get_system_prompt()
        res = await adapter.generate_response(
            messages=[{"role": "user", "content": message}],
            system_prompt=system_prompt,
        )
        print("\n--- MIRA Response ---")
        print(res.text)
        print("---------------------")
        print(f"Usage: {res.usage}")
        print("\n[PASSED] Provider verified successfully!")

    except Exception as e:
        print(f"\n[FAILED] Error: {e}")


def main():
    parser = argparse.ArgumentParser(description="Test live AI provider connectivity for MIRA.")
    parser.add_argument("--provider", required=True, choices=["groq", "gemini", "openrouter"], help="Provider name")
    parser.add_argument("--api-key", required=True, help="Your personal API key")
    parser.add_argument("--model", default=None, help="Optional model identifier override")
    parser.add_argument("--message", default="Hello MIRA, please introduce yourself in English, Hindi, and Telugu in one short sentence.", help="User prompt")

    args = parser.parse_args()
    asyncio.run(run_manual_test(args.provider, args.api_key, args.model, args.message))


if __name__ == "__main__":
    main()

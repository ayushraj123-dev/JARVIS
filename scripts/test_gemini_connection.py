"""Isolated Gemini 4 Hydrogen smoke & feature-by-feature diagnostic script.

Retrieves the Gemini API key securely from Windows Credential Manager (keyring)
and never prints or logs the API key or Authorization headers.
"""

from __future__ import annotations

import sys
from pathlib import Path

_SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

import google.genai as genai_pkg  # noqa: E402
from google import genai  # noqa: E402

from jarvis.core.constants import DEFAULT_GEMINI_MODEL, PROVIDER_GEMINI  # noqa: E402
from jarvis.utils.security import get_api_key, redact_secrets  # noqa: E402


def _print_exc(exc: Exception, api_key: str) -> None:
    status_code = getattr(exc, "status_code", getattr(exc, "code", "N/A"))
    body = getattr(exc, "body", None)
    resp = getattr(exc, "response", None)
    headers = getattr(resp, "headers", {}) if resp is not None else {}
    req_id = headers.get("x-goog-request-id") or headers.get("x-request-id") or "N/A"
    msg = redact_secrets(str(exc), [api_key])
    body_safe = redact_secrets(repr(body), [api_key]) if body is not None else "N/A"
    print(f"  EXCEPTION TYPE : {type(exc).__name__}")
    print(f"  HTTP STATUS    : {status_code}")
    print(f"  REQUEST ID     : {req_id}")
    print(f"  MESSAGE        : {msg}")
    print(f"  BODY           : {body_safe}")


def main() -> int:
    api_key = get_api_key(PROVIDER_GEMINI)
    print(f"google-genai version: {getattr(genai_pkg, '__version__', 'unknown')}")
    print(f"model: {DEFAULT_GEMINI_MODEL}")
    if not api_key:
        print("FAIL: No Gemini API key found in Windows Credential Manager.")
        return 1

    client = genai.Client(api_key=api_key)

    # PHASE 3: Minimal smoke test (no history, no system_instruction, no generation_config, no stream)
    print("\n--- PHASE 3: Minimal Smoke Test ---")
    try:
        response = client.interactions.create(
            model=DEFAULT_GEMINI_MODEL,
            input="Reply with exactly: JARVIS ONLINE",
        )
        print("PASS:", repr(getattr(response, "output_text", None)))
    except Exception as exc:
        print("FAIL:")
        _print_exc(exc, api_key)
        return 1

    # PHASE 4: Feature-by-feature isolation
    tests: list[tuple[str, dict]] = [
        (
            "Test A: Basic text generation",
            {"model": DEFAULT_GEMINI_MODEL, "input": "Say hello in one sentence."},
        ),
        (
            "Test B: JARVIS system instructions",
            {
                "model": DEFAULT_GEMINI_MODEL,
                "input": "Hello",
                "system_instruction": "You are JARVIS, a concise AI assistant.",
            },
        ),
        (
            "Test C: Single-turn TurnParam list",
            {
                "model": DEFAULT_GEMINI_MODEL,
                "input": [{"role": "user", "content": "Hello"}],
                "system_instruction": "You are JARVIS.",
            },
        ),
        (
            "Test D: Multi-turn conversation context",
            {
                "model": DEFAULT_GEMINI_MODEL,
                "input": [
                    {"role": "user", "content": "My name is Ayush."},
                    {"role": "model", "content": "Hello Ayush."},
                    {"role": "user", "content": "What is my name?"},
                ],
                "system_instruction": "You are JARVIS.",
            },
        ),
        (
            "Test E1: generation_config with thinking_level='low' + max_output_tokens",
            {
                "model": DEFAULT_GEMINI_MODEL,
                "input": "Hello",
                "generation_config": {"thinking_level": "low", "max_output_tokens": 128},
            },
        ),
        (
            "Test E2: store=False + generation_config",
            {
                "model": DEFAULT_GEMINI_MODEL,
                "input": "Hello",
                "generation_config": {"thinking_level": "low", "max_output_tokens": 128},
                "store": False,
            },
        ),
        (
            "Test F: Structured JSON output",
            {
                "model": DEFAULT_GEMINI_MODEL,
                "input": "Open Chrome",
                "system_instruction": "Classify intent into JSON.",
                "generation_config": {"thinking_level": "low", "max_output_tokens": 256},
                "response_format": {
                    "type": "object",
                    "properties": {
                        "intent": {"type": "string"},
                        "target": {"type": ["string", "null"]},
                    },
                    "required": ["intent"],
                },
            },
        ),
        (
            "Test G: Streaming",
            {
                "model": DEFAULT_GEMINI_MODEL,
                "input": "Count 1 to 3.",
                "generation_config": {"thinking_level": "low", "max_output_tokens": 128},
                "stream": True,
            },
        ),
    ]

    for name, kwargs in tests:
        print(f"\n--- {name} ---")
        try:
            res = client.interactions.create(**kwargs)
            if kwargs.get("stream"):
                chunks = []
                for ev in res:
                    if getattr(ev, "event_type", None) == "step.delta":
                        delta = getattr(ev, "delta", None)
                        if delta is not None and getattr(delta, "type", None) == "text":
                            chunks.append(getattr(delta, "text", "") or "")
                print("PASS:", repr("".join(chunks)))
            else:
                print("PASS:", repr(getattr(res, "output_text", None)))
        except Exception as exc:
            print("FAIL:")
            _print_exc(exc, api_key)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

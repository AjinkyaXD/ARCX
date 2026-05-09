#!/usr/bin/env python3
"""
test_ollama.py — Test script for ARCX Ollama integration.
"""

import sys
import os

# Add ARCX to path
sys.path.insert(0, os.path.dirname(__file__))

from config import settings
from ai.router import AIRouter

def test_ollama_integration():
    print("🧪 Testing ARCX Ollama Integration with Model Selection")
    print("=" * 55)

    # Check settings
    print(f"AI Backend: {settings.AI_BACKEND}")
    print(f"Ollama URL: {settings.OLLAMA_BASE_URL}")
    print(f"Light Model: {settings.OLLAMA_MODEL_LIGHT}")
    print(f"Medium Model: {settings.OLLAMA_MODEL_MEDIUM}")
    print(f"Heavy Model: {settings.OLLAMA_MODEL_HEAVY}")
    print(f"Confidence Thresholds: Light<{settings.AI_LIGHT_THRESHOLD}, Medium<{settings.AI_MEDIUM_THRESHOLD}, Heavy<{settings.AI_HEAVY_THRESHOLD}")
    print()

    # Test router initialization
    try:
        router = AIRouter()
        print("✅ AIRouter initialized successfully")
    except Exception as e:
        print(f"❌ Failed to initialize AIRouter: {e}")
        return

    # Test Ollama backends
    backends = [
        ("Light", router._ollama_light),
        ("Medium", router._ollama_medium),
        ("Heavy", router._ollama_heavy)
    ]

    for name, backend in backends:
        if backend:
            print(f"✅ {name} Ollama backend loaded (model: {backend.model})")
        else:
            print(f"❌ {name} Ollama backend not loaded")

    print()

    # Test commands with different complexity levels
    test_commands = [
        ("open chrome", "High confidence - should use rules"),
        ("take a screenshot", "High confidence - should use rules"),
        ("write a haiku about artificial intelligence", "Medium confidence - should use HEAVY model"),
        ("please analyze this complex mathematical equation x squared plus y squared equals z squared", "Complex math - should use AI"),
        ("how does machine learning differ from traditional programming", "Technical question - should use AI"),
        ("create a recipe for chocolate chip cookies with detailed instructions", "Creative task - should use AI"),
    ]

    for cmd, description in test_commands:
        print(f"🗣️  Testing: '{cmd}'")
        print(f"   Expected: {description}")
        try:
            result = router.process(cmd)
            print(f"   🤖 Result: {result}")
        except Exception as e:
            print(f"   ❌ Error: {e}")
        print()

if __name__ == "__main__":
    test_ollama_integration()
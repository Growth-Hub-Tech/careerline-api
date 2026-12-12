"""The one way into an LLM: app/ai/gateway.py (run_task, stream_task, embed, is_available).

Business code never imports app/ai/providers, never picks a model or a key, and never sees a
provider's exceptions: tests/test_architecture.py enforces it.
"""

"""The LLM API (any OpenAI-compatible endpoint, e.g. SoCLaaS).

    errors    LLMError
    settings  endpoint settings (URL, key, timeout) and per-call sampling parameters
    http      JSON over HTTPS with retries and key redaction
    client    chat completions -> Completion (text, reasoning, usage, latency)
    models    GET /models -> ModelInfo catalogue (chat filter, aliases, pricing)
"""

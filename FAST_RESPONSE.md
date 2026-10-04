# Fast response configuration

This build prioritizes OCR latency while preserving the 640x480 camera capture and no post-capture image filtering/resizing.

- Vision model: `openai/gpt-5.4-nano`
- Provider preference: OpenAI first
- Service tier: `priority`
- Reasoning: disabled
- Maximum output: 96 tokens
- Request timeout: 5 seconds

OpenRouter currently describes GPT-5.4 nano as a speed-oriented image-capable model and lists low-latency provider performance. Actual end-to-end time still depends on network and provider load.

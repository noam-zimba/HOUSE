"""Model name constants, so you never have to look up the exact string again.

All go through OpenRouter (need OPENROUTER_API_KEY in .env).
Prices are $ per 1M tokens (input / output), checked on OpenRouter 2026-12-05.
Full list + current prices: https://openrouter.ai/models

To add a model: copy its ID from the website and put "openrouter/" in front.
"""

_OR = "openrouter/"

# --- OpenAI ---
GPT_4O_MINI = _OR + "openai/gpt-4o-mini"            # 0.15 / 0.60   cheap, reliable baseline
GPT_4_1_MINI = _OR + "openai/gpt-4.1-mini"          # 0.40 / 1.60
GPT_5_MINI = _OR + "openai/gpt-5-mini"              # 0.25 / 2.00
GPT_5_NANO = _OR + "openai/gpt-5-nano"              # 0.05 / 0.40   very cheap
GPT_5_4_MINI = _OR + "openai/gpt-5.4-mini"          # 0.75 / 4.50
GPT_5_5 = _OR + "openai/gpt-5.5"                    # 5.00 / 30.00  strong, expensive

# --- Anthropic (Claude) ---
CLAUDE_HAIKU_5_5 = _OR + "anthropic/claude-haiku-5.5"    # 0.10 / 0.50   cheap
CLAUDE_HAIKU_4_5 = _OR + "anthropic/claude-haiku-4.5"    # 1.00 / 5.00
CLAUDE_SONNET_5_5 = _OR + "anthropic/claude-sonnet-5.5"  # 2.00 / 10.00
CLAUDE_OPUS_5_5 = _OR + "anthropic/claude-opus-5.5"      # 4.00 / 20.00  strong, expensive

# --- Google (Gemini) ---
GEMINI_2_5_FLASH_LITE = _OR + "google/gemini-2.5-flash-lite"  # 0.10 / 0.40  cheap
GEMINI_3_1_FLASH_LITE = _OR + "google/gemini-3.1-flash-lite"  # 0.25 / 1.50
GEMINI_3_7_FLASH = _OR + "google/gemini-3.7-flash"            # 0.75 / 3.75

# --- Open-weight models ---
LLAMA_3_3_70B = _OR + "meta-llama/llama-3.3-70b-instruct"  # 0.59 / 0.79
LLAMA_4_MAVERICK = _OR + "meta-llama/llama-4-maverick"     # 0.35 / 1.00
DEEPSEEK_V3_2 = _OR + "deepseek/deepseek-v3.2"             # 0.26 / 0.80
QWEN_3_7_FLASH = _OR + "qwen/qwen3.7-flash"                # 0.03 / 0.13  very cheap
MISTRAL_SMALL = _OR + "mistralai/mistral-small-2603"       # 0.15 / 0.60
DEEPSEEK_V4_1_FLASH_1017 = _OR + "deepseek/deepseek-v4.1-flash-1017" #0.02 / 0.2
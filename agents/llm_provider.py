"""Optional LLM provider — lazy-loads Anthropic or OpenAI when API key is present."""

import os
import logging

log = logging.getLogger(__name__)

_provider_cache = None
_checked = False


def get_llm_provider():
    """Return (provider_name, client) or None if no API key is set."""
    global _provider_cache, _checked
    if _checked:
        return _provider_cache
    _checked = True

    # Try Anthropic first
    if os.environ.get('ANTHROPIC_API_KEY'):
        try:
            import anthropic
            _provider_cache = ('anthropic', anthropic.Anthropic())
            log.info("LLM provider: Anthropic Claude")
            return _provider_cache
        except ImportError:
            log.warning("ANTHROPIC_API_KEY set but 'anthropic' package not installed")

    # Fall back to OpenAI
    if os.environ.get('OPENAI_API_KEY'):
        try:
            import openai
            _provider_cache = ('openai', openai.OpenAI())
            log.info("LLM provider: OpenAI")
            return _provider_cache
        except ImportError:
            log.warning("OPENAI_API_KEY set but 'openai' package not installed")

    log.info("No LLM API key found — agents will use rule-based mode")
    return None


def is_llm_available() -> bool:
    """Check if an LLM provider is configured."""
    return get_llm_provider() is not None


def get_provider_name() -> str:
    """Return the active provider name or 'none'."""
    p = get_llm_provider()
    return p[0] if p else 'none'


def generate_response(system_prompt: str, messages: list, max_tokens: int = 1024) -> str:
    """Send a chat completion request to the configured LLM provider.

    Returns the assistant's response text, or raises on failure.
    """
    provider = get_llm_provider()
    if not provider:
        raise RuntimeError("No LLM provider available")

    name, client = provider

    if name == 'anthropic':
        resp = client.messages.create(
            model='claude-sonnet-4-20250514',
            system=system_prompt,
            messages=messages,
            max_tokens=max_tokens,
        )
        return resp.content[0].text

    if name == 'openai':
        full_messages = [{'role': 'system', 'content': system_prompt}] + messages
        resp = client.chat.completions.create(
            model='gpt-4o-mini',
            messages=full_messages,
            max_tokens=max_tokens,
        )
        return resp.choices[0].message.content

    raise RuntimeError(f"Unknown provider: {name}")


def reset():
    """Reset the provider cache (useful for testing or key rotation)."""
    global _provider_cache, _checked
    _provider_cache = None
    _checked = False

import pytest

from mini_agent.llm.anthropic_client import AnthropicClient
from mini_agent.llm.openai_client import OpenAIClient
from mini_agent.retry import RetryConfig, RetryExhaustedError, async_retry


async def test_disabled_retry_calls_function_once_and_reraises():
    calls = 0

    @async_retry(RetryConfig(enabled=False, max_retries=3, initial_delay=0))
    async def fail():
        nonlocal calls
        calls += 1
        raise ValueError("boom")

    with pytest.raises(ValueError, match="boom"):
        await fail()
    assert calls == 1


async def test_enabled_retry_still_retries_until_exhausted():
    calls = 0

    @async_retry(RetryConfig(enabled=True, max_retries=2, initial_delay=0))
    async def fail():
        nonlocal calls
        calls += 1
        raise ValueError("boom")

    with pytest.raises(RetryExhaustedError):
        await fail()
    assert calls == 3


def test_negative_max_retries_is_rejected():
    with pytest.raises(ValueError, match="max_retries"):
        RetryConfig(max_retries=-1)


def test_sdk_level_retries_are_disabled():
    # The provider SDKs retry twice by default. Mini-Agent already retries
    # through async_retry, so leaving the SDK default in place makes a
    # disabled retry config still send three requests for one call.
    openai_client = OpenAIClient(api_key="test", retry_config=RetryConfig(enabled=False))
    anthropic_client = AnthropicClient(api_key="test", retry_config=RetryConfig(enabled=False))
    assert openai_client.client.max_retries == 0
    assert anthropic_client.client.max_retries == 0

import json
import urllib.error

import pytest

from app.services.common.llm_provider import (
    DiagnosisReportContext,
    OpenAICompatibleLLMProvider,
    RuleLLMProvider,
)


@pytest.mark.asyncio
async def test_rule_provider_asks_for_missing_fields():
    provider = RuleLLMProvider()

    message = await provider.generate_agent_reply(
        intent="slow_http_api",
        required_fields=["target_url"],
    )

    assert "URL" in message
    assert "补充" in message


@pytest.mark.asyncio
async def test_rule_provider_uses_fallback_report():
    provider = RuleLLMProvider()
    context = DiagnosisReportContext(
        target_url="http://app:8001/api/v1/config/health",
        overall_status="healthy",
        results=[{"tool": "http_check", "status": "success", "summary": "HTTP 200"}],
        fallback_report="总体状态：正常",
    )

    message = await provider.generate_diagnosis_report(context)

    assert "总体状态：正常" in message


@pytest.mark.asyncio
async def test_openai_provider_falls_back_when_api_key_missing():
    provider = OpenAICompatibleLLMProvider(
        api_key="",
        base_url="https://example.com/v1",
        model="demo",
    )

    message = await provider.generate_diagnosis_report(
        DiagnosisReportContext(
            target_url="http://app:8001/api/v1/config/health",
            overall_status="warning",
            results=[],
            fallback_report="规则报告",
        )
    )

    assert message == "规则报告"


@pytest.mark.asyncio
async def test_openai_provider_extracts_message_from_compatible_response(monkeypatch):
    captured = {}

    def fake_urlopen(request, timeout):
        captured["timeout"] = timeout
        captured["headers"] = dict(request.header_items())
        payload = json.dumps(
            {"choices": [{"message": {"content": "大模型报告"}}]}
        ).encode("utf-8")

        class Response:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def read(self):
                return payload

        return Response()

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    provider = OpenAICompatibleLLMProvider(
        api_key="key",
        base_url="https://example.com/v1",
        model="demo",
        timeout_seconds=3,
    )

    message = await provider.generate_diagnosis_report(
        DiagnosisReportContext(
            target_url="http://app:8001/api/v1/config/health",
            overall_status="healthy",
            results=[],
            fallback_report="规则报告",
        )
    )

    assert message == "大模型报告"
    assert captured["timeout"] == 3
    assert captured["headers"]["Authorization"] == "Bearer key"


@pytest.mark.asyncio
async def test_openai_provider_falls_back_on_request_error(monkeypatch):
    def fake_urlopen(request, timeout):
        raise urllib.error.URLError("network down")

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    provider = OpenAICompatibleLLMProvider(
        api_key="key",
        base_url="https://example.com/v1",
        model="demo",
    )

    message = await provider.generate_diagnosis_report(
        DiagnosisReportContext(
            target_url="http://app:8001/api/v1/config/health",
            overall_status="unhealthy",
            results=[],
            fallback_report="规则报告",
        )
    )

    assert message == "规则报告"

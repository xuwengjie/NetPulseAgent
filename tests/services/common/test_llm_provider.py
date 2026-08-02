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
async def test_openai_provider_builds_non_template_report_prompt(monkeypatch):
    captured = {}

    def fake_urlopen(request, timeout):
        captured["body"] = json.loads(request.data.decode("utf-8"))
        payload = json.dumps(
            {"choices": [{"message": {"content": "这次检查没看到故障证据。"}}]}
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
        base_url="https://api.deepseek.com",
        model="deepseek-chat",
    )

    await provider.generate_diagnosis_report(
        DiagnosisReportContext(
            target_url="http://app:8001/api/v1/config/health",
            overall_status="healthy",
            results=[
                {"tool": "http_check", "status": "success", "summary": "HTTP 200"},
                {
                    "tool": "docker_status",
                    "status": "success",
                    "summary": "Docker 服务 app 正在运行",
                },
            ],
            fallback_report="关键发现：\n- HTTP 200\n可能原因：\n- 当前关键检测项未发现明显异常。",
        )
    )

    prompt = captured["body"]["messages"][1]["content"]
    system_prompt = captured["body"]["messages"][0]["content"]

    assert "不要照抄本地规则报告" in system_prompt
    assert "健康确认" in prompt
    assert "总体状态：正常" in prompt
    assert "可能原因：\n- 当前关键检测项未发现明显异常" not in prompt


@pytest.mark.asyncio
async def test_openai_provider_generates_agent_reply_with_message_and_model(
    monkeypatch,
):
    captured = {}

    def fake_urlopen(request, timeout):
        captured["timeout"] = timeout
        captured["headers"] = dict(request.header_items())
        captured["body"] = json.loads(request.data.decode("utf-8"))
        payload = json.dumps(
            {"choices": [{"message": {"content": "我是 deepseek-chat，由 NetPulse 调用。"}}]}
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
        base_url="https://api.deepseek.com",
        model="deepseek-chat",
        timeout_seconds=3,
    )

    message = await provider.generate_agent_reply(
        intent="unknown",
        required_fields=["target_url"],
        message="你是什么模型",
    )

    assert "deepseek" in message.lower()
    assert captured["timeout"] == 3
    assert captured["headers"]["Authorization"] == "Bearer key"
    assert captured["body"]["model"] == "deepseek-chat"
    assert "你是什么模型" in captured["body"]["messages"][1]["content"]
    assert "deepseek-chat" in captured["body"]["messages"][1]["content"]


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


@pytest.mark.asyncio
async def test_openai_provider_agent_reply_falls_back_on_request_error(monkeypatch):
    def fake_urlopen(request, timeout):
        raise urllib.error.URLError("network down")

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    provider = OpenAICompatibleLLMProvider(
        api_key="key",
        base_url="https://api.deepseek.com",
        model="deepseek-chat",
    )

    message = await provider.generate_agent_reply(
        intent="slow_http_api",
        required_fields=["target_url"],
        message="我的接口访问很慢",
    )

    assert "URL" in message

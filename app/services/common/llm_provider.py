import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

from starlette.concurrency import run_in_threadpool

from app.core.config import settings


@dataclass
class DiagnosisReportContext:
    target_url: str
    overall_status: str
    results: list[dict[str, Any]]
    fallback_report: str


class RuleLLMProvider:
    async def generate_agent_reply(
        self,
        intent: str,
        required_fields: list[str],
    ) -> str:
        if "target_url" in required_fields:
            return "我还需要目标 URL 才能开始诊断。请补充 HTTP 或 HTTPS 地址。"
        return "我还需要更多诊断信息，请补充目标地址或故障现象。"

    async def generate_diagnosis_report(self, context: DiagnosisReportContext) -> str:
        return context.fallback_report


class OpenAICompatibleLLMProvider:
    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str,
        timeout_seconds: int = 30,
        fallback: RuleLLMProvider | None = None,
    ):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.fallback = fallback or RuleLLMProvider()

    async def generate_agent_reply(
        self,
        intent: str,
        required_fields: list[str],
    ) -> str:
        return await self.fallback.generate_agent_reply(intent, required_fields)

    async def generate_diagnosis_report(self, context: DiagnosisReportContext) -> str:
        if not self.api_key or not self.base_url or not self.model:
            return await self.fallback.generate_diagnosis_report(context)

        try:
            return await run_in_threadpool(self._request_report, context)
        except (OSError, ValueError, KeyError, IndexError, urllib.error.URLError):
            return await self.fallback.generate_diagnosis_report(context)

    def _request_report(self, context: DiagnosisReportContext) -> str:
        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": "你是网络故障诊断助手，只根据给定诊断证据生成中文报告。",
                },
                {
                    "role": "user",
                    "content": self._build_prompt(context),
                },
            ],
            "temperature": 0.2,
        }
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
            data = json.loads(response.read().decode("utf-8"))
        return data["choices"][0]["message"]["content"].strip()

    @staticmethod
    def _build_prompt(context: DiagnosisReportContext) -> str:
        evidence = [
            {
                "tool": result.get("tool"),
                "status": result.get("status"),
                "summary": result.get("summary"),
            }
            for result in context.results[:8]
        ]
        return (
            f"目标: {context.target_url}\n"
            f"总体状态: {context.overall_status}\n"
            f"诊断证据: {json.dumps(evidence, ensure_ascii=False)}\n"
            f"规则报告: {context.fallback_report}\n"
            "请输出面向运维人员的简洁中文诊断报告，包含关键发现、可能原因和建议操作。"
        )


def get_llm_provider():
    if settings.LLM_PROVIDER == "openai_compatible":
        return OpenAICompatibleLLMProvider(
            api_key=settings.LLM_API_KEY,
            base_url=settings.LLM_BASE_URL,
            model=settings.LLM_MODEL,
            timeout_seconds=settings.LLM_TIMEOUT_SECONDS,
        )
    return RuleLLMProvider()

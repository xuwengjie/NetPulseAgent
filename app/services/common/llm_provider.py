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
        message: str | None = None,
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
        message: str | None = None,
    ) -> str:
        if not self.api_key or not self.base_url or not self.model:
            return await self.fallback.generate_agent_reply(
                intent,
                required_fields,
                message,
            )

        try:
            return await run_in_threadpool(
                self._request_agent_reply,
                intent,
                required_fields,
                message,
            )
        except (OSError, ValueError, KeyError, IndexError, urllib.error.URLError):
            return await self.fallback.generate_agent_reply(
                intent,
                required_fields,
                message,
            )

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
                    "content": (
                        "你是 NetPulse Agent 的值班网络诊断助手。"
                        "只根据给定诊断证据判断，不要编造未检测到的现象。"
                        "不要照抄本地规则报告，不要固定使用“总体状态、关键发现、可能原因、建议操作”这套模板。"
                        "像在工单里给运维同事说明现场情况一样，先给结论，再解释证据和下一步。"
                        "如果结果正常，不要强行写故障原因；如果结果异常，要给出最可能的优先排查方向。"
                    ),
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

    def _request_agent_reply(
        self,
        intent: str,
        required_fields: list[str],
        message: str | None,
    ) -> str:
        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "你是 NetPulse Agent 的网络故障诊断助手。"
                        "你可以自然回答用户关于模型、能力范围、使用方式的问题；"
                        "当诊断信息不足时，先回应用户问题，再追问缺失字段。"
                        "不要声称已经执行未授权命令，不要编造检测结果。"
                    ),
                },
                {
                    "role": "user",
                    "content": self._build_agent_reply_prompt(
                        intent,
                        required_fields,
                        message,
                    ),
                },
            ],
            "temperature": 0.3,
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

    def _build_agent_reply_prompt(
        self,
        intent: str,
        required_fields: list[str],
        message: str | None,
    ) -> str:
        missing_fields = "、".join(required_fields) if required_fields else "无"
        return (
            f"用户消息: {message or ''}\n"
            f"识别意图: {intent}\n"
            f"缺失字段: {missing_fields}\n"
            f"当前配置模型: {self.model}\n"
            "请用中文给出简洁自然的助手回复。"
            "如果用户问你是什么模型或有什么能力，要直接说明你是 NetPulse Agent 调用的大模型助手，"
            "并说明当前配置模型；如果仍缺少诊断目标，再顺带提醒补充目标 URL。"
        )

    @staticmethod
    def _build_prompt(context: DiagnosisReportContext) -> str:
        evidence = [
            {
                "tool": result.get("tool"),
                "status": result.get("status"),
                "summary": result.get("summary"),
                "data": result.get("data"),
                "error": result.get("error"),
            }
            for result in context.results[:8]
        ]
        status_label = OpenAICompatibleLLMProvider._status_label(
            context.overall_status
        )
        scene = (
            "健康确认"
            if context.overall_status == "healthy"
            else "故障诊断"
        )
        return (
            f"场景: {scene}\n"
            f"目标地址: {context.target_url}\n"
            f"总体状态：{status_label}\n"
            f"检测证据: {json.dumps(evidence, ensure_ascii=False)}\n"
            "请输出中文回复，要求：\n"
            "1. 开头用一句话直接说结论，避免只翻译状态码。\n"
            "2. 用自然语言串起证据链，说明你为什么这么判断。\n"
            "3. 正常场景重点说明“当前没看到故障证据”和“建议继续观察什么”。\n"
            "4. 异常场景按优先级给 2 到 4 个下一步动作，动作要具体到命令或检查点。\n"
            "5. 不要输出固定模板标题，不要复述原始 JSON。"
        )

    @staticmethod
    def _status_label(overall_status: str) -> str:
        return {
            "healthy": "正常",
            "warning": "警告",
            "unhealthy": "异常",
            "unknown": "未知",
        }.get(overall_status, overall_status)


def get_llm_provider():
    if settings.LLM_PROVIDER == "openai_compatible":
        return OpenAICompatibleLLMProvider(
            api_key=settings.LLM_API_KEY,
            base_url=settings.LLM_BASE_URL,
            model=settings.LLM_MODEL,
            timeout_seconds=settings.LLM_TIMEOUT_SECONDS,
        )
    return RuleLLMProvider()

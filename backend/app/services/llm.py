import ipaddress
import json
import os
import re
from typing import Dict, List
from urllib.parse import urlsplit

import httpx
from pydantic import ValidationError

from app.schemas.generation import GeneratedOutput


class LLMConfigurationError(RuntimeError):
    pass


class LLMProviderError(RuntimeError):
    pass


MODEL_PROFILES = (
    {
        "id": "gpt_62_sol",
        "name": "GPT-6.2 Sol",
        "provider": "OpenAI",
        "env_prefix": "LLM_PROFILE_GPT_62_SOL",
    },
    {
        "id": "claude_sonnet_55",
        "name": "Claude Sonnet 5.5",
        "provider": "Anthropic",
        "env_prefix": "LLM_PROFILE_CLAUDE_SONNET_55",
    },
    {
        "id": "gemini_4_neon",
        "name": "Gemini 4 Neon",
        "provider": "Google",
        "env_prefix": "LLM_PROFILE_GEMINI_4_NEON",
    },
    {
        "id": "qwen_38_flash",
        "name": "Qwen 3.8 Flash",
        "provider": "Alibaba",
        "env_prefix": "LLM_PROFILE_QWEN_38_FLASH",
    },
    {
        "id": "deepseek_v41_flash",
        "name": "DeepSeek V4.1 Flash",
        "provider": "DeepSeek",
        "env_prefix": "LLM_PROFILE_DEEPSEEK_V41_FLASH",
    },
)


def _is_local_endpoint(base_url: str) -> bool:
    try:
        parsed = urlsplit(base_url)
        hostname = parsed.hostname
    except ValueError:
        return False
    if parsed.scheme not in ("http", "https") or not hostname:
        return False
    if hostname.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(hostname).is_loopback
    except ValueError:
        return False


def _validate_profile_endpoint(profile, base_url, api_key, model):
    prefix = profile["env_prefix"]
    missing = []
    if not base_url:
        missing.append(prefix + "_BASE_URL")
    if not model:
        missing.append(prefix + "_MODEL")
    if base_url:
        try:
            parsed = urlsplit(base_url)
            endpoint_valid = (
                parsed.scheme in ("http", "https")
                and bool(parsed.netloc)
                and bool(parsed.hostname)
            )
            _ = parsed.port
        except ValueError:
            endpoint_valid = False
        if not endpoint_valid:
            raise LLMConfigurationError(
                "{} 的 API 地址必须是有效的 HTTP 或 HTTPS 地址。".format(
                    profile["name"]
                )
            )
    if base_url and not _is_local_endpoint(base_url) and not api_key:
        missing.append(prefix + "_API_KEY")
    if missing:
        raise LLMConfigurationError(
            "{} 尚未配置：{}".format(profile["name"], "、".join(missing))
        )


def _profile_settings(profile_id):
    profile = next(
        (item for item in MODEL_PROFILES if item["id"] == profile_id),
        None,
    )
    if profile is None:
        raise LLMConfigurationError("所选模型配置不存在。")
    prefix = profile["env_prefix"]
    base_url = os.getenv(prefix + "_BASE_URL", "").strip().rstrip("/")
    api_key = os.getenv(prefix + "_API_KEY", "").strip()
    model = os.getenv(prefix + "_MODEL", "").strip()
    _validate_profile_endpoint(profile, base_url, api_key, model)
    return base_url, api_key, model


def get_configured_models():
    configured = []
    for profile in MODEL_PROFILES:
        try:
            _profile_settings(profile["id"])
        except LLMConfigurationError:
            continue
        configured.append(
            {
                "id": profile["id"],
                "name": profile["name"],
                "provider": profile["provider"],
            }
        )
    return configured


def is_llm_configured() -> bool:
    return bool(get_configured_models())


def _completion(
    messages: List[Dict[str, str]],
    profile_id: str,
    max_tokens: int = 1800,
    response_format=None,
) -> str:
    base_url, api_key, model = _profile_settings(profile_id)
    headers = {}
    if api_key:
        headers["Authorization"] = "Bearer " + api_key
    request_data = {
        "model": model,
        "messages": messages,
        "temperature": 0.3,
        "max_tokens": max_tokens,
    }
    if profile_id == "deepseek_v41_flash":
        request_data["thinking"] = {"type": "disabled"}
    if response_format:
        request_data["response_format"] = response_format
    try:
        response = httpx.post(
            base_url + "/chat/completions",
            headers=headers,
            json=request_data,
            timeout=httpx.Timeout(90.0, connect=10.0),
        )
    except httpx.TimeoutException as error:
        raise LLMProviderError("模型服务响应超时，请稍后重试。") from error
    except httpx.RequestError as error:
        raise LLMProviderError("无法连接模型服务，请检查服务地址和网络。") from error

    if response.is_error:
        raise LLMProviderError(
            "模型服务请求失败（HTTP {}). 请检查模型配置、额度和服务状态。".format(
                response.status_code
            )
        )
    try:
        payload = response.json()
        choice = payload["choices"][0]
        content = choice["message"].get("content")
    except (ValueError, KeyError, IndexError, TypeError) as error:
        raise LLMProviderError("模型服务返回了无法识别的响应格式。") from error
    if not isinstance(content, str) or not content.strip():
        if choice.get("finish_reason") == "length":
            raise LLMProviderError("模型输出达到 Token 上限，未返回完整内容，请重试。")
        raise LLMProviderError("模型服务没有返回有效内容。")
    return content.strip()


def complete_text(system_prompt: str, user_prompt: str, profile_id: str) -> str:
    return _completion(
        [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        profile_id,
    )


def complete_generation(
    prompt: str,
    project_type: str,
    brief: str,
    product_scope: str,
    architecture: str,
    current_spec=None,
    profile_id: str = "gpt_62_sol",
) -> GeneratedOutput:
    system_prompt = """你是 Alex，负责生成可安全预览的 Web 应用方案。只返回一个 JSON 对象，不要 Markdown 或代码围栏。
JSON 必须符合以下结构：
{
  "summary": "本次生成摘要",
  "app_spec": {
    "title": "应用标题",
    "description": "应用描述",
    "navigation": ["导航项"],
    "theme": {"primary_color": "#7567e8"},
    "sections": [
      {"kind":"hero|metrics|cards|table|form|tabs|callout","title":"区块标题","description":"说明",
       "items":[{"title":"名称","description":"描述","value":"数值","label":"标签"}],
       "columns":["列名"],"rows":[["单元格"]],
       "fields":[{"name":"email","label":"邮箱","field_type":"text|email|select","placeholder":"提示","options":["选项"]}],
       "tabs":[{"title":"标签","content":"内容"}]}
    ]
  },
  "vue_source": "完整 Vue 单文件组件源码字符串"
}
section kind 必须使用上述白名单。请生成与用户具体需求匹配的内容，至少包含 3 个有意义的区块；表格/表单/标签页按需使用。不要生成脚本、远程资源、外部 API 调用或不受信任的可执行指令。源码仅用于展示和下载，不会在服务器执行。JSON 字符串中的换行和引号必须正确转义。"""
    user_prompt = (
        "应用类型：{0}\n用户需求：{1}\nMike 需求简报：{2}\n"
        "Emma 功能范围：{3}\nBob 架构建议：{4}\n当前规格（若有，修改时需在其基础上更新）：{5}"
    ).format(
        project_type,
        prompt,
        brief,
        product_scope,
        architecture,
        json.dumps(current_spec, ensure_ascii=False) if current_spec else "无（首次生成）",
    )
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]
    response_format = (
        {"type": "json_object"}
        if profile_id == "deepseek_v41_flash"
        else None
    )
    attempts = 2 if profile_id == "deepseek_v41_flash" else 1
    parsed = None
    last_json_error = None
    for attempt in range(attempts):
        if attempt:
            messages = [
                {
                    "role": "system",
                    "content": system_prompt
                    + "\n上一次输出格式无效。请只输出一个完整、严格有效的 JSON 对象，确保所有字符串正确转义。",
                },
                {"role": "user", "content": user_prompt},
            ]
        content = _completion(
            messages,
            profile_id,
            max_tokens=12000 if attempt else 6500,
            response_format=response_format,
        )
        content = re.sub(
            r"^```(?:json)?\s*|\s*```$",
            "",
            content,
            flags=re.IGNORECASE,
        )
        try:
            parsed = json.loads(content)
            break
        except ValueError as error:
            last_json_error = error

    if parsed is None:
        raise LLMProviderError(
            "模型生成结果不是有效 JSON，任务未完成。请重试或简化需求。"
        ) from last_json_error
    try:
        return GeneratedOutput.parse_obj(parsed)
    except ValidationError as error:
        raise LLMProviderError(
            "模型生成结果未通过应用规格校验，任务未完成。"
        ) from error

"""Gemini REST API 호출. 한 번 실행에 한 번만 요청한다."""
from __future__ import annotations

import json
import socket
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

from .errors import GitGenError

BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_TEMPERATURE = 1.0
DEFAULT_MAX_TOKENS = 2048
TIMEOUT_SECONDS = 60

HTTP_HINTS = {
    400: "모델 이름과 옵션 값, API 키를 확인하세요.",
    401: "API 키가 올바른지 확인하세요.",
    403: "이 API 키에 권한이 있는지 확인하세요.",
    404: "--model에 적은 모델 이름을 확인하세요.",
    429: "호출 한도를 넘었습니다. 잠시 뒤 다시 실행하세요.",
    503: "모델이 붐빕니다. 잠시 뒤 다시 실행하거나 --model로 다른 모델을 고르세요.",
}


@dataclass(frozen=True)
class Reply:
    data: dict[str, Any]
    input_tokens: int
    output_tokens: int  # 생각에 쓴 토큰 포함


def build_request(
    api_key: str, *, model: str, temperature: float, max_tokens: int, system: str, prompt: str, schema: dict[str, Any]
) -> urllib.request.Request:
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": max_tokens,
            "responseMimeType": "application/json",
            "responseSchema": schema,
            "thinkingConfig": {"thinkingLevel": "low"},
        },
    }
    return urllib.request.Request(
        f"{BASE_URL}/models/{urllib.parse.quote(model, safe='')}:generateContent",
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        # 키는 주소가 아니라 헤더에 넣는다. 주소는 로그에 남기 쉽다.
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key, "User-Agent": "ai-gitgen/1.0"},
        method="POST",
    )


def generate(request: urllib.request.Request) -> Reply:
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            payload = json.load(response)
    except urllib.error.HTTPError as error:
        hint = HTTP_HINTS.get(error.code, "잠시 뒤 다시 실행하세요." if error.code >= 500 else "")
        raise GitGenError(f"AI API가 오류를 돌려줬습니다: HTTP {error.code} {_error_message(error)}", hint) from None
    except (TimeoutError, socket.timeout):
        raise GitGenError(f"AI API가 {TIMEOUT_SECONDS}초 안에 응답하지 않았습니다.", "잠시 뒤 다시 실행하세요.") from None
    except urllib.error.URLError as error:
        raise GitGenError(f"AI API에 연결하지 못했습니다: {error.reason}", "인터넷 연결을 확인하세요.") from None
    except (ValueError, OSError) as error:
        raise GitGenError(f"AI API 응답을 읽지 못했습니다: {error}", "다시 실행하세요.") from None
    return parse_reply(payload)


def _error_message(error: urllib.error.HTTPError) -> str:
    try:
        return str(json.loads(error.read())["error"]["message"])
    except (ValueError, KeyError, TypeError, OSError):
        return str(error.reason)


def parse_reply(payload: Any) -> Reply:
    try:
        candidate = payload["candidates"][0]
    except (KeyError, IndexError, TypeError):
        reason = payload.get("promptFeedback", {}).get("blockReason") if isinstance(payload, dict) else None
        raise GitGenError(f"AI가 결과를 만들지 않았습니다. (이유: {reason or '알 수 없음'})") from None
    finish = candidate.get("finishReason")
    if finish == "MAX_TOKENS":
        raise GitGenError("결과가 길이 제한에 걸려 중간에 끊겼습니다.", "--max-tokens 값을 늘려 다시 실행하세요.")
    parts = candidate.get("content", {}).get("parts", [])
    text = "".join(part.get("text", "") for part in parts if not part.get("thought"))
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise GitGenError(f"AI 응답이 정해진 형식이 아닙니다. (종료 이유: {finish})", "다시 실행하세요.")
    usage = payload.get("usageMetadata", {})
    output = usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0)
    return Reply(data, usage.get("promptTokenCount", 0), output)

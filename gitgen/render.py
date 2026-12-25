"""AI 응답을 검증하고 정해진 모양의 글로 만든다."""
from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from .errors import GitGenError
from .prompt import COMMIT_TITLE_GOAL, COMMIT_TITLE_MAX, PR_TITLE_MAX

SECTIONS = (("Why", "why"), ("What", "what"), ("How to Test", "how_to_test"))


def _title(data: dict[str, Any], limit: int, types: Sequence[str], warnings: list[str]) -> str:
    title = " ".join(str(data.get("title") or "").split())
    if not title:
        raise GitGenError("AI 응답에 제목이 없습니다.", "다시 실행하세요.")
    if not re.match(rf"(?:{'|'.join(map(re.escape, types))})(?:\([^)]+\))?!?: \S", title):
        warnings.append(f"제목이 '타입: 요약' 형식이 아닙니다. 사용할 수 있는 타입: {', '.join(types)}")
    if len(title) > limit:
        warnings.append(f"제목이 {len(title)}자라서 최대 {limit}자에 맞춰 줄였습니다. 뜻이 통하는지 확인하세요.")
        cut = title[: limit - 1]
        title = (cut.rsplit(" ", 1)[0] if " " in cut[limit // 2 :] else cut).rstrip() + "…"
    return title


def _bullets(data: dict[str, Any], key: str) -> list[str]:
    value = data.get(key)
    items = value if isinstance(value, list) else []
    # AI가 이미 붙인 글머리표를 떼고 한 줄로 만든다.
    cleaned = [re.sub(r"^[-*•]\s+", "", " ".join(str(item).split())) for item in items]
    return [f"- {item}" for item in cleaned if item]


def render_commit(data: dict[str, Any], types: Sequence[str]) -> tuple[str, list[str]]:
    warnings: list[str] = []
    title = _title(data, COMMIT_TITLE_MAX, types, warnings)
    if COMMIT_TITLE_GOAL < len(title) and not any("줄였습니다" in w for w in warnings):
        warnings.append(f"제목이 {len(title)}자입니다. {COMMIT_TITLE_GOAL}자 이내를 권장합니다.")
    body = _bullets(data, "body")
    return "\n".join([title, "", *body] if body else [title]), warnings


def render_pr(data: dict[str, Any], types: Sequence[str], checklist: Sequence[str]) -> tuple[str, str, list[str]]:
    warnings: list[str] = []
    title = _title(data, PR_TITLE_MAX, types, warnings)
    blocks = []
    for heading, key in SECTIONS:
        bullets = _bullets(data, key)
        if not bullets:
            bullets = ["- (직접 작성해 주세요)"]
            warnings.append(f"AI가 {heading} 내용을 만들지 못했습니다. 직접 채워 주세요.")
        blocks.append("\n".join([f"## {heading}", *bullets]))
    if checklist:
        blocks.append("\n".join(["## Checklist", *(f"- [ ] {item}" for item in checklist)]))
    return title, "\n\n".join(blocks), warnings


def section(name: str, text: str) -> str:
    return f"--- {name} ---\n{text}\n{'-' * (len(name) + 8)}"

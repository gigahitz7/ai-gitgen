"""팀 컨벤션: 설정 파일(.ai-gitgen.json)을 읽는다. 파일이 없으면 기본값을 쓴다."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, fields
from pathlib import Path

from .errors import GitGenError

DEFAULT_FILE = ".ai-gitgen.json"


@dataclass(frozen=True)
class Convention:
    language: str = "한국어"
    types: tuple[str, ...] = ("feat", "fix", "docs", "refactor", "test", "style", "perf", "build", "chore")
    rules: tuple[str, ...] = ()
    checklist: tuple[str, ...] = ()
    mask_patterns: tuple[re.Pattern[str], ...] = ()


def load(root: Path, path: str | None) -> tuple[Convention, str | None]:
    """(컨벤션, 읽은 파일 이름). path를 직접 지정했는데 없으면 오류로 알린다."""
    file = Path(path) if path else root / DEFAULT_FILE
    if not path and not file.exists():
        return Convention(), None
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
    except OSError as error:
        raise GitGenError(f"컨벤션 파일을 읽을 수 없습니다: {file} ({error.strerror})") from None
    except ValueError as error:
        raise GitGenError(f"컨벤션 파일의 형식이 올바르지 않습니다: {file} ({error})") from None
    return _parse(data, file), str(file.name)


def _parse(data: object, file: Path) -> Convention:
    names = {item.name for item in fields(Convention)}
    if not isinstance(data, dict) or not set(data) <= names:
        raise GitGenError(f"컨벤션 파일에 모르는 항목이 있습니다: {file}", f"쓸 수 있는 항목: {', '.join(sorted(names))}")
    values: dict[str, object] = {}
    for name, value in data.items():
        if name == "language":
            valid = isinstance(value, str) and bool(value.strip())
        else:
            valid = isinstance(value, list) and all(isinstance(item, str) and item for item in value)
        if not valid:
            raise GitGenError(f"컨벤션 파일의 {name} 값이 올바르지 않습니다: {file}", "language는 문자열, 나머지는 문자열 목록입니다.")
        values[name] = value if name == "language" else tuple(value)
    if not values.get("types", True):
        raise GitGenError(f"컨벤션 파일의 types가 비어 있습니다: {file}")
    if "mask_patterns" in values:
        try:
            values["mask_patterns"] = tuple(re.compile(p) for p in data["mask_patterns"])
        except re.error as error:
            raise GitGenError(f"mask_patterns의 정규표현식이 올바르지 않습니다: {error}") from None
    return Convention(**values)  # type: ignore[arg-type]

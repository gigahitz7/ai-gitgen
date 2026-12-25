"""AI에 보내기 전에 민감정보를 가리고 양을 줄인다."""
from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from fnmatch import fnmatch
from pathlib import PurePosixPath

DEFAULT_MAX_FILES = 10
DEFAULT_MAX_LINES = 200

# 내용을 아예 보내지 않는 파일. 파일이 바뀌었다는 사실만 남긴다.
SECRET_FILES = (".env", ".env.*", "*.pem", "*.key", "*.p12", "*.pfx", "id_rsa*", "id_ed25519*", "credentials*.json")
SECRET_FILE_EXCEPTIONS = (".env.example", ".env.sample")

# (이름, 정규표현식, 바꿀 글자). 앞에서부터 차례로 적용한다.
RULES: list[tuple[str, re.Pattern[str], str]] = [
    (
        "개인 키",
        re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S),
        "[MASKED:PRIVATE_KEY]",
    ),
    (
        "API 키",
        re.compile(
            r"AIza[\w-]{30,}|sk-[\w-]{16,}|gh[pousr]_\w{20,}|github_pat_\w{20,}"
            r"|(?:AKIA|ASIA)[A-Z0-9]{16}|xox[abprs]-[\w-]{10,}|eyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]+"
        ),
        "[MASKED:API_KEY]",
    ),
    ("접속 주소의 비밀번호", re.compile(r"(\b[a-z][a-z0-9+.-]*://[^\s:/@]+:)[^\s@]+(@)", re.I), r"\1[MASKED]\2"),
    (
        "비밀 값",
        # 이름에 password, token 등이 들어간 변수에 넣은 따옴표 값, 또는 KEY=값 형태의 줄.
        # 앞 규칙이 이미 가린 값은 다시 세지 않는다.
        re.compile(
            r"""([\w-]*(?:password|passwd|secret|token|api[_-]?key|access[_-]?key)[\w-]*["']?\s*[:=]\s*)(?!["']?\[MASKED)"""
            r"""("[^"\n]{4,}"|'[^'\n]{4,}'|(?<==)[^\s"'()\[\]{},]{8,})""",
            re.I,
        ),
        r"\1[MASKED:SECRET]",
    ),
    ("이메일", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[MASKED:EMAIL]"),
    ("주민등록번호", re.compile(r"(?<!\d)\d{6}-[1-8]\d{6}(?!\d)"), "[MASKED:RRN]"),
    ("전화번호", re.compile(r"(?<!\d)01[016789][-. ]?\d{3,4}[-. ]?\d{4}(?!\d)"), "[MASKED:PHONE]"),
]


@dataclass
class Report:
    """무엇을 가리고 뺐는지. 값 자체는 담지 않는다."""

    masked: dict[str, int] = field(default_factory=dict)
    secret_files: list[str] = field(default_factory=list)
    omitted_files: list[str] = field(default_factory=list)
    omitted_lines: int = 0


def mask(text: str, report: Report, extra: Sequence[re.Pattern[str]] = ()) -> str:
    rules = [*RULES, *(("사용자 규칙", pattern, "[MASKED:CUSTOM]") for pattern in extra)]
    for name, pattern, replacement in rules:
        text, count = pattern.subn(replacement, text)
        if count:
            report.masked[name] = report.masked.get(name, 0) + count
    return text


def split_files(diff: str) -> list[tuple[str, str]]:
    """diff를 (경로, 그 파일의 diff)로 나눈다."""
    chunks = re.split(r"^(?=diff --git )", diff, flags=re.M)
    return [(_path(chunk), chunk) for chunk in chunks if chunk.strip()]


def _path(chunk: str) -> str:
    header = chunk.split("\n@@", 1)[0]
    for pattern in (r"^\+\+\+ \"?b/(.+?)\"?\t?$", r"^rename to (.+)$", r"^--- \"?a/(.+?)\"?\t?$", r"^diff --git .* \"?b/(.+?)\"?$"):
        if match := re.search(pattern, header, re.M):
            return match.group(1)
    return "(알 수 없는 파일)"


def is_secret_file(path: str) -> bool:
    name = PurePosixPath(path).name.lower()
    if name in SECRET_FILE_EXCEPTIONS:
        return False
    return any(fnmatch(name, pattern) for pattern in SECRET_FILES)


def make_safe(
    diff: str, *, max_files: int, max_lines: int, extra: Sequence[re.Pattern[str]] = ()
) -> tuple[str, Report]:
    """비밀 파일 제외 → 마스킹 → 파일 수와 줄 수 제한.

    마스킹을 먼저 해야 여러 줄에 걸친 개인 키가 중간에 잘려 규칙을 빠져나가지 않는다.
    """
    report = Report()
    kept: list[str] = []
    remaining = max_lines
    sent = 0
    for path, chunk in split_files(diff):
        if is_secret_file(path):
            report.secret_files.append(path)
            continue
        if sent >= max_files or remaining <= 0:
            report.omitted_files.append(path)
            continue
        lines = mask(chunk, report, extra).splitlines()
        kept.extend(lines[:remaining])
        report.omitted_lines += max(0, len(lines) - remaining)
        remaining -= len(lines)
        sent += 1
    return "\n".join(kept), report

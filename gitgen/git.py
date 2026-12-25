"""Git 변경 사항 수집. git status와 git diff만 실행하며 저장소를 바꾸지 않는다."""
from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from .errors import GitGenError


@dataclass(frozen=True)
class Status:
    branch: str
    files: list[tuple[str, str]]  # (상태 코드, 경로). 예: (" M", "main.py")

    @property
    def untracked(self) -> list[str]:
        return [path for code, path in self.files if code == "??"]


@dataclass(frozen=True)
class Changes:
    status: Status
    diff: str
    source: str  # 어떤 diff인지 사람이 읽는 설명


def _run(root: Path, *args: str) -> subprocess.CompletedProcess[bytes]:
    try:
        # 목록으로 넘기면 셸을 거치지 않아 브랜치 이름에 특수 문자가 있어도 안전하다.
        return subprocess.run(["git", *args], cwd=root, capture_output=True, check=False)
    except FileNotFoundError:
        raise GitGenError("git을 찾을 수 없습니다.", "Git을 설치한 뒤 다시 실행하세요.") from None


def _git(root: Path, *args: str) -> str:
    result = _run(root, *args)
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", "replace").strip()
        raise GitGenError(f"git {args[0]} 실행에 실패했습니다: {detail}")
    return result.stdout.decode("utf-8", "replace")


def read_status(root: Path) -> Status:
    # -z는 항목을 NUL로 구분해 공백이나 한글이 든 파일 이름도 그대로 준다.
    parts = _git(root, "status", "--porcelain=v1", "--branch", "--untracked-files=all", "-z").split("\0")
    branch = "(알 수 없음)"
    files: list[tuple[str, str]] = []
    items = iter(parts)
    for item in items:
        if item.startswith("## "):
            branch = _branch_name(item[3:])
        elif item:
            files.append((item[:2], item[3:]))
            if "R" in item[:2] or "C" in item[:2]:
                next(items, None)  # 이름 변경은 바로 뒤에 예전 경로가 따라온다
    return Status(branch, files)


def _branch_name(header: str) -> str:
    for prefix in ("No commits yet on ", "Initial commit on "):
        header = header.removeprefix(prefix)
    return header.split("...")[0]


DIFF = ("diff", "--no-color", "--no-ext-diff")


def collect_working(root: Path) -> Changes:
    """아직 커밋하지 않은 변경 (스테이징한 것과 안 한 것 모두)."""
    status = _checked_status(root)
    if not status.files:
        return Changes(status, "", "커밋하지 않은 변경")
    result = _run(root, *DIFF, "HEAD")
    if result.returncode == 0:
        diff = result.stdout.decode("utf-8", "replace")
    else:  # 첫 커밋 전에는 HEAD가 없다
        diff = _git(root, *DIFF, "--cached") + _git(root, *DIFF)
    return Changes(status, diff, "커밋하지 않은 변경")


def collect_branch(root: Path, base: str) -> Changes:
    """base에서 갈라진 뒤 커밋한 변경. 그런 커밋이 없으면 작업 중인 변경을 쓴다."""
    if base.startswith("-"):
        raise GitGenError(f"기준 브랜치 이름이 올바르지 않습니다: {base}")
    status = _checked_status(root)
    result = _run(root, *DIFF, f"{base}...HEAD", "--")
    if result.returncode == 0 and result.stdout.strip():
        return Changes(status, result.stdout.decode("utf-8", "replace"), f"{base} 브랜치 이후의 커밋")
    return collect_working(root)


def _checked_status(root: Path) -> Status:
    if not (root / ".git").exists():
        raise GitGenError(
            "이 폴더는 Git 저장소의 최상위 폴더가 아닙니다.",
            "git init을 했거나 clone한 프로젝트의 최상위 폴더에서 실행하세요.",
        )
    return read_status(root)

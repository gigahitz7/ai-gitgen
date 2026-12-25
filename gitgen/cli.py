"""명령줄 처리: 수집 → 안전 처리 → 프롬프트 → AI 호출 → 검증 → 출력."""
from __future__ import annotations

import argparse
import os
import re
import sys
from collections.abc import Sequence
from pathlib import Path

from . import convention as conventions
from . import gemini, git, prompt, render, safety
from .errors import GitGenError

KEY_NAME = "AI_API_KEY"


def log(level: str, message: str) -> None:
    # 진행 기록은 stderr로 보낸다. 결과만 파일로 저장하거나 복사할 수 있다.
    print(f"[{level}] {message}", file=sys.stderr)


def _positive(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("1 이상의 정수여야 합니다")
    return value


def _temperature(text: str) -> float:
    value = float(text)
    if not 0 <= value <= 2:
        raise argparse.ArgumentTypeError("0부터 2 사이여야 합니다")
    return value


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    ai = common.add_argument_group("AI 옵션")
    ai.add_argument("--model", default=gemini.DEFAULT_MODEL, help="모델 이름 (기본: %(default)s)")
    ai.add_argument("--temperature", type=_temperature, default=gemini.DEFAULT_TEMPERATURE, metavar="0~2",
                    help="낮을수록 일정하고 높을수록 다양한 표현 (기본: %(default)s)")
    ai.add_argument("--max-tokens", type=_positive, default=gemini.DEFAULT_MAX_TOKENS, metavar="N",
                    help="생각과 결과에 쓸 최대 토큰 (기본: %(default)s)")
    context = common.add_argument_group("입력 옵션")
    context.add_argument("--why", default="", metavar="글", help="변경 이유. diff만으로 알 수 없는 배경을 알려 준다")
    context.add_argument("--convention", metavar="FILE", help=f"컨벤션 파일 (기본: 있으면 {conventions.DEFAULT_FILE})")
    context.add_argument("--dry-run", action="store_true", help="AI를 부르지 않고 보낼 내용만 보여 준다")
    safe = common.add_argument_group("안전 옵션")
    safe.add_argument("--safe-mode", action=argparse.BooleanOptionalAction, default=True,
                      help="민감정보를 가리고 diff 양을 제한한다 (기본: 켜짐)")
    safe.add_argument("--max-files", type=_positive, default=safety.DEFAULT_MAX_FILES, metavar="N",
                      help="안전 모드에서 보낼 최대 파일 수 (기본: %(default)s)")
    safe.add_argument("--max-lines", type=_positive, default=safety.DEFAULT_MAX_LINES, metavar="N",
                      help="안전 모드에서 보낼 최대 줄 수 (기본: %(default)s)")

    parser = argparse.ArgumentParser(prog="main.py", description="Git 변경 사항으로 커밋 메시지와 PR 초안을 만듭니다.")
    commands = parser.add_subparsers(dest="kind", required=True, metavar="{commit,pr}")
    commands.add_parser("commit", parents=[common], help="커밋 메시지 만들기")
    pr = commands.add_parser("pr", parents=[common], help="PR 제목과 본문 만들기")
    pr.add_argument("--base", default="main", help="비교할 기준 브랜치 (기본: %(default)s)")
    return parser


def _prepare_diff(args: argparse.Namespace, changes: git.Changes, extra: Sequence[re.Pattern[str]]) -> tuple[str, list[str]]:
    """(보낼 diff, AI에게 알릴 참고 사항)."""
    if not args.safe_mode:
        log("WARN", "안전 모드가 꺼져 있습니다. diff를 가리지 않고 모두 보냅니다.")
        return changes.diff, []
    diff, report = safety.make_safe(changes.diff, max_files=args.max_files, max_lines=args.max_lines, extra=extra)
    masked = ", ".join(f"{name} {count}곳" for name, count in report.masked.items()) or "없음"
    log("INFO", f"안전 모드: 가린 값 {masked} / 보낼 diff {len(diff.splitlines())}줄")
    notes = []
    if report.secret_files:
        log("WARN", f"비밀 파일이라 내용을 보내지 않습니다: {', '.join(report.secret_files)}")
        notes.append("일부 파일은 보안 때문에 내용을 뺐다.")
    if report.omitted_files or report.omitted_lines:
        log("WARN", f"양이 많아 일부를 뺐습니다: 파일 {len(report.omitted_files)}개, 잘린 줄 {report.omitted_lines}줄 "
                    "(--max-files, --max-lines로 조정)")
        notes.append("diff가 길어 일부만 보냈다. 보이지 않는 부분은 추측하지 않는다.")
    return diff, notes


def run(args: argparse.Namespace, root: Path) -> None:
    changes = git.collect_working(root) if args.kind == "commit" else git.collect_branch(root, args.base)
    files = changes.status.files
    if not changes.diff.strip() and not files:
        log("INFO", "변경 사항이 없습니다. 초안을 만들지 않고 종료합니다.")
        return
    log("INFO", f"현재 브랜치: {changes.status.branch}")
    log("INFO", f"git status 수집 완료: 커밋하지 않은 파일 {len(files)}개")
    log("INFO", f"git diff 수집 완료: {len(changes.diff.splitlines())}줄 ({changes.source})")
    if changes.status.untracked:
        log("WARN", f"새 파일 {len(changes.status.untracked)}개는 이름만 전달합니다. 내용도 넣으려면 먼저 git add 하세요.")

    convention, loaded = conventions.load(root, args.convention)
    if loaded:
        log("INFO", f"컨벤션 적용: {loaded}")
    diff, notes = _prepare_diff(args, changes, convention.mask_patterns)
    system = prompt.system_instruction(convention)
    text = prompt.user_prompt(args.kind, changes, diff, args.why, notes)
    if args.safe_mode:  # 파일 이름, 브랜치 이름, 변경 이유에 든 값도 가린다
        text = safety.mask(text, safety.Report(), convention.mask_patterns)

    if args.dry_run:
        print(render.section("System", system), flush=True)
        print(render.section("Prompt", text), flush=True)
        log("DONE", "AI API 호출 0회 (--dry-run)")
        return

    api_key = os.environ.get(KEY_NAME, "").strip()
    if not api_key:
        raise GitGenError(f"{KEY_NAME} 환경변수가 설정되지 않았습니다.", f'예) export {KEY_NAME}="발급받은 키"')
    if not (api_key.isascii() and api_key.isprintable()):
        raise GitGenError(f"{KEY_NAME} 값에 쓸 수 없는 글자가 있습니다.", "키를 다시 복사해 설정하세요.")

    request = gemini.build_request(
        api_key, model=args.model, temperature=args.temperature, max_tokens=args.max_tokens,
        system=system, prompt=text, schema=prompt.COMMIT_SCHEMA if args.kind == "commit" else prompt.PR_SCHEMA,
    )
    log("INFO", f"AI API 요청 중... (모델 {args.model}, temperature {args.temperature}, max_tokens {args.max_tokens})")
    reply = gemini.generate(request)

    if args.kind == "commit":
        message, warnings = render.render_commit(reply.data, convention.types)
        print(render.section("Commit Message", message), flush=True)
    else:
        title, body, warnings = render.render_pr(reply.data, convention.types, convention.checklist)
        print(render.section("PR Title", title), flush=True)
        print(render.section("PR Body", body), flush=True)
    for warning in warnings:
        log("WARN", warning)
    log("DONE", f"AI API 호출 1회, 토큰 입력 {reply.input_tokens} / 출력 {reply.output_tokens}. 적용하기 전에 내용을 확인하세요.")


def main(argv: Sequence[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")  # 윈도우 콘솔에서도 한글이 깨지지 않게
    args = build_parser().parse_args(argv)
    try:
        run(args, Path.cwd())
    except GitGenError as error:
        log("ERROR", str(error))
        if error.hint:
            log("HINT", error.hint)
        return 1
    except KeyboardInterrupt:
        log("INFO", "사용자가 중단했습니다.")
        return 130
    return 0

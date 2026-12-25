"""실제 git 저장소와 로컬 가짜 AI 서버로 전체 흐름을 확인한다. 인터넷은 쓰지 않는다."""
import contextlib
import io
import json
import os
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

from gitgen import gemini, git, render, safety
from gitgen.cli import main
from gitgen.errors import GitGenError

COMMIT = {"title": "feat: 인사 기능 추가", "body": ["app.py: hello 함수 추가"]}
PR = {"title": "feat: 인사 기능 추가", "why": ["인사가 필요함"], "what": ["app.py 수정"], "how_to_test": ["python app.py"]}
FAKE_KEY = "AIza" + "x" * 35


def reply(data, finish="STOP"):
    text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
    return {
        "candidates": [{"finishReason": finish, "content": {"parts": [{"text": "생각", "thought": True}, {"text": text}]}}],
        "usageMetadata": {"promptTokenCount": 100, "candidatesTokenCount": 20, "thoughtsTokenCount": 5},
    }


class FakeServer:
    def __enter__(self):
        self.requests, self.status, self.payload = [], 200, reply(COMMIT)
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.requests.append((self.path, dict(self.headers), body))
                data = json.dumps(outer.payload).encode()
                self.send_response(outer.status)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.patch = mock.patch.object(gemini, "BASE_URL", f"http://127.0.0.1:{self.server.server_port}/v1beta")
        self.patch.start()
        return self

    def __exit__(self, *exc):
        self.patch.stop()
        self.server.shutdown()
        self.server.server_close()


class RepoTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        previous = os.getcwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, previous)
        env = mock.patch.dict(os.environ, {"AI_API_KEY": "test-key", "NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1"})
        env.start()
        self.addCleanup(env.stop)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "tester")
        self.git("config", "user.email", "tester@example.com")
        self.git("config", "commit.gpgsign", "false")

    def git(self, *args):
        subprocess.run(["git", *args], check=True, capture_output=True)

    def write(self, name, text):
        (self.root / name).write_text(text, encoding="utf-8")

    def commit_all(self, message="init"):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)

    def changed_repo(self):
        self.write("app.py", "print('hi')\n")
        self.commit_all()
        self.write("app.py", "print('hello')\n")

    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(args)
        return code, out.getvalue(), err.getvalue()

    # 수집
    def test_no_changes(self):
        self.write("app.py", "1\n")
        self.commit_all()
        with FakeServer() as server:
            for kind in ("commit", "pr"):
                code, out, err = self.cli(kind)
                self.assertEqual((code, out), (0, ""))
                self.assertIn("변경 사항이 없습니다", err)
            self.assertEqual(server.requests, [])

    def test_not_a_repository_root(self):
        (self.root / "sub").mkdir()
        os.chdir(self.root / "sub")
        code, _, err = self.cli("commit")
        self.assertEqual(code, 1)
        self.assertIn("최상위 폴더가 아닙니다", err)

    def test_before_first_commit(self):
        self.write("새 파일.py", "x = 1\n")
        self.git("add", "-A")
        changes = git.collect_working(self.root)
        self.assertEqual(changes.status.branch, "main")
        self.assertEqual(changes.status.files, [("A ", "새 파일.py")])
        self.assertIn("+x = 1", changes.diff)

    def test_status_with_rename_and_untracked(self):
        self.write("old.py", "a\nb\nc\n")
        self.commit_all()
        self.git("mv", "old.py", "new.py")
        self.write("extra.py", "1\n")
        status = git.read_status(self.root)
        self.assertEqual(status.files, [("R ", "new.py"), ("??", "extra.py")])
        self.assertEqual(status.untracked, ["extra.py"])

    def test_staged_and_unstaged_are_both_collected(self):
        self.write("a.py", "1\n")
        self.write("b.py", "1\n")
        self.commit_all()
        self.write("a.py", "staged\n")
        self.git("add", "a.py")
        self.write("b.py", "unstaged\n")
        diff = git.collect_working(self.root).diff
        self.assertIn("+staged", diff)
        self.assertIn("+unstaged", diff)

    def test_pr_uses_branch_commits(self):
        self.write("app.py", "1\n")
        self.commit_all()
        self.git("switch", "-q", "-c", "feature/x")
        self.write("app.py", "2\n")
        self.commit_all("change")
        changes = git.collect_branch(self.root, "main")
        self.assertIn("+2", changes.diff)
        self.assertEqual((changes.status.branch, changes.source), ("feature/x", "main 브랜치 이후의 커밋"))
        self.assertEqual(git.collect_branch(self.root, "없는브랜치").diff, "")
        with self.assertRaises(GitGenError):
            git.collect_branch(self.root, "--output=/tmp/x")

    # 전체 흐름
    def test_commit_flow(self):
        self.changed_repo()
        with FakeServer() as server:
            code, out, err = self.cli("commit", "--model", "my-model", "--temperature", "0.2", "--max-tokens", "300", "--why", "인사말 변경")
        self.assertEqual(code, 0, err)
        self.assertEqual(out, "--- Commit Message ---\nfeat: 인사 기능 추가\n\n- app.py: hello 함수 추가\n----------------------\n")
        self.assertIn("AI API 호출 1회, 토큰 입력 100 / 출력 25", err)
        self.assertEqual(len(server.requests), 1)
        path, headers, body = server.requests[0]
        self.assertEqual(path, "/v1beta/models/my-model:generateContent")
        self.assertIn("test-key", [value for name, value in headers.items() if name.lower() == "x-goog-api-key"])
        self.assertEqual(body["generationConfig"]["temperature"], 0.2)
        self.assertEqual(body["generationConfig"]["maxOutputTokens"], 300)
        text = body["contents"][0]["parts"][0]["text"]
        for expected in ("+print('hello')", " M app.py", "변경 이유: 인사말 변경"):
            self.assertIn(expected, text)

    def test_pr_flow_with_convention(self):
        self.changed_repo()
        self.write("team.json", json.dumps({"rules": ["존댓말을 쓴다."], "checklist": ["테스트 통과"]}))
        with FakeServer() as server:
            server.payload = reply(PR)
            code, out, err = self.cli("pr", "--convention", "team.json")
        self.assertEqual(code, 0, err)
        self.assertIn("--- PR Title ---\nfeat: 인사 기능 추가\n", out)
        self.assertIn("## Why\n- 인사가 필요함\n\n## What\n- app.py 수정\n\n## How to Test\n- python app.py\n\n## Checklist\n- [ ] 테스트 통과", out)
        self.assertIn("- 존댓말을 쓴다.", server.requests[0][2]["systemInstruction"]["parts"][0]["text"])

    def test_dry_run_needs_no_key_and_makes_no_call(self):
        self.changed_repo()
        del os.environ["AI_API_KEY"]
        with FakeServer() as server:
            code, out, _ = self.cli("commit", "--dry-run")
            self.assertEqual(code, 0)
            self.assertIn("--- Prompt ---", out)
            self.assertEqual(server.requests, [])

    def test_missing_key(self):
        self.changed_repo()
        del os.environ["AI_API_KEY"]
        code, _, err = self.cli("commit")
        self.assertEqual(code, 1)
        self.assertIn("AI_API_KEY 환경변수가 설정되지 않았습니다", err)

    # 실패
    def test_api_errors_explain_the_cause(self):
        self.changed_repo()
        cases = [
            (429, {"error": {"message": "quota"}}, "HTTP 429 quota", "호출 한도"),
            (400, {"error": {"message": "API key not valid"}}, "HTTP 400 API key not valid", "API 키"),
            (503, [], "HTTP 503", "--model"),
            (500, [], "HTTP 500", "잠시 뒤"),
            (200, reply(COMMIT, "MAX_TOKENS"), "중간에 끊겼습니다", "--max-tokens"),
            (200, reply("형식이 아닌 글"), "정해진 형식이 아닙니다", "다시 실행"),
            (200, {"promptFeedback": {"blockReason": "SAFETY"}}, "SAFETY", ""),
            (200, reply({"body": ["x"]}), "제목이 없습니다", ""),
        ]
        with FakeServer() as server:
            for status, payload, message, hint in cases:
                with self.subTest(message):
                    server.status, server.payload = status, payload
                    code, out, err = self.cli("commit")
                    self.assertEqual((code, out), (1, ""))
                    self.assertIn(message, err)
                    self.assertIn(hint, err)
                    self.assertNotIn("test-key", err)

    def test_connection_failure(self):
        self.changed_repo()
        with mock.patch.object(gemini, "BASE_URL", "http://127.0.0.1:9/v1beta"):
            code, _, err = self.cli("commit")
        self.assertEqual(code, 1)
        self.assertIn("연결하지 못했습니다", err)

    # 안전 모드
    def test_safe_mode_on_and_off(self):
        self.write("app.py", "x = 1\n")
        self.write(".env", "A=1\n")
        self.commit_all()
        self.write("app.py", f"key = '{FAKE_KEY}'\nmail = 'someone@example.com'\n")
        self.write(".env", "TOKEN=super-secret-value\n")
        with FakeServer() as server:
            _, _, err = self.cli("commit")
            self.cli("commit", "--no-safe-mode")
        safe, unsafe = (item[2]["contents"][0]["parts"][0]["text"] for item in server.requests)
        for secret in (FAKE_KEY, "someone@example.com", "super-secret-value"):
            self.assertNotIn(secret, safe)
            self.assertIn(secret, unsafe)
            self.assertNotIn(secret, err)
        self.assertIn("비밀 파일이라 내용을 보내지 않습니다: .env", err)

    def test_masks_values_outside_the_diff(self):
        self.changed_repo()
        with FakeServer() as server:
            self.cli("commit", "--why", f"키 {FAKE_KEY} 교체")
        self.assertNotIn(FAKE_KEY, json.dumps(server.requests[0][2]))

    def test_mask_rules(self):
        hidden = {
            "ghp_" + "a" * 36: "API 키",
            "postgres://user:pa55word@host/db": "접속 주소의 비밀번호",
            'db_password = "hunter22"': "비밀 값",
            "+API_TOKEN=abcdefgh1234": "비밀 값",
            f'API_KEY = "{FAKE_KEY}"': "API 키",
            "010-1234-5678": "전화번호",
            "900101-1234567": "주민등록번호",
        }
        for text, rule in hidden.items():
            with self.subTest(text):
                report = safety.Report()
                self.assertIn("[MASKED", safety.mask(text, report))
                self.assertEqual(report.masked, {rule: 1})
        for text in ("token = get_token()", "max_tokens = 2048", "2026-12-25", "password: str", "git@v1"):
            with self.subTest(text):
                self.assertEqual(safety.mask(text, safety.Report()), text)

    def test_private_key_is_masked_before_cutting(self):
        key = "-----BEGIN RSA PRIVATE KEY-----\n" + "\n".join(["+secretline"] * 50) + "\n-----END RSA PRIVATE KEY-----"
        diff = f"diff --git a/a.txt b/a.txt\n--- a/a.txt\n+++ b/a.txt\n@@ -0,0 +1 @@\n+{key}\n"
        text, _ = safety.make_safe(diff, max_files=10, max_lines=10)
        self.assertNotIn("secretline", text)

    def test_limits(self):
        diff = "".join(f"diff --git a/f{i} b/f{i}\n--- a/f{i}\n+++ b/f{i}\n@@ -1 +1 @@\n-a\n+b\n" for i in range(5))
        text, report = safety.make_safe(diff, max_files=3, max_lines=100)
        self.assertEqual((len(text.splitlines()), report.omitted_files), (18, ["f3", "f4"]))
        text, report = safety.make_safe(diff, max_files=10, max_lines=8)
        self.assertEqual((len(text.splitlines()), report.omitted_lines), (8, 4))
        self.assertEqual(report.omitted_files, ["f2", "f3", "f4"])

    def test_secret_file_names(self):
        for path in (".env", "a/.env.local", "key.pem", "id_rsa"):
            self.assertTrue(safety.is_secret_file(path), path)
        for path in (".env.example", "keyboard.py", "env.py"):
            self.assertFalse(safety.is_secret_file(path), path)

    # 형식
    def test_title_rules(self):
        text, warnings = render.render_commit({"title": "feat: " + "긴 제목 " * 20, "body": []}, ["feat"])
        self.assertLessEqual(len(text), 72)
        self.assertNotIn("\n", text)
        self.assertIn("줄였습니다", warnings[0])
        title, _, _ = render.render_pr({**PR, "title": "feat: " + "가" * 100}, ["feat"], [])
        self.assertEqual(len(title), 80)
        _, warnings = render.render_commit({"title": "그냥 제목", "body": ["x"]}, ["feat"])
        self.assertIn("형식이 아닙니다", warnings[0])
        _, warnings = render.render_commit({"title": "feat(cli): 옵션\n추가", "body": ["- x"]}, ["feat"])
        self.assertEqual(warnings, [])

    def test_empty_pr_section_is_filled_and_reported(self):
        _, body, warnings = render.render_pr({**PR, "why": []}, ["feat"], [])
        self.assertIn("## Why\n- (직접 작성해 주세요)", body)
        self.assertIn("Why", warnings[0])

    def test_bad_convention_files(self):
        self.changed_repo()
        for content in ("{", '{"unknown": 1}', '{"types": "feat"}', '{"types": []}', '{"mask_patterns": ["("]}'):
            with self.subTest(content):
                self.write("bad.json", content)
                code, _, err = self.cli("commit", "--convention", "bad.json", "--dry-run")
                self.assertEqual(code, 1, err)
        self.assertEqual(self.cli("commit", "--convention", "none.json", "--dry-run")[0], 1)


if __name__ == "__main__":
    unittest.main()

# AI 커밋/PR 초안 도우미

> 대전 코디세이 AI 올인원 1기 · AI/SW 도구학습 3-3 미션

`git status`와 `git diff` 결과를 AI에 보내 **커밋 메시지**와 **PR 제목·본문 초안**을 터미널에 출력합니다. Python 3.10 이상, 표준 라이브러리만 사용합니다. 커밋, push, PR 생성은 하지 않습니다. 초안을 읽고 고쳐서 직접 적용합니다.

## 설치와 실행

```bash
git clone https://github.com/gigahitz7/ai-gitgen.git
export AI_API_KEY="발급받은 키"           # 윈도우 PowerShell: $env:AI_API_KEY="발급받은 키"

cd 내-프로젝트                            # git 저장소의 최상위 폴더
python 경로/ai-gitgen/main.py commit      # 커밋 메시지
python 경로/ai-gitgen/main.py pr          # PR 제목과 본문
```

API 키는 [Google AI Studio](https://aistudio.google.com/apikey)에서 결제 수단 없이 발급받을 수 있습니다. 키는 환경변수로만 읽고, 코드나 출력에 넣지 않습니다. `export`에 키를 직접 적으면 셸 기록에 남으므로, 공용 컴퓨터에서는 `read -rs AI_API_KEY && export AI_API_KEY`로 입력하는 편이 안전합니다.

## 명령과 옵션

| 명령 | 읽는 변경 |
| --- | --- |
| `commit` | 아직 커밋하지 않은 변경 (`git diff HEAD`) |
| `pr` | 기준 브랜치에서 갈라진 뒤의 커밋 (`git diff main...HEAD`). 없으면 커밋하지 않은 변경 |

| 옵션 | 기본값 | 뜻 |
| --- | --- | --- |
| `--model` | `gemini-3.5-flash-lite` | 사용할 모델 |
| `--temperature` | `1.0` | 표현의 다양성 (0~2) |
| `--max-tokens` | `2048` | 생각과 결과에 쓸 최대 토큰 |
| `--why "글"` | | 변경 이유. diff에는 없는 배경을 알려 줌 |
| `--base` | `main` | `pr`에서 비교할 브랜치 |
| `--convention FILE` | `.ai-gitgen.json` | 팀 컨벤션 파일 |
| `--safe-mode` / `--no-safe-mode` | 켜짐 | 민감정보 가리기와 전송량 제한 |
| `--max-files`, `--max-lines` | `10`, `200` | 안전 모드에서 보낼 최대 파일 수와 줄 수 |
| `--dry-run` | | AI를 부르지 않고 보낼 내용만 확인 |

## 출력 예시

이 저장소의 `feature/team-convention` 브랜치에서 실제로 실행한 결과입니다. 생성한 글은 [커밋](https://github.com/gigahitz7/ai-gitgen/commit/2272bc4)과 [PR #1](https://github.com/gigahitz7/ai-gitgen/pull/1)에 사용했습니다.

### 커밋 메시지

```console
$ python main.py commit --why "실제로 실행하니 gemini-3.8-flash가 붐비어 503 오류가 났고, 파일로 저장하면 결과가 진행 기록보다 늦게 나왔다"
[INFO] 현재 브랜치: feature/team-convention
[INFO] git status 수집 완료: 커밋하지 않은 파일 3개
[INFO] git diff 수집 완료: 65줄 (커밋하지 않은 변경)
[INFO] 컨벤션 적용: .ai-gitgen.json
[INFO] 안전 모드: 가린 값 없음 / 보낼 diff 65줄
[INFO] AI API 요청 중... (모델 gemini-3.5-flash-lite, temperature 1.0, max_tokens 2048)
--- Commit Message ---
fix: 503 오류 안내 추가 및 기본 모델 변경

- gitgen/cli.py: 출력 버퍼링 문제를 해결하기 위해 print에 flush=True 추가
- gitgen/gemini.py: 기본 모델을 gemini-3.5-flash-lite로 변경하고 503 오류 안내 추가
- tests/test_gitgen.py: 503 오류 및 모델 관련 테스트 케이스 수정
----------------------
[DONE] AI API 호출 1회, 토큰 입력 1396 / 출력 117. 적용하기 전에 내용을 확인하세요.
```

### PR 제목과 본문

```console
$ python main.py pr --why "팀 규칙을 자동으로 적용하고, 실제 실행에서 드러난 문제를 고치려고"
[INFO] 현재 브랜치: feature/team-convention
[INFO] git status 수집 완료: 커밋하지 않은 파일 0개
[INFO] git diff 수집 완료: 101줄 (main 브랜치 이후의 커밋)
[INFO] 컨벤션 적용: .ai-gitgen.json
[INFO] 안전 모드: 가린 값 없음 / 보낼 diff 101줄
[INFO] AI API 요청 중... (모델 gemini-3.5-flash-lite, temperature 1.0, max_tokens 2048)
--- PR Title ---
fix: 팀 규칙 설정 추가 및 출력 버그 수정
----------------
--- PR Body ---
## Why
- 팀 규칙을 자동으로 적용하기 위한 설정 파일이 필요했다.
- 실행 중 발견된 출력 버그와 모델 관련 오류 메시지를 개선했다.

## What
- .ai-gitgen.json 파일 추가 및 .gitignore 설정
- gitgen/cli.py 파일의 출력 함수에 flush=True 추가
- gitgen/gemini.py 파일의 기본 모델 변경 및 503 에러 힌트 추가
- tests/test_gitgen.py 파일의 테스트 케이스 수정

## How to Test
- python -m unittest 명령을 실행하여 모든 테스트가 통과하는지 확인한다.

## Checklist
- [ ] python -m unittest 통과
- [ ] 민감정보가 들어 있지 않은지 확인
---------------
[DONE] AI API 호출 1회, 토큰 입력 1666 / 출력 189. 적용하기 전에 내용을 확인하세요.
```

### AI 초안을 어떻게 고쳤나

PR #1에는 초안을 그대로 쓰지 않고 다음을 고쳤습니다.

| 초안 | 고친 내용 | 이유 |
| --- | --- | --- |
| 제목 "출력 버그 수정" | "503 안내와 출력 순서 수정" | 어떤 버그인지 제목만 보고 알 수 있어야 함 |
| Why "모델 관련 오류 메시지를 개선" | 503 오류가 실제로 났다는 배경 추가 | 초안에는 무슨 일이 있었는지가 빠짐 |
| How to Test가 1개뿐 | 컨벤션이 적용되는지 `--dry-run`으로 보는 방법 추가 | 테스트 통과만으로는 새 설정 파일을 확인할 수 없음 |

진행 기록은 stderr, 결과는 stdout으로 나옵니다. `python main.py pr > draft.md`처럼 결과만 저장할 수 있습니다.

### 오류와 예외

```console
$ python main.py commit          # 키가 없을 때
[ERROR] AI_API_KEY 환경변수가 설정되지 않았습니다.
[HINT] 예) export AI_API_KEY="발급받은 키"

$ python main.py commit          # 바뀐 것이 없을 때
[INFO] 변경 사항이 없습니다. 초안을 만들지 않고 종료합니다.
```

```console
$ python main.py commit --model gemini-3.8-flash     # 모델이 붐빌 때
[ERROR] AI API가 오류를 돌려줬습니다: HTTP 503 This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.
[HINT] 모델이 붐빕니다. 잠시 뒤 다시 실행하거나 --model로 다른 모델을 고르세요.
```

503 오류는 개발 중에 실제로 겪었습니다. 처음에는 "잠시 뒤 다시 실행하세요"만 안내해서, 다른 모델을 고르는 방법을 안내에 추가하고 기본 모델도 바꿨습니다.

인증 실패, 호출 한도 초과, 연결 실패, 시간 초과, 중간에 끊긴 응답도 원인과 다음에 할 일을 나눠 알려 줍니다. 오류로 끝나면 종료 코드는 1입니다.

## 민감정보와 비용

### 안전 모드 정책

| 순서 | 정책 | 조정 방법 |
| --- | --- | --- |
| 1. 파일 제외 | `.env`, `*.pem`, `*.key`, `id_rsa*`, `credentials*.json` 등은 내용을 보내지 않음 | |
| 2. 마스킹 | API 키, 개인 키, 비밀번호·토큰 값, 접속 주소의 비밀번호, 이메일, 전화번호, 주민등록번호를 `[MASKED]`로 바꿈 | 컨벤션 파일의 `mask_patterns` |
| 3. 양 제한 | 최대 10개 파일, 합계 200줄 | `--max-files`, `--max-lines` |

마스킹을 자르기보다 먼저 합니다. 여러 줄짜리 개인 키가 중간에 잘리면 끝 표시가 없어져 규칙을 빠져나갈 수 있기 때문입니다. 패턴에 맞지 않는 비밀 값은 걸러내지 못하므로, 중요한 저장소에서는 `--dry-run`으로 보낼 내용을 먼저 확인하세요. Gemini 무료 등급은 입력 내용이 Google 제품 개선에 쓰일 수 있어 회사 코드에는 맞지 않습니다.

#### 켰을 때와 껐을 때

가짜 비밀 값을 넣은 저장소에서 `commit --dry-run`으로 AI에 보낼 내용을 비교했습니다.

| | `--safe-mode` (기본) | `--no-safe-mode` |
| --- | --- | --- |
| `API_KEY = "AIza0000…"` | `API_KEY = "[MASKED:API_KEY]"` | 그대로 전송 |
| `ADMIN = "admin@example.com"` | `ADMIN = "[MASKED:EMAIL]"` | 그대로 전송 |
| `.env`의 `TOKEN=demo-token-value` | 파일 내용을 보내지 않음 | 그대로 전송 |
| 보낼 diff | 9줄 | 16줄 |

```console
[INFO] 안전 모드: 가린 값 API 키 1곳, 이메일 1곳 / 보낼 diff 9줄
[WARN] 비밀 파일이라 내용을 보내지 않습니다: .env
```

### 요청 횟수

명령 한 번에 AI API를 **1회만** 부르고, 끝날 때 호출 횟수와 토큰 수를 출력합니다. 실패해도 자동으로 다시 부르지 않습니다. 형식이 어긋나면 다시 생성하지 않고 후처리로 맞춥니다.

## 팀 컨벤션 적용

프로젝트 최상위에 `.ai-gitgen.json`을 두면 자동으로 읽습니다. 이 저장소의 파일은 앞선 미션 저장소들의 커밋 방식(`feat:`, `fix:`, `docs:` 접두어)을 정리한 것입니다.

| 항목 | 하는 일 |
| --- | --- |
| `language` | 결과 언어 |
| `types` | 제목에 쓸 수 있는 타입. 벗어나면 경고 |
| `rules` | 프롬프트에 더할 규칙 |
| `checklist` | PR 본문 끝에 붙일 확인 목록 |
| `mask_patterns` | 추가로 가릴 정규표현식 |

같은 변경(설정 파일 추가)으로 적용 전과 후를 비교했습니다.

| | 결과 |
| --- | --- |
| 적용 전 | `docs: 팀 커밋 규칙 설정을 위한 .ai-gitgen.json 추가`<br>`- .ai-gitgen.json 파일을 추가하여 팀 커밋 규칙 및 언어 설정 정의` |
| 적용 후 | `chore: 팀 컨벤션 설정 파일 추가`<br>`- .ai-gitgen.json: 팀 커밋 메시지 규칙 및 언어 설정 추가` |

적용 후에는 본문이 "파일 이름: 내용" 형식으로 바뀌었습니다. `pr` 결과 끝에는 `checklist`가 붙습니다.

---

## 설계 설명

### 1. 전체 흐름

```
main.py → cli.py
  ① git.py         git status, git diff 실행 → 브랜치, 파일 목록, diff
  ② safety.py      비밀 파일 제외 → 마스킹 → 줄 수 제한
  ③ prompt.py      규칙(system) + 변경 내용(user) + 응답 형식(schema)
  ④ gemini.py      REST 요청 1회 → 상태 코드 확인 → JSON 꺼내기
  ⑤ render.py      제목 길이·섹션 검증 → 정해진 모양으로 출력
```

파일을 나눈 기준은 "무엇이 바뀔 때 고치는가"입니다. AI 서비스를 바꾸면 `gemini.py`만, 문장 규칙을 바꾸면 `prompt.py`만 고칩니다.

### 2. Git 결과를 입력으로 연결하는 방법

`subprocess.run(["git", "diff", ...])`로 실행하고 출력을 글로 받습니다. 셸을 거치지 않고 목록으로 넘겨 파일이나 브랜치 이름에 특수 문자가 있어도 명령으로 해석되지 않습니다. `git status`는 `--porcelain -z`로 부릅니다. 사람이 읽는 출력과 달리 형식이 고정되어 있고, 한글이나 공백이 든 파일 이름도 그대로 나옵니다.

### 3. REST API 연동과 예외 처리

- **요청**: `POST /models/{모델}:generateContent`. 키는 `x-goog-api-key` 헤더에, 프롬프트와 옵션은 JSON 본문에 넣습니다. 주소에 키를 넣으면 기록에 남기 쉬워 헤더를 씁니다.
- **응답**: `candidates[0].content.parts`의 글을 JSON으로 읽고, `finishReason`과 `usageMetadata`를 확인합니다.
- **예외**: HTTP 오류(상태 코드별 안내), 연결 실패, 60초 초과, 빈 응답, 길이 제한, 형식 오류를 구분합니다. 원인마다 사용자가 할 일이 다르기 때문입니다.

### 4. 파라미터가 결과에 주는 영향

| 파라미터 | 낮추면 | 높이면 | 기본값의 이유 |
| --- | --- | --- | --- |
| `temperature` | 비슷한 표현이 반복됨 | 표현이 다양해지지만 엉뚱한 말이 섞일 수 있음 | Gemini 3 공식 문서가 기본값 1.0을 그대로 쓰라고 권장함 |
| `max_tokens` | 결과가 중간에 끊길 수 있음 | 긴 결과도 받지만 사용량이 늘 수 있음 | 생각에 쓰는 토큰도 포함되어, 짧은 결과라도 여유가 필요함 |

끊긴 결과는 그대로 보여 주지 않고 오류로 알립니다. 일부만 맞는 커밋 메시지는 더 헷갈리기 때문입니다.

### 5. 프롬프트를 구성한 원리

1. **규칙과 자료를 나눈다**: 역할과 규칙은 `systemInstruction`에, 변경 내용은 사용자 메시지에 넣습니다. diff 안에 지시문처럼 보이는 글이 있어도 따르지 않도록 `<diff>`로 감싸고 규칙에도 적었습니다.
2. **맥락을 준다**: diff만으로는 "왜" 바꿨는지 알 수 없습니다. `--why`로 이유를 넣을 수 있고, 없으면 지어내지 말라고 지시합니다.
3. **형식은 코드가 만든다**: AI에게는 `title`, `why`, `what`, `how_to_test` 값만 JSON으로 받습니다. 섹션 제목과 불릿은 `render.py`가 붙이므로 PR 본문의 구조가 항상 같습니다.

### 6. 검증하고 다듬는 이유

AI는 글자 수를 정확히 세지 못하고, 부탁한 형식을 가끔 어깁니다. 그래서 결과를 그대로 믿지 않고 코드로 확인합니다.

| 규칙 | 어겼을 때 |
| --- | --- |
| 커밋 제목 50자 권장, 최대 72자 | 50자를 넘으면 경고, 72자를 넘으면 단어 경계에서 줄이고 경고 |
| PR 제목 최대 80자 | 줄이고 경고 |
| 제목은 한 줄, `타입: 요약` | 줄바꿈 제거, 형식이 다르면 경고 |
| Why / What / How to Test에 불릿 1개 이상 | 빈 섹션에 "직접 작성해 주세요"를 넣고 경고 |

다시 생성하는 대신 후처리를 고른 이유는 요청을 1회로 유지하기 위해서입니다. 대신 줄인 제목은 뜻이 어색할 수 있어 반드시 경고합니다.

## 테스트

```bash
python -m unittest
```

임시 git 저장소와 로컬 가짜 AI 서버로 21개 테스트를 실행합니다. API 키와 인터넷이 필요 없습니다.

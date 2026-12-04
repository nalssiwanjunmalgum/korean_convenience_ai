# korean_convenience_ai

공공언어 진단, 관리 통합 지원 시스템의 AI 기능 API(정확성 검토, 용이성 검토, 정확성 RAG 사례 조회, 저장, 삭제, 사용량 조회)를 FastAPI로 구현하는 프로젝트.

## 구현 범위와 기술 스택

- 1차 범위: **API 2 용이성 검토**(`POST /api/v1/ease/reviews`)만 구현. 나머지 5개는 명세만 보관
- LLM: **Solar Mini 4.5 (Upstage) 전용**(확정 2026-12-04). Upstage API 가 OpenAI Chat Completions 규격을 따르므로 `openai` 클라이언트 라이브러리로 접속 주소만 Upstage 로 바꿔 호출한다. 모델 ID 는 날짜 스냅샷으로 고정
- Python 3.12, [uv](https://docs.astral.sh/uv/)로 의존성 관리 (`pyproject.toml`, `uv.lock`)

## 새 서버에서 환경 구축 (저장소만으로 가능)

이 저장소는 추적 파일만으로 새 서버에서 바로 구축되도록 유지한다(2026-12-04 검증: 추적 파일 87개만 복사한 폴더에서 `uv sync` → 테스트 → 러너 dry-run 통과).

```bash
# 1) uv 설치 (Linux/macOS)  — Windows: powershell -c "irm https://astral.sh/uv/install.ps1 | iex"
curl -LsSf https://astral.sh/uv/install.sh | sh
# 2) 저장소 받기
git clone <repo-url> && cd korean_convenience_ai
# 3) Python 3.12 + 의존성 (uv 가 .python-version 에 맞는 Python 을 자동으로 받는다)
uv sync
# 3') uv 를 쓰지 않는 서버: Python 3.12 가상환경에 pip 로 설치 (requirements.txt 는 uv.lock 에서 생성한 고정 버전)
#     python3.12 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt
# 4) 설정: 키는 저장소에 없다. .env.example 을 복사해 키, 모델을 넣는다
cp .env.example .env   # [필수] LLM_API_KEY(Upstage 키), API_KEYS(우리가 발급) 2개만 채움. 나머지는 유지 (파일 상단 안내 참고)
# 5) 검증 — 한 번에: 설치 → 테스트 → 실제 LLM 1건 → 서버 기동, API 1건 (키 없으면 --no-live)
bash scripts/bootstrap_check.sh
# 또는 개별로
uv run pytest -q                                   # 실제 LLM 호출 없음
uv run python tools/eval500_runner.py tools/eval_cases/eval500.jsonl --dry-run   # 키 없이 동작
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000
```

저장소에 없는 것: API 키(`.env`), 원본 HWP 명세, 작업자 제공 파일, 실행 결과(`.hwp_scratch/`). 로컬 전용(미추적): HWP 재추출 도구, 다이어그램.

## 시작하기

```bash
uv sync                      # .venv 생성 + 런타임/개발 의존성 설치
cp .env.example .env         # LLM_API_KEY, API_KEYS 채움 (.env 는 git 제외)
uv run uvicorn app.main:app --reload   # http://127.0.0.1:8000/docs
uv run pytest                # 테스트 (실제 LLM 호출 없음)
uv run ruff check . && uv run mypy app tests tools
```

호출 예시:

```bash
curl -s http://127.0.0.1:8000/api/v1/ease/reviews   -H "Content-Type: application/json" -H "Authorization: Bearer <API_KEYS 에 넣은 키>"   -d @docs/api-spec/examples/api2-ease-reviews.request.json
```

## 디렉터리

| 경로 | 내용 |
|---|---|
| [app/](app/README.md) | FastAPI 애플리케이션 (설정, 인증, 오류, LLM 클라이언트, 라우터) |
| [tests/](tests/README.md) | pytest 테스트 (FakeLLM 주입) |
| [docs/](docs/README.md) | 명세 문서 |
| [tools/](tools/README.md) | 평가 러너, 케이스 (HWP 도구는 로컬 전용) |

## 코드 검증 도구

Claude Code 에 [ECC](https://github.com/affaan-m/ECC) 플러그인(`ecc@ecc`, 사용자 스코프)을 설치해 두었다. 코드 리뷰, 검증 시
`fastapi-review`, `python-review`, `python-testing`, `security-review` 스킬과 `fastapi-reviewer`, `python-reviewer` 에이전트를 활용한다.

## 문서

- [docs/decisions/open-questions.md](docs/decisions/open-questions.md) — 논의가 필요한 열린 항목과 결정 기록
- [docs/api-spec/README.md](docs/api-spec/README.md) — API 명세 개요, 공통 규칙, 구현 메모
- [docs/api-spec/error-codes.md](docs/api-spec/error-codes.md) — 오류 코드 통합표
- [docs/api-spec/examples/](docs/api-spec/examples/) — 요청, 응답 JSON 예시(테스트 픽스처)

명세의 원본은 HWP 문서(`PLD-DS-02-13_AI 기능별 API 명세서.hwp`)이며 `.gitignore`로 제외한다. 가공한 마크다운만 저장소에서 관리하고, 원본이 개정되면 로컬 전용 도구(`tools/hwp_extract.py`, git 미추적)로 본문을 다시 추출해 대조한다.

# tools

개발 보조 스크립트. 애플리케이션 코드가 아니며 런타임 의존성에 포함되지 않는다.

| 파일 | 용도 | 실행 |
|---|---|---|

| [eval_ease_prompt.py](eval_ease_prompt.py) | 용이성 프롬프트를 실제 LLM 으로 평가. 케이스별 hit/miss/extra 와 토큰 사용량 출력 | `uv run python tools/eval_ease_prompt.py tools/eval_cases/ease_seed.jsonl [--dry-run] [--provider openai\|solar] [--model …] [--guide tokens\|ruler\|none] [--prompt-suffix …] [--repeat N]` |
| `eval_cases/eval500.jsonl` | **실제 호출 케이스 500건**(사용자 제공, 2026-12-04). `gold` 는 조사 제외 정답 구간. 채점은 strict(완전 일치), tolerant(시작 같고 끝 ≤+3자) | `uv run python tools/eval_ease_prompt.py tools/eval_cases/eval500.jsonl --provider solar --quiet --save-raw out.jsonl` |
| `eval_cases/ease_seed*.jsonl` | 합성 시드 11건(2026-11-30, 12-03). eval500 도입으로 사용 중단, 기록용 | |

2026-12-03 보호 침범 분리: 평가 도구는 `errors`의hit/miss/extra와 `overlapping_errors`의침범건수를구분한다. 원시저장에는두배열을모두보존한다. `expected`문구기반간이평가이므로gold좌표형식의eval500평가는별도좌표평가어댑터를사용한다.

추론 강도는 `--reasoning-effort low|medium|high`로 지정하며 기본medium입니다. 원시로그에도전달값을기록합니다.

HWP 재추출, 대조 도구(`hwp_extract.py`, `hwp_diff.py`)와 `diagrams/` 는 명세 담당자의 로컬 전용이라 git 에 올리지 않는다(2026-12-04).

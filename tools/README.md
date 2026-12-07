# tools

개발 보조 스크립트. 애플리케이션 코드가 아니며 런타임 의존성에 포함되지 않는다.

| 파일 | 용도 | 실행 |
|---|---|---|

| [eval_ease_prompt.py](eval_ease_prompt.py) | 용이성 프롬프트를 실제 LLM 으로 평가. 케이스별 hit/miss/extra 와 토큰 사용량 출력 | `uv run python tools/eval_ease_prompt.py tools/eval_cases/ease_seed.jsonl [--dry-run] [--provider openai\|solar] [--model …] [--guide tokens\|ruler\|none] [--prompt-suffix …] [--repeat N]` |
| `eval_cases/eval500.jsonl` | **실제 호출 케이스 500건**(사용자 제공, 2026-12-04). `gold` 는 조사 제외 정답 구간. 채점은 strict(완전 일치), tolerant(시작 같고 끝 ≤+3자) | `uv run python tools/eval_ease_prompt.py tools/eval_cases/eval500.jsonl --provider solar --quiet --save-raw out.jsonl` |
| `eval_cases/ease_seed*.jsonl` | 합성 시드 11건(2026-11-30, 12-03). eval500 도입으로 사용 중단, 기록용 | |

2026-12-07 D19: 보호·괄호 침범은 재검토 후에도 남으면 502 이므로 평가 도구에서는 API ERROR 행(정답 전부 miss, eval500 은 "최종 실패" 문서)으로 집계된다. 2026-12-03~12-06 결과(D14, 침범 결과를 오탐 예측으로 셈)와 수치를 비교할 때 이 차이를 감안한다. `expected` 문구 기반 간이 평가이므로 gold 좌표 형식의 eval500 평가는 `eval500_runner.py` 를 사용한다.

추론 강도는 `--reasoning-effort low|medium|high`(eval500 러너는 `--efforts`)로 지정하며 기본 medium 이다. 2026-12-07 D21 이후 요청 필드가 아니라 서버 설정 `LLM_REASONING_EFFORT` 를 바꿔 전달한다. 원시 로그에도 전달값을 기록한다.
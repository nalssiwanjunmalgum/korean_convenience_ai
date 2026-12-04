#!/usr/bin/env bash
# 작업 서버 부트스트랩 점검: clone 직후 설치 → 테스트 → 실제 LLM 호출 → 서버 기동까지 한 번에 확인한다.
#
#   git clone <repo-url> && cd korean_convenience_ai
#   cp .env.example .env && <LLM_API_KEY, API_KEYS 채우기>
#   bash scripts/bootstrap_check.sh            # 전체 (실제 LLM 호출 2건 포함, 비용 약 $0.0005)
#   bash scripts/bootstrap_check.sh --no-live  # 설치·테스트만 (키 없이 가능)
#   bash scripts/bootstrap_check.sh --pip      # uv 가 있어도 venv + pip 경로로 설치
#
# 종료 코드 0 = 전부 통과. 단계별 PASS/FAIL/SKIP 을 끝에 요약한다. 키 값은 절대 출력하지 않는다.
set -u
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."

LIVE=1
FORCE_PIP=0
for a in "$@"; do
  case "$a" in
    --no-live) LIVE=0 ;;
    --pip) FORCE_PIP=1 ;;
    -h|--help) sed -n '2,10p' "$0"; exit 0 ;;
    *) echo "알 수 없는 옵션: $a" >&2; exit 2 ;;
  esac
done

LOG_DIR=.bootstrap_check
mkdir -p "$LOG_DIR"
RESULTS=()
FAILED=0
step() { printf '\n==> %s\n' "$1"; }
record() { RESULTS+=("$1  $2"); [ "$1" = "FAIL" ] && FAILED=1; return 0; }

# ---------- 1. 사전 도구 ----------
step "1. 사전 도구 확인"
HAVE_UV=0; command -v uv >/dev/null 2>&1 && HAVE_UV=1
PY=""
for c in python3.12 python3 python; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info[:2]==(3,12) else 1)' 2>/dev/null; then PY="$c"; break; fi
done
echo "uv: $([ $HAVE_UV = 1 ] && uv --version || echo '없음')"
echo "python3.12: ${PY:-없음}"
if [ $HAVE_UV = 0 ] && [ -z "$PY" ]; then
  echo "uv 또는 Python 3.12 중 하나가 필요합니다. uv 설치: curl -LsSf https://astral.sh/uv/install.sh | sh"
  record FAIL "사전 도구 (uv/python3.12 없음)"; printf '\n%s\n' "${RESULTS[@]}"; exit 1
fi
record PASS "사전 도구"

# ---------- 2. 의존성 설치 ----------
step "2. 의존성 설치"
if [ $HAVE_UV = 1 ] && [ $FORCE_PIP = 0 ]; then
  if uv sync > "$LOG_DIR/install.log" 2>&1; then
    RUN=(uv run); n=$(grep -c '^ +' "$LOG_DIR/install.log" 2>/dev/null); echo "uv sync 완료 (새로 설치 ${n:-0}개)"; record PASS "의존성 설치 (uv sync)"
  else
    tail -5 "$LOG_DIR/install.log"; record FAIL "의존성 설치 (uv sync)"; printf '\n%s\n' "${RESULTS[@]}"; exit 1
  fi
else
  [ -z "$PY" ] && { echo "pip 경로에는 Python 3.12 가 필요합니다."; record FAIL "의존성 설치"; exit 1; }
  VENV=.venv-pip
  [ -d "$VENV" ] || "$PY" -m venv "$VENV"
  if [ -x "$VENV/bin/python" ]; then VPY="$VENV/bin/python"; else VPY="$VENV/Scripts/python.exe"; fi
  if "$VPY" -m pip install -q --upgrade pip > "$LOG_DIR/install.log" 2>&1 && "$VPY" -m pip install -q -r requirements.txt >> "$LOG_DIR/install.log" 2>&1; then
    RUN=("$VPY" -m); echo "pip 설치 완료 ($VENV)"; record PASS "의존성 설치 (pip, requirements.txt)"
  else
    tail -5 "$LOG_DIR/install.log"; record FAIL "의존성 설치 (pip)"; printf '\n%s\n' "${RESULTS[@]}"; exit 1
  fi
fi
# RUN 으로 모듈 실행: uv 경로는 "uv run python -m X", pip 경로는 "<venv python> -m X"
runpy() { if [ "${RUN[0]}" = "uv" ]; then uv run python -m "$@"; else "${RUN[@]}" "$@"; fi; }
# 점검용 파이썬 파일은 로그 폴더에 있으므로 저장소 루트를 import 경로에 넣는다
runpy_file() { if [ "${RUN[0]}" = "uv" ]; then PYTHONPATH=. uv run python "$@"; else PYTHONPATH=. "${RUN[0]}" "$@"; fi; }

# ---------- 3. 테스트 (실제 LLM 호출 없음) ----------
step "3. 테스트 (pytest, 실제 LLM 호출 없음)"
if PYTHONUTF8=1 runpy pytest -q > "$LOG_DIR/pytest.log" 2>&1; then
  tail -1 "$LOG_DIR/pytest.log"; record PASS "테스트 $(tail -1 "$LOG_DIR/pytest.log" | sed 's/ in .*//')"
else
  tail -15 "$LOG_DIR/pytest.log"; record FAIL "테스트"
fi

# ---------- 4. 설정 ----------
step "4. 설정(.env) 확인"
ENV_OK=1
if [ ! -f .env ]; then
  echo ".env 가 없습니다. cp .env.example .env 후 LLM_API_KEY, API_KEYS 를 채우세요."; ENV_OK=0
else
  for k in LLM_API_KEY LLM_BASE_URL LLM_MODEL API_KEYS; do
    v=$(grep -E "^$k=" .env | head -1 | cut -d= -f2- | sed 's/[[:space:]]*#.*//' | tr -d '\r' | xargs)
    if [ -z "$v" ] || [[ "$v" == *"..."* ]]; then echo "  $k: 비어 있음"; ENV_OK=0; else
      case "$k" in LLM_API_KEY|API_KEYS) echo "  $k: 설정됨 (길이 ${#v})" ;; *) echo "  $k: $v" ;; esac
    fi
  done
fi
if [ $ENV_OK = 1 ]; then record PASS "설정"; else record FAIL "설정 (.env 미완성)"; LIVE=0; fi

if [ $LIVE = 0 ]; then
  record SKIP "실제 LLM 호출 (생략)"; record SKIP "서버 기동·API 호출 (생략)"
else
  # ---------- 5. 실제 LLM 호출 1건 (서비스 계층 직접) ----------
  step "5. 실제 LLM 호출 1건 — 명세 예시, 서비스 계층 직접"
  cat > "$LOG_DIR/live_service.py" <<'PY'
import asyncio, json, sys
from pathlib import Path
from app.config import Settings
from app.llm.openai_client import OpenAICompatibleClient
from app.schemas.common import Span
from app.schemas.ease import EaseReviewRequest
from app.services.ease_review import EaseReviewService
s = Settings()
req = json.loads(Path("docs/api-spec/examples/api2-ease-reviews.request.json").read_text(encoding="utf-8"))
class Rec:
    def __init__(self, inner): self.inner = inner; self.last = None
    async def complete_json(self, sp, up, *, reasoning_effort="medium"):
        r = await self.inner.complete_json(sp, up, reasoning_effort=reasoning_effort); self.last = r; return r
rec = Rec(OpenAICompatibleClient(s)); svc = EaseReviewService(rec, s)
async def main():
    resp = await svc.review(EaseReviewRequest(text=req["text"], protected_spans=[Span(**p) for p in req["protected_spans"]]))
    r = rec.last
    print(f"model={r.model} finish={r.finish_reason} in={r.usage.input_tokens} out={r.usage.output_tokens} "
          f"errors={len(resp.errors)} overlapping={len(resp.overlapping_errors)} text_same={resp.text == req['text']}")
    ok = r.finish_reason == "stop" and resp.text == req["text"] and all(req["text"][e.start_idx:e.end_idx] == e.error_text for e in resp.errors)
    sys.exit(0 if ok else 1)
asyncio.run(main())
PY
  if PYTHONUTF8=1 runpy_file "$LOG_DIR/live_service.py" > "$LOG_DIR/live_service.log" 2>&1; then
    grep -E "^model=" "$LOG_DIR/live_service.log"; record PASS "실제 LLM 호출 (서비스 계층)"
  else
    grep -vE "httpx2 HTTP Request" "$LOG_DIR/live_service.log" | tail -5; record FAIL "실제 LLM 호출 (서비스 계층)"
  fi

  # ---------- 6. 서버 기동 → /health → 실제 API 1건 ----------
  step "6. 서버 기동 → /health → POST /api/v1/ease/reviews 1건"
  PORT=${BOOTSTRAP_PORT:-8099}
  API_KEY=$(grep -E "^API_KEYS=" .env | head -1 | cut -d= -f2- | sed 's/[[:space:]]*#.*//' | tr -d '\r' | cut -d, -f1 | cut -d: -f1 | xargs)
  if [ "${RUN[0]}" = "uv" ]; then uv run uvicorn app.main:app --port "$PORT" --log-level warning > "$LOG_DIR/server.log" 2>&1 & else "${RUN[0]}" -m uvicorn app.main:app --port "$PORT" --log-level warning > "$LOG_DIR/server.log" 2>&1 & fi
  SERVER_PID=$!
  UP=0; for i in $(seq 1 60); do curl -s -o /dev/null -m 1 "http://127.0.0.1:$PORT/health" && { UP=1; break; }; sleep 0.5; done
  if [ $UP = 1 ]; then
    echo "health: $(curl -s "http://127.0.0.1:$PORT/health")"
    CODE=$(curl -s -m 200 -o "$LOG_DIR/api_response.json" -w '%{http_code}' -H 'Content-Type: application/json' -H "Authorization: Bearer $API_KEY" --data-binary @docs/api-spec/examples/api2-ease-reviews.request.json "http://127.0.0.1:$PORT/api/v1/ease/reviews")
    echo "API HTTP $CODE: $(head -c 220 "$LOG_DIR/api_response.json")…"
    if [ "$CODE" = "200" ] && PYTHONUTF8=1 runpy_file - <<'PY' "$LOG_DIR/api_response.json"
import json, sys
r = json.load(open(sys.argv[1], encoding="utf-8"))
assert set(r) == {"text", "errors", "overlapping_errors"}, set(r)
assert all(set(e) == {"start_idx", "end_idx", "error_text"} and r["text"][e["start_idx"]:e["end_idx"]] == e["error_text"] for e in r["errors"])
PY
    then record PASS "서버 기동·API 호출 (HTTP 200, 응답 형식 검증)"; else record FAIL "서버 기동·API 호출 (HTTP $CODE)"; fi
  else
    tail -5 "$LOG_DIR/server.log"; record FAIL "서버 기동 (health 응답 없음)"
  fi
  kill "$SERVER_PID" 2>/dev/null; sleep 1
  # Windows(Git Bash) 에서는 자식 프로세스가 남을 수 있어 포트 기준으로 한 번 더 정리
  if command -v netstat >/dev/null 2>&1 && command -v taskkill >/dev/null 2>&1; then
    for pid in $(netstat -ano 2>/dev/null | grep ":$PORT" | grep LISTENING | awk '{print $NF}' | sort -u); do taskkill //F //PID "$pid" >/dev/null 2>&1; done
  fi
fi

# ---------- 요약 ----------
printf '\n==================== 요약 ====================\n'
printf '%s\n' "${RESULTS[@]}"
printf '로그: %s/\n' "$LOG_DIR"
if [ $FAILED = 0 ]; then echo "결과: 전부 통과"; exit 0; else echo "결과: 실패 항목 있음"; exit 1; fi

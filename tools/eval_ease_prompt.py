"""용이성 검토 프롬프트를 실제 LLM 으로 평가한다.

케이스 파일(JSONL, 한 줄에 케이스 하나):
    {"id": "...", "text": "...", "protected_spans": [...], "expected": ["리플릿", ...], "note": "..."}
expected 는 탐지되어야 하는 error_text 목록이다(위치가 아닌 문구 기준, 중복 포함).

사용법:
    uv run python tools/eval_ease_prompt.py tools/eval_cases/ease_seed.jsonl   # 실제 호출(.env 사용)
    uv run python tools/eval_ease_prompt.py <cases.jsonl> --dry-run             # 케이스 파일만 검증
    uv run python tools/eval_ease_prompt.py <cases.jsonl> --model gpt-4o --repeat 3   # 모델 지정·반복 호출
    uv run python tools/eval_ease_prompt.py <cases.jsonl> --provider solar            # .env 의 SOLAR_* 로 호출

출력: 케이스별 비침범 탐지의 hit/miss/extra, 별도 침범 결과, 전체 집계와 토큰 사용량.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from dotenv import dotenv_values

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Settings  # noqa: E402
from app.errors import ApiError  # noqa: E402
from app.llm.base import LLMResult, ReasoningEffort  # noqa: E402
from app.llm.openai_client import OpenAICompatibleClient  # noqa: E402
from app.schemas.common import Span  # noqa: E402
from app.schemas.ease import EaseReviewRequest  # noqa: E402
from app.services.ease_review import EaseReviewService  # noqa: E402


@dataclass
class Case:
    id: str
    text: str
    expected: list[str]
    protected_spans: list[Span] = field(default_factory=list)
    note: str = ""
    gold: list[tuple[int, int]] = field(default_factory=list)  # 구간 정답(있으면 expected 대신 사용)


class RecordingClient:
    """OpenAICompatibleClient 를 감싸 토큰 사용량과 원시 응답을 모은다."""

    def __init__(self, inner: OpenAICompatibleClient) -> None:
        self._inner = inner
        self.input_tokens = 0
        self.output_tokens = 0
        self.last_raw: dict[str, Any] | None = None

    async def complete_json(
        self, system_prompt: str, user_prompt: str, *, reasoning_effort: ReasoningEffort = "medium"
    ) -> LLMResult:
        t0 = time.perf_counter()
        result = await self._inner.complete_json(system_prompt, user_prompt, reasoning_effort=reasoning_effort)
        self.input_tokens += result.usage.input_tokens
        self.output_tokens += result.usage.output_tokens
        self.last_raw = {
            "model": result.model,
            "finish_reason": result.finish_reason,
            "reasoning_effort": reasoning_effort,
            "content": result.content,
            "input_tokens": result.usage.input_tokens,
            "output_tokens": result.usage.output_tokens,
            "latency_s": round(time.perf_counter() - t0, 3),
        }
        return result


def score_spans(gold: list[tuple[int, int]], got: list[tuple[int, int]]) -> tuple[int, int]:
    """(strict, tolerant) 적중 수.

    strict = 구간 완전 일치. tolerant = 시작이 같고 끝이 정답 이상(조사 포함 허용, 초과 ≤3자).
    """
    strict = sum(1 for g in gold if g in got)
    tol = sum(1 for a, b in gold if any(x == a and b <= y <= b + 3 for x, y in got))
    return strict, tol


_JSON_OBJ = re.compile(r"^\s*\{.*\}\s*$", re.S)


def q12_stats(raw_content: str, spans: list[tuple[int, int, str]]) -> dict[str, int]:
    """Q12 참고 집계: 설명 문장 섞임 / 끝 문장 부호 / 결과끼리 겹침."""
    prose = 0 if _JSON_OBJ.match(raw_content or "") else 1
    punct = sum(1 for _, _, t in spans if t and t[-1] in ".,)）;:!?")
    ordered = sorted(spans)
    overlap = sum(1 for a, b in zip(ordered, ordered[1:], strict=False) if b[0] < a[1])
    return {"prose_wrapped": prose, "trailing_punct": punct, "overlapping_pairs": overlap}


def load_cases(path: Path) -> list[Case]:
    cases: list[Case] = []
    for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        raw = json.loads(line)
        gold = [(g["start_idx"], g["end_idx"]) for g in raw.get("gold", [])]
        case = Case(
            id=str(raw.get("id", f"line{lineno}")),
            text=raw["text"],
            expected=list(raw.get("expected", [])) or [raw["text"][a:b] for a, b in gold],
            protected_spans=[Span(**s) for s in raw.get("protected_spans", [])],
            note=str(raw.get("note", "")),
            gold=gold,
        )
        for a, b in gold:
            if not (0 <= a < b <= len(case.text)):
                sys.exit(f"[{case.id}] gold span {(a, b)} out of range")
        for exp in case.expected:
            if exp not in case.text:
                sys.exit(f"[{case.id}] expected {exp!r} not in text")
        for s in case.protected_spans:
            if case.text[s.start_idx : s.end_idx] != s.error_text:
                sys.exit(f"[{case.id}] protected span {s} does not match text")
        cases.append(case)
    return cases


async def run(
    cases: list[Case],
    settings: Settings,
    repeat: int,
    save_raw: Path | None = None,
    reasoning_effort: ReasoningEffort = "medium",
) -> int:
    client = RecordingClient(OpenAICompatibleClient(settings))
    service = EaseReviewService(client, settings)
    total_hit = total_miss = total_extra = 0
    total_overlapping = 0
    q12: Counter[str] = Counter()
    raw_out = save_raw.open("a", encoding="utf-8") if save_raw else None
    for case in cases:
        print(f"\n=== {case.id} {('— ' + case.note) if case.note else ''}")
        for attempt in range(1, repeat + 1):
            client.last_raw = None
            try:
                resp = await service.review(
                    EaseReviewRequest(
                        text=case.text, protected_spans=case.protected_spans, reasoning_effort=reasoning_effort
                    )
                )
            except ApiError as exc:
                print(f"  [{attempt}] API ERROR {exc.code}: {exc.detail}")
                total_miss += len(case.expected)
                if client.last_raw:
                    q12.update(q12_stats(client.last_raw["content"], []))
                if raw_out:
                    raw_out.write(
                        json.dumps(
                            {
                                "case": case.id,
                                "attempt": attempt,
                                "error": exc.code.value,
                                "detail": exc.detail,
                                "raw": client.last_raw,
                            },
                            ensure_ascii=False,
                        )
                        + "\n"
                    )
                continue
            spans = [(e.start_idx, e.end_idx, e.error_text) for e in resp.errors]
            total_overlapping += len(resp.overlapping_errors)
            if client.last_raw:
                q12.update(q12_stats(client.last_raw["content"], spans))
            if raw_out:
                raw_out.write(
                    json.dumps(
                        {
                            "case": case.id,
                            "attempt": attempt,
                            "errors": [e.model_dump() for e in resp.errors],
                            "overlapping_errors": [e.model_dump() for e in resp.overlapping_errors],
                            "raw": client.last_raw,
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
            got = Counter(e.error_text for e in resp.errors)
            exp = Counter(case.expected)
            hit = sum((got & exp).values())
            miss = exp - got
            extra = got - exp
            total_hit += hit
            total_miss += sum(miss.values())
            total_extra += sum(extra.values())
            detected = ", ".join(f"{e.error_text}[{e.start_idx}:{e.end_idx}]" for e in resp.errors) or "(없음)"
            print(f"  [{attempt}] 탐지: {detected}")
            if resp.overlapping_errors:
                overlapping = ", ".join(
                    f"{e.error_text}[{e.start_idx}:{e.end_idx}]({','.join(e.overlap_types)})"
                    for e in resp.overlapping_errors
                )
                print(f"       보호 침범: {overlapping}")
            print(f"       hit={hit}/{sum(exp.values())}  miss={dict(miss) or '-'}  extra={dict(extra) or '-'}")
    print(
        f"\n합계: hit={total_hit} miss={total_miss} extra={total_extra}"
        f" overlapping={total_overlapping}"
        f" | tokens in={client.input_tokens} out={client.output_tokens} | model={settings.llm_model}"
    )
    print(f"Q12 집계: {dict(q12)}")
    if raw_out:
        raw_out.close()
        print(f"원시 응답 저장: {save_raw}")
    return 0 if total_miss == 0 else 1


def main() -> None:
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(encoding="utf-8")  # Windows 콘솔(cp949)에서 한글 깨짐 방지
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("cases", type=Path)
    parser.add_argument(
        "--provider",
        choices=["openai", "solar"],
        default="openai",
        help="solar 는 .env 의 SOLAR_API_KEY/SOLAR_BASE_URL/SOLAR_MODEL 사용",
    )
    parser.add_argument("--model", help="모델 ID 덮어쓰기")
    parser.add_argument("--guide", choices=["tokens", "ruler", "none"], help="offset_guide 형식 덮어쓰기")
    parser.add_argument("--prompt-suffix", default="", help="실험용: 시스템 프롬프트 뒤에 덧붙일 문장")
    parser.add_argument("--repeat", type=int, default=1, help="케이스당 호출 횟수(비결정성 확인)")
    parser.add_argument("--dry-run", action="store_true", help="케이스 파일만 검증하고 호출하지 않음")
    parser.add_argument("--save-raw", type=Path, help="원시 응답·finish_reason·지연을 JSONL 로 추가 저장")
    parser.add_argument("--json-mode", choices=["off", "object", "schema"], help="LLM_JSON_MODE 덮어쓰기")
    parser.add_argument("--quiet", action="store_true", help="케이스별 출력 생략, 50건마다 진행 표시")
    parser.add_argument("--limit", type=int, help="앞에서 N건만 실행")
    parser.add_argument(
        "--reasoning-effort", choices=["low", "medium", "high"], default="medium", help="추론 강도(기본 medium)"
    )
    args = parser.parse_args()

    cases = load_cases(args.cases)
    if args.limit:
        cases = cases[: args.limit]
    print(f"{len(cases)} cases loaded from {args.cases}")
    if args.dry_run:
        for c in cases[:5]:
            print(f"  {c.id}: len={len(c.text)} gold={c.gold or c.expected} protected={len(c.protected_spans)}")
        if len(cases) > 5:
            print(
                f"  … ({len(cases) - 5} more) | gold 있는 케이스 {sum(1 for c in cases if c.gold)} / gold 항목 {sum(len(c.gold) for c in cases)}"
            )
        return

    overrides: dict[str, Any] = {}
    if args.provider == "solar":
        env = {**dotenv_values(".env"), **os.environ}
        overrides = {
            "llm_api_key": env.get("SOLAR_API_KEY") or "",
            "llm_base_url": env.get("SOLAR_BASE_URL") or "https://api.upstage.ai/v1",
            "llm_model": env.get("SOLAR_MODEL") or "solar-mini-4",
        }
    if args.model:
        overrides["llm_model"] = args.model
    if args.guide:
        overrides["ease_offset_guide"] = args.guide
    if args.prompt_suffix:
        overrides["ease_prompt_suffix"] = args.prompt_suffix
    if args.json_mode:
        overrides["llm_json_mode"] = args.json_mode
    settings = Settings(**overrides)
    if not settings.llm_api_key:
        sys.exit("API 키가 없습니다. .env 의 LLM_API_KEY(또는 SOLAR_API_KEY)를 확인해 주세요 (.env.example 참고).")
    print(
        f"provider={args.provider} base_url={settings.llm_base_url} model={settings.llm_model}"
        f" guide={settings.ease_offset_guide} json={settings.llm_json_mode} reasoning_effort={args.reasoning_effort}"
        f" suffix={settings.ease_prompt_suffix!r}"
    )
    sys.exit(asyncio.run(run(cases, settings, args.repeat, args.save_raw, args.reasoning_effort)))


if __name__ == "__main__":
    main()

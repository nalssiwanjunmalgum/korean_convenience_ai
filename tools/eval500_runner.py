"""500건 패널 평가 러너 — 운영 서비스 계층(EaseReviewService)을 그대로 호출하고 작업자 report.py 와 같은 containment 채점.

서버 동작(전처리·형식 오류 재시도·침범 분리 반환·후처리)이 그대로 적용되며, 이 러너는 요청 필드 reasoning_effort 를
강도별로 바꿔 돌리고 채점만 한다. 침범 결과(overlapping_errors)는 작업자 채점과 같게 예측 수에 포함한다(오탐).
  - 채점: 예측이 정답 구간을 완전히 포함하면 일대일 적중(containment). TP/FP/FN·정밀도·재현율·F1·문서 정답률 + exact F1.
  - 최종 실패(502·503·504) 문서는 정답 전부 미탐, 예측 0.

사용법:
    uv run python tools/eval500_runner.py tools/eval_cases/eval500.jsonl --provider solar --efforts low,medium,high \\
        --output-dir .hwp_scratch/eval500/run_x [--limit N] [--concurrency 4] [--dry-run]
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import math
import os
import sys
import time
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from statistics import fmean
from typing import Any, cast

from dotenv import dotenv_values

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Settings  # noqa: E402
from app.errors import ApiError  # noqa: E402
from app.llm.base import LLMResult, ReasoningEffort  # noqa: E402
from app.llm.openai_client import OpenAICompatibleClient  # noqa: E402
from app.llm.prompts.ease import SYSTEM_PROMPT, build_user_prompt  # noqa: E402
from app.schemas.common import Span  # noqa: E402
from app.schemas.ease import EaseReviewRequest  # noqa: E402
from app.services.ease_review import EaseReviewService  # noqa: E402
from app.services.spans import parenthesis_spans  # noqa: E402

EFFORTS = ("low", "medium", "high")
Range = tuple[int, int]


@dataclass
class Case:
    id: str
    text: str
    protected_spans: list[Span]
    gold: list[Range]


def load_cases(path: Path) -> list[Case]:
    cases: list[Case] = []
    for ln in path.read_text(encoding="utf-8").splitlines():
        if not ln.strip() or ln.startswith("#"):
            continue
        raw = json.loads(ln)
        spans = [
            Span(**{k: v for k, v in s.items() if k in ("start_idx", "end_idx", "error_text")})
            for s in raw.get("protected_spans", [])
        ]
        gold = [(g["start_idx"], g["end_idx"]) for g in raw.get("gold", [])]
        cases.append(Case(id=str(raw["id"])[:12], text=raw["text"], protected_spans=spans, gold=gold))
    return cases


# ---------------- 작업자 report.score 이식 ----------------


def _containment_pairs(preds: list[Range], gold: list[Range]) -> list[tuple[Range, Range]]:
    used: set[int] = set()
    pairs = []
    for a, b in sorted(gold):
        eligible = [(y, -x, i) for i, (x, y) in enumerate(preds) if i not in used and x <= a and b <= y]
        if eligible:
            _, _, i = min(eligible)
            used.add(i)
            pairs.append((preds[i], (a, b)))
    return pairs


def _metrics(tp: int, fp: int, fn: int, correct: int, total: int) -> dict[str, float | int | None]:
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": tp / (tp + fp) if tp + fp else 0.0,
        "recall": tp / (tp + fn) if tp + fn else 0.0,
        "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0.0,
        "correct_documents": correct,
        "document_accuracy": correct / total if total else None,
    }


def score(cases: list[Case], predictions: dict[str, list[Range] | None]) -> dict[str, Any]:
    covered = exact = predicted = gold_count = failures = correct = exact_docs = extra_width = 0
    for c in cases:
        gold_count += len(c.gold)
        spans = predictions.get(c.id)
        if spans is None:
            failures += 1
            continue
        matches = _containment_pairs(spans, c.gold)
        hits = len(matches)
        exact_hits = sum((Counter(spans) & Counter(c.gold)).values())
        extra_width += sum((y - x) - (b - a) for (x, y), (a, b) in matches)
        covered += hits
        exact += exact_hits
        predicted += len(spans)
        correct += hits == len(spans) == len(c.gold)
        exact_docs += exact_hits == len(spans) == len(c.gold)
    n = len(cases)
    return {
        "documents": n,
        "failed_documents": failures,
        "gold_spans": gold_count,
        "predicted_spans": predicted,
        "containment": _metrics(covered, predicted - covered, gold_count - covered, correct, n),
        "exact": _metrics(exact, predicted - exact, gold_count - exact, exact_docs, n),
        "mean_extra_codepoints": extra_width / covered if covered else None,
    }


# ---------------- 실행 ----------------


class Recorder:
    """클라이언트를 감싸 문서별 시도 수·원시 응답·토큰을 기록한다."""

    def __init__(self, inner: OpenAICompatibleClient) -> None:
        self._inner = inner
        self.raw: list[dict[str, Any]] = []

    async def complete_json(
        self, system_prompt: str, user_prompt: str, *, reasoning_effort: ReasoningEffort = "medium"
    ) -> LLMResult:
        t0 = time.perf_counter()
        r = await self._inner.complete_json(system_prompt, user_prompt, reasoning_effort=reasoning_effort)
        payload = json.loads(user_prompt)
        self.raw.append(
            {
                "content": r.content,
                "finish_reason": r.finish_reason,
                "model": r.model,
                "input_tokens": r.usage.input_tokens,
                "output_tokens": r.usage.output_tokens,
                "cached_input_tokens": r.usage.cached_input_tokens,
                "reasoning_tokens": r.usage.reasoning_tokens,
                "latency_s": round(time.perf_counter() - t0, 3),
                "feedback": payload.get("validation_feedback"),
            }
        )
        return r


@dataclass
class DocResult:
    doc_id: str
    prediction: list[Range] | None
    error: str | None
    attempts: int
    elapsed_s: float
    input_tokens: int
    output_tokens: int
    cached_input_tokens: int  # 캐시 내역이 보고된 시도의 합
    reasoning_tokens: int
    unknown_cache_attempts: int  # 캐시 내역이 없어 청구액을 확정할 수 없는 시도 수
    raw: list[dict[str, Any]]


async def run_doc(settings: Settings, case: Case, effort: ReasoningEffort) -> DocResult:
    rec = Recorder(OpenAICompatibleClient(settings))
    service = EaseReviewService(rec, settings)
    t0 = time.perf_counter()
    pred: list[Range] | None
    err: str | None = None
    try:
        resp = await service.review(
            EaseReviewRequest(text=case.text, protected_spans=case.protected_spans, reasoning_effort=effort)
        )
        # 작업자 채점과 같게: 침범 결과도 예측 수에 포함한다(정답과 겹칠 수 없으므로 오탐으로 집계된다).
        pred = [(e.start_idx, e.end_idx) for e in resp.errors] + [
            (e.start_idx, e.end_idx) for e in resp.overlapping_errors
        ]
    except ApiError as exc:
        pred, err = None, f"{exc.code.value}: {exc.detail}"
    return DocResult(
        case.id,
        pred,
        err,
        len(rec.raw),
        time.perf_counter() - t0,
        sum(r["input_tokens"] for r in rec.raw),
        sum(r["output_tokens"] for r in rec.raw),
        sum(r["cached_input_tokens"] or 0 for r in rec.raw),
        sum(r["reasoning_tokens"] or 0 for r in rec.raw),
        sum(1 for r in rec.raw if r["cached_input_tokens"] is None),
        rec.raw,
    )


def _pct(values: list[float], p: float) -> float | None:
    if not values:
        return None
    o = sorted(values)
    idx = (len(o) - 1) * p
    lo, hi = math.floor(idx), math.ceil(idx)
    return o[lo] + (o[hi] - o[lo]) * (idx - lo)


Rates = tuple[float, float, float]  # USD per 1M: (비캐시 입력, 캐시 입력, 출력)


def doc_cost(r: DocResult, rates: Rates) -> float | None:
    """문서 1건 비용. 캐시 내역이 없는 시도가 하나라도 있으면 None(청구 불명)."""
    if r.unknown_cache_attempts:
        return None
    uncached = r.input_tokens - r.cached_input_tokens
    return (uncached * rates[0] + r.cached_input_tokens * rates[1] + r.output_tokens * rates[2]) / 1_000_000


def summarize(effort: str, cases: list[Case], results: list[DocResult], rates: Rates, model: str) -> dict[str, Any]:
    sc = score(cases, {r.doc_id: r.prediction for r in results})
    el = [r.elapsed_s for r in results]
    attempts = sum(r.attempts for r in results)
    in_tok = sum(r.input_tokens for r in results)
    out_tok = sum(r.output_tokens for r in results)
    cached = sum(r.cached_input_tokens for r in results)
    reasoning = sum(r.reasoning_tokens for r in results)
    unknown = sum(r.unknown_cache_attempts for r in results)
    costs = [c for c in (doc_cost(r, rates) for r in results) if c is not None]
    known_cost = sum(costs)
    c = sc["containment"]
    errors = Counter((r.error or "").split(":")[0] for r in results if r.error)
    n = len(results)
    return {
        "effort": effort,
        "model": model,
        "documents": sc["documents"],
        "failed_documents": sc["failed_documents"],
        "failure_codes": dict(errors),
        "gold_spans": sc["gold_spans"],
        "predicted_spans": sc["predicted_spans"],
        "tp": c["tp"],
        "fp": c["fp"],
        "fn": c["fn"],
        "precision": c["precision"],
        "recall": c["recall"],
        "f1": c["f1"],
        "document_accuracy": c["document_accuracy"],
        "exact_f1": sc["exact"]["f1"],
        "mean_extra_codepoints": sc["mean_extra_codepoints"],
        "attempts": attempts,
        "retries": attempts - n,
        "doc_mean_s": fmean(el) if el else None,
        "doc_p50_s": _pct(el, 0.5),
        "doc_p95_s": _pct(el, 0.95),
        "input_tokens": in_tok,
        "cached_input_tokens": cached,
        "uncached_input_tokens": in_tok - cached,
        "output_tokens": out_tok,
        "reasoning_tokens": reasoning,
        "mean_input_tokens_per_doc": in_tok / n if n else None,
        "mean_output_tokens_per_doc": out_tok / n if n else None,
        "billing_unknown_attempts": unknown,
        "priced_documents": len(costs),
        "known_cost_usd": round(known_cost, 6),
        "mean_cost_per_doc_usd": round(known_cost / len(costs), 8) if costs else None,
        "rates_usd_per_1m": {"input": rates[0], "cached_input": rates[1], "output": rates[2]},
    }


def markdown(rows: list[dict[str, Any]], rates: Rates) -> str:
    def f(v: Any, spec: str = "") -> str:
        return "—" if v is None else format(v, spec)

    out = [
        "# eval500 결과 (운영 서비스 계층 호출, 작업자 동일 containment 채점)",
        "",
        f"모델 `{rows[0]['model']}` · 문서 {rows[0]['documents']} · 정답 {rows[0]['gold_spans']}구간",
        "",
        "## 성능",
        "",
        "| 추론 강도 | 미탐 | 오탐 | 정밀도 | 재현율 | F1 | exact F1 | 문서 정답률 | 최종 응답 실패 | 실패 코드 | 재시도 | 문서당 평균(초) | P50(초) | P95(초) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|",
    ]
    for r in rows:
        out.append(
            "| "
            + " | ".join(
                [
                    r["effort"],
                    str(r["fn"]),
                    str(r["fp"]),
                    f(r["precision"], ".2%"),
                    f(r["recall"], ".2%"),
                    f(r["f1"], ".2%"),
                    f(r["exact_f1"], ".2%"),
                    f(r["document_accuracy"], ".2%"),
                    f"{r['failed_documents']}/{r['documents']}",
                    ", ".join(f"{k}×{v}" for k, v in r["failure_codes"].items()) or "—",
                    str(r["retries"]),
                    f(r["doc_mean_s"], ".1f"),
                    f(r["doc_p50_s"], ".1f"),
                    f(r["doc_p95_s"], ".1f"),
                ]
            )
            + " |"
        )
    out += [
        "",
        "적중 = 예측이 정답 구간을 완전히 포함(일대일). 오탐 = 예측 − 적중, 미탐 = 정답 − 적중. 최종 실패 문서의 정답은 전부 미탐.",
        "",
        "## 토큰과 비용",
        "",
        f"단가(USD / 1M 토큰): 비캐시 입력 ${rates[0]:g} · 캐시 입력 ${rates[1]:g} · 출력 ${rates[2]:g}. "
        "문서 비용 = 비캐시 입력×단가 + 캐시 입력×단가 + 출력×단가. 캐시 내역이 없는 시도가 있는 문서는 청구 불명으로 제외.",
        "",
        "| 추론 강도 | API 시도 | 입력 토큰 | 캐시 입력 | 비캐시 입력 | 출력 토큰 | 추론 토큰(출력에 포함) | 문서당 평균 입력 | 문서당 평균 출력 | 금액 산정 문서 | 청구 불명 시도 | 확인분 비용(USD) | 문서당 평균(USD) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        out.append(
            "| "
            + " | ".join(
                [
                    r["effort"],
                    str(r["attempts"]),
                    f"{r['input_tokens']:,}",
                    f"{r['cached_input_tokens']:,}",
                    f"{r['uncached_input_tokens']:,}",
                    f"{r['output_tokens']:,}",
                    f"{r['reasoning_tokens']:,}",
                    f(r["mean_input_tokens_per_doc"], ",.0f"),
                    f(r["mean_output_tokens_per_doc"], ",.0f"),
                    f"{r['priced_documents']}/{r['documents']}",
                    str(r["billing_unknown_attempts"]),
                    f(r["known_cost_usd"], ".4f"),
                    f(r["mean_cost_per_doc_usd"], ".6f"),
                ]
            )
            + " |"
        )
    out += [
        "",
        "## 건수별 추정 비용 (문서당 평균 × 건수, 같은 분포의 문서 가정)",
        "",
        "| 추론 강도 | 100건 | 500건 | 1,000건 | 10,000건 | 100,000건 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        m = r["mean_cost_per_doc_usd"]
        out.append(
            "| "
            + " | ".join(
                [r["effort"]]
                + ([f"${m * n:,.4f}" for n in (100, 500, 1_000, 10_000, 100_000)] if m is not None else ["—"] * 5)
            )
            + " |"
        )
    out += [
        "",
        "문서별 토큰·비용은 `cost_<강도>.csv` (doc_id, attempts, input, cached, uncached, output, reasoning, cost_usd). 단가가 바뀌면 CSV 의 토큰 열로 다시 계산한다.",
    ]
    return "\n".join(out)


def pricing() -> Rates:
    """Upstage 공시 단가(USD / 1M): (비캐시 입력, 캐시 입력, 출력). 2026-12-16 00:00 UTC 전까지 프로모션 90% 할인."""
    return (0.01, 0.001, 0.04) if datetime.now(UTC).isoformat() < "2026-12-16T00:00:00" else (0.05, 0.005, 0.20)


async def main_async(args: argparse.Namespace) -> int:
    cases = load_cases(args.cases)
    if args.limit:
        cases = cases[: args.limit]
    efforts = [e.strip() for e in args.efforts.split(",") if e.strip()]
    for e in efforts:
        if e not in EFFORTS:
            sys.exit(f"알 수 없는 추론 강도: {e}")
    overrides: dict[str, Any] = {}
    if args.provider == "solar":
        env = {**dotenv_values(".env"), **os.environ}
        overrides = {
            "llm_api_key": env.get("SOLAR_API_KEY") or "",
            "llm_base_url": env.get("SOLAR_BASE_URL") or "https://api.upstage.ai/v1",
            "llm_model": env.get("SOLAR_MODEL") or "solar-mini-4-5-261203",
        }
    if args.model:
        overrides["llm_model"] = args.model
    base = Settings(**overrides)
    print(
        f"cases={len(cases)} gold={sum(len(c.gold) for c in cases)} provider={args.provider} model={base.llm_model} "
        f"json={base.llm_json_mode} guide={base.ease_offset_guide} temperature={base.llm_temperature} "
        f"max_tokens={base.llm_max_tokens} validation_attempts={base.llm_validation_attempts} efforts={efforts}(요청 필드) "
        f"concurrency={args.concurrency} timeout={base.llm_timeout_seconds}s"
    )
    if args.dry_run:
        c0 = cases[0]
        merged = c0.protected_spans + [
            Span(start_idx=a, end_idx=b, error_text=c0.text[a:b]) for a, b in parenthesis_spans(c0.text)
        ]
        print("sample user message:", build_user_prompt(c0.text, merged, base.ease_offset_guide)[:400], "…")
        print("system prompt lines:", len(SYSTEM_PROMPT.splitlines()))
        return 0
    if not base.llm_api_key:
        sys.exit("API 키가 없습니다 (.env SOLAR_API_KEY / LLM_API_KEY).")
    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)  # noqa: ASYNC240 - 단발 CLI, 실행 전 1회
    rates = pricing()
    rows = []
    sem = asyncio.Semaphore(args.concurrency)
    for effort in efforts:
        settings = Settings(**overrides)
        eff = cast(ReasoningEffort, effort)
        results: list[DocResult] = []
        done = 0
        t_eff = time.perf_counter()

        async def one(c: Case, s: Settings = settings, e: ReasoningEffort = eff) -> DocResult:
            async with sem:
                return await run_doc(s, c, e)

        for coro in asyncio.as_completed([one(c) for c in cases]):
            results.append(await coro)
            done += 1
            if done % 25 == 0 or done == len(cases):
                print(f"  [{effort}] {done}/{len(cases)}  ({time.perf_counter() - t_eff:.0f}s)", flush=True)
        results.sort(key=lambda r: r.doc_id)
        with (out / f"results_{effort}.jsonl").open("w", encoding="utf-8") as fh:
            for r in results:
                fh.write(
                    json.dumps(
                        {
                            "doc_id": r.doc_id,
                            "prediction": r.prediction,
                            "error": r.error,
                            "attempts": r.attempts,
                            "elapsed_s": round(r.elapsed_s, 3),
                            "input_tokens": r.input_tokens,
                            "output_tokens": r.output_tokens,
                            "cached_input_tokens": r.cached_input_tokens,
                            "reasoning_tokens": r.reasoning_tokens,
                            "unknown_cache_attempts": r.unknown_cache_attempts,
                            "cost_usd": doc_cost(r, rates),
                            "raw": r.raw,
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
        with (out / f"cost_{effort}.csv").open("w", encoding="utf-8-sig", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(
                [
                    "doc_id",
                    "attempts",
                    "input_tokens",
                    "cached_input_tokens",
                    "uncached_input_tokens",
                    "output_tokens",
                    "reasoning_tokens",
                    "unknown_cache_attempts",
                    "cost_usd",
                    "elapsed_s",
                    "error",
                ]
            )
            for r in results:
                c = doc_cost(r, rates)
                w.writerow(
                    [
                        r.doc_id,
                        r.attempts,
                        r.input_tokens,
                        r.cached_input_tokens,
                        r.input_tokens - r.cached_input_tokens,
                        r.output_tokens,
                        r.reasoning_tokens,
                        r.unknown_cache_attempts,
                        "" if c is None else f"{c:.8f}",
                        f"{r.elapsed_s:.3f}",
                        r.error or "",
                    ]
                )
        row = summarize(effort, cases, results, rates, settings.llm_model)
        rows.append(row)
        print(
            f"  [{effort}] F1={row['f1']:.2%} P={row['precision']:.2%} R={row['recall']:.2%} "
            f"실패={row['failed_documents']} 재시도={row['retries']} 확인분 비용=${row['known_cost_usd']:.4f} "
            f"(문서당 {row['mean_cost_per_doc_usd']}, 청구불명 시도 {row['billing_unknown_attempts']})"
        )
    (out / "summary.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "report.md").write_text(markdown(rows, rates), encoding="utf-8")
    print("report:", out / "report.md")
    return 0


def main() -> None:
    rc = getattr(sys.stdout, "reconfigure", None)
    if rc is not None:
        rc(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cases", type=Path)
    ap.add_argument("--provider", choices=["openai", "solar"], default="solar")
    ap.add_argument("--model")
    ap.add_argument("--efforts", default="low,medium,high")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--concurrency", type=int, default=4)
    ap.add_argument("--output-dir", default=".hwp_scratch/eval500/run_" + datetime.now().strftime("%Y%m%d_%H%M"))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    sys.exit(asyncio.run(main_async(args)))


if __name__ == "__main__":
    main()

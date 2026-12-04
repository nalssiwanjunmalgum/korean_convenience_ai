"""tools/eval500_runner.py 의 containment 채점이 작업자 report.score 와 같은지 (실제 호출 없음)."""

from __future__ import annotations

from tools.eval500_runner import Case, score


def test_score_containment_and_exact() -> None:
    cases = [
        Case(id="a", text="x" * 50, protected_spans=[], gold=[(10, 14), (20, 24)]),
        Case(id="b", text="x" * 50, protected_spans=[], gold=[]),
        Case(id="c", text="x" * 50, protected_spans=[], gold=[(5, 8)]),
    ]
    preds = {
        "a": [(10, 16), (20, 24), (30, 33)],  # 조사 포함(containment 적중, exact 미적중) / exact / 오탐
        "b": [],  # 정답 없음 + 빈 예측 → 문서 정답
        "c": None,  # 최종 실패 → 정답 전부 미탐
    }
    sc = score(cases, preds)
    c = sc["containment"]
    assert (c["tp"], c["fp"], c["fn"]) == (2, 1, 1)
    assert c["correct_documents"] == 1 and sc["failed_documents"] == 1
    assert sc["exact"]["tp"] == 1
    assert sc["mean_extra_codepoints"] == 1.0


def test_containment_prefers_tightest_prediction() -> None:
    cases = [Case(id="a", text="x" * 50, protected_spans=[], gold=[(10, 14)])]
    sc = score(cases, {"a": [(5, 20), (10, 15)]})  # 둘 다 덮지만 더 타이트한 (10,15) 를 짝지음
    assert sc["containment"]["tp"] == 1 and sc["mean_extra_codepoints"] == 1.0

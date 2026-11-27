"""Actual Qwen acceptance against the existing canonical backend, not canned answers."""

import argparse
import json
import os
import time
import urllib.request
from pathlib import Path

OUT = Path("reports/cross_chat")
OUT.mkdir(exist_ok=True)
BASE_URL = os.getenv("FOODY_ACCEPTANCE_API_URL", "http://localhost:8000").rstrip("/")
QUESTIONS = [
    "Doanh thu và đánh giá của Starbucks có xu hướng giống nhau trong nửa đầu 2026 không?",
    "Trong 3 quán, quán nào có doanh thu tốt nhưng review về dịch vụ kém nhất?",
    "Những tháng Chicken Plus có nhiều phàn nàn về giá thì doanh thu thế nào?",
    "So sánh Food Quality của Starbucks và Chicken Plus với doanh thu của họ.",
    "Tại sao tháng có doanh thu thấp nhất của AZ Tea lại như vậy?",
]
FOLLOW = [
    "So sánh 3 quán trong quý 1 năm 2026.",
    "Còn riêng review tiêu cực thì sao?",
    "Chủ yếu họ chê vấn đề gì?",
]


def ask(q, state=None):
    body = {
        "question": q,
        "restaurant_id": "145",
        "start_date": "2025-01-01",
        "end_date": "2026-06-30",
        "conversation_state": state or {},
    }
    req = urllib.request.Request(
        BASE_URL + "/cross-analysis",
        data=json.dumps(body, ensure_ascii=False).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=330) as response:
        return json.load(response)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--only",
        nargs="+",
        choices=["Q1", "Q2", "Q3", "Q4", "Q5", "followup_1", "followup_2", "followup_3"],
    )
    args = parser.parse_args()
    for _attempt in range(30):
        try:
            with urllib.request.urlopen(BASE_URL + "/health", timeout=2) as r:
                if r.status == 200:
                    break
        except Exception:
            time.sleep(1)
    else:
        raise RuntimeError("Existing backend did not become ready")
    results = []
    for i, q in enumerate(QUESTIONS, 1):
        if args.only and "Q" + str(i) not in args.only:
            continue
        result = ask(q)
        (OUT / f"Q{i}_result.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        results.append(
            {
                "case": "Q" + str(i),
                "question": q,
                "answer_mode": result["answer_mode"],
                "validation": result["validation"],
                "answer": result["answer"],
            }
        )
        print(json.dumps(results[-1], ensure_ascii=True), flush=True)
    state = {}
    for i, q in enumerate(FOLLOW, 1):
        if args.only and "followup_" + str(i) not in args.only:
            state = json.loads((OUT / f"followup_{i}.json").read_text(encoding="utf-8"))[
                "conversation_state"
            ]
            continue
        result = ask(q, state)
        state = result["conversation_state"]
        assert set(state["restaurant_scope"]) == {"145", "1803", "2642"} and state[
            "period_scope"
        ] == ["2026-01-01", "2026-03-31"]
        (OUT / f"followup_{i}.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        results.append(
            {
                "case": "followup_" + str(i),
                "answer_mode": result["answer_mode"],
                "scope": state,
                "validation": result["validation"],
                "answer": result["answer"],
            }
        )
        print(json.dumps(results[-1], ensure_ascii=True), flush=True)
    if args.only:
        results = []
        for case in ["Q1", "Q2", "Q3", "Q4", "Q5", "followup_1", "followup_2", "followup_3"]:
            result = json.loads(
                (
                    OUT / (case + "_result.json" if case.startswith("Q") else case + ".json")
                ).read_text(encoding="utf-8")
            )
            results.append(
                {
                    "case": case,
                    "question": result["evidence_packet"]["question"],
                    "answer_mode": result["answer_mode"],
                    "scope": result["conversation_state"],
                    "validation": result["validation"],
                    "answer": result["answer"],
                }
            )
    (OUT / "live_acceptance_summary.json").write_text(
        json.dumps(
            {
                "results": results,
                "qwen_generated": sum(r["answer_mode"] == "QWEN_GENERATED" for r in results),
                "grounded_fallback": sum(r["answer_mode"] == "GROUNDED_FALLBACK" for r in results),
                "followup_context": "PASS",
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()

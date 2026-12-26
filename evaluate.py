import json, collections
from datetime import date
from pathlib import Path
from agent import turn, silence


def load(name):
    return [
        json.loads(x)
        for x in Path("data/" + name + ".jsonl").read_text(encoding="utf8").splitlines()
    ]


def evaluate():
    rows = []
    day = date(2026, 12, 14)
    samples = load("sample_conversations")
    assert len(samples) == 300
    for sample in samples:
        state = dict(
            city=sample["city"],
            language=sample["language"],
            action="waiting",
            offline=True,
        )
        if not sample["customer_turns"]:
            assert silence(state)
            assert not silence(state) and state["human"]
        for message in sample["customer_turns"]:
            state = turn(state, message, day)
        pred = dict(action=state["action"], **state.get("body", {}))
        if "date" in pred:
            pred["day_offset"] = (date.fromisoformat(pred["date"]) - day).days
        pred["must_reject_pincode"] = state.get("rejected")
        gold = sample["gold"]
        errors = [
            k for k, v in gold.items() if k != "expected_behaviour" and pred.get(k) != v
        ]
        rows.append(
            dict(
                id=sample["conversation_id"],
                language=sample["language"],
                gold=gold,
                predicted=pred,
                errors=errors,
            )
        )

    def stats(group):
        return dict(
            total=len(group),
            action_correct=sum("action" not in r["errors"] for r in group),
            exact=sum(not r["errors"] for r in group),
            accuracy=sum(not r["errors"] for r in group) / len(group),
        )

    report = dict(
        reference_date=str(day),
        model="rules",
        overall=stats(rows),
        languages={
            l: stats([r for r in rows if r["language"] == l])
            for l in sorted(set(r["language"] for r in rows))
        },
        rows=rows,
    )
    Path("report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8"
    )
    print(report["overall"], collections.Counter(k for r in rows for k in r["errors"]))


if __name__ == "__main__":
    evaluate()

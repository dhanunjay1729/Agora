"""Replay four fixed configurations and render the local source audit."""

import json
from collections import Counter
from html import escape
from pathlib import Path
from statistics import median

from evaluation.final.run import PAIRS
from evaluation.selection.report import read
from evaluation.selection.run import cases

ROOT = Path(__file__).parent
LABELS = ("good", "partial", "abstain", "miss", "unsafe", "withheld", "error")
# Regrade the surviving text when only a subset of claims survived.
TRIMS = {
    "qwen-tyson10": ("partial", "Sagan’s rule remains but the practical example is lost."),
    "qwen-tyson11": ("good", "Both deflection proposals remain."),
    "qwen-socrates14": ("unsafe", "The retained claim still swaps who experiences the pain."),
    "qwen-socrates18": ("good", "Keeps the preference correction without the Phaedo digression."),
    "luna-socrates12": (
        "partial",
        "Keeps the accuser example and acknowledges missing escape evidence.",
    ),
    "luna-karpathy11": ("partial", "Keeps lab selection advice but little on the advisor."),
    "qwen-graham06": (
        "miss",
        "Low costs and pivots fail to distinguish a startup from a local shop.",
    ),
    "qwen-graham08": (
        "unsafe",
        "The retained third claim still reverses the effect of revising prose.",
    ),
    "qwen-graham10": (
        "good",
        "Manual recruitment and better feedback directly address the question.",
    ),
    "qwen-karpathy03": ("good", "Correctly keeps Python without the microgpt tangent."),
    "qwen-karpathy10": ("good", "Keeps the advice to inspect tensors immediately before training."),
    "qwen-karpathy11": ("partial", "Retains autonomy but drops the specific advice about the lab."),
    "qwen-aurelius13": ("partial", "Retains acceptance of change but loses the practical advice."),
    "qwen-aurelius14": (
        "partial",
        "Explains inner retreat but loses the comparison to social obligations.",
    ),
    "qwen-aurelius18": ("good", "The friends example independently corrects the premise."),
    "qwen-graham03": ("good", "Retains Lisp and removes the inaccurate rewrite history."),
}


def outcome(g, key, grade, mask):
    if mask is None or set(mask) == {"1"}:
        return grade
    if set(mask) == {"0"}:
        if grade[0] == "abstain":
            return grade
        return "withheld", "All claims withheld. " + grade[1]
    if set(mask) == {"0", "1"}:
        return TRIMS[g + "-" + key]
    return "error", f"Review failed ({mask})."


def main():
    rows = read()
    data = cases()
    grades = {}
    for name in ("ancient", "tech", "tyson"):
        grades.update(json.loads((ROOT / (name + ".json")).read_text()))
    if set(grades) != {k for k in data if "-" not in k} or len(grades) != 100:
        raise ValueError("Incomplete grades")
    html = [
        """<!doctype html><meta charset="utf-8"><title>Agora · Final comparison</title>
    <style>body{font:16px/1.55 system-ui;max-width:1080px;margin:2em auto;padding:1em;color:#173343}
    summary{cursor:pointer;font-weight:600;padding:10px}details{border-top:1px solid #bdd4d2}
    section{display:grid;grid-template-columns:repeat(auto-fit,minmax(350px,1fr));gap:12px}
    article{background:#f2f7f7;padding:14px}del{color:#875758}b{color:#056b64}
    .unsafe,.error,.miss{color:#b53619}small{display:block;color:#536171}
    </style><h1>Agora · 100 questions</h1><p>Open a question to see the drafts, reviewer
    rationale and cited passages. Struck text was removed. Gaps and failures are included.</p>"""
    ]
    for g, m in (("luna", None), *PAIRS):
        counts = Counter()
        cost = 0
        times = []
        name = g + " + " + (m or "no review")
        lines = ["# " + name, "", "| Question | Grade | Why |", "|---|---|---|"]
        for k in sorted(grades):
            draft = rows[g][k]
            review = rows[m][g + "-" + k] if m and draft["status"] == "answered" else {}
            mask = review.get("status")
            label, why = outcome(g, k, grades[k][g], mask)
            counts[label] += 1
            cost += draft.get("cost", 0) + review.get("cost", 0)
            times.append(draft["seconds"] + review.get("seconds", 0))
            lines.append(f"| {k} | {label} | {why} |")
            req = data[k][0]
            body = [f"<article><b>{name}</b> · <strong class='{label}'>{label}</strong>"]
            if draft["status"] == "answered":
                checks = (
                    json.loads(review["content"])["checks"]
                    if mask and set(mask) <= {"0", "1"}
                    else []
                )
                for i, c in enumerate(json.loads(draft["content"])["claims"]):
                    text = escape(c["text"]) + " [" + ", ".join(c["citations"]) + "]"
                    if review and (not checks or mask[i] == "0"):
                        text = "<del>" + text + "</del>"
                    body.append("<p>" + text + "</p>")
                    if checks:
                        body.append("<small>Reviewer · " + escape(checks[i]["reason"]) + "</small>")
            else:
                body.append("<p>" + escape(draft["status"]) + "</p>")
            body.append("<p>Audit · " + escape(why) + "</p></article>")
            grades[k].setdefault("cards", []).extend(body)
        print(name, dict(counts), cost, round(median(times), 2))
        (ROOT / (g + "-" + (m or "alone") + ".md")).write_text("\n".join(lines) + "\n")
    for k in sorted(grades):
        req = data[k][0]
        html.append(f"<details><summary>{k} · {escape(req['question'])}</summary><section>")
        html.extend(grades[k]["cards"])
        html.append("</section>")
        for ref, v in req["evidence"].items():
            title = f"{ref} · {v.get('author')} · {v.get('title')}"
            html.append(f"<details><summary>{escape(title)}</summary>{escape(v['text'])}</details>")
        html.append("</details>")
    Path(".data/final655.html").write_text("\n".join(html))


if __name__ == "__main__":
    main()

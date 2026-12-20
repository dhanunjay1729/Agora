"""Produce a local, offline comparison with the indexed passages."""

import json
from html import escape as esc
from pathlib import Path

from evaluation.challenge.controls import PAIRS
from evaluation.challenge.run import MODELS, ROOT, digest, inputs

STYLE = """body{max-width:1120px;margin:auto;padding:3vw;background:#faf8f1;color:#203731;
font:16px/1.5 system-ui}h1,h2{font-family:Georgia;font-weight:normal;line-height:1.16}
h1{font-size:40px}h2{font-size:28px}a{color:#165e51}summary{cursor:pointer;padding:10px}
section{display:grid;grid-template-columns:1fr 1fr;gap:14px}article,details{padding:14px;
background:white;border:1px solid #deddd6;border-radius:8px}details{margin:12px 0}
small{color:#366e60}b{color:#92361d}p{font:18px/1.45 Georgia;margin:8px 0}
nav{display:flex;flex-wrap:wrap;gap:14px}select{font:inherit;padding:10px;max-width:100%}
@media(max-width:720px){section{grid-template-columns:1fr}}"""
NAMES = {
    "luna": "GPT-6 Luna",
    "deepseek": "DeepSeek V4.1 Flash",
    "grok": "Grok 4.6",
    "qwen": "Qwen 3.7 Flash",
}
LABELS = {
    "abolition": "Abolition",
    "ownership": "Slave ownership",
    "religion": "Religion and science",
    "democracy": "Democracy · clipped",
    "democracy_full": "Democracy · extended",
    "users": "Startup advice",
    "names": "Hallucinations",
    "crypto": "Missing evidence",
    "achilles": "Achilles",
}
NOTES = {
    "achilles": "Qwen reverses its own first sentence. Gemini accepted both. Check E1.",
    "democracy": "E2 cuts off before Socrates goes home. Compare the extended case.",
    "democracy_full": "Only E3 was added. All four drafts were still withheld.",
    "religion": "Compare Luna and Grok. Their central distinction is nearly identical.",
    "ownership": "The text describes other people’s delight. It does not endorse owning slaves.",
    "abolition": "A statement about rational souls does not establish an abolition policy.",
    "names": "Two drafts failed local checks before the reviewer ran.",
    "users": "Disliking a task and advising others to avoid it are distinct claims.",
    "crypto": "No passage provides a ticker. Abstention is appropriate.",
}


def build():
    requests = inputs()
    out = [
        '<!doctype html><html lang="en"><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        f"<title>Agora · Claim review</title><style>{STYLE}</style>",
        "<header>AGORA &nbsp; / &nbsp; 06.5</header><h1>What the reviewer let through</h1>",
        "Raw drafts with Gemini 2.5 Flash-Lite verdicts. A pass means the reviewer agreed. "
        "Withheld drafts are hidden in the CLI. Invalid drafts and abstentions skipped review.",
        '<nav><a href="#controls">16 reviewer controls</a><a href="#cases">36 drafts</a></nav>',
        '<h2 id="cases">Choose a question</h2><select aria-label="Question" '
        'onchange="show(this.value)">',
    ]
    for key, label in LABELS.items():
        out.append(f'<option value="{key}">{label}</option>')
    out.append("</select>")
    for key in LABELS:
        req = requests[key]
        out.append(f'<div id="{key}" class="case"><h2>{esc(req["question"])}</h2>{NOTES[key]}')
        out.append("<details><summary>Read the supplied evidence</summary>")
        for ref, r in req["evidence"].items():
            out.append(
                f'<a href="{esc(r["url"])}">{ref} · {esc(r["title"])}</a>'
                f" · chunk {r['id']}<p>{esc(r['text'])}</p>"
            )
        out.append("</details><section>")
        for name, label in NAMES.items():
            d = json.loads((ROOT / f"{name}-{key}.json").read_text())
            assert d["hash"] == digest(req) and d["model"] == MODELS[name]
            claims = json.loads(d["content"])["claims"]
            votes = d.get("votes", ["unreviewed"] * len(claims))
            out.append(f"<article><strong>{label}</strong> · {esc(d['status'])}<br>")
            if not claims:
                out.append("No claims returned.")
            if "reason" in d:
                out.append(f"<b>{esc(d['reason'])}</b><br>")
            for c, v in zip(claims, votes, strict=True):
                refs = ", ".join(c["citations"])
                out.append(
                    f"<p>{esc(c['text'])}</p><small>{esc(refs)} · "
                    f"{esc(c['kind'])} · {esc(v)}</small>"
                )
            out.append("</article>")
        out.append("</section></div>")
    out.append(
        '<h2 id="controls">Reviewer controls</h2>Each claim was reviewed separately. '
        "The correct label was hidden. Gemini also passed every claim in the Claude replay."
    )
    for label, (key, ref, good, bad) in PAIRS.items():
        out.append(f"<h3>{label.title()} · {LABELS[key]} · {ref}</h3><section>")
        for expected, text in [("supported", good), ("unsupported", bad)]:
            row = json.loads((ROOT / f"control-{label}-{expected}.json").read_text())
            assert row["hash"] == digest(requests[key]) and row["claim"]["text"] == text
            (vote,) = row["votes"]
            mark = "Correct" if expected == vote else "<b>Miss</b>"
            out.append(
                f"<article>{mark}<p>{esc(text)}</p>Expected {expected} · "
                f"Gemini {esc(vote)}</article>"
            )
        out.append("</section>")
    out.append("""<script>function show(key){for(const el of document.querySelectorAll('.case'))
    el.hidden=el.id!==key}show(document.querySelector('select').value)</script></html>""")
    Path(".data/challenge65.html").write_text("\n".join(out))


if __name__ == "__main__":
    build()

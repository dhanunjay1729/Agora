"""Rebuild the private side-by-side reader, including the actual evidence."""

import json
from html import escape
from pathlib import Path

from agora.ask import validate_draft
from agora.review import select
from evaluation.reviewer.run import ROOT, fixtures

STYLE = """body{margin:auto;max-width:1040px;background:#f6f5ee;color:#203831;
padding:3vw;font:16px/1.5 system-ui}header{letter-spacing:.15em;font-size:13px}
h1,h2,p{font-family:Georgia,serif;font-weight:normal}h1{font-size:40px}
article{padding:20px;background:white;border:1px solid #ced8d3;margin:18px 0}
p{font-size:19px;margin:10px 0}small,a{color:#185c54}nav{display:flex;gap:12px;flex-wrap:wrap}
section{display:grid;grid-template-columns:1fr 1fr;gap:14px}
div{padding:10px;background:#edf1ed}div.no{background:#f9e8de}
summary{cursor:pointer;margin-top:10px}h3{margin-bottom:5px}details{margin-bottom:12px}
@media(max-width:650px){section{grid-template-columns:1fr}}"""


def load(name, mode):
    return json.loads((ROOT / mode / f"{name}.json").read_text())["result"]


def reader():
    out = [
        '<!doctype html><html lang="en"><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        f"<title>Agora · Reviewer audit</title><style>{STYLE}</style>",
        "<header>AGORA &nbsp; / &nbsp; 06.5.3</header><h1>Which claims survived review?</h1>",
        "Same claims and citations, reviewed before and after. The old reviewer blocked the "
        "entire answer on one rejection. Luna can retain independent answers. Reasons are "
        "model outputs. Open the evidence to check them.",
        '<nav><a href="#examples">Real drafts</a><a href="#control">Original controls</a>'
        '<a href="#fresh">Fresh controls</a></nav>',
    ]
    data = list(fixtures())
    for group, title in [
        ("examples", "Real drafts"),
        ("control", "Original controls"),
        ("fresh", "Fresh controls"),
    ]:
        out.append(f'<h1 id="{group}">{title}</h1>')
        for name, req, claims, old in data:
            kind = name.split("-")[0]
            if (kind if kind in ("fresh", "control") else "examples") != group:
                continue
            old = old or load(name, "baseline")
            checks = load(name, "luna")
            valid = validate_draft(req, {"claims": claims})
            result = select(valid["claims"], valid["sources"], checks)
            before = "answered" if all(v == "supported" for v in old) else "withheld"
            out.append(
                f"<article><small>{name}</small><h2>{escape(req['question'])}</h2>"
                f"<strong>{before} → {result['status']}</strong>"
            )
            for claim, v, c, s in zip(claims, old, checks, result["review"], strict=True):
                out.append(
                    f"<p>{escape(claim['text'])}</p>"
                    f"<small>{escape(', '.join(claim['citations']))}</small><section>"
                )
                out.append(f'<div class="{"" if v == "supported" else "no"}">Gemini · {v}</div>')
                action = "retained" if s["kept"] else "omitted"
                out.append(
                    f'<div class="{"" if s["kept"] else "no"}">Luna · {c["support"]} · '
                    f"{c['role']} · {action}</div></section>{escape(c['reason'])}"
                )
            out.append("<details><summary>Inspect cited passages</summary>")
            for ref, row in valid["sources"].items():
                out.append(
                    f'<a href="{escape(row["url"])}">{ref} · {escape(row["title"])}</a>'
                    f"<p>{escape(row['text'])}</p>"
                )
            out.append("</details></article>")
    Path(".data/reviewer.html").write_text("\n".join(out) + "</html>")


if __name__ == "__main__":
    reader()

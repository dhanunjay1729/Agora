"""Build a local, offline side-by-side answer and citation viewer."""

import json
from html import escape
from pathlib import Path

from evaluation.selection.report import read
from evaluation.selection.run import SCREEN, cases


def main():
    data = cases()
    rows = read()
    parts = [
        """<!doctype html><meta charset="utf-8"><title>Agora · Evidence audit</title>
    <style>body{max-width:960px;margin:auto;padding:2rem;font:17px/1.5 system-ui;color:#193545}
    details{border-top:1px solid #bdd4d2;padding:14px}summary{cursor:pointer;font-weight:600}
    b{color:#007569}article{padding:12px;background:#f1f7f6;margin:10px 0}
    small{color:#52677b}p{margin:.4em 0}</style><h1>Agora · Evidence audit</h1>
    <p>Open a question to compare raw drafts. Each digit represents one claim in order.
    A 1 means kept, a 0 means dropped. Length means the review ran out of tokens.
    Evidence IDs belong to one question. Answered means structurally valid only.</p>"""
    ]
    for k in dict.fromkeys([*SCREEN, *data]):
        req, claims = data[k]
        if claims is not None:
            continue
        parts.append(f"<details><summary>{k} · {escape(req['question'])}</summary>")
        for m, items in rows.items():
            if k not in items:
                continue
            row = items[k]
            parts.append(f"<article><b>{m}</b> · {escape(row['status'])}")
            if row["status"] == "answered":
                for c in json.loads(row["content"])["claims"]:
                    refs = ", ".join(c["citations"])
                    parts.append(f"<p>{escape(c['text'])} <small>{c['kind']} · {refs}</small></p>")
                for reviewer, results in rows.items():
                    result = results.get(m + "-" + k)
                    if result:
                        parts.append(f"<small>{reviewer} {escape(result['status'])} &nbsp;</small>")
            parts.append("</article>")
        for ref, src in req["evidence"].items():
            title = f"{ref} · {src.get('author')} · {src.get('title')}"
            parts.append(
                f"<details><summary>{escape(title)}</summary>{escape(src['text'])}</details>"
            )
        parts.append("</details>")
    Path(".data/selection.html").write_text("\n".join(parts))


if __name__ == "__main__":
    main()

"""Build a private offline viewer. Only model outputs and chunk IDs are versioned."""

import json
from pathlib import Path

from agora.ask import context
from agora.storage import read_index
from evaluation.routing.compare import ROOT
from evaluation.routing.run import check


def build():
    data = json.loads((ROOT / "results.json").read_text())
    index = {r["id"]: r for r in read_index(Path(".data"))[1]}
    for k, c in data.items():
        hits = [dict(index[i], score=v) for i, v in zip(c["chunks"], c["scores"], strict=True)]
        req = context(k[:-2], c["question"], hits)
        for r in c["rows"].values():
            if check(req, r) != r["status"]:
                raise ValueError("Validation changed")
        c["evidence"] = req["evidence"]
    page = (
        (ROOT / "viewer.html")
        .read_text()
        .replace("/*CASES*/", json.dumps(data).replace("<", "\\u003c"))
    )
    Path(".data/routing.html").write_text(page)


if __name__ == "__main__":
    build()

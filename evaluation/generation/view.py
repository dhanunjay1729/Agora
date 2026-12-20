"""Build a private offline reader from the local corpus and saved drafts."""

import json
from pathlib import Path

from run import MODELS, PEOPLE, ROOT, frozen

from agora.ask import validate_draft


def build():
    cases = []
    for person in PEOPLE:
        req = frozen(person)
        drafts = []
        for model in MODELS:
            path = ROOT / f"{person}-{model.split('/')[1]}.json"
            retry = path.with_suffix(".retry.json")
            record = json.loads((retry if retry.exists() else path).read_text())
            spec = json.loads((ROOT / "cases.json").read_text())[person]
            assert record["model"] == model and record["input_sha256"] == spec["hash"]
            assert record["question"] == req["question"]
            try:
                status = validate_draft(req, json.loads(record["content"]))["status"]
            except ValueError as exc:
                status = str(exc)
            assert status == record["status"]
            drafts.append(
                dict(
                    model=model.split("/")[1],
                    retry=retry.exists(),
                    status=status,
                    claims=json.loads(record["content"])["claims"],
                )
            )
        cases.append(dict(**req, drafts=drafts))
    template = (ROOT / "viewer.html").read_text()
    Path(".data/compare64.html").write_text(
        template.replace("/*DATA*/", json.dumps(cases).replace("<", "\\u003c"))
    )


if __name__ == "__main__":
    build()

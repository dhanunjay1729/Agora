"""Reviewed sources. A personality groups evidence, it does not assert who spoke."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path

from agora.editions import EditionText
from agora.ingest import APOLOGY, Edition, extract_paragraphs
from agora.media import Media

RECIPE_TITLE = "A Recipe for Training Neural Networks"
RECIPE_URL = "https://karpathy.github.io/2019/04/25/recipe/"
RECIPE_DIGEST = "0f33064d08a2310930e269eab45fcba70ce1a868e6e8290e2505a7cb5e456bd5"


class ArticleBlocks(HTMLParser):
    """Preserve inline text and list items in this reviewed article's markup."""

    def __init__(self):
        super().__init__()
        self.blocks = []
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"style", "script", "iframe", "svg"}:
            self.hidden += 1
        elif tag in {"br", "td", "th"}:
            self.parts.append(" ")

    def flush(self):
        text = " ".join("".join(self.parts).split())
        if text:
            self.blocks.append(text)
        self.parts.clear()

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag in {"style", "script", "iframe", "svg"}:
            self.hidden -= 1
        elif tag in {"li", "p", "pre", "h2", "h3", "h4", "tr"}:
            self.flush()


def recipe_paragraphs(raw: bytes) -> list[str]:
    return article_paragraphs(raw, RECIPE_TITLE, RECIPE_URL, "Apr 25, 2019", RECIPE_DIGEST)


def article_paragraphs(raw, title, url, date_label, digest):
    html = raw.decode("utf-8-sig").replace("\r\n", "\n")
    header, marker, rest = html.partition('<article class="post-content">')
    body, end, _ = rest.partition("</article>")
    if (
        not marker
        or not end
        or html.count("<article") != 1
        or f"<h1>{title}</h1>" not in header
        or date_label not in header
        or url.removeprefix("https://") not in header
        or sha256(body.encode()).hexdigest() != digest
    ):
        raise ValueError("Unexpected Karpathy article or changed body. Review the edition.")
    parser = ArticleBlocks()
    parser.feed(body)
    parser.close()
    parser.flush()
    return parser.blocks


@dataclass(frozen=True)
class Source:
    person_id: str
    personality: str
    kind: str
    title: str
    author: str
    url: str
    extract: Callable[[bytes], list[str]]
    translator: str | None = None
    published: str | None = None


SOURCES = {
    "apology": Source(
        "socrates",
        APOLOGY.personality,
        "book",
        APOLOGY.title,
        APOLOGY.author,
        APOLOGY.url,
        extract_paragraphs,
        translator=APOLOGY.translator,
    ),
    "recipe": Source(
        "karpathy",
        "Andrej Karpathy",
        "article",
        RECIPE_TITLE,
        "Andrej Karpathy",
        RECIPE_URL,
        recipe_paragraphs,
        published="2019-04-25",
    ),
}


def dialogue_blocks(raw: bytes, edition: Edition) -> list[str]:
    """Keep short exchanges together and retain printed character labels."""
    blocks = []
    pending = []
    words = 0
    for paragraph in extract_paragraphs(raw, edition):
        size = len(paragraph.split())
        if pending and words + size > 130:
            blocks.append(" ".join(pending))
            pending = []
            words = 0
        pending.append(paragraph)
        words += size
    if pending:
        blocks.append(" ".join(pending))
    return blocks


DIALOGUES = [
    Edition(
        "crito",
        "Socrates",
        "Crito",
        "Plato",
        "Benjamin Jowett",
        1657,
        "SOCRATES:  Why have you come at this hour, Crito? it must be quite early.",
        "whither he leads.",
        "dac0450824c64d6b2afda68cabdb291c0f585167cb03c6236570101639df0298",
    ),
    Edition(
        "euthyphro",
        "Socrates",
        "Euthyphro",
        "Plato",
        "Benjamin Jowett",
        1642,
        "EUTHYPHRO: Why have you left the Lyceum, Socrates? and what are you",
        "through ignorance, and that now I am about to lead a better life.",
        "6236ea472816fec92d0b8bf94f6513f11cb640e2a0eac4729144f72716047252",
    ),
    Edition(
        "meno",
        "Socrates",
        "Meno",
        "Plato",
        "Benjamin Jowett",
        1643,
        "MENO: Can you tell me, Socrates, whether virtue is acquired by teaching",
        "service to the Athenian people.",
        "d300d0ff8f681a1769a5948eb66f6ed2ca2cca86258d504e98af42acdf78977d",
    ),
    Edition(
        "phaedo",
        "Socrates",
        "Phaedo",
        "Plato",
        "Benjamin Jowett",
        1658,
        "ECHECRATES: Were you yourself, Phaedo, in the prison with Socrates on",
        "wisest and justest and best.",
        "4c9ff2fb71ce63eacaf6e8790bd214f582f82e79b5cae6bb236aebb5aac92b70",
    ),
    Edition(
        "gorgias",
        "Socrates",
        "Gorgias",
        "Plato",
        "Benjamin Jowett",
        1672,
        "CALLICLES: The wise man, as the proverb says, is late for a fray, but",
        "Callicles, is nothing worth.",
        "5a21d2f830ca18b7049636126b06be99a090a47b77563e1a34297451d9135b66",
    ),
]
for edition in DIALOGUES:
    SOURCES[edition.slug] = Source(
        "socrates",
        edition.personality,
        "book",
        edition.title,
        edition.author,
        edition.url,
        partial(dialogue_blocks, edition=edition),
        translator=edition.translator,
    )


def article(title, path, date_label, digest):
    url = "https://karpathy.github.io/" + path + "/"
    return Source(
        "karpathy",
        "Andrej Karpathy",
        "article",
        title,
        "Andrej Karpathy",
        url,
        partial(article_paragraphs, title=title, url=url, date_label=date_label, digest=digest),
        published=path[:10].replace("/", "-"),
    )


SOURCES.update(
    {
        "feature-learning-escapades": article(
            "Feature Learning Escapades",
            "2014/07/03/feature-learning-escapades",
            "Jul 3, 2014",
            "8f56f210bc914f67a35d3029f5762964e17d1c95acf581517a9bc2a7ed64c7eb",
        ),
        "lecun1989": article(
            "Deep Neural Nets: 33 years ago and 33 years from now",
            "2022/03/14/lecun1989",
            "Mar 14, 2022",
            "532c64c3cf81873ac21ceed2ce41ff2ef0d591d0358f00efa009697e7a1db456",
        ),
        "manually-classifying-cifar10": article(
            "Lessons learned from manually classifying CIFAR-10",
            "2011/04/27/manually-classifying-cifar10",
            "Apr 27, 2011",
            "6c586b3fb2f627c95751e291c9dc8539f13a5669e8bd1d0945de3dad838591d7",
        ),
        "microgpt": article(
            "microgpt",
            "2026/02/12/microgpt",
            "Feb 12, 2026",
            "0898eaecf77431968402efd91aff844a2d25bc5c56649c3a3b158da991b3ab29",
        ),
        "phd": article(
            "A Survival Guide to a PhD",
            "2016/09/07/phd",
            "Sep 7, 2016",
            "fd8dbbe516c08cdf717b8ae7c4da5a06631164781875a5a01a3257d70af8eb74",
        ),
        "quantifying-hacker-news": article(
            "Quantifying Hacker News with 50 days of data",
            "2013/11/27/quantifying-hacker-news",
            "Nov 27, 2013",
            "fb156289b947a69991cce19a6be03a61304c4589d8112a5c4d1bb1382cb8306e",
        ),
        "quantifying-productivity": article(
            "Quantifying Productivity",
            "2014/08/03/quantifying-productivity",
            "Aug 3, 2014",
            "cb7c54b9c83fc9d1ab28b248e2c750b73d1dd7d69fc9e1b7b3eee9515014bc2d",
        ),
        "rl": article(
            "Deep Reinforcement Learning: Pong from Pixels",
            "2016/05/31/rl",
            "May 31, 2016",
            "cba77a8c327ef90fe57cd9b72032fbb6dc208ad989dbbc7d2ddb27867b71c45d",
        ),
        "rnn-effectiveness": article(
            "The Unreasonable Effectiveness of Recurrent Neural Networks",
            "2015/05/21/rnn-effectiveness",
            "May 21, 2015",
            "920bb5644d7eb94e5bc2378fb61164e8f93259ac3c6d428a84268348ffe497b7",
        ),
        "selfie": article(
            "What a Deep Neural Network thinks about your #selfie",
            "2015/10/25/selfie",
            "Oct 25, 2015",
            "b38408bc4b25162c89d0ddc1332d19a430dcb4c09c53069dcfa21d7bb1ab7016",
        ),
        "state-of-computer-vision": article(
            "The state of Computer Vision and AI: we are really, really far away.",
            "2012/10/22/state-of-computer-vision",
            "Oct 22, 2012",
            "612040d208b52858abc69e91dc28f736c3d8311d98d0fa836d4f89b1c45bd4e3",
        ),
        "imagenet": article(
            "What I learned from competing against a ConvNet on ImageNet",
            "2014/09/02/what-i-learned-from-competing-against-a-convnet-on-imagenet",
            "Sep 2, 2014",
            "2afaed52b396b88b65f290f7322413f046e2461d02dd617907dc78a27224d980",
        ),
    }
)


# Transcript URLs identify the indexed edition. Original links point to the recording or post.
MEDIA = {
    "podcast-dwarkesh": (
        "podcast",
        "Dwarkesh Podcast — AGI is still a decade away",
        "2025-10-17",
        "https://www.dwarkesh.com/p/andrej-karpathy",
        Media(
            "dw",
            "https://www.youtube.com/watch?v=lXUZvyajciY",
            "dab2caa5e8cc586b8dec31e48180be38f275b79382b4e502f7e288977ac2dcb8",
        ),
    ),
    "interview-zhan": (
        "interview",
        "Stephanie Zhan — From vibe coding to agentic engineering",
        "2026-08-29",
        "https://singjupost.com/andrej-karpathy-from-vibe-coding-to-agentic-engineering-w-stephanie-zhan-transcript/",
        Media(
            "zhan",
            "https://www.youtube.com/watch?v=96jN2OCOfLs",
            "40f5fb0b60d81d14f60749a53ba6a924de10c497ca9e45cd700ecaa120edb585",
        ),
    ),
    "podcast-no-priors": (
        "podcast",
        "No Priors — Code agents, autoresearch and the loopy era",
        "2026-03-20",
        "https://gist.githubusercontent.com/idvorkin-ai-tools/0de1c2615dfb58182ac149cdbec53977/raw/4f41815ec1e5ef98abd8d2ab7043c7d070ba041d/karpathy-no-priors-transcript.md",
        Media(
            "no",
            "https://www.youtube.com/watch?v=kwSVtQ7dziU",
            "7f157a63bf94b99c57cd58e738dc425626ff093e788e344edee61547100ab993",
        ),
    ),
    "talk-yc": (
        "talk",
        "Y Combinator — Software Is Changing (Again)",
        "2025-06-20",
        "https://singjupost.com/andrej-karpathy-software-is-changing-again/",
        Media(
            "yc",
            "https://www.youtube.com/watch?v=LCEmiRjPEtQ",
            "3ad03afbb16536429f59c4e97d4599047840621a0ec6d1d2532d0999ade9e8ac",
        ),
    ),
    "x-copilot": (
        "x-excerpt",
        "GitHub Copilot",
        "2024-04-10",
        "https://simonwillison.net/2024/Apr/11/andrej-karpathy/",
        Media(
            "x",
            "https://x.com/karpathy/status/1778190718487634160",
            "b98c7398f1c7bc46e41f0dca23899aad8c243457deb0c7a20d13536f3fd117d5",
        ),
    ),
    "x-reward-model": (
        "x-excerpt",
        "Reward models",
        "2024-08-07",
        "https://simonwillison.net/2024/Aug/8/andrej-karpathy/",
        Media(
            "x",
            "https://x.com/karpathy/status/1821277264996352246",
            "ccb24b0be15ca6776b5275216e240ec0f78835c5c8de8a3fd9bcf7b45ea17e50",
        ),
    ),
    "x-programs": (
        "x-excerpt",
        "Verifiable tasks",
        "2025-11-16",
        "https://simonwillison.net/2025/Nov/16/andrej-karpathy/",
        Media(
            "x",
            "https://x.com/karpathy/status/1990116666194456651",
            "640bf6e53eb08f8827f77688c2e7dcc9ba5477b71a48699ba12d84341df3e362",
        ),
    ),
    "x-vibe-coding": (
        "x-excerpt",
        "Vibe coding",
        "2025-02-02",
        "https://simonwillison.net/2025/Feb/6/andrej-karpathy/",
        Media(
            "x",
            "https://x.com/karpathy/status/1886192184808149383",
            "f6fe394c710a1709298837e8c7969d868034ccdf2784cb7976e2603dbd1e4bed",
        ),
    ),
    "x-programming": (
        "x-excerpt",
        "Changes in programming",
        "2026-02-25",
        "https://simonwillison.net/2026/Feb/26/andrej-karpathy/",
        Media(
            "x",
            "https://x.com/karpathy/status/2026731645169185220",
            "381ca3d5ec5969821756a2908b8127e52f099eaa3c09ded3d5ff4c983f9803fc",
        ),
    ),
    "micrograd": (
        "lecture",
        "Building micrograd",
        None,
        "https://raw.githubusercontent.com/ckaraneen/whisperzh/91fe2297eb196a256a646a6989c5f5e62d0d09ac/micrograd/micrograd.tsv",
        Media(
            "tsv",
            "https://www.youtube.com/watch?v=VMj-3S1tku0",
            "bf2dac7d2467ff1e8c07f618641a7a07a99153bcbda89d34319d4f09d9b22b62",
        ),
    ),
    "minbpe": (
        "lecture",
        "Building the GPT tokenizer",
        None,
        "https://raw.githubusercontent.com/ckaraneen/whisperzh/91fe2297eb196a256a646a6989c5f5e62d0d09ac/minbpe/minbpe.tsv",
        Media(
            "tsv",
            "https://www.youtube.com/watch?v=zduSFxRajkE",
            "467b9a731d764b6d1d23594cbeba5bf30463fa6a0f372e6d3c4eabe59997d9c0",
        ),
    ),
    "nanogpt": (
        "lecture",
        "Building GPT from scratch",
        None,
        "https://raw.githubusercontent.com/ckaraneen/whisperzh/91fe2297eb196a256a646a6989c5f5e62d0d09ac/nanoGPT/nanoGPT.tsv",
        Media(
            "tsv",
            "https://www.youtube.com/watch?v=kCc8FmEb1nY",
            "4ac38f96ab294793ef6b70e11d505dd6c0a55ea0af631a67e9ff84ec34d8ad47",
        ),
    ),
    "makemore1": (
        "lecture",
        "Makemore 1 — Bigram language models",
        None,
        "https://raw.githubusercontent.com/ckaraneen/whisperzh/91fe2297eb196a256a646a6989c5f5e62d0d09ac/makemore1/makemore1.tsv",
        Media(
            "tsv",
            "https://www.youtube.com/watch?v=PaCmpygFfXo",
            "62b2389248bc36dc8dfde76d7d057a84786718ea8f8f1f66b4c5130dc01e9184",
        ),
    ),
    "makemore2": (
        "lecture",
        "Makemore 2 — Multilayer perceptrons",
        None,
        "https://raw.githubusercontent.com/ckaraneen/whisperzh/91fe2297eb196a256a646a6989c5f5e62d0d09ac/makemore2/makemore2.tsv",
        Media(
            "tsv",
            "https://www.youtube.com/watch?v=TCH_1BHY58I",
            "6e0ef57aa49fe0989a365b794289c171c66f20e93ede67e223319deeeba6b5db",
        ),
    ),
    "makemore3": (
        "lecture",
        "Makemore 3 — Activations, gradients and BatchNorm",
        None,
        "https://raw.githubusercontent.com/ckaraneen/whisperzh/91fe2297eb196a256a646a6989c5f5e62d0d09ac/makemore3/makemore3.tsv",
        Media(
            "tsv",
            "https://www.youtube.com/watch?v=P6sfmUTpUmc",
            "5c1b068bdc4989f1d1cecae1fb4d971a22f410feed796e64dc34b85fe4b55a3c",
        ),
    ),
    "makemore4": (
        "lecture",
        "Makemore 4 — Backpropagation",
        None,
        "https://raw.githubusercontent.com/ckaraneen/whisperzh/91fe2297eb196a256a646a6989c5f5e62d0d09ac/makemore4/makemore4.tsv",
        Media(
            "tsv",
            "https://www.youtube.com/watch?v=q8SA3rM6ckI",
            "74153165f947548273c735c7d204c22206bb56d5ff5199d5d81058b626596dcf",
        ),
    ),
    "makemore5": (
        "lecture",
        "Makemore 5 — WaveNet",
        None,
        "https://raw.githubusercontent.com/ckaraneen/whisperzh/91fe2297eb196a256a646a6989c5f5e62d0d09ac/makemore5/makemore5.tsv",
        Media(
            "tsv",
            "https://www.youtube.com/watch?v=t3YJ5hKiMQ0",
            "5c10a5513d39484b9a8c786f09e44a21c1b0e929c37b0b78657a0a5e5c0a4b33",
        ),
    ),
}
for slug, (kind, title, published, url, extractor) in MEDIA.items():
    SOURCES[slug] = Source(
        "karpathy",
        "Andrej Karpathy",
        kind,
        title,
        "Andrej Karpathy",
        url,
        extractor,
        published=published,
    )


def library():
    names = {"graham": "Paul Graham", "tyson": "Neil deGrasse Tyson", "aurelius": "Marcus Aurelius"}
    data = json.loads(Path(__file__).with_name("library.json").read_text(encoding="utf-8"))
    for slug, record in data.items():
        person = record["person"]
        adapter = record["adapter"]
        digest = record["digest"]
        extractor = (
            Media(adapter, record["original"], digest)
            if "original" in record
            else EditionText(adapter, digest)
        )
        yield (
            slug,
            Source(
                person,
                names[person],
                record["kind"],
                record["title"],
                names[person],
                record["url"],
                extractor,
                record.get("translator"),
                record.get("published"),
            ),
        )


for slug, source in library():
    if slug in SOURCES:
        raise ValueError(f"Duplicate source {slug}")
    SOURCES[slug] = source

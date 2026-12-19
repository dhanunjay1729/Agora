"""Reviewed sources. A personality groups evidence, it does not assert who spoke."""

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from hashlib import sha256
from html.parser import HTMLParser

from agora.ingest import APOLOGY, Edition, extract_paragraphs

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

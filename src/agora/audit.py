"""Verify stored word ranges against cached sources without any downloads."""

from collections import defaultdict
from pathlib import Path

from agora.catalog import SOURCES
from agora.storage import cached_sources, read_index


def audit(data_dir: Path) -> list[dict]:
    metadata, rows = read_index(data_dir)
    raw = cached_sources(data_dir, metadata)
    groups = defaultdict(list)
    for row in rows:
        groups[row["source_id"]].append(row)
    reports = []
    for source in metadata["sources"]:
        slug = source["slug"]
        blocks = [p.split() for p in SOURCES[slug].extract(raw[slug])]
        if len(blocks) != source["paragraph_count"] or len(groups[slug]) != source["chunk_count"]:
            raise ValueError(f"Incorrect block or chunk count for {slug}")
        ends = [0] * len(blocks)
        for row in groups[slug]:
            i = row["paragraph"] - 1
            start, end = row["word_start"], row["word_end"]
            if (
                not 0 <= i < len(blocks)
                or not 0 <= start <= ends[i] < end <= len(blocks[i])
                or row["text"] != " ".join(blocks[i][start:end])
            ):
                raise ValueError(f"Incorrect text or offsets in {slug} chunk {row['id']}")
            ends[i] = end
        if ends != [len(block) for block in blocks]:
            raise ValueError(f"Incomplete coverage in {slug}")
        reports.append(dict(slug=slug, words=sum(ends), chunks=len(groups[slug])))
    return reports


if __name__ == "__main__":
    for report in audit(Path(".data")):
        print("{slug}: {words} words, {chunks} chunks".format(**report))

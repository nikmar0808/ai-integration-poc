"""Offline tests of the chunker: no database, no model."""
from poc.rag.chunk import chunk_markdown, load_chunks, slug, windows

MD = """# Pump manual

Intro text that belongs to no section is ignored.

## Bearing overheating
Stop the pump above 85 C.

## Seal leaks
A few drops are allowed.
"""


def test_one_chunk_per_short_section_with_title_and_heading():
    chunks = chunk_markdown("pump-x", MD)
    assert [c.id for c in chunks] == ["pump-x#bearing-overheating-1", "pump-x#seal-leaks-1"]
    assert chunks[0].text == "Pump manual > Bearing overheating: Stop the pump above 85 C."
    assert chunks[0].section_key == "pump-x#bearing-overheating"


def test_long_section_is_cut_into_overlapping_windows():
    words = [f"w{i}" for i in range(150)]
    parts = windows(words, size=120, overlap=20)
    assert [len(p) for p in parts] == [120, 50]
    assert parts[1][0] == "w100"          # the last 20 words of the first window start the second


def test_slug():
    assert slug("Valve will not close fully") == "valve-will-not-close-fully"


def test_real_manuals_chunk_and_every_golden_section_exists():
    import json
    from pathlib import Path
    keys = {c.section_key for c in load_chunks()}
    golden = [json.loads(x) for x in Path("eval/golden.jsonl").read_text(encoding="utf-8").splitlines()]
    for g in golden:
        for s in g["expected_sections"]:
            assert s in keys, f"{g['id']} expects {s}, which no manual has"

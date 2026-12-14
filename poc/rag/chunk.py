"""Cut the manuals into chunks: the pieces that are embedded, stored and retrieved.

One chunk per '## ' section; a section longer than MAX_WORDS is cut into overlapping windows,
so that no chunk is too long to be matched precisely, and a sentence cut at a window's edge
also appears whole in the next window. Each chunk starts with the manual's title and the
section heading: the same words in a different manual (a "seal leak" on a pump and on a
transformer) then embed differently.
"""
import re
from dataclasses import dataclass
from pathlib import Path

MANUALS_DIR = Path("docs/manuals")
MAX_WORDS = 120       # longest chunk, in words (about 160 tokens: well inside the model's 512)
OVERLAP_WORDS = 20    # words repeated at the start of the next window


@dataclass(frozen=True)
class Chunk:
    id: str           # "pump-p100#bearing-overheating-1": manual, section, window number
    doc: str          # "pump-p100": the file name without .md
    section: str      # "Bearing overheating": the heading as written
    text: str         # what is embedded and shown to the model

    @property
    def section_key(self) -> str:
        """The section this chunk came from; the golden set names expected sections this way."""
        return self.id.rsplit("-", 1)[0]


def slug(text: str) -> str:
    """'Valve will not close fully' -> 'valve-will-not-close-fully'."""
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def split_sections(markdown: str) -> tuple[str, list[tuple[str, str]]]:
    """Return the '# ' title and a list of (heading, body) for every '## ' section."""
    title, sections, heading, lines = "", [], None, []
    for line in markdown.splitlines():
        if line.startswith("# "):
            title = line[2:].strip()
        elif line.startswith("## "):
            if heading is not None:
                sections.append((heading, " ".join(lines).strip()))
            heading, lines = line[3:].strip(), []
        elif heading is not None and line.strip():
            lines.append(line.strip())
    if heading is not None:
        sections.append((heading, " ".join(lines).strip()))
    return title, sections


def windows(words: list[str], size: int = MAX_WORDS, overlap: int = OVERLAP_WORDS) -> list[list[str]]:
    """[w0..w149] with size 120, overlap 20 -> [w0..w119], [w100..w149]."""
    if len(words) <= size:
        return [words]
    step = size - overlap
    return [words[i:i + size] for i in range(0, len(words) - overlap, step)]


def chunk_markdown(doc: str, markdown: str) -> list[Chunk]:
    title, sections = split_sections(markdown)
    chunks = []
    for heading, body in sections:
        for n, part in enumerate(windows(body.split()), start=1):
            chunks.append(Chunk(id=f"{doc}#{slug(heading)}-{n}", doc=doc, section=heading,
                                text=f"{title} > {heading}: {' '.join(part)}"))
    return chunks


def load_chunks(folder: Path = MANUALS_DIR) -> list[Chunk]:
    """Every manual in the folder, in file-name order, so that runs are repeatable."""
    chunks = []
    for path in sorted(folder.glob("*.md")):
        chunks += chunk_markdown(path.stem, path.read_text(encoding="utf-8"))
    return chunks

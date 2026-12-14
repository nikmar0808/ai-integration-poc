"""python -m poc.rag.ingest : chunk every manual, embed the chunks, rebuild the table."""
import time

from .chunk import load_chunks
from .embed import embed_passages
from .store import connect, rebuild


def ingest() -> int:
    chunks = load_chunks()
    vectors = embed_passages([c.text for c in chunks])
    with connect() as conn:
        rebuild(conn, chunks, vectors)
    return len(chunks)


if __name__ == "__main__":
    started = time.perf_counter()
    n = ingest()
    print(f"ingested {n} chunks in {time.perf_counter() - started:.1f} s")

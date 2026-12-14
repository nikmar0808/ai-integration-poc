"""Embeddings on the laptop's CPU: text in, 384 numbers out, no API key, no cost.

fastembed runs a small open model (BAAI/bge-small-en-v1.5, quantised, about 64 MB) with ONNX Runtime.
The model is downloaded once from Hugging Face into FASTEMBED_CACHE_PATH (default: .models in the
repository folder, ignored by Git). Passages and questions are embedded slightly differently: bge models expect
a short instruction in front of a question, which query_embed adds.
"""
import os

# Windows without Developer Mode cannot make symbolic links; Hugging Face then copies files and warns.
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

MODEL_NAME = "BAAI/bge-small-en-v1.5"
DIMS = 384

_model = None


def _get():
    global _model
    if _model is None:  # loading takes 1 to 14 s (round 0), so it is done once per process
        from fastembed import TextEmbedding
        _model = TextEmbedding(MODEL_NAME, cache_dir=os.environ.get("FASTEMBED_CACHE_PATH", ".models"))
    return _model


def embed_passages(texts: list[str]) -> list:
    """One numpy vector per text, in the same order."""
    return list(_get().embed(texts))


def embed_query(question: str):
    return next(iter(_get().query_embed(question)))

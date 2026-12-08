"""Embedding (semantic) search for the UI. Multilingual, so Arabic and English queries both work.

Needs:  pip install sentence-transformers   (first use downloads the model, about 470 MB)
Embeddings are cached in data/processed/ so only the first search is slow.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd

import logic

MODEL = os.getenv("EMBED_MODEL", "paraphrase-multilingual-MiniLM-L12-v2")
CACHE = logic.ROOT / "data" / "processed"
TYPE_AR = {"Apartment": "شقة", "Villa": "فيلا", "Townhouse": "تاون هاوس", "Twin House": "توين هاوس",
           "Penthouse": "بنتهاوس", "Duplex": "دوبلكس", "Studio": "ستوديو", "Chalet": "شاليه"}
Embedder = Callable[[list[str]], np.ndarray]
_model = None


def available() -> bool:
    """True if sentence-transformers is installed. Does not import it (importing torch is slow)."""
    import importlib.util
    return importlib.util.find_spec("sentence_transformers") is not None


def default_embedder(texts: list[str]) -> np.ndarray:
    global _model
    from sentence_transformers import SentenceTransformer
    if _model is None:
        _model = SentenceTransformer(MODEL)
    return np.asarray(_model.encode(list(texts), normalize_embeddings=True, batch_size=64,
                                    show_progress_bar=False), dtype="float32")


def ar_names(root: Path = logic.ROOT) -> dict[str, str]:
    p = root / "data/reference/neighborhoods.csv"
    if not p.exists():
        return {}
    d = pd.read_csv(p).dropna(subset=["name_ar"])
    return dict(zip(d["neighborhood"], d["name_ar"]))


def listing_text(r: pd.Series, names_ar: dict[str, str] | None = None) -> str:
    ok = lambda v: pd.notna(v) and str(v) != ""
    names_ar = names_ar or {}
    parts = [str(r["type"]) if ok(r["type"]) else "", TYPE_AR.get(r["type"], ""),
             f"in {r['area']}" if ok(r["area"]) else "", names_ar.get(r["area"], ""),
             str(r["city"]) if ok(r["city"]) else ""]
    if ok(r["beds"]): parts.append(f"{int(r['beds'])} bedrooms")
    if ok(r["size"]): parts.append(f"{r['size']:.0f} sqm")
    if ok(r["price"]): parts.append(f"price {r['price']:,.0f} EGP")
    if ok(r["developer"]): parts.append(f"developer {r['developer']}")
    if ok(r["completion"]): parts.append(str(r["completion"]))
    return " ".join(p for p in parts if p)


def build_matrix(df: pd.DataFrame, embedder: Embedder | None = None, cache_dir: Path = CACHE,
                 names_ar: dict[str, str] | None = None) -> tuple[list[str], np.ndarray]:
    """Embed every listing once; reuse the .npy cache while the texts do not change."""
    embedder = embedder or default_embedder
    names_ar = ar_names() if names_ar is None else names_ar
    texts = [listing_text(r, names_ar) for _, r in df.iterrows()]
    key = hashlib.sha1(("\n".join(texts) + MODEL).encode("utf-8")).hexdigest()[:12]
    path = cache_dir / f"ui_embeddings_{key}.npy"
    if path.exists():
        return list(df["id"]), np.load(path)
    mat = np.vstack([embedder(texts[i:i + 256]) for i in range(0, len(texts), 256)]) if texts else np.zeros((0, 1))
    cache_dir.mkdir(parents=True, exist_ok=True)
    np.save(path, mat)
    return list(df["id"]), mat


def scores(index: tuple[list[str], np.ndarray], query: str, embedder: Embedder | None = None) -> pd.Series:
    """Cosine similarity of the query to every listing (higher = closer). Index = listing id."""
    ids, mat = index
    q = (embedder or default_embedder)([query])[0]
    q = q / (np.linalg.norm(q) or 1.0)
    return pd.Series(mat @ q, index=ids)
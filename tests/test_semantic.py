import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ui"))
import logic, semantic

VOCAB = ["villa", "apartment", "cairo", "zayed", "sheikh", "new", "3", "bedrooms", "فيلا", "شقة", "الشيخ", "زايد"]


def stub(texts):  # tiny bag-of-words embedder, enough to test ranking and caching
    out = np.array([[t.lower().split().count(w) for w in VOCAB] for t in texts], dtype="float32")
    return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)


def frame():
    return logic.normalize(pd.DataFrame({
        "id": ["A", "B", "C"], "property_type": ["Villa", "Apartment", "Villa"],
        "neighborhood": ["New Cairo", "Sheikh Zayed", "Sheikh Zayed"], "city": ["Cairo", "Giza", "Giza"],
        "bedrooms": [4, 3, 5], "size_sqm": [300, 120, 400], "price_egp": [2e7, 5e6, 3e7]}))


def test_ranking_english_and_arabic(tmp_path):
    df = frame()
    idx = semantic.build_matrix(df, stub, tmp_path, names_ar={"Sheikh Zayed": "الشيخ زايد"})
    s = semantic.scores(idx, "villa sheikh zayed", stub)
    assert s.idxmax() == "C"
    assert semantic.scores(idx, "شقة الشيخ زايد", stub).idxmax() == "B"


def test_cache_is_reused(tmp_path):
    df, calls = frame(), []
    def counting(t):
        calls.append(len(t)); return stub(t)
    semantic.build_matrix(df, counting, tmp_path, names_ar={})
    semantic.build_matrix(df, counting, tmp_path, names_ar={})
    assert calls == [3]
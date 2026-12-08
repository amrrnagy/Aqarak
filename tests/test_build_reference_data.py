import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_reference_data as b


def test_match_exact_partial_none():
    assert b.match_place("New Cairo City")[4] == "exact"
    assert b.match_place("Fifth Settlement")[2] == 30.0131
    assert b.match_place("Sheikh Zayed City")[1] == "الشيخ زايد"
    assert b.match_place("Palm Hills New Cairo Extension")[4] == "partial"
    assert b.match_place("Totally Unknown Place") is None


def test_build_writes_files(tmp_path):
    raw = tmp_path / "raw"; raw.mkdir()
    pd.DataFrame({"neighborhood": ["New Cairo City", "Zamalek", "Nowhere Ville"],
                  "city": ["Cairo", "Cairo", "Cairo"], "property_type": ["Villa", "Apartment", "Villa"],
                  "developer": ["SODIC", None, None]}).to_csv(raw / "listings.csv", index=False)
    r = b.build(raw, tmp_path / "ref")
    assert set(r["missing"]["neighborhood"]) == {"Nowhere Ville"}
    assert (tmp_path / "ref" / "aliases.csv").exists()
    assert "Emaar Misr" in set(r["aliases_unmatched"]["canonical"])
    al = r["aliases"]
    assert ((al["kind"] == "type") & (al["alias"] == "شقة") & (al["canonical"] == "Apartment")).any()


def test_names_from_real_run_now_match():
    missing_before = ["Beverly Hills", "Miami", "South of Academy", "Marassi", "Dreamland Compound", "Kafr Abdo",
                      "Mandara", "Hacienda Bay", "Haram", "Sidi Beshr", "Glim", "Westown Area", "Il Monte Galala",
                      "Smoha", "Al Motamayez District", "Amwaj", "Ain Shams", "1st Settlement", "3rd Settlement",
                      "Al Galala City", "Marina 1", "Porto Marina"]
    assert [n for n in missing_before if b.match_place(n) is None] == []
    assert b.match_place("Glim")[2] == b.match_place("Gleem")[2]


def test_demo_listings_count_for_alias_check(tmp_path):
    raw = tmp_path / "raw"; raw.mkdir(); demo = tmp_path / "demo"; demo.mkdir()
    pd.DataFrame({"neighborhood": ["Zamalek"], "city": ["Cairo"], "property_type": ["Villa"]}).to_csv(raw / "listings.csv", index=False)
    pd.DataFrame({"neighborhood": ["Zamalek"], "city": ["Cairo"], "property_type": ["Duplex"],
                  "developer": ["Talaat Mostafa Group"]}).to_csv(demo / "demo_listings.csv", index=False)
    r = b.build(raw, tmp_path / "ref")
    un = set(r["aliases_unmatched"]["canonical"])
    assert "Duplex" not in un and "Talaat Mostafa Group" not in un and "Emaar Misr" in un
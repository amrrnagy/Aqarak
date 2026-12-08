"""Build small reference tables the UI and agent need (no scraping, no network).

Writes to data/reference/:
  neighborhoods.csv          neighborhood, city, n_listings, name_ar, lat, lon, match, coords_note
  neighborhoods_missing.csv  neighborhoods with no coordinates yet (fill these by hand or send them to Claude)
  aliases.csv                kind, canonical, alias   (types, developers, cities; English + Arabic)
  aliases_unmatched.csv      canonical names that do not occur in your data (check the spelling)

Coordinates are APPROXIMATE (about 2-5 km). Check them on Google Maps before a public demo.

Usage:  python scripts/build_reference_data.py --raw data/raw --out data/reference
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

import pandas as pd

# (english aliases, arabic name, lat, lon)
PLACES = [
    (["New Cairo", "New Cairo City"], "القاهرة الجديدة", 30.0300, 31.4700),
    (["Fifth Settlement", "5th Settlement", "The 5th Settlement"], "التجمع الخامس", 30.0131, 31.4285),
    (["Katameya", "Katameya Heights"], "القطامية", 29.9983, 31.4093),
    (["Rehab City", "Al Rehab", "El Rehab"], "مدينة الرحاب", 30.0600, 31.4900),
    (["Madinaty"], "مدينتي", 30.1000, 31.6500),
    (["Shorouk City", "El Shorouk", "Al Shorouk"], "مدينة الشروق", 30.1200, 31.6100),
    (["Badr City"], "مدينة بدر", 30.1300, 31.7000),
    (["Nasr City"], "مدينة نصر", 30.0560, 31.3300),
    (["Heliopolis", "Masr El Gedida"], "مصر الجديدة", 30.0900, 31.3200),
    (["New Heliopolis"], "هليوبوليس الجديدة", 30.1400, 31.6900),
    (["Maadi", "Zahraa El Maadi", "Zahraa Al Maadi"], "المعادي", 29.9600, 31.2500),
    (["Zamalek"], "الزمالك", 30.0610, 31.2190),
    (["Downtown Cairo", "Downtown"], "وسط البلد", 30.0444, 31.2357),
    (["Garden City"], "جاردن سيتي", 30.0350, 31.2310),
    (["Mohandessin", "Mohandiseen"], "المهندسين", 30.0560, 31.2000),
    (["Dokki", "Al Dokki"], "الدقي", 30.0380, 31.2000),
    (["Agouza"], "العجوزة", 30.0600, 31.2100),
    (["Giza"], "الجيزة", 30.0131, 31.2089),
    (["Mokattam", "Al Mokattam"], "المقطم", 30.0200, 31.3000),
    (["Shubra"], "شبرا", 30.0800, 31.2400),
    (["Hadayek El Kobba"], "حدائق القبة", 30.0900, 31.2800),
    (["Obour City", "El Obour", "Al Obour"], "مدينة العبور", 30.2290, 31.4770),
    (["10th of Ramadan City", "Tenth of Ramadan"], "العاشر من رمضان", 30.2900, 31.7400),
    (["Sheikh Zayed City", "Sheikh Zayed", "El Sheikh Zayed"], "الشيخ زايد", 30.0400, 30.9800),
    (["6th of October City", "6th of October", "Sixth of October", "October City"], "السادس من أكتوبر", 29.9300, 30.9200),
    (["Hadayek October", "Hadayek 6th of October"], "حدائق أكتوبر", 29.9800, 30.9300),
    (["New Giza"], "نيو جيزة", 29.9700, 31.0000),
    (["Mostakbal City", "Mostakbal", "Future City", "Al Mostakbal City"], "مدينة المستقبل", 30.0700, 31.7500),
    (["New Administrative Capital", "New Capital", "Administrative Capital"], "العاصمة الإدارية الجديدة", 30.0200, 31.7500),
    (["Ain Sokhna", "Al Ain Al Sokhna", "Sokhna"], "العين السخنة", 29.6000, 32.3200),
    (["Alexandria"], "الإسكندرية", 31.2001, 29.9187),
    (["Smouha"], "سموحة", 31.2150, 29.9400),
    (["Sidi Gaber"], "سيدي جابر", 31.2200, 29.9400),
    (["Montazah", "El Montazah"], "المنتزه", 31.2900, 30.0200),
    (["San Stefano"], "سان ستيفانو", 31.2450, 29.9650),
    (["Gleem"], "جليم", 31.2330, 29.9560),
    (["Stanley"], "ستانلي", 31.2330, 29.9500),
    (["Agami", "Al Agami"], "العجمي", 31.1000, 29.7600),
    (["Borg El Arab", "Burj Al Arab"], "برج العرب", 30.8500, 29.5800),
    (["North Coast", "Sahel", "Northern Coast"], "الساحل الشمالي", 30.9200, 28.7500),
    (["Sidi Abdel Rahman"], "سيدي عبد الرحمن", 30.9230, 28.7330),
    (["Ras El Hekma", "Ras Al Hekma"], "رأس الحكمة", 31.2300, 27.8200),
    (["New Alamein", "Alamein"], "العلمين الجديدة", 30.8300, 28.9500),
    (["Marsa Matrouh", "Matrouh"], "مرسى مطروح", 31.3543, 27.2373),
    (["Hurghada"], "الغردقة", 27.2579, 33.8116),
    (["El Gouna", "Gouna"], "الجونة", 27.3950, 33.6760),
    (["Sahl Hasheesh"], "سهل حشيش", 27.0300, 33.9000),
    (["Sharm El Sheikh", "Sharm El-Sheikh"], "شرم الشيخ", 27.9158, 34.3300),
    # --- added after the first run on the real data (turn 26) ---
    (["Beverly Hills"], "بيفرلي هيلز", 30.0200, 30.9700),
    (["Westown Area", "Westown", "West Town"], "ويست تاون", 30.0150, 30.9580),
    (["Miami"], "ميامي", 31.2730, 30.0000),
    (["South of Academy", "South Academy"], "جنوب الأكاديمية", 30.0050, 31.4350),
    (["1st Settlement", "First Settlement"], "التجمع الأول", 30.0100, 31.4100),
    (["3rd Settlement", "Third Settlement"], "التجمع الثالث", 30.0350, 31.4250),
    (["Dreamland Compound", "Dreamland"], "دريم لاند", 29.9700, 30.9000),
    (["Al Motamayez District", "Motamayez District", "El Motamayez"], "الحي المتميز", 29.9650, 30.9400),
    (["Haram", "Al Haram", "El Haram"], "الهرم", 29.9900, 31.1600),
    (["Ain Shams"], "عين شمس", 30.1300, 31.3300),
    (["Kafr Abdo"], "كفر عبده", 31.2330, 29.9600),
    (["Mandara", "Al Mandara"], "المندرة", 31.2850, 30.0100),
    (["Sidi Beshr", "Sidi Bishr"], "سيدي بشر", 31.2570, 29.9990),
    (["Glim", "Gleem"], "جليم", 31.2330, 29.9560),
    (["Smoha", "Smouha"], "سموحة", 31.2150, 29.9400),
    (["Marassi"], "مراسي", 30.9650, 28.7300),
    (["Hacienda Bay"], "هاسيندا باي", 30.8800, 28.9200),
    (["Amwaj"], "أمواج", 30.9600, 28.7600),
    (["Marina 1", "Marina"], "مارينا ١", 30.8200, 29.0000),
    (["Porto Marina"], "بورتو مارينا", 30.8300, 29.0200),
    (["Il Monte Galala", "El Monte Galala"], "إل مونتي جلالة", 29.4300, 32.4600),
    (["Al Galala City", "Galala City", "Galala"], "مدينة الجلالة", 29.4700, 32.4500),
]
# resort / compound positions I am less sure about: flagged in the CSV so you check them first
LOW_CONFIDENCE = {"Marassi", "Hacienda Bay", "Amwaj", "Marina 1", "Porto Marina", "Il Monte Galala", "Al Galala City",
                  "1st Settlement", "3rd Settlement", "South of Academy", "Dreamland Compound", "Al Motamayez District",
                  "Beverly Hills", "Westown Area"}

TYPES = {
    "Apartment": ["flat", "apt", "apartments", "شقة", "شقه", "شقق"],
    "Villa": ["villas", "standalone villa", "فيلا", "فيلات"],
    "Townhouse": ["town house", "townhouse", "تاون هاوس", "تاون هاوس"],
    "Twin House": ["twin house", "twinhouse", "توين هاوس"],
    "Penthouse": ["pent house", "بنتهاوس"],
    "Duplex": ["دوبلكس"],
    "Studio": ["ستوديو", "استوديو"],
    "Chalet": ["شاليه"],
}
DEVELOPERS = {
    "Talaat Mostafa Group": ["TMG", "Talaat Moustafa", "Talaat Moustafa Group", "Talaat Mostafa", "طلعت مصطفى", "مجموعة طلعت مصطفى"],
    "Emaar Misr": ["Emaar", "إعمار مصر", "اعمار مصر"],
    "SODIC": ["Sodic", "سوديك"],
    "Palm Hills": ["Palm Hills Developments", "بالم هيلز"],
    "Orascom": ["Orascom Development", "أوراسكوم", "اوراسكوم"],
    "Mountain View": ["ماونتن فيو"],
    "Tatweer Misr": ["تطوير مصر"],
    "Hyde Park": ["هايد بارك"],
    "Misr Italia": ["مصر إيطاليا", "مصر ايطاليا"],
    "City Edge": ["سيتي إيدج", "سيتي ايدج"],
    "Ora Developers": ["Ora", "أورا", "اورا"],
}
CITIES = {
    "Cairo": ["القاهرة"], "Giza": ["الجيزة"], "Alexandria": ["الإسكندرية", "اسكندرية", "الاسكندرية"],
    "North Coast": ["الساحل الشمالي", "الساحل"], "Ain Sokhna": ["العين السخنة", "السخنة"],
}
_DROP = {"city", "el", "al", "the"}


def norm(s: str) -> str:
    words = re.sub(r"[^a-z0-9 ]", " ", str(s).lower().replace("-", " ")).split()
    return " ".join(w for w in words if w not in _DROP)


def _index():
    idx = {}
    for names, ar, lat, lon in PLACES:
        for n in names:
            idx[norm(n)] = (names[0], ar, lat, lon)
    return idx


def match_place(name: str):
    """Return (english_key, arabic, lat, lon, how) or None. Exact first, then longest contained alias."""
    idx, key = _index(), norm(name)
    if key in idx:
        return (*idx[key], "exact")
    hits = [(len(a), v) for a, v in idx.items() if a and (a in key or key in a) and len(key) >= 4]
    if hits:
        return (*max(hits, key=lambda h: h[0])[1], "partial")
    return None


def build(raw_dir: Path, out_dir: Path) -> dict[str, pd.DataFrame]:
    listings = pd.read_csv(raw_dir / "listings.csv")
    listings.columns = [c.strip().lower() for c in listings.columns]
    area_col = next(c for c in ("neighborhood", "neighbourhood", "area") if c in listings.columns)
    pairs = (listings.groupby([area_col, "city"]).size().reset_index(name="n_listings")
             .rename(columns={area_col: "neighborhood"}))
    rows = []
    for _, p in pairs.iterrows():
        m = match_place(p["neighborhood"])
        rows.append({"neighborhood": p["neighborhood"], "city": p["city"], "n_listings": int(p["n_listings"]),
                     "name_ar": m[1] if m else "", "lat": m[2] if m else None, "lon": m[3] if m else None,
                     "match": m[4] if m else "none",
                     "coords_note": ("LOW confidence: check first" if m and str(p["neighborhood"]) in LOW_CONFIDENCE
                                     else "approximate; check on a map") if m else "missing: fill by hand"})
    nb = pd.DataFrame(rows).sort_values("n_listings", ascending=False)

    al, unmatched = [], []
    frames = [listings]
    for f in sorted((raw_dir.parent / "demo").glob("*listing*.csv")):
        d = pd.read_csv(f)
        d.columns = [c.strip().lower() for c in d.columns]
        frames.append(d)
    allv = pd.concat(frames, ignore_index=True)
    present = {
        "type": set(allv.get("property_type", pd.Series(dtype=str)).dropna().astype(str)),
        "developer": set(allv.get("developer", pd.Series(dtype=str)).dropna().astype(str)),
        "city": set(allv["city"].dropna().astype(str)),
    }
    for kind, table in (("type", TYPES), ("developer", DEVELOPERS), ("city", CITIES)):
        for canon, aliases in table.items():
            if canon not in present[kind]:
                unmatched.append({"kind": kind, "canonical": canon, "note": "not found in data; check spelling"})
            for a in [canon] + aliases:
                al.append({"kind": kind, "canonical": canon, "alias": a})
    for _, r in nb.iterrows():  # neighborhood Arabic names become aliases too
        if r["name_ar"]:
            al.append({"kind": "neighborhood", "canonical": r["neighborhood"], "alias": r["name_ar"]})
    out = {"neighborhoods": nb, "missing": nb[nb["match"] == "none"], "aliases": pd.DataFrame(al),
           "aliases_unmatched": pd.DataFrame(unmatched, columns=["kind", "canonical", "note"])}
    out_dir.mkdir(parents=True, exist_ok=True)
    files = {"neighborhoods": "neighborhoods.csv", "missing": "neighborhoods_missing.csv",
             "aliases": "aliases.csv", "aliases_unmatched": "aliases_unmatched.csv"}
    for k, f in files.items():
        out[k].to_csv(out_dir / f, index=False, encoding="utf-8-sig")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="data/raw")
    ap.add_argument("--out", default="data/reference")
    a = ap.parse_args()
    r = build(Path(a.raw), Path(a.out))
    nb = r["neighborhoods"]
    print(f"{len(nb)} neighborhoods: {(nb['match'] == 'exact').sum()} exact, "
          f"{(nb['match'] == 'partial').sum()} partial (check these), {(nb['match'] == 'none').sum()} missing")
    if len(r["missing"]):
        print("Missing coordinates:", ", ".join(r["missing"]["neighborhood"]))
    if len(r["aliases_unmatched"]):
        print("Aliases not found in your data:", ", ".join(r["aliases_unmatched"]["canonical"]))
    print(f"Written to {a.out}")


if __name__ == "__main__":
    main()
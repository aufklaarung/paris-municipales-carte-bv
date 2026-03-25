"""
One-time data preparation script for the national elections map.

Run this once before starting the server:
  uv run python prepare_data.py

What it does:
  1. Downloads simplified commune GeoJSON (1000m) → data/communes-1000m.geojson
  2. Pre-aggregates election results at commune level → data/communes_results.parquet
  3. Downloads national BV contours GeoJSON → data/bv_contours_national.geojson (644 MB, optional)
  4. Pre-splits BV contours by department → data/bv_contours/{dept}.geojson
"""
import json
import os
import sys
import requests
import duckdb

DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
BV_CONTOURS_DIR = os.path.join(DATA_DIR, "bv_contours")
os.makedirs(BV_CONTOURS_DIR, exist_ok=True)

COMMUNES_GEOJSON_URL = "https://object.data.gouv.fr/contours-administratifs/2025/geojson/communes-1000m.geojson"
BV_CONTOURS_URL = "https://object.files.data.gouv.fr/data-pipeline-open/reu/contours-france-entiere-latest-v2.geojson"

GENERAL_PARQUET = os.path.join(DATA_DIR, "general_results.parquet")
CANDIDATS_PARQUET = os.path.join(DATA_DIR, "candidats_results.parquet")


def download(url: str, dest: str, label: str):
    if os.path.exists(dest):
        print(f"  ✓ Already exists: {dest}")
        return
    print(f"  ↓ Downloading {label}...")
    resp = requests.get(url, stream=True)
    resp.raise_for_status()
    total = int(resp.headers.get("content-length", 0))
    done = 0
    with open(dest, "wb") as f:
        for chunk in resp.iter_content(chunk_size=1 << 20):
            f.write(chunk)
            done += len(chunk)
            if total:
                pct = done / total * 100
                print(f"\r    {pct:.0f}% ({done//1024//1024} MB / {total//1024//1024} MB)", end="", flush=True)
    print(f"\n  ✓ Saved: {dest}")


def step1_communes_geojson():
    dest = os.path.join(DATA_DIR, "communes-1000m.geojson")
    download(COMMUNES_GEOJSON_URL, dest, "Contours communes 1000m (9 MB)")
    # Quick sanity check
    with open(dest) as f:
        geo = json.load(f)
    print(f"  → {len(geo['features'])} communes chargées")
    # Normalize: keep only code_commune (=code) in properties to reduce size
    for feat in geo["features"]:
        p = feat["properties"]
        feat["properties"] = {
            "code": p.get("code") or p.get("codgeo") or p.get("insee", ""),
            "nom": p.get("nom") or p.get("libelle", ""),
            "dep": p.get("departement") or p.get("code", "")[:2],
        }
    slim_path = os.path.join(DATA_DIR, "communes-slim.geojson")
    with open(slim_path, "w") as f:
        json.dump(geo, f, separators=(",", ":"), ensure_ascii=False)
    size_kb = os.path.getsize(slim_path) // 1024
    print(f"  → Slimmed to {size_kb} KB → {slim_path}")
    return geo


def step2_commune_results():
    dest = os.path.join(DATA_DIR, "communes_results.parquet")
    if os.path.exists(dest):
        print(f"  ✓ Already exists: {dest}")
        return

    print("  Aggregating general results by commune...")
    con = duckdb.connect()

    # General results aggregated by (election_id, code_commune)
    con.execute(f"""
        COPY (
            SELECT
                id_election,
                code_departement,
                code_commune,
                libelle_commune,
                SUM(inscrits)     AS inscrits,
                SUM(abstentions)  AS abstentions,
                SUM(votants)      AS votants,
                SUM(blancs)       AS blancs,
                SUM(nuls)         AS nuls,
                SUM(exprimes)     AS exprimes,
                ROUND(SUM(votants)::FLOAT / NULLIF(SUM(inscrits), 0) * 100, 2) AS taux_participation,
                ROUND(SUM(abstentions)::FLOAT / NULLIF(SUM(inscrits), 0) * 100, 2) AS taux_abstention,
                COUNT(*) AS nb_bv
            FROM read_parquet('{GENERAL_PARQUET}')
            GROUP BY id_election, code_departement, code_commune, libelle_commune
        ) TO '{dest}' (FORMAT PARQUET)
    """)
    size_mb = os.path.getsize(dest) // 1024 // 1024
    print(f"  ✓ Saved: {dest} ({size_mb} MB)")
    # Quick check
    r = con.execute(f"SELECT COUNT(*) FROM read_parquet('{dest}')").fetchone()
    print(f"  → {r[0]:,} rows (commune × election)")


def step3_candidate_results():
    dest = os.path.join(DATA_DIR, "candidats_communes.parquet")
    if os.path.exists(dest):
        print(f"  ✓ Already exists: {dest}")
        return

    print("  Aggregating candidate results by commune...")
    con = duckdb.connect()

    # Top candidate/list per commune per election
    con.execute(f"""
        COPY (
            SELECT
                id_election,
                code_commune,
                libelle_abrege_liste,
                libelle_etendu_liste,
                nuance,
                SUM(voix) AS voix
            FROM read_parquet('{CANDIDATS_PARQUET}')
            GROUP BY id_election, code_commune, libelle_abrege_liste, libelle_etendu_liste, nuance
        ) TO '{dest}' (FORMAT PARQUET)
    """)
    size_mb = os.path.getsize(dest) // 1024 // 1024
    print(f"  ✓ Saved: {dest} ({size_mb} MB)")


def step4_bv_contours(skip_if_large=True):
    """Download and pre-split national BV contours by department."""
    raw_path = os.path.join(DATA_DIR, "bv_contours_national.geojson")

    # Check if already split
    existing = [f for f in os.listdir(BV_CONTOURS_DIR) if f.endswith(".geojson")]
    if existing:
        print(f"  ✓ BV contours already split ({len(existing)} depts in {BV_CONTOURS_DIR})")
        return

    if skip_if_large and not os.path.exists(raw_path):
        print("  ⚠ BV contours national (644 MB) not downloaded yet.")
        print("    Run with --download-bv to download and pre-split.")
        print("    (The server will work at commune level without this step)")
        return

    download(BV_CONTOURS_URL, raw_path, "Contours BV nationaux (644 MB)")
    print("  Splitting BV contours by department...")
    with open(raw_path) as f:
        geo = json.load(f)

    by_dept: dict[str, list] = {}
    for feat in geo["features"]:
        p = feat["properties"]
        # Try to extract dept from id_brut_miom or code_commune
        code_commune = p.get("code_commune") or p.get("codecommune") or ""
        dept = code_commune[:3] if code_commune[:2] in ("97",) else code_commune[:2]
        if not dept:
            continue
        by_dept.setdefault(dept, []).append(feat)

    for dept, features in by_dept.items():
        out = {"type": "FeatureCollection", "features": features}
        path = os.path.join(BV_CONTOURS_DIR, f"{dept}.geojson")
        with open(path, "w") as f:
            json.dump(out, f, separators=(",", ":"), ensure_ascii=False)

    print(f"  ✓ Split into {len(by_dept)} department files → {BV_CONTOURS_DIR}/")


def step4b_city_bv_contours():
    """Convert known city-specific BV files to the standard bv_contours/{dept}.geojson format.

    Each feature gets normalized properties:
      - id_brut_miom: "{code_commune}_{code_bv}" (e.g. "75056_0101")
      - code_commune: INSEE commune code
      - code_bv: zero-padded 4-char BV code
    """
    # Paris: data/bureaux-vote-paris.geojson  (opendata.paris.fr format)
    paris_src = os.path.join(DATA_DIR, "bureaux-vote-paris.geojson")
    paris_dest = os.path.join(BV_CONTOURS_DIR, "75.geojson")

    if os.path.exists(paris_dest):
        print(f"  ✓ Already exists: {paris_dest}")
    elif os.path.exists(paris_src):
        print("  Converting Paris BV file to standard format...")
        with open(paris_src) as f:
            geo = json.load(f)
        features = []
        for feat in geo["features"]:
            p = feat["properties"]
            arr = int(p["arrondissement"])
            num = int(p["num_bv"])
            code_bv = f"{arr:02d}{num:02d}"
            code_commune = "75056"
            id_brut_miom = f"{code_commune}_{code_bv}"
            feat["properties"] = {
                "id_brut_miom": id_brut_miom,
                "code_commune": code_commune,
                "code_bv": code_bv,
            }
            features.append(feat)
        out = {"type": "FeatureCollection", "features": features}
        with open(paris_dest, "w") as f:
            json.dump(out, f, separators=(",", ":"), ensure_ascii=False)
        print(f"  ✓ {len(features)} BV → {paris_dest}")
    else:
        print("  ℹ Paris BV file not found (run download_data.py first if needed)")


def main():
    download_bv = "--download-bv" in sys.argv

    print("\n=== Step 1: Commune GeoJSON boundaries ===")
    step1_communes_geojson()

    print("\n=== Step 2: General results by commune ===")
    step2_commune_results()

    print("\n=== Step 3: Candidate results by commune ===")
    step3_candidate_results()

    print("\n=== Step 4: BV contours (per department) ===")
    step4_bv_contours(skip_if_large=not download_bv)

    print("\n=== Step 4b: City-specific BV contours (Paris, etc.) ===")
    step4b_city_bv_contours()

    print("\n✅ All done! Start the server with:")
    print("   uv run uvicorn server:app --reload")


if __name__ == "__main__":
    main()

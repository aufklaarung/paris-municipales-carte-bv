"""
FastAPI server for the national elections interactive map.

Start with:
  uv run uvicorn server:app --reload --port 8000
"""
import json
import os
from functools import lru_cache
from pathlib import Path

import duckdb
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

DATA_DIR = Path(__file__).parent / "data"
STATIC_DIR = Path(__file__).parent / "static"
BV_CONTOURS_DIR = DATA_DIR / "bv_contours"

GENERAL_PARQUET = str(DATA_DIR / "general_results.parquet")
CANDIDATS_PARQUET = str(DATA_DIR / "candidats_results.parquet")
COMMUNES_RESULTS_PARQUET = str(DATA_DIR / "communes_results.parquet")
CANDIDATS_COMMUNES_PARQUET = str(DATA_DIR / "candidats_communes.parquet")

app = FastAPI(title="Elections France API", version="1.0.0")

# Serve static files (frontend)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
def root():
    return FileResponse(str(STATIC_DIR / "index.html"))


# ---------------------------------------------------------------------------
# DuckDB connection (one per request, lightweight)
# ---------------------------------------------------------------------------

def get_con():
    return duckdb.connect()


# ---------------------------------------------------------------------------
# /api/elections — list available elections
# ---------------------------------------------------------------------------

@app.get("/api/elections")
def list_elections():
    con = get_con()
    rows = con.execute(f"""
        SELECT DISTINCT id_election
        FROM read_parquet('{GENERAL_PARQUET}')
        ORDER BY id_election DESC
    """).fetchall()
    elections = []
    for (eid,) in rows:
        year = eid[:4]
        parts = eid.split("_")
        etype = parts[1] if len(parts) > 1 else ""
        tour = parts[2] if len(parts) > 2 else ""
        elections.append({
            "id": eid,
            "year": year,
            "type": etype,
            "tour": tour,
            "label": _election_label(eid),
        })
    return elections


def _election_label(eid: str) -> str:
    labels = {
        "muni": "Municipales",
        "pres": "Présidentielle",
        "leg": "Législatives",
        "euro": "Européennes",
        "dep": "Départementales",
        "reg": "Régionales",
        "cant": "Cantonales",
    }
    parts = eid.split("_")
    year = parts[0]
    etype = labels.get(parts[1], parts[1]) if len(parts) > 1 else ""
    tour = f"T{parts[2][1]}" if len(parts) > 2 and parts[2].startswith("t") else ""
    return f"{etype} {year} {tour}".strip()


# ---------------------------------------------------------------------------
# /api/communes/{election_id} — all communes with aggregated results
# Returns a compact JSON suitable for choropleth coloring
# ---------------------------------------------------------------------------

@app.get("/api/communes/{election_id}")
def get_communes_results(election_id: str):
    if not os.path.exists(COMMUNES_RESULTS_PARQUET):
        raise HTTPException(503, "Run prepare_data.py first")
    if not os.path.exists(CANDIDATS_COMMUNES_PARQUET):
        raise HTTPException(503, "Run prepare_data.py first")

    con = get_con()

    # General stats per commune
    gen_rows = con.execute(f"""
        SELECT
            code_commune, libelle_commune, code_departement,
            inscrits, votants, exprimes, abstentions,
            taux_participation, taux_abstention, nb_bv
        FROM read_parquet('{COMMUNES_RESULTS_PARQUET}')
        WHERE id_election = '{election_id}'
        ORDER BY code_commune
    """).fetchall()

    gen_cols = ["code", "nom", "dep", "inscrits", "votants", "exprimes",
                "abstentions", "participation", "abstention", "nb_bv"]

    gen_by_code = {}
    for row in gen_rows:
        d = dict(zip(gen_cols, row))
        gen_by_code[d["code"]] = d

    # Top list per commune (ranked by voix)
    cand_rows = con.execute(f"""
        SELECT
            code_commune,
            libelle_abrege_liste,
            libelle_etendu_liste,
            nuance,
            voix,
            RANK() OVER (PARTITION BY code_commune ORDER BY voix DESC) AS rang
        FROM read_parquet('{CANDIDATS_COMMUNES_PARQUET}')
        WHERE id_election = '{election_id}'
        QUALIFY rang <= 3
        ORDER BY code_commune, rang
    """).fetchall()

    lists_by_code: dict[str, list] = {}
    for row in cand_rows:
        code, abrege, etendu, nuance, voix, rang = row
        lists_by_code.setdefault(code, []).append({
            "code": abrege, "nom": etendu, "nuance": nuance, "voix": int(voix),
        })

    # Merge & build compact response
    result = {}
    for code, gen in gen_by_code.items():
        listes = lists_by_code.get(code, [])
        exprimes = gen["exprimes"] or 1
        for l in listes:
            l["pct"] = round(l["voix"] / exprimes * 100, 1)
        result[code] = {
            "nom": gen["nom"],
            "dep": gen["dep"],
            "inscrits": gen["inscrits"],
            "participation": gen["participation"],
            "abstention": gen["abstention"],
            "exprimes": gen["exprimes"],
            "nb_bv": gen["nb_bv"],
            "listes": listes,
            "gagnant": listes[0]["code"] if listes else None,
            "gagnant_nuance": listes[0]["nuance"] if listes else None,
        }

    return result


# ---------------------------------------------------------------------------
# /api/bv/{code_commune}/{election_id} — BV-level results + GeoJSON for one commune
# ---------------------------------------------------------------------------

@app.get("/api/bv/{election_id}/{code_commune}")
def get_bv_results(election_id: str, code_commune: str):
    con = get_con()

    # Results
    gen_rows = con.execute(f"""
        SELECT
            id_brut_miom, code_bv,
            inscrits, votants, exprimes, abstentions, blancs, nuls,
            ratio_votants_inscrits, ratio_abstentions_inscrits
        FROM read_parquet('{GENERAL_PARQUET}')
        WHERE id_election = '{election_id}' AND code_commune = '{code_commune}'
        ORDER BY code_bv
    """).fetchall()

    if not gen_rows:
        raise HTTPException(404, f"No data for commune {code_commune} / election {election_id}")

    gen_by_miom = {}
    for row in gen_rows:
        miom, code_bv, inscrits, votants, exprimes, abstentions, blancs, nuls, part, abst = row
        gen_by_miom[miom] = {
            "code_bv": code_bv,
            "inscrits": inscrits,
            "votants": votants,
            "exprimes": exprimes,
            "abstentions": abstentions,
            "blancs": blancs,
            "nuls": nuls,
            "participation": round(float(part or 0), 2),
            "abstention": round(float(abst or 0), 2),
        }

    cand_rows = con.execute(f"""
        SELECT
            id_brut_miom, libelle_abrege_liste, libelle_etendu_liste, nuance,
            SUM(voix) AS voix
        FROM read_parquet('{CANDIDATS_PARQUET}')
        WHERE id_election = '{election_id}' AND code_commune = '{code_commune}'
        GROUP BY id_brut_miom, libelle_abrege_liste, libelle_etendu_liste, nuance
        ORDER BY id_brut_miom, voix DESC
    """).fetchall()

    lists_by_miom: dict[str, list] = {}
    for miom, abrege, etendu, nuance, voix in cand_rows:
        lists_by_miom.setdefault(miom, []).append({
            "code": abrege, "nom": etendu, "nuance": nuance, "voix": int(voix),
        })

    # Try to load BV GeoJSON contours
    dept = code_commune[:3] if code_commune[:2] in ("97",) else code_commune[:2]
    geojson_path = BV_CONTOURS_DIR / f"{dept}.geojson"
    bv_features: dict[str, dict] = {}

    if geojson_path.exists():
        with open(geojson_path) as f:
            dept_geo = json.load(f)
        for feat in dept_geo["features"]:
            p = feat["properties"]
            comm = p.get("code_commune") or p.get("codecommune") or ""
            if comm == code_commune:
                miom = p.get("id_brut_miom") or f"{code_commune}_{p.get('code_bv','')}"
                bv_features[miom] = feat["geometry"]

    # Build GeoJSON response
    features = []
    for miom, gen in gen_by_miom.items():
        listes = lists_by_miom.get(miom, [])
        exprimes = gen["exprimes"] or 1
        for l in listes:
            l["pct"] = round(l["voix"] / exprimes * 100, 1)

        properties = {
            "id_brut_miom": miom,
            **gen,
            "listes": listes,
            "gagnant": listes[0]["code"] if listes else None,
            "gagnant_nuance": listes[0]["nuance"] if listes else None,
        }

        geometry = bv_features.get(miom)
        features.append({
            "type": "Feature",
            "geometry": geometry,
            "properties": properties,
        })

    return {
        "type": "FeatureCollection",
        "election_id": election_id,
        "code_commune": code_commune,
        "has_geometry": bool(bv_features),
        "features": features,
    }


# ---------------------------------------------------------------------------
# /api/communes-geo — the slim commune GeoJSON
# ---------------------------------------------------------------------------

@app.get("/api/communes-geo")
def get_communes_geo():
    path = DATA_DIR / "communes-slim.geojson"
    if not path.exists():
        raise HTTPException(503, "Run prepare_data.py first")
    return FileResponse(str(path), media_type="application/json")


# ---------------------------------------------------------------------------
# /api/nuances — political nuance reference dictionary
# ---------------------------------------------------------------------------

@app.get("/api/nuances")
def get_nuances():
    con = get_con()
    rows = con.execute(f"""
        SELECT DISTINCT nuance, libelle_etendu_liste
        FROM read_parquet('{CANDIDATS_PARQUET}')
        WHERE nuance IS NOT NULL AND id_election LIKE '2026%'
        ORDER BY nuance
    """).fetchall()
    return {nuance: nom for nuance, nom in rows if nuance}

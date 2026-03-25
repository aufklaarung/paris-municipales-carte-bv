"""Build an interactive HTML map of Paris 2026 municipal election results at bureau de vote level."""
import json
import os
import pandas as pd

DATA_DIR = os.path.join(os.path.dirname(__file__), "data")

LIST_COLORS = {
    "LO": "#bb0000",
    "CP NPA": "#8b0000",
    "LCBPCS": "#c0392b",
    "LNPP": "#e74c3c",
    "EG": "#e91e63",
    "PAAPYB": "#ff9800",
    "CPARD": "#1565c0",
    "RP": "#0d47a1",
    "SK UVH": "#1a237e",
}

LIST_SHORT_NAMES = {
    "LO": "Lutte Ouvrière",
    "CP NPA": "NPA Révolutionnaires",
    "LCBPCS": "Coupes budgétaires ça suffit",
    "LNPP": "Le Nouveau Paris Populaire (LFI)",
    "EG": "Union de la Gauche (Grégoire)",
    "PAAPYB": "Paris Apaisé (Bournazel)",
    "CPARD": "Changer Paris (Dati)",
    "RP": "Retrouvons Paris",
    "SK UVH": "Sarah Knafo (RN)",
}

NUANCE_LABELS = {
    "LEXG": "Extrême gauche",
    "LFI": "La France Insoumise",
    "LUG": "Union de la gauche",
    "LUC": "Union du centre",
    "LUD": "Union de la droite",
    "LUXD": "Union extrême droite",
    "LEXD": "Extrême droite",
}

ARR_NAMES = {i: f"{i}{'er' if i == 1 else 'e'} arrondissement" for i in range(1, 21)}


def build_bv_data():
    """Build election data keyed by code_bv and aggregated by arrondissement."""
    df_gen = pd.read_parquet(os.path.join(DATA_DIR, "paris_general.parquet"))
    df_cand = pd.read_parquet(os.path.join(DATA_DIR, "paris_candidats.parquet"))

    elections = sorted(df_gen["id_election"].unique())
    result = {}

    for election_id in elections:
        tour = "Tour 1" if "_t1" in election_id else "Tour 2"
        gen = df_gen[df_gen["id_election"] == election_id].copy()
        cand = df_cand[df_cand["id_election"] == election_id].copy()

        gen["arr"] = gen["code_bv"].str[:2].astype(int)
        cand["arr"] = cand["code_bv"].str[:2].astype(int)

        # --- Per bureau de vote ---
        bv_data = {}
        for code_bv, g_row in gen.set_index("code_bv").iterrows():
            arr_num = int(str(code_bv)[:2])
            c = cand[cand["code_bv"] == code_bv]

            inscrits = int(g_row["inscrits"])
            exprimes = int(g_row["exprimes"])

            general = {
                "inscrits": inscrits,
                "abstentions": int(g_row["abstentions"]),
                "votants": int(g_row["votants"]),
                "blancs": int(g_row["blancs"]),
                "nuls": int(g_row["nuls"]),
                "exprimes": exprimes,
                "taux_participation": round(g_row["ratio_votants_inscrits"], 2),
                "taux_abstention": round(g_row["ratio_abstentions_inscrits"], 2),
            }

            listes = []
            for _, row in (
                c.groupby("libelle_abrege_liste")
                .agg(
                    voix=("voix", "sum"),
                    nuance=("nuance", "first"),
                    libelle_etendu=("libelle_etendu_liste", "first"),
                )
                .sort_values("voix", ascending=False)
                .iterrows()
            ):
                listes.append({
                    "code": _,
                    "nuance": row["nuance"],
                    "libelle": row["libelle_etendu"],
                    "voix": int(row["voix"]),
                    "pct_exprimes": round(row["voix"] / exprimes * 100, 2) if exprimes else 0,
                    "pct_inscrits": round(row["voix"] / inscrits * 100, 2) if inscrits else 0,
                })

            bv_data[code_bv] = {
                "arr": arr_num,
                "nom": f"BV {int(str(code_bv)[2:]):d} — {ARR_NAMES[arr_num]}",
                "general": general,
                "listes": listes,
                "gagnant": listes[0]["code"] if listes else None,
            }

        # --- Per arrondissement (aggregated) ---
        arr_data = {}
        for arr_num in range(1, 21):
            g = gen[gen["arr"] == arr_num]
            c = cand[cand["arr"] == arr_num]

            inscrits = int(g["inscrits"].sum())
            exprimes = int(g["exprimes"].sum())

            general = {
                "inscrits": inscrits,
                "abstentions": int(g["abstentions"].sum()),
                "votants": int(g["votants"].sum()),
                "blancs": int(g["blancs"].sum()),
                "nuls": int(g["nuls"].sum()),
                "exprimes": exprimes,
                "taux_participation": round(g["votants"].sum() / inscrits * 100, 2) if inscrits else 0,
                "taux_abstention": round(g["abstentions"].sum() / inscrits * 100, 2) if inscrits else 0,
            }

            listes = []
            for _, row in (
                c.groupby("libelle_abrege_liste")
                .agg(
                    voix=("voix", "sum"),
                    nuance=("nuance", "first"),
                    libelle_etendu=("libelle_etendu_liste", "first"),
                )
                .sort_values("voix", ascending=False)
                .iterrows()
            ):
                listes.append({
                    "code": _,
                    "nuance": row["nuance"],
                    "libelle": row["libelle_etendu"],
                    "voix": int(row["voix"]),
                    "pct_exprimes": round(row["voix"] / exprimes * 100, 2) if exprimes else 0,
                    "pct_inscrits": round(row["voix"] / inscrits * 100, 2) if inscrits else 0,
                })

            arr_data[arr_num] = {
                "nom": ARR_NAMES[arr_num],
                "general": general,
                "listes": listes,
                "gagnant": listes[0]["code"] if listes else None,
            }

        # --- City-wide totals ---
        totals_inscrits = int(gen["inscrits"].sum())
        totals_exprimes = int(gen["exprimes"].sum())
        totals_gen = {
            "inscrits": totals_inscrits,
            "abstentions": int(gen["abstentions"].sum()),
            "votants": int(gen["votants"].sum()),
            "blancs": int(gen["blancs"].sum()),
            "nuls": int(gen["nuls"].sum()),
            "exprimes": totals_exprimes,
            "taux_participation": round(gen["votants"].sum() / totals_inscrits * 100, 2),
            "taux_abstention": round(gen["abstentions"].sum() / totals_inscrits * 100, 2),
        }

        totals_listes = []
        for _, row in (
            cand.groupby("libelle_abrege_liste")
            .agg(
                voix=("voix", "sum"),
                nuance=("nuance", "first"),
                libelle_etendu=("libelle_etendu_liste", "first"),
            )
            .sort_values("voix", ascending=False)
            .iterrows()
        ):
            totals_listes.append({
                "code": _,
                "nuance": row["nuance"],
                "libelle": row["libelle_etendu"],
                "voix": int(row["voix"]),
                "pct_exprimes": round(row["voix"] / totals_exprimes * 100, 2),
                "pct_inscrits": round(row["voix"] / totals_inscrits * 100, 2),
            })

        result[election_id] = {
            "tour": tour,
            "bv": bv_data,
            "arrondissements": arr_data,
            "totals": {
                "general": totals_gen,
                "listes": totals_listes,
            },
        }

    return result, elections


def load_geojson_bv():
    """Load and annotate bureau de vote GeoJSON with code_bv key."""
    with open(os.path.join(DATA_DIR, "bureaux-vote-paris.geojson")) as f:
        geo = json.load(f)
    for feat in geo["features"]:
        arr = int(feat["properties"]["arrondissement"])
        num = int(feat["properties"]["num_bv"])
        feat["properties"]["code_bv"] = f"{arr:02d}{num:02d}"
        feat["properties"]["arr_num"] = arr
    return geo


def build_heatmap_data(election_data, geo_bv):
    """Build per-election heatmap point arrays [lat, lng, intensity] for participation."""
    centroids = {}
    for feat in geo_bv["features"]:
        p = feat["properties"]
        pt = p.get("geo_point_2d", {})
        if pt:
            centroids[p["code_bv"]] = (pt["lat"], pt["lon"])

    result = {}
    for election_id, el in election_data.items():
        # participation range across all BVs
        rates = [bv["general"]["taux_participation"] for bv in el["bv"].values()]
        min_r, max_r = min(rates), max(rates)
        spread = max_r - min_r or 1

        points = []
        for code_bv, bv in el["bv"].items():
            if code_bv not in centroids:
                continue
            lat, lng = centroids[code_bv]
            pct = bv["general"]["taux_participation"]
            intensity = round((pct - min_r) / spread, 3)
            points.append([lat, lng, intensity])
        result[election_id] = {"points": points, "min": round(min_r, 1), "max": round(max_r, 1)}

    return result


def load_geojson_arr():
    """Load arrondissements GeoJSON for overlay."""
    with open(os.path.join(DATA_DIR, "arrondissements-paris.geojson")) as f:
        geo = json.load(f)
    for feat in geo["features"]:
        feat["properties"]["arr_num"] = feat["properties"]["c_ar"]
    return geo


def build_html(election_data, elections, geo_bv, geo_arr, heatmap_data):
    data_json = json.dumps(election_data, ensure_ascii=False)
    geo_bv_json = json.dumps(geo_bv, ensure_ascii=False)
    geo_arr_json = json.dumps(geo_arr, ensure_ascii=False)
    colors_json = json.dumps(LIST_COLORS, ensure_ascii=False)
    short_names_json = json.dumps(LIST_SHORT_NAMES, ensure_ascii=False)
    nuance_labels_json = json.dumps(NUANCE_LABELS, ensure_ascii=False)
    elections_json = json.dumps(elections, ensure_ascii=False)
    arr_names_json = json.dumps(ARR_NAMES, ensure_ascii=False)
    heatmap_json = json.dumps(heatmap_data, ensure_ascii=False)

    html = f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Municipales Paris 2026 — Carte interactive</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<script src="https://unpkg.com/leaflet.heat@0.2.0/dist/leaflet-heat.js"></script>
<style>
  * {{ margin: 0; padding: 0; box-sizing: border-box; }}
  body {{ font-family: 'Segoe UI', system-ui, -apple-system, sans-serif; background: #f5f5f5; color: #1a1a2e; }}

  #header {{
    background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%);
    color: white; padding: 14px 20px;
    display: flex; align-items: center; justify-content: space-between;
    flex-wrap: wrap; gap: 10px;
    box-shadow: 0 2px 8px rgba(0,0,0,0.2);
  }}
  #header h1 {{ font-size: 1.2rem; font-weight: 600; }}
  #header .subtitle {{ font-size: 0.75rem; opacity: 0.7; margin-top: 2px; }}
  #header .controls {{ display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }}
  #header select {{
    padding: 6px 12px; border-radius: 6px; border: 1px solid rgba(255,255,255,0.3);
    background: rgba(255,255,255,0.1); color: white; font-size: 0.82rem;
    cursor: pointer; transition: background 0.2s;
  }}
  #header select:hover {{ background: rgba(255,255,255,0.2); }}
  #header select option {{ color: #1a1a2e; background: white; }}

  #main {{ display: flex; height: calc(100vh - 68px); }}

  #map-container {{ flex: 1; position: relative; }}
  #map {{ height: 100%; width: 100%; }}

  #sidebar {{
    width: 380px; min-width: 380px; background: white; overflow-y: auto;
    box-shadow: -2px 0 8px rgba(0,0,0,0.08);
    transition: min-width 0.3s, width 0.3s;
  }}
  #sidebar.collapsed {{ width: 0; min-width: 0; overflow: hidden; }}

  .sidebar-section {{ padding: 14px 18px; border-bottom: 1px solid #eee; }}
  .sidebar-section h2 {{ font-size: 0.95rem; font-weight: 700; margin-bottom: 10px; color: #1a1a2e; }}
  .sidebar-section h3 {{ font-size: 0.8rem; font-weight: 600; margin-bottom: 8px; color: #666; text-transform: uppercase; letter-spacing: 0.5px; }}

  .stat-grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; margin-bottom: 12px; }}
  .stat-grid.two {{ grid-template-columns: 1fr 1fr; }}
  .stat-card {{
    background: #f8f9fa; border-radius: 8px; padding: 8px 10px; text-align: center;
  }}
  .stat-card .value {{ font-size: 1.1rem; font-weight: 700; color: #1a1a2e; }}
  .stat-card .label {{ font-size: 0.65rem; color: #999; text-transform: uppercase; letter-spacing: 0.4px; margin-top: 1px; }}

  .result-bar {{
    display: flex; align-items: center; margin-bottom: 5px;
    padding: 5px 8px; border-radius: 6px; transition: background 0.15s; cursor: pointer;
    position: relative; overflow: hidden;
  }}
  .result-bar:hover {{ background: #f5f5f5; }}
  .result-bar.highlighted {{ outline: 2px solid #1565c0; background: #e8f0fe; }}
  .result-bar .color-dot {{ width: 9px; height: 9px; border-radius: 50%; margin-right: 7px; flex-shrink: 0; }}
  .result-bar .name {{ flex: 1; font-size: 0.78rem; font-weight: 500; line-height: 1.2; }}
  .result-bar .pct {{ font-size: 0.88rem; font-weight: 700; margin-left: 8px; white-space: nowrap; }}
  .result-bar .votes {{ font-size: 0.68rem; color: #999; margin-left: 6px; white-space: nowrap; }}
  .result-bar .bar-bg {{
    position: absolute; left: 0; top: 0; bottom: 0; border-radius: 6px;
    opacity: 0.12; z-index: 0; pointer-events: none;
  }}
  .result-bar > * {{ position: relative; z-index: 1; }}

  .winner-badge {{
    display: inline-block; font-size: 0.58rem; background: #ffc107; color: #333;
    padding: 1px 5px; border-radius: 8px; font-weight: 700; margin-left: 5px;
    vertical-align: middle;
  }}

  .legend {{
    position: absolute; bottom: 24px; left: 16px; background: white;
    border-radius: 10px; padding: 10px 14px; box-shadow: 0 2px 12px rgba(0,0,0,0.15);
    z-index: 900; font-size: 0.73rem; max-width: 270px;
  }}
  .legend h4 {{ margin-bottom: 7px; font-size: 0.78rem; font-weight: 700; }}
  .legend-item {{
    display: flex; align-items: center; gap: 6px; margin-bottom: 4px;
    cursor: pointer; padding: 2px 4px; border-radius: 4px;
  }}
  .legend-item:hover {{ background: #f5f5f5; font-weight: 600; }}
  .legend-item.active {{ background: #e8f0fe; font-weight: 700; }}
  .legend-item .swatch {{ width: 12px; height: 12px; border-radius: 3px; flex-shrink: 0; }}
  .gradient-bar {{
    display: flex; align-items: center; gap: 8px; margin-top: 4px;
  }}
  .gradient-bar .bar {{
    flex: 1; height: 10px; border-radius: 3px;
  }}
  .gradient-bar span {{ font-size: 0.68rem; color: #777; white-space: nowrap; }}

  .toggle-sidebar {{
    position: absolute; top: 10px; right: 10px; z-index: 1000;
    background: white; border: none; border-radius: 50%; width: 34px; height: 34px;
    box-shadow: 0 2px 6px rgba(0,0,0,0.2); cursor: pointer; font-size: 1rem;
    display: flex; align-items: center; justify-content: center;
  }}

  #tooltip {{
    position: absolute; z-index: 950; background: white; padding: 8px 12px;
    border-radius: 8px; box-shadow: 0 2px 12px rgba(0,0,0,0.2);
    pointer-events: none; font-size: 0.78rem; max-width: 240px; display: none;
  }}
  #tooltip .t-title {{ font-weight: 700; margin-bottom: 3px; font-size: 0.82rem; }}
  #tooltip .t-sub {{ color: #666; margin-bottom: 2px; }}
  #tooltip .t-winner {{ margin-top: 4px; font-weight: 600; }}

  .arr-divider {{
    background: #f0f4f8; padding: 6px 18px;
    font-size: 0.7rem; font-weight: 700; color: #888; text-transform: uppercase; letter-spacing: 0.6px;
  }}

  .bv-tab-bar {{
    display: flex; gap: 0; border-bottom: 2px solid #eee; margin-bottom: 12px;
  }}
  .bv-tab {{
    padding: 8px 14px; font-size: 0.8rem; cursor: pointer; font-weight: 500;
    border-bottom: 2px solid transparent; margin-bottom: -2px; color: #888;
  }}
  .bv-tab.active {{ color: #1565c0; border-bottom-color: #1565c0; font-weight: 700; }}

  @media (max-width: 768px) {{
    #main {{ flex-direction: column; }}
    #sidebar {{ width: 100%; min-width: 100%; height: 45vh; }}
    #sidebar.collapsed {{ height: 0; }}
    #map-container {{ height: 55vh; }}
  }}
</style>
</head>
<body>
<div id="header">
  <div>
    <h1>Municipales Paris 2026</h1>
    <div class="subtitle">903 bureaux de vote</div>
  </div>
  <div class="controls">
    <select id="electionSelect"></select>
    <select id="viewSelect">
      <option value="winner">Liste en tête</option>
      <option value="participation">Participation</option>
      <option value="heatmap">🌡 Heatmap participation</option>
      <option value="abstention">Abstention</option>
      <option value="liste">Score d'une liste →</option>
    </select>
    <select id="listeSelect" style="display:none"></select>
  </div>
</div>
<div id="main">
  <div id="map-container">
    <div id="map"></div>
    <button class="toggle-sidebar" id="toggleBtn" title="Panneau">☰</button>
    <div class="legend" id="legend"></div>
    <div id="tooltip"></div>
  </div>
  <div id="sidebar">
    <div id="sidebar-totals" class="sidebar-section"></div>
    <div id="sidebar-detail" class="sidebar-section">
      <p style="color:#bbb;font-size:0.83rem;padding:8px 0;">Cliquez sur un bureau de vote pour voir son détail.</p>
    </div>
  </div>
</div>

<script>
const DATA = {data_json};
const GEO_BV = {geo_bv_json};
const GEO_ARR = {geo_arr_json};
const COLORS = {colors_json};
const SHORT_NAMES = {short_names_json};
const NUANCE_LABELS = {nuance_labels_json};
const ELECTIONS = {elections_json};
const ARR_NAMES = {arr_names_json};
const HEATMAP_DATA = {heatmap_json};

let map, geoLayerBV, geoLayerArr, heatLayer;
let selectedBV = null;
let currentElection = ELECTIONS[0];
let currentView = 'winner';
let highlightedListe = null;

const fmt = n => n != null ? n.toLocaleString('fr-FR') : '—';
const getColor = code => COLORS[code] || '#aaa';
const getLabel = code => SHORT_NAMES[code] || code;

// --- Color scales ---
function participationColor(pct) {{
  const t = Math.max(0, Math.min(1, (pct - 40) / 45));
  return `hsl(${{Math.round(200 + t * 30)}}, ${{Math.round(40 + t * 55)}}%, ${{Math.round(90 - t * 40)}}%)`;
}}
function abstentionColor(pct) {{
  const t = Math.max(0, Math.min(1, (pct - 20) / 45));
  return `hsl(${{Math.round(10 - t * 10)}}, ${{Math.round(30 + t * 60)}}%, ${{Math.round(95 - t * 40)}}%)`;
}}
function listeColor(pct) {{
  const t = Math.max(0, Math.min(1, pct / 55));
  const h = highlightedListe && COLORS[highlightedListe]
    ? hexToHsl(COLORS[highlightedListe])
    : [220, 80, 45];
  return `hsl(${{h[0]}}, ${{h[1]}}%, ${{Math.round(95 - t * (95 - h[2]))}}%)`;
}}
function hexToHsl(hex) {{
  let r = parseInt(hex.slice(1,3),16)/255, g = parseInt(hex.slice(3,5),16)/255, b = parseInt(hex.slice(5,7),16)/255;
  const max = Math.max(r,g,b), min = Math.min(r,g,b);
  let h, s, l = (max+min)/2;
  if (max === min) {{ h = s = 0; }} else {{
    const d = max - min;
    s = l > 0.5 ? d/(2-max-min) : d/(max+min);
    if (max===r) h = ((g-b)/d + (g<b?6:0))/6;
    else if (max===g) h = ((b-r)/d + 2)/6;
    else h = ((r-g)/d + 4)/6;
    h = Math.round(h*360);
  }}
  return [h, Math.round(s*100), Math.round(l*100)];
}}

// --- Feature styling ---
function getBVStyle(feature) {{
  const code_bv = feature.properties.code_bv;
  const elData = DATA[currentElection];
  const bv = elData && elData.bv[code_bv];
  const isSelected = selectedBV === code_bv;

  if (currentView === 'heatmap') {{
    return {{
      fillColor: 'transparent', fillOpacity: 0,
      weight: isSelected ? 2 : 0,
      color: isSelected ? '#ffc107' : 'transparent',
    }};
  }}

  let fillColor = '#ddd';
  if (bv) {{
    if (currentView === 'winner')
      fillColor = bv.gagnant ? getColor(bv.gagnant) : '#ccc';
    else if (currentView === 'participation')
      fillColor = participationColor(bv.general.taux_participation);
    else if (currentView === 'abstention')
      fillColor = abstentionColor(bv.general.taux_abstention);
    else if (currentView === 'liste') {{
      const l = bv.listes.find(x => x.code === highlightedListe);
      fillColor = listeColor(l ? l.pct_exprimes : 0);
    }}
  }}

  return {{
    fillColor,
    weight: isSelected ? 2.5 : 0.4,
    color: isSelected ? '#ffc107' : 'rgba(255,255,255,0.6)',
    fillOpacity: 0.88,
  }};
}}

function getArrStyle() {{
  return {{ fillOpacity: 0, weight: 2, color: 'rgba(30,30,60,0.55)' }};
}}

// --- Map init ---
function initMap() {{
  map = L.map('map', {{ zoomControl: true, preferCanvas: true }}).setView([48.857, 2.347], 12);

  L.tileLayer('https://{{s}}.basemaps.cartocdn.com/light_nolabels/{{z}}/{{x}}/{{y}}@2x.png', {{
    attribution: '© <a href="https://carto.com/">CARTO</a> | Données: <a href="https://www.data.gouv.fr/datasets/donnees-des-elections-agregees">data.gouv.fr</a> / <a href="https://opendata.paris.fr">Paris Data</a>',
    maxZoom: 19,
  }}).addTo(map);

  geoLayerBV = L.geoJSON(GEO_BV, {{
    style: getBVStyle,
    onEachFeature: (feature, layer) => {{
      layer.on({{
        mouseover: e => onHover(e, feature),
        mouseout:  e => onOut(e),
        mousemove: e => onMove(e),
        click:     ()  => onBVClick(feature.properties.code_bv),
      }});
    }},
  }}).addTo(map);

  // Arrondissement outlines on top
  geoLayerArr = L.geoJSON(GEO_ARR, {{
    style: getArrStyle,
    interactive: false,
  }}).addTo(map);

  // Labels pane above everything
  L.tileLayer('https://{{s}}.basemaps.cartocdn.com/light_only_labels/{{z}}/{{x}}/{{y}}@2x.png', {{
    maxZoom: 19, pane: 'overlayPane', interactive: false,
  }}).addTo(map);

  map.fitBounds(geoLayerBV.getBounds(), {{ padding: [16, 16] }});
}}

// --- Hover ---
function onHover(e, feature) {{
  if (selectedBV !== feature.properties.code_bv)
    e.target.setStyle({{ weight: 2, color: '#ffc107', fillOpacity: 0.95 }});

  const code_bv = feature.properties.code_bv;
  const elData = DATA[currentElection];
  const bv = elData && elData.bv[code_bv];
  if (!bv) return;

  const w = bv.listes[0];
  let winnerHtml = w
    ? `<div class="t-winner" style="color:${{getColor(w.code)}}">▶ ${{getLabel(w.code)}} — ${{w.pct_exprimes}}%</div>`
    : '';

  document.getElementById('tooltip').innerHTML = `
    <div class="t-title">${{bv.nom}}</div>
    <div class="t-sub">Participation : ${{bv.general.taux_participation}}%</div>
    <div class="t-sub">${{fmt(bv.general.exprimes)}} exprimés / ${{fmt(bv.general.inscrits)}} inscrits</div>
    ${{winnerHtml}}`;
  document.getElementById('tooltip').style.display = 'block';
}}

function onOut(e) {{
  geoLayerBV.resetStyle(e.target);
  if (selectedBV) {{
    geoLayerBV.eachLayer(l => {{
      if (l.feature && l.feature.properties.code_bv === selectedBV)
        l.setStyle({{ weight: 2.5, color: '#ffc107' }});
    }});
  }}
  document.getElementById('tooltip').style.display = 'none';
}}

function onMove(e) {{
  const tt = document.getElementById('tooltip');
  tt.style.left = (e.containerPoint.x + 16) + 'px';
  tt.style.top  = (e.containerPoint.y - 8)  + 'px';
}}

// --- Click ---
function onBVClick(code_bv) {{
  selectedBV = code_bv;
  geoLayerBV.setStyle(getBVStyle);
  renderDetail(code_bv);
}}

// --- Heat layer ---
function updateHeatLayer() {{
  if (heatLayer) {{ map.removeLayer(heatLayer); heatLayer = null; }}
  if (currentView !== 'heatmap') return;

  const h = HEATMAP_DATA[currentElection];
  if (!h) return;

  heatLayer = L.heatLayer(h.points, {{
    radius: 22,
    blur: 18,
    maxZoom: 16,
    max: 1.0,
    gradient: {{
      0.0: '#2c7bb6',
      0.25: '#abd9e9',
      0.5: '#ffffbf',
      0.75: '#fdae61',
      1.0: '#d7191c',
    }},
  }}).addTo(map);

  // Keep arr borders on top
  if (geoLayerArr) geoLayerArr.bringToFront();
}}

// --- Refresh ---
function refreshMap() {{
  geoLayerBV.setStyle(getBVStyle);
  updateHeatLayer();
  renderLegend();
}}

// --- Legend ---
function renderLegend() {{
  const legend = document.getElementById('legend');
  const elData = DATA[currentElection];

  if (currentView === 'winner') {{
    const winners = new Set();
    if (elData) for (const bv of Object.values(elData.bv)) if (bv.gagnant) winners.add(bv.gagnant);
    let html = '<h4>Liste en tête par BV</h4>';
    for (const code of Object.keys(COLORS)) {{
      if (!winners.has(code)) continue;
      const isActive = highlightedListe === code;
      html += `<div class="legend-item ${{isActive ? 'active' : ''}}" onclick="filterByListe('${{code}}')">
        <div class="swatch" style="background:${{getColor(code)}}"></div>
        <span>${{getLabel(code)}}</span></div>`;
    }}
    legend.innerHTML = html;
  }} else if (currentView === 'participation') {{
    legend.innerHTML = `<h4>Taux de participation</h4>
      <div class="gradient-bar">
        <span>40%</span>
        <div class="bar" style="background:linear-gradient(to right,hsl(200,40%,90%),hsl(230,95%,50%))"></div>
        <span>85%</span>
      </div>`;
  }} else if (currentView === 'heatmap') {{
    const h = HEATMAP_DATA[currentElection];
    const minV = h ? h.min : '?';
    const maxV = h ? h.max : '?';
    legend.innerHTML = `<h4>Heatmap participation</h4>
      <div class="gradient-bar">
        <span>${{minV}}%</span>
        <div class="bar" style="background:linear-gradient(to right,#2c7bb6,#abd9e9,#ffffbf,#fdae61,#d7191c)"></div>
        <span>${{maxV}}%</span>
      </div>
      <div style="display:flex;justify-content:space-between;font-size:0.64rem;color:#aaa;margin-top:3px;">
        <span>Faible</span><span>Fort</span>
      </div>`;
  }} else if (currentView === 'abstention') {{
    legend.innerHTML = `<h4>Taux d'abstention</h4>
      <div class="gradient-bar">
        <span>20%</span>
        <div class="bar" style="background:linear-gradient(to right,hsl(10,30%,95%),hsl(0,90%,55%))"></div>
        <span>65%</span>
      </div>`;
  }} else if (currentView === 'liste') {{
    const code = highlightedListe;
    const col = code ? getColor(code) : '#1565c0';
    legend.innerHTML = `<h4>${{getLabel(code)}}</h4>
      <div class="gradient-bar">
        <span>0%</span>
        <div class="bar" style="background:linear-gradient(to right,#f5f5f5,${{col}})"></div>
        <span>55%</span>
      </div>`;
  }}
}}

// --- Filter by liste ---
function filterByListe(code) {{
  highlightedListe = code;
  currentView = 'liste';
  document.getElementById('viewSelect').value = 'liste';
  const ls = document.getElementById('listeSelect');
  ls.value = code;
  ls.style.display = 'inline-block';
  refreshMap();
  renderTotals();
  if (selectedBV) renderDetail(selectedBV);
}}

// --- Render totals ---
function renderTotals() {{
  const elData = DATA[currentElection];
  if (!elData) return;
  const t = elData.totals;
  const container = document.getElementById('sidebar-totals');

  let html = `<h2>Paris — ${{elData.tour}}</h2>
    <div class="stat-grid">
      <div class="stat-card"><div class="value">${{fmt(t.general.inscrits)}}</div><div class="label">Inscrits</div></div>
      <div class="stat-card"><div class="value">${{t.general.taux_participation}}%</div><div class="label">Participation</div></div>
      <div class="stat-card"><div class="value">${{fmt(t.general.exprimes)}}</div><div class="label">Exprimés</div></div>
    </div>
    <h3>Résultats des listes</h3>`;

  for (const l of t.listes) {{
    const color = getColor(l.code);
    const isWinner = l === t.listes[0];
    const isHighlighted = highlightedListe === l.code;
    html += `<div class="result-bar ${{isHighlighted ? 'highlighted' : ''}}" onclick="filterByListe('${{l.code}}')">
      <div class="bar-bg" style="width:${{Math.min(l.pct_exprimes * 1.6, 96)}}%;background:${{color}}"></div>
      <div class="color-dot" style="background:${{color}}"></div>
      <div class="name">${{getLabel(l.code)}}${{isWinner ? '<span class=winner-badge>1ER</span>' : ''}}</div>
      <div class="pct">${{l.pct_exprimes}}%</div>
      <div class="votes">${{fmt(l.voix)}}</div>
    </div>`;
  }}
  container.innerHTML = html;
}}

// --- Render BV detail ---
function renderDetail(code_bv) {{
  const elData = DATA[currentElection];
  if (!elData) return;
  const bv = elData.bv[code_bv];
  if (!bv) return;
  const arr = elData.arrondissements[bv.arr];
  const container = document.getElementById('sidebar-detail');

  let html = `<h2>${{bv.nom}}</h2>
    <div class="stat-grid">
      <div class="stat-card"><div class="value">${{fmt(bv.general.inscrits)}}</div><div class="label">Inscrits</div></div>
      <div class="stat-card"><div class="value">${{bv.general.taux_participation}}%</div><div class="label">Participation</div></div>
      <div class="stat-card"><div class="value">${{fmt(bv.general.exprimes)}}</div><div class="label">Exprimés</div></div>
    </div>
    <h3>Résultats — ce bureau</h3>`;

  for (const l of bv.listes) {{
    const color = getColor(l.code);
    const isWinner = l === bv.listes[0];
    const isHighlighted = highlightedListe === l.code;
    html += `<div class="result-bar ${{isHighlighted ? 'highlighted' : ''}}" onclick="filterByListe('${{l.code}}')">
      <div class="bar-bg" style="width:${{Math.min(l.pct_exprimes * 1.6, 96)}}%;background:${{color}}"></div>
      <div class="color-dot" style="background:${{color}}"></div>
      <div class="name">${{getLabel(l.code)}}${{isWinner ? '<span class=winner-badge>1ER</span>' : ''}}</div>
      <div class="pct">${{l.pct_exprimes}}%</div>
      <div class="votes">${{fmt(l.voix)}} voix</div>
    </div>`;
  }}

  // Arrondissement summary
  if (arr) {{
    html += `<div style="margin-top:14px;"></div><h3>${{ARR_NAMES[bv.arr]}} (total)</h3>`;
    for (const l of arr.listes) {{
      const color = getColor(l.code);
      const isWinner = l === arr.listes[0];
      const isHighlighted = highlightedListe === l.code;
      html += `<div class="result-bar ${{isHighlighted ? 'highlighted' : ''}}" onclick="filterByListe('${{l.code}}')">
        <div class="bar-bg" style="width:${{Math.min(l.pct_exprimes * 1.6, 96)}}%;background:${{color}}"></div>
        <div class="color-dot" style="background:${{color}}"></div>
        <div class="name">${{getLabel(l.code)}}${{isWinner ? '<span class=winner-badge>1ER</span>' : ''}}</div>
        <div class="pct">${{l.pct_exprimes}}%</div>
        <div class="votes">${{fmt(l.voix)}}</div>
      </div>`;
    }}
  }}

  container.innerHTML = html;
}}

// --- Populate controls ---
function populateControls() {{
  const elSelect = document.getElementById('electionSelect');
  for (const e of ELECTIONS) {{
    const opt = document.createElement('option');
    opt.value = e;
    opt.textContent = e.includes('_t2') ? 'Second tour' : 'Premier tour';
    elSelect.appendChild(opt);
  }}
  elSelect.value = currentElection;
  elSelect.addEventListener('change', () => {{
    currentElection = elSelect.value;
    selectedBV = null;
    document.getElementById('sidebar-detail').innerHTML =
      '<p style="color:#bbb;font-size:0.83rem;padding:8px 0;">Cliquez sur un bureau de vote pour voir son détail.</p>';
    refreshAll();
  }});

  const viewSelect = document.getElementById('viewSelect');
  viewSelect.addEventListener('change', () => {{
    currentView = viewSelect.value;
    if (currentView !== 'liste') {{
      highlightedListe = null;
      document.getElementById('listeSelect').style.display = 'none';
    }} else {{
      document.getElementById('listeSelect').style.display = 'inline-block';
    }}
    refreshMap();
    renderTotals();
    if (selectedBV) renderDetail(selectedBV);
  }});

  const listeSelect = document.getElementById('listeSelect');
  const elData = DATA[currentElection];
  if (elData) {{
    for (const l of elData.totals.listes) {{
      const opt = document.createElement('option');
      opt.value = l.code;
      opt.textContent = getLabel(l.code);
      listeSelect.appendChild(opt);
    }}
  }}
  listeSelect.addEventListener('change', () => {{
    highlightedListe = listeSelect.value;
    currentView = 'liste';
    refreshMap();
    renderTotals();
    if (selectedBV) renderDetail(selectedBV);
  }});

  document.getElementById('toggleBtn').addEventListener('click', () => {{
    document.getElementById('sidebar').classList.toggle('collapsed');
    setTimeout(() => map.invalidateSize(), 310);
  }});
}}

function refreshAll() {{
  refreshMap();
  renderTotals();
}}

document.addEventListener('DOMContentLoaded', () => {{
  initMap();
  populateControls();
  refreshAll();
}});
</script>
</body>
</html>"""
    return html


def main():
    print("Building bureau de vote data...")
    election_data, elections = build_bv_data()
    print(f"  {len(elections)} elections, {len(next(iter(election_data.values()))['bv'])} BV")
    print("Loading GeoJSON (BV + arrondissements)...")
    geo_bv = load_geojson_bv()
    geo_arr = load_geojson_arr()
    print("Building heatmap data...")
    heatmap_data = build_heatmap_data(election_data, geo_bv)
    for eid, h in heatmap_data.items():
        print(f"  {eid}: {len(h['points'])} points, participation {h['min']}%–{h['max']}%")
    print(f"  {len(geo_bv['features'])} BV polygons, {len(geo_arr['features'])} arrondissements")
    print("Generating HTML...")
    html = build_html(election_data, elections, geo_bv, geo_arr, heatmap_data)
    out_path = os.path.join(os.path.dirname(__file__), "index.html")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)
    size_kb = os.path.getsize(out_path) // 1024
    print(f"Done! {size_kb} KB → Open {out_path}")


if __name__ == "__main__":
    main()

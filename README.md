# Paris / France elections — interactive maps

Local toolkit to explore French **election results** from open data: a **national** map served by FastAPI and DuckDB, and a **Paris 2026 municipal** bureau-de-vote map generated as static HTML.

## Requirements

- Python **3.12+**
- [uv](https://docs.astral.sh/uv/) (recommended)

## Install

```bash
uv sync
```

## Data directory

Election parquet files and GeoJSON live under `data/`. That folder is **not** tracked in Git (too large). After cloning, either:

- run the scripts below to download and build assets, or  
- copy an existing `data/` tree from someone who already ran the pipeline.

At minimum, keep `data/.gitkeep` so the directory exists; the app expects real files beside it.

---

## National map (FastAPI server)

Serves `static/index.html` and JSON APIs over aggregated national results.

### 1. Obtain result Parquet files

Place these files in `data/`:

| File | Source |
|------|--------|
| `general_results.parquet` | [data.gouv pipeline — general results](https://object.files.data.gouv.fr/data-pipeline-open/elections/general_results.parquet) |
| `candidats_results.parquet` | [data.gouv pipeline — candidats](https://object.files.data.gouv.fr/data-pipeline-open/elections/candidats_results.parquet) |

Shortcut: run `uv run python download_data.py`. That downloads both files (and produces Paris-filtered extracts used by the Paris workflow below).

### 2. Prepare derived assets

```bash
uv run python prepare_data.py
```

- Builds commune-level aggregates, slim commune GeoJSON, etc.
- **Bureau-de-vote contours** (~644 MB national file): run  
  `uv run python prepare_data.py --download-bv`  
  if you need per-department BV polygons. The server still works at **commune** level without this step.

### 3. Paris BV contours (`75.geojson`) — optional for national map

For correct BV outlines in Paris on the national app, place  
`data/bureaux-vote-paris.geojson` (Paris Open Data format with arrondissement / bureau fields), then re-run `prepare_data.py` so step **4b** can emit `data/bv_contours/75.geojson`.  
See [Paris Open Data — bureaux de vote](https://opendata.paris.fr) and export GeoJSON into `data/bureaux-vote-paris.geojson`.

### 4. Run the server

```bash
uv run uvicorn server:app --reload --port 8000
```

Open [http://localhost:8000](http://localhost:8000).

---

## Paris 2026 municipal map (static HTML)

Outputs **`index.html`** at the repo root (standalone page; not the same file as `static/index.html`).

### 1. Download and filter Paris data

```bash
uv run python download_data.py
```

### 2. Bureau polygons

Ensure `data/bureaux-vote-paris.geojson` is present (Paris Open Data GeoJSON export; same as above).

### 3. Build the page

```bash
uv run python build_map.py
```

Open the generated `index.html` in a browser, or serve it with any static file server.

---

## Sharing this repo (Git)

`data/` is gitignored. To publish:

1. Create a repository on GitHub / GitLab.
2. Add the remote and push:

   ```bash
   git remote add origin <your-repo-url>
   git push -u origin main
   ```

If you cannot use Git hosting, archive the **code** (without `data/`) with `git archive` or a zip of the tree, and send **data** separately or point colleagues at the README steps above.

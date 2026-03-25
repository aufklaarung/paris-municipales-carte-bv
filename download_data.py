"""Download and filter election data for Paris municipal elections 2026."""
import os
import requests
import pandas as pd

DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
os.makedirs(DATA_DIR, exist_ok=True)

GENERAL_PARQUET_URL = "https://object.files.data.gouv.fr/data-pipeline-open/elections/general_results.parquet"
CANDIDATS_PARQUET_URL = "https://object.files.data.gouv.fr/data-pipeline-open/elections/candidats_results.parquet"
GEOJSON_URL = "https://opendata.paris.fr/api/explore/v2.1/catalog/datasets/arrondissements/exports/geojson"

def download_file(url: str, dest: str):
    if os.path.exists(dest):
        print(f"  Already exists: {dest}")
        return
    print(f"  Downloading {url} ...")
    resp = requests.get(url, stream=True)
    resp.raise_for_status()
    with open(dest, "wb") as f:
        for chunk in resp.iter_content(chunk_size=1 << 20):
            f.write(chunk)
    print(f"  Saved to {dest}")


def main():
    # 1. Download parquet files
    general_parquet = os.path.join(DATA_DIR, "general_results.parquet")
    candidats_parquet = os.path.join(DATA_DIR, "candidats_results.parquet")
    geojson_path = os.path.join(DATA_DIR, "arrondissements-paris.geojson")

    print("Downloading general results parquet...")
    download_file(GENERAL_PARQUET_URL, general_parquet)

    print("Downloading candidats results parquet...")
    download_file(CANDIDATS_PARQUET_URL, candidats_parquet)

    print("Downloading Paris arrondissements GeoJSON...")
    download_file(GEOJSON_URL, geojson_path)

    # 2. Filter for Paris municipal elections 2026
    print("\nFiltering general results for Paris 2026 municipales...")
    df_general = pd.read_parquet(
        general_parquet,
        filters=[
            ("code_departement", "==", "75"),
            ("id_election", "in", ["2026_muni_t1", "2026_muni_t2"]),
        ],
    )
    print(f"  {len(df_general)} rows")
    print(f"  Elections: {df_general['id_election'].unique()}")
    print(f"  Communes: {sorted(df_general['code_commune'].unique())}")
    dest = os.path.join(DATA_DIR, "paris_general.parquet")
    df_general.to_parquet(dest, index=False)
    print(f"  Saved to {dest}")

    print("\nFiltering candidats results for Paris 2026 municipales...")
    df_candidats = pd.read_parquet(
        candidats_parquet,
        filters=[
            ("code_departement", "==", "75"),
            ("id_election", "in", ["2026_muni_t1", "2026_muni_t2"]),
        ],
    )
    print(f"  {len(df_candidats)} rows")
    print(f"  Elections: {df_candidats['id_election'].unique()}")
    if "nom" in df_candidats.columns:
        print(f"  Sample candidates: {df_candidats[['nom','prenom']].drop_duplicates().head(10)}")
    if "liste" in df_candidats.columns:
        print(f"  Lists: {df_candidats['liste'].unique()[:20]}")
    dest = os.path.join(DATA_DIR, "paris_candidats.parquet")
    df_candidats.to_parquet(dest, index=False)
    print(f"  Saved to {dest}")

    # 3. Quick summary
    print("\n--- General results columns ---")
    print(df_general.columns.tolist())
    print("\n--- Candidats results columns ---")
    print(df_candidats.columns.tolist())
    print("\n--- Sample general row ---")
    print(df_general.head(1).to_dict(orient="records"))
    print("\n--- Sample candidats row ---")
    print(df_candidats.head(1).to_dict(orient="records"))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Backup one-shot a backups/petsitting en la raíz del repo: BD (REST), Storage y Qdrant."""
from __future__ import annotations

import gzip
import json
import os
import sys
from datetime import datetime
from pathlib import Path

import requests
from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
load_dotenv(BACKEND_DIR / ".env", override=True)

# Evitar sqlite residual del entorno de shell
if (os.getenv("DATABASE_URL") or "").strip().lower().startswith("sqlite"):
    os.environ.pop("DATABASE_URL", None)
    load_dotenv(BACKEND_DIR / ".env", override=True)

BACKUP_DIR = Path(os.getenv("BACKUP_DIR") or (REPO_ROOT / "backups" / "petsitting")).resolve()
os.environ["BACKUP_DIR"] = str(BACKUP_DIR)

TABLES = [
    "data_dictionary",
    "data_dictionary_synonyms",
    "tag_sets",
    "tag_variants",
    "color_rules",
    "color_rule_keywords",
    "users",
    "species",
    "veterinarians",
    "breeds",
    "animals",
    "animal_care_profiles",
    "weight_records",
    "reservations",
    "lab_results",
    "dewormings",
    "health_records",
    "vaccines",
    "veterinary_products",
    "laboratory_catalog",
    "vaccine_catalog",
    "diagnosis_catalog",
    "medication_catalog",
    "event_types",
    "animal_medication_schedules",
    "animal_diagnoses",
    "animal_medications",
    "animal_observations",
    "reports",
    "report_events",
    "report_medications",
    "attachments",
    "critical_alerts",
    "ai_usage_logs",
    "expenses",
    "schema_migrations",
]


def log(msg: str) -> None:
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}", flush=True)


def normalize_supabase_url(raw: str) -> str:
    url = (raw or "").strip().rstrip("/")
    for suf in ("/rest/v1", "/storage/v1", "/auth/v1", "/functions/v1"):
        if url.endswith(suf):
            url = url[: -len(suf)].rstrip("/")
    return url


def fetch_table(base: str, key: str, table: str) -> list:
    headers = {
        "Authorization": f"Bearer {key}",
        "apikey": key,
        "Prefer": "count=exact",
    }
    rows = []
    page = 1000
    offset = 0
    while True:
        url = f"{base}/rest/v1/{table}?select=*&limit={page}&offset={offset}"
        resp = requests.get(url, headers=headers, timeout=120)
        if resp.status_code == 404:
            return None  # tabla no existe / no expuesta
        if not resp.ok:
            raise RuntimeError(f"{table}: {resp.status_code} {resp.text[:300]}")
        batch = resp.json() or []
        rows.extend(batch)
        content_range = resp.headers.get("content-range") or ""
        # content-range: 0-999/1234
        total = None
        if "/" in content_range:
            try:
                total = int(content_range.split("/")[-1])
            except ValueError:
                total = None
        offset += len(batch)
        if not batch or (total is not None and offset >= total) or len(batch) < page:
            break
    return rows


def backup_database_rest() -> Path:
    base = normalize_supabase_url(os.getenv("SUPABASE_URL") or "")
    key = (os.getenv("SUPABASE_SERVICE_ROLE_KEY") or "").strip()
    if not base or not key:
        raise SystemExit("Faltan SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY")

    db_dir = BACKUP_DIR / "db"
    db_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out = db_dir / f"petsitting_{stamp}.json.gz"

    dump = {
        "fecha": datetime.now().isoformat(),
        "source": base,
        "format": "supabase_rest_json",
        "tables": {},
        "meta": {},
    }
    log("BD: exportando tablas vía PostgREST…")
    for table in TABLES:
        try:
            rows = fetch_table(base, key, table)
        except Exception as e:
            log(f"  ! {table}: {e}")
            dump["meta"][table] = {"error": str(e)}
            continue
        if rows is None:
            log(f"  - {table}: no disponible")
            dump["meta"][table] = {"skipped": True}
            continue
        dump["tables"][table] = rows
        dump["meta"][table] = {"count": len(rows)}
        log(f"  + {table}: {len(rows)} filas")

    with gzip.open(out, "wt", encoding="utf-8") as f:
        json.dump(dump, f, ensure_ascii=False, default=str)
    latest = db_dir / "petsitting_latest.json.gz"
    if latest.exists():
        latest.unlink()
    latest.write_bytes(out.read_bytes())
    log(f"BD: listo → {out.name} ({out.stat().st_size // 1024} KB)")
    return out


def main() -> None:
    log(f"Backup → {BACKUP_DIR}")
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    # Ajustar URL de Supabase para los scripts existentes
    os.environ["SUPABASE_URL"] = normalize_supabase_url(os.getenv("SUPABASE_URL") or "")

    db_file = backup_database_rest()

    # Storage (script existente)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import backup_to_server as bts

    bts.BACKUP_DIR = BACKUP_DIR
    bts.SUPABASE_URL = os.environ["SUPABASE_URL"]
    bts.SERVICE_KEY = (os.getenv("SUPABASE_SERVICE_ROLE_KEY") or "").strip()
    bts.BUCKET = (os.getenv("SUPABASE_STORAGE_BUCKET") or "uploads").strip() or "uploads"
    bts.backup_storage_incremental()
    bts.write_manifest(db_file)

    # Qdrant → Chroma
    os.environ["CHROMA_BACKUP_PATH"] = str(BACKUP_DIR / "chroma")
    os.environ["QDRANT_BACKUP_COLLECTIONS"] = os.getenv("QDRANT_BACKUP_COLLECTIONS") or "*"
    import backup_qdrant_to_chroma as bq

    bq.BACKUP_DIR = BACKUP_DIR
    bq.CHROMA_PATH = BACKUP_DIR / "chroma"
    bq.QDRANT_URL = (os.getenv("QDRANT_URL") or "").strip()
    bq.QDRANT_API_KEY = (os.getenv("QDRANT_API_KEY") or "").strip() or None
    bq.COLLECTIONS_ENV = os.environ["QDRANT_BACKUP_COLLECTIONS"]
    bq.main()

    log("OK — backup completo (BD JSON + Storage + Qdrant/Chroma)")


if __name__ == "__main__":
    main()

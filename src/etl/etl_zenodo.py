"""ETL: Zenodo 11197764 (clause_dataset.zip) -> PostgreSQL (3NF).

Rozliczalność (ADR-002): wejściowe = zaakceptowane + odrzucone (z kodem).
Do bazy wzorcowej trafiają klauzule ABUSIVE z wybranego źródła.
Ponowne uruchomienie nie tworzy duplikatów i nie usuwa ręcznych przypisań.

Użycie: python src/etl/etl_zenodo.py data/clause_dataset.zip [--dry-run]
Połączenie: zmienna DATABASE_URL (konto z prawem zapisu).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sys
import uuid
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any

import psycopg2
from psycopg2.extras import execute_values

DATA_FILE = "clauses.jsonl"
REGISTER = "rejestr.uokik.gov.pl"
DEFAULT_DSN = "postgresql://postgres:postgres@localhost:5432/uokik_db"

Clause = tuple[str, str, str]  # uuid, treść, źródło
Rejection = tuple[int, str, str]  # numer rekordu, uuid, kod


def read_lines(path: Path) -> list[str]:
    """Czyta niepuste linie z ZIP-a lub z rozpakowanego pliku JSONL."""
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as archive:
            raw = archive.read(DATA_FILE)
    else:
        raw = path.read_bytes()
    # split po "\n": splitlines() dzieliłby też na U+2028 wewnątrz tekstu
    return [x for x in raw.decode("utf-8-sig").split("\n") if x.strip()]


def check(item: Any, source: str) -> tuple[str | None, Clause | None]:
    """Waliduje rekord; zwraca (kod odrzucenia, None) lub (None, klauzula)."""
    keys = ("uuid", "text", "label", "sourceName")
    if not isinstance(item, dict) or not all(isinstance(item.get(k), str) for k in keys):
        return "MISSING_FIELD", None
    if source != "all" and item["sourceName"] != source:
        return "OTHER_SOURCE", None
    if item["label"] != "ABUSIVE":
        return "NOT_ABUSIVE", None
    try:
        key = str(uuid.UUID(item["uuid"]))
    except ValueError:
        return "INVALID_UUID", None
    text = " ".join(item["text"].replace("\x00", "").split())
    if not text:
        return "EMPTY_TEXT", None
    if "\ufffd" in text:
        return "BROKEN_ENCODING", None
    return None, (key, text, item["sourceName"])


def transform(lines: list[str], source: str) -> tuple[list[Clause], list[Rejection]]:
    """Dzieli rekordy na zaakceptowane i odrzucone."""
    accepted: list[Clause] = []
    rejected: list[Rejection] = []
    seen_ids: set[str] = set()
    seen_texts: set[str] = set()
    for number, line in enumerate(lines, 1):
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            rejected.append((number, "", "INVALID_JSON"))
            continue
        code, clause = check(item, source)
        if clause:
            if clause[0] in seen_ids:
                code = "DUPLICATE_UUID"
            elif clause[1].casefold() in seen_texts:
                code = "DUPLICATE_TEXT"
        if code:
            rejected.append((number, str(item.get("uuid", "")) if isinstance(item, dict) else "", code))
            continue
        seen_ids.add(clause[0])
        seen_texts.add(clause[1].casefold())
        accepted.append(clause)
    return accepted, rejected


def load(accepted: list[Clause], total: int, path: Path, dsn: str) -> None:
    """Ładuje dane w jednej transakcji i weryfikuje, czy wszystkie są w bazie."""
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    conn = psycopg2.connect(dsn)
    try:
        with conn, conn.cursor() as cur:
            cur.execute(
                "INSERT INTO importy (nazwa_pliku, sha256, n_wejsciowe,"
                " n_zaakceptowane, n_odrzucone) VALUES (%s, %s, %s, %s, %s)"
                " RETURNING id_importu",
                (path.name, digest, total, len(accepted), total - len(accepted)),
            )
            import_id = cur.fetchone()[0]
            execute_values(
                cur,
                "INSERT INTO zrodla (nazwa_zrodla) VALUES %s ON CONFLICT DO NOTHING",
                [(s,) for s in {c[2] for c in accepted}],
            )
            cur.execute("SELECT nazwa_zrodla, id_zrodla FROM zrodla")
            sources = dict(cur.fetchall())
            execute_values(
                cur,
                "INSERT INTO klauzule (uuid_zenodo, tresc_klauzuli, id_zrodla,"
                " id_importu) VALUES %s ON CONFLICT (uuid_zenodo) DO NOTHING",
                [(key, text, sources[s], import_id) for key, text, s in accepted],
            )
            cur.execute(
                "SELECT COUNT(*) FROM klauzule WHERE uuid_zenodo = ANY(%s::uuid[])",
                ([c[0] for c in accepted],),
            )
            in_db = cur.fetchone()[0]
            if in_db != len(accepted):
                raise RuntimeError(f"W bazie {in_db}, oczekiwano {len(accepted)}.")
    finally:
        conn.close()


def main() -> int:
    """Punkt wejścia CLI."""
    parser = argparse.ArgumentParser(description="ETL Zenodo 11197764")
    parser.add_argument("path", type=Path)
    parser.add_argument("--source", default=REGISTER, help="sourceName lub 'all'")
    parser.add_argument("--log-dir", type=Path, default=Path("docs"))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    try:
        lines = read_lines(args.path)
        accepted, rejected = transform(lines, args.source)
        if len(lines) != len(accepted) + len(rejected):
            raise RuntimeError("Bilans rekordów się nie zgadza.")
        if not accepted:
            raise RuntimeError("Brak rekordów do załadowania.")
        args.log_dir.mkdir(parents=True, exist_ok=True)
        with (args.log_dir / "etl_errors.log").open("w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["record_no", "uuid", "code"])
            writer.writerows(rejected)
        if not args.dry_run:
            load(accepted, len(lines), args.path, os.getenv("DATABASE_URL", DEFAULT_DSN))
    except (OSError, KeyError, ValueError, RuntimeError, zipfile.BadZipFile,
            psycopg2.Error) as exc:
        print(f"BŁĄD: {exc}", file=sys.stderr)
        return 1
    print(f"wejściowe={len(lines)} zaakceptowane={len(accepted)} odrzucone={len(rejected)}")
    print(dict(Counter(code for _, _, code in rejected)))
    return 0


if __name__ == "__main__":
    sys.exit(main())

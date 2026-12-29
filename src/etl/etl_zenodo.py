
"""
SKRYPT ETL:
Wczytanie i walidacja zbioru Zenodo (11197764)
do bazy PostgreSQL (3NF)
"""

import sys
import os

import pandas as pd

from sqlalchemy import create_engine, text


# =============================================================================
# KONFIGURACJA BAZY DANYCH
# =============================================================================

DB_URI = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:postgres@localhost:5432/uokik_db"
)


# =============================================================================
# FUNKCJA: POŁĄCZENIE Z BAZĄ DANYCH
# =============================================================================

def connect_db():
    try:
        engine = create_engine(DB_URI)

        with engine.connect() as conn:
            conn.execute(text("SELECT 1;"))

        print("[OK] Połączono z bazą PostgreSQL.")

        return engine

    except Exception as e:
        print(f"[BŁĄD] Nie można połączyć się z bazą danych: {e}")

        return None


# =============================================================================
# FUNKCJA: GŁÓWNY PROCES ETL
# =============================================================================

def run_etl(file_path):

    print(
        f"=== ROZPOCZĘCIE PROCESU ETL DLA PLIKU: {file_path} ==="
    )

    # -------------------------------------------------------------------------
    # KROK 1: SPRAWDZENIE ISTNIENIA PLIKU
    # -------------------------------------------------------------------------

    if not os.path.exists(file_path):
        print(f"[BŁĄD] Plik {file_path} nie istnieje.")
        return

    # -------------------------------------------------------------------------
    # KROK 2: WCZYTYWANIE DANYCH
    # -------------------------------------------------------------------------

    print("[1/5] Wczytywanie danych...")

    if file_path.endswith(".csv"):

        df = pd.read_csv(file_path)

    elif file_path.endswith(".json") or file_path.endswith(".jsonl"):

        df = pd.read_json(
            file_path,
            lines=file_path.endswith(".jsonl")
        )

    else:

        print("[BŁĄD] Nieobsługiwany format pliku.")
        return

    # -------------------------------------------------------------------------
    # IDENTYFIKACJA KOLUMN
    # -------------------------------------------------------------------------

    col_text = next(
        (
            c for c in [
                "text",
                "tresc",
                "klauzula",
                "clause_text"
            ]
            if c in df.columns
        ),
        None
    )

    col_industry = next(
        (
            c for c in [
                "industry",
                "branza",
                "kategoria",
                "sector"
            ]
            if c in df.columns
        ),
        None
    )

    col_sig = next(
        (
            c for c in [
                "signature",
                "sygnatura",
                "decyzja",
                "case_number"
            ]
            if c in df.columns
        ),
        None
    )

    col_id = next(
        (
            c for c in [
                "id",
                "uokik_id",
                "id_uokik"
            ]
            if c in df.columns
        ),
        None
    )

    # -------------------------------------------------------------------------
    # WALIDACJA KOLUMN
    # -------------------------------------------------------------------------

    if not col_text:
        print("[BŁĄD] Brak kolumny z treścią klauzuli.")
        return

    # -------------------------------------------------------------------------
    # CZYSZCZENIE DANYCH
    # -------------------------------------------------------------------------

    df[col_text] = (
        df[col_text]
        .astype(str)
        .str.strip()
    )

    df = df[df[col_text] != ""].copy()

    if col_industry:

        df[col_industry] = (
            df[col_industry]
            .fillna("Inne / Niezdefiniowana")
            .astype(str)
            .str.strip()
        )

    else:

        df["branza_clean"] = "Inne / Niezdefiniowana"
        col_industry = "branza_clean"

    if col_sig:

        df[col_sig] = (
            df[col_sig]
            .fillna("Brak sygnatury")
            .astype(str)
            .str.strip()
        )

    else:

        df["sygnatura_clean"] = "Brak sygnatury"
        col_sig = "sygnatura_clean"

    # -------------------------------------------------------------------------
    # POŁĄCZENIE Z BAZĄ DANYCH
    # -------------------------------------------------------------------------

    engine = connect_db()

    if not engine:
        return

    # -------------------------------------------------------------------------
    # KROK 3: ZASILANIE TABELI WYMIARU - KATEGORIE BRANŻOWE
    # -------------------------------------------------------------------------

    with engine.begin() as conn:

        print(
            "[3/5] Zasilanie tabeli wymiaru: kategorie_branzowe..."
        )

        for _, row in pd.DataFrame(
            {
                "nazwa_branzy": df[col_industry].unique()
            }
        ).iterrows():

            conn.execute(
                text(
                    """
                    INSERT INTO kategorie_branzowe (nazwa_branzy)
                    VALUES (:nazwa)
                    ON CONFLICT (nazwa_branzy) DO NOTHING;
                    """
                ),
                {
                    "nazwa": row["nazwa_branzy"]
                }
            )

        ind_map = pd.read_sql(
            """
            SELECT id_branzy, nazwa_branzy
            FROM kategorie_branzowe;
            """,
            conn
        )

        ind_dict = dict(
            zip(
                ind_map["nazwa_branzy"],
                ind_map["id_branzy"]
            )
        )

        # ---------------------------------------------------------------------
        # KROK 4: ZASILANIE TABELI WYMIARU - DECYZJE UOKIK
        # ---------------------------------------------------------------------

        print(
            "[4/5] Zasilanie tabeli wymiaru: decyzje_uokik..."
        )

        for _, row in pd.DataFrame(
            {
                "sygnatura": df[col_sig].unique()
            }
        ).iterrows():

            conn.execute(
                text(
                    """
                    INSERT INTO decyzje_uokik (sygnatura)
                    VALUES (:sig)
                    ON CONFLICT (sygnatura) DO NOTHING;
                    """
                ),
                {
                    "sig": row["sygnatura"]
                }
            )

        sig_map = pd.read_sql(
            """
            SELECT id_decyzji, sygnatura
            FROM decyzje_uokik;
            """,
            conn
        )

        sig_dict = dict(
            zip(
                sig_map["sygnatura"],
                sig_map["id_decyzji"]
            )
        )

        # ---------------------------------------------------------------------
        # POBRANIE DOMYŚLNEGO ARTYKUŁU KODEKSU CYWILNEGO
        # ---------------------------------------------------------------------

        art_res = conn.execute(
            text(
                """
                SELECT id_artykulu
                FROM artykuly_kc
                WHERE numer_artykulu LIKE 'art. 385(1)%';
                """
            )
        ).fetchone()

        default_art_id = art_res[0] if art_res else 1

        # ---------------------------------------------------------------------
        # KROK 5: ZASILANIE TABELI FAKTÓW - KLAUZULE
        # ---------------------------------------------------------------------

        print(
            "[5/5] Zasilanie tabeli faktów: klauzule..."
        )

        inserted_count = 0

        for _, row in df.iterrows():

            b_id = ind_dict.get(
                row[col_industry]
            )

            s_id = sig_dict.get(
                row[col_sig]
            )

            u_id = (
                int(row[col_id])
                if col_id
                and pd.notnull(row[col_id])
                and str(row[col_id]).isdigit()
                else None
            )

            conn.execute(
                text(
                    """
                    INSERT INTO klauzule (
                        tresc_klauzuli,
                        id_uokik_orig,
                        id_branzy,
                        id_artykulu,
                        id_decyzji
                    )
                    VALUES (
                        :tresc,
                        :uokik_id,
                        :b_id,
                        :art_id,
                        :s_id
                    );
                    """
                ),
                {
                    "tresc": row[col_text],
                    "uokik_id": u_id,
                    "b_id": b_id,
                    "art_id": default_art_id,
                    "s_id": s_id
                }
            )

            inserted_count += 1

    # -------------------------------------------------------------------------
    # PODSUMOWANIE PROCESU ETL
    # -------------------------------------------------------------------------

    print(
        f"\n=== SUKCES ETL! Załadowano {inserted_count} "
        "rekordów do bazy PostgreSQL w 3NF. ==="
    )


# =============================================================================
# URUCHOMIENIE SKRYPTU
# =============================================================================

if __name__ == "__main__":

    file_arg = (
        sys.argv[1]
        if len(sys.argv) > 1
        else "uokik_zenodo.csv"
    )

    run_etl(file_arg)

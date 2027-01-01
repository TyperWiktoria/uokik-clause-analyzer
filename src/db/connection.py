"""Warstwa dostępu (tylko do odczytu) do bazy klauzul wzorcowych UOKiK.

ADR-003 / RODO: moduł nie zawiera żadnych operacji zapisu, a wszystkie sesje
są otwierane w trybie READ ONLY. Tekst umowy trafia do bazy wyłącznie jako
parametr zapytania SELECT i nie jest dołączany do logów aplikacji.

UWAGA: serwer PostgreSQL może sam zapisać treść zapytania w swoich logach.
Na serwerze należy ustawić:
    log_statement = 'none'
    log_min_error_statement = 'panic'
    log_min_duration_statement = -1
    log_min_duration_sample = -1
    log_transaction_sample_rate = 0
"""

from __future__ import annotations

import logging
import os
import threading
from contextlib import contextmanager
from typing import Any, Iterator

import psycopg2
from psycopg2.extensions import connection as PgConnection
from psycopg2.extras import RealDictCursor
from psycopg2.pool import ThreadedConnectionPool

logger = logging.getLogger(__name__)

MIN_CONNECTIONS = 1
MAX_CONNECTIONS = 10
MAX_RESULTS = 100

db_pool: ThreadedConnectionPool | None = None
_pool_lock = threading.Lock()

_CLAUSE_SELECT = """
    SELECT
        k.id_klauzuli,
        k.uuid_zenodo::text AS uuid_zenodo,
        k.tresc_klauzuli,
        z.nazwa_zrodla,
        ARRAY(
            SELECT a.numer_artykulu
            FROM klauzule_artykuly AS ka
            JOIN artykuly_kc AS a ON a.id_artykulu = ka.id_artykulu
            WHERE ka.id_klauzuli = k.id_klauzuli
            ORDER BY a.id_artykulu
        ) AS artykuly
"""

_CLAUSE_JOINS = """
    FROM klauzule AS k
    JOIN zrodla AS z ON z.id_zrodla = k.id_zrodla
"""


def _connection_params() -> dict[str, Any]:
    """Odczytuje parametry połączenia ze zmiennych środowiskowych.

    Raises:
        ValueError: gdy ``DB_PORT`` nie jest liczbą całkowitą.
    """
    return {
        "host": os.getenv("DB_HOST", "localhost"),
        "port": int(os.getenv("DB_PORT", "5432")),
        "dbname": os.getenv("DB_NAME", "uokik_db"),
        "user": os.getenv("DB_USER", "postgres"),
        "password": os.getenv("DB_PASSWORD", "postgres"),
        "connect_timeout": 5,
        "application_name": "uokik-clause-analyzer",
    }


def init_db_pool() -> ThreadedConnectionPool:
    """Tworzy pulę połączeń (idempotentnie i bezpiecznie wątkowo).

    Returns:
        Aktywna pula połączeń.

    Raises:
        psycopg2.OperationalError: gdy baza jest niedostępna.
        ValueError: przy błędnej konfiguracji.
    """
    global db_pool
    with _pool_lock:
        if db_pool is None or db_pool.closed:
            db_pool = ThreadedConnectionPool(
                MIN_CONNECTIONS, MAX_CONNECTIONS, **_connection_params()
            )
            logger.info("Zainicjowano pulę połączeń PostgreSQL.")
        return db_pool


def close_db_pool() -> None:
    """Zamyka wszystkie połączenia w puli. Można wywołać wielokrotnie."""
    global db_pool
    with _pool_lock:
        if db_pool is not None and not db_pool.closed:
            db_pool.closeall()
            logger.info("Zamknięto pulę połączeń PostgreSQL.")
        db_pool = None


@contextmanager
def get_db_cursor() -> Iterator[RealDictCursor]:
    """Udostępnia kursor ``RealDictCursor`` w transakcji tylko do odczytu.

    Transakcja jest zawsze wycofywana przy zwrocie połączenia, co przy
    samych odczytach niczego nie traci i czyści ustawienia ``SET LOCAL``.

    Yields:
        Kursor zwracający wiersze jako słowniki.

    Raises:
        psycopg2.Error: błąd połączenia lub zapytania.
        psycopg2.pool.PoolError: wyczerpana pula (ponad 10 połączeń naraz).
    """
    pool = init_db_pool()
    conn: PgConnection = pool.getconn()
    cursor: RealDictCursor | None = None
    try:
        conn.set_session(readonly=True, autocommit=False)
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        yield cursor
    except Exception as exc:
        # Nie logujemy treści wyjątku: może zawierać fragment tekstu umowy.
        logger.error(
            "Błąd operacji na bazie: %s (SQLSTATE=%s)",
            type(exc).__name__,
            getattr(exc, "pgcode", None),
        )
        if not conn.closed:
            try:
                conn.rollback()
            except psycopg2.Error:
                logger.error("Rollback nieudany, połączenie zostanie usunięte.")
                conn.close()
        raise
    finally:
        try:
            if cursor:
                cursor.close()
            if not conn.closed:
                conn.rollback()
        except psycopg2.Error:
            logger.error("Błąd sprzątania, połączenie zostanie usunięte.")
            conn.close()
        finally:
            if not pool.closed:
                pool.putconn(conn, close=bool(conn.closed))


def check_db_health() -> bool:
    """Sprawdza dostępność PostgreSQL zapytaniem ``SELECT 1``.

    Returns:
        ``True``, gdy baza odpowiada, w przeciwnym razie ``False``.
    """
    try:
        with get_db_cursor() as cursor:
            cursor.execute("SELECT 1 AS ok;")
            row = cursor.fetchone()
        return row is not None and row["ok"] == 1
    except (psycopg2.Error, ValueError) as exc:
        logger.warning("Baza niedostępna: %s", type(exc).__name__)
        return False


def search_similar_clauses_trgm(
    query_text: str, limit: int = 5, threshold: float = 0.25
) -> list[dict[str, Any]]:
    """Wyszukuje klauzule podobne trigramowo do podanego zdania lub ustępu.

    Operator ``%`` pozwala użyć indeksu GIN; samo ``SIMILARITY() >= x``
    w klauzuli WHERE by go nie wykorzystało.

    Args:
        query_text: pojedyncza klauzula (nie cała umowa). Nie jest zapisywana.
        limit: maksymalna liczba wyników (1-100).
        threshold: minimalne podobieństwo (0.0-1.0).

    Returns:
        Wyniki malejąco według ``similarity_score``; pusta lista, gdy brak
        dopasowań. Brak dopasowania nie oznacza, że zapis jest dozwolony.

    Raises:
        ValueError: przy ``limit`` lub ``threshold`` spoza zakresu.
        psycopg2.Error: błąd bazy danych.
    """
    if not 1 <= limit <= MAX_RESULTS:
        raise ValueError(f"limit musi być w zakresie 1-{MAX_RESULTS}")
    if not 0.0 <= threshold <= 1.0:
        raise ValueError("threshold musi być w zakresie 0.0-1.0")

    text = query_text.replace("\x00", "").strip()
    if not text:
        return []

    sql = (
        _CLAUSE_SELECT
        + ", SIMILARITY(k.tresc_klauzuli, %(q)s) AS similarity_score"
        + _CLAUSE_JOINS
        + """
        WHERE k.tresc_klauzuli %% %(q)s
        ORDER BY similarity_score DESC, k.id_klauzuli
        LIMIT %(limit)s;
        """
    )
    with get_db_cursor() as cursor:
        cursor.execute(
            "SELECT set_config('pg_trgm.similarity_threshold', %s, true);",
            (str(threshold),),
        )
        cursor.execute(sql, {"q": text, "limit": limit})
        return [dict(row) for row in cursor.fetchall()]


def get_all_reference_clauses() -> list[dict[str, Any]]:
    """Pobiera pełny korpus wzorcowy z metadanymi dla silnika TF-IDF.

    Returns:
        Wszystkie klauzule w stałej kolejności ``id_klauzuli``, dzięki czemu
        indeksy wierszy macierzy TF-IDF są powtarzalne.

    Raises:
        psycopg2.Error: błąd bazy danych.
    """
    sql = _CLAUSE_SELECT + _CLAUSE_JOINS + " ORDER BY k.id_klauzuli;"
    with get_db_cursor() as cursor:
        cursor.execute(sql)
        return [dict(row) for row in cursor.fetchall()]

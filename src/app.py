"""Interfejs Streamlit: triaż umowy konsumenckiej.

ADR-003: tekst umowy pozostaje w pamięci sesji; nie jest zapisywany ani logowany.
Podobieństwo liczone jest w Pythonie, więc tekst nie trafia do bazy.

Uruchomienie: streamlit run src/app.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import psycopg2
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.db.connection import get_all_reference_clauses  # noqa: E402
from src.engine.matcher import NO_MATCH_NOTE, ClauseMatcher, SentenceResult  # noqa: E402

MAX_CHARS = 50_000  # wartość robocza, do ustalenia po pomiarach czasu
LABELS = {
    "ALERT": ":red[● Duże podobieństwo]",
    "WARNING": ":orange[● Umiarkowane podobieństwo]",
}
GENERAL_REFERENCE = (
    "Zasady dotyczące niedozwolonych postanowień: art. 385¹–385³ Kodeksu cywilnego."
)


def escape(text: str) -> str:
    """Neutralizuje znaki Markdown w tekście umowy i klauzul."""
    return re.sub(r"([\\`*_{}\[\]()<>#+\-.!|~$:])", r"\\\1", text)


@st.cache_resource(show_spinner="Wczytywanie klauzul wzorcowych…")
def load_matcher() -> ClauseMatcher:
    """Buduje indeks raz na proces aplikacji (tylko z klauzul wzorcowych)."""
    return ClauseMatcher(get_all_reference_clauses())


def show_result(result: SentenceResult) -> None:
    """Wyświetla zdanie z dopasowaniami."""
    with st.container(border=True):
        st.markdown(f"**{LABELS[result.level]}**")
        st.markdown(escape(result.sentence))
        with st.expander(f"Podobne klauzule z rejestru ({len(result.matches)})"):
            for match in result.matches:
                st.markdown(f"**{match.score:.0%} podobieństwa**")
                st.markdown(escape(match.clause_text))
                if match.articles:
                    st.caption("Przypisanie pomocnicze: " + ", ".join(match.articles))


def show_report(results: list[SentenceResult]) -> None:
    """Wyświetla podsumowanie i wyniki, od największego podobieństwa."""
    found = sorted(
        (r for r in results if r.matches), key=lambda r: r.matches[0].score, reverse=True
    )
    rest = [r for r in results if not r.matches]

    red, orange, grey = st.columns(3)
    red.metric("Duże podobieństwo", sum(r.level == "ALERT" for r in results))
    orange.metric("Umiarkowane", sum(r.level == "WARNING" for r in results))
    grey.metric("Bez dopasowania", len(rest))

    if found:
        st.info(GENERAL_REFERENCE + " Podobieństwo nie przesądza, że zapis jest niedozwolony.")
        for result in found:
            show_result(result)
    if rest:
        st.caption(NO_MATCH_NOTE)
        with st.expander(f"Zdania bez dopasowania ({len(rest)})"):
            for result in rest:
                st.markdown(escape(result.sentence))


def main() -> None:
    """Rysuje stronę."""
    st.set_page_config(page_title="Analiza klauzul", page_icon="📄")
    st.title("Wstępna analiza umowy")
    st.warning(
        "Wynik pokazuje podobieństwo do klauzul z rejestru UOKiK (zbiór Zenodo 11197764). "
        "Nie jest poradą prawną. Wklejony tekst nie jest trwale zapisywany."
    )
    text = st.text_area(
        "Wklej tekst umowy po polsku", height=300, max_chars=MAX_CHARS, key="contract"
    )
    if not st.button("Analizuj", type="primary"):
        return
    if not text.strip():
        st.error("Najpierw wklej tekst umowy.")
        return
    try:
        matcher = load_matcher()
    except (psycopg2.Error, ValueError):
        st.error("Nie można wczytać klauzul. Sprawdź bazę danych i zmienne DB_USER, DB_PASSWORD.")
        return
    with st.spinner("Analizuję…"):
        results = matcher.analyze(text)
    if not results:
        st.error("Tekst jest za krótki do analizy. Wklej pełne zdania.")
        return
    show_report(results)


main()
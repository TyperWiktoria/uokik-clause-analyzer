"""Silnik podobieństwa: segmentacja umowy, TF-IDF i cosinus.

ADR-003: tekst umowy istnieje tylko w pamięci; nie jest zapisywany ani logowany.
Wynik oznacza podobieństwo tekstów, a nie ocenę prawną.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Sequence

from sklearn.feature_extraction.text import TfidfVectorizer

# Wartości ROBOCZE: do dobrania na zbiorze deweloperskim.
THRESHOLD = 0.35
HIGH_SIMILARITY = 0.60
TOP_K = 3
MIN_CHARS = 25

GENERAL_NOTE = (
    "Zapis jest podobny do klauzuli z rejestru UOKiK. Zasady dotyczące "
    "niedozwolonych postanowień znajdziesz w art. 385¹–385³ Kodeksu cywilnego. "
    "Podobieństwo nie przesądza, że zapis jest niedozwolony. To nie jest porada prawna."
)
NO_MATCH_NOTE = (
    "Nie znaleziono podobnej klauzuli powyżej ustawionego progu. "
    "Nie oznacza to, że zapis jest dozwolony."
)

_ABBREVIATIONS = (
    "art", "ust", "pkt", "par", "poz", "nr", "np", "tj", "tzw", "ww", "zw",
    "ul", "al", "os", "pl", "dz", "str", "lit", "tel", "godz", "ok", "m.in", "sp", "k.c",
)
_LIST_START = re.compile(r"^\s*(?:§|\d{1,3}[.)]|[a-z]\)|[-–•*])\s*")
_SENTENCE_END = re.compile(r"(?<=[.!?;])\s+(?=[A-ZĄĆĘŁŃÓŚŹŻ§\"„])")
_ABBREVIATION_END = re.compile(
    r"(?:^|[\s(])(?:" + "|".join(map(re.escape, _ABBREVIATIONS)) + r")\.$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Match:
    """Jedno dopasowanie do klauzuli wzorcowej."""

    clause_id: int
    clause_text: str
    score: float
    articles: tuple[str, ...]


@dataclass(frozen=True)
class SentenceResult:
    """Wynik analizy jednego zdania umowy."""

    sentence: str
    level: str  # "ALERT", "WARNING" lub "NO_MATCH" (to nie znaczy "bezpieczne")
    note: str
    matches: tuple[Match, ...]


def split_sentences(text: str, min_chars: int = MIN_CHARS) -> list[str]:
    """Dzieli umowę na zdania i punkty; skleja wiersze łamane np. z PDF.

    Fragmenty krótsze niż ``min_chars`` (nagłówki, numeracja) są pomijane.
    """
    blocks: list[str] = []
    new_block = True
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            new_block = True
            continue
        if new_block or _LIST_START.match(stripped):
            blocks.append(stripped)
        else:
            blocks[-1] += " " + stripped
        new_block = False

    sentences: list[str] = []
    for block in blocks:
        block = _LIST_START.sub("", block, count=1)
        buffer = ""
        for part in _SENTENCE_END.split(block):
            buffer = f"{buffer} {part}".strip()
            if not _ABBREVIATION_END.search(buffer):
                sentences.append(buffer)
                buffer = ""
        if buffer:
            sentences.append(buffer)
    return [s for s in sentences if len(s) >= min_chars]


class ClauseMatcher:
    """Porównuje zdania umowy z korpusem klauzul wzorcowych.

    Macierz TF-IDF powstaje raz, przy tworzeniu obiektu. N-gramy znakowe
    częściowo radzą sobie z polską odmianą bez lematyzacji.
    """

    def __init__(
        self,
        clauses: Sequence[dict[str, Any]],
        threshold: float = THRESHOLD,
        high: float = HIGH_SIMILARITY,
        top_k: int = TOP_K,
    ) -> None:
        """Buduje indeks z wierszy ``get_all_reference_clauses()``.

        Raises:
            ValueError: pusty korpus lub niespójne parametry.
        """
        if not clauses:
            raise ValueError("Korpus klauzul jest pusty. Uruchom ETL.")
        if not 0.0 < threshold <= high <= 1.0 or top_k < 1:
            raise ValueError("Wymagane: 0 < threshold <= high <= 1 oraz top_k >= 1.")
        self._clauses = list(clauses)
        self.threshold, self.high, self.top_k = threshold, high, top_k
        self._vectorizer = TfidfVectorizer(
            analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True
        )
        self._matrix = self._vectorizer.fit_transform(
            c["tresc_klauzuli"] for c in self._clauses
        )

    def analyze(self, contract_text: str) -> list[SentenceResult]:
        """Analizuje umowę zdanie po zdaniu, w kolejności z tekstu."""
        sentences = split_sentences(contract_text)
        if not sentences:
            return []
        # Wektory są znormalizowane (L2), więc iloczyn skalarny to cosinus.
        scores = (self._vectorizer.transform(sentences) @ self._matrix.T).toarray()
        return [self._result(s, row) for s, row in zip(sentences, scores)]

    def _result(self, sentence: str, row: Any) -> SentenceResult:
        """Wybiera top-k dopasowań powyżej progu dla jednego zdania."""
        order = (-row).argsort(kind="stable")[: self.top_k]
        matches = tuple(
            Match(
                clause_id=self._clauses[i]["id_klauzuli"],
                clause_text=self._clauses[i]["tresc_klauzuli"],
                score=min(float(row[i]), 1.0),
                articles=tuple(self._clauses[i].get("artykuly") or ()),
            )
            for i in order
            if row[i] >= self.threshold
        )
        if not matches:
            return SentenceResult(sentence, "NO_MATCH", NO_MATCH_NOTE, ())
        level = "ALERT" if matches[0].score >= self.high else "WARNING"
        return SentenceResult(sentence, level, GENERAL_NOTE, matches)


if __name__ == "__main__":
    from src.db.connection import close_db_pool, get_all_reference_clauses

    sample = (
        "1. Sądem właściwym do rozstrzygania sporów jest sąd siedziby pożyczkodawcy.\n"
        "2. Najemca płaci czynsz do 10. dnia każdego miesiąca."
    )
    try:
        for result in ClauseMatcher(get_all_reference_clauses()).analyze(sample):
            print(f"\n[{result.level}] {result.sentence}")
            for match in result.matches:
                print(f"  {match.score:.0%}  {match.clause_text[:120]}")
    finally:
        close_db_pool()
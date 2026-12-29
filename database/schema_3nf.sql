
-- =============================================================================
-- SCHEMAT BAZY DANYCH POSTGRESQL W 3. POSTACI NORMALNEJ (3NF)
-- System wykrywania klauzul niedozwolonych
-- (Rejestr UOKiK / Zenodo 11197764)
-- =============================================================================


-- =============================================================================
-- CZYSZCZENIE ISTNIEJĄCYCH TABEL
-- =============================================================================

DROP TABLE IF EXISTS klauzule CASCADE;
DROP TABLE IF EXISTS decyzje_uokik CASCADE;
DROP TABLE IF EXISTS artykuly_kc CASCADE;
DROP TABLE IF EXISTS kategorie_branżowe CASCADE;


-- =============================================================================
-- ROZSZERZENIE DO WYSZUKIWANIA PODOBIEŃSTWA TEKSTU (TRIGRAMY)
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS pg_trgm;


-- =============================================================================
-- 1. TABELA WYMIARU: KATEGORIE BRANŻOWE
-- =============================================================================

CREATE TABLE kategorie_branzowe (
    id_branzy SERIAL PRIMARY KEY,
    nazwa_branzy VARCHAR(200) NOT NULL UNIQUE
);


-- =============================================================================
-- 2. TABELA WYMIARU: TAKSONOMIA PRAWNA (KODEKS CYWILNY)
-- ART. 385(1) – 385(3) KC
-- =============================================================================

CREATE TABLE artykuly_kc (
    id_artykulu SERIAL PRIMARY KEY,
    numer_artykulu VARCHAR(100) NOT NULL UNIQUE,
    opis_skrocony TEXT
);


-- =============================================================================
-- 3. TABELA WYMIARU: DECYZJE I SYGNATURY UOKIK / SOKIK
-- =============================================================================

CREATE TABLE decyzje_uokik (
    id_decyzji SERIAL PRIMARY KEY,
    sygnatura VARCHAR(150) NOT NULL UNIQUE,
    data_decyzji DATE
);


-- =============================================================================
-- 4. TABELA FAKTU: KLAUZULE ABUZYWNE
-- =============================================================================

CREATE TABLE klauzule (
    id_klauzuli SERIAL PRIMARY KEY,
    tresc_klauzuli TEXT NOT NULL,
    id_uokik_orig INT,

    id_branzy INT
        REFERENCES kategorie_branzowe(id_branzy)
        ON DELETE SET NULL,

    id_artykulu INT
        REFERENCES artykuly_kc(id_artykulu)
        ON DELETE SET NULL,

    id_decyzji INT
        REFERENCES decyzje_uokik(id_decyzji)
        ON DELETE SET NULL,

    data_dodania TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);


-- =============================================================================
-- INDEKSY DLA WYDAJNOŚCI ZAPYTAŃ (T_EXEC < 500 MS)
-- =============================================================================

CREATE INDEX idx_klauzule_tresc_trgm
    ON klauzule
    USING gin (tresc_klauzuli gin_trgm_ops);

CREATE INDEX idx_klauzule_branza
    ON klauzule(id_branzy);

CREATE INDEX idx_klauzule_artykul
    ON klauzule(id_artykulu);


-- =============================================================================
-- INICJALIZACJA SŁOWNIKA KODEKSU CYWILNEGO
-- ART. 385(1) – 385(3) KC
-- =============================================================================

INSERT INTO artykuly_kc (numer_artykulu, opis_skrocony)
VALUES
    (
        'art. 385(1) § 1 KC',
        'Klauzula ogólna abuzywności - postanowienia nieuzgodnione indywidualnie kształtujące prawa i obowiązki w sposób sprzeczny z dobrymi obyczajami'
    ),
    (
        'art. 385(2) KC',
        'Ocena zgodności postanowienia umowy z dobrymi obyczajami wg stanu z chwili zawarcia umowy'
    ),
    (
        'art. 385(3) pkt 1 KC',
        'Wyłączenie lub ograniczenie odpowiedzialności za szkody na osobie'
    ),
    (
        'art. 385(3) pkt 2 KC',
        'Wyłączenie lub istotne ograniczenie odpowiedzialności za niewykazanie lub nienależyte wykonanie zobowiązania'
    ),
    (
        'art. 385(3) pkt 3 KC',
        'Wyłączenie lub ograniczenie uprawnienia do odstąpienia od umowy lub jej wypowiedzenia'
    ),
    (
        'art. 385(3) pkt 4 KC',
        'Uzależnienie zawarcia umowy od przyrzeczenia przez konsumenta zawierania dalszych umów'
    ),
    (
        'art. 385(3) pkt 5 KC',
        'Uzależnienie wykonania umowy od okoliczności zależnych tylko od woli kontrahenta konsumenta'
    ),
    (
        'art. 385(3) pkt 6 KC',
        'Przyznanie kontrahentowi konsumenta prawa do wiążącej interpretacji umowy'
    ),
    (
        'art. 385(3) pkt 7 KC',
        'Uzależnienie spełnienia świadczenia od okoliczności ocenianych według uznania kontrahenta'
    ),
    (
        'art. 385(3) pkt 8 KC',
        'Uzależnienie prawa konsumenta do żądania zwrotu spełnionego świadczenia od uprzedniego odstąpienia od umowy'
    ),
    (
        'art. 385(3) pkt 9 KC',
        'Przyznanie kontrahentowi prawa do dokonywania zmian umowy bez ważnej przyczyny'
    ),
    (
        'art. 385(3) pkt 10 KC',
        'Uprawnienie do jednostronnego ustalenia lub zmiany ceny po zawarciu umowy bez prawa odstąpienia'
    ),
    (
        'art. 385(3) pkt 11 KC',
        'Przyznanie prawa do jednostronnego określenia czy świadczenie zostało spełnione zgodnie z umową'
    ),
    (
        'art. 385(3) pkt 12 KC',
        'Wyłączenie obowiązku zwrotu zapłaconej ceny w razie rezygnacji ze świadczenia'
    ),
    (
        'art. 385(3) pkt 13 KC',
        'Ograniczenie obowiązku zwrotu świadczenia w razie odstąpienia od umowy'
    ),
    (
        'art. 385(3) pkt 14 KC',
        'Pozbawienie wyłącznie konsumenta uprawnienia do rozwiązania umowy, jej wypowiedzenia lub odstąpienia'
    ),
    (
        'art. 385(3) pkt 15 KC',
        'Naruszenie równowagi stron w zakresie kar umownych lub odstępnego'
    ),
    (
        'art. 385(3) pkt 16 KC',
        'Narzucenie konsumentowi obowiązku zapłaty rażąco wygórowanej kary umownej'
    ),
    (
        'art. 385(3) pkt 17 KC',
        'Ograniczenie lub wyłączenie prawa potrącenia wierzytelności konsumenta'
    ),
    (
        'art. 385(3) pkt 18 KC',
        'Stanowienie, że umowa zawarta na czas oznaczony ulega przedłużeniu, jeśli konsument nie złoży sprzeciwu w rażąco krótkim terminie'
    ),
    (
        'art. 385(3) pkt 19 KC',
        'Przewidywanie obowiązku zapłaty ceny bez możliwości zapoznania się z treścią umowy przed jej zawarciem'
    ),
    (
        'art. 385(3) pkt 20 KC',
        'Narzucenie właściwości sądu lub rozstrzygania sporów przez sąd polubowny'
    ),
    (
        'art. 385(3) pkt 21 KC',
        'Przeniesienie na konsumenta ciężaru dowodu'
    ),
    (
        'art. 385(3) pkt 22 KC',
        'Narzucenie konsumentowi polskiego lub obcego prawa właściwego'
    ),
    (
        'art. 385(3) pkt 23 KC',
        'Upoważnienie kontrahenta konsumenta do przeniesienia praw i obowiązków z umowy bez zgody konsumenta'
    )

ON CONFLICT (numer_artykulu) DO NOTHING;


-- =============================================================================
-- KONIEC SKRYPTU
-- =============================================================================

-- Schemat 3NF pod zbiór Zenodo 11197764 (pola: uuid, text, label, sourceName).
-- UWAGA: usuwa poprzednie tabele razem z danymi. Uruchamiać jako postgres.
BEGIN;

DROP TABLE IF EXISTS klauzule_artykuly, klauzule, zrodla, importy,
    artykuly_kc, kategorie_branzowe, decyzje_uokik CASCADE;

CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE TABLE zrodla (
    id_zrodla    SERIAL PRIMARY KEY,
    nazwa_zrodla VARCHAR(100) NOT NULL UNIQUE
);

CREATE TABLE importy (
    id_importu    SERIAL PRIMARY KEY,
    nazwa_pliku   TEXT NOT NULL,
    sha256        CHAR(64) NOT NULL,
    data_importu  TIMESTAMPTZ NOT NULL DEFAULT now(),
    n_wejsciowe   INT NOT NULL,
    n_zaakceptowane INT NOT NULL,
    n_odrzucone   INT NOT NULL,
    CHECK (n_wejsciowe = n_zaakceptowane + n_odrzucone)
);

CREATE TABLE klauzule (
    id_klauzuli    SERIAL PRIMARY KEY,
    uuid_zenodo    UUID NOT NULL UNIQUE,
    tresc_klauzuli TEXT NOT NULL CHECK (btrim(tresc_klauzuli) <> ''),
    id_zrodla      INT NOT NULL REFERENCES zrodla(id_zrodla),
    id_importu     INT NOT NULL REFERENCES importy(id_importu)
);
CREATE INDEX idx_klauzule_tresc_trgm ON klauzule
    USING gin (tresc_klauzuli gin_trgm_ops);

-- Słownik przepisów (z Kodeksu cywilnego, nie z Zenodo).
CREATE TABLE artykuly_kc (
    id_artykulu    SERIAL PRIMARY KEY,
    numer_artykulu VARCHAR(100) NOT NULL UNIQUE
);
INSERT INTO artykuly_kc (numer_artykulu)
VALUES ('art. 385(1) § 1 KC'), ('art. 385(2) KC');
INSERT INTO artykuly_kc (numer_artykulu)
SELECT 'art. 385(3) pkt ' || n || ' KC' FROM generate_series(1, 23) AS n;

-- Ręczne przypisania (wiele do wielu). ETL tej tabeli nie wypełnia.
CREATE TABLE klauzule_artykuly (
    id_klauzuli INT NOT NULL REFERENCES klauzule(id_klauzuli) ON DELETE CASCADE,
    id_artykulu INT NOT NULL REFERENCES artykuly_kc(id_artykulu),
    PRIMARY KEY (id_klauzuli, id_artykulu)
);

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'uokik_app') THEN
        GRANT SELECT ON klauzule, zrodla, artykuly_kc, klauzule_artykuly
            TO uokik_app;
    END IF;
END $$;

COMMIT;

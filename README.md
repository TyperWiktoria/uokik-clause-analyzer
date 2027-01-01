# UOKiK Clause Analyzer
 
Wstępna analiza umów konsumenckich: wyszukiwanie zapisów podobnych do klauzul z rejestru UOKiK. Wynik nie jest poradą prawną.
 
## Dane
Zenodo 11197764 (Dadas i in.), licencja CC BY-NC-SA 4.0. Danych nie ma w repozytorium: pobierz `clause_dataset.zip` do `data/`.
Do bazy trafiają klauzule ABUSIVE ze źródła rejestr.uokik.gov.pl. Zbiór nie zawiera branży, sygnatur, dat ani artykułów KC,
dlatego wyniki odsyłają ogólnie do art. 385¹–385³ KC.
 
## Struktura
- `database/schema_3nf.sql` – schemat (uruchomienie usuwa stare tabele)
- `src/etl/etl_zenodo.py` – import z rozliczeniem rekordów
- `src/db/connection.py` – dostęp tylko do odczytu
- `src/engine/`, `src/app.py` – silnik i interfejs (w budowie)
 
## Uruchomienie (Windows, PowerShell)
1. Utwórz bazę `uokik_db` i uruchom w niej `database/schema_3nf.sql`.
2. `pip install -r requirements.txt`
3. `$env:DATABASE_URL="postgresql://postgres:<hasło>@localhost:5432/uokik_db"`
4. `python src/etl/etl_zenodo.py data\clause_dataset.zip`

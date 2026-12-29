\# UOKiK Clause Analyzer
Aplikacja do automatycznej analizy i prewencyjnego triażu umów konsumenckich (B2C) pod kątem klauzul niedozwolonych (abuzywnych).
## 🚀 Architektura i Założenia 
- \*\*Silnik NLP:\*\* Deterministyczne wyszukiwanie podobieństwa kosinusowego (TF-IDF) z korpusem decyzji UOKiK.
- \*\*Baza Danych:\*\* PostgreSQL w 3\. postaci normalnej (3NF).
- \*\*Interfejs:\*\* Streamlit (GUI z prezentacją wyników w skali kolorów).
- \*\*Bezpieczeństwo i RODO:\*\* Przetwarzanie umów wyłącznie w ulotnej pamięci RAM sesji (brak zapisu treści umów w bazie SQL).
## 📁 Struktura Projektu
- \`database/\` - Schemat bazy PostgreSQL (3NF).
- \`docs/\` - Dokumentacja projektowa, w tym ADR oraz specyfikacja wymagań.
- \`src/etl/\` - Potok pobierania i przetwarzania danych ze zbioru Zenodo 11197764\.
- \`src/engine/\` - Silnik wyszukiwania podobieństw tekstowych.
- \`src/db/\` - Warstwa połączenia z bazą PostgreSQL.
- \`src/app.py\` - Główny plik aplikacji Streamlit.
- \`tests/\` - Zbiór testowy (Gold Standard - 30 umów) i skrypty ewaluacji miary F1\.
## 🛠️ Instalacja i Uruchomienie 
1\. Stwórz i aktywuj środowisko wirtualne: 
\`\`\`bash 
python3 -m venv venv
source venv/bin/activate # Linux/macOS 
# venv\\Scripts\\activate # Windows

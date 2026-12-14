# MobiScan KI-Leadgenerator (Abacus-KMU mit Warenfluss)

Automatisierte Leadgenerierung für die **MobiScan AG** (Wittenbach SG), aufgebaut wie das SYMA-Akquise-System und
umgebaut aus der projekt7-Akquise: vorhandene Adresslisten importieren und neu bewerten, neue Zielfirmen per KI-Websuche
finden, deterministisch bewerten, im Dashboard prüfen und die Mail-Sequenz (Erstmail, Nachfass 1 und 2 im Wochentakt) begleiten.

**Produkt:** MobiScan erfasst Waren- und Materialflüsse per QR-Code und bucht direkt in **Abacus** (Rüsten und Bestellungen
für die Abacus-Auftragsbearbeitung, Lagereingang, Lagerausgang, Umbuchung, Inventur). Cloud-Lösung, Einführung über den
Abacus-Vertriebspartner des Kunden. MobiScan funktioniert nur mit Abacus.

**Zielprofil:** Schweizer KMU, die **Abacus nutzen** und **physische Waren lagern, rüsten oder versenden**.
Fokus **Produktion** und **Handel**; weitere Firmen mit Warenfluss (z. B. Gewerbe mit Lager oder Werkhof) sind nicht
ausgeschlossen, erhalten aber weniger Punkte. 10–250 Mitarbeitende, Deutschschweiz mit Bonus Ostschweiz.
Grundlage: Deep Research «MobiScan Firmenprofil für Leadgenerator» (Dezember 2026).

---

## Grundsätze

1. **Die KI extrahiert, eine feste Regel rechnet.** Claude liest die Firmenwebsite (Karriere-Seite zuerst, weil Abacus meist in Stelleninseraten steht) und liefert Fakten mit Zitat und Quelle. Der Score (0–100, Klassen A/B/C) wird in Python aus `config/scoring_model.yaml` berechnet.
2. **Kein Beleg, keine Punkte.** Jedes Zitat wird gegen den geladenen Seitentext geprüft; erfundene Zitate geben 0 Punkte.
3. **Abacus ist Pflicht für Klasse A.** Ohne Beleg für «Abacus im Einsatz» wird ein Lead höchstens Klasse B (`pflicht_fuer_a`). B-Leads mit hohem Score sind Kandidaten für eine manuelle Abacus-Prüfung.
4. **Abzug:** AbaPoint (Gratis-App von Abacus) oder eine andere mobile Scan-Lösung bereits im Lager: −10 Punkte.
5. **K.o.-Kriterien:** Bestandskunde MobiScan, Software-/Scan-Anbieter oder Abacus-Partner, anderes ERP im Einsatz, ausserhalb Deutschschweiz → Score 0.
6. **Schwellen:** A ≥ 70 (Prüfung durch Vertrieb), B 50–69 (Wiedervorlage nach 28 Tagen), C < 50 (verworfen, im Dashboard sichtbar).
7. **Kein automatischer Mailversand.** Entwürfe werden erzeugt, der Vertrieb versendet selbst (UWG Art. 3 Abs. 1 lit. o).
8. **Audit-Trail:** Jeder Lead speichert die Modellversion; jeder Lauf wird im Blatt «Protokoll» festgehalten.
9. **Speicher:** Excel-Arbeitsmappe `data/MobiScan_Leads.xlsx`, auf Vercel und in GitHub Actions gemeinsam über Vercel Blob (`leads/MobiScan_Leads-*`). Die früheren projekt7-Daten (`leads/projekt7_Leads-*`) bleiben im Blob unberührt.

## Scoring-Modell v2.0.0 (Entwurf, Freigabe durch MobiScan ausstehend)

| Kriterium | Punkte |
| --- | --- |
| Abacus im Einsatz (Pflicht für A) | 25 |
| Branche: Produktion / Handel / Gewerbe | 15 / 15 / 8 |
| eigenes Lager / Warenfluss | 15 |
| offene Stelle Lager, Logistik, Auftragsabwicklung | 10 |
| Digitalisierungs- oder Inventursignal | 10 |
| Grösse 10–250 Mitarbeitende | 5 |
| Region Ostschweiz / Deutschschweiz | 5 / 3 |
| Wachstumssignal | 5 |
| Ansprechperson in Zielrolle | 5 |
| direkter Kontaktweg | 5 |
| AbaPoint bereits im Einsatz | −10 |

## Websuche

Segmente in `config/segmente.yaml` mit Anteil je Lauf: **A Produktion 50 %**, **B Handel 35 %**, **C weitere Branche 15 %**.
Zuerst laufen Abacus-Signalsuchen (z. B. «Stelle Lagerist Abacus St. Gallen», «Abacus Success Story Handel Lager»),
danach Branche × Kanton. Software-, ERP- und Scan-Anbieter, Abacus-Partner, Jobportale und Verzeichnisse werden nicht aufgenommen.

## Ablauf eines Laufs (`python -m p7_akquise.pipeline`)

| Schritt | Was passiert |
| --- | --- |
| 1 | Freigaben/Verwerfungen aus der Excel-Datei übernehmen |
| 1b | Mail-Entwürfe für freigegebene Leads, Nachfass 1 nach 5 Werktagen, Nachfass 2 nach 10, danach «kalt» |
| 2 | Importierte Adressen («zu bewerten») recherchieren: Website ermitteln (falls fehlend), Seiten lesen, bewerten |
| 3 | Neue Zielfirmen per KI-Websuche (Suchbegriffe je Segment in `config/segmente.yaml`) |
| 4 | Abgleich gegen Bestand, Ausschlussliste und Verworfen; fällige B-Leads werden neu bewertet |
| 5/6 | Recherche (bis 5 Seiten, Karriere-Seite zuerst), Belegprüfung, Scoring |
| 7 | Speichern und Protokoll |
| 8 | Wochenübersicht per Mail (optional, SMTP) |

## Adressliste importieren

Im Dashboard über **«Adressliste importieren»** (oder per API `POST /api/import`). Besonders wertvoll: Kundenlisten von
Abacus-Partnern (z. B. projekt7-Referenzen aus Handel und Produktion) oder Messekontakte.

- Formate: `.xlsx`, `.xlsm`, `.csv` (Semikolon oder Komma). Vorlage: `GET /api/import/vorlage.xlsx`.
- Spalten werden automatisch erkannt (Firma, Website, Strasse, PLZ, Ort, Kanton, Branche, Mitarbeitende, Anrede, Vorname, Nachname, Funktion, E-Mail, Telefon, Bemerkung, Angeschrieben …). Vor dem Import zeigt eine Vorschau die Zuordnung.
- Alle Firmen werden **neu bewertet** (Status «zu bewerten»). Bemerkungen, Häkchen und durchgestrichene Zeilen bleiben als **Historie** sichtbar.
- Fehlt die Website, wird sie aus der E-Mail-Domain abgeleitet oder im Lauf per Websuche ermittelt.
- Firmen auf der Ausschlussliste werden übersprungen. Bereits vorhandene Firmen werden ergänzt, nicht überschrieben.
- Pro Lauf werden höchstens `import_bewertungen_pro_lauf` Adressen bewertet (Standard 60).

## Dashboard «MobiScan Lead-Cockpit»

KPIs, Filter nach Status, Klasse, Segment und Herkunft, Detailansicht mit Teilscores, Quellen, Historie und Ansprechperson,
Freigabe/Verwerfen mit Pflichtgrund (u. a. «kein Abacus», «nutzt AbaPoint», «anderes ERP»), Mail-Entwurf zum Kopieren,
Rückmeldungen «Termin vereinbart», «Interesse», «Später interessant» (Wiedervorlage 90 Tage) und «Absage», CSV-Export.

```bash
pip install -e ".[dev]"
STORAGE_BACKEND=local uvicorn p7_akquise.dashboard.api:app --reload --port 8000
```

## Lauf ausführen

```bash
python -m p7_akquise.pipeline --dry-run                          # Testlauf ohne Schreiben
python -m p7_akquise.pipeline --max-kandidaten 0 --max-import 200  # nur importierte Adressen bewerten
python -m p7_akquise.pipeline                                    # regulärer Lauf
```

## Betrieb (wie SYMA)

- **GitHub Actions** (`.github/workflows/weekly.yml`): nur manuell (Pilotphase), mit Dry-Run, `max_kandidaten`, `max_import`.
  Secrets: `ANTHROPIC_API_KEY`, `BLOB_READ_WRITE_TOKEN`, optional `DIGEST_TO`, `SMTP_*`; Variable `DASHBOARD_URL`.
- **Vercel**: `vercel.json` und `api/index.py` stellen das Dashboard bereit; Blob-Speicher mit dem Projekt verbinden.
  Für den Knopf «Lauf starten»: `GITHUB_TOKEN` und `GITHUB_REPO` setzen.

## Konfiguration

| Datei | Inhalt |
| --- | --- |
| `config/scoring_model.yaml` | Kriterien, Punkte, Pflicht für A, K.o., Schwellen, Labels. **Entwurf, Freigabe durch MobiScan ausstehend.** |
| `config/segmente.yaml` | Segmente A Produktion, B Handel, C weitere Branche, Anteile, Suchbegriffe, Kantone |
| `config/settings.yaml` | Limits pro Lauf, Nachfass-Takt, Speicherpfad |
| `prompts/extraction.md` | Verbindlicher Extraktionsprompt |

## Tests

```bash
python -m pytest -q
```

## Aus SYMA übernommen (Dezember 2026)

- **Modell und Robustheit:** Sonnet 5.5 (Sonnet 4.5 wurde am 30.11.2026 abgeschaltet), Antwort der Bewertung über einen Werkzeugaufruf (immer gültiges JSON, Reparatur als Rückfall), genug Antwortlänge für Websuche und Seitenabruf (vorher 64 Tokens: Suchen wurden teils gar nicht ausgeführt), Abbruch bei erschöpftem Anthropic-Budget (Bisheriges wird gespeichert, Workflow endet rot), Prozess-Sperre für den gemeinsamen Speicher, kein Rückfall auf die Vorlage im Blob-Betrieb.
- **Belege:** E-Mail-Adressen und Telefonnummern aus mailto:/tel:-Links zählen als Beleg (auch 071… gegen +41 71…).
- **Import:** Spalte «Kaufsignal» (auch «Anlass»), Firmen werden auch am Namen erkannt (keine Dubletten bei anderer Domain), falsche Websites (z. B. Verzeichnisse) werden über die Importliste korrigiert und neu bewertet.
- **LinkedIn-Hinweise:** Für A- und B-Leads sucht der Lauf mögliche Ansprechpersonen über die Titel von Suchtreffern (LinkedIn selbst wird nicht aufgerufen). Unbestätigt, ohne Punkte, abschaltbar mit `LINKEDIN_SUCHE=0`.
- **Cockpit:** Status per Auswahlmenü mit Farben nach Bedeutung, Kommentar und Wiedervorlage bei jedem Statuswechsel, Verlauf, «Entscheid zurücksetzen», Filter und KPI «Fällig: Nachfassen & Wiedervorlage», Mail-Entwurf Neukunde sofort bei Freigabe und direkt im Detail, Kundenkarte drucken / als PDF (für die Übergabe an den Abacus-Partner), Website-Links in der Liste, Liste ohne seitliches Scrollen.
- **Läufe nur von Hand:** kein automatischer Montagslauf mehr; Start über «Lauf starten» im Cockpit oder unter GitHub → Actions → Run workflow.

## Offene Punkte vor dem Pilot

- Scoring-Modell mit MobiScan (Alex Krapf) abstimmen und freigeben, insbesondere: Ist AbaPoint ein Abzug oder ein Wechselsignal?
- Ausschlussliste befüllen (MobiScan-Bestandskunden, laufende Offerten, Opt-outs).
- Absendername und Signatur in `steps/drafts.py` (`ABSENDER`) setzen.
- Lead-Übergabe klären: Wer kontaktiert Endkunden (MobiScan, projekt7 oder der betreuende Abacus-Partner)?
- Rechtliches prüfen: Kaltakquise (UWG, DSG) und Nutzungsbedingungen der Quellen.
- Ausbau: zweiter Lead-Strom für Abacus-Vertriebspartner als Wiederverkäufer (Channel-Leads).
- MobiScan sucht vorerst nur in der Schweiz; keine Ausschreibungen und keine Länder-Erweiterung (Entscheid Dez 2026).

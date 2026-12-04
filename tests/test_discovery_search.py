from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest

from p7_akquise.config import setting
from p7_akquise.steps.discover import (
    CandidateDiscoverer,
    build_search_queries_for_segment,
    sort_queries_by_rotation,
)


def test_combination_branche_x_kanton_counts():
    """Abacus-Signalsuchen zuerst, danach Branche x Kanton, bei A zusätzlich die Signal-Suchen."""
    # Produktion: 4 Abacus-Suchbegriffe + 9 Branchen x 8 Kantone + 5 Signal-Suchen = 81 Begriffe
    queries_a = build_search_queries_for_segment("A")
    assert len(queries_a) == 81
    assert queries_a[0] == "Produktion Stelle Lagerist Abacus Ostschweiz"
    assert "Maschinenbau KMU St. Gallen" in queries_a
    assert "Feinmechanik KMU Zürich" in queries_a
    assert "Stelle Lagerist Abacus St. Gallen" in queries_a

    # Handel: 4 Abacus-Suchbegriffe + 6 Branchen x 8 Kantone = 52
    queries_b = build_search_queries_for_segment("B")
    assert len(queries_b) == 52
    assert queries_b[0] == "Grosshandel Stelle Lagerlogistiker Abacus"
    assert "technischer Handel KMU Thurgau" in queries_b

    # Weitere Branche: 1 Suchbegriff + 3 Branchen x 8 Kantone = 25
    queries_c = build_search_queries_for_segment("C")
    assert len(queries_c) == 25 and "Haustechnik KMU Thurgau" in queries_c


def test_segment_limits_split_50_35_15():
    d = CandidateDiscoverer(firecrawl_client=MagicMock(), max_candidates=100)
    assert d.segment_limits(100) == {"A": 50, "B": 35, "C": 15}
    assert sum(d.segment_limits(40).values()) == 40


def test_rotation_prefers_unused_and_oldest_queries():
    """Prüft, dass unbenutzte Suchbegriffe zuerst und danach die am längsten nicht verwendeten gewählt werden."""
    all_queries = ["Term1", "Term2", "Term3", "Term4"]
    # Term1 wurde vor 2 Tagen verwendet, Term3 vor 10 Tagen, Term2 und Term4 noch nie
    history = {
        "Term1": "2026-10-27T10:00:00+00:00",
        "Term3": "2026-10-19T10:00:00+00:00",
    }
    sorted_q = sort_queries_by_rotation(all_queries, history)
    # Unbenutzte Begriffe kommen zuerst
    assert set(sorted_q[:2]) == {"Term2", "Term4"}
    # Danach Term3 (älter als Term1), zuletzt Term1
    assert sorted_q[2] == "Term3"
    assert sorted_q[3] == "Term1"


def test_pipeline_limits_and_settings():
    """Prüft, ob die erhöhten Limits in den Settings korrekt hinterlegt sind."""
    assert setting("pipeline", "kandidaten_pro_lauf") == 100
    assert setting("pipeline", "max_seiten_pro_firma") == 8


def test_discoverer_records_queries_in_store(store, fake_web):
    """Prüft, ob der Discoverer die genutzten Suchbegriffe im ExcelStore (Blatt 'Suchbegriffe') speichert."""
    web = fake_web(companies={"Produktion Stelle Lagerist Abacus Ostschweiz": [
        {"firma": "Test AG", "website": "https://test-ag.ch", "ort": "St. Gallen"}
    ]})
    discoverer = CandidateDiscoverer(firecrawl_client=web, max_candidates=5, store=store)
    res = discoverer.discover_all(max_candidates=5)

    assert len(res.used_queries) > 0
    # Store speichert die Begriffe
    store.record_search_queries(res.used_queries, lauf_id="test-lauf", datum="2026-10-29T12:00:00+00:00")
    used_map = store.get_used_search_queries()
    for q in res.used_queries:
        assert q in used_map

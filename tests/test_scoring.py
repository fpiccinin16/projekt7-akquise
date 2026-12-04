from p7_akquise.models import CriterionResult, Evidence
from p7_akquise.steps.scoring import ScoringEngine

URL = "https://firma.ch/ueber-uns"


def crit(name, wert=None, ok=True, beleg=True):
    belege = [Evidence(zitat="Beleg im Text", url=URL)] if beleg else []
    return CriterionResult(kriterium=name, erfuellt=ok, wert=wert, belege=belege)


def full_set(region="Ostschweiz", branche="Produktion", abacus=True):
    s = [
        crit("branche_warenfluss", branche),
        crit("eigenes_lager"),
        crit("groesse_10_250", "ca. 45 MA"),
        crit("region", region),
        crit("lager_logistik_stelle"),
        crit("digitalisierung_signal"),
        crit("wachstum_signal"),
        crit("ansprechperson_zielrolle"),
        crit("direkter_kontaktweg"),
    ]
    if abacus:
        s.append(crit("abacus_im_einsatz", "Stelleninserat"))
    return s


def test_model_sums_to_100():
    res = ScoringEngine().score_lead(full_set())
    assert res.score == 100
    assert res.klasse == "A"


def test_branche_staged_points():
    eng = ScoringEngine()
    assert eng.score_lead(full_set(branche="Handel")).teilscores["branche_warenfluss"] == 15
    assert eng.score_lead(full_set(branche="Gewerbe")).teilscores["branche_warenfluss"] == 8
    assert eng.score_lead(full_set(branche="andere")).teilscores["branche_warenfluss"] == 0


def test_region_staged_points():
    eng = ScoringEngine()
    assert eng.score_lead(full_set("Deutschschweiz")).teilscores["region"] == 3
    assert eng.score_lead(full_set("Ostschweiz (SG)")).teilscores["region"] == 5
    assert eng.score_lead(full_set("andere")).teilscores["region"] == 0


def test_abacus_required_for_class_a():
    res = ScoringEngine().score_lead(full_set(abacus=False))
    assert res.score == 75
    assert res.klasse == "B"
    assert res.pflicht_fehlt == ["abacus_im_einsatz"]
    assert "Klasse A erst mit Beleg für: Abacus im Einsatz" in res.begruendung


def test_abapoint_deduction():
    res = ScoringEngine().score_lead(full_set() + [crit("abapoint_im_einsatz")])
    assert res.teilscores["abapoint_im_einsatz"] == -10
    assert res.score == 90 and res.klasse == "A"
    assert "Abzug: AbaPoint" in res.begruendung


def test_no_evidence_no_points():
    res = ScoringEngine().score_lead([crit("abacus_im_einsatz", "Inserat", beleg=False)])
    assert res.score == 0
    assert res.teilscores["abacus_im_einsatz"] == 0


def test_ko_criteria_force_zero():
    res = ScoringEngine().score_lead(full_set() + [crit("wettbewerber")])
    assert res.score == 0 and res.klasse == "C" and res.is_ko
    assert "Abacus-Partner" in res.begruendung
    res2 = ScoringEngine().score_lead(full_set() + [crit("anderes_erp", "SAP")])
    assert res2.score == 0 and res2.is_ko and "anderes ERP" in res2.begruendung


def test_thresholds():
    eng = ScoringEngine()
    assert eng.determine_class(70) == "A"
    assert eng.determine_class(69) == "B"
    assert eng.determine_class(50) == "B"
    assert eng.determine_class(49) == "C"


def test_class_for_teilscores_applies_pflicht():
    eng = ScoringEngine()
    assert eng.class_for_teilscores({"branche_warenfluss": 15, "eigenes_lager": 15, "lager_logistik_stelle": 10,
                                     "digitalisierung_signal": 10, "groesse_10_250": 5, "region": 5,
                                     "wachstum_signal": 5, "ansprechperson_zielrolle": 5}) == (70, "B")
    assert eng.class_for_teilscores({"abacus_im_einsatz": 25, "branche_warenfluss": 15, "eigenes_lager": 15,
                                     "lager_logistik_stelle": 10, "digitalisierung_signal": 10}) == (75, "A")


def test_begruendung_uses_labels():
    res = ScoringEngine().score_lead(full_set())
    assert "Branche mit Warenfluss" in res.begruendung
    assert "MobiScan-Zielprofil" in res.begruendung

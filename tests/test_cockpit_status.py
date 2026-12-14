"""Cockpit: Status-Auswahl, Entscheid zurücksetzen, fällige Leads (aus SYMA übernommen)."""

from datetime import date, timedelta

from fastapi.testclient import TestClient

from p7_akquise.dashboard.api import create_app
from p7_akquise.models import Lead, RejectedLead


def client(store):
    return TestClient(create_app(store=store))


def test_status_freigeben_erzeugt_mail_entwurf(store):
    store.upsert_lead(Lead(domain="a.ch", firma="Alpha AG", status="zur Prüfung", klasse="A", score=80, segment="A"))
    c = client(store)
    lid = store.get_lead_by_domain("a.ch").lead_id
    r = c.post(f"/api/leads/{lid}/status", json={"status": "freigegeben", "kommentar": "passt"})
    assert r.status_code == 200
    lead = store.get_lead_by_domain("a.ch")
    assert lead.status == "freigegeben" and lead.freigabe == "ja"
    assert "MobiScan" in (lead.mail_entwurf or "")
    assert "zur Prüfung → freigegeben" in lead.kommentar_berater


def test_status_verwerfen_braucht_grund_und_landet_in_verworfen(store):
    store.upsert_lead(Lead(domain="b.ch", firma="Beta AG", status="zur Prüfung", klasse="A", score=75))
    c = client(store)
    lid = store.get_lead_by_domain("b.ch").lead_id
    assert c.post(f"/api/leads/{lid}/status", json={"status": "verworfen"}).status_code == 422
    r = c.post(f"/api/leads/{lid}/status", json={"status": "verworfen", "grund": "kein Abacus"})
    assert r.status_code == 200
    assert store.get_lead_by_domain("b.ch").verwerfungsgrund == "kein Abacus"
    assert any(x.domain == "b.ch" for x in store.get_rejected_leads())


def test_b_lead_freigeben_braucht_begruendung(store):
    store.upsert_lead(Lead(domain="c.ch", firma="Gamma AG", status="beobachten", klasse="B", score=60))
    c = client(store)
    lid = store.get_lead_by_domain("c.ch").lead_id
    assert c.post(f"/api/leads/{lid}/status", json={"status": "freigegeben"}).status_code == 422
    assert c.post(f"/api/leads/{lid}/status", json={"status": "freigegeben", "kommentar": "Abacus bestätigt"}).status_code == 200
    assert store.get_lead_by_domain("c.ch").manuelle_freigabe is True


def test_beobachten_setzt_wiedervorlage_in_3_monaten(store):
    store.upsert_lead(Lead(domain="d.ch", firma="Delta AG", status="zur Prüfung", klasse="A", score=72))
    c = client(store)
    lid = store.get_lead_by_domain("d.ch").lead_id
    c.post(f"/api/leads/{lid}/status", json={"status": "beobachten"})
    wv = store.get_lead_by_domain("d.ch").wiedervorlage_am
    assert wv and wv >= (date.today() + timedelta(days=85)).isoformat()


def test_entscheid_zuruecksetzen(store):
    store.upsert_lead(Lead(domain="e.ch", firma="Epsilon AG", status="verworfen", klasse="A", score=80,
                           freigabe="nein", verwerfungsgrund="zu klein"))
    store.add_rejected_lead(RejectedLead(domain="e.ch", firma="Epsilon AG", grund="zu klein"))
    c = client(store)
    lid = store.get_lead_by_domain("e.ch").lead_id
    r = c.post(f"/api/leads/{lid}/zuruecksetzen", json={"begruendung": "doch passend"})
    assert r.status_code == 200
    lead = store.get_lead_by_domain("e.ch")
    assert lead.status == "zur Prüfung" and not lead.freigabe and not lead.verwerfungsgrund
    assert not any(x.domain == "e.ch" for x in store.get_rejected_leads())
    assert c.post(f"/api/leads/{lid}/zuruecksetzen", json={}).status_code == 409


def test_faellige_wiedervorlage_im_filter_und_kpi(store):
    gestern = (date.today() - timedelta(days=1)).isoformat()
    store.upsert_lead(Lead(domain="f.ch", firma="Fällig AG", status="beobachten", klasse="B", score=55, wiedervorlage_am=gestern))
    store.upsert_lead(Lead(domain="g.ch", firma="Später AG", status="beobachten", klasse="B", score=55, wiedervorlage_am="2099-01-01"))
    c = client(store)
    assert [l["domain"] for l in c.get("/api/leads", params={"faellig": "true"}).json()] == ["f.ch"]
    assert c.get("/api/kpis").json()["faellige_nachfass"] == 1


def test_linkedin_hinweise_im_detail(store):
    store.upsert_lead(Lead(domain="h.ch", firma="Hotel AG", status="zur Prüfung", klasse="A", score=80,
                           linkedin_hinweise="Hans Muster | Geschäftsführer | https://ch.linkedin.com/in/hans"))
    d = client(store).get("/api/leads/h.ch").json()
    assert d["linkedin_hinweise"].startswith("Hans Muster")

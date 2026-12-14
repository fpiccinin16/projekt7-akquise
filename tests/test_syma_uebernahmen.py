"""Tests für die aus SYMA übernommenen Verbesserungen (Dez 2026)."""

from types import SimpleNamespace

import pytest

from p7_akquise.clients.budget import BudgetErschoepft, ist_budgetfehler
from p7_akquise.clients.llm import LLMClient
from p7_akquise.models import Lead
from p7_akquise.steps.dedupe import filter_candidates
from p7_akquise.steps.discover import DiscoveredCandidate
from p7_akquise.steps.importer import import_address_list
from p7_akquise.steps.namen import domain_passt, firmen_kern, name_schluessel
from p7_akquise.steps.research import CompanyResearcher, verify_evidence


def test_default_model_is_sonnet_5_5(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_MODEL", raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    assert LLMClient(provider="anthropic").model == "claude-sonnet-5-5"


def test_tool_use_response_is_parsed():
    block = SimpleNamespace(type="tool_use", name=LLMClient.JSON_TOOL_NAME, input={"firma": "A", "kriterien": []})
    resp = SimpleNamespace(stop_reason="tool_use", content=[block])
    assert LLMClient._parse_anthropic_response(resp) == {"firma": "A", "kriterien": []}
    with pytest.raises(ValueError):
        LLMClient._parse_anthropic_response(SimpleNamespace(stop_reason="max_tokens", content=[]))


def test_budget_detection():
    assert ist_budgetfehler("Error code: 400 - You have reached your specified API usage limits")
    assert ist_budgetfehler("Your credit balance is too low")
    assert not ist_budgetfehler("429 rate limit")
    assert issubclass(BudgetErschoepft, BaseException) and not issubclass(BudgetErschoepft, Exception)


def test_mailto_and_tel_evidence():
    text = "Kontakt [Mail](mailto:hans.muster@firma.ch) Tel. +41 71 222 33 44"
    assert verify_evidence("mailto:hans.muster@firma.ch", text)
    assert verify_evidence("tel:0712223344", text)
    assert not verify_evidence("mailto:andere@firma.ch", text)


def test_name_helpers():
    assert firmen_kern("Muster Metallbau AG") == "muster metallbau"
    assert name_schluessel("Muster-Metallbau GmbH") == "mustermetallbau"
    assert domain_passt("Muster Metallbau AG", "muster-metallbau.ch")
    assert not domain_passt("Muster Metallbau AG", "moneyhouse.ch")


def test_dedupe_recognises_same_company_name(store):
    store.upsert_lead(Lead(domain="muster-metallbau.ch", firma="Muster Metallbau AG", status="zur Prüfung", klasse="A"))
    res = filter_candidates([DiscoveredCandidate(firma="Muster Metallbau GmbH", domain="mustermetall.ch")], store)
    assert res.candidates_to_research == [] and "Gleicher Firmenname" in res.dropped_existing[0][1]


def test_import_kaufsignal_and_website_correction(store):
    store.upsert_lead(Lead(domain="moneyhouse.ch", firma="Muster Metallbau AG", website="https://www.moneyhouse.ch/x",
                           status="verworfen", klasse="C"))
    csv = "Firma;Website;Kaufsignal\nMuster Metallbau AG;www.muster-metallbau.ch;neues Lager 2027\nNeu Handel AG;neu-handel.ch;sucht Lagerist\n"
    res = import_address_list(csv.encode("utf-8"), "liste.csv", store)
    assert res.website_korrigiert == 1 and res.neu == 1
    alt = store.get_lead_by_domain("moneyhouse.ch")
    assert alt.website == "https://www.muster-metallbau.ch" or "muster-metallbau.ch" in alt.website
    assert alt.status == "zu bewerten" and "Website korrigiert" in alt.historie
    assert store.get_lead_by_domain("neu-handel.ch").kaufsignal == "sucht Lagerist"


def test_linkedin_hints_from_search_titles(fake_web):
    web = fake_web(search_results={"muster metallbau": [
        {"url": "https://ch.linkedin.com/in/hans-muster-123?trk=x", "title": "Hans Muster – Geschäftsführer – Muster Metallbau AG | LinkedIn"},
        {"url": "https://ch.linkedin.com/in/fremd", "title": "Eva Fremd – CEO – Andere AG | LinkedIn"},
        {"url": "https://www.muster-metallbau.ch", "title": "Muster Metallbau AG"},
    ]})
    r = CompanyResearcher(firecrawl_client=web, llm_client=object())
    hinweise = r.linkedin_hinweise("Muster Metallbau AG")
    assert hinweise == [{"name": "Hans Muster", "rolle": "Geschäftsführer", "url": "https://ch.linkedin.com/in/hans-muster-123"}]

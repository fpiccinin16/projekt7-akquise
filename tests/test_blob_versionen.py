"""Verlorene Updates im Blob-Speicher verhindern.

Nachgestellt wird der Fehler vom 14.12.2026: Die Blob-Liste zeigt den eigenen, eben
hochgeladenen Stand noch nicht (bzw. uploaded_at ist sekundengenau gleich), und die
nächste Speicherung lädt eine ältere Version über die Arbeitskopie.
"""

from __future__ import annotations

import sys
import types
from datetime import datetime, timezone
from pathlib import Path

import pytest

from p7_akquise.models import AenderungEntry, Lead


class _Blob:
    def __init__(self, pathname: str, data: bytes, uploaded_at: datetime) -> None:
        self.pathname = pathname
        self.url = f"https://blob.test/{pathname}"
        self.size = len(data)
        self.uploaded_at = uploaded_at
        self.data = data


class _FakeBlobStore:
    """Simuliert Vercel Blob mit verzögerter Liste und sekundengenauem uploaded_at."""

    def __init__(self) -> None:
        self.blobs: list[_Blob] = []
        self.listing_delay = 0  # so viele der neuesten Uploads fehlen in der Liste
        self.counter = 0
        self.fixed_time = datetime(2026, 12, 14, 8, 6, 28, tzinfo=timezone.utc)

    # API wie vercel.blob.sync
    def put_blob(self, pathname, data, access=None, content_type=None, add_random_suffix=False):
        self.counter += 1
        stem = pathname[:-5] if pathname.endswith(".xlsx") else pathname
        # Vercel hängt den Zufallsteil vor der Endung an; Zufall hier absichtlich alphabetisch "rückwärts"
        suffix = f"{'zyxwvutsrq'[self.counter % 10]}{self.counter:04d}x"
        name = f"{stem}-{suffix}.xlsx" if add_random_suffix else pathname
        blob = _Blob(name, bytes(data), self.fixed_time)
        self.blobs.append(blob)
        return blob

    def query_blobs(self, prefix=""):
        sichtbar = self.blobs[: len(self.blobs) - self.listing_delay] if self.listing_delay else list(self.blobs)
        return [b for b in sichtbar if b.pathname.startswith(prefix)]

    def get_blob(self, url, access=None):
        for b in self.blobs:
            if b.url == url:
                return types.SimpleNamespace(body=b.data)
        raise KeyError(url)

    def delete_blob(self, urls):
        self.blobs = [b for b in self.blobs if b.url not in set(urls)]


@pytest.fixture
def fake_blob(monkeypatch, tmp_path):
    store = _FakeBlobStore()
    vercel_mod = types.ModuleType("vercel")
    blob_mod = types.ModuleType("vercel.blob")
    blob_mod.sync = store
    vercel_mod.blob = blob_mod
    monkeypatch.setitem(sys.modules, "vercel", vercel_mod)
    monkeypatch.setitem(sys.modules, "vercel.blob", blob_mod)
    monkeypatch.setenv("BLOB_READ_WRITE_TOKEN", "test")
    monkeypatch.delenv("STORAGE_BACKEND", raising=False)
    monkeypatch.setenv("TEMP", str(tmp_path))

    from p7_akquise.storage import blob_sync
    monkeypatch.setattr(blob_sync, "_CURRENT_BLOB_URL", None)
    monkeypatch.setattr(blob_sync, "_CURRENT_KEY", None)
    yield store
    for f in list(_ARBEITSKOPIEN):
        f.unlink(missing_ok=True)


def _store(tmp_path, monkeypatch):
    from p7_akquise.storage import excel_store as es
    # Eindeutiger Dateiname: die Arbeitskopie liegt im Blob-Betrieb im Temp-Ordner des Systems
    st = es.ExcelStore(tmp_path / f"MobiScan_Leads_{tmp_path.name}.xlsx")
    monkeypatch.setattr(sys.modules[__name__], "_ARBEITSKOPIEN", _ARBEITSKOPIEN | {st.file_path})
    return st


_ARBEITSKOPIEN: set[Path] = set()


def _lead(domain: str) -> Lead:
    return Lead(firma=domain.split(".")[0].title() + " AG", website=f"https://{domain}", domain=domain)


def _eintrag(lead: Lead, feld: str, neu: str) -> AenderungEntry:
    return AenderungEntry(
        lead_id=lead.lead_id, firma=lead.firma, feld=feld, alt="", neu=neu,
        benutzer="Test", zeitpunkt="2026-12-14T08:06:28+00:00", grund="Test",
    )


def test_version_key_liest_zeitmarke_aus_dem_namen():
    from p7_akquise.storage import blob_sync
    alt = _Blob("leads/MobiScan_Leads-abc123.xlsx", b"PK", datetime(2026, 12, 14, 8, 0, 0, tzinfo=timezone.utc))
    neu = _Blob("leads/MobiScan_Leads-1797235588000000001-QwErTy.xlsx", b"PK", datetime(2026, 1, 1, tzinfo=timezone.utc))
    assert blob_sync.version_key(neu) == pytest.approx(1797235588.000000001)
    assert blob_sync.version_key(alt) == alt.uploaded_at.timestamp()


def test_gleiche_sekunde_wird_ueber_zeitmarke_sortiert(fake_blob, tmp_path, monkeypatch):
    store = _store(tmp_path, monkeypatch)
    a, b, c = _lead("samaplast.ch"), _lead("vibraplast.ch"), _lead("eberle-ag.ch")
    store.upsert_leads([a, b, c])
    for i in range(5):
        store.add_change_entries([_eintrag(a, "status", f"x{i}")])
    # Fremde Instanz: frischer Prozesszustand, muss die wirklich neueste Version holen
    from p7_akquise.storage import blob_sync
    monkeypatch.setattr(blob_sync, "_CURRENT_BLOB_URL", None)
    monkeypatch.setattr(blob_sync, "_CURRENT_KEY", None)
    store.file_path.unlink()
    frisch = _store(tmp_path, monkeypatch)
    assert len(frisch.get_change_entries(a.lead_id)) == 5


def test_verzoegerte_liste_ueberschreibt_eigenen_stand_nicht(fake_blob, tmp_path, monkeypatch):
    store = _store(tmp_path, monkeypatch)
    lead = _lead("samaplast.ch")
    store.upsert_leads([lead, _lead("vibraplast.ch"), _lead("eberle-ag.ch")])

    fake_blob.listing_delay = 1  # der jeweils letzte Upload ist noch nicht gelistet
    store.add_change_entries([_eintrag(lead, "score", "80")])
    lead.score = 80
    lead.status = "zur Prüfung"
    lead._force_manual_update = True
    store.upsert_lead(lead)
    store.add_change_entries([_eintrag(lead, "klasse", "A")])

    fake_blob.listing_delay = 0
    geladen = store.get_lead_by_domain("samaplast.ch")
    assert geladen.score == 80
    assert geladen.status == "zur Prüfung"
    felder = {e.feld for e in store.get_change_entries(lead.lead_id)}
    assert {"score", "klasse"} <= felder


def test_lead_und_protokoll_in_einem_speichervorgang(fake_blob, tmp_path, monkeypatch):
    store = _store(tmp_path, monkeypatch)
    lead = _lead("samaplast.ch")
    store.upsert_leads([lead, _lead("vibraplast.ch"), _lead("eberle-ag.ch")])
    vorher = fake_blob.counter

    lead.score = 80
    lead._force_manual_update = True
    store.upsert_lead(lead, change_entries=[_eintrag(lead, "score", "80")])

    assert fake_blob.counter == vorher + 1  # genau ein Upload
    assert store.get_lead_by_domain("samaplast.ch").score == 80
    assert [e.feld for e in store.get_change_entries(lead.lead_id)] == ["score"]


def test_upload_name_enthaelt_monotone_zeitmarke(fake_blob, tmp_path, monkeypatch):
    from p7_akquise.storage import blob_sync
    monkeypatch.setattr(blob_sync.time, "time_ns", lambda: 1_000_000_000_000_000_000)
    datei = tmp_path / "x.xlsx"
    datei.write_bytes(b"PK" + b"0" * 200)
    blob_sync.upload(datei)
    blob_sync.upload(datei)  # gleiche Uhrzeit -> trotzdem streng steigend
    keys = [blob_sync.version_key(b) for b in fake_blob.blobs]
    assert keys[1] > keys[0]
    assert Path(fake_blob.blobs[0].pathname).name.startswith("MobiScan_Leads-1000000000000000000-")

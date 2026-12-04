"""Schritt C3: Suche nach neuen Zielfirmen für MobiScan (Abacus-KMU mit Warenfluss) per KI-Websuche.

Grundsätze:
- Suchbegriffe pro Segment aus config/segmente.yaml (A: Produktion, B: Handel, C: weitere Branche).
- Abacus-Signalsuchen (Stelleninserate, Success Stories) kommen vor Branche × Kanton.
- Claude liest die Suchergebnisse und nennt konkrete Firmen mit offizieller Website,
  keine Verzeichnisse, Jobportale oder Medien.
- Normalisierung aller Domains, Dubletten-Ausschluss und striktes Limit pro Lauf.
"""

from __future__ import annotations

import logging
from typing import Any

from pydantic import BaseModel, Field

from p7_akquise.clients.firecrawl_client import BLOCKED_DOMAINS
from p7_akquise.config import segmente
from p7_akquise.models import KANAL_WEB, LeadSegment, normalize_domain

logger = logging.getLogger("p7_akquise.discover")


class DiscoveredCandidate(BaseModel):
    """Kandidat vor der Detailrecherche (aus Websuche oder Adressliste)."""
    firma: str
    domain: str
    website: str | None = None
    ort: str | None = None
    segment: LeadSegment = "C"
    kaufsignal: str | None = None
    quelle_suche: str | None = None
    quelle_kanal: str = KANAL_WEB


class DiscoveryResult(BaseModel):
    """Ergebnis der Kandidatensuche."""
    candidates: list[DiscoveredCandidate] = Field(default_factory=list)
    total_found_raw: int = 0
    unique_candidates: int = 0
    duplicates_dropped: int = 0
    credits_used: float = 0.0
    stats_by_segment: dict[str, int] = Field(default_factory=dict)
    used_queries: list[str] = Field(default_factory=list)


def is_blocked(domain: str) -> bool:
    return not domain or domain in BLOCKED_DOMAINS or any(domain.endswith("." + b) for b in BLOCKED_DOMAINS)


KANTONE_NAMEN = {
    "SG": "St. Gallen",
    "TG": "Thurgau",
    "AR": "Appenzell Ausserrhoden",
    "AI": "Appenzell Innerrhoden",
    "GR": "Graubünden",
    "GL": "Glarus",
    "SH": "Schaffhausen",
    "ZH": "Zürich",
}


def build_search_queries_for_segment(segment: str, config: dict[str, Any] | None = None) -> list[str]:
    """Erzeugt systematisch Suchbegriffe als Kombination Branche × Kanton sowie Signal-Suchen."""
    data = config if config is not None else segmente()
    seg_conf = (data.get("segmente") or {}).get(segment) or {}
    branchen = seg_conf.get("branchen") or []
    kantone = data.get("kantone_suche") or ["SG", "TG", "AR", "AI", "GR", "GL", "SH", "ZH"]

    queries: list[str] = []
    # 1. Fixe Suchbegriffe aus segmente.yaml zuerst (MobiScan: Abacus-Signale haben Vorrang)
    for q in seg_conf.get("suchbegriffe") or []:
        if q not in queries:
            queries.append(q)

    # 2. Systematische Kombination Branche × Kanton
    for b in branchen:
        for k in kantone:
            k_name = KANTONE_NAMEN.get(k, k)
            q = f"{b} KMU {k_name}"
            if q not in queries:
                queries.append(q)

    # 3. Signal-Suchen ergänzen (z. B. bei Segment A)
    if segment == "A":
        for s in data.get("signal_suchen") or []:
            if s not in queries:
                queries.append(s)

    return queries


def sort_queries_by_rotation(queries: list[str], used_history: dict[str, str]) -> list[str]:
    """Sortiert Suchbegriffe so, dass noch nie oder am längsten nicht verwendete zuerst kommen."""
    def _key(q: str) -> tuple[int, str]:
        q_norm = q.strip()
        if q_norm not in used_history:
            return (0, "")  # Noch nie verwendet kommt zuerst
        return (1, used_history[q_norm])  # Älteste Zeitstempel zuerst

    return sorted(queries, key=_key)


def load_segmente_config() -> dict[str, Any]:
    data = segmente()
    return data.get("segmente", {}) if isinstance(data, dict) else {}


class CandidateDiscoverer:
    """Findet neue Zielfirmen über die Websuche."""

    def __init__(self, firecrawl_client: Any = None, max_candidates: int = 100, store: Any = None) -> None:
        if firecrawl_client is None:
            from p7_akquise.clients.claude_web_client import get_default_web_client
            firecrawl_client = get_default_web_client()
        self.client = firecrawl_client
        self.max_candidates = max_candidates
        self.store = store
        self.executed_queries: list[str] = []

    def _from_query(self, query: str, segment: str, limit: int) -> list[DiscoveredCandidate]:
        out: list[DiscoveredCandidate] = []
        if hasattr(self.client, "find_companies"):
            items = self.client.find_companies(query, max_items=limit)
            for i in items:
                firma = str(i.get("firma") or "").strip()
                website = str(i.get("website") or "").strip()
                if len(firma) < 2 or not website.startswith("http"):
                    continue
                domain = normalize_domain(website)
                if is_blocked(domain):
                    continue
                out.append(DiscoveredCandidate(
                    firma=firma, domain=domain, website=website, ort=i.get("ort") or None,
                    segment=segment, kaufsignal=None, quelle_suche=f"Websuche: {query}",
                ))
        else:
            # Fallback (z. B. Firecrawl): Suchtreffer direkt als Firmen-Websites verwenden
            for item in self.client.search(query, limit=limit):
                url = item.get("url", "")
                domain = normalize_domain(url)
                if is_blocked(domain):
                    continue
                title = str(item.get("title") or "")
                firma = title.split("|")[0].split(" - ")[0].strip() or domain.split(".")[0].capitalize()
                out.append(DiscoveredCandidate(
                    firma=firma, domain=domain, website=url, segment=segment, quelle_suche=f"Websuche: {query}",
                ))
        return out

    def get_queries_for_segment(self, segment: str) -> list[str]:
        all_queries = build_search_queries_for_segment(segment)
        if self.store and hasattr(self.store, "get_used_search_queries"):
            history = self.store.get_used_search_queries()
            return sort_queries_by_rotation(all_queries, history)
        return all_queries

    def discover_segment(self, segment: str, limit: int) -> list[DiscoveredCandidate]:
        queries = self.get_queries_for_segment(segment)
        candidates: list[DiscoveredCandidate] = []
        for q in queries:
            if len(candidates) >= limit:
                break
            logger.info("Segment %s – Suche: '%s'", segment, q)
            self.executed_queries.append(q)
            candidates.extend(self._from_query(q, segment, limit=20))
        return candidates

    def segment_limits(self, limit: int) -> dict[str, int]:
        """Teilt das Kandidatenlimit nach `anteil_websuche` je Segment auf (Standard 50/35/15)."""
        seg_conf = load_segmente_config()
        defaults = {"A": 0.5, "B": 0.35, "C": 0.15}
        anteile = {
            k: float((seg_conf.get(k) or {}).get("anteil_websuche", defaults[k]))
            for k in ("A", "B", "C")
            if (seg_conf.get(k) or {}).get("branchen") or (seg_conf.get(k) or {}).get("suchbegriffe") or k in ("A", "B")
        }
        total = sum(anteile.values()) or 1.0
        limits: dict[str, int] = {}
        rest = limit
        keys = list(anteile)
        for i, k in enumerate(keys):
            if i == len(keys) - 1:
                limits[k] = max(0, rest)
            else:
                limits[k] = max(1, int(round(limit * anteile[k] / total)))
                rest -= limits[k]
        return limits

    def discover_all(self, max_candidates: int | None = None) -> DiscoveryResult:
        """Sucht in den Segmenten (Standard 50 % Produktion, 35 % Handel, 15 % weitere) und dedupliziert."""
        limit = max_candidates if max_candidates is not None else self.max_candidates
        if limit <= 0:
            return DiscoveryResult()

        self.executed_queries = []
        all_raw: list[DiscoveredCandidate] = []
        for seg, seg_limit in self.segment_limits(limit).items():
            if seg_limit > 0:
                all_raw += self.discover_segment(seg, seg_limit)
        seen: set[str] = set()
        unique: list[DiscoveredCandidate] = []
        stats: dict[str, int] = {"A": 0, "B": 0, "C": 0}
        for cand in all_raw:
            if cand.domain in seen:
                continue
            seen.add(cand.domain)
            unique.append(cand)
            stats[cand.segment] = stats.get(cand.segment, 0) + 1
            if len(unique) >= limit:
                break

        return DiscoveryResult(
            candidates=unique,
            total_found_raw=len(all_raw),
            unique_candidates=len(unique),
            duplicates_dropped=len(all_raw) - len(unique),
            credits_used=getattr(self.client, "credits_used", 0.0),
            stats_by_segment=stats,
            used_queries=list(self.executed_queries),
        )

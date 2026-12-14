"""Abstraktes Interface LeadStore für Speicher-Backends (Excel, später CRM)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from p7_akquise.models import AenderungEntry, ExclusionEntry, Lead, ProtocolEntry, RejectedLead


class LeadStore(ABC):
    """Abstrakte Basisklasse für alle Lead-Speicher."""

    @abstractmethod
    def init_store(self) -> None:
        """Initialisiert den Speicher (Tabellen, Blätter, Schemata falls nicht vorhanden)."""
        pass

    @abstractmethod
    def upsert_lead(self, lead: Lead, change_entries: list[AenderungEntry] | None = None) -> None:
        """Fügt einen Lead ein oder aktualisiert ihn anhand der normalisierten Domain."""
        pass

    @abstractmethod
    def upsert_leads(self, leads: list[Lead], change_entries: list[AenderungEntry] | None = None) -> int:
        """Fügt mehrere Leads ein oder aktualisiert sie. Gibt die Anzahl verarbeiteter Leads zurück."""
        pass

    @abstractmethod
    def get_lead_by_domain(self, domain: str) -> Lead | None:
        """Gibt den Lead zur Domain zurück, oder None wenn nicht vorhanden."""
        pass

    @abstractmethod
    def get_all_leads(self, filters: dict[str, Any] | None = None) -> list[Lead]:
        """Gibt alle Leads zurück, optional gefiltert nach Status, Klasse etc."""
        pass

    @abstractmethod
    def get_exclusion_list(self) -> list[ExclusionEntry]:
        """Liest die vollständige Ausschlussliste ein."""
        pass

    @abstractmethod
    def is_excluded(self, domain: str) -> bool:
        """Prüft, ob eine Domain auf der Ausschlussliste steht."""
        pass

    @abstractmethod
    def add_exclusion(self, entry: ExclusionEntry) -> None:
        """Fügt einen Eintrag zur Ausschlussliste hinzu."""
        pass

    @abstractmethod
    def add_protocol_entry(self, entry: ProtocolEntry) -> None:
        """Schreibt einen Lauf-Protokolleintrag."""
        pass

    @abstractmethod
    def get_protocol_entries(self) -> list[ProtocolEntry]:
        """Liest alle Lauf-Protokolleinträge ein."""
        pass

    def record_search_queries(self, queries: list[str], lauf_id: str, datum: str | None = None) -> None:
        """Speichert verwendete Suchbegriffe mit Datum für die Rotation."""
        pass

    def get_used_search_queries(self) -> dict[str, str]:
        """Gibt {suchbegriff: letztes_datum_iso} zurück."""
        return {}

    @abstractmethod
    def add_rejected_lead(self, rejected: RejectedLead) -> None:
        """Fügt einen verworfenen Lead zur Liste hinzu."""
        pass

    @abstractmethod
    def add_change_entry(self, entry: AenderungEntry) -> None:
        """Fügt einen Eintrag ins Änderungsprotokoll ein."""
        pass

    def add_change_entries(self, entries: list[AenderungEntry]) -> None:
        """Fügt mehrere Einträge ins Änderungsprotokoll ein."""
        for entry in entries:
            self.add_change_entry(entry)

    @abstractmethod
    def get_change_entries(self, lead_id: str | None = None) -> list[AenderungEntry]:
        """Liest Einträge aus dem Änderungsprotokoll ein, optional gefiltert nach lead_id."""
        pass

    @abstractmethod
    def get_rejected_leads(self) -> list[RejectedLead]:
        """Liest alle verworfenen Leads ein."""
        pass

    @abstractmethod
    def update_feedback(
        self,
        domain: str,
        freigabe: str,
        verwerfungsgrund: str | None = None,
        kommentar_berater: str | None = None,
    ) -> Lead | None:
        """Aktualisiert das Berater-Feedback für einen Lead."""
        pass

    def remove_lead(self, lead_id: str) -> bool:
        """Entfernt einen Lead ohne Verwerfungs-Eintrag (optional je Backend)."""
        raise NotImplementedError

    @abstractmethod
    def clear_lead_fields(self, domain: str, fields: set[str]) -> None:
        """Leert die genannten Felder eines Leads (z. B. Freigabe und Verwerfungsgrund beim Zurücksetzen)."""
        return None

    def remove_rejected_lead(self, domain: str) -> bool:
        """Entfernt die Domain aus der Verworfen-Liste (z. B. wenn ein Verwerfen zurückgenommen wird)."""
        return False

    def delete_lead(self, domain_or_id: str) -> bool:
        """Löscht einen Lead aus dem aktiven Bestand und trägt ihn als verworfen ein."""
        pass

    def delete_leads(self, domain_or_ids: list[str], grund: str = "Manuell gelöscht (irrelevant)") -> int:
        """Löscht mehrere Leads aus dem aktiven Bestand und trägt sie als verworfen ein."""
        count = 0
        for item in domain_or_ids:
            if self.delete_lead(item):
                count += 1
        return count

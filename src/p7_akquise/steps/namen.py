"""Namensabgleich für Firmen (aus SYMA übernommen und vereinfacht).

- `firmen_kern`: Firmenname ohne Rechtsform und Sonderzeichen, z. B. «Muster Metallbau AG» -> «muster metallbau».
- `name_schluessel`: kompakte Form für Vergleiche, z. B. «mustermetallbau».
- `domain_passt`: Gehört eine Domain erkennbar zum Firmennamen? (z. B. «muster-metallbau.ch» zu «Muster Metallbau AG»)
"""

from __future__ import annotations

import re

from p7_akquise.models import normalize_domain

_RECHTSFORM = r"\b(ag|gmbh|sa|sàrl|sarl|sagl|kg|co|& co|ltd|inc|genossenschaft|holding|group|gruppe)\b\.?"


def firmen_kern(firma: str | None) -> str:
    n = re.sub(_RECHTSFORM, " ", (firma or "").lower())
    n = re.sub(r"[^a-z0-9äöüéèàç& ]", " ", n)
    return " ".join(n.split())


def name_schluessel(firma: str | None) -> str:
    return re.sub(r"[^a-z0-9äöüéèàç]", "", firmen_kern(firma))


def domain_passt(firma: str | None, domain: str | None) -> bool:
    """True, wenn die Domain erkennbar zum Firmennamen gehört."""
    d = normalize_domain(domain or "")
    if not d or d.startswith("name:") or "." not in d:
        return False
    stamm = re.sub(r"[^a-z0-9]", "", d.split(".")[-2])
    if not stamm:
        return False
    kompakt = name_schluessel(firma)
    woerter = [w for w in re.findall(r"[a-zäöüéèà0-9]+", firmen_kern(firma)) if len(w) >= 4]
    return bool((kompakt and (kompakt in stamm or (len(stamm) >= 4 and stamm in kompakt))) or any(w in stamm for w in woerter))

"""Vereinheitlichter LLM-Client für Gemini und Anthropic Claude mit JSON-Validierung."""

from __future__ import annotations

import json
import os
import re
from typing import Any, TypeVar

from dotenv import load_dotenv
from pydantic import BaseModel

load_dotenv()

T = TypeVar("T", bound=BaseModel)


class LLMClient:
    """Abstrakter/Vereinheitlichter LLM-Client mit strukturierter JSON-Ausgabe."""

    def __init__(self, provider: str = "auto", model: str | None = None) -> None:
        self.gemini_key = os.getenv("GEMINI_API_KEY")
        self.anthropic_key = os.getenv("ANTHROPIC_API_KEY")

        env_provider = os.getenv("LLM_PROVIDER")
        if provider == "auto":
            if env_provider:
                self.provider = env_provider.lower()
            elif self.anthropic_key:
                self.provider = "anthropic"
            elif self.gemini_key:
                self.provider = "gemini"
            else:
                self.provider = "none"
        else:
            self.provider = provider.lower()

        if self.provider == "gemini":
            self.model = model or os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
        elif self.provider == "anthropic":
            self.model = model or os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")
        else:
            self.model = model or "mock"

    def generate_json(self, prompt: str, system_prompt: str | None = None, max_tokens: int = 4096) -> dict[str, Any]:
        """Sendet einen Prompt an das gewählte LLM und parst die strukturierte JSON-Ausgabe."""
        if self.provider == "gemini":
            return self._call_gemini(prompt, system_prompt)
        elif self.provider == "anthropic":
            return self._call_anthropic(prompt, system_prompt, max_tokens=max_tokens)
        else:
            raise ValueError(f"Kein gültiger LLM-Provider konfiguriert (aktuell: {self.provider}).")

    def _call_gemini(self, prompt: str, system_prompt: str | None) -> dict[str, Any]:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=self.gemini_key)
        config = types.GenerateContentConfig(
            response_mime_type="application/json",
            system_instruction=system_prompt,
            temperature=0.1,
        )
        response = client.models.generate_content(
            model=self.model,
            contents=prompt,
            config=config,
        )
        text = response.text or "{}"
        return self._extract_json(text)

    # Werkzeug, über das Claude seine Antwort als JSON-Objekt abgibt. Die API liefert die
    # Werkzeug-Eingabe immer als gültiges JSON; freier Text scheiterte bei langen Antworten an
    # unmaskierten Anführungszeichen in wörtlichen Zitaten («Expecting ',' delimiter»).
    JSON_TOOL_NAME = "antwort_abgeben"
    JSON_TOOL = {
        "name": JSON_TOOL_NAME,
        "description": (
            "Gib deine vollständige Antwort hier als JSON-Objekt ab, genau in der Struktur, "
            "die die Anweisung verlangt (gleiche Schlüssel und Verschachtelung)."
        ),
        "input_schema": {"type": "object", "additionalProperties": True},
    }

    JSON_TOOL_HINT = (
        "\n\nAusgabe: Gib deine vollständige Antwort als JSON-Objekt über das Werkzeug "
        f"«{JSON_TOOL_NAME}» ab (gleiche Struktur wie oben verlangt), nicht als Text."
    )

    def _call_anthropic(self, prompt: str, system_prompt: str | None, max_tokens: int = 4096) -> dict[str, Any]:
        import anthropic

        client = anthropic.Anthropic(api_key=self.anthropic_key)
        messages = [{"role": "user", "content": prompt}]
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": max_tokens,
            "messages": messages,
            # Neuere Modelle (z. B. Sonnet 5.5) erlauben kein erzwungenes Werkzeug (tool_choice "tool"/"any").
            # Darum "auto" plus klare Anweisung; die Antwort wird aus dem Werkzeug oder notfalls aus dem Text gelesen.
            "tools": [self.JSON_TOOL],
            "tool_choice": {"type": "auto"},
            # Kein "temperature": Das Anthropic-SDK ab Version 2 akzeptiert den Parameter nicht mehr.
        }
        kwargs["system"] = (system_prompt or "") + self.JSON_TOOL_HINT

        from p7_akquise.clients.budget import pruefe_budget

        try:
            response = client.messages.create(**kwargs)
        except anthropic.BadRequestError as e:
            pruefe_budget(e)  # Ausgabenlimit/Guthaben erschöpft kommt als 400: Lauf beenden
            # Falls ein Modell Werkzeuge hier gar nicht zulässt: ohne Werkzeug, JSON aus dem Text (mit Reparatur)
            if "tool" not in str(e).lower():
                raise
            kwargs.pop("tools", None)
            kwargs.pop("tool_choice", None)
            kwargs["system"] = system_prompt or ""
            response = client.messages.create(**kwargs)
        return self._parse_anthropic_response(response)

    @classmethod
    def _parse_anthropic_response(cls, response: Any) -> dict[str, Any]:
        """Liest das JSON aus dem Werkzeug-Aufruf; Fallback auf Text (ältere Antworten, Tests)."""
        if getattr(response, "stop_reason", None) == "max_tokens":
            raise ValueError("Antwort abgeschnitten (max_tokens erreicht).")
        text_content = ""
        for block in response.content:
            if getattr(block, "type", None) == "tool_use" and getattr(block, "name", None) == cls.JSON_TOOL_NAME:
                data = block.input
                if isinstance(data, str):
                    return cls._extract_json(data)
                if isinstance(data, dict):
                    return data
            if hasattr(block, "text"):
                text_content += block.text
        return cls._extract_json(text_content)

    @staticmethod
    def _extract_json(text: str) -> dict[str, Any]:
        """Extrahiert ein JSON-Objekt aus Text (auch mit Markdown-Fences), repariert wenn nötig."""
        cleaned = text.strip()
        match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", cleaned)
        if match:
            cleaned = match.group(1).strip()
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        candidates = [cleaned]
        if start != -1 and end != -1 and end > start:
            candidates.append(cleaned[start : end + 1])
        for cand in candidates:
            try:
                return json.loads(cand)
            except Exception:  # noqa: BLE001
                continue
        # Letzter Versuch: typische Modellfehler reparieren (unmaskierte Anführungszeichen,
        # fehlende Kommas, abschliessende Kommas)
        try:
            from json_repair import repair_json

            repaired = repair_json(candidates[-1], return_objects=True)
            if isinstance(repaired, dict) and repaired:
                return repaired
        except Exception:  # noqa: BLE001
            pass
        raise ValueError(f"Konnte kein valides JSON aus LLM-Antwort extrahieren: {text[:200]}")

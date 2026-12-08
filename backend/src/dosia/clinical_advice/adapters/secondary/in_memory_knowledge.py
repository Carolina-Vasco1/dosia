"""Driven adapters 'demo': permiten ejecutar y probar ClinicalAdvice sin Gemini ni pgvector."""
from __future__ import annotations

import json
from pathlib import Path

from dosia.clinical_advice.domain.model import (
    DraftAdvice, DraftWarning, KnowledgeFragment, Severity, normalize)


def load_fragments(path: Path) -> list[KnowledgeFragment]:
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            out.append(KnowledgeFragment(
                id=r["id"], source=r["source"], version=r["version"], content=r["content"],
                ingredients=frozenset(normalize(i) for i in r["ingredients"]),
                severity_hint=Severity[r.get("severity", "CAUTION")], plain_text_hint=r.get("plain_text", "")))
    return out


class InMemoryKnowledgeRetriever:
    def __init__(self, fragments: list[KnowledgeFragment], aliases: dict[str, str]) -> None:
        self._fragments = list(fragments)
        self._aliases = {normalize(k): normalize(v) for k, v in aliases.items()}

    @classmethod
    def from_files(cls, fragments_path: Path, aliases_path: Path) -> "InMemoryKnowledgeRetriever":
        return cls(load_fragments(fragments_path), json.loads(aliases_path.read_text(encoding="utf-8")))

    def vocabulary(self) -> dict[str, str]:
        return dict(self._aliases)

    def retrieve(self, query: str, ingredients: list[str], k: int = 6) -> list[KnowledgeFragment]:
        wanted = {normalize(i) for i in ingredients}
        scored = [(len(f.ingredients & wanted), f) for f in self._fragments]
        # Permite referencias de un fármaco y fragmentos de interacciones entre varios.
        hits = sorted((x for x in scored if x[0] >= 1), key=lambda x: -x[0])
        return [f for _, f in hits[:k]]

    def upsert(self, fragments: list[KnowledgeFragment]) -> int:
        ids = {f.id for f in fragments}
        self._fragments = [f for f in self._fragments if f.id not in ids] + list(fragments)
        return len(fragments)


class DeterministicDraftAdapter:
    """Sustituto determinista del LLM: arma el borrador a partir de los metadatos del fragmento.
    Útil para tests, demos offline y CI. En producción se reemplaza por GeminiDraftAdapter."""

    def draft(self, question: str, fragments: list[KnowledgeFragment],
              active: list[str], mentioned: list[str]) -> DraftAdvice:
        considered = set(active) | set(mentioned)
        warnings = []
        for f in fragments:
            if len(f.ingredients & considered) >= 2 and (not mentioned or f.ingredients & set(mentioned)):
                warnings.append(DraftWarning(tuple(sorted(f.ingredients)), f.severity_hint,
                                             f.plain_text_hint or f.content, (f.id,)))
        return DraftAdvice("", tuple(warnings), 0.9 if fragments else 0.0)

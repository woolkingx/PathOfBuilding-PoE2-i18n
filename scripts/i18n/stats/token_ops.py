"""Pure stats token extraction, batch merging, and token PO building (`i18n.stats.token_ops`)."""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Any

from i18n.codec.po import PoSyntaxError, parse_po_entries, po_quote
from i18n.contracts import PoEntry, err, ok

TOKEN_CLASSES: dict[str, set[str]] = {
    "operator": {
        "add", "adds", "additional", "gain", "gained", "gains", "grant", "granted",
        "grants", "increased", "less", "lose", "loses", "more", "reduced", "recover",
        "regenerate", "take", "takes",
    },
    "damage_type": {"chaos", "cold", "elemental", "fire", "lightning", "physical"},
    "resource": {"armour", "charge", "charges", "energy", "evasion", "glory", "life", "mana", "rage", "shield", "spirit", "ward"},
    "actor": {"allies", "area", "enemy", "enemies", "minion", "minions", "monster", "monsters", "player", "players", "skill", "skills", "you", "your"},
    "mechanic": {"ailment", "attack", "bleeding", "block", "cast", "critical", "curse", "damage", "duration", "freeze", "hit", "hits", "poison", "projectile", "projectiles", "resistance", "speed", "spell"},
    "condition": {"during", "if", "on", "recently", "when", "while", "with", "without"},
    "unit": {"metre", "metres", "second", "seconds"},
    "connector": {"and", "as", "by", "for", "from", "in", "of", "per", "than", "the", "to", "up"},
}


def token_class(word: str) -> str:
    for name, words in TOKEN_CLASSES.items():
        if word in words:
            return name
    return "word"


def phrase_class(phrase: str) -> str:
    classes = {token_class(word) for word in phrase.split()}
    return next(iter(classes)) if len(classes) == 1 else "mixed"


def _po_comment_lines(text: str) -> list[str]:
    return [line for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n") if line]


@dataclass
class TokenTerm:
    phrase: str
    cls: str
    source_kinds: set[str] = field(default_factory=set)
    frequency: int = 0
    votes: int = 0
    learned_zh: Counter[str] = field(default_factory=Counter)
    examples: list[str] = field(default_factory=list)

    def merge(self, source_kind: str, frequency: int = 0, votes: int = 0, zh: str = "", examples: list[str] | None = None) -> None:
        self.source_kinds.add(source_kind)
        self.frequency = max(self.frequency, frequency)
        self.votes = max(self.votes, votes)
        if zh:
            self.learned_zh[zh] += max(votes, 1)
        if examples:
            for ex in examples:
                if ex not in self.examples and len(self.examples) < 5:
                    self.examples.append(ex)

    def msgctxt(self) -> str:
        return f"class={self.cls};source={','.join(sorted(self.source_kinds))};freq={self.frequency};votes={self.votes}"

    def best_zh(self) -> str:
        return self.learned_zh.most_common(1)[0][0] if self.learned_zh else ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "phrase": self.phrase,
            "class": self.cls,
            "source_kinds": sorted(self.source_kinds),
            "frequency": self.frequency,
            "votes": self.votes,
            "learned_zh": self.learned_zh.most_common(5),
            "examples": self.examples,
        }


def _format_terms_po(terms: list[TokenTerm], prefill_learned: bool) -> str:
    lines = [
        "# zh_TW stats token terms.",
        "# Translate msgstr values, then compose review-only stats candidates.",
        "",
    ]
    for term in terms:
        if term.best_zh():
            for cl in _po_comment_lines(term.best_zh()):
                lines.append(f"#. learned: {cl}")
        for example in term.examples[:3]:
            for cl in _po_comment_lines(example):
                lines.append(f"#. example: {cl}")
        lines.append(f"msgctxt {po_quote(term.msgctxt())}")
        lines.append(f"msgid {po_quote(term.phrase)}")
        lines.append(f"msgstr {po_quote(term.best_zh() if prefill_learned else '')}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def extract_terms(payload: dict) -> dict:
    try:
        catalog = json.loads(payload["catalog_json"])
        rules = json.loads(payload["rules_json"]).get("rules", [])
        min_frequency = int(payload.get("min_frequency", 50))
        min_votes = int(payload.get("min_votes", 3))
        include_learned = bool(payload.get("include_learned", True))
        prefill_learned = bool(payload.get("prefill_learned", False))
        batch_size = int(payload.get("batch_size", 300))

        terms: dict[str, TokenTerm] = {}

        def get_term(phrase: str, cls: str | None = None) -> TokenTerm:
            p = " ".join(phrase.lower().split())
            if p not in terms:
                terms[p] = TokenTerm(phrase=p, cls=cls or phrase_class(p))
            return terms[p]

        for item in catalog.get("phrase_counts", []):
            p = " ".join(item.get("phrase", []))
            c = int(item.get("count", 0))
            if p and c >= min_frequency:
                get_term(p).merge("frequent", frequency=c)
        for item in catalog.get("high_frequency_unmapped", []):
            p = " ".join(item.get("phrase", []))
            c = int(item.get("count", 0))
            if p and c >= min_frequency:
                get_term(p).merge("unmapped", frequency=c)
        for rule in rules:
            p = " ".join(rule.get("phrase", []))
            v = int(rule.get("votes", 0))
            if not p or v < min_votes:
                continue
            cls = str(rule.get("class") or phrase_class(p))
            zh = str(rule.get("zh", "")) if include_learned else ""
            get_term(p, cls=cls).merge("learned", votes=v, zh=zh, examples=rule.get("examples", []))

        sorted_terms = sorted(terms.values(), key=lambda t: (-t.frequency, -t.votes, t.cls, t.phrase))
        by_class = Counter(t.cls for t in terms.values())
        by_source = Counter(s for t in terms.values() for s in t.source_kinds)
        batches = []
        if batch_size > 0:
            for idx in range(0, len(sorted_terms), batch_size):
                batches.append({
                    "filename": f"token-terms-{idx // batch_size + 1:03d}.po",
                    "po_text": _format_terms_po(sorted_terms[idx : idx + batch_size], prefill_learned),
                })

        return ok(
            {
                "term_count": len(terms),
                "by_class": dict(by_class.most_common()),
                "po_text": _format_terms_po(sorted_terms, prefill_learned),
                "json_payload": {
                    "term_count": len(terms),
                    "by_class": dict(by_class.most_common()),
                    "by_source": dict(by_source.most_common()),
                    "terms": [t.as_dict() for t in sorted(terms.values(), key=lambda x: x.phrase)],
                },
                "batches": batches,
            }
        )
    except (KeyError, ValueError) as exc:
        return err("INVALID_INPUT", str(exc))


def merge_token_batches(payload: dict) -> dict:
    try:
        base_entries = parse_po_entries(payload["base_po_text"], source_name="<base>")
        batch_texts: list[str] = payload["batch_po_texts"]
        translations: dict[str, str] = {}
        for idx, btext in enumerate(batch_texts):
            for entry in parse_po_entries(btext, source_name=f"<batch:{idx}>"):
                phrase = " ".join(entry.msgid.lower().split())
                if phrase and entry.msgstr and entry.msgstr != entry.msgid:
                    translations[phrase] = entry.msgstr

        merged: list[PoEntry] = []
        updated = 0
        for entry in base_entries:
            phrase = " ".join(entry.msgid.lower().split())
            msgstr = translations.get(phrase, entry.msgstr)
            if msgstr and msgstr != entry.msgstr:
                updated += 1
            merged.append(PoEntry(msgctxt=entry.msgctxt, msgid=entry.msgid, msgstr=msgstr))

        lines = ["# zh_TW stats token terms merged from translated batches.", ""]
        for entry in merged:
            if entry.msgctxt:
                lines.append(f"msgctxt {po_quote(entry.msgctxt)}")
            lines.append(f"msgid {po_quote(entry.msgid)}")
            lines.append(f"msgstr {po_quote(entry.msgstr)}")
            lines.append("")

        return ok(
            {
                "po_text": "\n".join(lines).rstrip() + "\n",
                "report": {
                    "batch_count": len(batch_texts),
                    "translation_count": len(translations),
                    "updated_count": updated,
                },
            }
        )
    except (KeyError, PoSyntaxError) as exc:
        return err("PO_SYNTAX_ERROR", str(exc))


def _norm(phrase: str) -> str:
    return " ".join(phrase.lower().split())


def _ctx(msgctxt: str, key: str) -> str:
    for part in msgctxt.split(";"):
        name, sep, value = part.partition("=")
        if sep and name.strip() == key:
            return value.strip()
    return ""


def _unique_phrase_map(entries: list[PoEntry]) -> dict[str, str]:
    buckets: dict[str, set[str]] = defaultdict(set)
    for e in entries:
        if e.msgstr and e.msgstr != e.msgid:
            buckets[_norm(e.msgid)].add(e.msgstr)
    return {p: next(iter(vs)) for p, vs in buckets.items() if len(vs) == 1}


def build_token_po(payload: dict) -> dict:
    try:
        inv_entries = parse_po_entries(payload["inventory_po_text"], source_name="<inventory>")
        seed_entries = parse_po_entries(payload["seed_po_text"], source_name="<seed>") if payload.get("seed_po_text") else []
        overlay_entries = parse_po_entries(payload["overlay_po_text"], source_name="<overlay>") if payload.get("overlay_po_text") else []

        def translated(rows: list[PoEntry]) -> list[PoEntry]:
            return [e for e in rows if e.msgstr and e.msgstr != e.msgid]

        def ekey(e: PoEntry) -> tuple[str, str]:
            return (_ctx(e.msgctxt, "class"), _norm(e.msgid))

        seed_by_key = {ekey(e): e.msgstr for e in translated(seed_entries)}
        seed_by_phrase = _unique_phrase_map(seed_entries)
        overlay_by_key = {ekey(e): e.msgstr for e in translated(overlay_entries)}
        overlay_by_phrase = _unique_phrase_map(overlay_entries)

        output: list[PoEntry] = []
        seen_keys: set[tuple[str, str]] = set()
        source_counts: Counter[str] = Counter()

        for entry in inv_entries:
            key = ekey(entry)
            phrase = _norm(entry.msgid)
            msgstr = ""
            src = "empty"
            if key in seed_by_key:
                msgstr, src = seed_by_key[key], "seed-key"
            elif phrase in seed_by_phrase:
                msgstr, src = seed_by_phrase[phrase], "seed-phrase"
            if key in overlay_by_key:
                msgstr, src = overlay_by_key[key], "overlay-key"
            elif phrase in overlay_by_phrase:
                msgstr, src = overlay_by_phrase[phrase], "overlay-phrase"
            output.append(PoEntry(msgctxt=entry.msgctxt, msgid=entry.msgid, msgstr=msgstr))
            seen_keys.add(key)
            source_counts[src] += 1

        overlay_added = 0
        for entry in overlay_entries:
            key = ekey(entry)
            if key in seen_keys:
                continue
            output.append(entry)
            seen_keys.add(key)
            overlay_added += 1

        translated_count = sum(1 for e in output if e.msgstr and e.msgstr != e.msgid)
        lines = [
            "# zh_TW stats composition token source.",
            "# Generated from full token inventory plus translated seeds and curated overlay.",
            "# Edit msgstr values here, then run stats_token_po.py compose.",
            "",
        ]
        for entry in output:
            if entry.msgctxt:
                lines.append(f"msgctxt {po_quote(entry.msgctxt)}")
            lines.append(f"msgid {po_quote(entry.msgid)}")
            lines.append(f"msgstr {po_quote(entry.msgstr)}")
            lines.append("")

        report = {
            "inventory": payload.get("inventory_label", ""),
            "seed": payload.get("seed_label", ""),
            "overlay": payload.get("overlay_label", ""),
            "inventory_count": len(inv_entries),
            "seed_count": len(seed_entries),
            "seed_translated_count": len(translated(seed_entries)),
            "overlay_count": len(overlay_entries),
            "overlay_translated_count": len(translated(overlay_entries)),
            "overlay_added_count": overlay_added,
            "output_count": len(output),
            "translated_count": translated_count,
            "empty_count": len(output) - translated_count,
            "source_counts": dict(source_counts.most_common()),
        }
        return ok({"po_text": "\n".join(lines).rstrip() + "\n", "report": report})
    except (KeyError, PoSyntaxError) as exc:
        return err("PO_SYNTAX_ERROR", str(exc))

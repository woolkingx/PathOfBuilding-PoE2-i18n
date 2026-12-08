"""Pure unified stats token composer (identity + empty-aware structured modes) (`i18n.stats.composer`)."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any

from i18n.codec.po import PoSyntaxError, parse_po_entries, po_quote
from i18n.codec.tokens import PLACEHOLDER_RE
from i18n.contracts import PoEntry, err, ok

TOKEN_RE = re.compile(r"(\{[^}]*\}|[+-]?\d+(?:\.\d+)?%?|[A-Za-z][A-Za-z0-9']*|\n|\s+|.)")
NUMBER_RE = re.compile(r"[+-]?\d+(?:\.\d+)?%?")
ENGLISH_RE = re.compile(r"[A-Za-z]")

AMBIGUOUS_SINGLE_WORDS = {
    "a", "an", "are", "as", "at", "by", "charge", "fire", "for", "from", "has", "have",
    "if", "in", "is", "of", "on", "per", "power", "rate", "rating", "the", "to", "up", "when", "while", "with",
}


def placeholder_set(text: str) -> set[str]:
    return set(PLACEHOLDER_RE.findall(text))


def format_composed_po(report: dict[str, Any]) -> str:
    lines = ["# Review-only stats candidates composed from token PO.", ""]
    for item in report["candidates"]:
        lines.append(f"#. method: {item['method']}")
        lines.append(f"#. used_tokens: {', '.join(item['used_tokens'])}")
        if item["missing_tokens"]:
            lines.append(f"#. missing_tokens: {', '.join(item['missing_tokens'])}")
        lines.append(f"msgid {po_quote(item['msgid'])}")
        lines.append(f"msgstr {po_quote(item['msgstr'])}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


class TokenPoComposer:
    MANUAL_PHRASES = {
        "accuracy rating": "命中值", "accuracy rating against unique enemies": "對傳奇敵人的命中值",
        "aura gems": "光環寶石", "armour evasion and energy shield from equipped shield": "來自已裝備盾牌的護甲、閃避與能量護盾",
        "attack damage": "攻擊傷害", "attack speed": "攻擊速度", "bleeding duration": "流血持續時間",
        "bleeding duration on you": "你身上的流血持續時間", "block": "格擋", "block attack damage": "格擋攻擊傷害",
        "chance to inflict ailments": "施加異常狀態機率", "chaos damage": "混沌傷害", "chaos resistance": "混沌抗性",
        "cold damage": "冰冷傷害", "cold resistance": "冰冷抗性", "critical hit chance": "暴擊率",
        "curse gems": "詛咒寶石", "damage": "傷害", "despair skills": "絕望技能",
        "elemental weakness skills": "元素要害技能", "enfeeble skills": "衰弱技能",
        "endurance charge": "耐力球", "endurance charges": "耐力球", "energy shield": "能量護盾",
        "explosion area of effect": "爆炸範圍效果", "explicit elemental damage modifier magnitudes": "明示元素傷害詞綴幅度",
        "fire damage": "火焰傷害", "fire resistance": "火焰抗性", "flame golem elemental resistances": "火焰魔像元素抗性",
        "flask mana recovery rate": "藥劑魔力恢復率", "flasks": "藥劑", "frenzy charge": "狂怒球",
        "frenzy charges": "狂怒球", "gems": "寶石", "grenade duration": "手榴彈持續時間",
        "intelligence requirement": "智慧需求", "life": "生命", "lightning damage": "閃電傷害",
        "lightning resistance": "閃電抗性", "mana": "魔力", "mana regeneration rate": "魔力回復率",
        "maximum cold resistances": "最大冰冷抗性", "maximum divinity": "最大神性",
        "maximum energy shield": "最大能量護盾", "maximum fire resistances": "最大火焰抗性",
        "maximum lightning resistances": "最大閃電抗性", "maximum mana": "最大魔力", "minions": "召喚物",
        "physical damage": "物理傷害", "physical damage taken over time": "承受物理持續傷害",
        "power charge": "暴擊球", "power charges": "暴擊球", "recovery": "恢復",
        "skeleton duration": "骸骨持續時間", "skeleton movement speed": "骸骨移動速度", "skills": "技能",
        "socketed aura gems": "插槽中的光環寶石", "socketed curse gems": "插槽中的詛咒寶石",
        "socketed elemental gems": "插槽中的元素寶石", "socketed gems": "插槽中的寶石",
        "socketed herald gems": "插槽中的捷技能寶石", "socketed support gems": "插槽中的輔助寶石",
        "socketed vaal gems": "插槽中的瓦爾寶石", "spell damage": "法術傷害",
        "strength and intelligence requirement": "力量與智慧需求", "strength requirement": "力量需求",
        "supported skills": "被輔助技能", "thorns critical hit chance": "荊棘暴擊率",
        "trap trigger radius": "陷阱觸發範圍", "trap trigger area of effect": "陷阱觸發範圍效果",
    }

    def __init__(self, stats_entries: list[PoEntry], token_entries: list[PoEntry]) -> None:
        self.stats_entries = stats_entries
        self.token_entries = token_entries
        self.translation_entries = self._translation_entries()
        self.translations = self._translations()
        self.max_phrase_len = max((len(p.split()) for p in self.translations), default=1)

    @staticmethod
    def _normalize_phrase(phrase: str) -> str:
        return " ".join(phrase.lower().split())

    @staticmethod
    def _context_value(msgctxt: str, key: str) -> str:
        for part in msgctxt.split(";"):
            name, sep, value = part.partition("=")
            if sep and name.strip() == key:
                return value.strip()
        return ""

    def _translation_entries(self) -> dict[str, list[PoEntry]]:
        entries: dict[str, list[PoEntry]] = defaultdict(list)
        for entry in self.token_entries:
            phrase = self._normalize_phrase(entry.msgid)
            if phrase and entry.msgstr and entry.msgstr != entry.msgid:
                entries[phrase].append(entry)
        return dict(entries)

    def _lookup(self, phrase: str, class_hint: str = "") -> str:
        phrase = self._normalize_phrase(phrase)
        entries = self.translation_entries.get(phrase, [])
        if not entries:
            return ""
        if class_hint:
            for entry in entries:
                if self._context_value(entry.msgctxt, "class") == class_hint:
                    return entry.msgstr
        values = {e.msgstr for e in entries}
        return next(iter(values)) if len(values) == 1 else ""

    def _zh(self, phrase: str, *class_hints: str) -> str:
        key = self._normalize_phrase(phrase)
        if key in self.MANUAL_PHRASES:
            return self.MANUAL_PHRASES[key]
        for hint in class_hints:
            value = self._lookup(key, hint)
            if value and not re.search(r"[A-Za-z]", value):
                return value
        value = self.translations.get(key, "")
        return value if value and not re.search(r"[A-Za-z]", value) else ""

    def _translations(self) -> dict[str, str]:
        out: dict[str, str] = {}
        for phrase, entries in self.translation_entries.items():
            if phrase in AMBIGUOUS_SINGLE_WORDS:
                continue
            values = {e.msgstr for e in entries}
            if len(values) == 1:
                out[phrase] = next(iter(values))
        return out

    @staticmethod
    def _tokens(text: str) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []
        for raw in TOKEN_RE.findall(text):
            if raw.isspace() and raw != "\n":
                continue
            if PLACEHOLDER_RE.fullmatch(raw) or NUMBER_RE.fullmatch(raw) or raw == "\n":
                out.append(("literal", raw))
            elif re.fullmatch(r"[A-Za-z][A-Za-z0-9']*", raw):
                out.append(("word", raw.lower()))
            else:
                out.append(("literal", raw))
        return out

    def _render_chance_on_hit(self, msgid: str) -> tuple[str, list[str]] | None:
        action_re = r"(?:inflict Withered|inflict Bleeding|cause Bleeding|Poison|Maim|Shock|Freeze|Ignite)"
        chance_re = r"(?:[+-]?\(\d+(?:\.\d+)?-\d+(?:\.\d+)?\)%?|[+-]?\d+(?:\.\d+)?%?|\{[^}]*\}%?|\{\}%?)"
        patterns = (
            re.compile(rf"^(?P<subject>Minions|Supported Skills) have (?P<chance>{chance_re}) chance to (?P<action>{action_re}) on Hit$", re.IGNORECASE),
            re.compile(rf"^(?P<prefix>Buff grants) (?P<chance>{chance_re}) chance to (?P<action>{action_re}) on Hit$", re.IGNORECASE),
            re.compile(rf"^(?P<chance>{chance_re}) chance to (?P<action>{action_re}) on Hit$", re.IGNORECASE),
        )
        for pattern in patterns:
            match = pattern.fullmatch(msgid)
            if not match:
                continue
            chance = match.group("chance")
            action = self._normalize_phrase(match.group("action"))
            action_zh = self._lookup(action, "verb")
            if not action_zh:
                return None
            used = ["chance to", "on hit", action]
            prefix = ""
            subject = match.groupdict().get("subject")
            if subject:
                sk = self._normalize_phrase(subject)
                shk = sk + " have"
                szh = self._lookup(shk, "actor") or self._lookup(sk, "actor")
                if not szh:
                    return None
                prefix = szh[:-1] if szh.endswith("有") else szh
                used.append(shk if self._lookup(shk, "actor") else sk)
            elif match.groupdict().get("prefix"):
                pk = self._normalize_phrase(match.group("prefix"))
                pzh = self._lookup(pk, "actor")
                if not pzh:
                    return None
                prefix = pzh
                used.append(pk)
            return f"{prefix}擊中時有{chance}機率{action_zh}", sorted(set(used))
        return None

    def _render_while_chance(self, msgid: str) -> tuple[str, list[str]] | None:
        match = re.compile(r"^(?P<chance>.+?) Chance to (?P<object>Block Attack Damage) while (?P<condition>Dual Wielding)$", re.IGNORECASE).fullmatch(msgid)
        if not match:
            return None
        ok_key = self._normalize_phrase(match.group("object"))
        ck = "while " + self._normalize_phrase(match.group("condition"))
        ozh, czh = self._lookup(ok_key, "mechanic"), self._lookup(ck, "condition")
        if not ozh or not czh:
            return None
        return f"{czh}有{match.group('chance')}機率{ozh}", sorted({ok_key, ck})

    def _render_to_maximum(self, msgid: str) -> tuple[str, list[str]] | None:
        match = re.compile(r"^(?:(?P<prefix>Buff grants) )?(?P<amount>\{[^}]*\}|[+-]?\d+(?:\.\d+)?)(?P<percent>%?) to maximum (?P<object>.+)$", re.IGNORECASE).fullmatch(msgid)
        if not match:
            return None
        ok_key = "maximum " + self._normalize_phrase(match.group("object"))
        ozh = self._zh(ok_key, "mechanic", "resource", "word")
        if not ozh:
            return None
        used = [ok_key]
        prefix = ""
        if match.group("prefix"):
            pk = self._normalize_phrase(match.group("prefix"))
            pzh = self._lookup(pk, "actor")
            if not pzh:
                return None
            prefix = pzh
            used.append(pk)
        return f"{prefix}{ozh}{match.group('amount')}{match.group('percent')}", sorted(set(used))

    def _render_have_to_maximum(self, msgid: str) -> tuple[str, list[str]] | None:
        match = re.compile(r"^(?P<subject>Minions|Supported Skills) have (?P<amount>[+-]?\{[^}]*\}%?|[+-]?\d+(?:\.\d+)?%?|\([^)]+\)%?|\{\}%?) to Maximum (?P<object>.+)$", re.IGNORECASE).fullmatch(msgid)
        if not match:
            return None
        sk = self._normalize_phrase(match.group("subject"))
        ok_key = "maximum " + self._normalize_phrase(match.group("object"))
        szh, ozh = self._zh(sk, "actor"), self._zh(ok_key, "mechanic", "resource", "word")
        if not szh or not ozh:
            return None
        return f"{szh}有{match.group('amount')}{ozh}", [sk, ok_key]

    def _render_per_second(self, msgid: str) -> tuple[str, list[str]] | None:
        damage_re = r"(?:Chaos|Cold|Fire|Lightning|Physical)"
        m1 = re.compile(rf"^(?P<subject>Nearby Enemies|Enemies|Monsters) take (?P<amount>.+?) (?P<damage>{damage_re}) Damage per second$", re.IGNORECASE).fullmatch(msgid)
        if m1:
            sk, dk = self._normalize_phrase(m1.group("subject")), self._normalize_phrase(m1.group("damage") + " Damage")
            szh, dzh = self._lookup(sk, "actor"), self._lookup(dk, "damage")
            if szh and dzh:
                return f"{szh}每秒承受{m1.group('amount')}{dzh}", sorted({sk, dk, "per second"})
        m2 = re.compile(rf"^(?P<amount>.+?) (?P<damage>{damage_re}) Damage taken per second$", re.IGNORECASE).fullmatch(msgid)
        if m2:
            dk = self._normalize_phrase(m2.group("damage") + " Damage")
            dzh = self._lookup(dk, "damage")
            if dzh:
                return f"每秒承受{m2.group('amount')}{dzh}", sorted({dk, "per second"})
        return None

    def _render_level_of(self, msgid: str) -> tuple[str, list[str]] | None:
        match = re.compile(r"^(?P<amount>[+-]?\{[^}]*\}|[+-]?\d+(?:\.\d+)?|\([^)]+\)) to Level of (?P<object>.+)$", re.IGNORECASE).fullmatch(msgid)
        if not match:
            return None
        ok_key = self._normalize_phrase(match.group("object"))
        ozh = self._zh(ok_key, "skill", "mechanic", "word")
        return (f"{ozh}等級{match.group('amount')}", [ok_key, "to level of"]) if ozh else None

    def _render_damage_taken_from_hits(self, msgid: str) -> tuple[str, list[str]] | None:
        match = re.compile(r"^(?P<amount>[+-]?\{[^}]*\}|[+-]?\d+(?:\.\d+)?|\([^)]+\)) (?P<damage>Chaos|Cold|Fire|Lightning|Physical) Damage taken from Hits(?P<tail>.*)$", re.IGNORECASE).fullmatch(msgid)
        if not match:
            return None
        dk = self._normalize_phrase(match.group("damage") + " Damage")
        dzh = self._zh(dk, "damage")
        if not dzh:
            return None
        tail = self._normalize_phrase(match.group("tail"))
        used = [dk, "from hits"]
        suffix = ""
        if tail == "by animals":
            suffix = "（來自動物）"
            used.append("by animals")
        elif tail == "per level":
            suffix = "（每等級）"
            used.append("per level")
        elif tail != "":
            return None
        return f"承受來自擊中的{match.group('amount')}{dzh}{suffix}", used

    def _render_charges_on_use(self, msgid: str) -> tuple[str, list[str]] | None:
        match = re.compile(r"^Consumes (?P<amount>.+?) (?P<charge>Endurance Charge|Frenzy Charge|Power Charge) on use$", re.IGNORECASE).fullmatch(msgid)
        if not match:
            return None
        ck = self._normalize_phrase(match.group("charge"))
        czh = self._zh(ck, "resource")
        return (f"使用時消耗{match.group('amount')}{czh}", [ck, "on use"]) if czh else None

    def _render_gain_charge_per_second(self, msgid: str) -> tuple[str, list[str]] | None:
        match = re.compile(r"^(?:(?P<subject>Flasks) gain|Gain) (?P<amount>.+?) (?P<object>Endurance Charge|Frenzy Charge|Power Charge|charge|charges) per Second(?P<tail>.*)$", re.IGNORECASE).fullmatch(msgid)
        if not match:
            return None
        ok_key = self._normalize_phrase(match.group("object"))
        ozh = self._zh(ok_key, "resource") or ("充能" if ok_key in {"charge", "charges"} else "")
        if not ozh:
            return None
        prefix = ""
        used = [ok_key, "per second"]
        if match.group("subject"):
            sk = self._normalize_phrase(match.group("subject"))
            szh = self._zh(sk, "actor")
            if not szh:
                return None
            prefix = szh
            used.append(sk)
        tail = self._normalize_phrase(match.group("tail"))
        if tail == "":
            cond = ""
        elif tail == "during effect":
            cond = "效果期間"
            used.append("during effect")
        else:
            return None
        return f"{cond}{prefix}每秒獲得{match.group('amount')}{ozh}", used

    def _render_basic_have_stat(self, msgid: str) -> tuple[str, list[str]] | None:
        match = re.compile(r"^(?P<subject>Minions|Socketed Gems|Supported Skills) have (?P<amount>[+-]?\{[^}]*\}%?|[+-]?\d+(?:\.\d+)?%?|\([^)]+\)%?|\{\}%?) (?P<stat>.+)$", re.IGNORECASE).fullmatch(msgid)
        if not match:
            return None
        sk, stk = self._normalize_phrase(match.group("subject")), self._normalize_phrase(match.group("stat"))
        szh, stzh = self._zh(sk, "actor"), self._zh(stk, "mechanic", "resource", "word")
        return (f"{szh}有{match.group('amount')}{stzh}", [sk, stk]) if (szh and stzh) else None

    def _render_increased_reduced_stat(self, msgid: str) -> tuple[str, list[str]] | None:
        match = re.compile(r"^(?P<amount>[+-]?\{[^}]*\}%?|\{\}%?|[+-]?\d+(?:\.\d+)?%?|\([^)]+\)%?) (?P<op>increased|reduced) (?P<stat>.+)$", re.IGNORECASE).fullmatch(msgid)
        if not match:
            return None
        stk = self._normalize_phrase(match.group("stat"))
        stzh = self._zh(stk, "mechanic", "resource", "word")
        if not stzh:
            return None
        op_zh = "增加" if match.group("op").lower() == "increased" else "減少"
        return f"{match.group('amount')}{op_zh}{stzh}", [stk, match.group("op").lower()]

    def _render_structured(self, msgid: str) -> tuple[str, list[str], list[str]] | None:
        for fn in (
            self._render_chance_on_hit, self._render_while_chance, self._render_to_maximum,
            self._render_have_to_maximum, self._render_per_second, self._render_level_of,
            self._render_damage_taken_from_hits, self._render_charges_on_use,
            self._render_gain_charge_per_second, self._render_basic_have_stat, self._render_increased_reduced_stat,
        ):
            res = fn(msgid)
            if res:
                return res[0], res[1], []
        return None

    def _compose_one(self, msgid: str) -> tuple[str, list[str], list[str]]:
        structured = self._render_structured(msgid)
        if structured:
            return structured
        tokens = self._tokens(msgid)
        out, used, missing = [], [], []
        index = 0
        while index < len(tokens):
            kind, value = tokens[index]
            if kind != "word":
                out.append(value)
                index += 1
                continue
            match_phrase, match_zh = "", ""
            for end in range(min(len(tokens), index + self.max_phrase_len), index, -1):
                span = tokens[index:end]
                if any(sk != "word" for sk, _ in span):
                    continue
                phrase = " ".join(sv for _, sv in span)
                if phrase in self.translations:
                    match_phrase, match_zh = phrase, self.translations[phrase]
                    break
            if match_phrase:
                out.append(match_zh)
                used.append(match_phrase)
                index += len(match_phrase.split())
            else:
                missing.append(value)
                index += 1
        return "".join(out), sorted(set(used)), sorted(set(missing))

    def compose(self, *, limit: int | None = None, allow_partial: bool = False, require_phrase: bool = True) -> dict[str, Any]:
        candidates, missing_counter, skipped = [], Counter(), Counter()
        for entry in self.stats_entries:
            if not entry.identity:
                skipped["not_identity"] += 1
                continue
            rendered, used, missing = self._compose_one(entry.msgid)
            if not used:
                skipped["no_translated_token"] += 1
                missing_counter.update(missing)
                continue
            if require_phrase and not any(" " in p for p in used):
                skipped["no_phrase_rule"] += 1
                missing_counter.update(missing)
                continue
            if missing and not allow_partial:
                skipped["missing_token"] += 1
                missing_counter.update(missing)
                continue
            if rendered == entry.msgid:
                skipped["same_output"] += 1
                continue
            if placeholder_set(rendered) != placeholder_set(entry.msgid):
                skipped["placeholder_drift"] += 1
                continue
            candidates.append({"msgid": entry.msgid, "msgstr": rendered, "used_tokens": used, "missing_tokens": missing, "method": "token-po-compose"})
            if limit and len(candidates) >= limit:
                break
        return {
            "token_translation_count": len(self.translations),
            "ambiguous_single_words": sorted(AMBIGUOUS_SINGLE_WORDS),
            "candidate_count": len(candidates),
            "skipped": dict(skipped.most_common()),
            "missing_tokens": dict(missing_counter.most_common(200)),
            "candidates": candidates,
        }


class EmptyAwareComposer:
    DAMAGE = {"Chaos": "混沌傷害", "Cold": "冰冷傷害", "Elemental": "元素傷害", "Fire": "火焰傷害", "Lightning": "閃電傷害", "Physical": "物理傷害"}
    RESISTANCE = {"Chaos": "混沌抗性", "Cold": "冰冷抗性", "Fire": "火焰抗性", "Lightning": "閃電抗性"}
    RESOURCE = {"Armour": "護甲", "Dexterity": "敏捷", "Energy Shield": "能量護盾", "Evasion Rating": "閃避值", "Intelligence": "智慧", "Life": "生命", "Mana": "魔力", "Spirit": "精魂", "Strength": "力量"}
    AILMENT = {"Frozen": "冰凍", "Ignited": "點燃", "Shocked": "感電"}
    ACTOR = {"Companions": "同伴", "Minions": "召喚物", "Socketed Gems": "已鑲嵌的寶石", "Supported Skills": "被輔助技能", "Totems": "圖騰"}
    OP = {"additional": "額外", "increased": "增加", "less": "更少", "more": "更多", "reduced": "減少"}
    PHRASE_OVERRIDES = {
        "all Attack Skills": "所有攻擊技能", "all Bow Skill Gems": "所有弓技能寶石", "all Chaos Skills": "所有混沌技能",
        "all Corrupted Skill Gems": "所有腐化技能寶石", "all Corrupted Spell Skill Gems": "所有腐化法術技能寶石",
        "all Critical Support Gems": "所有暴擊輔助寶石", "all Crossbow Skill Gems": "所有十字弓技能寶石",
        "all Curse Skills": "所有詛咒技能", "all Elemental Skills": "所有元素技能", "all Link Skill Gems": "所有連結技能寶石",
        "all Mark Skills": "所有印記技能", "all Physical Skills": "所有物理技能", "all Raise Spectre Gems": "所有召喚靈體寶石",
        "all Raise Zombie Gems": "所有殭屍寶石", "Despair Skills": "絕望技能", "Elemental Weakness Skills": "元素要害技能",
        "Enfeeble Skills": "衰弱技能", "Socketed Elemental Gems": "已鑲嵌的元素寶石", "Socketed Skill Gems": "已鑲嵌的技能寶石",
        "Socketed Strength Gems": "已鑲嵌的力量寶石", "Socketed Support Gems": "已鑲嵌的輔助寶石",
        "Temporal Chains Skills": "時空鎖鏈技能", "Vulnerability Skills": "易傷技能",
        "Critical Damage Bonus": "暴擊傷害加成", "Damaging Ailments": "傷害型異常狀態",
        "Deflection Rating": "偏斜值", "Slowing Potency of Debuffs on You": "你身上減益的緩速效力",
    }

    def __init__(self, base: TokenPoComposer) -> None:
        self.composer = base

    @staticmethod
    def normalize(text: str) -> str:
        return " ".join(text.lower().split())

    def phrase(self, text: str, *classes: str) -> str:
        return self.PHRASE_OVERRIDES[text] if text in self.PHRASE_OVERRIDES else self.composer._zh(self.normalize(text), *classes)

    @staticmethod
    def has_english_leftover(text: str) -> bool:
        return ENGLISH_RE.search(PLACEHOLDER_RE.sub("", text)) is not None

    def structured_render(self, msgid: str) -> tuple[str, list[str], list[str]] | None:
        rules = (
            self._r_enemy_res, self._r_enemy_ailment, self._r_level_of, self._r_avoid_hits,
            self._r_taken_hits, self._r_life_sec, self._r_actor_regen, self._r_gain_charges,
            self._r_subject_stat, self._r_to_res_or_resource, self._r_armour_applies,
            self._r_recouped, self._r_taken_as, self._r_gain_extra, self._r_deflection,
            self._r_while_at_least, self._r_faster_ailment, self._r_unary, self._r_misc,
            self._r_damage_per, self._r_unary_per,
        )
        for fn in rules:
            res = fn(msgid)
            if res and not self.has_english_leftover(res[0]) and placeholder_set(res[0]) == placeholder_set(msgid):
                return res
        return None

    def _r_enemy_res(self, m: str):
        x = re.fullmatch(r"Nearby Enemies have (?P<amount>.+?) to (?P<element>Chaos|Cold|Fire|Lightning) Resistance", m)
        return (f"附近敵人有{x.group('amount')}{self.RESISTANCE[x.group('element')]}", ["nearby enemies", f"{x.group('element').lower()} resistance"], []) if x else None

    def _r_enemy_ailment(self, m: str):
        x = re.fullmatch(r"Nearby Enemies have (?P<amount>.+?) chance to be (?P<ailment>Frozen|Ignited|Shocked) when Hit", m)
        return (f"附近敵人被擊中時有{x.group('amount')}機率被{self.AILMENT[x.group('ailment')]}", ["nearby enemies", "chance to", "when hit"], []) if x else None

    def _r_level_of(self, m: str):
        x = re.fullmatch(r"(?P<amount>[+\-]?(?:\([^)]+\)|\{[^}]+\}|\d+(?:\.\d+)?)) to Level of (?P<object>.+)", m, re.IGNORECASE)
        if not x:
            return None
        obj = self.phrase(x.group("object"), "skill", "mechanic", "word")
        return (f"{obj}等級 {x.group('amount')}", [self.normalize(x.group("object")), "to level of"], []) if obj else None

    def _r_avoid_hits(self, m: str):
        x = re.fullmatch(r"(?P<amount>.+?) chance to Avoid (?P<object>Chaos|Cold|Elemental|Fire|Lightning|Physical) Damage from Hits", m)
        if x:
            return (f"有{x.group('amount')}機率避免來自擊中的{self.DAMAGE[x.group('object')]}", [f"{x.group('object').lower()} damage", "from hits", "chance to avoid"], [])
        x = re.fullmatch(r"(?P<amount>.+?) chance to Avoid Death from Hits", m)
        return (f"有{x.group('amount')}機率避免因擊中死亡", ["death from hits", "chance to avoid"], []) if x else None

    def _r_taken_hits(self, m: str):
        x = re.fullmatch(r"(?P<amount>[+\-]?.+?) (?P<element>Chaos|Cold|Fire|Lightning|Physical) Damage taken from Hits", m)
        return (f"承受來自擊中的{x.group('amount')}{self.DAMAGE[x.group('element')]}", [f"{x.group('element').lower()} damage", "from hits"], []) if x else None

    def _r_life_sec(self, m: str):
        for pat, fmt, toks in (
            (r"Lose (?P<amount>.+?) of maximum Life per second", "每秒失去最大生命的{amount}", ["maximum life", "per second"]),
            (r"Minions Regenerate (?P<amount>.+?) of maximum Life per second", "召喚物每秒回復最大生命的{amount}", ["minions", "maximum life", "per second"]),
            (r"(?P<amount>.+?) of Maximum Life taken as Chaos Damage per second", "每秒承受相當於最大生命{amount}的混沌傷害", ["maximum life", "chaos damage", "per second"]),
            (r"your maximum Life as Physical damage per second", "每秒承受相當於你最大生命的物理傷害", ["maximum life", "physical damage", "per second"]),
            (r"Body Armour grants regenerate (?P<amount>.+?) of maximum Life per second", "身體護甲賦予每秒回復最大生命的{amount}", ["body armour grants", "maximum life", "per second"]),
        ):
            x = re.fullmatch(pat, m, re.IGNORECASE)
            if x:
                return (fmt.format(amount=x.groupdict().get("amount", "")), toks, [])
        return None

    def _r_actor_regen(self, m: str):
        x = re.fullmatch(r"(?P<actor>Minions|Totems) Regenerate (?P<amount>.+?) of (?P<scope>maximum Life|Life) per second", m, re.IGNORECASE)
        if not x:
            return None
        scope = "最大生命" if x.group("scope").lower() == "maximum life" else "生命"
        return (f"{self.ACTOR[x.group('actor')]}每秒回復{scope}的{x.group('amount')}", [self.normalize(x.group("actor")), self.normalize(x.group("scope")), "per second"], [])

    def _r_gain_charges(self, m: str):
        x = re.fullmatch(r"(?P<actor>Charms|Life Flasks|Mana Flasks) gain (?P<amount>.+?) charges? per Second", m, re.IGNORECASE)
        if not x:
            return None
        actor = {"Charms": "護符", "Life Flasks": "生命藥劑", "Mana Flasks": "魔力藥劑"}[x.group("actor")]
        return (f"{actor}每秒獲得{x.group('amount')}充能", [self.normalize(x.group("actor")), "charges", "per second"], [])

    def _r_subject_stat(self, m: str):
        x = re.fullmatch(r"(?P<actor>Companions|Minions|Socketed Gems|Supported Skills) have (?P<amount>.+?) to (?P<stat>Chaos Resistance|Cold Resistance|Fire Resistance|Lightning Resistance|Spirit)", m, re.IGNORECASE)
        if x:
            st = self.phrase(x.group("stat"), "mechanic", "resource", "word")
            return (f"{self.ACTOR[x.group('actor')]}有{x.group('amount')}{st}", [self.normalize(x.group("actor")), self.normalize(x.group("stat"))], []) if st else None
        x = re.fullmatch(r"(?P<actor>Companions|Minions|Socketed Gems|Supported Skills) have (?P<amount>.+?) (?:(?P<op>additional|increased|reduced|more|less) )?(?P<stat>.+)", m, re.IGNORECASE)
        if x:
            st = self.phrase(x.group("stat"), "mechanic", "resource", "word")
            if st:
                op = self.OP.get((x.group("op") or "").lower(), "")
                return (f"{self.ACTOR[x.group('actor')]}有{x.group('amount')}{op}{st}", [self.normalize(x.group("actor")), self.normalize(x.group("stat"))], [])
        return None

    def _r_to_res_or_resource(self, m: str):
        x = re.fullmatch(r"(?P<amount>.+?) to (?P<stat>Chaos Resistance|Cold Resistance|Fire Resistance|Lightning Resistance|Spirit)", m, re.IGNORECASE)
        if not x:
            return None
        st = self.phrase(x.group("stat"), "mechanic", "resource", "word")
        return (f"{st}{x.group('amount')}", [self.normalize(x.group("stat"))], []) if st else None

    def _r_armour_applies(self, m: str):
        x = re.fullmatch(r"(?P<amount>.+?) of (?P<source>Armour|Evasion Rating) also applies to (?P<damage>Chaos|Cold|Elemental|Fire|Lightning|Physical) Damage", m, re.IGNORECASE)
        return (f"{self.RESOURCE[x.group('source')]}的{x.group('amount')}同時套用至{self.DAMAGE[x.group('damage')]}", [self.normalize(x.group("source")), f"{x.group('damage').lower()} damage"], []) if x else None

    def _r_recouped(self, m: str):
        x = re.fullmatch(r"(?P<amount>.+?) of (?P<source>(?:Chaos|Cold|Elemental|Fire|Lightning|Physical) Damage|Damage)(?: taken| prevented)? Recouped as (?P<target>Energy Shield|Life|Mana)", m, re.IGNORECASE)
        if not x:
            return None
        src = "傷害" if x.group("source").lower() == "damage" else self.DAMAGE[x.group("source").split()[0]]
        return (f"{src}的{x.group('amount')}補償為{self.RESOURCE[x.group('target')]}", [self.normalize(x.group("source")), self.normalize(x.group("target"))], [])

    def _r_taken_as(self, m: str):
        x = re.fullmatch(r"(?P<amount>.+?) of (?P<source>Chaos|Cold|Elemental|Fire|Lightning|Physical) Damage taken as (?P<target>Chaos|Cold|Elemental|Fire|Lightning|Physical) Damage", m, re.IGNORECASE)
        return (f"承受的{self.DAMAGE[x.group('source')]}有{x.group('amount')}視為{self.DAMAGE[x.group('target')]}", [f"{x.group('source').lower()} damage", f"{x.group('target').lower()} damage"], []) if x else None

    def _r_gain_extra(self, m: str):
        x = re.fullmatch(r"Gain (?P<amount>.+?) of (?P<source>Damage|(?:Chaos|Cold|Elemental|Fire|Lightning|Physical) Damage) as [Ee]xtra (?P<target>Chaos|Cold|Elemental|Fire|Lightning|Physical) Damage(?P<tail> while you are missing Runic Ward)?", m, re.IGNORECASE)
        if not x:
            return None
        src = "傷害" if x.group("source").lower() == "damage" else self.DAMAGE[x.group("source").split()[0]]
        prefix = "符文結界未滿時，" if x.group("tail") else ""
        return (f"{prefix}獲得{src}的{x.group('amount')}作為額外{self.DAMAGE[x.group('target')]}", [self.normalize(x.group("source")), self.normalize(x.group("target"))], [])

    def _r_deflection(self, m: str):
        x = re.fullmatch(r"Gain Deflection Rating equal to (?P<amount>.+?) of (?P<source>Armour|Evasion Rating)", m, re.IGNORECASE)
        return (f"獲得等同{self.RESOURCE[x.group('source')]}{x.group('amount')}的偏斜值", ["deflection rating", self.normalize(x.group("source"))], []) if x else None

    def _r_while_at_least(self, m: str):
        x = re.fullmatch(r"(?P<amount>.+?) to Spirit while you have at least (?P<threshold>.+?) (?P<stat>Strength|Dexterity|Intelligence)", m, re.IGNORECASE)
        return (f"若你至少有{x.group('threshold')}{self.RESOURCE[x.group('stat')]}，精魂{x.group('amount')}", ["spirit", self.normalize(x.group("stat"))], []) if x else None

    def _r_faster_ailment(self, m: str):
        x = re.fullmatch(r"Damaging Ailments deal damage (?P<amount>.+?) faster", m, re.IGNORECASE)
        return (f"傷害型異常狀態造成傷害加快{x.group('amount')}", ["damaging ailments"], []) if x else None

    def _r_unary(self, m: str):
        x = re.fullmatch(r"(?P<amount>.+?) (?P<op>increased|reduced|more|less) (?P<stat>.+)", m, re.IGNORECASE)
        if not x or any(w in m.lower() for w in (" if ", " while ", " per ", " with ", " against ", "\n")):
            return None
        st = self.phrase(x.group("stat"), "mechanic", "resource", "word") or self.RESOURCE.get(x.group("stat"), "")
        return (f"{x.group('amount')}{self.OP[x.group('op').lower()]}{st}", [self.normalize(x.group("stat"))], []) if st else None

    def _r_misc(self, m: str):
        for pat, fn in (
            (r"(?P<amount>.+?) (?P<resource>Life|Mana) gained when you Block", lambda g: (f"格擋時獲得{g.group('amount')}{self.RESOURCE[g.group('resource')]}", [self.normalize(g.group("resource")), "block"], [])),
            (r"Hits against you have (?P<amount>.+?) reduced Critical Damage Bonus", lambda g: (f"對你的擊中有{g.group('amount')}減少暴擊傷害加成", ["critical damage bonus"], [])),
            (r"Debuffs on you expire (?P<amount>.+?) faster", lambda g: (f"你身上的減益消退速度加快{g.group('amount')}", ["debuffs"], [])),
            (r"Prevent (?P<amount>.+?) of Damage from Deflected Hits", lambda g: (f"防止來自偏斜擊中的{g.group('amount')}傷害", ["deflected hits"], [])),
            (r"You take (?P<amount>.+?) of damage from Blocked Hits", lambda g: (f"你承受來自已格擋擊中的{g.group('amount')}傷害", ["blocked hits"], [])),
            (r"Remnants can be collected from (?P<amount>.+?) further away", lambda g: (f"可從{g.group('amount')}更遠處收集殘骸", ["remnants"], [])),
        ):
            x = re.fullmatch(pat, m, re.IGNORECASE)
            if x:
                return fn(x)
        return None

    def _r_damage_per(self, m: str):
        x = re.fullmatch(r"(?P<amount>.+?) (?P<op>increased|reduced|more) (?P<damage>Damage|Elemental Damage|Projectile Attack Damage) per (?P<per>.+)", m, re.IGNORECASE)
        if not x:
            return None
        d, p = self.phrase(x.group("damage"), "mechanic", "damage", "word"), self.phrase(x.group("per"), "mechanic", "resource", "word")
        if not d or not p:
            return None
        op = {"increased": "增加", "reduced": "減少", "more": "更多"}[x.group("op").lower()]
        return (f"每{p}，{d}{op}{x.group('amount')}", [self.normalize(x.group("damage")), self.normalize(x.group("per"))], [])

    def _r_unary_per(self, m: str):
        x = re.fullmatch(r"(?P<amount>.+?) (?P<op>increased|reduced|more|less) (?P<stat>.+?) per (?P<per>.+)", m, re.IGNORECASE)
        if not x or "\n" in m or "," in x.group("per") or " while " in x.group("per").lower():
            return None
        st, p = self.phrase(x.group("stat"), "mechanic", "damage", "resource", "word"), self.phrase(x.group("per"), "mechanic", "resource", "word")
        return (f"每{p}，{st}{self.OP[x.group('op').lower()]}{x.group('amount')}", [self.normalize(x.group("stat")), self.normalize(x.group("per"))], []) if (st and p) else None

    def compose(self, *, limit: int | None = None, allow_partial: bool = False, require_phrase: bool = True, only_structured: bool = False) -> dict[str, Any]:
        candidates, missing_counter, skipped = [], Counter(), Counter()
        for entry in self.composer.stats_entries:
            if not entry.msgid:
                skipped["header"] += 1
                continue
            if entry.msgstr and entry.msgstr != entry.msgid:
                skipped["translated"] += 1
                continue
            structured = self.structured_render(entry.msgid)
            if only_structured and not structured:
                skipped["no_structured_rule"] += 1
                continue
            rendered, used, missing = structured if structured else self.composer._compose_one(entry.msgid)
            if not used:
                skipped["no_translated_token"] += 1
                missing_counter.update(missing)
                continue
            if require_phrase and not structured and not any(" " in p for p in used):
                skipped["no_phrase_rule"] += 1
                missing_counter.update(missing)
                continue
            if missing and not allow_partial:
                skipped["missing_token"] += 1
                missing_counter.update(missing)
                continue
            if rendered == entry.msgid:
                skipped["same_output"] += 1
                continue
            if placeholder_set(rendered) != placeholder_set(entry.msgid):
                skipped["placeholder_drift"] += 1
                continue
            candidates.append({
                "msgid": entry.msgid,
                "msgstr": rendered,
                "used_tokens": used,
                "missing_tokens": missing,
                "method": "structured-token-transform" if structured else "token-po-compose-empty-aware",
            })
            if limit and len(candidates) >= limit:
                break
        return {
            "token_translation_count": len(self.composer.translations),
            "candidate_count": len(candidates),
            "skipped": dict(skipped),
            "missing_tokens": missing_counter.most_common(100),
            "candidates": candidates,
        }


def compose(payload: dict) -> dict:
    try:
        stats_entries = parse_po_entries(payload["stats_po_text"], source_name="<stats>")
        token_entries = parse_po_entries(payload["token_po_text"], source_name="<token>")
    except (KeyError, PoSyntaxError) as exc:
        return err("PO_SYNTAX_ERROR", str(exc))

    mode = str(payload.get("mode", "identity"))
    limit = payload.get("limit")
    allow_partial = bool(payload.get("allow_partial", False))
    require_phrase = bool(payload.get("require_phrase", True))
    only_structured = bool(payload.get("only_structured", False))

    base = TokenPoComposer(stats_entries, token_entries)
    if mode == "empty_or_same":
        report = EmptyAwareComposer(base).compose(
            limit=limit, allow_partial=allow_partial, require_phrase=require_phrase, only_structured=only_structured
        )
    else:
        report = base.compose(limit=limit, allow_partial=allow_partial, require_phrase=require_phrase)
    return ok({"report": report, "po_text": format_composed_po(report)})

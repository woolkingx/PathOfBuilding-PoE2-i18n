"""Protected i18n input/search boundary audit (`i18n.audit.input_search`)."""

from __future__ import annotations

from dataclasses import dataclass

from i18n.contracts import err, ok


@dataclass(frozen=True)
class Finding:
    id: str
    status: str
    file: str
    message: str


@dataclass(frozen=True)
class SurfaceRule:
    id: str
    file: str
    required: tuple[str, ...]
    forbidden: tuple[str, ...]
    message: str

    def check(self, files: dict[str, str]) -> Finding | None:
        text = files.get(self.file)
        if text is None:
            return Finding(self.id, "open", self.file, "file is missing")
        missing = [needle for needle in self.required if needle not in text]
        present_forbidden = [needle for needle in self.forbidden if needle in text]
        problems: list[str] = []
        if missing:
            problems.append(f"missing: {', '.join(missing)}")
        if present_forbidden:
            problems.append(f"forbidden: {', '.join(present_forbidden)}")
        if problems:
            return Finding(self.id, "open", self.file, f"{self.message}; {'; '.join(problems)}")
        return None


RULES = (
    SurfaceRule(
        id="lang-current-locale-alias-api",
        file="src/Modules/Lang.lua",
        required=(
            "searchAliases",
            "function lang:GetSearchAliases(domain, msgid)",
            "function lang:SearchText(domain, msgid)",
            "function lang:ItemSearchText(item)",
            "function GetLocalizedSearchAliases(domain, text)",
            "function GetLocalizedSearchText(domain, text)",
            "function GetLocalizedItemSearchText(item)",
        ),
        forbidden=(),
        message="Lang.lua must own raw English plus active-locale search aliases",
    ),
    SurfaceRule(
        id="item-db-name-filter-alias",
        file="src/Classes/ItemDBControl.lua",
        required=(
            "GetLocalizedItemSearchText and GetLocalizedItemSearchText(item)",
            "escapeSearchPattern(self.controls.search.buf)",
            "itemSearchText(item):lower()",
        ),
        forbidden=(),
        message="Item database name filter must search localized item aliases from item objects",
    ),
    SurfaceRule(
        id="gem-select-name-filter-alias",
        file="src/Classes/GemSelectControl.lua",
        required=(
            'GetLocalizedSearchAliases("skills", text)',
            'self:EditControl(anchor, rect, nil, nil, "%c")',
            "skillNameMatches(gemData, pattern",
            "escapeSearchPattern(searchTerm)",
            "function GemSelectClass:SetDisplayGem(",
        ),
        forbidden=('self:EditControl(anchor, rect, nil, nil, "^ %a\':-")',),
        message="Gem select name filter must accept Unicode input, search localized skill aliases, and own SetDisplayGem",
    ),
    SurfaceRule(
        id="search-host-utf8-safe",
        file="src/Classes/SearchHost.lua",
        required=("utf8.next",),
        forbidden=("self.searchTerm:sub(1, -2)", 'gsub(words[idx], "%W"'),
        message="SearchHost must delete full UTF-8 codepoints on Backspace and escape only Lua magic chars",
    ),
    SurfaceRule(
        id="edit-control-utf8-safe",
        file="src/Classes/EditControl.lua",
        required=("utf8.next",),
        forbidden=('gsub("[\\128-\\255]", "?")', 'gsub("[\\128-\\255]","?")'),
        message="EditControl must preserve UTF-8 paste and delete full UTF-8 codepoints",
    ),
)


def run(payload: dict) -> dict:
    files = payload.get("files")
    if not isinstance(files, dict):
        return err("MISSING_INPUT", "payload['files'] must be dict[str, str]")
    findings = [f.__dict__ for rule in RULES if (f := rule.check(files)) is not None]
    return ok({"open": len(findings), "findings": findings})

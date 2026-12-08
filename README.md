# Path of Building 2 (i18n Fork)

[繁體中文說明](README.zh-TW.md)

This is an unofficial localization fork of
[PathOfBuildingCommunity/PathOfBuilding-PoE2](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2),
currently synced to upstream `v0.23.1` (`85a2b8dbe`, release `0.23.1-i1`). It adds built-in UI/data
translation, CJK font fallback (`NotoSansCJKtc-Regular.otf`), and CJK text input
and search inside Path of Building 2.

> Looking for the original English release? Use the upstream project:
> https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2

![Path of Building 2 Traditional Chinese UI](docs/assets/pob2-i18n.png)

## Usage (Windows)

1. Download the latest portable archive from [Releases](../../releases).
2. Extract it and launch `pob2-i18n.exe` in the root folder.
3. Open **Options → Language** to switch between `繁體中文`, `简体中文`, and `English`.

## Compatibility

Translation is applied only when rendering UI controls, tooltips, dropdowns,
items, skills, passives, and stats. Saved builds (`.xml`), import/export share
codes, trade queries, and calculation internals remain in English so builds stay
compatible with upstream Path of Building 2.

Untranslated entries fall back to English automatically. Traditional Chinese
(`zh_TW`) coverage is mostly complete; Simplified Chinese (`zh_CN`) currently has
partial UI coverage and continues to be filled in over time.

## Editing or Adding Translations

Translation sources are standard gettext `.po` files under
`locale/<locale>/LC_MESSAGES/`:

- `pob.po` — menus, buttons, dialogs, options, tooltips
- `items.po` — item bases and unique names
- `skills.po` — skill and support gem names
- `passives.po` — passive tree nodes
- `stats.po` — modifier descriptions

After editing a `.po` file, recompile the corresponding Lua table under
`src/Data/Lang/<locale>/`:

```bash
python3 scripts/compile-lang.py locale/zh_TW/LC_MESSAGES/pob.po src/Data/Lang/zh_TW/pob.lua
```

See [scripts/README.md](scripts/README.md) for other helper scripts.

## License

MIT — same as upstream [PathOfBuildingCommunity/PathOfBuilding-PoE2](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2). See [LICENSE.md](LICENSE.md).

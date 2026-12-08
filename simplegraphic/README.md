# SimpleGraphic C++ Patch Reference

Modified files from
[PathOfBuildingCommunity/PathOfBuilding-SimpleGraphic](https://github.com/PathOfBuildingCommunity/PathOfBuilding-SimpleGraphic)
rebased onto `v2.5.6` (`421d188`):

| File | Purpose |
|---|---|
| `ui_main.cpp` / `ui_main.h` | Forward Unicode characters (`WM_CHAR`) as UTF-8 to Lua `OnChar` so CJK text can be typed into edit and dropdown inputs. |
| `engine/render/r_font.cpp` / `r_font.h` | FreeType/fallback glyph lookup using `UnicodeFallback.tgf` (`NotoSansCJKtc-Regular.otf`) when base bitmap fonts lack glyphs. |
| `engine/render/r_texture.cpp` | Base `v2.5.6` texture support companion file. |

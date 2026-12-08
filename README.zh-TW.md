# Path of Building 2 — 多語言版 (pob2-i18n)

[English README](README.md)

這是 [PathOfBuildingCommunity/PathOfBuilding-PoE2](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2)
的非官方多語言分支，目前版本 `0.23.1-i1`（基準對齊官方 `v0.23.1` / `85a2b8dbe`）。主要加入繁體中文、
簡體中文與英文的即時語系切換、中文字型（`NotoSansCJKtc-Regular.otf`）以及視窗內的
中文輸入與搜尋支援。

> 若只需純英文原版，請直接使用官方專案：
> https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2

![繁體中文介面預覽](docs/assets/pob2-i18n.png)

## 使用方式（Windows）

1. 到 [Releases](../../releases) 下載最新免安裝壓縮包。
2. 解壓縮後，直接執行主目錄裡的 `pob2-i18n.exe`。
3. 需要切換顯示語言時，打開「選項（Options）→ Language」，可在繁體中文、簡體中文與 English 之間切換。

## 與原版相容性

所有中文化只套用在畫面顯示層：

- 介面文字、物品／技能／天賦名稱與詞綴說明會依所選語言顯示。
- 構築存檔（`.xml`）、匯入／匯出分享代碼、交易搜尋字串與內部傷害計算都維持原版英文，可直接與英文原版或線上工具互通。
- 尚未翻譯的詞條會自動顯示英文原文。目前繁體中文（`zh_TW`）涵蓋較完整，簡體中文（`zh_CN`）先保留基礎介面翻譯，後續可再逐步補齊。

## 修改或新增翻譯

翻譯原文與譯文都放在 `locale/<語系>/LC_MESSAGES/` 的 `.po` 純文字檔中，不需修改 Lua 程式碼：

- `pob.po`：介面選單、按鈕、設定與提示框
- `items.po`：物品基底與傳奇名稱
- `skills.po`：技能與輔助寶石名稱
- `passives.po`：天賦樹節點名稱
- `stats.po`：詞綴與屬性敘述

修改 `.po` 後，執行編譯腳本更新 `src/Data/Lang/<語系>/` 底下的對應 `.lua` 對照表即可：

```bash
python3 scripts/compile-lang.py locale/zh_TW/LC_MESSAGES/pob.po src/Data/Lang/zh_TW/pob.lua
```

若要新增其他語系（例如 `ja`、`ko`），複製一份 `locale/zh_TW/LC_MESSAGES/*.po` 修改後編譯即可；更多批次匯出與檢查腳本見 [scripts/README.md](scripts/README.md)。

## 授權

與原專案相同採 MIT 授權，見 [LICENSE.md](LICENSE.md)。

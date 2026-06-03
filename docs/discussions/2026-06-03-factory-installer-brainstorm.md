# 討論記錄：factory 接入自動化腳本 brainstorm

- 日期：2026-06-03
- 產出規格：`docs/superpowers/specs/2026-06-03-factory-installer-design.md`

## 背景

使用者依序詢問：專案開發進度 → 工廠適用範圍 → 如何接上工廠 → 希望把接入步驟自動化。確認目標情境為「另一個獨立 repo」後，進入 brainstorming。

## 釐清問答（一次一題）

| 問題 | 決定 |
|---|---|
| 腳本語言（PowerShell / Python / 兩者） | **Python**（跨平台、stdlib 零依賴） |
| factory-config 產生方式（互動問答 / 自動偵測 / 純範本） | **互動問答** |
| 安裝層級（專案 / user / 兩者） | **專案層級** |
| 既有檔衝突處理（智慧合併 / 備份覆寫 / 偵測即停） | **智慧合併 + 冪等** |
| 腳本結構（單檔純函式+測試 A / 模組化 B / 無測試 C） | **取向 A** |

## 設計重點

- `scripts/install_factory.py`（互動 CLI + 純函式）+ `scripts/test_install_factory.py`（unittest）。
- 旗標：`--dry-run`、`--verify`、`--yes`。
- 測試重點為純函式：`build_factory_config`、`merge_settings`、`upsert_factory_config_block`、`gitignore_ensure`、`merge_precommit`。

## 過程中的實機發現（重要）

寫 spec 檔時被工廠的邊界 hook 擋下：`.factory/active-agent.json` 殘留了前次測試的 `backend-builder` restricted 狀態，hook 拿**絕對路徑**去比對相對 glob `examples/sample-app/src/api/**`，比不中→deny。

- 印證了上游 spec §10 與乾跑記錄標注的「實機路徑比對未驗證」風險，且這次方向為「誤擋」（fail-closed 在絕對路徑下會擋掉本不該擋的寫入）。
- 處置：依協定刪除殘留 `active-agent.json`（鏈結束本應刪除）。
- 後續：已在 installer spec §10 註記，建議實作 installer 時順手修正 boundary-check 的 glob 比對（同時支援絕對/相對路徑）。

## 實作摘要（2026-06-03 執行完成）

依 `docs/superpowers/plans/2026-06-03-factory-installer.md` 以 TDD 逐 Task 實作，全部 8 個 Task 完成：

- **Task 1**：`boundary-check.js` 新增 `toRelativePosix(filePath, baseDir)`，`checkBoundary` 接受第三參數 `baseDir`（CLI 傳 `process.cwd()`），比對前把絕對路徑正規化為相對 posix。boundary 測試由 14 → **18 個**（追加 2 個 `toRelativePosix` + 2 個絕對路徑 `checkBoundary` 案例），全數 PASS。
- **Task 2–5**：`scripts/install_factory.py` 五個純函式（`build_factory_config`、`merge_settings`、`upsert_factory_config_block`、`gitignore_ensure`、`merge_precommit`）+ `LANG_COMMANDS` 查表；`scripts/test_install_factory.py` 共 **14 個 unittest** 全數 PASS。
- **Task 6**：互動殼（`prompt_answers`/`_ask`/`_ask_choice`）、`apply`、`main`、CLI 旗標 `--dry-run`/`--verify`/`--yes`。dry-run 煙霧：印出完整動作計畫且**未寫任何檔**。
- **Task 7**：`--verify` 實作（工廠單元測試 + 絕對路徑邊界煙霧）。

**端到端驗證**（臨時 git repo，`--yes --verify`）：`.claude/`（agents/skills/hooks）、`settings.json`、`CLAUDE.md` factory-config、`.gitignore`、`.git/hooks/pre-commit` 七項齊備；工廠 hook 單元測試 **22/22 PASS**（boundary 18 + secrets-scan 4）；絕對路徑邊界煙霧 `deny=True allow=True -> OK`，確認 §3.1 修正生效。**冪等**重跑：PreToolUse hook、CLAUDE.md factory-config、gitignore、pre-commit secrets-scan 計數皆為 1，無疊加。

**對 plan 的偏離（已驗證）**：plan 中 `verify` 原寫 `node --test <目錄>`，在 Node v24 會把目錄當模組載入而失敗；改為在 Python 端列出 `*.test.js` 檔案清單明確傳給 `node --test`（跨版本穩定），符合 spec §10 意圖。另：以 `$env:TEMP`（8.3 短檔名）為目標時，`.resolve()` 展開長檔名與 node `process.cwd()` 短檔名不一致會使煙霧誤報 FAIL；改用長檔名目標路徑即 OK，屬測試環境 artifact，非 installer/hook 邏輯問題。

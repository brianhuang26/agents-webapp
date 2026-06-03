# 設計規格：factory 接入自動化腳本（factory-installer）

- 日期：2026-06-03
- 狀態：待使用者複審
- 相關討論：`docs/discussions/2026-06-03-factory-installer-brainstorm.md`
- 上游規格：`docs/superpowers/specs/2026-06-02-7-agent-software-factory-design.md`

## 1. 目標與範圍

提供一支 Python 腳本，把本 repo 的 7-agent 軟體工廠基礎設施**自動接入一個獨立的目標專案**：複製 agents/skill/hooks/settings、互動式產生該專案的 `factory-config`、安裝 pre-commit 密鑰 hook，並可選擇性驗證。

- **服務對象**：另一個獨立 git repo 的前後端分離 web app（後端 .NET/Java/Rust/Go/Python、前端 React/Angular）。
- **安裝層級**：專案層級（複製到目標專案 `.claude/`）。
- **附帶修正**：一併修正 `boundary-check.js` 的 glob 比對，使其支援絕對路徑 `file_path`（見 §3.1）——本次 brainstorm 實機踩到此 bug。
- **不在範圍**：user 層級（`~/.claude`）安裝；非 web 專案；其餘工廠邏輯修改。

## 2. 已確認的設計決策

| 決策點 | 結論 |
|---|---|
| 腳本語言 | Python（跨平台、stdlib 零依賴） |
| factory-config 產生方式 | 互動問答（每題有預設，`--yes` 全採預設） |
| 安裝層級 | 專案層級 |
| 既有檔衝突處理 | 智慧合併 + 冪等 |
| 腳本結構 | 單檔純函式 + 薄互動殼 + `unittest` 測試檔（取向 A） |
| 附帶修 hook bug | 是，納入本次（`boundary-check.js` glob 絕對路徑比對） |
| 命令預設表 | 採 §7 表（java=Maven、python=pytest+`python -m build`） |

## 3. 檔案與放置

- `scripts/install_factory.py` — 主腳本（互動 CLI + 純函式）。
- `scripts/test_install_factory.py` — `unittest`，零第三方依賴。
- **來源 of truth**：腳本以 `Path(__file__).resolve().parents[1] / ".claude"` 定位本 repo 的 `.claude/`；找不到即 fail loud（防止腳本被搬離 repo 後誤跑）。

## 3.1 附帶修正：boundary-check.js glob 比對（本 repo `.claude/hooks/`）

- **問題**：實機 PreToolUse 事件的 `file_path` 是絕對路徑（如 `C:\Users\...\src\api\x.cs`），而 `allowedWriteGlobs` 是相對 glob（`src/api/**`），`globMatch` 用 `^...$` 完全比對→比不中→誤判。本次 brainstorm 寫 spec 時實際被誤擋。
- **修正**：新增純函式 `toRelativePosix(filePath, baseDir)`，把絕對路徑轉為相對 `baseDir` 的 posix 路徑（相對路徑維持原樣）；CLI 以 `process.cwd()` 為 `baseDir`，正規化後再交給既有 `globMatch` / `checkBoundary`。`checkBoundary` 對既有相對路徑輸入行為不變。
- **測試**：`boundary-check.test.js` 追加 Windows 絕對路徑與 posix 絕對路徑案例（命中/不命中各一）；既有 18 個工廠單元測試須全數仍 PASS。
- **同步**：本 repo 與目標專案安裝的是同一份修正後 `boundary-check.js`（installer 複製的即修正版）。

## 4. CLI 介面

```
python scripts/install_factory.py <target-project-path> [--dry-run] [--verify] [--yes]
```

- `<target-project-path>`：目標專案根（必填）。
- `--dry-run`：只印動作計畫，不寫任何檔。
- `--verify`：安裝後跑 `node --test` 與邊界煙霧測試。
- `--yes`：互動問答全部採用預設值。

## 5. 執行流程

1. **前置檢查**：目標路徑存在；是否 git repo（否→警告 pre-commit hook 略過，其餘續行）；是否有 `node`（否→警告 hook 執行期需要）。
2. **互動問答** → 組出 factory-config（見 §7）。
3. **產生動作計畫**（要複製哪些檔、寫哪些區塊）。
4. `--dry-run`：印計畫後結束。否則整理好計畫後**最後一次性套用**（中途中斷不留半套）。
5. 套用順序：複製 agents/skill/hooks → 智慧合併 `settings.json` → upsert `CLAUDE.md` 的 factory-config 區塊 → 冪等補 `.gitignore` → 安裝/合併 `.git/hooks/pre-commit`。
6. `--verify`：跑驗證並回報。
7. 印總結與下一步提示。

## 6. 純函式（可單測，測試重點）

| 函式 | 職責 | 冪等保證 |
|---|---|---|
| `build_factory_config(answers) -> str` | 由答案組 YAML 區塊字串 | — |
| `merge_settings(existing, factory_hook) -> dict` | 在 `hooks.PreToolUse` 補邊界 hook，保留既有設定 | 同 command 已存在則不重複加 |
| `upsert_factory_config_block(claude_md, block) -> str` | 插入或替換 fenced `# factory-config` 區塊 | 重跑替換而非疊加 |
| `gitignore_ensure(text, entries) -> str` | 補 `.factory/`、`node_modules/` | 已存在不重加 |
| `merge_precommit(existing, line) -> str` | 在既有 pre-commit 追加 secrets-scan 呼叫 | 已含則不動 |

互動 IO 與實際檔案複製為薄殼，不納入單測。

## 7. 互動問答欄位

每題有預設，Enter 接受；`--yes` 全採預設。`lang` 決定 test/build 命令預設（查表，由 code 決定而非詢問）：

| 欄位 | 預設 | 備註 |
|---|---|---|
| `backend.paths` | `src/api/**` | 可逗號分隔多個 |
| `backend.lang` | 選單 `dotnet/java/rust/go/python` | 決定下列命令預設 |
| `backend.test` / `.build` | dotnet→`dotnet test`/`dotnet build`；go→`go test ./...`/`go build ./...`；rust→`cargo test`/`cargo build`；python→`pytest`/`python -m build`；java→`mvn test`/`mvn package` | 可覆寫 |
| `frontend.paths` | `web/**` | |
| `frontend.framework` | `react/angular` | |
| `frontend.test` / `.build` | `npm test` / `npm run build` | |
| `test.paths` | `tests/**`, `**/*.test.*` | Test Verifier 可寫範圍 |

## 8. 智慧合併與冪等

- **settings.json**：讀既有 JSON（無則 `{}`）；確保存在 `matcher: "Edit|Write|NotebookEdit"` 且 command 含 `boundary-check.js` 的 PreToolUse hook；其餘既有 hook/設定原封保留；同 command 已存在→跳過。
- **agents/skill/hooks 檔**：覆寫為工廠標準版（工廠擁有的檔）。dry-run 逐一列出將覆寫項。
- **CLAUDE.md**：無則建立；有則 upsert factory-config 區塊（以 fence 內 `# factory-config` 標記偵測），不動其他內容。
- **pre-commit**：不存在→寫入；存在但無 secrets-scan→追加一行；已含→跳過。**絕不覆蓋既有 pre-commit。**

## 9. 錯誤處理（Rule 12 fail loud）

- 目標路徑不存在、來源 `.claude/` 找不到 → 非零退出、明確訊息。
- 非 git repo → 警告並略過 pre-commit，其餘續行。
- 套用階段任何寫入失敗 → 停止並回報已完成/未完成項，不靜默。

## 10. `--verify` 內容

1. `node --test <target>/.claude/hooks/test/`（應 18/18 PASS）。
2. 邊界煙霧：寫一個 restricted `active-agent.json`，餵越界/合規 JSON，確認 deny/allow。
3. 確認 §3.1 修正生效：以**絕對路徑**的 `file_path` 餵越界/合規 JSON，確認 deny/allow 正確（驗證絕對路徑比對已修）。

## 11. 成功標準

1. 對一個乾淨目標專案執行後，`.claude/` 基礎設施齊備、`CLAUDE.md` 含正確 factory-config、pre-commit hook 已裝。
2. 對已含部分設定的專案重跑（冪等）：不重複 hook、不疊加 factory-config 區塊、不覆蓋既有 pre-commit。
3. `--dry-run` 完整列出動作且不寫任何檔。
4. 純函式單測全數 PASS。
5. `--verify` 能跑通工廠單元測試與邊界煙霧。
6. `boundary-check.js` 對絕對路徑 `file_path` 能正確比對相對 glob；既有 18 個工廠單元測試不破，並新增絕對路徑案例。

## 12. 已知限制

- 不處理 user 層級安裝（明確不在範圍）。
- agents/skill/hooks 採覆寫策略；若目標專案自訂過同名檔會被工廠版取代（dry-run 會先列出）。
- 邊界 hook 的絕對路徑比對 bug 已於本次 §3.1 修正；其餘工廠邏輯不在本次調整範圍。

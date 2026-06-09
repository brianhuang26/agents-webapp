# 7-Agent 軟體工廠 — 專案使用手冊

一套可**接入任意獨立專案**的多 agent 自動化開發流程。使用者一次啟動，整條鏈（研究 → 故事 → 規格 → 後端 → 前端 → 測試 → 驗證）自動跨步執行，只在 **規格核准** 與 **PR 審查** 兩個高風險點暫停等待人類。

> 適用對象：前後端分離的多語言 web app（後端 .NET / Java / Rust / Go / Python；前端 React / Angular）。
> 不在範圍：純 library / CLI / 資料管線 / ML 等非 web 專案。

---

## 目錄

1. [系統需求](#系統需求)
2. [架構總覽](#架構總覽)
3. [快速開始：把工廠接入你的專案](#快速開始把工廠接入你的專案)
4. [`factory-config` 設定區塊](#factory-config-設定區塊)
5. [在目標專案使用工廠](#在目標專案使用工廠)
6. [安裝器（`install_factory.py`）詳解](#安裝器install_factorypy-詳解)
7. [邊界與安全機制](#邊界與安全機制)
8. [本 repo 開發](#本-repo-開發)
9. [疑難排解](#疑難排解)
10. [目錄結構](#目錄結構)
11. [已知限制](#已知限制)

---

## 系統需求

| 工具 | 用途 | 必要性 |
|---|---|---|
| **Claude Code** | 執行 agent / skill / hook | 必要 |
| **Node.js**（建議 v18+） | 跑 `boundary-check.js`、`secrets-scan.js` hook | 必要（hook 執行期） |
| **Python 3** | 跑安裝器 `install_factory.py`（stdlib 零依賴） | 安裝時需要 |
| **git** | 安裝 pre-commit hook、版本控制 | 建議（非 git repo 會略過 pre-commit） |

---

## 架構總覽

工廠由四個部分組成：

```
┌─────────────────────────────────────────────────────────────┐
│  factory-orchestrator (skill)  ── 主 session 依序派工         │
└─────────────────────────────────────────────────────────────┘
        │ 一次啟動「做 XX 功能」後自動驅動 7 個 subagent
        ▼
  1 Researcher → 2 Story → 3 Spec ─⏸GATE1─ 4 Backend → 5 Frontend
        → 6 Test Verifier → 7 Validator ─⏸GATE2
        │
        │ 所有交接走檔案，集中於 .factory/<feature-slug>/
        ▼
  research.md → story.md → spec.md → backend-summary.md → validation-report.md

  邊界強制：
    • PreToolUse boundary-check.js — 依當前 agent 檢查可寫路徑，越界即拒絕
    • pre-commit secrets-scan.js   — 提交前掃描密鑰樣式
```

### 7 個 Agent 名冊與權限

| # | Agent | 權限 | 職責 | 邊界 |
|---|---|---|---|---|
| 1 | **codebase-researcher** | 唯讀 | 探索現況、列相關檔案 / 既有模式 / 風險 | 只探索、不寫 |
| 2 | **story-writer** | 唯讀 | 構想 → 使用者故事 + 驗收標準 | 只讀 |
| 3 | **spec-writer** | 唯讀 | 故事 → 技術藍圖（資料模型 / API / 前端 / 測試） | 只讀 |
| 4 | **backend-builder** | Edit/Write/Bash | 實作 API / Service / migration / 單元測試 | **限後端路徑**；禁碰前端 |
| 5 | **frontend-builder** | Edit/Write/Bash | 實作 UI / 元件 / 測試 | **限前端路徑**；依後端摘要實作，不發明端點 |
| 6 | **test-verifier** | Read/Edit/Write(限測試檔)/Bash | 撰寫並執行驗收測試（黑箱），回報通過/失敗 | 只動測試檔 |
| 7 | **implementation-validator** | 唯讀 | 對照故事與規格稽核，產出分級報告 | **從不修改** |

### 兩個人類 Gate

- **GATE 1 — 規格核准**：spec-writer 產出 `spec.md` 後暫停，orchestrator 以摘要請你核准或要求修改。未核准不繼續。
- **GATE 2 — PR 審查**：validator 產出 `validation-report.md`（Critical / Important / Minor）後暫停，請你審查。

故事階段（agent 2）**不暫停**，但 `story.md` 留檔可回看。

---

## 快速開始：把工廠接入你的專案

### 一次性安裝（建議）

在本 repo 根目錄執行一次，讓 `install-factory` 指令在任何目錄都可用：

```bash
pip install -e .
```

安裝後，切換到目標專案目錄直接執行（不需指定路徑）：

```bash
# bash
cd <目標路徑>
install-factory --yes --verify --with-rules
```

```powershell
# PowerShell
cd <目標路徑>
install-factory --yes --verify --with-rules
```

或明確指定路徑（不切換目錄）：

```bash
install-factory <目標路徑> --yes --verify --with-rules
```

換新環境時重跑 `pip install -e .` 即可，無需其他設定。

### 不安裝、直接執行（舊方式）

在本 repo 根目錄執行，`<目標路徑>` 為你要接入工廠的另一個專案：

```bash
# bash
python scripts/install_factory.py <目標路徑> --yes --verify --with-rules
```

```powershell
# PowerShell
python scripts\install_factory.py <目標路徑> --yes --verify --with-rules
```

- `--yes`：互動問答全採預設值（先快速裝起來，之後再手動微調 `factory-config`）。
- `--verify`：安裝後跑工廠 hook 單元測試 + 絕對路徑邊界煙霧驗證。

**（可選，非安裝）** 只想先預覽會做哪些動作、**不實際寫任何檔**，才加 `--dry-run`。要真的安裝請用上面那條（不要帶 `--dry-run`）：

```bash
# bash — 只印 [plan]，不會複製檔案
python scripts/install_factory.py <目標路徑> --dry-run --yes --with-rules
```

```powershell
# PowerShell — 只印 [plan]，不會複製檔案
python scripts\install_factory.py <目標路徑> --dry-run --yes --with-rules
```

> 判斷口訣：輸出是 `[plan]` → 預覽、沒寫檔（有 `--dry-run`）；是 `[done]` → 已實際寫入。

安裝後，到**目標專案**開 Claude Code，直接說「做 XX 功能」即可啟動工廠。

---

## `factory-config` 設定區塊

工廠靠目標專案根目錄 `CLAUDE.md` 內的這段 fenced block 偵測技術棧、命令與可寫路徑。**缺少此區塊時 orchestrator 會 fail loud 並要求補上，不猜測。** 安裝器會自動產生 / 更新它。

````markdown
```yaml
# factory-config
backend:
  paths: [src/api/**]       # 可寫路徑（glob，相對專案根）
  lang: dotnet              # dotnet | java | rust | go | python
  test: "dotnet test"
  build: "dotnet build"
frontend:
  paths: [web/**]
  framework: react          # react | angular
  test: "npm test"
  build: "npm run build"
test:
  paths: ["tests/**", "**/*.test.*"]   # Test Verifier 可寫的測試檔 glob
```
````

### 欄位語意

| 欄位 | 用途 |
|---|---|
| `*.paths` | 對應 agent 的 `allowedWriteGlobs`，由 orchestrator 寫入 `.factory/active-agent.json`，邊界 hook 據此放行 / 拒絕 |
| `*.lang` / `*.framework` | 供 builder 選用慣例、檢視既有模式 |
| `*.test` / `*.build` | builder 與 Test Verifier 使用的**實際命令**（不得寫死在 agent） |
| `test.paths` | Test Verifier 啟用時可寫的測試檔 glob |

安裝時各語言的 test / build 預設命令（由安裝器查表決定，可覆寫）：

| lang | test | build |
|---|---|---|
| dotnet | `dotnet test` | `dotnet build` |
| go | `go test ./...` | `go build ./...` |
| rust | `cargo test` | `cargo build` |
| python | `pytest` | `python -m build` |
| java | `mvn test` | `mvn package` |

---

## 在目標專案使用工廠

1. 確認目標專案 `CLAUDE.md` 含 `factory-config`（安裝器已產生）。
2. 開 Claude Code，輸入需求，例如「做一個待辦清單的 CRUD API 與前端頁面」。
3. orchestrator 接手：
   - **Triage**：若是 trivial 變更（預估 < 1 檔、無 API / 資料模型變動，如改字串、修小 bug、文件），走 **fast-path**，直接小修、跑測試、回報，**不召喚 7 agent**。
   - 否則進入完整鏈，依序派工，於 GATE 1 / GATE 2 暫停等你。
4. 測試失敗時，orchestrator 依失敗歸屬（後端 / 前端）召回對應 builder 修復並重跑，**重試上限 3 次**；達上限仍失敗則 fail loud，列出未通過的驗收標準交還你。

### 狀態檔協定（邊界 hook 依賴）

orchestrator 每次派「會寫檔的 agent」前，先寫 `.factory/active-agent.json`：

```json
{ "agent": "backend-builder", "mode": "restricted", "allowedWriteGlobs": ["src/api/**"] }
```

- backend-builder → `backend.paths`；frontend-builder → `frontend.paths`；test-verifier → `test.paths`
- 派唯讀 agent 前寫 `{ "mode": "open" }`（或刪檔）放行
- 整條鏈結束時**刪除** `.factory/active-agent.json`

> ⚠️ 若工廠執行中斷，`.factory/active-agent.json` 可能殘留 restricted 狀態，導致後續寫入被誤擋。手動刪除該檔即可恢復。

---

## 安裝器（`install_factory.py`）詳解

### CLI

```
install-factory [target-project-path] [--dry-run] [--verify] [--yes]
```

| 旗標 | 說明 |
|---|---|
| `[target-project-path]` | 目標專案根（選填，預設為當前目錄） |
| `--dry-run` | 只印動作計畫，不寫任何檔 |
| `--verify` | 安裝後跑 `node --test` 工廠單元測試 + 絕對路徑邊界煙霧 |
| `--yes` | 互動問答全採預設 |
| `--with-rules` | 一併把本 repo 的工作規則（Part 0 + Rule 1–12）寫入目標 `CLAUDE.md`（預設不寫） |

### 互動問答（無 `--yes` 時）

依序詢問後端可寫路徑 / 語言 / test / build 命令、前端可寫路徑 / 框架 / test / build 命令、測試檔 glob，每題有預設值（Enter 接受）。`lang` 決定 test / build 預設（查表）。

### 安裝內容

1. 複製 `.claude/agents/`、`.claude/skills/`、`.claude/hooks/` 到目標專案（覆寫為工廠標準版）。
2. 智慧合併目標的 `.claude/settings.json`，補上 `PreToolUse` 邊界 hook（保留既有設定）。
3. upsert 目標 `CLAUDE.md` 的 `factory-config` 區塊（無則建立，有則替換而非疊加）。
4. 冪等補 `.gitignore`：`.factory/`、`node_modules/`。
5. 安裝 / 合併 `.git/hooks/pre-commit`（追加 secrets-scan 呼叫，**絕不覆蓋**既有 pre-commit）。
6. （僅 `--with-rules`）把工作規則以 `<!-- factory-rules:start/end -->` 標記區塊 upsert 進 `CLAUDE.md`（與 `factory-config` 並存，重跑替換不疊加）。

### 冪等性

可重複執行：不重複加 hook、不疊加 `factory-config` 區塊、不重複 gitignore 條目、不覆蓋既有 pre-commit。

### 錯誤處理（fail loud）

- 目標路徑不存在、找不到來源 `.claude/` → 非零退出並明確報錯。
- `--with-rules` 但找不到來源 `CLAUDE.md` → 非零退出並明確報錯。
- 目標非 git repo → 警告並略過 pre-commit，其餘續行。
- 找不到 `node` → 警告（hook 執行期需要）。

---

## 邊界與安全機制

### PreToolUse 邊界 hook（`boundary-check.js`）

subagent 只能限制「工具」不能限制「資料夾」，此 hook 補強這個不足：依 `.factory/active-agent.json` 的當前 agent，檢查 Edit / Write / NotebookEdit 的目標路徑是否落在 `allowedWriteGlobs`，越界即回 `deny`（例：backend-builder 試圖寫 `web/` → 拒絕）。

- 支援**絕對路徑** `file_path`：以 `process.cwd()` 為基準正規化為相對 posix 路徑後再比對相對 glob。
- `mode` 非 `restricted`（或無狀態檔）→ 一律放行；唯讀工具一律放行。

### pre-commit 密鑰掃描（`secrets-scan.js`）

提交前掃描密鑰樣式（AWS Access Key、私鑰標頭、通用 `api key` 賦值等），命中即阻擋提交。

---

## 本 repo 開發

```bash
# bash
# Node hook 測試（boundary-check + secrets-scan）
node --test ".claude/hooks/test/*.test.js"

# Python 安裝器純函式測試
cd scripts && python -m unittest test_install_factory
```

```powershell
# PowerShell
# Node hook 測試（boundary-check + secrets-scan）
node --test ".claude/hooks/test/*.test.js"

# Python 安裝器純函式測試
Set-Location scripts; python -m unittest test_install_factory
```

> 註：本機 Node v24 下 `node --test <目錄>` 會把目錄當模組載入而失敗，請用上面的 `*.test.js` glob 形式，或直接傳檔案路徑。

---

## 疑難排解

| 症狀 | 原因 / 處置 |
|---|---|
| `.claude/` 沒被複製過去 | 在非互動終端（如交給 Claude Code 代跑、或用管線）執行卻**沒加 `--yes`** → 問答階段無法讀輸入，安裝器會 fail loud（exit 2）。**加 `--yes`** 採用預設，或在互動終端執行 |
| orchestrator 啟動即停、要求補設定 | 目標 `CLAUDE.md` 缺 `factory-config` 區塊 → 重跑安裝器或手動補上 |
| 寫入被無故擋下 | `.factory/active-agent.json` 殘留 restricted 狀態 → 刪除該檔 |
| `--verify` 邊界煙霧誤報 FAIL（路徑含 `~1` 短檔名） | 8.3 短檔名與 `process.cwd()` 長檔名不一致的測試環境 artifact，非邏輯問題 → 改用長檔名目標路徑 |
| pre-commit 沒安裝 | 目標非 git repo → `git init` 後重跑安裝器 |
| hook 不執行 | 未安裝 Node.js → 安裝後重試 |

---

## 目錄結構

```
.claude/
  agents/                      # 7 個 subagent 定義
    codebase-researcher.md  story-writer.md  spec-writer.md
    backend-builder.md  frontend-builder.md  test-verifier.md
    implementation-validator.md
  skills/factory-orchestrator/SKILL.md   # 編排 skill
  hooks/
    boundary-check.js          # PreToolUse 邊界檢查
    secrets-scan.js            # pre-commit 密鑰掃描
    test/                      # hook 單元測試
  settings.json                # PreToolUse hook 接線
scripts/
  install_factory.py           # 接入安裝器
  test_install_factory.py      # 安裝器純函式測試
.factory/<feature-slug>/       # 執行期：每個功能的交接產物
docs/
  reference/factory-config.md  # 設定區塊規格
  superpowers/specs/           # 設計規格
  superpowers/plans/           # 實作計畫
  discussions/                 # 對話 / 執行紀錄
examples/sample-app/           # 端到端煙霧測試範例專案
```

---

## 已知限制

- **Token 預算**：7 次 agent 冷啟動在真實功能上可能突破 session 30,000 token 預算；以檔案式交接 + fast-path 緩解，orchestrator 在每個 gate 回報累計用量。
- **agent 沙箱非語言層保證**：folder 邊界靠 PreToolUse hook 補強，非真正的沙箱。
- **序列執行**：本版 agent 為序列，未並行化。
- **僅 web 專案**：非 web 型專案不在保證範圍。
- **安裝採覆寫策略**：`agents/skills/hooks` 為工廠擁有的檔，目標專案若自訂過同名檔會被工廠版取代（`--dry-run` 會先列出）。

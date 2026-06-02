# 設計規格：7-Agent 自動化軟體工廠

- 日期：2026-06-02
- 狀態：待使用者審查
- 相關討論：`docs/discussions/2026-06-02-7-agent-software-factory-evaluation.md`
- 來源啟發：https://www.blocktempo.com/claude-code-software-factory-7-agents/

## 1. 目標與範圍

在本 repo 建立一套**自動化的多 agent 軟體開發流程**：使用者一次啟動後，整條鏈（研究 → 故事 → 規格 → 後端 → 前端 → 測試 → 驗證）自動跨步執行，只在兩個高風險點暫停等待人類核准。

- **服務對象**：多語言 web app。後端 .NET / Java / Rust / Go / Python；前端 React / Angular。
- **採用方案**：忠實 7 agent（方案 A），由使用者明確選定。
- **不在範圍**：非 web 型專案（純 library、CLI、資料管線、ML）暫不保證適用；fast-path 之外的效能最佳化；agent 並行化（本版為序列）。

## 2. 已確認的設計決策

| 決策點 | 結論 |
|---|---|
| 自動化程度 | 保留關鍵 gate，其餘自動 |
| 人類 gate 數量 | 2 個：規格核准、PR 審查（故事階段自動帶過，產物留檔） |
| 啟動方式 | 單一啟動，之後全自動 |
| 目標技術棧 | 多語言 web app（.NET/Java/Rust/Go/Python + React/Angular） |
| 架構粒度 | 忠實 7 agent |
| Fast-path triage | 保留 |
| PreToolUse 邊界 hook | 保留 |
| 失敗重試上限 | N = 3 |

## 3. Agent 名冊與權限

| # | Agent | 工具權限 | 職責 | 邊界 |
|---|---|---|---|---|
| 1 | Codebase Researcher | Read, Grep, Glob（唯讀） | 寫碼前探索現況、列相關檔案/既有模式/風險/需更新的測試 | 只探索、不寫；發問勝於假設 |
| 2 | Story Writer | 唯讀 | 將構想轉成使用者故事 + 驗收標準 + 邊界情況 + 不在範圍項 | 只讀 |
| 3 | Spec Writer | 唯讀 | 將故事轉成技術藍圖：資料模型變動、API 規格、前端變動、所需測試、風險、被改動檔案清單 | 只讀 |
| 4 | Backend Builder | Edit, Write, Bash | 實作 API / Service / DB migration / 背景任務 / 單元測試 | **限後端路徑**（專案宣告）；禁碰前端；禁發明新依賴 |
| 5 | Frontend Builder | Edit, Write, Bash | 實作 UI / 元件 / client hooks / 測試 | **限前端路徑**；依後端 API 摘要實作，不發明端點；API 形狀不符則回報而非自行修補 |
| 6 | Test Verifier | Read, Edit, Write（限測試檔）, Bash | 撰寫並執行驗收測試（外部黑箱，非單元測試），回報通過/失敗 | 只動測試檔 |
| 7 | Implementation Validator | Read, Grep, Glob（唯讀） | 對照故事與規格稽核：缺漏驗收標準、無測試的失敗路徑、安全（權限檢查、租戶隔離、密鑰外洩、錯誤外洩）、範圍外變動、模式不一致 | **從不修改**，只報告事實，附檔案路徑與行號 |

落地形式：`.claude/agents/*.md` 七個 subagent 定義（各自宣告 `tools`），加一個 `factory-orchestrator` skill 驅動主 session 依序派工。

## 4. 流程、Gate 與失敗迴圈

```
一次啟動：使用者輸入「做 XX 功能」→ factory-orchestrator
  [Triage] 先判規模；trivial → 走 fast-path（見 §7），跳過整鏈
  1 Researcher          → 寫 .factory/<feature>/research.md
  2 Story Writer        → 寫 story.md            （自動，不停）
  3 Spec Writer         → 寫 spec.md
        ⏸ GATE 1：規格核准（orchestrator 用 AskUserQuestion 呈現 spec）
  4 Backend Builder     → 改後端 + 寫 backend-summary.md
  5 Frontend Builder    → 讀 backend-summary.md、改前端
  6 Test Verifier       → 跑驗收測試
        └ 失敗 → 路由回對應 Builder 修 → 重跑
             （計數器 retries，上限 N=3；超過則停下、回報未通過項目，不再自動重試）
  7 Validator           → 寫 validation-report.md（Critical / Important / Minor）
        ⏸ GATE 2：PR 審查（呈現 validation-report 摘要）
```

- 故事階段（agent 2）的產物 `story.md` 仍留檔可回看，但**不暫停**。
- 失敗路由規則：Test Verifier 報告需標明失敗屬後端或前端，orchestrator 據此召回對應 Builder。
- 重試上限觸頂時，orchestrator 必須 **fail loud**（Rule 12）：明確列出仍失敗的驗收標準，交還人類。

## 5. 多語言支援：專案設定區塊

每個目標專案在自己的 `CLAUDE.md` 放一段 factory 設定，agent 據此偵測技術棧與命令，**不寫死**：

```yaml
# factory-config
backend:
  paths: [src/api]
  lang: dotnet            # dotnet | java | rust | go | python
  test: "dotnet test"
  build: "dotnet build"
frontend:
  paths: [web]
  framework: react        # react | angular
  test: "npm test"
  build: "npm run build"
```

- Builder 與 Test Verifier 讀此區塊決定要用哪個 test / build 命令、可寫哪些路徑。
- 缺少設定區塊時：orchestrator 在啟動時 fail loud，要求補上，而非猜測。

## 6. 檔案式交接（handoff）

所有 agent 間交接走檔案，集中於 `.factory/<feature-slug>/`：

```
research.md → story.md → spec.md → backend-summary.md → validation-report.md
```

理由：
1. **交接不失真**：下一個 agent 讀明確產物，而非依賴口頭摘要。
2. **可稽核**：每一步留痕，便於人類回看與 debug。
3. **省 token**：下一個 agent 只讀需要的檔，不繼承整段對話歷史（緩解方案 A 的冷啟動成本）。

## 7. 邊界強制與成本緩解

### 7.1 PreToolUse 邊界 hook
依當前作用中的 agent 檢查 Edit/Write 目標路徑；越界即拒絕（例：Backend Builder 試圖寫 `web/` → 拒絕）。補強 subagent「只能限工具、不能限資料夾」的不足。

### 7.2 pre-commit hook
提交前掃描密鑰樣式，命中即阻擋提交。

### 7.3 Fast-path triage
orchestrator 開頭判斷規模；trivial 變更（改字串、修小 bug、文件）走精簡路徑，不召喚 7 agent。呼應 CLAUDE.md「trivial 用判斷」與 Rule 6。判定標準需在實作時明確定義（例：預估改動 < 1 檔且無 API/資料模型變動）。

### 7.4 Token 守門（Rule 6 / Rule 12）
- 已知風險：7 次冷啟動在真實功能上**很可能突破 session 30,000 token 預算**。
- 緩解：檔案式交接 + fast-path。
- 守門：orchestrator 在每個 gate 回報累計 token；逼近 30,000 時 surface 警告，不靜默超支。

## 8. 檔案佈局（本 repo 產出物）

```
.claude/agents/
  codebase-researcher.md
  story-writer.md
  spec-writer.md
  backend-builder.md
  frontend-builder.md
  test-verifier.md
  implementation-validator.md
.claude/skills/factory-orchestrator/SKILL.md
.claude/hooks/
  pretooluse-boundary.*      # 邊界檢查
  pre-commit-secrets.*       # 密鑰掃描
.factory/<feature-slug>/     # 每個功能的交接產物（執行期產生）
docs/discussions/            # 對話記錄（CLAUDE.md Part 0）
docs/superpowers/specs/      # 本規格所在
```

## 9. 成功標準

1. 單一啟動後，orchestrator 能自動跑完 7 個 agent，只在 2 個 gate 暫停。
2. Backend Builder 無法寫入前端路徑（PreToolUse hook 實證阻擋）。
3. Test Verifier 失敗能自動路由回正確 Builder，且 3 次後 fail loud。
4. 多語言：至少在一個 .NET 後端 + 一個 React 前端的範例專案跑通。
5. Validator 產出分級報告且全程未修改任何檔案。
6. Trivial 變更走 fast-path，不召喚整鏈。
7. token 逼近預算時有明確警告。

## 10. 已知風險與待實作時釐清項

- **Token 預算衝突**（§7.4）：方案 A 的固有成本，已緩解但未消除。
- **Fast-path 判定門檻**：需在實作時定義可操作的規則。
- **PreToolUse hook 如何得知「當前 agent」**：需設計 orchestrator 與 hook 之間傳遞作用中 agent 身分的機制（例：暫存檔或環境變數）。
- **subagent 無法真正繼承 folder 沙箱**：本設計以 hook 補強，非語言層保證。
- **非 web 專案不在範圍**：未來若擴充需另設計。

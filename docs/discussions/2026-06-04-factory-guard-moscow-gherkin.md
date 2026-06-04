# Factory 工作流強化討論 — research Guard / MoSCoW / Gherkin

**日期：** 2026-06-04
**範圍：** agents-webapp 的 factory-orchestrator 與 7-agent 定義；末段在 OvertimeApp 做試跑驗證
**結論摘要：** 修補「codebase-researcher 被跳過」的防呆，並把 story.md 內容模型升級為「MoSCoW 標籤 + Gherkin Scenario」，且讓 MoSCoW 真正驅動 pipeline 通過語意。

---

## 1. 起因：codebase-researcher 被跳過

- 使用者發現 `OvertimeApp` 之前跑 factory 時，`.factory/overtime-mgmt/` 有 story/spec/backend-summary/validation-report，**獨缺 research.md**。
- 對照討論紀錄卻聲稱 step 1 有產出 research.md → 典型 **Rule 12（fail loud）違反**：文件聲稱有、實際對不上。
- 根因：流程沒有「research.md 必須存在才能繼續」的 guard；story-writer / spec-writer 也沒有前置檢查，可在無 research 基礎下硬跑。

## 2. 防呆 Guard（三層）

| 層 | 內容 |
|----|------|
| factory-orchestrator SKILL step 1 | 派完 codebase-researcher 後，確認 research.md 存在且非空才繼續，否則 fail loud |
| story-writer | 開始前確認 research.md，否則拒絕產出 |
| spec-writer | 開始前確認 research.md，否則拒絕產出 |

> 對應 commit：`7ac4a00`（SKILL guard）、`9b2b506`（spec/story guard）。

## 3. story-writer 討論：拒絕過度擴張

- 一度提出 4 項強化（research guard / 測試分層標記 / 技術決策移出 / Out-of-Scope 固定格式）。
- 切到 Opus 後重審，發現**「測試分層標記」與「技術決策移出」自相矛盾**（測試框架選擇本身就是技術決策，屬 spec）。依 Rule 7 不可兩者都收。
- **最終只做 research Guard（選項 A）**，其餘按 Rule 2 / Rule 3 收斂，不為「補強」而擴張。

## 4. MoSCoW 設計

- 現況：48 條 AC 一視同仁、全綠才放行，**pipeline 無優先級概念**。
- 決策過程：
  - 使用者一度提議 MoSCoW 獨立成 `moscow.md`。**否決**——優先級是「掛在每條 story 上的屬性」，獨立成檔會造成同步漂移（正是我們在修的那類 bug）、破壞單一來源、多一個必備檔即多一個失效面。
  - 定案：**MoSCoW 進 story.md 當標籤**（`[Must]`/`[Should]`/`[Could]`），頂部總表只是「視圖」，Won't = 既有「不在範圍內」清單。
- **讓標籤真正驅動 pipeline**（否則只是裝飾）：
  - test-verifier：完成判準改為「所有 Must 通過」；Should/Could 未過不阻斷，但必須在報告中分三區塊獨立列出（Rule 12）。
  - SKILL step 7：只有 Must 失敗進「修復→重試 3 次→fail loud」迴圈；Should/Could 原樣帶到 GATE 2。
  - SKILL step 9（GATE 2）：除 validation-report 外，明列未過的 Should/Could（標非阻斷、已知未完成）。

> 對應 commit：`f3f601e`（SKILL MoSCoW 語意）、`e385134`（agents Gherkin + MoSCoW）。

## 5. Gherkin 決策：放 story.md，不放 spec.md

- 使用者最初要求「spec-writer 用 Gherkin 寫 use case」。
- 釐清後**修正方向**：Gherkin（Given/When/Then）本質是「驗收標準」格式，而驗收標準屬 story.md。放 spec 會造成行為描述三份重複（story AC 表 + spec Gherkin + spec 路由散文）。
- 定案文件邊界：
  - **story.md** = User Story + MoSCoW + **Gherkin Scenario（取代 AC 表格）** + 不在範圍。
  - **spec.md** = 純技術（資料模型、路由 request/response 形狀、狀態碼、風險），用 `# AC-id` 回指 Scenario，**不複寫行為**。
  - Use Case 不另開章節——spec 的路由/流程規格已等同其技術落地。
- Gherkin 採**文件式**（不導入 pytest-bdd/behave 工具鏈）；Scenario 是 test-verifier 的 1:1 測試藍本。
- test-verifier 同步對齊：輸入改稱「Gherkin Scenario」、1 Scenario → 1 驗收測試、MoSCoW 讀自 Scenario 標題。

## 6. 範圍決定：只改 agents-webapp

- 使用者指示「兩邊不需要再同步，專注在此專案即可」。
- 故 §4~§5 的 MoSCoW/Gherkin 改動只進 agents-webapp；OvertimeApp 的 agent 定義停在「research guard + MoSCoW（無 Gherkin、無 pipeline 語意）」的部分同步狀態。

## 7. OvertimeApp 試跑驗證（research→story→spec）

- 由本 session 當 orchestrator 派工（subagent 用的是 agents-webapp 最新定義 → 產出即新格式）。
- 輸出寫入 `OvertimeApp/.factory/overtime-mgmt-trial/`，不覆蓋既有 overtime-mgmt。
- 驗證結果：
  - research Guard 生效（story/spec 都回報通過）。
  - story.md 出現 MoSCoW 總表 + 每條 US 標籤 + Gherkin Scenario（標 MoSCoW + `# AC-id`），48 AC 全覆蓋。
  - spec.md 純技術、用 `# AC-id` 回指、未複寫 Given/When/Then —— **story=行為 / spec=技術 邊界守住**。
  - SRS 的 JWT/localStorage 全改述為 Flask session/HttpOnly 可觀察行為。
- **附帶抓到真問題**：OvertimeApp 的 `CLAUDE.md` factory-config 已過時（dotnet/react/`src/api/**`/`web/**`），與實際 Flask（`app/**`、`app/templates/**`、`tests/**`、pytest）不符。spec 列為 **Important**，並改用實際 Flask 路徑標檔案歸屬。

## 8. 待處理 / Open items

1. OvertimeApp 的 factory-config 過時，建議修正成 Flask 實況（尚未做）。
2. OvertimeApp agent 定義與 agents-webapp 不同步（刻意，依使用者指示）。
3. E2E 測試需手動起 server + seed fixture，否則整批 skip（違反 Rule 12），屬 OvertimeApp 既有問題。
4. 試跑只到 GATE 1（spec），未跑 builder/test/validation；若續跑建議分新 session（token 已偏高）。

## 9. 本次 commit（agents-webapp，master）

| commit | 內容 |
|--------|------|
| `7ac4a00` | SKILL：research.md 存在性 guard |
| `c588fc7` | README：補 --with-rules 範例 |
| `9b2b506` | spec/story-writer：research.md 前置 Guard |
| `f3f601e` | SKILL：MoSCoW 驅動修復迴圈與 GATE 2 |
| `e385134` | agents：story 改 Gherkin Scenario + MoSCoW 標籤/分區 |

> 註：試跑產生的 `OvertimeApp/.factory/overtime-mgmt-trial/` 三份文件尚未 commit（屬 OvertimeApp repo，非 agents-webapp）。

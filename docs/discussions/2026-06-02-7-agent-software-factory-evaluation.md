# 評估：Claude Code「軟體工廠」7-Agent 工作流程

- 日期：2026-06-02
- 來源：https://www.blocktempo.com/claude-code-software-factory-7-agents/
- 任務：評估該文描述的 7 個 agent 代理工作流程是否值得在本專案採用

## 一、文章描述的工作流程摘要

七個專責代理人，各自「單一職責、乾淨上下文、嚴格邊界」：

1. Codebase Researcher（只讀）— 寫碼前探索現況、列風險清單
2. Story Writer（只讀）— 產出使用者故事與驗收標準 → 人類審核點 1
3. Spec Writer（只讀）— 轉成技術藍圖（資料模型/API/前端/測試/風險/檔案清單）→ 人類審核點 2
4. Backend Builder（只可改後端資料夾）— 實作 API/Service/Migration/單元測試
5. Frontend Builder（只可改前端資料夾）— 依後端 API 摘要實作 UI/元件/測試
6. Test Verifier（只可改測試檔）— 從外部寫驗收測試，回報通過/失敗
7. Implementation Validator（只讀）— 對照故事與簡報檢查落差，分 Critical/Important/Minor，只報告不修改 → 人類審核點 3（PR 審查）

配套：根目錄 CLAUDE.md（100-300 行永久事實）、context drift 防護、orchestrator skill、build-with-tests skill、pre-commit hook 防密鑰外洩。

## 二、優點（成立的部分）

- **上下文隔離**真實降低 context drift：每個 agent 冷啟動、職責窄，不互相污染。
- **權限邊界**把「後端弄壞前端」這類事故在工具層擋掉，而非靠提醒。
- **三個人類審核點把錯誤左移**：在 spec 核准階段抓出架構假設錯誤，遠比改了 10 個檔案後便宜。
- **驗收測試從外部黑箱驗證意圖**，而非綁實作細節（呼應本專案 Rule 9）。
- **Validator 只報告不修改**：偵測與修復分離，避免「自己改自己給過」。
- **知識資產化**：支付規則、元件模式、測試邊界沉澱成 agent，不困在個人身上。

## 三、疑慮與限制（需要打折的部分）

1. **Token / 成本與本專案 Rule 6 直接衝突**：7 個 agent 各自冷啟動、重複重讀程式碼庫，極易突破本專案「每任務 4,000 / 每 session 30,000 token」的預算。小功能用整條鏈是大材小用。
2. **交接是有損序列化點**：Frontend 只拿「後端 API 摘要」，摘要不全就出錯；story/spec 品質不夠時垃圾會沿鏈傳播。
3. **前後端硬切假設過強**：預設乾淨的 backend/ frontend 資料夾分離。對 monorepo、全端框架（Next.js server components）、共享型別、需 FE/BE 協同變更的功能並不貼合；「後端先做、前端讀摘要」對共享型別很彆扭。
4. **大多為序列 + 人類 gate**：對 trivial 變更太慢（本專案也說 trivial 用判斷即可，不必整套）。
5. **編排與維護負擔**：orchestrator + build-with-tests + hooks 都要養。文章「週末 2-3 小時建好」偏樂觀，debug 整條鏈的時間沒算進去。
6. **失敗迭代迴圈未明確**：失敗→修→重驗的收斂條件、放棄門檻沒定義，可能無限迴圈。
7. **安全檢查放在最後太晚**：租戶隔離、密鑰外洩在 Validator 才查；部分應前移到 spec/build 階段。
8. **行銷語氣**：「零機率互相干擾」誇大——共享 DB schema、共享型別、共享 config 仍耦合，資料夾權限 ≠ 真隔離。
9. **適用面窄**：為「REST API + React 的 web app」量身打造；對 library、CLI、資料管線、ML 適用性低。

## 四、關鍵觀察：與本專案已安裝的 superpowers 高度重疊

本專案已安裝 superpowers，提供幾乎同構的流程：

- brainstorming ≈ Story Writer + Spec Writer（含人類審核 gate）
- writing-plans ≈ Spec Writer 的技術藍圖
- subagent-driven-development / dispatching-parallel-agents ≈ Backend/Frontend Builder
- test-driven-development ≈ Test Verifier
- requesting-code-review ≈ Implementation Validator

→ 文章的「7-agent factory」對本專案而言**多半不是新東西**，而是把既有 superpowers 流程用固定角色與資料夾權限重新封裝。真正值得借鏡的增量是：**folder-scoped 權限邊界**、**Validator 只讀不改**、**pre-commit 防密鑰 hook**。

## 五、結論建議

- 模式整體**健全且方向正確**（左移錯誤、角色專責、人類 gate），但**對本專案多屬重複造輪**。
- 若要採用，建議**不要照搬 7 個 agent**，而是挑增量價值：權限邊界、唯讀 validator、pre-commit hook，疊加在既有 superpowers 流程上。
- 待確認：使用者是想（A）純評估、（B）為本專案設計改造版工作流程、還是（C）原樣照建。

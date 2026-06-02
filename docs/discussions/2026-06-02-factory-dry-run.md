# 乾跑記錄：7-Agent 軟體工廠（Task 17 Step 5）

- 日期：2026-06-02
- 對象：`examples/sample-app`（factory-config：後端 `src/api/**`、前端 `web/**`、測試 `tests/**` 與 `**/*.test.*`）
- 工具：`examples/factory-dry-run.js`（可重現，於 repo 根 `node examples/factory-dry-run.js`）

## 機械式乾跑結果：pass 12 / fail 0

依 orchestrator 狀態檔協定走完整序列，逐步驗證邊界 hook：

| 階段 | 驗證 | 結果 |
|---|---|---|
| 唯讀（researcher/validator，mode=open） | 任何寫入放行 | ✅ |
| backend-builder（restricted） | 寫後端 allow、寫前端 deny、寫測試 deny | ✅ |
| frontend-builder（restricted） | 寫前端 allow、寫後端 deny | ✅ |
| test-verifier（restricted） | 寫 tests/** 與 *.test.* allow、寫後端源碼 deny | ✅ |
| 鏈結束（state=null） | 任何寫入放行（不影響平常操作） | ✅ |
| 前置檢查 | sample-app 偵測到 factory-config；空專案偵測不到（應 fail loud） | ✅ |

## 覆蓋範圍說明（誠實邊界）
- **已機械驗證**：跨整個 agent 序列的「資料夾邊界強制」與「factory-config 偵測」——這是工廠最關鍵的安全屬性。
- **未以實機跑過**：實際派 7 個 subagent 建一個真實 .NET+React 功能、GATE 1/2 的互動暫停、失敗重試第 3 次 fail-loud。這些屬 orchestrator 的 LLM 行為，已對照 `SKILL.md` 邏輯確認（步驟 4/9 用 AskUserQuestion、步驟 7 retries 上限 3）。
- `factory-orchestrator` skill 現已註冊為可呼叫，使用者可隨時對任一含 factory-config 的真實專案做完整實機運行。

## 結論
工廠的核心安全契約（邊界隔離）在完整序列上機械驗證通過。基礎設施可交付。

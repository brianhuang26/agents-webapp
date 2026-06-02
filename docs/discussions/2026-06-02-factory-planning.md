# 規劃記錄：7-Agent 軟體工廠實作計畫

- 日期：2026-06-02
- 對應 spec：`docs/superpowers/specs/2026-06-02-7-agent-software-factory-design.md`
- 對應計畫：`docs/superpowers/plans/2026-06-02-7-agent-software-factory.md`

## 規劃期的關鍵實作判斷

1. **hook 語言選 Node.js**：前端為 React/Angular，node 必在；跨平台（Windows），可用內建 `node --test` 做 TDD，零額外依賴。
2. **「當前 agent」身分機制**（解 spec §10 開放項）：orchestrator 在派工每個會寫檔的 agent 前，寫 `.factory/active-agent.json`（`agent` / `mode` / `allowedWriteGlobs`）；PreToolUse hook 讀它判斷。無檔或 `mode!=restricted` 一律放行 → 不影響平常非工廠操作；agent 序列執行，狀態檔無競爭。
3. **commit 失敗掃描走 git pre-commit hook**（非 settings.json），邊界檢查走 settings.json 的 PreToolUse。
4. **非 git repo**：Task 1 加 `git init`，使 commit 步驟可運作；不納版控者把 commit 當 checkpoint。

## 計畫結構（6 phase + self-review）
- Phase 0 骨架；Phase 1 邊界 hook（TDD）；Phase 2 密鑰 hook（TDD）；Phase 3 factory-config + 接線；Phase 4 七個 subagent；Phase 5 orchestrator skill；Phase 6 端到端煙霧驗證。

## 待執行決策
- 執行方式：Subagent-Driven（推薦）vs Inline Execution，等使用者選擇。

---
name: factory-orchestrator
description: 一次啟動後自動編排 7-agent 軟體工廠（研究→故事→規格→後端→前端→測試→驗證），只在規格與 PR 兩個 gate 暫停。當使用者要求「做 XX 功能」且專案含 factory-config 時使用。
---

# Factory Orchestrator

一次啟動後，自動依序驅動 7 個 agent，只在 GATE 1（規格）與 GATE 2（PR）暫停。

## 前置檢查
1. 讀目標專案 CLAUDE.md 的 `factory-config`（見 docs/reference/factory-config.md）。**缺少則停下並要求補上，不猜測。**
2. 建立功能目錄：`<feature-dir> = .factory/<feature-slug>/`（slug 取自需求）。

## Triage（fast-path）
評估規模。若為 trivial（預估改動 < 1 檔，且無 API/資料模型變動，例：改字串、修小 bug、文件），**不召喚 7 agent**：直接小幅修改、跑相關測試、回報，結束。否則進入完整鏈。

## 狀態檔協定（邊界 hook 依賴）
每次派工「會寫檔的 agent」前，先寫 `.factory/active-agent.json`：
```json
{ "agent": "<name>", "mode": "restricted", "allowedWriteGlobs": ["<globs>"] }
```
- backend-builder → `backend.paths`
- frontend-builder → `frontend.paths`
- test-verifier → `test.paths`
派工「唯讀 agent」前，寫 `{ "mode": "open" }`（或刪除檔案）以放行。整條鏈結束時刪除 `.factory/active-agent.json`。

## 流程
1. 寫 active-agent=open → 派 **codebase-researcher** → 將回傳寫 `<feature-dir>/research.md`。
   - **Guard**：派工後必須確認 `research.md` 已存在且非空。若不存在或為空 → **fail loud**：停止，明列原因，不得繼續 step 2。
2. 派 **story-writer** → 寫 `story.md`。（自動，不暫停。）
3. 派 **spec-writer** → 寫 `spec.md`。
4. **⏸ GATE 1：規格核准** — 用 AskUserQuestion 呈現 spec.md 摘要，請使用者核准/要求修改。未核准不得繼續。
5. 寫 active-agent=backend-builder（restricted, backend.paths）→ 派 **backend-builder** → 確認 `backend-summary.md` 已產生。
6. 寫 active-agent=frontend-builder（restricted, frontend.paths）→ 派 **frontend-builder**。
7. 寫 active-agent=test-verifier（restricted, test.paths）→ 派 **test-verifier** → 取得通過/失敗（依 MoSCoW 分區）。
   - **僅 `Must` 失敗觸發修復迴圈**：依報告的「後端/前端」歸屬，重寫對應 active-agent 並召回該 builder 修復，再重派 test-verifier。
   - **retries 計數，上限 3**。達上限仍有 `Must` 失敗 → **fail loud**：停止，明列仍失敗的 `Must` 驗收標準，交還人類。
   - **`Should` / `Could` 失敗不進修復迴圈、不阻斷**：原樣保留，帶到 step 9（GATE 2）明確呈現，不得靜默吞掉（Rule 12）。
8. 寫 active-agent=open → 派 **implementation-validator** → 寫 `validation-report.md`。
8.5. **產生 README.md**（若根目錄尚未存在或內容為空）：
   - 依 `factory-config` 的 `lang`/`framework`、`build`/`test` 指令，以及 `spec.md` 的功能描述，自行撰寫根目錄 `README.md`。
   - 必含章節：**專案簡介、系統需求、安裝與建置、啟動方式、API/功能說明、測試、部署**。
   - 根目錄已有非空 README.md 時，改以 patch 方式補上缺失章節，不覆蓋現有內容。
9. **⏸ GATE 2：PR 審查** — 呈現 validation-report 摘要（Critical/Important/Minor），並 **一併列出 test-verifier 回報的未通過 `Should` / `Could` 驗收標準**（標明這些是非阻斷、已知未完成項），請使用者審查後決定是否接受或補做。
10. 刪除 `.factory/active-agent.json`。

## Token 守門（CLAUDE.md Rule 6 / Rule 12）
在每個 gate 回報目前累計用量估計。逼近 session 30,000 token 時，明確 surface 警告，不靜默超支。

## 紀錄
依 CLAUDE.md Part 0，將本次編排摘要追加到 `docs/discussions/`。

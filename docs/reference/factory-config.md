# factory-config 設定區塊

每個「目標專案」在其根目錄 `CLAUDE.md` 內放入下列 fenced block，工廠據此偵測技術棧、命令與可寫路徑。**缺少此區塊時 orchestrator 會 fail loud 並要求補上，不猜測。**

```yaml
# factory-config
backend:
  paths: [src/api]          # 可寫路徑（glob，相對專案根）
  lang: dotnet              # dotnet | java | rust | go | python
  test: "dotnet test"
  build: "dotnet build"
frontend:
  paths: [web]
  framework: react          # react | angular
  test: "npm test"
  build: "npm run build"
test:
  paths: ["**/*.test.*", "tests/**"]   # Test Verifier 可寫的測試檔 glob
```

## 欄位語意
- `*.paths`：對應 agent 的 `allowedWriteGlobs`，由 orchestrator 寫入 `.factory/active-agent.json`。
- `*.lang` / `*.framework`：供 builder 選用慣例與檢視既有模式。
- `*.test` / `*.build`：builder 與 Test Verifier 使用的實際命令，**不得寫死**。
- `test.paths`：Test Verifier 啟用時的可寫 glob。

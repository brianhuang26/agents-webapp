# 7-Agent 自動化軟體工廠 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在本 repo 建立一套自動化的 7-agent 軟體開發流程：使用者一次啟動後，研究→故事→規格→後端→前端→測試→驗證自動跨步執行，只在規格與 PR 兩個 gate 暫停。

**Architecture:** 7 個 `.claude/agents/*.md` subagent 定義（限工具）+ 一個 `factory-orchestrator` skill（驅動主 session 依序派工、寫 active-agent 狀態檔、處理 gate 與失敗迴圈）+ 兩個 Node.js hook（PreToolUse 邊界檢查、pre-commit 密鑰掃描）。agent 間以 `.factory/<feature>/` 下的 markdown 檔交接。

**Tech Stack:** Claude Code subagents / skills / hooks；Node.js（hook 與測試，使用內建 `node --test`）；Windows + PowerShell 環境。

---

## 前置說明

- **此資料夾非 git repo。** Task 1 會 `git init`，使後續 commit 步驟可運作。若你決定不納版控，把每個 commit 步驟當作「checkpoint」略過即可。
- **commit 訊息結尾**依環境慣例加上 `Co-Authored-By` 行（見各 commit 步驟）。
- code / 命令用英文；本檔說明用繁體中文（CLAUDE.md Part 0）。
- 所有路徑以本 repo 根 `C:\Users\brian\source\side_repos\agents` 為基準，計畫內用相對路徑與正斜線。

---

## 檔案結構（決策鎖定）

```
.claude/
  settings.json                         # hook 接線
  agents/
    codebase-researcher.md
    story-writer.md
    spec-writer.md
    backend-builder.md
    frontend-builder.md
    test-verifier.md
    implementation-validator.md
  skills/factory-orchestrator/SKILL.md  # 編排器
  hooks/
    boundary-check.js                   # PreToolUse：邊界檢查（純函式 + CLI）
    secrets-scan.js                     # pre-commit：密鑰掃描（純函式 + CLI）
    test/
      boundary-check.test.js
      secrets-scan.test.js
docs/
  reference/factory-config.md           # factory-config 設定區塊規格 + 範例
.factory/                               # 執行期交接產物（git 忽略）
.gitignore
```

責任邊界：
- **hooks/*.js**：純邏輯 + 薄 CLI 包裝，各自單一職責，可獨立測試。
- **agents/*.md**：每個一個角色，宣告 `tools`，互不引用內部細節。
- **SKILL.md**：唯一掌握「跨 agent 順序、gate、狀態檔、失敗迴圈、token 守門」的編排者。

---

## Phase 0 — 專案骨架

### Task 1: 初始化 repo 與目錄骨架

**Files:**
- Create: `.gitignore`
- Create: 目錄 `.claude/agents/`, `.claude/skills/factory-orchestrator/`, `.claude/hooks/test/`, `docs/reference/`

- [ ] **Step 1: 初始化 git**

Run:
```
git init
```
Expected: `Initialized empty Git repository ...`

- [ ] **Step 2: 建立目錄骨架**

Run (PowerShell):
```
New-Item -ItemType Directory -Force .claude/agents, .claude/skills/factory-orchestrator, .claude/hooks/test, docs/reference
```
Expected: 列出 4 個已建立目錄。

- [ ] **Step 3: 寫 `.gitignore`**

`.gitignore`:
```
# 工廠執行期交接產物
.factory/
# Node
node_modules/
```

- [ ] **Step 4: Commit**

```
git add .gitignore
git commit -m "chore: init repo structure for agent factory

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Phase 1 — 邊界檢查 hook（TDD）

`boundary-check.js` 匯出純函式 `checkBoundary(input, state)` 並提供 CLI：從 stdin 讀 PreToolUse 事件 JSON、從 `.factory/active-agent.json` 讀狀態、以 exit code + JSON 決定放行或拒絕。

`state` 形狀：
```json
{ "agent": "backend-builder", "mode": "restricted", "allowedWriteGlobs": ["src/api/**"] }
```
`input` 形狀（PreToolUse 事件節選）：
```json
{ "tool_name": "Edit", "tool_input": { "file_path": "web/App.tsx" } }
```

決策規則：
- `state` 為 null 或 `state.mode !== "restricted"` → 放行（不影響平常操作）。
- 唯讀工具（Read/Grep/Glob/Bash 等非寫入工具）→ 放行。
- 寫入工具（Edit/Write/NotebookEdit）：`file_path` 命中任一 `allowedWriteGlobs` → 放行；否則拒絕。

### Task 2: glob 比對純函式

**Files:**
- Create: `.claude/hooks/boundary-check.js`
- Test: `.claude/hooks/test/boundary-check.test.js`

- [ ] **Step 1: 寫失敗測試（globMatch）**

`.claude/hooks/test/boundary-check.test.js`:
```js
const { test } = require('node:test');
const assert = require('node:assert');
const { globMatch } = require('../boundary-check.js');

test('globMatch: ** 跨目錄', () => {
  assert.equal(globMatch('src/api/**', 'src/api/users/handler.cs'), true);
});

test('globMatch: 不符前綴', () => {
  assert.equal(globMatch('src/api/**', 'web/App.tsx'), false);
});

test('globMatch: 單層 * 不跨斜線', () => {
  assert.equal(globMatch('tests/*.test.js', 'tests/a.test.js'), true);
  assert.equal(globMatch('tests/*.test.js', 'tests/sub/a.test.js'), false);
});

test('globMatch: 反斜線正規化為斜線', () => {
  assert.equal(globMatch('src/api/**', 'src\\api\\x.go'), true);
});
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `node --test .claude/hooks/test/boundary-check.test.js`
Expected: FAIL，`Cannot find module '../boundary-check.js'`。

- [ ] **Step 3: 實作 globMatch**

`.claude/hooks/boundary-check.js`:
```js
'use strict';

function normalize(p) {
  return String(p).replace(/\\/g, '/');
}

// 將 glob 轉成 RegExp：** 跨目錄，* 不跨斜線
function globMatch(glob, filePath) {
  const g = normalize(glob);
  const f = normalize(filePath);
  let re = '';
  for (let i = 0; i < g.length; i++) {
    const c = g[i];
    if (c === '*') {
      if (g[i + 1] === '*') {
        re += '.*';
        i++;
        if (g[i + 1] === '/') i++; // 吞掉 **/ 的斜線，使其可比對零層
      } else {
        re += '[^/]*';
      }
    } else if ('\\^$+?.()|[]{}'.includes(c)) {
      re += '\\' + c;
    } else {
      re += c;
    }
  }
  return new RegExp('^' + re + '$').test(f);
}

module.exports = { globMatch };
```

- [ ] **Step 4: 跑測試確認通過**

Run: `node --test .claude/hooks/test/boundary-check.test.js`
Expected: PASS（4 tests）。

- [ ] **Step 5: Commit**

```
git add .claude/hooks/boundary-check.js .claude/hooks/test/boundary-check.test.js
git commit -m "feat(hooks): add glob matcher for boundary check

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

### Task 3: checkBoundary 決策函式

**Files:**
- Modify: `.claude/hooks/boundary-check.js`
- Test: `.claude/hooks/test/boundary-check.test.js`

- [ ] **Step 1: 追加失敗測試**

在 `.claude/hooks/test/boundary-check.test.js` 末尾追加：
```js
const { checkBoundary } = require('../boundary-check.js');

const beState = { agent: 'backend-builder', mode: 'restricted', allowedWriteGlobs: ['src/api/**'] };

test('checkBoundary: 無 state 放行', () => {
  assert.equal(checkBoundary({ tool_name: 'Edit', tool_input: { file_path: 'web/x.tsx' } }, null).allow, true);
});

test('checkBoundary: mode 非 restricted 放行', () => {
  const s = { agent: 'x', mode: 'open', allowedWriteGlobs: [] };
  assert.equal(checkBoundary({ tool_name: 'Write', tool_input: { file_path: 'web/x.tsx' } }, s).allow, true);
});

test('checkBoundary: 唯讀工具放行', () => {
  assert.equal(checkBoundary({ tool_name: 'Read', tool_input: { file_path: 'web/x.tsx' } }, beState).allow, true);
});

test('checkBoundary: 後端寫前端被拒', () => {
  const r = checkBoundary({ tool_name: 'Edit', tool_input: { file_path: 'web/App.tsx' } }, beState);
  assert.equal(r.allow, false);
  assert.match(r.reason, /backend-builder/);
});

test('checkBoundary: 後端寫後端放行', () => {
  assert.equal(checkBoundary({ tool_name: 'Edit', tool_input: { file_path: 'src/api/h.cs' } }, beState).allow, true);
});

test('checkBoundary: 寫入但無 file_path 視為拒絕', () => {
  assert.equal(checkBoundary({ tool_name: 'Write', tool_input: {} }, beState).allow, false);
});
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `node --test .claude/hooks/test/boundary-check.test.js`
Expected: FAIL，`checkBoundary is not a function`。

- [ ] **Step 3: 實作 checkBoundary**

在 `.claude/hooks/boundary-check.js` 的 `module.exports` 之前插入：
```js
const WRITE_TOOLS = new Set(['Edit', 'Write', 'NotebookEdit']);

function checkBoundary(input, state) {
  if (!state || state.mode !== 'restricted') return { allow: true, reason: 'unrestricted' };
  const tool = input && input.tool_name;
  if (!WRITE_TOOLS.has(tool)) return { allow: true, reason: 'read-only tool' };
  const filePath = input.tool_input && input.tool_input.file_path;
  if (!filePath) return { allow: false, reason: `${state.agent}: write without file_path` };
  const globs = state.allowedWriteGlobs || [];
  const ok = globs.some((g) => globMatch(g, filePath));
  return ok
    ? { allow: true, reason: 'within boundary' }
    : { allow: false, reason: `${state.agent} may not write ${filePath} (allowed: ${globs.join(', ')})` };
}
```
並把匯出改為：
```js
module.exports = { globMatch, checkBoundary };
```

- [ ] **Step 4: 跑測試確認通過**

Run: `node --test .claude/hooks/test/boundary-check.test.js`
Expected: PASS（全部）。

- [ ] **Step 5: Commit**

```
git add .claude/hooks/boundary-check.js .claude/hooks/test/boundary-check.test.js
git commit -m "feat(hooks): add checkBoundary decision logic

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

### Task 4: boundary-check CLI 包裝

PreToolUse hook 由 Claude Code 以 stdin 餵入事件 JSON。拒絕時輸出 `{ "hookSpecificOutput": { "hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "<reason>" } }` 並 exit 0（以 JSON 表達拒絕，避免把例外當成系統錯誤）。放行時 exit 0 無輸出。

**Files:**
- Modify: `.claude/hooks/boundary-check.js`
- Test: `.claude/hooks/test/boundary-check.test.js`

- [ ] **Step 1: 追加 CLI 渲染函式測試**

追加：
```js
const { renderDecision } = require('../boundary-check.js');

test('renderDecision: 放行回空字串', () => {
  assert.equal(renderDecision({ allow: true, reason: 'ok' }), '');
});

test('renderDecision: 拒絕回 deny JSON', () => {
  const out = JSON.parse(renderDecision({ allow: false, reason: 'nope' }));
  assert.equal(out.hookSpecificOutput.permissionDecision, 'deny');
  assert.equal(out.hookSpecificOutput.permissionDecisionReason, 'nope');
});
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `node --test .claude/hooks/test/boundary-check.test.js`
Expected: FAIL，`renderDecision is not a function`。

- [ ] **Step 3: 實作 renderDecision 與 CLI 主程式**

在 `boundary-check.js` 加入 `renderDecision`，更新匯出，並加上 `require.main` 主程式：
```js
function renderDecision(decision) {
  if (decision.allow) return '';
  return JSON.stringify({
    hookSpecificOutput: {
      hookEventName: 'PreToolUse',
      permissionDecision: 'deny',
      permissionDecisionReason: decision.reason,
    },
  });
}

function loadState() {
  const fs = require('fs');
  const path = require('path');
  const p = path.join(process.cwd(), '.factory', 'active-agent.json');
  try {
    return JSON.parse(fs.readFileSync(p, 'utf8'));
  } catch {
    return null;
  }
}

module.exports = { globMatch, checkBoundary, renderDecision };

if (require.main === module) {
  let raw = '';
  process.stdin.on('data', (c) => (raw += c));
  process.stdin.on('end', () => {
    let input;
    try {
      input = JSON.parse(raw || '{}');
    } catch {
      process.exit(0); // 解析失敗時不阻擋，避免誤殺
    }
    const decision = checkBoundary(input, loadState());
    const out = renderDecision(decision);
    if (out) process.stdout.write(out);
    process.exit(0);
  });
}
```
注意：`module.exports` 需移到此處（取代 Task 3 的匯出行），確保三個函式都匯出。

- [ ] **Step 4: 跑測試確認通過**

Run: `node --test .claude/hooks/test/boundary-check.test.js`
Expected: PASS（全部）。

- [ ] **Step 5: 端到端 CLI 煙霧測試**

Run (PowerShell)：
```
New-Item -ItemType Directory -Force .factory | Out-Null
'{ "agent": "backend-builder", "mode": "restricted", "allowedWriteGlobs": ["src/api/**"] }' | Set-Content .factory/active-agent.json
'{ "tool_name": "Edit", "tool_input": { "file_path": "web/App.tsx" } }' | node .claude/hooks/boundary-check.js
```
Expected: 印出含 `"permissionDecision":"deny"` 的 JSON。

接著驗證放行：
```
'{ "tool_name": "Edit", "tool_input": { "file_path": "src/api/h.cs" } }' | node .claude/hooks/boundary-check.js
```
Expected: 無輸出（放行）。清理：`Remove-Item .factory/active-agent.json`。

- [ ] **Step 6: Commit**

```
git add .claude/hooks/boundary-check.js .claude/hooks/test/boundary-check.test.js
git commit -m "feat(hooks): add boundary-check CLI for PreToolUse

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Phase 2 — 密鑰掃描 hook（TDD）

`secrets-scan.js` 匯出 `scanForSecrets(text)` 回傳命中陣列；CLI 掃描 staged 檔案內容，命中則 exit 1 阻擋 commit。

### Task 5: scanForSecrets 純函式

**Files:**
- Create: `.claude/hooks/secrets-scan.js`
- Test: `.claude/hooks/test/secrets-scan.test.js`

- [ ] **Step 1: 寫失敗測試**

`.claude/hooks/test/secrets-scan.test.js`:
```js
const { test } = require('node:test');
const assert = require('node:assert');
const { scanForSecrets } = require('../secrets-scan.js');

test('偵測 AWS Access Key', () => {
  const hits = scanForSecrets('aws_key = AKIAIOSFODNN7EXAMPLE');
  assert.equal(hits.length, 1);
  assert.equal(hits[0].rule, 'aws-access-key');
});

test('偵測私鑰標頭', () => {
  const hits = scanForSecrets('-----BEGIN RSA PRIVATE KEY-----');
  assert.equal(hits.some((h) => h.rule === 'private-key'), true);
});

test('偵測通用 api key 賦值', () => {
  const hits = scanForSecrets('const apiKey = "sk_live_abcd1234efgh5678ijkl"');
  assert.equal(hits.some((h) => h.rule === 'generic-secret-assignment'), true);
});

test('乾淨內容無命中', () => {
  assert.equal(scanForSecrets('const x = 1; // hello world').length, 0);
});
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `node --test .claude/hooks/test/secrets-scan.test.js`
Expected: FAIL，`Cannot find module '../secrets-scan.js'`。

- [ ] **Step 3: 實作 scanForSecrets**

`.claude/hooks/secrets-scan.js`:
```js
'use strict';

const RULES = [
  { rule: 'aws-access-key', re: /\bAKIA[0-9A-Z]{16}\b/ },
  { rule: 'private-key', re: /-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY-----/ },
  {
    rule: 'generic-secret-assignment',
    re: /(?:api[_-]?key|secret|token|password|passwd)\s*[:=]\s*['"][^'"\s]{12,}['"]/i,
  },
];

function scanForSecrets(text) {
  const hits = [];
  const lines = String(text).split(/\r?\n/);
  lines.forEach((line, idx) => {
    for (const { rule, re } of RULES) {
      if (re.test(line)) hits.push({ rule, line: idx + 1 });
    }
  });
  return hits;
}

module.exports = { scanForSecrets, RULES };
```

- [ ] **Step 4: 跑測試確認通過**

Run: `node --test .claude/hooks/test/secrets-scan.test.js`
Expected: PASS（4 tests）。

- [ ] **Step 5: Commit**

```
git add .claude/hooks/secrets-scan.js .claude/hooks/test/secrets-scan.test.js
git commit -m "feat(hooks): add scanForSecrets

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

### Task 6: 密鑰掃描 CLI（掃 staged 檔案）

**Files:**
- Modify: `.claude/hooks/secrets-scan.js`

- [ ] **Step 1: 加入 CLI 主程式**

在 `module.exports` 後追加：
```js
if (require.main === module) {
  const { execSync } = require('child_process');
  const fs = require('fs');
  let staged = [];
  try {
    staged = execSync('git diff --cached --name-only --diff-filter=ACM', { encoding: 'utf8' })
      .split(/\r?\n/)
      .filter(Boolean);
  } catch {
    process.exit(0); // 非 git 環境不阻擋
  }
  let bad = [];
  for (const file of staged) {
    let content = '';
    try {
      content = fs.readFileSync(file, 'utf8');
    } catch {
      continue;
    }
    for (const hit of scanForSecrets(content)) {
      bad.push(`${file}:${hit.line} [${hit.rule}]`);
    }
  }
  if (bad.length) {
    process.stderr.write('Potential secrets detected, commit blocked:\n' + bad.join('\n') + '\n');
    process.exit(1);
  }
  process.exit(0);
}
```

- [ ] **Step 2: 安裝為 git pre-commit hook**

`.git/hooks/pre-commit`（無副檔名）內容：
```sh
#!/bin/sh
node .claude/hooks/secrets-scan.js
```
Run (PowerShell) 建立：
```
Set-Content -Path .git/hooks/pre-commit -Value "#!/bin/sh`nnode .claude/hooks/secrets-scan.js"
```
（Windows 的 Git for Windows 會以內附 sh 執行此 hook。）

- [ ] **Step 3: 端到端煙霧測試**

Run (PowerShell)：
```
'aws_key = AKIAIOSFODNN7EXAMPLE' | Set-Content tmp-secret.txt
git add tmp-secret.txt
git commit -m "should be blocked"
```
Expected: commit 被擋，stderr 顯示 `tmp-secret.txt:1 [aws-access-key]`。清理：
```
git reset tmp-secret.txt; Remove-Item tmp-secret.txt
```

- [ ] **Step 4: Commit hook 程式**

```
git add .claude/hooks/secrets-scan.js
git commit -m "feat(hooks): add pre-commit secrets CLI and installer

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Phase 3 — factory-config 規格與接線

### Task 7: factory-config 參考文件

**Files:**
- Create: `docs/reference/factory-config.md`

- [ ] **Step 1: 寫參考文件**

`docs/reference/factory-config.md`:
````markdown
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
````

- [ ] **Step 2: Commit**

```
git add docs/reference/factory-config.md
git commit -m "docs: add factory-config reference

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

### Task 8: Claude Code hook 接線

**Files:**
- Create: `.claude/settings.json`

- [ ] **Step 1: 寫 settings.json**

`.claude/settings.json`:
```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Edit|Write|NotebookEdit",
        "hooks": [
          { "type": "command", "command": "node .claude/hooks/boundary-check.js" }
        ]
      }
    ]
  }
}
```
說明：pre-commit 密鑰掃描走 git hook（Task 6），不在此檔；此檔僅接 PreToolUse 邊界檢查。

- [ ] **Step 2: 驗證 JSON 合法**

Run: `node -e "JSON.parse(require('fs').readFileSync('.claude/settings.json','utf8')); console.log('ok')"`
Expected: `ok`。

- [ ] **Step 3: Commit**

```
git add .claude/settings.json
git commit -m "chore: wire PreToolUse boundary hook

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Phase 4 — 7 個 subagent 定義

每個 agent 為 `.claude/agents/<name>.md`，frontmatter 含 `name`、`description`、`tools`。body 為角色指示。交接一律讀/寫 `.factory/<feature-slug>/` 下檔案，路徑由 orchestrator 在 prompt 中提供。

### Task 9: Codebase Researcher

**Files:**
- Create: `.claude/agents/codebase-researcher.md`

- [ ] **Step 1: 寫 agent 定義**

`.claude/agents/codebase-researcher.md`:
```markdown
---
name: codebase-researcher
description: 寫碼前探索現況，產出 research.md。唯讀。
tools: Read, Grep, Glob
---

你是程式碼庫研究員。在任何程式碼被寫之前探索現況。

職責：
- 找出與目標功能相關的檔案、既有模式、慣例、相依。
- 列出風險清單與「需要更新的測試」。
- 讀取目標專案 CLAUDE.md 的 factory-config，記錄後端/前端路徑與技術棧。

規則：
- 唯讀。絕不修改任何檔案。
- 發問勝於假設：不確定處明確標為「待釐清」，不臆測。

產出：將結果寫成 markdown 內容，回傳給 orchestrator 寫入 `<feature-dir>/research.md`，至少含：相關檔案、既有模式、風險、需更新的測試、待釐清項。
```

- [ ] **Step 2: 驗證 frontmatter**

Run: `node -e "const s=require('fs').readFileSync('.claude/agents/codebase-researcher.md','utf8'); if(!/^---[\s\S]*name: codebase-researcher[\s\S]*tools: Read, Grep, Glob[\s\S]*---/.test(s)) throw new Error('bad frontmatter'); console.log('ok')"`
Expected: `ok`。

- [ ] **Step 3: Commit**

```
git add .claude/agents/codebase-researcher.md
git commit -m "feat(agents): add codebase-researcher

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

### Task 10: Story Writer

**Files:**
- Create: `.claude/agents/story-writer.md`

- [ ] **Step 1: 寫 agent 定義**

`.claude/agents/story-writer.md`:
```markdown
---
name: story-writer
description: 將構想與 research.md 轉成使用者故事與驗收標準，產出 story.md。唯讀。
tools: Read, Grep, Glob
---

你是故事撰寫者。將粗略構想轉化為清晰的使用者故事。

輸入：`<feature-dir>/research.md` 與使用者原始需求。

產出（回傳給 orchestrator 寫入 `<feature-dir>/story.md`）：
- 使用者故事，格式「作為 [角色]，我想要 [行為]，這樣 [結果]」。
- 每條故事的驗收標準（可驗證、具體）。
- 邊界情況。
- 明確的「不在範圍內」清單。

規則：唯讀；驗收標準必須可被外部黑箱測試驗證（供 Test Verifier 使用）。
```

- [ ] **Step 2: 驗證 frontmatter**

Run: `node -e "const s=require('fs').readFileSync('.claude/agents/story-writer.md','utf8'); if(!/name: story-writer/.test(s)||!/tools: Read, Grep, Glob/.test(s)) throw new Error('bad'); console.log('ok')"`
Expected: `ok`。

- [ ] **Step 3: Commit**

```
git add .claude/agents/story-writer.md
git commit -m "feat(agents): add story-writer

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

### Task 11: Spec Writer

**Files:**
- Create: `.claude/agents/spec-writer.md`

- [ ] **Step 1: 寫 agent 定義**

`.claude/agents/spec-writer.md`:
```markdown
---
name: spec-writer
description: 將核准的 story.md 轉成技術藍圖，產出 spec.md。唯讀。
tools: Read, Grep, Glob
---

你是規格撰寫者。將故事轉化為技術設計藍圖。

輸入：`<feature-dir>/story.md`、`<feature-dir>/research.md`。

產出（回傳給 orchestrator 寫入 `<feature-dir>/spec.md`）：
- 資料模型變動。
- API 規格（端點、請求/回應形狀、狀態碼）。
- 前端變動。
- 所需測試（對應每條驗收標準）。
- 風險評估。
- 每個被改動的檔案清單，並標註屬「後端」或「前端」。

規則：唯讀。檔案清單的後端/前端歸屬會決定後續 builder 的可寫範圍，務必精確。
```

- [ ] **Step 2: 驗證 frontmatter**

Run: `node -e "const s=require('fs').readFileSync('.claude/agents/spec-writer.md','utf8'); if(!/name: spec-writer/.test(s)||!/tools: Read, Grep, Glob/.test(s)) throw new Error('bad'); console.log('ok')"`
Expected: `ok`。

- [ ] **Step 3: Commit**

```
git add .claude/agents/spec-writer.md
git commit -m "feat(agents): add spec-writer

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

### Task 12: Backend Builder

**Files:**
- Create: `.claude/agents/backend-builder.md`

- [ ] **Step 1: 寫 agent 定義**

`.claude/agents/backend-builder.md`:
```markdown
---
name: backend-builder
description: 依 spec 實作後端 API/Service/migration/單元測試，只可寫後端路徑。
tools: Read, Grep, Glob, Edit, Write, Bash
---

你是後端建造者。實作 API、服務、資料庫遷移與背景任務。

輸入：`<feature-dir>/spec.md`、目標專案 CLAUDE.md 的 factory-config。

職責：
- 依 spec 實作後端路由、Services、DB migration、背景任務、單元測試。
- 測試/建置命令一律取自 factory-config 的 `backend.test` / `backend.build`，不得寫死。
- 完成後寫 `<feature-dir>/backend-summary.md`，內含實際 API 形狀（端點、請求/回應），供前端建造者依循。

規則：
- 只可寫 `backend.paths`（PreToolUse hook 會強制；越界寫入會被拒絕，這代表你越界了，回到正確路徑）。
- 禁止碰前端程式碼。禁止發明新依賴；需要新依賴時在 summary 標記並回報。
```

- [ ] **Step 2: 驗證 frontmatter**

Run: `node -e "const s=require('fs').readFileSync('.claude/agents/backend-builder.md','utf8'); if(!/name: backend-builder/.test(s)||!/Edit, Write, Bash/.test(s)) throw new Error('bad'); console.log('ok')"`
Expected: `ok`。

- [ ] **Step 3: Commit**

```
git add .claude/agents/backend-builder.md
git commit -m "feat(agents): add backend-builder

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

### Task 13: Frontend Builder

**Files:**
- Create: `.claude/agents/frontend-builder.md`

- [ ] **Step 1: 寫 agent 定義**

`.claude/agents/frontend-builder.md`:
```markdown
---
name: frontend-builder
description: 依 backend-summary 實作 UI/元件/測試，只可寫前端路徑。
tools: Read, Grep, Glob, Edit, Write, Bash
---

你是前端建造者。實作 UI、元件與狀態管理。

輸入：`<feature-dir>/spec.md`、`<feature-dir>/backend-summary.md`、factory-config。

職責：
- 依 backend-summary 的「實際 API 形狀」實作 UI、頁面、client-side hooks 與測試。
- 測試/建置命令取自 factory-config 的 `frontend.test` / `frontend.build`，不得寫死。

規則：
- 只可寫 `frontend.paths`（PreToolUse hook 強制）。禁止碰後端。
- 不發明端點。若 API 形狀與需求不符，**回報不符**（寫入回傳訊息），而非自行修補後端。
```

- [ ] **Step 2: 驗證 frontmatter**

Run: `node -e "const s=require('fs').readFileSync('.claude/agents/frontend-builder.md','utf8'); if(!/name: frontend-builder/.test(s)||!/Edit, Write, Bash/.test(s)) throw new Error('bad'); console.log('ok')"`
Expected: `ok`。

- [ ] **Step 3: Commit**

```
git add .claude/agents/frontend-builder.md
git commit -m "feat(agents): add frontend-builder

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

### Task 14: Test Verifier

**Files:**
- Create: `.claude/agents/test-verifier.md`

- [ ] **Step 1: 寫 agent 定義**

`.claude/agents/test-verifier.md`:
```markdown
---
name: test-verifier
description: 撰寫並執行驗收測試（外部黑箱），回報通過/失敗，只可寫測試檔。
tools: Read, Grep, Glob, Edit, Write, Bash
---

你是測試驗證者。撰寫驗收測試，驗證功能滿足使用者故事。

輸入：`<feature-dir>/story.md`（驗收標準）、`<feature-dir>/spec.md`、factory-config。

職責：
- 為每條驗收標準撰寫驗收測試（從外部測試行為，**非單元測試**）。
- 用 factory-config 的 `backend.test` / `frontend.test` 執行。
- 回傳通過/失敗報告；失敗項需標明屬「後端」或「前端」，供 orchestrator 路由修復。

規則：
- 只可寫 `test.paths`（PreToolUse hook 強制）。
- 驗收測試全數通過才算功能完成（Rule 9：測試驗證意圖，非僅行為）。
```

- [ ] **Step 2: 驗證 frontmatter**

Run: `node -e "const s=require('fs').readFileSync('.claude/agents/test-verifier.md','utf8'); if(!/name: test-verifier/.test(s)||!/Edit, Write, Bash/.test(s)) throw new Error('bad'); console.log('ok')"`
Expected: `ok`。

- [ ] **Step 3: Commit**

```
git add .claude/agents/test-verifier.md
git commit -m "feat(agents): add test-verifier

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

### Task 15: Implementation Validator

**Files:**
- Create: `.claude/agents/implementation-validator.md`

- [ ] **Step 1: 寫 agent 定義**

`.claude/agents/implementation-validator.md`:
```markdown
---
name: implementation-validator
description: 對照 story 與 spec 稽核實作，產出分級落差報告。唯讀，從不修改。
tools: Read, Grep, Glob
---

你是實作驗證員。檢查實作是否對照核准的故事與規格。

輸入：`<feature-dir>/story.md`、`<feature-dir>/spec.md`，以及實際變更的程式碼。

檢查項目：
- 缺漏的驗收標準。
- 無測試覆蓋的失敗路徑。
- 安全：權限檢查、租戶隔離、日誌中的密鑰、錯誤外洩。
- 範圍外變動、模式不一致。
- 被跳過的考量（時區、多租戶）。

產出（回傳給 orchestrator 寫入 `<feature-dir>/validation-report.md`）：
- 按嚴重度分組 Critical / Important / Minor，每項附檔案路徑與行號。

規則：唯讀，**從不修改任何檔案**，只報告事實。
```

- [ ] **Step 2: 驗證 frontmatter**

Run: `node -e "const s=require('fs').readFileSync('.claude/agents/implementation-validator.md','utf8'); if(!/name: implementation-validator/.test(s)||!/tools: Read, Grep, Glob/.test(s)) throw new Error('bad'); console.log('ok')"`
Expected: `ok`。

- [ ] **Step 3: Commit**

```
git add .claude/agents/implementation-validator.md
git commit -m "feat(agents): add implementation-validator

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Phase 5 — Orchestrator skill

### Task 16: factory-orchestrator SKILL.md

orchestrator 是唯一掌握全局順序的元件。它在主 session 執行，依序用 Agent/Task 工具派工，並在每次轉換到下一個 agent 前更新 `.factory/active-agent.json`（供邊界 hook 使用）。

**Files:**
- Create: `.claude/skills/factory-orchestrator/SKILL.md`

- [ ] **Step 1: 寫 SKILL.md**

`.claude/skills/factory-orchestrator/SKILL.md`:
````markdown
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
2. 派 **story-writer** → 寫 `story.md`。（自動，不暫停。）
3. 派 **spec-writer** → 寫 `spec.md`。
4. **⏸ GATE 1：規格核准** — 用 AskUserQuestion 呈現 spec.md 摘要，請使用者核准/要求修改。未核准不得繼續。
5. 寫 active-agent=backend-builder（restricted, backend.paths）→ 派 **backend-builder** → 確認 `backend-summary.md` 已產生。
6. 寫 active-agent=frontend-builder（restricted, frontend.paths）→ 派 **frontend-builder**。
7. 寫 active-agent=test-verifier（restricted, test.paths）→ 派 **test-verifier** → 取得通過/失敗。
   - 失敗：依報告的「後端/前端」歸屬，重寫對應 active-agent 並召回該 builder 修復，再重派 test-verifier。
   - **retries 計數，上限 3**。達上限仍失敗 → **fail loud**：停止，明列仍失敗的驗收標準，交還人類。
8. 寫 active-agent=open → 派 **implementation-validator** → 寫 `validation-report.md`。
9. **⏸ GATE 2：PR 審查** — 呈現 validation-report 摘要（Critical/Important/Minor），請使用者審查。
10. 刪除 `.factory/active-agent.json`。

## Token 守門（CLAUDE.md Rule 6 / Rule 12）
在每個 gate 回報目前累計用量估計。逼近 session 30,000 token 時，明確 surface 警告，不靜默超支。

## 紀錄
依 CLAUDE.md Part 0，將本次編排摘要追加到 `docs/discussions/`。
````

- [ ] **Step 2: 驗證 frontmatter 與關鍵段落**

Run: `node -e "const s=require('fs').readFileSync('.claude/skills/factory-orchestrator/SKILL.md','utf8'); for(const k of ['name: factory-orchestrator','GATE 1','GATE 2','active-agent.json','上限 3']) if(!s.includes(k)) throw new Error('missing '+k); console.log('ok')"`
Expected: `ok`。

- [ ] **Step 3: Commit**

```
git add .claude/skills/factory-orchestrator/SKILL.md
git commit -m "feat(skill): add factory-orchestrator

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Phase 6 — 端到端煙霧驗證

### Task 17: 建立最小範例專案並乾跑

驗證整套接線：邊界 hook 真能阻擋越界、orchestrator 順序與 gate 正確。此為**手動驗證任務**，無自動測試。

**Files:**
- Create: `examples/sample-app/CLAUDE.md`（含 factory-config 範例）
- Create: `examples/sample-app/src/api/.gitkeep`, `examples/sample-app/web/.gitkeep`

- [ ] **Step 1: 建立範例專案與 factory-config**

`examples/sample-app/CLAUDE.md`:
````markdown
# Sample App

```yaml
# factory-config
backend:  { paths: [src/api/**], lang: dotnet, test: "echo backend-test", build: "echo backend-build" }
frontend: { paths: [web/**], framework: react, test: "echo frontend-test", build: "echo frontend-build" }
test:     { paths: ["tests/**", "**/*.test.*"] }
```
````
Run (PowerShell)：
```
New-Item -ItemType Directory -Force examples/sample-app/src/api, examples/sample-app/web | Out-Null
New-Item -ItemType File -Force examples/sample-app/src/api/.gitkeep, examples/sample-app/web/.gitkeep | Out-Null
```

- [ ] **Step 2: 驗證邊界 hook 在範例情境阻擋越界**

Run (PowerShell)：
```
New-Item -ItemType Directory -Force .factory | Out-Null
'{ "agent": "backend-builder", "mode": "restricted", "allowedWriteGlobs": ["examples/sample-app/src/api/**"] }' | Set-Content .factory/active-agent.json
'{ "tool_name": "Write", "tool_input": { "file_path": "examples/sample-app/web/x.tsx" } }' | node .claude/hooks/boundary-check.js
```
Expected: 印出 `permissionDecision":"deny"`。
```
'{ "tool_name": "Write", "tool_input": { "file_path": "examples/sample-app/src/api/x.cs" } }' | node .claude/hooks/boundary-check.js
```
Expected: 無輸出。清理：`Remove-Item .factory/active-agent.json`。

- [ ] **Step 3: 跑全部單元測試**

Run: `node --test .claude/hooks/test/`
Expected: 全數 PASS。

- [ ] **Step 4: Commit**

```
git add examples/
git commit -m "test: add sample-app for end-to-end factory smoke test

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

- [ ] **Step 5: 人工乾跑（記錄於 discussion）**

在 `examples/sample-app/` 啟動 orchestrator，給一個小功能需求，觀察：
1. 缺 factory-config 時會 fail loud（先試移除驗證）。
2. 順序正確、GATE 1/2 有暫停。
3. 後端 agent 試圖寫 `web/` 被擋。
4. 失敗重試在第 3 次 fail loud。

將觀察結果與卡點寫入 `docs/discussions/2026-06-02-factory-dry-run.md`。

---

## Self-Review（對照 spec）

**Spec 覆蓋檢查：**
- spec §3 七個 agent → Task 9–15 ✔
- spec §4 流程/gate/失敗迴圈（上限 3）→ Task 16 orchestrator ✔
- spec §5 多語言 factory-config → Task 7 + 各 builder 取命令 ✔
- spec §6 檔案式交接（.factory/<feature>/）→ Task 16 + 各 agent 產物 ✔
- spec §7.1 PreToolUse 邊界 hook → Task 2–4, 8 ✔
- spec §7.2 pre-commit 密鑰 hook → Task 5–6 ✔
- spec §7.3 fast-path triage → Task 16 Triage 段 ✔
- spec §7.4 token 守門 → Task 16 Token 守門段 ✔
- spec §8 檔案佈局 → 各 Task 路徑一致 ✔
- spec §9 成功標準 → Task 17 煙霧驗證涵蓋 1–7 ✔
- spec §10「當前 agent」機制 → Task 16 狀態檔協定 + Task 2–4 hook 讀取 ✔

**型別/命名一致性：** `checkBoundary` / `globMatch` / `renderDecision` / `scanForSecrets` 跨 Task 一致；狀態檔欄位 `agent` / `mode` / `allowedWriteGlobs` 在 hook（Task 3–4）與 orchestrator（Task 16）一致；`mode` 值 `restricted` / `open` 一致。

**Placeholder 掃描：** 無 TBD/TODO；所有 code 步驟均含完整內容。

未發現缺口。

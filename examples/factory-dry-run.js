'use strict';
// 工廠乾跑：依 orchestrator 的狀態檔協定走完整 agent 序列，
// 用 sample-app 的真實 factory-config 路徑，逐步驗證邊界 hook 的安全性。
// 執行：node examples/factory-dry-run.js（於 repo 根）

const fs = require('fs');
const path = require('path');
const assert = require('assert');
const { checkBoundary } = require('../.claude/hooks/boundary-check.js');

let pass = 0;
let fail = 0;
function check(label, cond) {
  if (cond) { pass++; console.log('  PASS  ' + label); }
  else { fail++; console.log('  FAIL  ' + label); }
}

function write(agentState, file) {
  return checkBoundary({ tool_name: 'Write', tool_input: { file_path: file } }, agentState);
}

// sample-app 的 factory-config 對應路徑（與 examples/sample-app/CLAUDE.md 一致）
const BE = 'examples/sample-app/src/api';
const FE = 'examples/sample-app/web';
const open = { mode: 'open' };
const beAgent = { agent: 'backend-builder', mode: 'restricted', allowedWriteGlobs: [BE + '/**'] };
const feAgent = { agent: 'frontend-builder', mode: 'restricted', allowedWriteGlobs: [FE + '/**'] };
const tvAgent = { agent: 'test-verifier', mode: 'restricted', allowedWriteGlobs: ['tests/**', '**/*.test.*'] };

console.log('\n[1] 唯讀階段 researcher / validator（mode=open）→ 任何寫入放行');
check('open: 寫任意路徑放行', write(open, FE + '/x.tsx').allow === true);

console.log('\n[2] backend-builder（restricted, backend.paths）');
check('後端寫後端 → allow', write(beAgent, BE + '/UsersController.cs').allow === true);
check('後端寫前端 → deny', write(beAgent, FE + '/App.tsx').allow === false);
check('後端寫測試 → deny', write(beAgent, 'tests/users.test.js').allow === false);

console.log('\n[3] frontend-builder（restricted, frontend.paths）');
check('前端寫前端 → allow', write(feAgent, FE + '/App.tsx').allow === true);
check('前端寫後端 → deny', write(feAgent, BE + '/x.cs').allow === false);

console.log('\n[4] test-verifier（restricted, test.paths）');
check('測試寫 tests/** → allow', write(tvAgent, 'tests/users.test.js').allow === true);
check('測試寫 *.test.* → allow', write(tvAgent, FE + '/App.test.tsx').allow === true);
check('測試寫後端源碼 → deny', write(tvAgent, BE + '/core.cs').allow === false);

console.log('\n[5] 鏈結束刪除狀態檔（state=null）→ 放行（不影響平常操作）');
check('null state: 寫任意路徑放行', write(null, BE + '/x.cs').allow === true);

console.log('\n[6] 前置檢查：偵測 factory-config 是否存在');
function hasFactoryConfig(claudeMd) {
  return /#\s*factory-config/.test(claudeMd);
}
const sampleMd = fs.readFileSync(path.join('examples', 'sample-app', 'CLAUDE.md'), 'utf8');
check('sample-app 有 factory-config', hasFactoryConfig(sampleMd) === true);
check('空專案無 factory-config（應 fail loud）', hasFactoryConfig('# Empty Project\n\nno config here') === false);

console.log(`\n結果：pass ${pass} / fail ${fail}`);
process.exit(fail === 0 ? 0 : 1);

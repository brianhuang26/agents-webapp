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

const { renderDecision } = require('../boundary-check.js');

test('renderDecision: 放行回空字串', () => {
  assert.equal(renderDecision({ allow: true, reason: 'ok' }), '');
});

test('renderDecision: 拒絕回 deny JSON', () => {
  const out = JSON.parse(renderDecision({ allow: false, reason: 'nope' }));
  assert.equal(out.hookSpecificOutput.permissionDecision, 'deny');
  assert.equal(out.hookSpecificOutput.permissionDecisionReason, 'nope');
});

test('globMatch: 路徑含 regex 特殊字元時當字面比對', () => {
  assert.equal(globMatch('src/api(v1)/**', 'src/api(v1)/x.cs'), true);
  assert.equal(globMatch('src/api(v1)/**', 'src/apiXv1Y/x.cs'), false);
});

test('checkBoundary: allowedWriteGlobs 為空陣列時一律拒絕寫入', () => {
  const s = { agent: 'x', mode: 'restricted', allowedWriteGlobs: [] };
  assert.equal(checkBoundary({ tool_name: 'Write', tool_input: { file_path: 'a.cs' } }, s).allow, false);
});

const path = require('node:path');
const { toRelativePosix } = require('../boundary-check.js');

const beAbsState = { agent: 'backend-builder', mode: 'restricted', allowedWriteGlobs: ['src/api/**'] };
const absBase = path.resolve('proj');

test('toRelativePosix: 絕對路徑轉相對 posix', () => {
  assert.equal(toRelativePosix(path.join(absBase, 'src', 'api', 'h.cs'), absBase), 'src/api/h.cs');
});

test('toRelativePosix: 相對路徑維持不變', () => {
  assert.equal(toRelativePosix('web/App.tsx', absBase), 'web/App.tsx');
});

test('checkBoundary: 絕對路徑命中相對 glob → 放行', () => {
  const abs = path.join(absBase, 'src', 'api', 'h.cs');
  const r = checkBoundary({ tool_name: 'Edit', tool_input: { file_path: abs } }, beAbsState, absBase);
  assert.equal(r.allow, true);
});

test('checkBoundary: 絕對路徑越界 → 拒絕', () => {
  const abs = path.join(absBase, 'web', 'App.tsx');
  const r = checkBoundary({ tool_name: 'Edit', tool_input: { file_path: abs } }, beAbsState, absBase);
  assert.equal(r.allow, false);
});

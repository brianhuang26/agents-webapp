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

function toRelativePosix(filePath, baseDir) {
  const path = require('path');
  const f = String(filePath);
  const rel = path.isAbsolute(f) ? path.relative(baseDir, f) : f;
  return normalize(rel);
}

const WRITE_TOOLS = new Set(['Edit', 'Write', 'NotebookEdit']);

function checkBoundary(input, state, baseDir) {
  if (!state || state.mode !== 'restricted') return { allow: true, reason: 'unrestricted' };
  const tool = input && input.tool_name;
  if (!WRITE_TOOLS.has(tool)) return { allow: true, reason: 'read-only tool' };
  const rawPath = input.tool_input && input.tool_input.file_path;
  if (!rawPath) return { allow: false, reason: `${state.agent}: write without file_path` };
  const filePath = toRelativePosix(rawPath, baseDir || process.cwd());
  const globs = state.allowedWriteGlobs || [];
  const ok = globs.some((g) => globMatch(g, filePath));
  return ok
    ? { allow: true, reason: 'within boundary' }
    : { allow: false, reason: `${state.agent} may not write ${filePath} (allowed: ${globs.join(', ')})` };
}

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

module.exports = { globMatch, checkBoundary, renderDecision, toRelativePosix };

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
    const decision = checkBoundary(input, loadState(), process.cwd());
    const out = renderDecision(decision);
    if (out) process.stdout.write(out);
    process.exit(0);
  });
}

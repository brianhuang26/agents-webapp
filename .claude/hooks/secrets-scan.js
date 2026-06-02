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
  // 排除測試檔（測試 fixture 含有刻意寫入的假密鑰）
  const SKIP_RE = /(?:\.test\.|\.spec\.|[/\\]test[/\\])/i;
  let bad = [];
  for (const file of staged) {
    if (SKIP_RE.test(file)) continue;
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

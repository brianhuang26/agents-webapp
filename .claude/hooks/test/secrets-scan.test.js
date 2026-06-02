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

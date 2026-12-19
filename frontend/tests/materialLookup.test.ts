import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

const root = new URL('../../', import.meta.url);
const venv = fileURLToPath(new URL('.venv/bin/python', root));
const python = existsSync(venv) ? venv : 'python3';

// Exercise the Python API used by the Web client. Model calls are mocked in the fixture.
test('Python backend regression tests', () => {
  const run = spawnSync(python, ['-B', '-m', 'unittest', 'discover', '-s', 'frontend/tests'], {
    cwd: root, encoding: 'utf8',
  });
  if (run.error) throw run.error;
  assert.equal(run.status, 0, run.stderr);
});

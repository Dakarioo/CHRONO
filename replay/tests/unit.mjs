// Runs Vitest from the true path of this directory. Some Windows terminals open c:\ and others C:\:
// with the first one, Vitest loads its modules twice and finds no test (vitest 5.1).

import { spawnSync } from 'node:child_process';
import { realpathSync } from 'node:fs';
import { join } from 'node:path';

const root = realpathSync.native(join(import.meta.dirname, '..'));
const vitest = join(root, 'node_modules', 'vitest', 'vitest.mjs');
const { status } = spawnSync(process.execPath, [vitest, 'run', ...process.argv.slice(2)], {
  cwd: root,
  stdio: 'inherit',
});
process.exit(status ?? 1);

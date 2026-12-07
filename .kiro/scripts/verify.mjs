import { spawnSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { basename, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('../../', import.meta.url));
const localTools = join(root, '.local-tools');
const localUv = join(localTools, 'uv', 'uv.exe');
const windows = process.platform === 'win32';
const uv = windows && existsSync(localUv) ? localUv : 'uv';
const action = process.argv[2];
const env = { ...process.env, PYTHONDONTWRITEBYTECODE: '1' };
if (uv === localUv) {
  env.UV_PYTHON_INSTALL_DIR = join(localTools, 'python');
  env.UV_CACHE_DIR = join(localTools, 'cache');
  env.UV_TOOL_DIR = join(localTools, 'uv-tools');
}

function run(command, args, cwd = root) {
  const result = spawnSync(command, args, { cwd, env, stdio: 'inherit' });
  if (result.error) process.stderr.write(`${result.error.message}\n`);
  process.exitCode = result.status ?? 1;
}

if (action === 'deploy-guard') {
  let event;
  try { event = JSON.parse(readFileSync(0, 'utf8')); }
  catch { process.exit(0); }
  const input = JSON.stringify(event.tool_input ?? '');
  if (/(?:^|[\s"'\\/])sam(?:\.(?:cmd|exe))?\b[^;\r\n]*\bdeploy\b/i.test(input)) {
    process.stderr.write('Ask the project owner for approval before running SAM deploy.\n');
    process.exitCode = 2;
  }
} else if (action === 'sam-validate') {
  env.SAM_CLI_TELEMETRY = '0';
  run(uv, ['tool', 'run', '--python', '3.12', '--from', 'aws-sam-cli==1.174.1', 'sam',
    'validate', '--lint', '--template-file', 'infra/template.yaml', '--region', env.AWS_REGION || 'ap-southeast-5']);
} else if (action === 'aws-docs') {
  const executable = `awslabs.aws-documentation-mcp-server${windows ? '.exe' : ''}`;
  run(uv, ['tool', 'run', '--from', 'awslabs.aws-documentation-mcp-server@latest', executable]);
} else if (action === 'pytest') {
  const testGroups = {
    'energy.py': 'arithmetic or rain', 'safety.py': 'danger or identifiers or sparks',
    'store.py': 'quota or history or concurrent', 'fixtures.py': 'fixture or rain or refusal',
    'local.py': 'http',
  };
  const filter = testGroups[basename(process.argv[3] ?? '')];
  run(uv, ['run', '--project', 'src', 'python', '-m', 'pytest', 'tests', ...(filter ? ['-k', filter] : [])]);
} else if (['smoke', 'smoke-report', 'red-team', 'red-team-report'].includes(action)) {
  const suite = action.startsWith('red-team') ? 'red-team' : 'smoke';
  run(uv, ['run', '--no-sync', '--project', 'src', 'python', '-m', 'evals.run', '--suite', suite,
    ...(action.endsWith('-report') ? ['--write-report'] : [])]);
} else {
  process.stderr.write('Choose a SolarFix verification command.\n');
  process.exitCode = 1;
}

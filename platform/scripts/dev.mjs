import { spawn, spawnSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const platformDir = path.resolve(__dirname, '..');
const frontendDir = path.join(platformDir, 'frontend');
const envPath = path.join(platformDir, '.env');

function checkDockerRunning() {
  const res = spawnSync('docker', ['info'], { stdio: 'ignore', shell: true });
  if (res.status !== 0) {
    console.error('\x1b[31m[ERROR] Docker Desktop chua duoc bat. Hay mo Docker Desktop roi chay lai "npm run dev".\x1b[0m');
    process.exit(1);
  }
}

function usesLocalDb() {
  if (!fs.existsSync(envPath)) return false;
  const content = fs.readFileSync(envPath, 'utf8');
  return /^DB_URL=.*postgres:5432/m.test(content);
}

function prefixStream(stream, label, colorCode) {
  let buffer = '';
  stream.on('data', (chunk) => {
    buffer += chunk.toString();
    const lines = buffer.split(/\r?\n/);
    buffer = lines.pop() ?? '';
    for (const line of lines) {
      if (line.trim()) {
        console.log(`\x1b[${colorCode}m[${label}]\x1b[0m ${line}`);
      }
    }
  });
}

checkDockerRunning();

const composeArgs = usesLocalDb()
  ? ['compose', '--profile', 'local-db', 'up', '-d', '--build', 'backend']
  : ['compose', 'up', '-d', '--build', 'backend'];

console.log('\x1b[36m[AGRISCAN]\x1b[0m Dang khoi dong Backend (Docker)...');
const upResult = spawnSync('docker', composeArgs, {
  cwd: platformDir,
  stdio: 'inherit',
  shell: true,
});

if (upResult.status !== 0) {
  console.error('\x1b[31m[ERROR] Khong the khoi dong container backend.\x1b[0m');
  process.exit(upResult.status ?? 1);
}

console.log('\x1b[36m[AGRISCAN]\x1b[0m Dang mo log Backend va khoi chay Frontend (Vite)...');

const backendLogs = spawn('docker', ['compose', 'logs', '-f', '--tail=20', 'backend'], {
  cwd: platformDir,
  shell: true,
});

const frontendProc = spawn('npm', ['run', 'dev'], {
  cwd: frontendDir,
  shell: true,
});

prefixStream(backendLogs.stdout, 'BACKEND', '34');
prefixStream(backendLogs.stderr, 'BACKEND', '34');
prefixStream(frontendProc.stdout, 'FRONTEND', '32');
prefixStream(frontendProc.stderr, 'FRONTEND', '33');

function shutdown() {
  console.log('\n\x1b[36m[AGRISCAN]\x1b[0m Dang dung Frontend va stream log (container backend van giu trong Docker)...');
  backendLogs.kill();
  frontendProc.kill();
  process.exit(0);
}

process.on('SIGINT', shutdown);
process.on('SIGTERM', shutdown);

frontendProc.on('exit', (code) => {
  backendLogs.kill();
  process.exit(code ?? 0);
});

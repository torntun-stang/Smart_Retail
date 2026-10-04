// Starts the FastAPI backend with backend/.venv's Python when it exists,
// otherwise with whatever python is on PATH (e.g. an activated conda env).
import { spawn } from 'node:child_process'
import { existsSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const backendDir = join(dirname(fileURLToPath(import.meta.url)), '..', 'backend')
const isWindows = process.platform === 'win32'
const venvPython = isWindows
  ? join(backendDir, '.venv', 'Scripts', 'python.exe')
  : join(backendDir, '.venv', 'bin', 'python')
const python = existsSync(venvPython) ? venvPython : isWindows ? 'python' : 'python3'

const child = spawn(python, ['run.py'], { cwd: backendDir, stdio: 'inherit' })
child.on('error', (err) => {
  console.error(`Cannot start backend with "${python}": ${err.message}`)
  process.exit(1)
})
child.on('exit', (code) => process.exit(code ?? 0))
for (const signal of ['SIGINT', 'SIGTERM']) process.on(signal, () => child.kill(signal))

/**
 * 验证 system 模式（跟随 prefers-color-scheme）与切换入口。
 * 运行：node scripts/verify_theme_system.mjs [url]
 */
const URL = process.argv[2] ?? 'http://127.0.0.1:5191/'
const CDP_PORT = 9339
const EDGE = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'

import { spawn } from 'node:child_process'
import { setTimeout as sleep } from 'node:timers/promises'

const edge = spawn(EDGE, [
  '--headless=new', `--remote-debugging-port=${CDP_PORT}`,
  '--user-data-dir=' + process.env.TEMP + '/sd-theme-system-profile',
  '--no-first-run', '--disable-gpu', '--window-size=1440,900', 'about:blank',
], { stdio: 'ignore' })

let ws, nextId = 1
const pending = new Map()
function send(method, params = {}) {
  const id = nextId++
  ws.send(JSON.stringify({ id, method, params }))
  return new Promise((resolve, reject) => pending.set(id, { resolve, reject }))
}
async function evalJs(expression) {
  const res = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true })
  if (res.exceptionDetails) throw new Error(JSON.stringify(res.exceptionDetails))
  return res.result?.value
}

async function main() {
  let targets
  for (let i = 0; i < 40; i++) {
    try {
      targets = await (await fetch(`http://127.0.0.1:${CDP_PORT}/json`)).json()
      if (targets.length) break
    } catch {}
    await sleep(250)
  }
  const page = targets.find((t) => t.type === 'page') ?? targets[0]
  ws = new WebSocket(page.webSocketDebuggerUrl)
  await new Promise((res, rej) => { ws.addEventListener('open', res); ws.addEventListener('error', rej) })
  ws.addEventListener('message', (e) => {
    const m = JSON.parse(e.data)
    if (m.id && pending.has(m.id)) {
      const { resolve, reject } = pending.get(m.id)
      pending.delete(m.id)
      m.error ? reject(new Error(JSON.stringify(m.error))) : resolve(m.result)
    }
  })
  await send('Page.enable'); await send('Runtime.enable')

  await send('Page.navigate', { url: URL })
  await sleep(2200)

  // 设为 system，并模拟系统偏好亮色
  await send('Emulation.setEmulatedMedia', {
    features: [{ name: 'prefers-color-scheme', value: 'light' }],
  })
  await evalJs(`localStorage.setItem('sd-theme','system'); location.reload(); true`)
  await sleep(2200)
  const lightInfo = await evalJs(`(() => ({
    theme: document.documentElement.getAttribute('data-theme'),
    cls: document.documentElement.className,
    stored: localStorage.getItem('sd-theme'),
  }))()`)
  console.log('system + prefers light =>', JSON.stringify(lightInfo))

  // 模拟系统偏好暗色
  await send('Emulation.setEmulatedMedia', {
    features: [{ name: 'prefers-color-scheme', value: 'dark' }],
  })
  await evalJs(`location.reload(); true`)
  await sleep(2200)
  const darkInfo = await evalJs(`(() => ({
    theme: document.documentElement.getAttribute('data-theme'),
    cls: document.documentElement.className,
    stored: localStorage.getItem('sd-theme'),
  }))()`)
  console.log('system + prefers dark  =>', JSON.stringify(darkInfo))

  const checks = [
    ['system 跟随系统亮色', lightInfo.theme === 'light' && !lightInfo.cls.includes('dark')],
    ['system 跟随系统暗色', darkInfo.theme === 'dark' && darkInfo.cls.includes('dark')],
    ['system 模式持久化', lightInfo.stored === 'system' && darkInfo.stored === 'system'],
  ]
  let failed = 0
  for (const [name, ok] of checks) {
    console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}`)
    if (!ok) failed++
  }
  edge.kill()
  process.exit(failed ? 1 : 0)
}
main().catch((e) => { console.error(e); edge.kill(); process.exit(1) })

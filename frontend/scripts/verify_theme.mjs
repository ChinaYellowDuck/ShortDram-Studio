/**
 * 用 Edge headless + CDP 验证 v1.1-3 主题切换。
 * 运行：node scripts/verify_theme.mjs [url]
 */
const URL = process.argv[2] ?? 'http://127.0.0.1:5191/'
const CDP_PORT = 9333
const EDGE = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'

import { spawn } from 'node:child_process'
import { setTimeout as sleep } from 'node:timers/promises'

const edge = spawn(EDGE, [
  '--headless=new',
  `--remote-debugging-port=${CDP_PORT}`,
  '--user-data-dir=' + process.env.TEMP + '/sd-theme-verify-profile',
  '--no-first-run',
  '--disable-gpu',
  '--window-size=1440,900',
  'about:blank',
], { stdio: 'ignore' })

let ws
let nextId = 1
const pending = new Map()

function send(method, params = {}) {
  const id = nextId++
  ws.send(JSON.stringify({ id, method, params }))
  return new Promise((resolve, reject) => pending.set(id, { resolve, reject }))
}

async function evalJs(expression) {
  const res = await send('Runtime.evaluate', {
    expression,
    returnByValue: true,
    awaitPromise: true,
  })
  if (res.exceptionDetails) throw new Error('eval failed: ' + JSON.stringify(res.exceptionDetails))
  return res.result?.value
}

async function main() {
  // 等待 CDP 就绪
  let targets
  for (let i = 0; i < 40; i++) {
    try {
      const resp = await fetch(`http://127.0.0.1:${CDP_PORT}/json`)
      targets = await resp.json()
      if (targets.length) break
    } catch {}
    await sleep(250)
  }
  if (!targets?.length) throw new Error('CDP 未就绪')

  const page = targets.find((t) => t.type === 'page') ?? targets[0]
  ws = new WebSocket(page.webSocketDebuggerUrl)
  await new Promise((resolve, reject) => {
    ws.addEventListener('open', resolve)
    ws.addEventListener('error', reject)
  })
  ws.addEventListener('message', (event) => {
    const msg = JSON.parse(event.data)
    if (msg.id && pending.has(msg.id)) {
      const { resolve, reject } = pending.get(msg.id)
      pending.delete(msg.id)
      if (msg.error) reject(new Error(JSON.stringify(msg.error)))
      else resolve(msg.result)
    }
  })

  await send('Page.enable')
  await send('Runtime.enable')
  await send('Page.navigate', { url: URL })
  await sleep(2500)

  const snapshot = () =>
    evalJs(`(() => {
      const root = document.documentElement
      const body = getComputedStyle(document.body)
      const btn = document.querySelector('.theme-toggle')
      const topbar = document.querySelector('.studio-topbar, .canvas-topbar')
      const meta = document.querySelector('meta[name="theme-color"]')
      const panel = document.querySelector('.project-card, .node-shell, .studio-node, .panel')
      const panelStyle = panel ? getComputedStyle(panel) : null
      return {
        cls: root.className,
        theme: root.getAttribute('data-theme'),
        stored: localStorage.getItem('sd-theme'),
        hasToggle: !!btn,
        bodyBg: body.backgroundColor,
        bodyColor: body.color,
        topbarBg: topbar ? getComputedStyle(topbar).backgroundColor : null,
        panelBg: panelStyle ? panelStyle.backgroundColor : null,
        themeColor: meta ? meta.getAttribute('content') : null,
      }
    })()`)

  console.log('=== 默认（暗色）===')
  const dark = await snapshot()
  console.log(JSON.stringify(dark, null, 2))

  console.log('\n=== 点击 ThemeToggle 一次 → 应切到亮色 ===')
  await evalJs(`document.querySelector('.theme-toggle').click(); true`)
  await sleep(600)
  const light = await snapshot()
  console.log(JSON.stringify(light, null, 2))

  console.log('\n=== 刷新页面 → 应保持亮色（防闪烁）===')
  await send('Page.reload', { ignoreCache: false })
  await sleep(2500)
  const afterReload = await snapshot()
  console.log(JSON.stringify(afterReload, null, 2))

  console.log('\n=== 再点一次 → 应切回暗色 ===')
  await evalJs(`document.querySelector('.theme-toggle').click(); true`)
  await sleep(600)
  const backDark = await snapshot()
  console.log(JSON.stringify(backDark, null, 2))

  // 断言
  const checks = [
    ['默认是暗色', dark.cls.includes('dark') && dark.theme === 'dark'],
    ['暗色 body 背景较暗', parseInt(dark.bodyBg.match(/\d+/g)[0]) < 60],
    ['存在切换按钮', dark.hasToggle],
    ['点击后是亮色', !light.cls.includes('dark') && light.theme === 'light'],
    ['亮色 localStorage 已写入', light.stored === 'light'],
    ['亮色 body 背景较亮', parseInt(light.bodyBg.match(/\d+/g)[0]) > 200],
    ['亮色 theme-color 为浅灰', light.themeColor === '#f4f6fa'],
    ['刷新后仍为亮色', afterReload.theme === 'light' && !afterReload.cls.includes('dark')],
    ['再次点击回到暗色', backDark.cls.includes('dark') && backDark.theme === 'dark'],
  ]
  console.log('\n=== 断言 ===')
  let failed = 0
  for (const [name, ok] of checks) {
    console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}`)
    if (!ok) failed++
  }
  edge.kill()
  process.exit(failed ? 1 : 0)
}

main().catch((err) => {
  console.error(err)
  try { edge.kill() } catch {}
  process.exit(1)
})

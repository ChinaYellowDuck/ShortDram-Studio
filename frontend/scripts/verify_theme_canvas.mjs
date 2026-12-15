/**
 * 画布页主题检查：Vue Flow 背景、小地图、节点、控制栏在暗/亮模式下的计算样式。
 * 运行：node scripts/verify_theme_canvas.mjs [baseUrl]
 */
const BASE = process.argv[2] ?? 'http://127.0.0.1:5191'
const CDP_PORT = 9337
const EDGE = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'

import { spawn } from 'node:child_process'
import { setTimeout as sleep } from 'node:timers/promises'

const edge = spawn(EDGE, [
  '--headless=new', `--remote-debugging-port=${CDP_PORT}`,
  '--user-data-dir=' + process.env.TEMP + '/sd-theme-canvas-profile',
  '--no-first-run', '--disable-gpu', '--window-size=1600,1000', 'about:blank',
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

  // 打开项目大厅并点第一个项目进入画布
  await send('Page.navigate', { url: `${BASE}/` })
  await sleep(2200)
  const projectId = await evalJs(`(async () => {
    const r = await fetch('/api/v1/projects?limit=1').then(x => x.json())
    return (r.items && r.items[0]) ? r.items[0].id : null
  })()`)
  console.log('projectId:', projectId)
  if (!projectId) { edge.kill(); process.exit(1) }

  for (const mode of ['light', 'dark']) {
    await evalJs(`localStorage.setItem('sd-theme','${mode}'); true`)
    await send('Page.navigate', { url: `${BASE}/canvas/${projectId}` })
    await sleep(3000)
    const info = await evalJs(`(() => {
      const g = s => { const e = document.querySelector(s); return e ? getComputedStyle(e) : null }
      const root = document.documentElement
      const canvas = g('.infinite-canvas')
      const minimap = g('.minimap')
      const bar = g('.floating-bar')
      const node = g('.studio-node')
      const header = g('.node-title')
      const grid = document.querySelector('.vue-flow__background pattern rect, .vue-flow__background')
      const vueBg = g('.vue-flow')
      const bgSvg = document.querySelector('.vue-flow__background')
      const circle = document.querySelector('.vue-flow__background pattern circle')
      return {
        theme: root.getAttribute('data-theme'),
        cls: root.className,
        canvasBg: canvas?.backgroundColor,
        vueBg: vueBg?.backgroundColor,
        minimapBg: minimap?.backgroundColor,
        barBg: bar?.backgroundColor,
        nodeBg: node?.backgroundColor,
        nodeText: header?.color,
        nodeCount: document.querySelectorAll('.studio-node').length,
        gridColor: circle?.getAttribute('fill')
          ?? bgSvg?.querySelector('circle')?.getAttribute('fill')
          ?? null,
        gridHtml: bgSvg ? bgSvg.innerHTML.slice(0, 160) : null,
      }
    })()`)
    console.log(`\n== ${mode.toUpperCase()} ==`)
    console.log(JSON.stringify(info, null, 2))
  }
  edge.kill()
}
main().catch((e) => { console.error(e); edge.kill(); process.exit(1) })

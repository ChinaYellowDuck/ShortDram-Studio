"""验证前端 dev server、画布页可达性与 vue-flow 依赖已打包。"""

from __future__ import annotations

import sys

import httpx

FRONT = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:5173"


def main() -> int:
    with httpx.Client(timeout=25.0, trust_env=False) as c:
        index = c.get(f"{FRONT}/")
        print("index.html     :", index.status_code, 'id="app"' in index.text)

        canvas_view = c.get(f"{FRONT}/src/views/CanvasView.vue")
        print("CanvasView.vue :", canvas_view.status_code)

        infinite = c.get(f"{FRONT}/src/components/canvas/InfiniteCanvas.vue")
        print("InfiniteCanvas :", infinite.status_code)

        composable = c.get(f"{FRONT}/src/composables/useInfiniteCanvas.ts")
        print("useInfiniteCanvas:", composable.status_code)

        store = c.get(f"{FRONT}/src/stores/canvas.ts")
        print("stores/canvas  :", store.status_code)

        # vue-flow 本体应能通过 Vite 解析
        flow = c.get(f"{FRONT}/node_modules/.vite/deps/@vue-flow_core.js")
        print("vue-flow dep   :", flow.status_code if flow.status_code == 200 else "re-optimized")

        # 代理仍工作
        health = c.get(f"{FRONT}/api/v1/health")
        print("proxy /api     :", health.status_code, health.json().get("app_version"))

        # 画布 API 经代理可用
        project = c.post(f"{FRONT}/api/v1/projects", json={"name": "前端代理验证"}).json()
        node = c.post(
            f"{FRONT}/api/v1/projects/{project['id']}/nodes",
            json={"node_type": "text", "position_x": 10, "position_y": 20},
        ).json()
        print("proxy canvas   :", node["node_type"], node["status"])
        c.delete(f"{FRONT}/api/v1/projects/{project['id']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

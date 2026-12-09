"""验证前端 dev server 与 /api、/media 代理转发（本地回环，绕过系统代理）。"""

from __future__ import annotations

import sys

import httpx

FRONT = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:5173"


def main() -> int:
    with httpx.Client(timeout=20.0, trust_env=False) as client:
        page = client.get(f"{FRONT}/")
        print("index.html   :", page.status_code, "| has #app:", 'id="app"' in page.text)
        print("title        :", "ShortDram Studio" in page.text)

        main_ts = client.get(f"{FRONT}/src/main.ts")
        print("main.ts      :", main_ts.status_code)

        health = client.get(f"{FRONT}/api/v1/health")
        print("proxy /api   :", health.status_code, health.json().get("app_version"))

        services = client.get(f"{FRONT}/api/v1/providers/catalog")
        print("proxy catalog:", services.status_code, len(services.json().get("items", [])), "items")

        media = client.get(f"{FRONT}/media/does-not-exist.png")
        print("proxy /media :", media.status_code, "(404 说明代理已转发到后端)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

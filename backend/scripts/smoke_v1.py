"""端到端冒烟脚本：验证 v1 后端在真实 HTTP 下可用。

用法（后端已启动时）：
    python scripts/smoke_v1.py http://127.0.0.1:8010
"""

from __future__ import annotations

import sys

import httpx

BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8010"
API = f"{BASE}/api/v1"


def main() -> int:
    # 本地回环地址必须绕过系统代理（部分环境 HTTP_PROXY 配置异常会导致 URL 解析失败）
    with httpx.Client(timeout=20.0, trust_env=False) as client:
        health = client.get(f"{API}/health").json()
        print("health        :", health["status"], "| db:", health["database"])

        project = client.post(f"{API}/projects", json={"name": "冒烟项目"}).json()
        print("create project:", project["id"][:8], project["name"])

        renamed = client.patch(
            f"{API}/projects/{project['id']}", json={"name": "冒烟项目-改名"}
        ).json()
        print("rename        :", renamed["name"])

        viewport = client.put(
            f"{API}/projects/{project['id']}/viewport",
            json={"x": 12, "y": -34, "zoom": 1.25},
        ).json()
        print("viewport      :", viewport["viewport"])

        seeded = client.post(f"{API}/providers/seed-mock").json()
        print("mock configs  :", [(c["category"], c["provider"]) for c in seeded])

        created = client.post(
            f"{API}/providers",
            json={
                "name": "冒烟 OpenAI",
                "category": "text",
                "provider": "openai",
                "api_key": "sk-smoke-secret-0001",
            },
        ).json()
        print("provider key  :", created["api_key_masked"], "| has:", created["has_api_key"])

        upload = client.post(
            f"{API}/assets/upload",
            files={"file": ("smoke.png", b"\x89PNG-smoke", "image/png")},
            data={"project_id": project["id"], "asset_type": "character", "name": "冒烟角色"},
        ).json()
        print("upload        :", upload["file_url"], "| asset:", upload["asset"]["name"])

        served = client.get(f"{BASE}{upload['file_url']}")
        print("media served  :", served.status_code, len(served.content), "bytes")

        assets = client.get(f"{API}/assets", params={"project_id": project["id"]}).json()
        print("asset count   :", assets["meta"]["total"])

        client.delete(f"{API}/projects/{project['id']}")
        gone = client.get(f"{API}/projects/{project['id']}")
        print("delete cascade:", gone.status_code, gone.json()["code"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

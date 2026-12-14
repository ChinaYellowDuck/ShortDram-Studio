"""v1.1-1 端到端冒烟：上传资产(带锚点) → from-asset 入画布 → 下游注入锚点 → Copilot 复用。"""

from __future__ import annotations

import sys

import httpx

BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8010"
API = f"{BASE}/api/v1"


def main() -> int:
    with httpx.Client(timeout=120.0, trust_env=False) as c:
        project = c.post(f"{API}/projects", json={"name": "v1.1 资产闭环"}).json()
        pid = project["id"]
        print("project        :", pid[:8])

        # 1) 上传带 visual_anchor 的角色资产
        upload = c.post(
            f"{API}/assets/upload",
            files={"file": ("hero.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 128, "image/png")},
            data={
                "project_id": pid,
                "asset_type": "character",
                "name": "女主角林夏",
                "visual_anchor": "黑色短发，米色风衣，冷色调",
            },
        ).json()
        asset = upload["asset"]
        print("upload asset   :", asset["name"], "| anchor:", asset["visual_anchor"])

        # 2) from-asset 放入画布
        node = c.post(
            f"{API}/projects/{pid}/canvas/nodes/from-asset",
            json={"asset_id": asset["id"], "position_x": 420, "position_y": 0},
        ).json()
        print(
            "from-asset     :",
            node["node_type"],
            "| status:", node["status"],
            "| takes:", len(node["takes"]),
            "| selected:", bool(node["selected_take_id"]),
        )
        print("node config    :", {k: node["config"][k] for k in ("asset_id", "visual_anchor")})

        # 3) 建下游图片节点并连 ref_images，验证锚点注入
        downstream = c.post(
            f"{API}/projects/{pid}/nodes",
            json={"node_type": "image", "config": {"prompt": "镜头1 特写", "width": 256, "height": 256}},
        ).json()
        c.post(
            f"{API}/projects/{pid}/edges",
            json={
                "source_node_id": node["id"],
                "source_handle": "image_out",
                "target_node_id": downstream["id"],
                "target_handle": "ref_images",
            },
        )
        run = c.post(f"{API}/projects/{pid}/nodes/{downstream['id']}/run", json={"wait": True}).json()
        print("downstream run :", run["status"])

        canvas = c.get(f"{API}/projects/{pid}/canvas").json()
        target = next(n for n in canvas["nodes"] if n["id"] == downstream["id"])
        prompt = target["takes"][0]["meta"]["prompt"]
        print("injected anchor:", "【视觉锚点】" in prompt, "|", prompt.splitlines()[-1][:50])

        # 4) Copilot inspect_board 是否返回资产
        board = c.get(f"{API}/projects/{pid}/copilot/board").json()
        print("board.assets   :", len(board["assets"]), "| first:", board["assets"][0]["name"])

        # 5) Copilot chat 优先复用角色资产
        chat = c.post(
            f"{API}/projects/{pid}/copilot/chat",
            json={"instruction": "再做一个 2 镜头的悬疑短剧，女主角林夏出场"},
        ).json()
        skills = [step["skill"] for step in chat["plan"]["skills"]]
        print("copilot skills :", skills)
        print("copilot result :", f"nodes={chat['node_count']}", f"errors={len(chat['errors'])}")

        # 6) 全局资产跨项目可用
        global_asset = c.post(
            f"{API}/assets",
            json={"project_id": None, "asset_type": "scene", "name": "深夜天台",
                  "visual_anchor": "混凝土，霓虹远景", "file_url": asset["file_url"]},
        ).json()
        other = c.post(f"{API}/projects", json={"name": "另一个项目"}).json()
        cross = c.post(
            f"{API}/projects/{other['id']}/canvas/nodes/from-asset",
            json={"asset_id": global_asset["id"]},
        )
        print("global cross   :", cross.status_code)

        # 7) 项目资产跨项目应拒绝
        denied = c.post(
            f"{API}/projects/{other['id']}/canvas/nodes/from-asset",
            json={"asset_id": asset["id"]},
        )
        print("cross rejected :", denied.status_code, denied.json()["message"][:24])

        for target_id in (pid, other["id"]):
            c.delete(f"{API}/projects/{target_id}")
        print("cleanup        : OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

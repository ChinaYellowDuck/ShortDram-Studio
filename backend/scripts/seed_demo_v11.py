"""为人工点验准备演示数据：带锚点的角色/场景资产 + 一个已连线的画布项目。

用法（后端已启动）：
    python scripts/seed_demo_v11.py http://127.0.0.1:8020
"""

from __future__ import annotations

import sys

import httpx

BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8020"
API = f"{BASE}/api/v1"


def main() -> int:
    with httpx.Client(timeout=60.0, trust_env=False) as c:
        project = c.post(f"{API}/projects", json={"name": "资产库演示 · 悬疑开场"}).json()
        pid = project["id"]
        print("project      :", project["name"], pid[:8])

        arts = [
            {
                "asset_type": "character",
                "name": "女主角·林夏",
                "visual_anchor": "黑色短发，米色风衣，冷色调，清冷疏离",
                "description": "25 岁悬疑剧女主",
            },
            {
                "asset_type": "character",
                "name": "男主角·顾言",
                "visual_anchor": "深灰西装，金丝眼镜，下颌线锋利",
                "description": "30 岁反派律师",
            },
            {
                "asset_type": "scene",
                "name": "深夜天台",
                "visual_anchor": "混凝土护栏，远处城市霓虹，细雨反光",
                "description": "剧集开场场地",
            },
            {
                "asset_type": "prop",
                "name": "银色怀表",
                "visual_anchor": "表盘有裂纹，铜锈斑驳，复古金属质感",
                "description": "关键线索道具",
            },
        ]

        created: list[dict] = []
        for art in arts:
            payload = {"project_id": pid, "file_url": None, **art}
            asset = c.post(f"{API}/assets", json=payload).json()
            created.append(asset)
            print("  asset      :", asset["name"], "|", asset["asset_type"])

        # 全局资产（跨项目可复用）
        global_asset = c.post(
            f"{API}/assets",
            json={
                "project_id": None,
                "asset_type": "scene",
                "name": "雨夜街道（全局）",
                "visual_anchor": "湿滑柏油路面，路灯暖黄光晕，水洼倒影",
                "description": "通用外景，所有项目可复用",
            },
        ).json()
        print("  global     :", global_asset["name"])

        # 把女主角与天台的实例化节点放进画布，并连一条 图→视频 的边
        hero_asset = created[0]
        scene_asset = created[2]

        hero_node = c.post(
            f"{API}/projects/{pid}/canvas/nodes/from-asset",
            json={"asset_id": hero_asset["id"], "position_x": 100, "position_y": 100},
        ).json()
        scene_node = c.post(
            f"{API}/projects/{pid}/canvas/nodes/from-asset",
            json={"asset_id": scene_asset["id"], "position_x": 100, "position_y": 520},
        ).json()
        print("  nodes      :", hero_node["node_type"], hero_node["status"], "/",
              scene_node["node_type"], scene_node["status"])

        video = c.post(
            f"{API}/projects/{pid}/nodes",
            json={
                "node_type": "video",
                "title": "镜头1·开场",
                "position_x": 620,
                "position_y": 300,
                "config": {
                    "prompt": "林夏站在深夜天台，推镜至背影",
                    "aspect_ratio": "9:16",
                    "duration": 5,
                    "camera": "推镜",
                },
            },
        ).json()

        for src, handle in ((hero_node, "first_frame"), (scene_node, "ref_images")):
            c.post(
                f"{API}/projects/{pid}/edges",
                json={
                    "source_node_id": src["id"],
                    "source_handle": "image_out",
                    "target_node_id": video["id"],
                    "target_handle": handle,
                },
            )
        print("  video node :", video["title"], "(已连 2 条参考边)")

        print()
        print("打开 http://127.0.0.1:5190/ 进入「项目大厅」→ 点该卡片进入画布")
        print("左侧工具栏底部点「资产」即可看到 4 个项目资产 + 1 个全局资产")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

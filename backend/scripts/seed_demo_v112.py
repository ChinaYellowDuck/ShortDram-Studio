"""为人工点验准备 v1.1-2 小说全链路演示数据。

运行前置：后端已启动（默认 8020）。
用法：
    python scripts/seed_demo_v112.py http://127.0.0.1:8020
"""

from __future__ import annotations

import sys

import httpx

BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8020"
API = f"{BASE}/api/v1"

NOVEL = (
    "林夏推开天台的门，顾言站在栏杆边，风把他的风衣吹得猎猎作响。"
    "“你终于来了。”他没有回头。深夜天台的风很冷，银色怀表在掌心发凉。"
    "走廊尽头的灯忽然灭了。"
)


def main() -> int:
    with httpx.Client(timeout=120.0, trust_env=False) as c:
        project = c.post(f"{API}/projects", json={"name": "小说改编演示 · 悬疑开场"}).json()
        pid = project["id"]
        print("project      :", project["name"], pid[:8])

        # ① 小说原文（passthrough）
        novel = c.post(
            f"{API}/projects/{pid}/nodes",
            json={
                "node_type": "text",
                "title": "小说原文",
                "position_x": 0,
                "position_y": 0,
                "config": {"text": NOVEL, "action": "passthrough"},
            },
        ).json()
        c.post(f"{API}/projects/{pid}/nodes/{novel['id']}/run", json={"wait": True})

        # ② 剧本改编（novel_to_script）
        script_text = c.post(
            f"{API}/projects/{pid}/nodes",
            json={
                "node_type": "text",
                "title": "剧本改编",
                "position_x": 420,
                "position_y": 0,
                "config": {
                    "action": "novel_to_script",
                    "style": "悬疑反转短剧",
                    "episode_count": 1,
                    "target_duration_sec": 90,
                },
            },
        ).json()
        c.post(
            f"{API}/projects/{pid}/edges",
            json={
                "source_node_id": novel["id"],
                "source_handle": "text_out",
                "target_node_id": script_text["id"],
                "target_handle": "text_in",
            },
        )
        c.post(f"{API}/projects/{pid}/nodes/{script_text['id']}/run", json={"wait": True})

        # ③ 人物提示词 / 资产提示词 / 分镜脚本 三路并行
        chars = c.post(
            f"{API}/projects/{pid}/nodes",
            json={
                "node_type": "text",
                "title": "人物提示词",
                "position_x": 860,
                "position_y": -280,
                "config": {"action": "extract_characters", "style": "悬疑反转短剧"},
            },
        ).json()
        assets_prompt = c.post(
            f"{API}/projects/{pid}/nodes",
            json={
                "node_type": "text",
                "title": "资产提示词",
                "position_x": 860,
                "position_y": 80,
                "config": {"action": "extract_assets", "style": "悬疑反转短剧"},
            },
        ).json()
        script = c.post(
            f"{API}/projects/{pid}/nodes",
            json={
                "node_type": "script",
                "title": "分镜脚本",
                "position_x": 860,
                "position_y": 440,
                "config": {"shot_count": 4, "style": "悬疑反转短剧"},
            },
        ).json()
        for target in (chars, assets_prompt, script):
            c.post(
                f"{API}/projects/{pid}/edges",
                json={
                    "source_node_id": script_text["id"],
                    "source_handle": "text_out",
                    "target_node_id": target["id"],
                    "target_handle": "text_in",
                },
            )
            c.post(
                f"{API}/projects/{pid}/nodes/{target['id']}/run", json={"wait": True}
            )

        # ④ 展开人物提示词（同时创建资产草稿）
        exp = c.post(
            f"{API}/projects/{pid}/canvas/nodes/{chars['id']}/expand-prompts",
            json={"register_assets": True},
        ).json()
        # ⑤ 展开分镜首帧（自动匹配人物定妆图 ref_images）
        exps = c.post(
            f"{API}/projects/{pid}/nodes/{script['id']}/expand-script",
            json={"create_video": False, "create_audio": False},
        ).json()
        canvas = c.get(f"{API}/projects/{pid}/canvas").json()
        assets = c.get(f"{API}/assets", params={"project_id": pid}).json()
        print("nodes        :", len(canvas["nodes"]), "| edges:", len(canvas["edges"]))
        print("char images  :", len(exp["result"]["image_node_ids"]))
        print("shot images  :", len(exps["result"]["image_node_ids"]))
        print("asset drafts :", assets["meta"]["total"] if "meta" in assets else len(assets["items"]))
        print()
        print("打开 http://127.0.0.1:5190/ 进入「项目大厅」→ 点「小说改编演示 · 悬疑开场」")
        print("右侧抽屉选文本节点可看：模式下拉 / 导入本地 .txt/.md / 条目预览 / 一键展开")
        print("模板库中可直接套用「小说改编短剧全流程」")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

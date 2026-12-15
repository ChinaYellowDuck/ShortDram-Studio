"""v1.1-2 端到端冒烟：小说 → 剧本 → 人物/资产提示词 → expand-prompts → 分镜展开自动引用。"""

from __future__ import annotations

import sys

import httpx

BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8031"
API = f"{BASE}/api/v1"

NOVEL = (
    "林夏推开天台的门，顾言站在栏杆边，风把他的风衣吹得猎猎作响。"
    "“你终于来了。”他没有回头。深夜天台的风很冷，银色怀表在掌心发凉。"
    "走廊尽头的灯忽然灭了。"
)


def main() -> int:
    with httpx.Client(timeout=120.0, trust_env=False) as c:
        project = c.post(f"{API}/projects", json={"name": "v1.1-2 小说流水线"}).json()
        pid = project["id"]
        print("project         :", pid[:8])

        # 1) 小说原文（passthrough）
        novel = c.post(
            f"{API}/projects/{pid}/nodes",
            json={
                "node_type": "text",
                "title": "小说原文",
                "config": {"text": NOVEL, "action": "passthrough"},
            },
        ).json()
        r = c.post(f"{API}/projects/{pid}/nodes/{novel['id']}/run", json={"wait": True}).json()
        print("1 passthrough   :", r["status"], "|", r["result"]["text"][:24])

        # 2) 剧本改编（novel_to_script）
        script_text = c.post(
            f"{API}/projects/{pid}/nodes",
            json={
                "node_type": "text",
                "title": "剧本改编",
                "position_x": 380,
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
        r = c.post(f"{API}/projects/{pid}/nodes/{script_text['id']}/run", json={"wait": True}).json()
        text = r["result"]["text"]
        print("2 novel->script :", r["status"], "| has 第1场:", "第1场" in text, "| 反转:", "【反转】" in text)

        # 3) 人物提示词 + expand-prompts（register_assets=True）
        chars = c.post(
            f"{API}/projects/{pid}/nodes",
            json={
                "node_type": "text",
                "title": "人物提示词",
                "position_x": 780,
                "position_y": -260,
                "config": {"action": "extract_characters", "style": "悬疑反转短剧"},
            },
        ).json()
        assets_prompt = c.post(
            f"{API}/projects/{pid}/nodes",
            json={
                "node_type": "text",
                "title": "资产提示词",
                "position_x": 780,
                "position_y": 120,
                "config": {"action": "extract_assets", "style": "悬疑反转短剧"},
            },
        ).json()
        for src in (chars, assets_prompt):
            c.post(
                f"{API}/projects/{pid}/edges",
                json={
                    "source_node_id": script_text["id"],
                    "source_handle": "text_out",
                    "target_node_id": src["id"],
                    "target_handle": "text_in",
                },
            )
            rr = c.post(
                f"{API}/projects/{pid}/nodes/{src['id']}/run", json={"wait": True}
            ).json()
            items = rr["result"]["items"]
            print(
                f"3 {src['title']:<6} :",
                rr["status"],
                f"| items={len(items)}",
                "| names:",
                ", ".join(i["name"] for i in items[:4]),
            )

        exp = c.post(
            f"{API}/projects/{pid}/canvas/nodes/{chars['id']}/expand-prompts",
            json={"register_assets": True},
        ).json()
        print(
            "4 expand-prompts:",
            exp["status"],
            f"| images={len(exp['result']['image_node_ids'])}",
            f"| assets={exp['result']['registered_assets']}",
        )
        char_image_ids = exp["result"]["image_node_ids"]

        # 5) 分镜脚本 + expand-script（自动匹配 ref_images）
        script = c.post(
            f"{API}/projects/{pid}/nodes",
            json={
                "node_type": "script",
                "title": "分镜脚本",
                "position_x": 780,
                "position_y": 480,
                "config": {"shot_count": 4, "style": "悬疑反转短剧"},
            },
        ).json()
        c.post(
            f"{API}/projects/{pid}/edges",
            json={
                "source_node_id": script_text["id"],
                "source_handle": "text_out",
                "target_node_id": script["id"],
                "target_handle": "text_in",
            },
        )
        rr = c.post(f"{API}/projects/{pid}/nodes/{script['id']}/run", json={"wait": True}).json()
        shots = rr["result"]["shots"]
        print(
            "5 script shots  :",
            rr["status"],
            f"| 分镜={len(shots)}",
            "| 首镜 characters:",
            shots[0].get("characters"),
            "| scene:",
            shots[0].get("scene"),
        )

        exps = c.post(
            f"{API}/projects/{pid}/nodes/{script['id']}/expand-script",
            json={"create_video": False, "create_audio": False},
        ).json()
        shot_image_ids = exps["result"]["image_node_ids"]
        print("6 expand-script :", exps["status"], f"| images={len(shot_image_ids)}")

        canvas = c.get(f"{API}/projects/{pid}/canvas").json()
        ref_edges = [
            e
            for e in canvas["edges"]
            if e["source_node_id"] in set(char_image_ids)
            and e["target_node_id"] in set(shot_image_ids)
            and e["target_handle"] == "ref_images"
        ]
        print("7 auto ref edges:", len(ref_edges), "| (角色定妆图 → 分镜首帧 ref_images)")

        assets = c.get(f"{API}/assets", params={"project_id": pid}).json()
        print("8 asset drafts  :", assets["meta"]["total"])

        # 9) 模板「小说改编短剧全流程」
        templates = c.get(f"{API}/templates").json()
        items = templates["items"] if isinstance(templates, dict) else templates
        novel_tpl = next(
            (t for t in items if t["name"] == "小说改编短剧全流程"), None
        )
        print("9 template      :", "found" if novel_tpl else "MISSING", "|", novel_tpl["name"] if novel_tpl else "")

        c.delete(f"{API}/projects/{pid}")
        print("cleanup         : OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

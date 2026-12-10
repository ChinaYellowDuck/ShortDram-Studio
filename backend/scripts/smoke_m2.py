"""M2 画布端到端冒烟：模拟前端实际调用序列（真实 HTTP）。"""

from __future__ import annotations

import sys

import httpx

BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8010"
API = f"{BASE}/api/v1"


def main() -> int:
    with httpx.Client(timeout=20.0, trust_env=False) as c:
        project = c.post(f"{API}/projects", json={"name": "M2 画布冒烟"}).json()
        pid = project["id"]
        print("project       :", pid[:8])

        def add(node_type: str, x: float, y: float, **extra) -> dict:
            body = c.post(
                f"{API}/projects/{pid}/nodes",
                json={"node_type": node_type, "position_x": x, "position_y": y, **extra},
            ).json()
            return body

        text = add("text", 100, 100, config={"prompt": "悬疑开场"})
        image = add("image", 480, 100)
        video = add("video", 860, 100)
        audio = add("audio", 860, 460)
        script = add("script", 100, 460)
        print("nodes         :", len(c.get(f"{API}/projects/{pid}/canvas").json()["nodes"]))

        def connect(src: str, sh: str, tgt: str, th: str) -> int:
            r = c.post(
                f"{API}/projects/{pid}/edges",
                json={
                    "source_node_id": src,
                    "source_handle": sh,
                    "target_node_id": tgt,
                    "target_handle": th,
                },
            )
            return r.status_code

        print("text->image   :", connect(text["id"], "text_out", image["id"], "prompt_in"))
        print("image->video  :", connect(image["id"], "image_out", video["id"], "first_frame"))
        print("text->video   :", connect(text["id"], "text_out", video["id"], "prompt_in"))
        print("script->audio :", connect(script["id"], "shots_out", audio["id"], "text_in"))

        # 类型不兼容
        bad = connect(audio["id"], "audio_out", video["id"], "prompt_in")
        print("bad type      :", bad, "(期望 422)")
        # 单入边占用
        dup = connect(text["id"], "text_out", image["id"], "prompt_in")
        print("dup/occupied  :", dup, "(期望 409)")

        snap = c.get(f"{API}/projects/{pid}/canvas").json()
        print("edges         :", len(snap["edges"]))
        print("video status  :", {n["id"]: n["status"] for n in snap["nodes"]}[video["id"]])

        # 成环拦截：video 能否反向流入 text？
        cycle = connect(video["id"], "video_out", text["id"], "text_in")
        print("cycle/type    :", cycle, "(期望 422/409)")

        # 批量移动（前端拖拽结束后的调用）
        moved = c.put(
            f"{API}/projects/{pid}/nodes/move",
            json={
                "positions": [
                    {"id": text["id"], "position_x": 150, "position_y": 150},
                    {"id": image["id"], "position_x": 520, "position_y": 150},
                ]
            },
        )
        print("move batch    :", moved.status_code, [n["position_x"] for n in moved.json()])

        # 视口持久化
        vp = c.put(
            f"{API}/projects/{pid}/viewport", json={"x": -120, "y": 48, "zoom": 0.85}
        ).json()
        print("viewport      :", vp["viewport"])

        # 复制分支
        clone = c.post(f"{API}/projects/{pid}/nodes/{image['id']}/duplicate", json={}).json()
        print("duplicate     :", clone["id"][:8], "副本" in clone["title"])

        # 打组 / 解组
        group = c.post(
            f"{API}/projects/{pid}/groups",
            json={"node_ids": [text["id"], image["id"]], "title": "开场组"},
        ).json()
        print("group         :", group["node_type"], group["title"])
        after = c.get(f"{API}/projects/{pid}/canvas").json()
        grouped = [n for n in after["nodes"] if n["parent_group_id"] == group["id"]]
        print("grouped count :", len(grouped))

        c.post(f"{API}/projects/{pid}/groups/{group['id']}/ungroup", json={})
        final = c.get(f"{API}/projects/{pid}/canvas").json()
        print("after ungroup :", sum(1 for n in final["nodes"] if n["parent_group_id"]))

        # 级联删除
        c.delete(f"{API}/projects/{pid}/nodes/{text['id']}")
        cascade = c.get(f"{API}/projects/{pid}/canvas").json()
        print("cascade edges :", len(cascade["edges"]))

        c.delete(f"{API}/projects/{pid}")
        print("cleanup       :", c.get(f"{API}/projects/{pid}/canvas").status_code)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

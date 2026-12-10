"""M4 端到端冒烟：视频生成、AI 导演、工作流模板全链路。

覆盖：
1. 视频节点（图生视频 Ken Burns）产出可播放 MP4 并内嵌可访问；
2. AI 导演自然语言 → 画布节点与连线；
3. 模板：内置列表 → 应用 → 存为模板 → 新建项目。
"""

from __future__ import annotations

import sys
import time

import httpx

BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8010"
API = f"{BASE}/api/v1"


def wait_job(c: httpx.Client, job_id: str, timeout: float = 120.0) -> dict:
    deadline = time.time() + timeout
    last: dict = {}
    while time.time() < deadline:
        last = c.get(f"{API}/jobs/{job_id}").json()
        if last["status"] in {"success", "failed", "cancelled"}:
            return last
        time.sleep(0.2)
    raise AssertionError(f"job timeout: {last.get('status')}")


def main() -> int:
    with httpx.Client(timeout=90.0, trust_env=False) as c:
        project = c.post(f"{API}/projects", json={"name": "M4 闭环冒烟"}).json()
        pid = project["id"]
        print("project        :", pid[:8])

        # ---------- 1) 视频节点：文生图 → 图生视频 ----------
        text = c.post(
            f"{API}/projects/{pid}/nodes",
            json={"node_type": "text", "config": {"text": "雨夜霓虹街道，女主角回头"}},
        ).json()
        image = c.post(
            f"{API}/projects/{pid}/nodes",
            json={"node_type": "image", "config": {"prompt": "雨夜街道首帧", "width": 512, "height": 512}},
        ).json()
        c.post(
            f"{API}/projects/{pid}/edges",
            json={
                "source_node_id": text["id"],
                "source_handle": "text_out",
                "target_node_id": image["id"],
                "target_handle": "prompt_in",
            },
        )
        job = c.post(f"{API}/projects/{pid}/nodes/{image['id']}/run", json={}).json()
        print("run image      :", wait_job(c, job["id"])["status"])

        video = c.post(
            f"{API}/projects/{pid}/nodes",
            json={
                "node_type": "video",
                "config": {"prompt": "缓慢推镜", "duration": 2, "aspect_ratio": "9:16", "camera": "推镜"},
            },
        ).json()
        print(
            "edge img->vid  :",
            c.post(
                f"{API}/projects/{pid}/edges",
                json={
                    "source_node_id": image["id"],
                    "source_handle": "image_out",
                    "target_node_id": video["id"],
                    "target_handle": "first_frame",
                },
            ).status_code,
        )

        job = c.post(f"{API}/projects/{pid}/nodes/{video['id']}/run", json={}).json()
        done = wait_job(c, job["id"])
        print("run video      :", done["status"])

        canvas = c.get(f"{API}/projects/{pid}/canvas").json()
        video_node = next(n for n in canvas["nodes"] if n["id"] == video["id"])
        take = video_node["takes"][0]
        media = c.get(f"{BASE}{take['file_url']}")
        print(
            "video file     :",
            take["file_url"].split("/")[-1],
            f"{len(media.content)}B",
            "ftyp:", media.content[4:12],
            "avc1:", b"avc1" in media.content,
        )
        meta = take["meta"]
        print("video meta     :", meta["camera"], meta["aspect_ratio"], f"{take['duration_ms']}ms")

        # ---------- 2) AI 导演：自然语言 → 画布 ----------
        copilot_project = c.post(f"{API}/projects", json={"name": "AI 导演冒烟"}).json()
        cpid = copilot_project["id"]

        skills = c.get(f"{API}/projects/{cpid}/copilot/skills").json()["skills"]
        print("copilot skills :", sorted(s["name"] for s in skills))

        chat = c.post(
            f"{API}/projects/{cpid}/copilot/chat",
            json={"instruction": "帮我做一个 3 镜头的悬疑反转短剧开场，先建角色图再连分镜和视频"},
        ).json()
        print(
            "copilot result :",
            f"nodes={chat['node_count']}",
            f"edges={chat['edge_count']}",
            f"created={len(chat['created_node_ids'])}",
            f"errors={len(chat['errors'])}",
        )
        canvas = c.get(f"{API}/projects/{cpid}/canvas").json()
        types = [n["node_type"] for n in canvas["nodes"]]
        print("copilot types  :", {t: types.count(t) for t in set(types)})

        # 局部重算验证 DAG 合法
        script_node = next(n for n in canvas["nodes"] if n["node_type"] == "script")
        job = c.post(
            f"{API}/projects/{cpid}/nodes/{script_node['id']}/run-downstream", json={}
        ).json()
        done = wait_job(c, job["id"], timeout=180)
        print(
            "copilot rerun  :",
            done["status"],
            f"total={done['result'].get('total')}",
            f"failed={len(done['result'].get('failed', []))}",
        )

        # ---------- 3) 模板 ----------
        templates = c.get(f"{API}/templates").json()
        print("builtin tmpl   :", [(t["name"], t["node_count"], t["edge_count"]) for t in templates])

        sheet = next(t for t in templates if t["name"] == "角色三视图定妆流")
        target = c.post(f"{API}/projects", json={"name": "模板应用冒烟"}).json()
        applied = c.post(
            f"{API}/templates/{sheet['id']}/apply/{target['id']}", json={}
        ).json()
        print(
            "apply template :",
            f"nodes={applied['node_count']}",
            f"edges={applied['edge_count']}",
            f"errors={len(applied['errors'])}",
        )

        # 存为模板
        saved = c.post(
            f"{API}/templates/from-project/{cpid}",
            json={"name": "冒烟保存的流程", "source": "canvas"},
        ).json()
        print("save template  :", saved["name"], len(saved["graph_snapshot"]["nodes"]), "nodes")

        # 用模板新建项目
        instantiated = c.post(
            f"{API}/templates/{saved['id']}/instantiate", json={"project_name": "从模板新建"}
        ).json()
        print(
            "instantiate    :",
            instantiated["project_name"],
            f"nodes={instantiated['node_count']}",
        )
        created_canvas = c.get(f"{API}/projects/{instantiated['project_id']}/canvas").json()
        print("new proj nodes :", len(created_canvas["nodes"]), "edges:", len(created_canvas["edges"]))

        # 内置模板不可删
        resp = c.delete(f"{API}/templates/{sheet['id']}")
        print("delete builtin :", resp.status_code, resp.json()["message"][:20])

        for target_id in (pid, cpid, target["id"], instantiated["project_id"]):
            c.delete(f"{API}/projects/{target_id}")
        c.delete(f"{API}/templates/{saved['id']}")
        print("cleanup        : OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""M3 端到端冒烟：文本 → 角色图 → 脚本拆镜 → 一键铺画布 → 批量生图与配音。

走真实 HTTP + 真实 Job 轮询 + 真实媒体文件校验。
"""

from __future__ import annotations

import sys
import time

import httpx

BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8010"
API = f"{BASE}/api/v1"


def wait(c: httpx.Client, job_id: str, timeout: float = 90.0) -> dict:
    deadline = time.time() + timeout
    last: dict = {}
    while time.time() < deadline:
        last = c.get(f"{API}/jobs/{job_id}").json()
        if last["status"] in {"success", "failed", "cancelled"}:
            return last
        time.sleep(0.15)
    raise AssertionError(f"job {job_id} timeout: {last.get('status')}")


def main() -> int:
    with httpx.Client(timeout=60.0, trust_env=False) as c:
        project = c.post(f"{API}/projects", json={"name": "M3 闭环冒烟"}).json()
        pid = project["id"]
        print("project        :", pid[:8])

        def node(node_type: str, x: float, y: float, config: dict) -> dict:
            return c.post(
                f"{API}/projects/{pid}/nodes",
                json={"node_type": node_type, "position_x": x, "position_y": y, "config": config},
            ).json()

        def edge(src: dict, sh: str, tgt: dict, th: str) -> int:
            return c.post(
                f"{API}/projects/{pid}/edges",
                json={
                    "source_node_id": src["id"],
                    "source_handle": sh,
                    "target_node_id": tgt["id"],
                    "target_handle": th,
                },
            ).status_code

        # 1) 文本节点 -> 运行（异步 + 轮询）
        text = node("text", 0, 0, {"text": "深夜，她推开那扇门，门外站着十年前的人。"})
        job = c.post(f"{API}/projects/{pid}/nodes/{text['id']}/run", json={}).json()
        done = wait(c, job["id"])
        print("run text       :", done["status"], f"{done['progress']:.0f}%")

        canvas = c.get(f"{API}/projects/{pid}/canvas").json()
        text_node = next(n for n in canvas["nodes"] if n["id"] == text["id"])
        print("text takes     :", len(text_node["takes"]),
              "| selected:", bool(text_node["selected_take_id"]))

        # 2) 文本 -> 角色参考图
        image = node("image", 400, 0, {"prompt": "冷静的女主角，短发，米色风衣", "width": 512, "height": 512})
        print("edge t->i      :", edge(text, "text_out", image, "prompt_in"))
        job = c.post(f"{API}/projects/{pid}/nodes/{image['id']}/run", json={}).json()
        done = wait(c, job["id"])
        print("run image      :", done["status"])

        canvas = c.get(f"{API}/projects/{pid}/canvas").json()
        img_node = next(n for n in canvas["nodes"] if n["id"] == image["id"])
        img_take = img_node["takes"][0]
        media = c.get(f"{BASE}{img_take['file_url']}")
        print("image file     :", img_take["file_url"].split("/")[-1],
              f"{len(media.content)}B", "png:", media.content[:4] == b"\x89PNG")

        # 3) 脚本拆镜
        script = node("script", 0, 400, {"shot_count": 3, "style": "悬疑反转短剧"})
        print("edge t->s      :", edge(text, "text_out", script, "text_in"))
        job = c.post(f"{API}/projects/{pid}/nodes/{script['id']}/run", json={}).json()
        done = wait(c, job["id"])
        print("run script     :", done["status"])

        canvas = c.get(f"{API}/projects/{pid}/canvas").json()
        script_node = next(n for n in canvas["nodes"] if n["id"] == script["id"])
        shots = script_node["config"].get("shots", [])
        print("shots          :", len(shots))
        for shot in shots:
            print(f"   #{shot['shot_no']} {shot['size']}/{shot['movement']} "
                  f"{shot['visual'][:26]} {shot['duration_ms']}ms")

        # 4) 一键铺画布
        expand = c.post(f"{API}/projects/{pid}/nodes/{script['id']}/expand-script", json={}).json()
        result = expand["result"]
        print("expand         :", expand["status"],
              f"images={len(result['image_node_ids'])}",
              f"videos={len(result['video_node_ids'])}",
              f"audios={len(result['audio_node_ids'])}",
              f"edges={result['edge_total']}")

        # 5) 局部重算：脚本 -> 全部下游
        job = c.post(
            f"{API}/projects/{pid}/nodes/{script['id']}/run-downstream", json={}
        ).json()
        done = wait(c, job["id"], timeout=180)
        print("run downstream :", done["status"],
              f"total={done['result'].get('total')}",
              f"failed={len(done['result'].get('failed', []))}")

        # 6) 校验产物
        canvas = c.get(f"{API}/projects/{pid}/canvas").json()
        produced_images = [
            n for n in canvas["nodes"]
            if n["node_type"] == "image" and n["takes"]
        ]
        produced_audio = [
            n for n in canvas["nodes"] if n["node_type"] == "audio" and n["takes"]
        ]
        print("images w/ take :", len(produced_images))
        print("audios w/ take :", len(produced_audio))

        for aud in produced_audio[:2]:
            take = aud["takes"][0]
            served = c.get(f"{BASE}{take['file_url']}")
            print(f"   audio {take['duration_ms']}ms {len(served.content)}B "
                  f"riff={served.content[:4] == b'RIFF'}")

        # 7) 取消任务验证
        text2 = node("text", 0, 900, {"text": "取消测试"})
        job = c.post(f"{API}/projects/{pid}/nodes/{text2['id']}/run", json={}).json()
        cancelled = c.post(f"{API}/jobs/{job['id']}/cancel")
        print("cancel         :", cancelled.status_code,
              cancelled.json().get("status"))

        c.delete(f"{API}/projects/{pid}")
        print("cleanup        :", c.get(f"{API}/projects/{pid}").status_code)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

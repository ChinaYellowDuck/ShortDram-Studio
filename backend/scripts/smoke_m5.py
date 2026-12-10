"""M5 端到端冒烟：视频/音频产出 → 导出抽屉候选 → MP4 成片 + 剪映草稿 ZIP。"""

from __future__ import annotations

import io
import sys
import time
import zipfile

import httpx

BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8010"
API = f"{BASE}/api/v1"


def wait_job(c: httpx.Client, job_id: str, timeout: float = 300.0) -> dict:
    deadline = time.time() + timeout
    last: dict = {}
    while time.time() < deadline:
        last = c.get(f"{API}/jobs/{job_id}").json()
        if last["status"] in {"success", "failed", "cancelled"}:
            return last
        time.sleep(0.2)
    raise AssertionError(f"job timeout: {last.get('status')}")


def main() -> int:
    with httpx.Client(timeout=600.0, trust_env=False) as c:
        project = c.post(f"{API}/projects", json={"name": "M5 导出冒烟"}).json()
        pid = project["id"]
        print("project        :", pid[:8])

        def node(node_type: str, config: dict, title: str = "") -> dict:
            return c.post(
                f"{API}/projects/{pid}/nodes",
                json={"node_type": node_type, "config": config, "title": title},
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

        # 1) 造两个镜头：文本 -> 首帧图 -> 视频
        text = node("text", {"text": "雨夜，主角回头"}, "故事")
        video_ids: list[str] = []
        for index in (1, 2):
            image = node("image", {"prompt": f"镜头{index} 首帧", "width": 360, "height": 640}, f"镜头{index}·首帧")
            edge(text, "text_out", image, "prompt_in")
            job = c.post(f"{API}/projects/{pid}/nodes/{image['id']}/run", json={}).json()
            print(f"run image {index}   :", wait_job(c, job["id"])["status"])

            video = node(
                "video",
                {"prompt": f"镜头{index} 推镜", "duration": 1, "aspect_ratio": "9:16", "camera": "推镜"},
                f"镜头{index}·视频",
            )
            edge(image, "image_out", video, "first_frame")
            job = c.post(f"{API}/projects/{pid}/nodes/{video['id']}/run", json={}).json()
            print(f"run video {index}   :", wait_job(c, job["id"])["status"])
            video_ids.append(video["id"])

        # 2) 配音
        audio = node("audio", {"text": "主角回头的那一瞬间，雨停了。"}, "配音")
        job = c.post(f"{API}/projects/{pid}/nodes/{audio['id']}/run", json={}).json()
        print("run audio      :", wait_job(c, job["id"])["status"])

        # 3) 导出抽屉候选素材
        candidates = c.get(f"{API}/projects/{pid}/exports/candidates").json()
        print(
            "candidates     :",
            f"videos={candidates['video_count']}",
            f"audios={candidates['audio_count']}",
            f"aspects={candidates['aspect_options']}",
        )

        # 4) 同步导出 MP4（9:16 + 混音 + 字幕）
        sync = c.post(
            f"{API}/projects/{pid}/exports/mp4/sync",
            json={
                "video_node_ids": video_ids,
                "audio_node_ids": [audio["id"]],
                "aspect_ratio": "9:16",
                "burn_subtitles": True,
            },
        ).json()
        print(
            "export mp4     :",
            f"{sync['size_bytes']}B",
            f"{sync['width']}x{sync['height']}",
            f"clips={sync['clip_count']}",
            f"audio={sync['audio_count']}",
            f"subs={sync['subtitle_count']}",
        )
        served = c.get(f"{BASE}{sync['file_url']}")
        print(
            "mp4 check      :",
            f"{len(served.content)}B",
            "ftyp:", served.content[4:12],
            "avc1:", b"avc1" in served.content,
            "aac:", b"mp4a" in served.content,
        )

        # 5) 16:9 画幅
        wide = c.post(
            f"{API}/projects/{pid}/exports/mp4/sync",
            json={"video_node_ids": video_ids[:1], "aspect_ratio": "16:9", "burn_subtitles": False},
        ).json()
        print("export 16:9    :", f"{wide['width']}x{wide['height']}", f"{wide['size_bytes']}B")

        # 6) 异步导出（前端轮询用）
        async_job = c.post(
            f"{API}/projects/{pid}/exports/mp4",
            json={"video_node_ids": video_ids, "aspect_ratio": "1:1", "burn_subtitles": False},
        ).json()
        done = wait_job(c, async_job["id"])
        print("async export   :", done["status"], f"{done['result'].get('size_bytes')}B")

        # 7) 剪映草稿
        draft = c.post(
            f"{API}/projects/{pid}/exports/jianying",
            json={
                "video_node_ids": video_ids,
                "audio_node_ids": [audio["id"]],
                "draft_name": "冒烟草稿",
                "aspect_ratio": "9:16",
            },
        ).json()
        print("draft zip      :", f"{draft['size_bytes']}B", draft["draft_name"])
        zserved = c.get(f"{BASE}{draft['file_url']}")
        with zipfile.ZipFile(io.BytesIO(zserved.content)) as zf:
            names = zf.namelist()
            print("zip entries    :", len(names))
            for n in names:
                print("   ", n)
            content = zf.read("冒烟草稿/draft_content.json")
            meta = zf.read("冒烟草稿/draft_meta_info.json")
            print("draft_content  :", f"{len(content)}B")
            print("draft_meta     :", f"{len(meta)}B")

        c.delete(f"{API}/projects/{pid}")
        print("cleanup        : OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

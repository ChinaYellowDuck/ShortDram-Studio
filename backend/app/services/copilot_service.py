"""AI 导演副驾（Copilot）：自然语言 → 画布操作的规划与执行。

架构：
1. `plan()`：把用户指令 + 画布快照交给 LLM，得到一组 Skill 调用（JSON 计划）；
2. `execute()`：按计划依次调用 `CopilotSkillService` 的 Skill；
3. `chat()`：plan + execute 一步到位，返回结构化结果供前端刷新画布。

离线能力：LLM 供应商为 mock 时使用 `copilot_planner.MockPlanner`，
因此无任何 Key 也能完整演示与自动化测试。
"""

from __future__ import annotations

import json
import re
from typing import Any

from loguru import logger
from sqlalchemy.orm import Session

from app.providers.base import TextProvider
from app.providers.registry import ProviderRegistry
from app.services.copilot_planner import MockPlanner
from app.services.copilot_skill_defs import SKILL_BATCH_CREATE_NODES, SKILL_INSTANTIATE_ASSET
from app.services.copilot_skills import (
    SKILL_INSPECT_BOARD,
    SKILL_SCHEMAS,
    CopilotSkillService,
)
from app.services.exceptions import ValidationError

#: 给 LLM 的规划系统提示词
PLANNER_SYSTEM_PROMPT = """你是 ShortDram Studio 的 AI 导演，负责把用户意图转成画布操作计划。

画布有五类节点：
- text（文本）：inputs=[text_in], outputs=[text_out]。用于剧情/提示词。
- image（图片）：inputs=[prompt_in(text), ref_images(image)], outputs=[image_out]。
- video（视频）：inputs=[prompt_in(text), first_frame(image), last_frame(image), ref_images(image)], outputs=[video_out]。
- audio（音频）：inputs=[text_in(text)], outputs=[audio_out]。
- script（脚本）：inputs=[text_in(text)], outputs=[shots_out(script)]。分镜枢纽。

规则：
1. 只能连接类型兼容的端口；script 的 shots_out 可以流入 text_in / prompt_in。
2. 除 ref_images 外，每个输入端口只能接一条边。
3. 禁止成环。
4. 布局：同一流程从左到右，列间距约 380px；并行分支上下错开约 220px。
5. **资产复用优先**：inspect_board 返回的 `board.assets` 是项目已有（或全局）的
   角色/场景/道具/音频资产。若其中已有合适的角色或场景，**必须**优先用
   `instantiate_asset` 放入画布，而不是新建 image 节点重新生成——这样才能
   保证同一角色跨镜头外观一致。只有资产库里没有可用角色时才新建。

可用 Skill：
- inspect_board：读取画布与资产摘要
- instantiate_asset：{"asset_id", "position_x", "position_y", "title?"} 复用已有资产
- batch_create_nodes / connect_nodes / run_nodes

只输出 JSON，不要任何解释或 Markdown 代码块，格式：
{"summary": "一句话说明", "skills": [
  {"skill": "instantiate_asset", "arguments": {"asset_id": "<board.assets 里的 id>",
   "position_x": 420, "position_y": 0}},
  {"skill": "batch_create_nodes", "arguments": {"nodes": [
    {"node_type": "text", "title": "...", "position_x": 0, "position_y": 0,
     "config": {"text": "..."}}]}},
  {"skill": "connect_nodes", "arguments": {"edges": [
    {"source_node_id": "$0", "source_handle": "text_out",
     "target_node_id": "$1", "target_handle": "text_in"}]}}
]}

节点 ID 无法预知，请用 "$0"、"$1" 按**本轮所有创建动作的先后顺序**指代节点
（instantiate_asset 与 batch_create_nodes 创建的节点共用同一套索引）。"""  # noqa: E501


# ================================================================ 计划解析


def _strip_code_fence(raw: str) -> str:
    text = (raw or "").strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return text


def parse_plan(raw: str) -> dict[str, Any]:
    """把 LLM 输出解析为 {summary, skills} 结构，容忍包裹与前后废话。"""
    cleaned = _strip_code_fence(raw)
    payload: Any = None
    try:
        payload = json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start >= 0 and end > start:
            try:
                payload = json.loads(cleaned[start : end + 1])
            except json.JSONDecodeError:
                payload = None

    if not isinstance(payload, dict):
        raise ValidationError(
            "AI 导演未能生成可解析的计划", details={"raw": (raw or "")[:400]}
        )

    skills = payload.get("skills")
    if not isinstance(skills, list) or not skills:
        raise ValidationError("AI 导演计划中没有可执行的 Skill 调用")

    normalized: list[dict[str, Any]] = []
    for item in skills:
        if not isinstance(item, dict):
            continue
        name = item.get("skill") or item.get("name")
        args = item.get("arguments") or item.get("args") or {}
        if isinstance(name, str) and isinstance(args, dict):
            normalized.append({"skill": name, "arguments": args})

    if not normalized:
        raise ValidationError("AI 导演计划格式不正确（缺少 skill/arguments）")

    return {
        "summary": str(payload.get("summary") or "已生成画布计划"),
        "skills": normalized,
    }


# ================================================================ 服务


class CopilotService:
    """AI 导演副驾：规划 + 执行。"""

    def __init__(self, db: Session, registry: ProviderRegistry | None = None) -> None:
        self.db = db
        self.registry = registry or ProviderRegistry(db)
        self.skills = CopilotSkillService(db)

    # ---------------------------------------------------------------- 规划
    def _provider(self) -> TextProvider:
        return self.registry.text_provider()

    def _is_mock(self) -> bool:
        return getattr(self._provider(), "name", "") == "mock"

    def plan(self, project_id: str, instruction: str) -> dict[str, Any]:
        """生成执行计划（不落地）。"""
        if not instruction or not instruction.strip():
            raise ValidationError("指令不能为空")

        board = self.skills.inspect_board(project_id)

        if self._is_mock():
            logger.info("AI 导演使用离线规则式规划器")
            return MockPlanner().plan(instruction, board)

        provider = self._provider()
        prompt = (
            f"当前画布（{board['node_count']} 节点 / {board['edge_count']} 连线）：\n"
            f"{json.dumps(board, ensure_ascii=False)[:4000]}\n\n"
            f"可用 Skill：{json.dumps(list(SKILL_SCHEMAS.values()), ensure_ascii=False)[:2000]}\n\n"
            f"用户指令：{instruction}"
        )
        result = provider.complete(prompt, system=PLANNER_SYSTEM_PROMPT, max_tokens=3000)
        return parse_plan(result.text)

    # ---------------------------------------------------------------- 执行
    def execute(self, project_id: str, plan: dict[str, Any]) -> dict[str, Any]:
        """按计划依次调用 Skill，处理 $N 占位符引用。"""
        created_node_ids: list[str] = []
        executed: list[dict[str, Any]] = []
        errors: list[dict[str, Any]] = []

        for step_index, step in enumerate(plan.get("skills", [])):
            skill_name = step.get("skill")
            arguments = resolve_placeholders(
                step.get("arguments") or {}, created_node_ids
            )
            try:
                result = self.skills.invoke(skill_name, project_id, arguments)
            except Exception as exc:  # noqa: BLE001  —— 单步失败不应中断整份计划
                errors.append({"step": step_index, "skill": skill_name, "error": str(exc)})
                continue

            if skill_name == SKILL_BATCH_CREATE_NODES:
                created_node_ids.extend(result.get("node_ids", []))
            elif skill_name == SKILL_INSTANTIATE_ASSET:
                # v1.1：资产实例化的节点同样进入 $N 索引，
                # 保证后续 connect_nodes 能引用到它
                node_id = result.get("node_id") or result.get("id")
                if node_id:
                    created_node_ids.append(str(node_id))
            if result.get("errors"):
                errors.extend(
                    {"step": step_index, "skill": skill_name, **item}
                    for item in result["errors"]
                )

            executed.append({"step": step_index, "skill": skill_name, "result": result})

        snapshot = self.skills.inspect_board(project_id)
        return {
            "summary": plan.get("summary", ""),
            "executed": executed,
            "errors": errors,
            "node_count": snapshot["node_count"],
            "edge_count": snapshot["edge_count"],
            "created_node_ids": created_node_ids,
        }

    # ---------------------------------------------------------------- 一步到位
    def chat(
        self,
        project_id: str,
        instruction: str,
        *,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        """规划 + 执行；`dry_run=True` 只返回计划。"""
        plan = self.plan(project_id, instruction)
        if dry_run:
            return {"plan": plan, "dry_run": True}
        result = self.execute(project_id, plan)
        result["plan"] = plan
        return result


def resolve_placeholders(
    arguments: dict[str, Any], created_node_ids: list[str]
) -> dict[str, Any]:
    """把 `$0` / `$1` 替换为本轮创建的节点 ID。"""

    def substitute(value: Any) -> Any:
        if isinstance(value, str):
            match = re.fullmatch(r"\$(\d+)", value.strip())
            if match:
                index = int(match.group(1))
                if 0 <= index < len(created_node_ids):
                    return created_node_ids[index]
            return value
        if isinstance(value, list):
            return [substitute(item) for item in value]
        if isinstance(value, dict):
            return {key: substitute(item) for key, item in value.items()}
        return value

    return substitute(arguments)


__all__ = [
    "CopilotService",
    "MockPlanner",
    "PLANNER_SYSTEM_PROMPT",
    "parse_plan",
    "resolve_placeholders",
    "SKILL_INSPECT_BOARD",
]

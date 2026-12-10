"""Job 服务与线程池 Runner 测试。"""

from __future__ import annotations

import pytest
from app.engine.runner import JobCancelledError, JobRunner, set_runner
from app.models import Job
from app.services.exceptions import ConflictError, NotFoundError, ValidationError
from app.services.job_service import (
    JOB_NODE_RUN,
    STATUS_CANCELLED,
    STATUS_FAILED,
    STATUS_PENDING,
    STATUS_RUNNING,
    STATUS_SUCCESS,
    TERMINAL_STATUSES,
    JobService,
)
from app.services.project_service import ProjectService


@pytest.fixture
def project_id(db_session) -> str:  # noqa: ANN001
    return ProjectService(db_session).create_project(name="Job 测试").id


@pytest.fixture
def job_service(db_session) -> JobService:  # noqa: ANN001
    return JobService(db_session)


class TestJobCreation:
    def test_create_pending_job(self, job_service: JobService, project_id: str) -> None:
        job = job_service.create_job(
            project_id=project_id, job_type=JOB_NODE_RUN, payload={"node_id": "n1"}
        )
        assert job.status == STATUS_PENDING
        assert job.progress == 0.0
        assert job.payload == {"node_id": "n1"}
        assert job.result == {}

    def test_invalid_job_type_rejected(self, job_service: JobService, project_id: str) -> None:
        with pytest.raises(ValidationError, match="不支持的任务类型"):
            job_service.create_job(project_id=project_id, job_type="teleport")

    def test_get_missing_job(self, job_service: JobService) -> None:
        with pytest.raises(NotFoundError):
            job_service.get_job("ghost")

    def test_job_in_project_enforces_ownership(
        self, job_service: JobService, project_id: str
    ) -> None:
        job = job_service.create_job(project_id=project_id, job_type=JOB_NODE_RUN)
        assert job_service.get_job_in_project(project_id, job.id).id == job.id
        with pytest.raises(NotFoundError, match="不属于该项目"):
            job_service.get_job_in_project("other-project", job.id)


class TestJobTransitions:
    def test_running_sets_timestamp(self, job_service: JobService, project_id: str) -> None:
        job = job_service.create_job(project_id=project_id, job_type=JOB_NODE_RUN)
        running = job_service.mark_running(job.id)
        assert running.status == STATUS_RUNNING
        assert running.started_at is not None
        assert running.progress > 0

    def test_progress_is_clamped(self, job_service: JobService, project_id: str) -> None:
        job = job_service.create_job(project_id=project_id, job_type=JOB_NODE_RUN)
        assert job_service.update_progress(job.id, 150).progress == 100.0
        assert job_service.update_progress(job.id, -20).progress == 0.0

    def test_progress_records_stage(self, job_service: JobService, project_id: str) -> None:
        job = job_service.create_job(project_id=project_id, job_type=JOB_NODE_RUN)
        updated = job_service.update_progress(job.id, 42, "调用模型")
        assert updated.result["stage"] == "调用模型"

    def test_success_sets_progress_and_result(
        self, job_service: JobService, project_id: str
    ) -> None:
        job = job_service.create_job(project_id=project_id, job_type=JOB_NODE_RUN)
        done = job_service.mark_success(job.id, {"text": "结果"})
        assert done.status == STATUS_SUCCESS
        assert done.progress == 100.0
        assert done.result == {"text": "结果"}
        assert done.finished_at is not None

    def test_failure_records_message(self, job_service: JobService, project_id: str) -> None:
        job = job_service.create_job(project_id=project_id, job_type=JOB_NODE_RUN)
        failed = job_service.mark_failed(job.id, "模型超时")
        assert failed.status == STATUS_FAILED
        assert failed.error_message == "模型超时"

    def test_failure_message_truncated(self, job_service: JobService, project_id: str) -> None:
        job = job_service.create_job(project_id=project_id, job_type=JOB_NODE_RUN)
        failed = job_service.mark_failed(job.id, "x" * 5000)
        assert len(failed.error_message or "") == 2000

    def test_cancel_pending(self, job_service: JobService, project_id: str) -> None:
        job = job_service.create_job(project_id=project_id, job_type=JOB_NODE_RUN)
        cancelled = job_service.request_cancel(job.id)
        assert cancelled.status == STATUS_CANCELLED
        assert job_service.is_cancelled(job.id) is True

    def test_cancel_after_success_conflicts(
        self, job_service: JobService, project_id: str
    ) -> None:
        job = job_service.create_job(project_id=project_id, job_type=JOB_NODE_RUN)
        job_service.mark_success(job.id, {})
        with pytest.raises(ConflictError, match="无法取消"):
            job_service.request_cancel(job.id)

    def test_terminal_statuses_constant(self) -> None:
        assert {STATUS_SUCCESS, STATUS_FAILED, STATUS_CANCELLED} == TERMINAL_STATUSES


class TestJobQueries:
    def test_list_by_project(self, job_service: JobService, project_id: str) -> None:
        for _ in range(3):
            job_service.create_job(project_id=project_id, job_type=JOB_NODE_RUN)
        jobs, total = job_service.list_jobs(project_id=project_id)
        assert total == 3
        assert len(jobs) == 3

    def test_list_by_status(self, job_service: JobService, project_id: str) -> None:
        first = job_service.create_job(project_id=project_id, job_type=JOB_NODE_RUN)
        job_service.mark_success(first.id, {})
        job_service.create_job(project_id=project_id, job_type=JOB_NODE_RUN)
        jobs, total = job_service.list_jobs(project_id=project_id, status=STATUS_SUCCESS)
        assert total == 1

    def test_active_job_lookup(self, job_service: JobService, project_id: str, db_session) -> None:  # noqa: ANN001
        from app.services.canvas_service import CanvasService

        node = CanvasService(db_session).create_node(project_id, {"node_type": "text"})
        job = job_service.create_job(
            project_id=project_id, job_type=JOB_NODE_RUN, node_id=node.id
        )
        assert job_service.active_job_for_node(node.id).id == job.id
        job_service.mark_success(job.id, {})
        assert job_service.active_job_for_node(node.id) is None

    def test_pagination(self, job_service: JobService, project_id: str) -> None:
        for _ in range(5):
            job_service.create_job(project_id=project_id, job_type=JOB_NODE_RUN)
        jobs, total = job_service.list_jobs(project_id=project_id, limit=2, offset=0)
        assert total == 5
        assert len(jobs) == 2


class TestJobRunner:
    def test_successful_handler(self, db_session) -> None:  # noqa: ANN001
        from app.services.project_service import ProjectService as PS

        project = PS(db_session).create_project(name="Runner")
        job = JobService(db_session).create_job(
            project_id=project.id, job_type=JOB_NODE_RUN
        )
        job_id = job.id
        db_session.commit()

        runner = JobRunner(max_workers=1)

        def handler(jid, payload, report, is_cancelled, db):  # noqa: ANN001, ANN202
            report(50, "半程")
            return {"ok": True}

        runner.submit(job_id, handler)
        runner.wait(job_id, timeout=10)
        runner.shutdown()

        with runner_probe() as probe:
            stored = probe.get(Job, job_id)
            assert stored.status == STATUS_SUCCESS
            assert stored.progress == 100.0
            assert stored.result == {"ok": True}

    def test_failing_handler_marks_failed(self, db_session) -> None:  # noqa: ANN001
        from app.services.project_service import ProjectService as PS

        project = PS(db_session).create_project(name="Runner2")
        job = JobService(db_session).create_job(
            project_id=project.id, job_type=JOB_NODE_RUN
        )
        job_id = job.id
        db_session.commit()

        runner = JobRunner(max_workers=1)

        def handler(jid, payload, report, is_cancelled, db):  # noqa: ANN001, ANN202
            raise RuntimeError("模拟上游失败")

        runner.submit(job_id, handler)
        runner.wait(job_id, timeout=10)
        runner.shutdown()

        with runner_probe() as probe:
            stored = probe.get(Job, job_id)
            assert stored.status == STATUS_FAILED
            assert "模拟上游失败" in (stored.error_message or "")

    def test_cancelled_job_keeps_status(self, db_session) -> None:  # noqa: ANN001
        from app.services.project_service import ProjectService as PS

        project = PS(db_session).create_project(name="Runner3")
        service = JobService(db_session)
        job = service.create_job(project_id=project.id, job_type=JOB_NODE_RUN)
        job_id = job.id
        db_session.commit()

        runner = JobRunner(max_workers=1)

        def handler(jid, payload, report, is_cancelled, db):  # noqa: ANN001, ANN202
            # 模拟取消：在注释写入后返回
            return {"should": "be discarded"}

        # 先标记取消，再提交
        service.request_cancel(job_id)
        db_session.commit()

        runner.submit(job_id, handler)
        runner.wait(job_id, timeout=10)
        runner.shutdown()

        with runner_probe() as probe:
            stored = probe.get(Job, job_id)
            assert stored.status == STATUS_CANCELLED

    def test_job_cancelled_error_is_swallowed(self, db_session) -> None:  # noqa: ANN001
        from app.services.project_service import ProjectService as PS

        project = PS(db_session).create_project(name="Runner4")
        job = JobService(db_session).create_job(
            project_id=project.id, job_type=JOB_NODE_RUN
        )
        job_id = job.id
        db_session.commit()

        runner = JobRunner(max_workers=1)

        def handler(jid, payload, report, is_cancelled, db):  # noqa: ANN001, ANN202
            raise JobCancelledError("停止")

        runner.submit(job_id, handler)
        runner.wait(job_id, timeout=10)
        runner.shutdown()

        with runner_probe() as probe:
            stored = probe.get(Job, job_id)
            # 未标记 cancelled 时应保持 running（异常被吞掉，不覆盖状态）
            assert stored.status in {STATUS_RUNNING, STATUS_CANCELLED}

    def test_pending_count_and_set_runner(self) -> None:
        runner = JobRunner(max_workers=1)
        assert runner.pending_count() == 0
        set_runner(runner)
        assert runner.max_workers == 1
        runner.shutdown()
        set_runner(None)


class runner_probe:  # noqa: N801  —— 上下文管理器风格
    """临时开启独立 Session 读取后台线程写入的结果。"""

    def __enter__(self):  # noqa: ANN204
        from app.database import SessionLocal

        self._session = SessionLocal()
        return self._session

    def __exit__(self, *args):  # noqa: ANN002
        self._session.close()
        return False

"""异步任务执行器：线程池 + 独立 Session + 进度回调。

为什么用线程池而非 asyncio：
`AGENTS.md` 要求「未全面迁移 AsyncSession 前，涉及同步 DB/HTTP 的路由一律使用普通 def」。
生成图片/视频/TTS 都是长耗时的同步 IO，放进后台线程池既满足「禁止同步 HTTP 干等」，
又不需要把整个数据访问层改成异步。

执行流程：
1. `submit(...)` 创建 Job 并投递到线程池；
2. 工作线程内用 `session_scope()` 开独立会话，通过回调更新进度；
3. 每步之前检查取消标记（`JobService.is_cancelled`），支持中途取消；
4. 异常统一捕获为 failed，并把消息写入 Job。
"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any

from app.database import session_scope
from app.services.job_service import (
    JobService,
)
from app.utils.logger import logger

#: 进度回调签名：(progress 0-100, stage 描述)
ProgressCallback = Callable[[float, str], None]

#: 任务处理函数签名：(job_id, payload, report, is_cancelled, db) -> result dict
#:
#: `db` 是 runner 持有的工作会话：handler 必须使用它而不是另开 Session，
#: 否则同一线程内两个 Session 并发写 SQLite 会相互持锁（database is locked）。
JobHandler = Callable[
    [str, dict[str, Any], ProgressCallback, Callable[[], bool], Any], dict[str, Any]
]


class JobCancelledError(Exception):
    """后台任务在执行中被取消（内部信号，不作为失败处理）。"""


class JobRunner:
    """线程池任务执行器（进程内单例）。"""

    def __init__(self, max_workers: int = 4, *, name: str = "shortdram-jobs") -> None:
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix=name)
        self._futures: dict[str, Future[Any]] = {}
        self.max_workers = max_workers

    # ---------------------------------------------------------------- 提交
    def submit(self, job_id: str, handler: JobHandler) -> Future[Any]:
        """把任务投递到线程池。"""
        future = self._executor.submit(self._run_job, job_id, handler)
        self._futures[job_id] = future
        return future

    # ---------------------------------------------------------------- 内部
    def _run_job(self, job_id: str, handler: JobHandler) -> dict[str, Any]:
        """工作线程主体：管理 Session、进度回调与取消检查。

        整个任务在**单个 Session / 单个事务**内完成：handler 通过参数拿到该
        Session 并复用它写业务数据，进度更新也走同一个 Session。这样既保证
        任务原子性，也避免同线程内多 Session 争抢 SQLite 写锁。
        """
        with session_scope() as db:
            service = JobService(db)

            def report(progress: float, stage: str = "") -> None:
                service.update_progress(job_id, progress, stage or None)
                # 立即落库，让前端轮询能看到实时进度（同时结束写事务释放锁）
                db.commit()

            def is_cancelled() -> bool:
                # 先结束当前事务快照，才能读到其他连接写入的取消标记
                db.commit()
                return service.is_cancelled(job_id)

            try:
                service.mark_running(job_id)
                db.commit()

                # 提交前已被取消：直接放弃执行，避免无谓的上游调用
                if service.is_cancelled(job_id):
                    logger.info("任务 {} 在启动前已被取消", job_id)
                    return {}

                job = service.get_job(job_id)
                payload = dict(job.payload or {})

                result = handler(job_id, payload, report, is_cancelled, db)

                # 处理期间被取消：保持 cancelled，不覆盖为 success
                if service.is_cancelled(job_id):
                    logger.info("任务 {} 已取消，丢弃执行结果", job_id)
                    return {}
                service.mark_success(job_id, result)
                return result

            except JobCancelledError:
                logger.info("任务 {} 在阶段中被取消", job_id)
                db.rollback()
                return {}

            except Exception as exc:  # noqa: BLE001  —— 后台任务必须兜底，避免线程静默死亡
                logger.exception("任务 {} 执行失败", job_id)
                # 回滚业务写入，再单独把失败状态落库
                db.rollback()
                if service.is_cancelled(job_id):
                    return {}
                service.mark_failed(job_id, f"{type(exc).__name__}: {exc}")
                return {"error": str(exc)}

            finally:
                self._futures.pop(job_id, None)

    # ---------------------------------------------------------------- 生命周期
    def cancel(self, job_id: str) -> bool:
        """尝试取消尚未开始的任务；已开始的任务由轮询标记感知。"""
        future = self._futures.get(job_id)
        if future is None:
            return False
        return future.cancel()

    def wait(self, job_id: str, timeout: float | None = 30.0) -> Any:
        """等待任务完成（测试与内部调用使用，不用于请求路径）。"""
        future = self._futures.get(job_id)
        if future is None:
            return None
        try:
            return future.result(timeout=timeout)
        except Exception:  # noqa: BLE001  —— 结果已写入 Job，这里只做同步等待
            return None

    def pending_count(self) -> int:
        return len(self._futures)

    def shutdown(self, wait: bool = False) -> None:
        self._executor.shutdown(wait=wait, cancel_futures=True)


class InlineJobRunner(JobRunner):
    """同步等待式执行器：`submit` 阻塞至任务跑完，但在**独立线程**中执行。

    仅用于测试与脚本化场景。之所以仍用线程（而不是直接在当前线程内跑），
    是因为请求处理线程可能仍持有 SQLite 连接/事务；后台任务在独立线程 +
    独立 Session 上执行，才能真实复现生产环境的连接隔离，也避免自锁。
    """

    def __init__(self) -> None:
        super().__init__(max_workers=1, name="shortdram-jobs-inline")

    def submit(self, job_id: str, handler: JobHandler) -> Future[Any]:  # type: ignore[override]
        future = super().submit(job_id, handler)
        future.result(timeout=120)
        return future


#: 进程内单例（测试可替换）
_runner: JobRunner | None = None


def get_runner() -> JobRunner:
    """获取全局 JobRunner（惰性创建）。"""
    global _runner
    if _runner is None:
        _runner = JobRunner()
    return _runner


def set_runner(runner: JobRunner | None) -> None:
    """替换全局 runner（测试注入同步执行器时使用）。"""
    global _runner
    _runner = runner


__all__ = [
    "InlineJobRunner",
    "JobCancelledError",
    "JobHandler",
    "JobRunner",
    "ProgressCallback",
    "get_runner",
    "set_runner",
]

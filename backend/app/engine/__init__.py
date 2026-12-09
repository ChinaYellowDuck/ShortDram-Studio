"""引擎包：纯领域核心（DAG、标脏传播、执行器注册表）。

本包**不得**依赖 FastAPI —— 只允许依赖标准库与 `app.services.exceptions`
（领域异常本身与 HTTP 无关）。
"""

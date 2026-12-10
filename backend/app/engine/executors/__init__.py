"""节点执行器子包。

注意：这里**不做 re-export**。基类 `NodeExecutor` 定义在 `app.engine.executor`，
各执行器子模块反向依赖它；若此处在包初始化时导入子模块，会与
`executor.py` 底部的注册表导入形成循环。请直接从具体子模块导入执行器，
或从 `app.engine.executor` 获取注册表与基类。
"""

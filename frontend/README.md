# ShortDram Studio v1.0 — 前端

Vue 3.5 + TypeScript + Vite 7 + Pinia + Vue Router 4 + Element Plus（Dark）+ `@vue-flow/core`，
深色专业创作工具风格（Dark Studio UI），对标 LibTV。

## 快速开始

```bash
cd frontend
npm install
npm run dev        # http://127.0.0.1:5173
```

后端默认代理到 `http://127.0.0.1:8000`，可用环境变量覆盖：

```bash
VITE_BACKEND_ORIGIN=http://127.0.0.1:8010 npm run dev
```

## 脚本

| 命令 | 说明 |
| :--- | :--- |
| `npm run dev` | 启动开发服务器（含 `/api`、`/media` 代理） |
| `npm run build` | 类型检查（vue-tsc）+ 生产构建 |
| `npm run type-check` | 仅做类型检查 |
| `npm run preview` | 预览生产构建产物 |

## 目录结构

```text
frontend/src/
├── main.ts               # 应用入口（Pinia / Router / Element Plus zh-CN）
├── App.vue
├── router/index.ts       # / 项目大厅 · /canvas/:projectId 画布 · /providers 模型配置
├── styles/
│   ├── tokens.css        # Dark Studio UI 设计令牌
│   ├── element-dark.css  # Element Plus 深色主题覆盖
│   └── main.css          # 全局基础样式
├── api/                  # http.ts（统一错误处理）+ projects / providers / assets / system
├── types/                # project / provider / asset / canvas / common
├── stores/               # projects / providers / canvas（M2 扩展画布状态与撤销栈）
├── components/
│   ├── layout/StudioTopBar.vue
│   └── project/ProjectCard.vue
└── views/
    ├── HomeView.vue      # 项目大厅（卡片网格 / 新建 / 重命名 / 删除 / 搜索）
    ├── CanvasView.vue    # 画布主工作区（M1 深色骨架占位）
    └── ProvidersView.vue # 四类模型配置（CRUD / 设为默认 / 脱敏展示）
```

## Windows 兼容

`vite.config.ts` 中 `server.watch.ignored` 已排除 `**/*.tmpdir*/**`、`**/*.tmp`、
`.git`、`node_modules`、`dist`，避免编辑器临时文件导致的 watch 抖动与 EBUSY。

# ShortDram Studio v1.0 — 一键启动脚本（Windows / PowerShell）
#
# 用法：
#   .\dev.ps1              # 同时启动后端(8000) + 前端(5173)
#   .\dev.ps1 -Backend     # 仅启动后端
#   .\dev.ps1 -Frontend    # 仅启动前端
#   .\dev.ps1 -Migrate     # 先执行 alembic upgrade head，再启动两端

[CmdletBinding()]
param(
    [switch]$Backend,
    [switch]$Frontend,
    [switch]$Migrate
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Definition

$runBackend = $Backend -or (-not $Backend -and -not $Frontend)
$runFrontend = $Frontend -or (-not $Backend -and -not $Frontend)

$backendDir = Join-Path $Root 'backend'
$frontendDir = Join-Path $Root 'frontend'

# ---- 选择后端 Python 解释器（优先 backend/.venv，其次仓库根 .venv）----
function Resolve-Python {
    param([string]$Dir)
    foreach ($candidate in @(
            (Join-Path $Dir '.venv\Scripts\python.exe'),
            (Join-Path $Root '.venv\Scripts\python.exe')
        )) {
        if (Test-Path $candidate) { return $candidate }
    }
    return 'python'
}

$python = Resolve-Python -Dir $backendDir

if ($runBackend) {
    Write-Host "[1/2] 后端准备中：$backendDir" -ForegroundColor Cyan
    Push-Location $backendDir
    try {
        if (-not (Test-Path '.env')) {
            Copy-Item '.env.example' '.env'
            Write-Host '  已从 .env.example 生成 backend/.env' -ForegroundColor DarkGray
        }
        if ($Migrate) {
            Write-Host '  执行 alembic upgrade head ...' -ForegroundColor DarkGray
            & $python -m alembic upgrade head
        }
        Write-Host '  启动 FastAPI： http://127.0.0.1:8000  (文档 /api/docs)' -ForegroundColor Green
        & $python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
    }
    finally {
        Pop-Location
    }
}

if ($runFrontend) {
    Write-Host "[2/2] 前端启动中：$frontendDir" -ForegroundColor Cyan
    Push-Location $frontendDir
    try {
        if (-not (Test-Path 'node_modules')) {
            Write-Host '  安装依赖 npm install ...' -ForegroundColor DarkGray
            npm install
        }
        Write-Host '  前端地址： http://127.0.0.1:5173' -ForegroundColor Green
        npm run dev
    }
    finally {
        Pop-Location
    }
}

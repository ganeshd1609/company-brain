# Company Brain - One-click local startup
# Save this file in the company-brain project root as run.ps1.
# Run from PowerShell:
#   Set-ExecutionPolicy -Scope Process Bypass
#   .\run.ps1

$ErrorActionPreference = "Stop"

$ProjectRoot = $PSScriptRoot
$BackendDir = Join-Path $ProjectRoot "backend"
$FrontendDir = Join-Path $ProjectRoot "frontend"
$BackendPython = Join-Path $BackendDir ".venv\Scripts\python.exe"
$BackendActivate = Join-Path $BackendDir ".venv\Scripts\Activate.ps1"

Write-Host "`n========== COMPANY BRAIN STARTUP ==========" -ForegroundColor Cyan

if (-not (Test-Path (Join-Path $ProjectRoot "docker-compose.yml"))) {
    throw "docker-compose.yml not found. Save run.ps1 in the company-brain project root."
}
if (-not (Test-Path $BackendActivate)) {
    throw "Backend virtual environment not found: $BackendActivate"
}
if (-not (Test-Path (Join-Path $FrontendDir "package.json"))) {
    throw "Frontend package.json not found: $FrontendDir"
}
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "Docker CLI not found. Install Docker Desktop and ensure docker is on PATH."
}

# 1. Start Docker Desktop and wait for the engine.
Write-Host "`n[1/5] Starting Docker Desktop..." -ForegroundColor Yellow
try {
    docker desktop start | Out-Host
} catch {
    Write-Host "Docker Desktop may already be running; checking engine..." -ForegroundColor DarkYellow
}

Write-Host "Waiting for Docker engine..."
$DockerReady = $false
for ($i = 1; $i -le 60; $i++) {
    docker info *> $null
    if ($LASTEXITCODE -eq 0) {
        $DockerReady = $true
        break
    }
    Start-Sleep -Seconds 2
}
if (-not $DockerReady) {
    throw "Docker engine did not become ready within 120 seconds. Open Docker Desktop and run this script again."
}

# 2. Start PostgreSQL and Neo4j.
Write-Host "`n[2/5] Starting PostgreSQL and Neo4j..." -ForegroundColor Yellow
Push-Location $ProjectRoot
try {
    docker compose up -d postgres neo4j
    if ($LASTEXITCODE -ne 0) { throw "docker compose up -d postgres neo4j failed." }
    docker compose ps
} finally {
    Pop-Location
}

# 3. Load TechMart graph.
Write-Host "`n[3/5] Loading TechMart knowledge graph..." -ForegroundColor Yellow
Push-Location $BackendDir
try {
    & $BackendPython -m app.graph.load_techmart_graph
    if ($LASTEXITCODE -ne 0) {
        Write-Warning "Graph loader failed. Check Neo4j status/credentials; you can rerun the loader manually."
    }
} finally {
    Pop-Location
}

# 4. Launch backend and frontend in separate PowerShell windows.
Write-Host "`n[4/5] Launching backend and frontend..." -ForegroundColor Yellow
$BackendCommand = "& '.\.venv\Scripts\Activate.ps1'; uvicorn app.main:app --reload"
Start-Process -FilePath "powershell.exe" -WorkingDirectory $BackendDir `
    -ArgumentList @("-NoExit", "-ExecutionPolicy", "Bypass", "-Command", $BackendCommand)

Start-Process -FilePath "powershell.exe" -WorkingDirectory $FrontendDir `
    -ArgumentList @("-NoExit", "-ExecutionPolicy", "Bypass", "-Command", "npm run dev")

# Allow development servers to initialize.
Start-Sleep -Seconds 5

# 5. Open browser tabs.
Write-Host "`n[5/5] Opening application links..." -ForegroundColor Yellow
Start-Process "http://localhost:5173/"
Start-Process "http://127.0.0.1:8000/docs"
Start-Process "http://localhost:7474/"

Write-Host "`n========== STARTUP LAUNCHED ==========" -ForegroundColor Green
Write-Host "Frontend:    http://localhost:5173/"
Write-Host "Backend:     http://127.0.0.1:8000/"
Write-Host "Swagger:     http://127.0.0.1:8000/docs"
Write-Host "Neo4j:       http://localhost:7474/"
Write-Host "`nKeep the backend and frontend PowerShell windows open."
Write-Host "Stop app servers with Ctrl+C in their respective windows."
Write-Host "To stop database containers: docker compose down (from project root)."

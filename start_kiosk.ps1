# Mukujo kiosk one-command launcher.
#
#   powershell -ExecutionPolicy Bypass -File start_kiosk.ps1            # start everything + open browser
#   powershell -ExecutionPolicy Bypass -File start_kiosk.ps1 -NoBrowser # start services only
#   powershell -ExecutionPolicy Bypass -File start_kiosk.ps1 -Kiosk     # open in Edge fullscreen kiosk mode
#   powershell -ExecutionPolicy Bypass -File start_kiosk.ps1 -Sqlite    # content store in a local file instead
#
# The content store is PostgreSQL + pgvector by default - the same engine deployment runs, so a
# porting bug cannot hide until release day. This script starts that container for you; Docker
# Desktop has to be running. -Sqlite falls back to the single-file store and needs nothing.
# Retrieval is identical either way: verified on all 100 vectors, top-5 order 100/100, max
# cosine delta 2.4e-7.
#
# Checks/starts, in order: Ollama (LLM, optional), F5-TTS-THAI backend (Thai voice,
# optional), then the kiosk API under a crash watchdog (auto-restarts if it exits).
# Each optional dependency that is missing degrades gracefully and is reported.

param(
    [switch]$NoBrowser,
    [switch]$Kiosk,
    [switch]$Sqlite,
    [switch]$Serve   # internal: run the kiosk API watchdog loop in this window
)

$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$F5Dir = Join-Path (Split-Path -Parent $Root) "experiments\web-speech-api"
$KioskUrl = "http://127.0.0.1:8765/webapp/kiosk.html"

# The engine is chosen by one environment variable and content_db.py defaults it to PostgreSQL.
# -Sqlite sets it to an empty string, which is what the code reads as "use the file".
if ($Sqlite) {
    # A single space, not "". PowerShell deletes an environment variable when you assign it
    # the empty string, so `$env:X = ""` leaves content_db.py reading its own default - which
    # is PostgreSQL, the exact thing -Sqlite is asking to avoid. The reader strips whitespace,
    # so a space arrives as the empty value the code is looking for.
    $env:MUKUJO_KIOSK_DATABASE_URL = " "
    Write-Host "  content store: SQLite file (data_processed/mukujo_content.db)" -ForegroundColor Yellow
} elseif (-not $Serve) {
    Write-Host "Starting PostgreSQL + pgvector..." -ForegroundColor Cyan
    docker compose up -d postgres
    $ready = $false
    foreach ($attempt in 1..30) {
        docker exec mukujo-kiosk-postgres-1 pg_isready -U mukujo -d mukujo *> $null
        if ($?) { $ready = $true; break }
        Start-Sleep -Seconds 2
    }
    if (-not $ready) {
        Write-Host "postgres did not become ready - is Docker Desktop running?" -ForegroundColor Red
        Write-Host "run with -Sqlite to start without it." -ForegroundColor Red
        exit 1
    }
    Write-Host "  content store: PostgreSQL + pgvector" -ForegroundColor Green
    Write-Host "  first run only: python -X utf8 scripts/migrate_from_json.py"
}

# ---- internal watchdog mode: the kiosk API runs here and restarts on crash ----
if ($Serve) {
    $host.UI.RawUI.WindowTitle = "Mukujo kiosk API (watchdog)"
    Set-Location $Root
    $env:PYTHONIOENCODING = "utf-8"
    $env:MUKUJO_KIOSK_USE_OLLAMA = "1"
    $env:MUKUJO_KIOSK_USE_STT = "1"
    $env:MUKUJO_KIOSK_USE_TTS = "1"
    $env:MUKUJO_KIOSK_USE_EMBEDDINGS = "1"
    while ($true) {
        # 0.0.0.0 is required: phones must reach the server for the QR mobile hand-off.
        python -X utf8 -m uvicorn scripts.grand_quartier_kiosk_api:app --host 0.0.0.0 --port 8765
        Write-Host ""
        Write-Host "kiosk server exited - restarting in 3s (close this window to stop)" -ForegroundColor Yellow
        Start-Sleep 3
    }
    exit
}

function Test-Http($url) {
    try {
        $response = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 3
        return $response.StatusCode -eq 200
    } catch { return $false }
}

function Wait-Http($url, $seconds) {
    for ($i = 0; $i -lt $seconds; $i++) {
        if (Test-Http $url) { return $true }
        Start-Sleep 1
    }
    return $false
}

function Step($n, $text) { Write-Host "[$n/3] $text" -ForegroundColor Cyan }
function Ok($text) { Write-Host "      OK  $text" -ForegroundColor Green }
function Warn($text) { Write-Host "      !!  $text" -ForegroundColor Yellow }

Write-Host ""
Write-Host "=== Mukujo kiosk launcher ===" -ForegroundColor Magenta

# ---- 1. Ollama (optional: LLM answers + semantic search) ----
Step 1 "Ollama (LLM) on :11434"
if (Test-Http "http://127.0.0.1:11434/api/tags") {
    Ok "already running"
} else {
    try { Start-Process "ollama" "serve" -WindowStyle Hidden } catch {}
    if (Wait-Http "http://127.0.0.1:11434/api/tags" 15) { Ok "started" }
    else { Warn "not available - kiosk runs with deterministic answers only" }
}
try {
    $tags = (Invoke-RestMethod "http://127.0.0.1:11434/api/tags" -TimeoutSec 3).models.name
    if ($tags -notcontains "qwen3:4b-instruct") { Warn "model qwen3:4b-instruct not pulled (run: ollama pull qwen3:4b-instruct)" }
    if ($tags -notcontains "bge-m3:latest" -and $tags -notcontains "bge-m3") { Warn "model bge-m3 not pulled - semantic search disabled (run: ollama pull bge-m3)" }
} catch {}

# ---- 2. F5-TTS-THAI backend (optional: Thai voice) ----
Step 2 "F5-TTS-THAI (Thai voice) on :8000"
if (Test-Http "http://127.0.0.1:8000/api/v1/health") {
    Ok "already running"
} else {
    $f5python = Join-Path $F5Dir ".venv-f5\Scripts\python.exe"
    if (Test-Path $f5python) {
        $env:PYTHONIOENCODING = "utf-8"
        Start-Process -FilePath $f5python `
            -ArgumentList "-X", "utf8", "-m", "uvicorn", "f5_backend:app", "--host", "127.0.0.1", "--port", "8000" `
            -WorkingDirectory $F5Dir -WindowStyle Minimized
        if (Wait-Http "http://127.0.0.1:8000/api/v1/health" 45) { Ok "started (model warms in the background, ~20s; health answers immediately)" }
        else { Warn "did not come up in 45s - Thai voice may be unavailable" }
    } else {
        Warn "venv not found at $f5python - Thai voice off"
    }
}

# ---- 3. Kiosk API under a watchdog ----
Step 3 "Kiosk API on :8765 (with crash watchdog)"
$existing = Get-NetTCPConnection -LocalPort 8765 -State Listen -ErrorAction SilentlyContinue
if ($existing) {
    Warn "port 8765 in use (PID $($existing[0].OwningProcess)) - stopping the old server"
    Stop-Process -Id $existing[0].OwningProcess -Force -ErrorAction SilentlyContinue
    Start-Sleep 1
}
$serveArgs = @("-ExecutionPolicy", "Bypass", "-File", "`"$($MyInvocation.MyCommand.Path)`"", "-Serve")
if ($Sqlite) { $serveArgs += "-Sqlite" }
Start-Process powershell -ArgumentList $serveArgs -WindowStyle Minimized
if (Wait-Http "http://127.0.0.1:8765/api/health" 90) {
    $health = Invoke-RestMethod "http://127.0.0.1:8765/api/health" -TimeoutSec 5
    Ok "up - llm:$($health.llm_enabled) stt:$($health.stt_enabled) tts:$($health.tts_enabled) en-voice:$($health.tts_english_enabled)"
    Ok "phones (QR hand-off): $($health.public_base_url)/webapp/kiosk.html"
} else {
    Warn "health check failed after 90s - check the 'Mukujo kiosk API' window for errors"
}

# ---- open the kiosk ----
if (-not $NoBrowser) {
    if ($Kiosk) {
        # Edge kiosk mode: fullscreen, no chrome - closest to real kiosk hardware.
        try { Start-Process "msedge" "--kiosk $KioskUrl --edge-kiosk-type=fullscreen" }
        catch { Start-Process $KioskUrl }
    } else {
        Start-Process $KioskUrl
    }
}

Write-Host ""
Write-Host "Kiosk:     $KioskUrl" -ForegroundColor Magenta
Write-Host "Analytics: http://127.0.0.1:8765/webapp/admin.html" -ForegroundColor Magenta
Write-Host "To stop: close the minimized 'Mukujo kiosk API (watchdog)' window." -ForegroundColor DarkGray

[CmdletBinding()]
param(
    [int]$Port = 8501,
    [switch]$Install
)

$ErrorActionPreference = "Stop"
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot ".")).Path
$requirements = Join-Path $projectRoot "requirements.txt"
$venvPython = Join-Path $projectRoot ".venv\Scripts\python.exe"

function Fail([string]$Message) {
    Write-Host "`nGridPilot AI could not start.`n$Message" -ForegroundColor Red
    exit 1
}

if (-not (Test-Path $requirements -PathType Leaf)) {
    Fail "requirements.txt is missing. Run this launcher from a complete repository clone."
}

if (-not (Test-Path $venvPython -PathType Leaf)) {
    $systemPython = Get-Command python -ErrorAction SilentlyContinue
    if ($null -eq $systemPython) {
        Fail "Python was not found. Install Python 3.12–3.14, then create the environment with: python -m venv .venv"
    }
    Write-Host "No local .venv was found. Create it with:"
    Write-Host "  python -m venv .venv"
    Write-Host "  .\.venv\Scripts\python.exe -m pip install -r requirements.txt"
    Fail "The launcher will not silently use a machine-wide Python installation."
}

if ($Install) {
    Write-Host "Installing the pinned GridPilot dependencies..." -ForegroundColor Cyan
    & $venvPython -m pip install --upgrade pip
    if ($LASTEXITCODE -ne 0) { Fail "pip could not be upgraded. Check network access and try again." }
    & $venvPython -m pip install -r $requirements
    if ($LASTEXITCODE -ne 0) { Fail "Dependency installation failed. Run the pip command above for the full error." }
}

$dependencyCheck = @'
import importlib.util
missing = [name for name in ("streamlit", "pyarrow", "pandas", "plotly", "openpyxl") if importlib.util.find_spec(name) is None]
if missing:
    print("MISSING:" + "|".join(missing))
else:
    try:
        import pyarrow.compute
    except ImportError as exc:
        print("ARROW_DLL_ERROR:" + str(exc))
    else:
        print("OK")
'@
$dependencyScript = Join-Path $env:TEMP "gridpilot_dependency_check_$PID.py"
Set-Content -Path $dependencyScript -Value $dependencyCheck -Encoding UTF8
try {
    $dependencyStatus = (& $venvPython $dependencyScript).Trim()
    $dependencyExit = $LASTEXITCODE
} finally {
    Remove-Item $dependencyScript -Force -ErrorAction SilentlyContinue
}
if ($dependencyExit -ne 0) { Fail "The local Python environment could not run. Recreate .venv and install requirements.txt." }
if ($dependencyStatus -like "MISSING:*") {
    Fail "Missing dependencies: $($dependencyStatus.Substring(8)). Install them with: .\.venv\Scripts\python.exe -m pip install -r requirements.txt"
}
if ($dependencyStatus -like "ARROW_DLL_ERROR:*") {
    Fail "pyarrow's native DLL is blocked in this Python environment. Streamlit requires Arrow for dataframe and chart serialization. Recreate the venv outside a synced/application-controlled folder (see README.md), then install requirements.txt. Original error: $($dependencyStatus.Substring(17))"
}

if ($Port -lt 1 -or $Port -gt 65535) {
    Fail "Port must be between 1 and 65535."
}

function Test-PortInUse([int]$CandidatePort) {
    try {
        $connection = Get-NetTCPConnection -LocalPort $CandidatePort -State Listen -ErrorAction Stop
        return $null -ne $connection
    } catch {
        return $false
    }
}

$requestedPort = $Port
if (Test-PortInUse $Port) {
    $fallbackFound = $false
    for ($candidate = $Port + 1; $candidate -le $Port + 10; $candidate++) {
        if (-not (Test-PortInUse $candidate)) {
            $Port = $candidate
            $fallbackFound = $true
            break
        }
    }
    if (-not $fallbackFound) {
        Fail "Ports $requestedPort–$($Port + 10) are already in use. Stop the existing Streamlit process or choose another port with -Port 8510."
    }
    Write-Host "Port $requestedPort is busy; using fallback port $Port." -ForegroundColor Yellow
}

Set-Location $projectRoot
Write-Host "Starting GridPilot AI from $projectRoot" -ForegroundColor Cyan
Write-Host "Open http://localhost:$Port after Streamlit is ready." -ForegroundColor Green
& $venvPython -m streamlit run dashboard.py --server.headless true --server.port $Port
if ($LASTEXITCODE -ne 0) {
    Fail "Streamlit exited with code $LASTEXITCODE. If the port was closed by another process, retry with -Port 8510."
}

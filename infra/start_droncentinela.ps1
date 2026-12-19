$ErrorActionPreference = "SilentlyContinue"
$port = 8010
$existing = Get-NetTCPConnection -LocalPort $port -State Listen | Select-Object -First 1
if ($existing) { exit 0 }
$env:DEMO_PUBLIC = "0"
if (-not $env:TRUST_CF_HEADER) { $env:TRUST_CF_HEADER = "1" }
$envFile = Join-Path $PSScriptRoot ".env"
if (Test-Path $envFile) {
    foreach ($line in (Get-Content $envFile)) {
        if ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$') {
            $k = $Matches[1]
            $v = $Matches[2].Trim('"', "'")
            if (-not [Environment]::GetEnvironmentVariable($k, "Process")) {
                [Environment]::SetEnvironmentVariable($k, $v, "Process")
            }
        }
    }
}
if (-not $env:SECRET_KEY -or -not $env:ADMIN_KEY) {
    throw "Faltan SECRET_KEY o ADMIN_KEY en infra/.env (fail-fast)"
}
$env:DATABASE_URL = "sqlite+pysqlite:///C:/Users/Usuario/Desktop/DronCentinela/infra/droncentinela.db"
Set-Location "C:\Users\Usuario\Desktop\DronCentinela\backend"
Start-Process -FilePath python -ArgumentList '-m','uvicorn','app.main:app','--host','0.0.0.0','--port','8010' -WindowStyle Hidden

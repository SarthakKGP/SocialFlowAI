param([switch]$SkipBuild)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$originalPath = $env:Path
Push-Location $projectRoot
try {
    if (-not (Test-Path '.\.venv\Scripts\python.exe')) { throw 'Set up the Python environment from README.md first.' }
    if (-not $SkipBuild) {
        Push-Location '.\frontend'
        try {
            npm.cmd ci --no-fund --no-audit
            if ($LASTEXITCODE -ne 0) { throw 'Frontend dependency installation failed.' }
            npm.cmd run build
            if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed.' }
        } finally { Pop-Location }
    }
    if (-not (Test-Path '.\frontend\dist\index.html')) { throw 'Run this script without -SkipBuild to build the dashboard.' }
    $mediaTools = Join-Path $projectRoot '.venv\ffmpeg-tools'
    if (Test-Path -LiteralPath $mediaTools -PathType Container) {
        $probe = Get-ChildItem -LiteralPath $mediaTools -Filter 'ffprobe.exe' -File -Recurse |
            Where-Object { Test-Path -LiteralPath (Join-Path $_.DirectoryName 'ffmpeg.exe') -PathType Leaf } |
            Sort-Object FullName | Select-Object -First 1
        if ($probe) { $env:Path = "$($probe.DirectoryName);$env:Path" }
    }
    .\.venv\Scripts\python.exe -m scripts.dashboard
    if ($LASTEXITCODE -ne 0) { throw 'Dashboard password setup failed.' }
    Write-Host 'Open http://127.0.0.1:8010 and sign in with DASHBOARD_PASSWORD from the ignored .env.dashboard file.'
    .\.venv\Scripts\python.exe -m uvicorn backend.dashboard:app --host 127.0.0.1 --port 8010 --no-access-log --no-proxy-headers
    if ($LASTEXITCODE -ne 0) { throw 'Dashboard server failed.' }
} finally {
    $env:Path = $originalPath
    Pop-Location
}

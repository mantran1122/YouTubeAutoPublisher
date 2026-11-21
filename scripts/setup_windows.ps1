# DangVideoTuDong - Setup Script for Windows
Write-Host "=========================================" -ForegroundColor Cyan
Write-Host " DangVideoTuDong - Khoi tao he thong" -ForegroundColor Cyan
Write-Host "=========================================" -ForegroundColor Cyan

# 1. Kiem tra thu muc
$rootDir = Split-Path -Parent $PSScriptRoot
Set-Location $rootDir

Write-Host "`n[1/5] Tao cac thu muc luu tru..." -ForegroundColor Yellow
$folders = @("storage\staging", "storage\thumbnails", "storage\transcripts", "storage\logs", "storage\mcp", "bin", "secrets")
foreach ($f in $folders) {
    if (-not (Test-Path $f)) {
        New-Item -ItemType Directory -Force -Path $f | Out-Null
        Write-Host "  + Da tao: $f" -ForegroundColor Green
    }
}

# 2. Kiem tra va tai MCP Binary
Write-Host "`n[2/5] Kiem tra MCP Uploader Binary..." -ForegroundColor Yellow
$mcpExe = "bin\youtube-uploader-mcp-windows-amd64.exe"
$expectedHash = "5004741158a4d6843f581c59da59516a3d109a9a9ae7acbff27fdab65160ca54"

if (Test-Path $mcpExe) {
    $currentHash = (Get-FileHash -Path $mcpExe -Algorithm SHA256).Hash.ToLower()
    if ($currentHash -eq $expectedHash) {
        Write-Host "  + Binary MCP hop le (SHA256 Match OK)." -ForegroundColor Green
    } else {
        Write-Host "  ! SHA256 binary khong khop, dang tai lai..." -ForegroundColor Yellow
        Invoke-WebRequest -Uri "https://github.com/anwerj/youtube-uploader-mcp/releases/download/v0.3.1/youtube-uploader-mcp-windows-amd64.exe" -OutFile $mcpExe
    }
} else {
    Write-Host "  + Dang tai binary MCP uploader tu GitHub Release..." -ForegroundColor Cyan
    Invoke-WebRequest -Uri "https://github.com/anwerj/youtube-uploader-mcp/releases/download/v0.3.1/youtube-uploader-mcp-windows-amd64.exe" -OutFile $mcpExe
    Write-Host "  + Tai binary thanh cong." -ForegroundColor Green
}

# 3. Cai dat thu vien Python
Write-Host "`n[3/5] Cai dat thu vien Backend Python..." -ForegroundColor Yellow
python -m pip install -r backend\requirements.txt

# 4. Cai dat va build Frontend
Write-Host "`n[4/5] Cai dat va build Frontend React..." -ForegroundColor Yellow
Push-Location frontend
npm install
npm run build
Pop-Location

# 5. Kiem tra file cau hinh
Write-Host "`n[5/5] Kiem tra file cau hinh .env..." -ForegroundColor Yellow
if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "  + Da tao file .env tu .env.example" -ForegroundColor Green
} else {
    Write-Host "  + File .env da ton tai." -ForegroundColor Green
}

Write-Host "`n=========================================" -ForegroundColor Green
Write-Host " Khoi tao thanh cong! Hay chay start_windows.bat de khoi dong ung dung." -ForegroundColor Green
Write-Host "=========================================" -ForegroundColor Green

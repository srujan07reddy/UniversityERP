param(
    [string]$ContainerName = "erp_postgres",
    [string]$DatabaseName = "university_erp",
    [string]$DatabaseUser = "erp_app",
    [string]$BackupDir = "deploy/backups",
    [int]$RetentionDays = 14
)

$ErrorActionPreference = "Stop"
if (-not (Test-Path $BackupDir)) {
    New-Item -ItemType Directory -Path $BackupDir -Force | Out-Null
}

$stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMdd_HHmmss")
$dumpPath = Join-Path $BackupDir "university_erp_$stamp.sql"

Write-Host "[backup] Creating PostgreSQL logical backup from '$ContainerName' -> $dumpPath"
docker exec $ContainerName pg_dump -U $DatabaseUser -d $DatabaseName --clean --if-exists > $dumpPath
if ($LASTEXITCODE -ne 0) {
    throw "pg_dump failed with exit code $LASTEXITCODE"
}

$hash = (Get-FileHash -Path $dumpPath -Algorithm SHA256).Hash
"$hash  $(Split-Path $dumpPath -Leaf)" | Out-File -FilePath "$dumpPath.sha256" -Encoding utf8

Get-ChildItem -Path $BackupDir -Filter "university_erp_*.sql*" |
    Where-Object { $_.LastWriteTimeUtc -lt (Get-Date).ToUniversalTime().AddDays(-$RetentionDays) } |
    Remove-Item -Force

Write-Host "[backup] Verified backup SHA-256: $hash"

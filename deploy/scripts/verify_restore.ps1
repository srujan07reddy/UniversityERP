param(
    [string]$ContainerName = "erp_postgres",
    [string]$DatabaseUser = "erp_app",
    [Parameter(Mandatory=$true)][string]$BackupFile
)

$ErrorActionPreference = "Stop"
$checksumFile = "$BackupFile.sha256"
if (-not (Test-Path $BackupFile) -or -not (Test-Path $checksumFile)) {
    throw "Missing backup or checksum file: $BackupFile"
}

$expected = ((Get-Content $checksumFile -Raw).Split(" ")[0]).Trim().ToUpperInvariant()
$actual = (Get-FileHash -Path $BackupFile -Algorithm SHA256).Hash.ToUpperInvariant()
if ($expected -ne $actual) {
    throw "SHA-256 mismatch! Expected=$expected Actual=$actual"
}

$drillDb = "erp_dr_verify_$(Get-Random -Minimum 1000 -Maximum 9999)"
Write-Host "[dr-verify] Checksum OK. Creating ephemeral verification database '$drillDb'..."
docker exec $ContainerName psql -U $DatabaseUser -d postgres -c "CREATE DATABASE $drillDb;" | Out-Null
try {
    Get-Content $BackupFile -Raw | docker exec -i $ContainerName psql -U $DatabaseUser -d $drillDb | Out-Null
    $tableCount = (docker exec $ContainerName psql -U $DatabaseUser -d $drillDb -t -A -c "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='public';").Trim()
    Write-Host "[dr-verify] Restore drill succeeded! Verified $tableCount public tables in '$drillDb'."
}
finally {
    docker exec $ContainerName psql -U $DatabaseUser -d postgres -c "DROP DATABASE IF EXISTS $drillDb WITH (FORCE);" | Out-Null
    Write-Host "[dr-verify] Cleaned up ephemeral database '$drillDb'."
}

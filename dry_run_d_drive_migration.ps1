$ErrorActionPreference = "Stop"

$workspace = "C:\Development\projects\ai-disk-organizer"
$planPath = Join-Path $workspace "reports\d-drive-migration-plan.json"
$reportPath = Join-Path $workspace "reports\d-drive-migration-dry-run.txt"

if (-not (Test-Path $planPath)) {
    throw "Missing migration plan: $planPath"
}

$plan = Get-Content $planPath -Raw | ConvertFrom-Json
$moveCandidates = $plan | Where-Object { $_.MoveType -in @("direct", "split", "review") -and -not [string]::IsNullOrWhiteSpace($_.DestinationPath) }

$lines = @()
$lines += "D Drive migration dry-run"
$lines += "Generated: $(Get-Date -Format "yyyy-MM-dd HH:mm:ss zzz")"
$lines += ""

foreach ($item in ($moveCandidates | Sort-Object SizeBytes -Descending)) {
    $destParent = Split-Path -Parent $item.DestinationPath
    $collision = Test-Path -LiteralPath $item.DestinationPath
    $parentExists = Test-Path -LiteralPath $destParent
    $lines += "Name: $($item.Name)"
    $lines += "Source: $($item.SourcePath)"
    $lines += "Destination: $($item.DestinationPath)"
    $lines += "MoveType: $($item.MoveType)"
    $lines += "Risk: $($item.Risk)"
    $lines += "Size: $($item.SizeText)"
    $lines += "Destination parent exists: $parentExists"
    $lines += "Destination collision: $collision"
    $lines += "Reason: $($item.Reason)"
    $lines += ""
}

Set-Content -LiteralPath $reportPath -Value $lines -Encoding UTF8
Write-Output "Wrote dry-run report to $reportPath"

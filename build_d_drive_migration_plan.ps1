$ErrorActionPreference = "Stop"

$workspace = "C:\Development\projects\ai-disk-organizer"
$reportDir = Join-Path $workspace "reports"
$summaryPath = Join-Path $workspace "d_drive_top_level_summary.json"
$jsonOut = Join-Path $reportDir "d-drive-migration-plan.json"
$csvOut = Join-Path $reportDir "d-drive-migration-plan.csv"

if (-not (Test-Path $summaryPath)) {
    throw "Missing summary file: $summaryPath"
}

function Normalize-SizeText([double]$bytes) {
    if ($bytes -ge 1TB) { return "{0:N2} TB" -f ($bytes / 1TB) }
    if ($bytes -ge 1GB) { return "{0:N2} GB" -f ($bytes / 1GB) }
    if ($bytes -ge 1MB) { return "{0:N2} MB" -f ($bytes / 1MB) }
    if ($bytes -ge 1KB) { return "{0:N2} KB" -f ($bytes / 1KB) }
    return "{0:N0} B" -f $bytes
}

$summary = Get-Content $summaryPath -Raw | ConvertFrom-Json
$rootItems = Get-ChildItem -LiteralPath "D:\" -Force

$rules = @{
    "download" = @{
        Destination = "D:\Active\Inbox\Downloads"
        MoveType = "direct"
        Reason = "General intake folder should become the active inbox."
        Risk = "low"
    }
    "Dev" = @{
        Destination = "D:\Active\Work\Dev"
        MoveType = "direct"
        Reason = "Development work is active-use content."
        Risk = "low"
    }
    "GoogleDrive" = @{
        Destination = "D:\Active\Work\Cloud\GoogleDrive"
        MoveType = "direct"
        Reason = "Cloud-synced working files belong in active work storage."
        Risk = "low"
    }
    "My Document" = @{
        Destination = "D:\Active\Work\Documents"
        MoveType = "direct"
        Reason = "Personal documents should live in active work/documents."
        Risk = "low"
    }
    "Music" = @{
        Destination = "D:\Active\Media\Music"
        MoveType = "direct"
        Reason = "Curated music library is active media."
        Risk = "medium"
    }
    "pic" = @{
        Destination = "D:\Active\Media\Pictures"
        MoveType = "direct"
        Reason = "Picture library should be in active media."
        Risk = "low"
    }
    "Tool" = @{
        Destination = "D:\Active\Apps\Tools"
        MoveType = "direct"
        Reason = "Utilities belong in the apps/tools area."
        Risk = "low"
    }
    "StreamFab" = @{
        Destination = "D:\Active\Apps\StreamFab"
        MoveType = "direct"
        Reason = "App-managed files belong under Active\\Apps."
        Risk = "low"
    }
    "StreamGaGa" = @{
        Destination = "D:\Active\Apps\StreamGaGa"
        MoveType = "direct"
        Reason = "App-managed files belong under Active\\Apps."
        Risk = "low"
    }
    "Books" = @{
        Destination = "D:\Archive\Reading\Books"
        MoveType = "direct"
        Reason = "Books are mostly archival/reference content."
        Risk = "low"
    }
    "comics" = @{
        Destination = "D:\Archive\Reading\Comics"
        MoveType = "direct"
        Reason = "Comics are mostly archival/reference content."
        Risk = "low"
    }
    "Video Archive" = @{
        Destination = "D:\Archive\Media\Video"
        MoveType = "split"
        Reason = "Large archive should be subdivided into concerts, TV, rips, and legacy."
        Risk = "medium"
    }
    "tv" = @{
        Destination = "D:\Archive\Media\Video\TV"
        MoveType = "direct"
        Reason = "TV library is stable archive media."
        Risk = "low"
    }
    "PSP" = @{
        Destination = "D:\Archive\Games\PSP"
        MoveType = "direct"
        Reason = "PSP collection is cold-storage game content."
        Risk = "low"
    }
    "NDS" = @{
        Destination = "D:\Archive\Games\NDS"
        MoveType = "direct"
        Reason = "NDS collection is cold-storage game content."
        Risk = "low"
    }
    "3DS" = @{
        Destination = "D:\Archive\Games\3DS"
        MoveType = "direct"
        Reason = "3DS content is cold-storage game content."
        Risk = "low"
    }
    "retroarch" = @{
        Destination = "D:\Archive\Games\Retroarch"
        MoveType = "direct"
        Reason = "Retro emulator assets are long-term cold-storage content."
        Risk = "low"
    }
    "flv" = @{
        Destination = "D:\Archive\Media\FLV-Legacy"
        MoveType = "direct"
        Reason = "Legacy FLV media belongs in archival video storage."
        Risk = "low"
    }
    "Games" = @{
        Destination = "D:\Archive\Games\PC"
        MoveType = "split"
        Reason = "Games should be split between active-current and archived PC images."
        Risk = "medium"
    }
    "Music.Spotify" = @{
        Destination = "D:\Archive\Media\Music"
        MoveType = "split"
        Reason = "Folder mixes music, images, downloads, and videos; requires content split."
        Risk = "high"
    }
    "VideoByte" = @{
        Destination = "D:\Active\Apps\VideoByte"
        MoveType = "split"
        Reason = "Tool output may need separation between retained exports and app output."
        Risk = "medium"
    }
    "VideoByte Temp" = @{
        Destination = "D:\Active\Apps\VideoByte\Temp"
        MoveType = "direct"
        Reason = "Temporary tool output belongs under app temp storage."
        Risk = "low"
    }
    "Video" = @{
        Destination = "D:\Archive\Media\Video\Legacy"
        MoveType = "review"
        Reason = "Folder is currently empty/unclear and should be validated before placement."
        Risk = "low"
    }
    "Amazon music" = @{
        Destination = "D:\Archive\Media\Music\Amazon"
        MoveType = "review"
        Reason = "Small folder likely tied to old music app data; verify before moving."
        Risk = "low"
    }
    '$RECYCLE.BIN' = @{
        Destination = ""
        MoveType = "ignore"
        Reason = "System-managed recycle bin should not be moved."
        Risk = "none"
    }
    "System Volume Information" = @{
        Destination = ""
        MoveType = "ignore"
        Reason = "System-managed metadata folder should not be moved."
        Risk = "none"
    }
    "msdownld.tmp" = @{
        Destination = ""
        MoveType = "ignore"
        Reason = "Temporary/system folder should not be moved by this plan."
        Risk = "none"
    }
}

$plan = foreach ($item in $rootItems) {
    if ($item.Name -in @("Active", "Archive")) {
        continue
    }

    $summaryItem = $summary | Where-Object { $_.Name -eq $item.Name } | Select-Object -First 1
    $rule = $rules[$item.Name]
    $isDirectory = $item.PSIsContainer

    if (-not $isDirectory) {
        [PSCustomObject]@{
            Name = $item.Name
            SourcePath = $item.FullName
            ItemKind = "file"
            SizeBytes = [int64]$item.Length
            SizeText = Normalize-SizeText $item.Length
            FileCount = 1
            MoveType = "review"
            DestinationPath = ""
            Layer = ""
            Risk = "low"
            Reason = "Root-level file should be reviewed manually; it is not part of the main folder migration."
        }
        continue
    }

    if ($null -eq $rule) {
        [PSCustomObject]@{
            Name = $item.Name
            SourcePath = $item.FullName
            ItemKind = "directory"
            SizeBytes = [int64]($summaryItem.Bytes | ForEach-Object { if ($_ -eq $null) { 0 } else { $_ } })
            SizeText = Normalize-SizeText ($summaryItem.Bytes | ForEach-Object { if ($_ -eq $null) { 0 } else { $_ } })
            FileCount = [int64]($summaryItem.FileCount | ForEach-Object { if ($_ -eq $null) { 0 } else { $_ } })
            MoveType = "review"
            DestinationPath = ""
            Layer = ""
            Risk = "medium"
            Reason = "No explicit rule exists yet; requires manual classification."
        }
        continue
    }

    if ($rule.MoveType -eq "ignore") {
        [PSCustomObject]@{
            Name = $item.Name
            SourcePath = $item.FullName
            ItemKind = "directory"
            SizeBytes = 0
            SizeText = ""
            FileCount = 0
            MoveType = "ignore"
            DestinationPath = ""
            Layer = ""
            Risk = $rule.Risk
            Reason = $rule.Reason
        }
        continue
    }

    $layer = ""
    if ($rule.Destination -like "D:\Active*") { $layer = "Active" }
    elseif ($rule.Destination -like "D:\Archive*") { $layer = "Archive" }

    $bytes = 0
    $files = 0
    if ($null -ne $summaryItem) {
        $bytes = [int64]($summaryItem.Bytes | ForEach-Object { if ($_ -eq $null) { 0 } else { $_ } })
        $files = [int64]($summaryItem.FileCount | ForEach-Object { if ($_ -eq $null) { 0 } else { $_ } })
    }

    [PSCustomObject]@{
        Name = $item.Name
        SourcePath = $item.FullName
        ItemKind = "directory"
        SizeBytes = $bytes
        SizeText = Normalize-SizeText $bytes
        FileCount = $files
        MoveType = $rule.MoveType
        DestinationPath = $rule.Destination
        Layer = $layer
        Risk = $rule.Risk
        Reason = $rule.Reason
    }
}

New-Item -ItemType Directory -Path $reportDir -Force | Out-Null
$plan | Sort-Object @{ Expression = "ItemKind"; Descending = $true }, @{ Expression = "SizeBytes"; Descending = $true } |
    ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $jsonOut -Encoding UTF8
$plan | Sort-Object @{ Expression = "ItemKind"; Descending = $true }, @{ Expression = "SizeBytes"; Descending = $true } |
    Export-Csv -LiteralPath $csvOut -NoTypeInformation -Encoding UTF8

Write-Output "Wrote migration plan to $jsonOut and $csvOut"

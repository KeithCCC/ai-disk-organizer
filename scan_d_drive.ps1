$ErrorActionPreference = "Stop"

$workspace = "C:\Development\projects\ai-disk-organizer"
$summaryPath = Join-Path $workspace "d_drive_top_level_summary.json"
$deepPath = Join-Path $workspace "d_drive_deep_summary.json"

function Get-TopLevelSummary {
    $root = "D:\"
    $items = Get-ChildItem -LiteralPath $root -Force
    $results = foreach ($item in $items) {
        if ($item.PSIsContainer) {
            $files = Get-ChildItem -LiteralPath $item.FullName -Recurse -Force -File -ErrorAction SilentlyContinue
            $bytes = ($files | Measure-Object -Property Length -Sum).Sum
            if ($null -eq $bytes) { $bytes = 0 }
            $fileCount = ($files | Measure-Object).Count
            $dirCount = (Get-ChildItem -LiteralPath $item.FullName -Recurse -Force -Directory -ErrorAction SilentlyContinue | Measure-Object).Count
            $topExt = $files |
                Group-Object Extension |
                Sort-Object Count -Descending |
                Select-Object -First 8 @{Name='Extension';Expression={ if ([string]::IsNullOrWhiteSpace($_.Name)) {'[no extension]'} else {$_.Name.ToLower()} }}, Count
            [PSCustomObject]@{
                Name = $item.Name
                FullName = $item.FullName
                Type = "Directory"
                Bytes = [int64]$bytes
                FileCount = [int64]$fileCount
                DirectoryCount = [int64]$dirCount
                TopExtensions = $topExt
                LastWriteTime = $item.LastWriteTime
            }
        } else {
            [PSCustomObject]@{
                Name = $item.Name
                FullName = $item.FullName
                Type = "File"
                Bytes = [int64]$item.Length
                FileCount = 1
                DirectoryCount = 0
                TopExtensions = @([PSCustomObject]@{
                    Extension = if ([string]::IsNullOrWhiteSpace($item.Extension)) {'[no extension]'} else {$item.Extension.ToLower()}
                    Count = 1
                })
                LastWriteTime = $item.LastWriteTime
            }
        }
    }
    return $results
}

function Get-DeepSummary($summary) {
    $targets = $summary | Where-Object { $_.Type -eq "Directory" } | Sort-Object Bytes -Descending | Select-Object -First 12
    $result = foreach ($t in $targets) {
        $subdirs = Get-ChildItem -LiteralPath $t.FullName -Force -Directory -ErrorAction SilentlyContinue | ForEach-Object {
            $files = Get-ChildItem -LiteralPath $_.FullName -Recurse -Force -File -ErrorAction SilentlyContinue
            $bytes = ($files | Measure-Object Length -Sum).Sum
            if ($null -eq $bytes) { $bytes = 0 }
            [PSCustomObject]@{
                Name = $_.Name
                Bytes = [int64]$bytes
                FileCount = ($files | Measure-Object).Count
            }
        } | Sort-Object Bytes -Descending | Select-Object -First 8

        $largestFiles = Get-ChildItem -LiteralPath $t.FullName -Recurse -Force -File -ErrorAction SilentlyContinue |
            Sort-Object Length -Descending |
            Select-Object -First 8 FullName, Length, Extension

        [PSCustomObject]@{
            Name = $t.Name
            FullName = $t.FullName
            Bytes = [int64]$t.Bytes
            TopSubdirs = $subdirs
            LargestFiles = $largestFiles
        }
    }
    return $result
}

$summary = Get-TopLevelSummary
$deep = Get-DeepSummary $summary

$summary | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $summaryPath -Encoding UTF8
$deep | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $deepPath -Encoding UTF8

Write-Output "Wrote $summaryPath"
Write-Output "Wrote $deepPath"

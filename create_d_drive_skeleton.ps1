$ErrorActionPreference = "Stop"

$paths = @(
    "D:\Active",
    "D:\Active\Inbox",
    "D:\Active\Inbox\Downloads",
    "D:\Active\Inbox\To-Sort",
    "D:\Active\Inbox\Review-For-Delete",
    "D:\Active\Media",
    "D:\Active\Media\Music",
    "D:\Active\Media\Video",
    "D:\Active\Media\Pictures",
    "D:\Active\Work",
    "D:\Active\Work\Dev",
    "D:\Active\Work\Documents",
    "D:\Active\Work\Cloud",
    "D:\Active\Work\Cloud\GoogleDrive",
    "D:\Active\Apps",
    "D:\Active\Apps\StreamFab",
    "D:\Active\Apps\StreamGaGa",
    "D:\Active\Apps\VideoByte",
    "D:\Active\Apps\VideoByte\Temp",
    "D:\Active\Apps\Tools",
    "D:\Active\Games",
    "D:\Active\Games\Current",
    "D:\Active\Games\Emulator-Active",
    "D:\Archive",
    "D:\Archive\Media",
    "D:\Archive\Media\Music",
    "D:\Archive\Media\Music\Amazon",
    "D:\Archive\Media\Video",
    "D:\Archive\Media\Video\Concerts",
    "D:\Archive\Media\Video\TV",
    "D:\Archive\Media\Video\Rips",
    "D:\Archive\Media\Video\Legacy",
    "D:\Archive\Media\Pictures",
    "D:\Archive\Media\FLV-Legacy",
    "D:\Archive\Reading",
    "D:\Archive\Reading\Books",
    "D:\Archive\Reading\Comics",
    "D:\Archive\Games",
    "D:\Archive\Games\PC",
    "D:\Archive\Games\PSP",
    "D:\Archive\Games\NDS",
    "D:\Archive\Games\3DS",
    "D:\Archive\Games\Retroarch",
    "D:\Archive\Documents",
    "D:\Archive\Documents\Personal",
    "D:\Archive\Documents\Old-Exports",
    "D:\Archive\AppData",
    "D:\Archive\AppData\Old-Tool-Outputs",
    "D:\Archive\AppData\Old-Caches"
)

$created = foreach ($path in $paths) {
    if (-not (Test-Path -LiteralPath $path)) {
        New-Item -ItemType Directory -Path $path -Force | Out-Null
        [PSCustomObject]@{
            Path = $path
            Status = "created"
        }
    } else {
        [PSCustomObject]@{
            Path = $path
            Status = "existing"
        }
    }
}

$created | Format-Table -AutoSize

$ErrorActionPreference = "Stop"

$workspace = "C:\Development\projects\ai-disk-organizer"
$dbPath = Join-Path $workspace "data\d_drive_catalog.db"

python "$workspace\catalog_d_drive.py" --db $dbPath build --incremental
python "$workspace\serve_d_drive_library.py"

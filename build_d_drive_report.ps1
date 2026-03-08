$ErrorActionPreference = "Stop"

$workspace = "C:\Development\projects\ai-disk-organizer"
$summaryPath = Join-Path $workspace "d_drive_top_level_summary.json"
$deepPath = Join-Path $workspace "d_drive_deep_summary.json"
$reportDir = Join-Path $workspace "reports"
$reportPath = Join-Path $reportDir "d-drive-overview.html"
$refreshCommand = 'powershell -NoProfile -ExecutionPolicy Bypass -File "C:\Development\projects\ai-disk-organizer\scan_d_drive.ps1"; powershell -NoProfile -ExecutionPolicy Bypass -File "C:\Development\projects\ai-disk-organizer\build_d_drive_report.ps1"'

if (-not (Test-Path $summaryPath)) {
    throw "Missing summary file: $summaryPath"
}

if (-not (Test-Path $deepPath)) {
    throw "Missing deep summary file: $deepPath"
}

function Format-Bytes([double]$bytes) {
    if ($bytes -ge 1TB) { return "{0:N2} TB" -f ($bytes / 1TB) }
    if ($bytes -ge 1GB) { return "{0:N2} GB" -f ($bytes / 1GB) }
    if ($bytes -ge 1MB) { return "{0:N2} MB" -f ($bytes / 1MB) }
    if ($bytes -ge 1KB) { return "{0:N2} KB" -f ($bytes / 1KB) }
    return "{0:N0} B" -f $bytes
}

function Escape-Html([string]$value) {
    if ($null -eq $value) { return "" }
    return [System.Net.WebUtility]::HtmlEncode($value)
}

function To-FileUrl([string]$path) {
    if ([string]::IsNullOrWhiteSpace($path)) { return "" }
    $normalized = $path -replace "\\", "/"
    return "file:///" + [System.Uri]::EscapeDataString($normalized).Replace("%2F", "/")
}

function Get-Purpose([string]$name) {
    switch ($name) {
        "Video Archive" { "Primary long-form video archive: concert captures, ripped discs, downloads, and saved media projects." }
        "Music.Spotify" { "Mixed music library with album art-heavy caches plus downloaded media and some large video/archive spillover." }
        "Active" { "Active-use working layer for current projects, inbox items, apps, and frequently used media." }
        "Archive" { "Archive layer for long-term media, reading collections, cold-storage games, and older content." }
        "PSP" { "Portable game collection, mostly PSP ISO images and related save/asset files." }
        "download" { "General intake folder for newly downloaded books, comics, archives, and installers waiting for sorting." }
        "VideoByte" { "Output folder from a ripping/export tool, mostly finished MP4 video exports." }
        "Music" { "Curated local music collection with MP3/WMA/FLAC albums and some compressed archive packs." }
        "Books" { "Large text and ebook archive with novels, manga/comic packages, and scanned assets." }
        "Games" { "PC game images and visual novel/game archives, mostly ISO/BIN/CUE media." }
        "comics" { "Single-purpose comics image archive dominated by Berserk volume scans." }
        "StreamGaGa" { "Streaming capture/downloader application data and download cache." }
        "tv" { "Small TV-show archive with a few complete series." }
        "NDS" { "Nintendo DS ROM collection and related packaged game files." }
        "pic" { "Pictures and image library." }
        "Dev" { "Development workspace with many small files across source repositories and dependencies." }
        "GoogleDrive" { "Cloud-synced documents and mirrored workspace content." }
        "Tool" { "Utilities, helper tools, and installers." }
        "retroarch" { "RetroArch emulator assets or exported media." }
        "My Document" { "General personal documents." }
        "Amazon music" { "Amazon Music downloads or exported library content." }
        "3DS" { "Nintendo 3DS-related content." }
        "flv" { "Legacy video folder, likely older FLV and converted media." }
        default { "General storage area; exact purpose should be confirmed from its subfolders." }
    }
}

$summary = Get-Content $summaryPath -Raw | ConvertFrom-Json
$deep = Get-Content $deepPath -Raw | ConvertFrom-Json
$drive = Get-PSDrive -Name D
$dirs = $summary | Where-Object { $_.Type -eq "Directory" } | Sort-Object Bytes -Descending
$usedBytes = [double]$drive.Used
$totalBytes = [double]($drive.Used + $drive.Free)

$top7 = $dirs | Select-Object -First 7
$top7Bytes = ($top7 | Measure-Object Bytes -Sum).Sum
$top3Bytes = (($dirs | Select-Object -First 3) | Measure-Object Bytes -Sum).Sum
$largestFolder = $dirs | Select-Object -First 1

$reviewOptions = foreach ($dir in ($dirs | Select-Object -First 12)) {
@"
<option value="$(Escape-Html $dir.Name)">$(Escape-Html $dir.Name) ($(Format-Bytes $dir.Bytes))</option>
"@
}

$cards = foreach ($dir in $dirs) {
    $shareUsed = if ($usedBytes -gt 0) { [math]::Round(($dir.Bytes / $usedBytes) * 100, 1) } else { 0 }
    $shareTotal = if ($totalBytes -gt 0) { [math]::Round(($dir.Bytes / $totalBytes) * 100, 1) } else { 0 }
    $barWidth = [math]::Max(1, [math]::Round($shareUsed, 1))
    $deepInfo = $deep | Where-Object { $_.Name -eq $dir.Name } | Select-Object -First 1
    $topSubdirs = @()
    if ($null -ne $deepInfo) {
        $topSubdirs = $deepInfo.TopSubdirs | Select-Object -First 3 | ForEach-Object {
            "{0} ({1})" -f $_.Name, (Format-Bytes $_.Bytes)
        }
    }
    $extensions = $dir.TopExtensions | Select-Object -First 4 | ForEach-Object {
        "{0} x {1}" -f $_.Extension, $_.Count
    }
    $largestFiles = @()
    if ($null -ne $deepInfo) {
        $largestFiles = $deepInfo.LargestFiles | Select-Object -First 5 | ForEach-Object {
            "<li><span>{0}</span><strong>{1}</strong></li>" -f (Escape-Html $_.FullName), (Format-Bytes $_.Length)
        }
    }
    $topSubdirsMarkup = if ($topSubdirs.Count -gt 0) {
        ($topSubdirs | ForEach-Object { "<li>{0}</li>" -f (Escape-Html $_) }) -join ""
    } else {
        "<li>No child folders measured at this level.</li>"
    }
    $largestFilesMarkup = if ($largestFiles.Count -gt 0) {
        $largestFiles -join ""
    } else {
        "<li><span>No large files captured for this folder.</span><strong>n/a</strong></li>"
    }
    $folderUrl = To-FileUrl $dir.FullName
@"
<section class="folder-card" data-folder-name="$(Escape-Html $dir.Name)" data-folder-path="$(Escape-Html $dir.FullName)" data-folder-size="$(Format-Bytes $dir.Bytes)">
  <div class="folder-head">
    <div>
      <h3>$(Escape-Html $dir.Name)</h3>
      <p class="purpose">$(Escape-Html (Get-Purpose $dir.Name))</p>
    </div>
    <div class="metrics">
      <strong>$(Format-Bytes $dir.Bytes)</strong>
      <span>$shareUsed% of used space</span>
    </div>
  </div>
  <div class="bar-track"><div class="bar-fill" style="width: $barWidth%;"></div></div>
  <div class="detail-grid">
    <div>
      <div class="label">Files / folders</div>
      <div class="value">$($dir.FileCount) files, $($dir.DirectoryCount) folders</div>
    </div>
    <div>
      <div class="label">Share of full drive</div>
      <div class="value">$shareTotal%</div>
    </div>
    <div>
      <div class="label">Top file types</div>
      <div class="value">$(Escape-Html ($extensions -join ", "))</div>
    </div>
    <div>
      <div class="label">Largest subfolders</div>
      <div class="value">$(Escape-Html (($topSubdirs -join ", ")))</div>
    </div>
  </div>
  <div class="action-row">
    <button class="action action-secondary" type="button" data-action="toggle-details">View more</button>
    <button class="action action-danger" type="button" data-action="toggle-delete">Mark for delete</button>
    <a class="action action-secondary action-link" href="$(Escape-Html $folderUrl)" target="_blank" rel="noopener noreferrer">Open in Explorer</a>
    <button class="action action-ghost" type="button" data-action="copy-path">Copy path</button>
  </div>
  <div class="folder-extra" hidden>
    <div class="extra-grid">
      <div class="extra-panel">
        <div class="label">Largest subfolders</div>
        <ul class="detail-list">
          $topSubdirsMarkup
        </ul>
      </div>
      <div class="extra-panel">
        <div class="label">Largest files</div>
        <ul class="detail-list detail-files">
          $largestFilesMarkup
        </ul>
      </div>
    </div>
    <div class="path-block">
      <div class="label">Folder path</div>
      <code>$(Escape-Html $dir.FullName)</code>
    </div>
  </div>
</section>
"@
}

$topRows = foreach ($dir in ($dirs | Select-Object -First 12)) {
    $share = if ($usedBytes -gt 0) { [math]::Round(($dir.Bytes / $usedBytes) * 100, 1) } else { 0 }
@"
<tr>
  <td>$(Escape-Html $dir.Name)</td>
  <td>$(Format-Bytes $dir.Bytes)</td>
  <td>$share%</td>
  <td>$($dir.FileCount)</td>
</tr>
"@
}

$html = @"
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>D Drive Overview</title>
  <style>
    :root {
      --bg: #f4efe8;
      --panel: #fffaf2;
      --ink: #1b1a17;
      --muted: #6a6256;
      --accent: #b5542f;
      --accent-soft: #e8b26d;
      --line: #d9ccbc;
      --shadow: 0 18px 50px rgba(70, 49, 30, 0.08);
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: Georgia, "Times New Roman", serif;
      color: var(--ink);
      background:
        radial-gradient(circle at top left, rgba(232,178,109,0.28), transparent 30%),
        radial-gradient(circle at top right, rgba(181,84,47,0.12), transparent 28%),
        linear-gradient(180deg, #f8f2ea 0%, var(--bg) 100%);
    }
    .wrap {
      width: min(1180px, calc(100% - 32px));
      margin: 0 auto;
      padding: 32px 0 48px;
    }
    .hero, .panel, .folder-card {
      background: rgba(255, 250, 242, 0.9);
      border: 1px solid rgba(217,204,188,0.95);
      border-radius: 22px;
      box-shadow: var(--shadow);
      backdrop-filter: blur(6px);
    }
    .hero {
      padding: 28px;
      margin-bottom: 20px;
    }
    h1, h2, h3, p { margin-top: 0; }
    h1 {
      font-size: clamp(2.2rem, 5vw, 4.4rem);
      line-height: 0.95;
      margin-bottom: 14px;
      letter-spacing: -0.04em;
    }
    .subtitle {
      max-width: 76ch;
      color: var(--muted);
      font-size: 1.05rem;
    }
    .kpis {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
      gap: 14px;
      margin-top: 22px;
    }
    .kpi {
      padding: 16px;
      background: rgba(255,255,255,0.55);
      border: 1px solid var(--line);
      border-radius: 18px;
    }
    .kpi .label {
      color: var(--muted);
      font-size: 0.85rem;
      text-transform: uppercase;
      letter-spacing: 0.08em;
    }
    .kpi .value {
      font-size: 1.75rem;
      margin-top: 6px;
    }
    .panel {
      padding: 24px;
      margin-bottom: 20px;
    }
    .insights {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
      gap: 14px;
    }
    .hero-actions {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin-top: 18px;
    }
    .insight {
      padding: 16px;
      border: 1px solid var(--line);
      border-radius: 16px;
      background: rgba(255,255,255,0.45);
    }
    .insight strong {
      display: block;
      font-size: 1rem;
      margin-bottom: 8px;
    }
    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 0.96rem;
    }
    th, td {
      text-align: left;
      padding: 10px 8px;
      border-bottom: 1px solid var(--line);
    }
    th { color: var(--muted); font-weight: 600; }
    .folder-grid {
      display: grid;
      gap: 16px;
    }
    .folder-card { padding: 20px; }
    .folder-card.is-marked {
      border-color: rgba(181,84,47,0.75);
      box-shadow: 0 22px 60px rgba(181,84,47,0.16);
    }
    .folder-head {
      display: flex;
      justify-content: space-between;
      gap: 16px;
      align-items: start;
      margin-bottom: 12px;
    }
    .folder-head h3 {
      margin-bottom: 6px;
      font-size: 1.45rem;
    }
    .purpose { color: var(--muted); }
    .metrics {
      min-width: 160px;
      text-align: right;
    }
    .metrics strong {
      display: block;
      font-size: 1.35rem;
    }
    .metrics span { color: var(--muted); }
    .bar-track {
      width: 100%;
      height: 16px;
      background: #efe3d3;
      border-radius: 999px;
      overflow: hidden;
      margin-bottom: 14px;
    }
    .bar-fill {
      height: 100%;
      border-radius: 999px;
      background: linear-gradient(90deg, var(--accent) 0%, var(--accent-soft) 100%);
    }
    .detail-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
      gap: 12px;
    }
    .action-row {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin-top: 16px;
    }
    .action {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      border: 1px solid var(--line);
      border-radius: 999px;
      padding: 10px 14px;
      background: #fff;
      color: var(--ink);
      cursor: pointer;
      font: inherit;
      transition: transform 120ms ease, background 120ms ease, border-color 120ms ease;
    }
    .action:hover {
      transform: translateY(-1px);
      border-color: var(--accent);
    }
    .action-link {
      text-decoration: none;
    }
    .action-secondary {
      background: #fff7ec;
    }
    .action-danger {
      background: #6c2016;
      border-color: #6c2016;
      color: #fff6f0;
    }
    .action-danger.is-active {
      background: #bf5e42;
      border-color: #bf5e42;
    }
    .action-ghost {
      background: transparent;
    }
    .folder-extra {
      margin-top: 16px;
      padding-top: 16px;
      border-top: 1px dashed var(--line);
    }
    .extra-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
      gap: 14px;
    }
    .extra-panel {
      padding: 14px;
      border-radius: 16px;
      background: rgba(255,255,255,0.55);
      border: 1px solid var(--line);
    }
    .detail-list {
      list-style: none;
      margin: 0;
      padding: 0;
      display: grid;
      gap: 8px;
    }
    .detail-list li {
      display: flex;
      justify-content: space-between;
      gap: 12px;
      border-bottom: 1px solid rgba(217,204,188,0.6);
      padding-bottom: 8px;
    }
    .detail-list li:last-child {
      border-bottom: 0;
      padding-bottom: 0;
    }
    .detail-files span {
      flex: 1;
      overflow-wrap: anywhere;
      color: var(--muted);
    }
    .path-block {
      margin-top: 14px;
      padding: 12px 14px;
      background: rgba(255,255,255,0.5);
      border: 1px solid var(--line);
      border-radius: 14px;
    }
    .review-shell {
      display: grid;
      grid-template-columns: minmax(0, 1fr) 340px;
      gap: 20px;
      align-items: start;
    }
    .review-board {
      position: sticky;
      top: 16px;
      padding: 20px;
    }
    .review-board h2 {
      margin-bottom: 10px;
    }
    .review-board p {
      color: var(--muted);
    }
    .review-list {
      list-style: none;
      margin: 14px 0;
      padding: 0;
      display: grid;
      gap: 10px;
      max-height: 360px;
      overflow: auto;
    }
    .review-list li {
      padding: 10px 12px;
      border-radius: 14px;
      background: rgba(255,255,255,0.55);
      border: 1px solid var(--line);
    }
    .review-list strong {
      display: block;
      margin-bottom: 4px;
    }
    .review-list code {
      display: block;
      margin-top: 6px;
      color: var(--muted);
      overflow-wrap: anywhere;
    }
    .review-controls {
      display: grid;
      gap: 10px;
    }
    .review-controls label {
      display: grid;
      gap: 6px;
      color: var(--muted);
      font-size: 0.95rem;
    }
    .review-controls select,
    .review-controls textarea {
      width: 100%;
      border: 1px solid var(--line);
      border-radius: 14px;
      padding: 10px 12px;
      font: inherit;
      background: #fff;
      color: var(--ink);
    }
    .review-controls textarea {
      min-height: 110px;
      resize: vertical;
    }
    .review-summary {
      padding: 12px 14px;
      border-radius: 14px;
      background: rgba(255,255,255,0.55);
      border: 1px solid var(--line);
      min-height: 88px;
      white-space: pre-wrap;
    }
    .command-block {
      margin-top: 14px;
      padding: 14px;
      border-radius: 16px;
      background: #211b17;
      color: #fff7ee;
      overflow-wrap: anywhere;
      font-family: "Cascadia Code", Consolas, monospace;
      font-size: 0.92rem;
    }
    .label {
      color: var(--muted);
      font-size: 0.8rem;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      margin-bottom: 4px;
    }
    .value { line-height: 1.45; }
    .footer {
      color: var(--muted);
      font-size: 0.9rem;
      margin-top: 16px;
    }
    .toast {
      position: fixed;
      right: 18px;
      bottom: 18px;
      background: rgba(27,26,23,0.92);
      color: #fffaf2;
      padding: 12px 16px;
      border-radius: 14px;
      box-shadow: var(--shadow);
      opacity: 0;
      transform: translateY(10px);
      pointer-events: none;
      transition: opacity 160ms ease, transform 160ms ease;
    }
    .toast.is-visible {
      opacity: 1;
      transform: translateY(0);
    }
    @media (max-width: 720px) {
      .folder-head { flex-direction: column; }
      .metrics { text-align: left; min-width: 0; }
    }
    @media (max-width: 980px) {
      .review-shell {
        grid-template-columns: 1fr;
      }
      .review-board {
        position: static;
      }
    }
  </style>
</head>
<body>
  <main class="wrap">
    <section class="hero">
      <p class="label">Disk Audit</p>
      <h1>D:\ 1000-foot view</h1>
      <p class="subtitle">Recursive scan of all visible top-level folders and files on D drive, summarized for quick capacity planning and cleanup decisions.</p>
      <div class="kpis">
        <div class="kpi">
          <div class="label">Total capacity</div>
          <div class="value">$(Format-Bytes $totalBytes)</div>
        </div>
        <div class="kpi">
          <div class="label">Used</div>
          <div class="value">$(Format-Bytes $usedBytes)</div>
        </div>
        <div class="kpi">
          <div class="label">Free</div>
          <div class="value">$(Format-Bytes $drive.Free)</div>
        </div>
        <div class="kpi">
          <div class="label">Largest folder</div>
          <div class="value">$(Escape-Html $largestFolder.Name)</div>
        </div>
      </div>
      <div class="hero-actions">
        <button class="action action-secondary" type="button" id="refresh-page">Reload report</button>
        <button class="action action-ghost" type="button" id="copy-refresh-command">Copy refresh scan command</button>
      </div>
    </section>

    <section class="panel">
      <h2>Refresh scan</h2>
      <p>Browsers cannot run the local disk scan directly from this HTML page. To refresh the numbers, run the command below in PowerShell, then reload this report.</p>
      <div class="command-block" id="refresh-command">$(Escape-Html $refreshCommand)</div>
    </section>

    <section class="panel">
      <h2>What stands out</h2>
      <div class="insights">
        <div class="insight">
          <strong>Video dominates the drive</strong>
          Video-heavy folders are the main story. <code>Video Archive</code> alone uses $(Format-Bytes $dirs[0].Bytes), which is $([math]::Round(($dirs[0].Bytes / $usedBytes) * 100, 1))% of the used space.
        </div>
        <div class="insight">
          <strong>The top 3 folders drive most usage</strong>
          <code>Video Archive</code>, <code>Music.Spotify</code>, and <code>PSP</code> together consume $(Format-Bytes $top3Bytes), about $([math]::Round(($top3Bytes / $usedBytes) * 100, 1))% of used space.
        </div>
        <div class="insight">
          <strong>Downloads are still staging, not archive</strong>
          <code>download</code> is $(Format-Bytes (($dirs | Where-Object Name -eq "download").Bytes)) and is mostly compressed book/comic packages, which makes it a good cleanup candidate after sorting.
        </div>
        <div class="insight">
          <strong>Music.Spotify is not just music</strong>
          The folder includes a large number of images plus some large MKV/MP4/RAR/ZIP files, suggesting mixed library, cover art, and overflow downloads rather than a clean audio-only library.
        </div>
      </div>
    </section>

    <section class="panel">
      <h2>Top folders by used space</h2>
      <table>
        <thead>
          <tr>
            <th>Folder</th>
            <th>Size</th>
            <th>% of used</th>
            <th>Files</th>
          </tr>
        </thead>
        <tbody>
          $($topRows -join "`n")
        </tbody>
      </table>
    </section>

    <section class="panel">
      <h2>Optimization candidates</h2>
      <div class="insights">
        <div class="insight">
          <strong>Consolidate duplicate media collections</strong>
          Band-Maid, Zutomayo, and related live video content appears across <code>Video Archive</code>, <code>Music.Spotify</code>, and <code>VideoByte</code>. A dedupe pass on large video files would likely recover space.
        </div>
        <div class="insight">
          <strong>Separate active downloads from long-term storage</strong>
          Promote finished items out of <code>download</code> and keep that folder capped to recent intake only.
        </div>
        <div class="insight">
          <strong>Trim application caches</strong>
          <code>StreamGaGa</code>, tool output folders, and media-ripping folders look like they contain operational residue and export copies.
        </div>
        <div class="insight">
          <strong>Archive older game images offline if rarely used</strong>
          <code>PSP</code>, <code>NDS</code>, and <code>Games</code> are stable collections that are easy to move to colder storage.
        </div>
      </div>
    </section>

    <section class="review-shell">
      <section class="folder-grid">
        $($cards -join "`n")
      </section>
      <aside class="panel review-board">
        <h2>Review actions</h2>
        <p>Use the controls on each folder card to inspect details or stage delete candidates. This page does not delete anything.</p>
        <div class="review-controls">
          <label>
            Focus folder
            <select id="focus-folder">
              <option value="">Select a folder</option>
              $($reviewOptions -join "`n")
            </select>
          </label>
          <label>
            Review note
            <textarea id="review-note" placeholder="Example: Delete after confirming videos are duplicated in Video Archive."></textarea>
          </label>
          <button class="action action-secondary" type="button" id="copy-instructions">Copy staged instructions</button>
          <button class="action action-ghost" type="button" id="clear-selection">Clear delete selections</button>
        </div>
        <h3>Marked for delete</h3>
        <ul class="review-list" id="delete-list">
          <li>No folders marked.</li>
        </ul>
        <div class="label">Generated instruction</div>
        <div class="review-summary" id="instruction-output">No staged instruction yet.</div>
      </aside>
    </section>

    <p class="footer">Generated on $(Get-Date -Format "yyyy-MM-dd HH:mm:ss zzz") from recursive scans of the current D drive contents.</p>
  </main>
  <div class="toast" id="toast">Copied</div>
  <script>
    (() => {
      const cards = [...document.querySelectorAll('.folder-card')];
      const deleteList = document.getElementById('delete-list');
      const instructionOutput = document.getElementById('instruction-output');
      const noteInput = document.getElementById('review-note');
      const focusSelect = document.getElementById('focus-folder');
      const copyButton = document.getElementById('copy-instructions');
      const clearButton = document.getElementById('clear-selection');
      const refreshPageButton = document.getElementById('refresh-page');
      const copyRefreshCommandButton = document.getElementById('copy-refresh-command');
      const refreshCommand = document.getElementById('refresh-command').textContent;
      const toast = document.getElementById('toast');
      const marked = new Map();

      function flashToast(message) {
        toast.textContent = message;
        toast.classList.add('is-visible');
        window.clearTimeout(flashToast._timer);
        flashToast._timer = window.setTimeout(() => {
          toast.classList.remove('is-visible');
        }, 1400);
      }

      function buildInstruction() {
        const selected = [...marked.values()];
        const note = noteInput.value.trim();
        const focus = focusSelect.value.trim();
        if (!selected.length && !focus && !note) {
          return 'No staged instruction yet.';
        }
        const lines = [];
        lines.push('Review request for D drive cleanup');
        if (focus) {
          lines.push('Focus folder: ' + focus);
        }
        if (selected.length) {
          lines.push('Delete candidates:');
          selected.forEach((item) => {
            lines.push('- ' + item.name + ' (' + item.size + ')');
            lines.push('  Path: ' + item.path);
          });
        }
        if (note) {
          lines.push('Note: ' + note);
        }
        lines.push('Action requested: inspect these folders and confirm whether they should be deleted.');
        return lines.join('\n');
      }

      function renderDeleteList() {
        const selected = [...marked.values()];
        if (!selected.length) {
          deleteList.innerHTML = '<li>No folders marked.</li>';
        } else {
          deleteList.innerHTML = selected.map((item) =>
            '<li>' +
              '<strong>' + item.name + ' <span>' + item.size + '</span></strong>' +
              '<code>' + item.path + '</code>' +
            '</li>'
          ).join('');
        }
        instructionOutput.textContent = buildInstruction();
      }

      cards.forEach((card) => {
        const name = card.dataset.folderName;
        const path = card.dataset.folderPath;
        const size = card.dataset.folderSize;
        const details = card.querySelector('.folder-extra');
        const toggleDetails = card.querySelector('[data-action="toggle-details"]');
        const toggleDelete = card.querySelector('[data-action="toggle-delete"]');
        const copyPath = card.querySelector('[data-action="copy-path"]');

        toggleDetails.addEventListener('click', () => {
          const open = details.hasAttribute('hidden');
          if (open) {
            details.removeAttribute('hidden');
            toggleDetails.textContent = 'Hide details';
          } else {
            details.setAttribute('hidden', '');
            toggleDetails.textContent = 'View more';
          }
        });

        toggleDelete.addEventListener('click', () => {
          if (marked.has(path)) {
            marked.delete(path);
            card.classList.remove('is-marked');
            toggleDelete.classList.remove('is-active');
            toggleDelete.textContent = 'Mark for delete';
          } else {
            marked.set(path, { name, path, size });
            card.classList.add('is-marked');
            toggleDelete.classList.add('is-active');
            toggleDelete.textContent = 'Marked for delete';
          }
          renderDeleteList();
        });

        copyPath.addEventListener('click', async () => {
          try {
            await navigator.clipboard.writeText(path);
            flashToast('Folder path copied');
          } catch (err) {
            flashToast('Clipboard blocked');
          }
        });
      });

      noteInput.addEventListener('input', renderDeleteList);
      focusSelect.addEventListener('change', renderDeleteList);

      copyButton.addEventListener('click', async () => {
        const text = buildInstruction();
        try {
          await navigator.clipboard.writeText(text);
          flashToast('Staged instruction copied');
        } catch (err) {
          flashToast('Clipboard blocked');
        }
      });

      clearButton.addEventListener('click', () => {
        marked.clear();
        cards.forEach((card) => {
          card.classList.remove('is-marked');
          const button = card.querySelector('[data-action="toggle-delete"]');
          button.classList.remove('is-active');
          button.textContent = 'Mark for delete';
        });
        renderDeleteList();
      });

      refreshPageButton.addEventListener('click', () => {
        window.location.reload();
      });

      copyRefreshCommandButton.addEventListener('click', async () => {
        try {
          await navigator.clipboard.writeText(refreshCommand);
          flashToast('Refresh command copied');
        } catch (err) {
          flashToast('Clipboard blocked');
        }
      });

      renderDeleteList();
    })();
  </script>
</body>
</html>
"@

New-Item -ItemType Directory -Path $reportDir -Force | Out-Null
Set-Content -LiteralPath $reportPath -Value $html -Encoding UTF8
Write-Output "Wrote $reportPath"

# Action Plan

This document outlines the steps to:

1. Restructure `D:\` into a two-layer model: `Active` and `Archive`
2. Turn `D:\` into a live, queryable content library

## 1. Restructuring folders

### Goal

Create a clear top-level storage model:

```text
D:\
  Active\
  Archive\
```

Use these rules:

- `Active` contains frequently used, currently updated, or currently sorted content.
- `Archive` contains mostly untouched, completed, or cold-storage content.
- `Inbox` is the only intentionally messy zone.
- No deletion happens during restructuring.

### Phase 1: Inventory and classification

1. Scan all current top-level folders in `D:\`.
2. Build a migration table with:
   - current path
   - proposed destination
   - move type: direct move or split move
   - reason
   - risk level
3. Classify current folders:
   - `download` -> `D:\Active\Inbox\Downloads`
   - `Dev` -> `D:\Active\Work\Dev`
   - `GoogleDrive` -> `D:\Active\Work\Cloud\GoogleDrive`
   - `My Document` -> `D:\Active\Work\Documents`
   - `Music` -> `D:\Active\Media\Music`
   - `pic` -> `D:\Active\Media\Pictures`
   - `Tool` -> `D:\Active\Apps\Tools`
   - `StreamFab` -> `D:\Active\Apps\StreamFab`
   - `StreamGaGa` -> `D:\Active\Apps\StreamGaGa`
   - `VideoByte` -> `D:\Active\Apps\VideoByte`
   - `Books` -> `D:\Archive\Reading\Books`
   - `comics` -> `D:\Archive\Reading\Comics`
   - `Video Archive` -> `D:\Archive\Media\Video`
   - `tv` -> `D:\Archive\Media\Video\TV`
   - `PSP` -> `D:\Archive\Games\PSP`
   - `NDS` -> `D:\Archive\Games\NDS`
   - `3DS` -> `D:\Archive\Games\3DS`
   - `retroarch` -> `D:\Archive\Games\Retroarch`
   - `flv` -> `D:\Archive\Media\FLV-Legacy`
4. Flag mixed folders for manual split:
   - `Music.Spotify`
   - `Games`
   - `VideoByte` if it mixes tool output and kept media
   - any folder containing both downloads and curated library content

### Phase 2: Create the new directory skeleton

1. Create the destination structure before moving any content:

```text
D:\
  Active\
    Inbox\
      Downloads\
      To-Sort\
      Review-For-Delete\
    Media\
      Music\
      Video\
      Pictures\
    Work\
      Dev\
      Documents\
      Cloud\
        GoogleDrive\
    Apps\
      StreamFab\
      StreamGaGa\
      VideoByte\
      Tools\
    Games\
      Current\
      Emulator-Active\
  Archive\
    Media\
      Music\
      Video\
        Concerts\
        TV\
        Rips\
        Legacy\
      Pictures\
      FLV-Legacy\
    Reading\
      Books\
      Comics\
    Games\
      PC\
      PSP\
      NDS\
      3DS\
      Retroarch\
    Documents\
      Personal\
      Old-Exports\
    AppData\
      Old-Tool-Outputs\
      Old-Caches\
```

2. Do not rename existing content yet.
3. Verify the new folders exist and are writable.

### Phase 3: Dry-run migration

1. Generate a dry-run move script.
2. For each planned move, report:
   - source path
   - destination path
   - estimated bytes
   - file count
   - collision risk
3. Separate moves into:
   - direct safe moves
   - split/manual review moves
4. Review the dry-run results before changing anything.

### Phase 4: Move direct low-risk folders

Move these first:

- `Books`
- `comics`
- `PSP`
- `NDS`
- `3DS`
- `tv`
- `flv`
- `Dev`
- `download`
- `GoogleDrive`
- `My Document`
- `pic`
- `Tool`

For each move:

1. Move one folder at a time.
2. Verify destination exists.
3. Compare source and destination file counts and size totals.
4. Log the result.

### Phase 5: Split mixed-content folders

Handle these with manual review and content rules.

#### `Music.Spotify`

1. Identify music files, video files, archive files, and image-heavy cache content.
2. Move current music to `D:\Active\Media\Music`.
3. Move older stable music to `D:\Archive\Media\Music`.
4. Move video spillover to `D:\Archive\Media\Video\Legacy`.
5. Move unsorted archive/download residue to `D:\Active\Inbox\To-Sort`.

#### `Games`

1. Separate currently used titles from cold storage.
2. Move active titles to `D:\Active\Games\Current`.
3. Move old PC game images to `D:\Archive\Games\PC`.

#### `Video Archive`

1. Split by content type:
   - `Concerts`
   - `TV`
   - `Rips`
   - `Legacy`
2. Preserve original artist/show naming underneath.
3. Add year folders only where useful.

#### `VideoByte` and app-output folders

1. Separate tool-generated temporary output from kept exports.
2. Keep app/runtime data in `D:\Active\Apps\VideoByte`.
3. Move finished kept media into `Active\Media` or `Archive\Media`.

### Phase 6: Validation

1. Rescan `D:\` after migration.
2. Confirm:
   - every original root folder was mapped
   - no files were lost
   - `Active` contains current-use content only
   - `Archive` contains mostly cold content
3. Generate a new visual report.

### Phase 7: Operating rules after restructuring

1. New downloads always land in `D:\Active\Inbox\Downloads`.
2. Monthly review:
   - move stale folders from `Active` to `Archive`
   - clear `To-Sort`
   - review `Review-For-Delete`
3. No app-generated files should be stored directly in top-level media folders.

## 2. Make D drive a live content library

### Goal

Turn `D:\` into a continuously searchable content system that can answer natural-language questions such as:

- "What murder mystery novels do I have?"
- "Which folders contain Band-Maid live videos?"
- "What old downloads can be archived?"
- "Where are my PSP games?"

### Phase 1: Build a scanner

1. Traverse all files and folders in `D:\`.
2. Record metadata for each item:
   - path
   - file name
   - folder name
   - extension
   - size
   - created time
   - modified time
   - parent folder
   - active/archive layer
3. Store results in a local database such as SQLite.

### Phase 2: Add content understanding

For content types where useful:

1. Extract text or metadata from:
   - `.txt`
   - `.pdf`
   - `.epub`
   - `.html`
   - media file names and folder names
2. Infer fields such as:
   - title
   - author
   - artist
   - series
   - category
   - language
   - keywords
3. Tag items with confidence levels when inferred.

### Phase 3: Build a searchable catalog

1. Maintain separate but linked records for:
   - file-level metadata
   - folder-level summaries
   - inferred content tags
2. Support exact lookups:
   - file name
   - folder name
   - extension
   - path
3. Support filtered queries:
   - by media type
   - by layer (`Active` or `Archive`)
   - by age
   - by size
   - by tag

### Phase 4: Add semantic search

1. Generate embeddings from:
   - file names
   - folder names
   - extracted text
   - summary descriptions
2. Store embeddings in a local vector index or vector-capable store.
3. Use semantic retrieval for fuzzy questions like:
   - "novels for murder mystery"
   - "old concert videos"
   - "Japanese light novels"

### Phase 5: Build QA service

Create a QA layer that answers user questions using the indexed catalog.

Query flow:

1. Try exact metadata match.
2. Try tagged-content match.
3. Try semantic search.
4. Return grounded answers with source paths.

Response format:

- answer summary
- matched items
- confidence
- paths
- optional recommendations

### Phase 6: Keep the library live

1. Add scheduled rescans:
   - full rescan weekly
   - incremental scan daily or on demand
2. Detect changes:
   - new files
   - moved files
   - deleted files
   - renamed folders
3. Refresh database and embeddings after changes.

### Phase 7: Add service features

Priority features:

1. Search:
   - exact
   - semantic
2. Folder summary:
   - what is this folder about
3. Cleanup recommendations:
   - stale folders
   - duplicate candidates
   - oversized areas
4. Library QA:
   - "what do I have for X?"
   - "where is Y?"
   - "which items are likely duplicates?"

### Phase 8: Build a simple UI

Recommended UI pages:

1. Disk overview
2. Folder browser
3. Search / QA
4. Recommendations
5. Migration / cleanup review

### Phase 9: QA and trust controls

1. Always show file paths in answers.
2. Keep destructive actions separate from QA.
3. Require explicit confirmation for move/delete operations.
4. Mark uncertain inferences clearly.
5. Log scans, moves, and index updates.

## Suggested delivery order

1. Finalize migration table for current `D:\`
2. Create new folder skeleton
3. Run dry-run move plan
4. Execute safe direct moves
5. Split mixed folders
6. Rescan and validate
7. Build metadata database
8. Add semantic search
9. Add QA UI

## Definition of done

The restructuring is complete when:

- `D:\` has only `Active` and `Archive` as major storage roots
- active content is easy to browse
- archive content is stable and clearly separated
- no original content is lost

The live content library is complete when:

- `D:\` can be rescanned reliably
- content is indexed in a database
- natural-language questions return grounded answers
- the system can explain where content lives and why it matched

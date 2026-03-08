# Vector Search Plan

This plan defines the next implementation steps to make archived Japanese content in `D:\Archive` searchable with reliable semantic retrieval.

## Goal

Support questions such as:

- "Find Japanese mystery novels in Archive"
- "What archived manga do I have about cooking?"
- "Show old Japanese concert videos"
- "Which archived folders are likely light novels?"

The target is not generic vector search. The target is high-confidence Japanese semantic search over archived content, grounded to real file paths.

## Current Baseline

The repository already has the core pieces:

- SQLite catalog build in [catalog_d_drive.py](/C:/Development/projects/ai-disk-organizer/catalog_d_drive.py)
- local embedding generation via `sentence-transformers` fallback logic
- vector index build and `vector-search` CLI
- hybrid keyword + vector retrieval
- a small browser UI in [serve_d_drive_library.py](/C:/Development/projects/ai-disk-organizer/serve_d_drive_library.py)

Current limitations for Japanese archive search:

- `infer_language()` only checks whether a path contains Japanese characters, so language tagging is too weak
- vector text is built mostly from path-derived strings and short excerpts
- retrieval is not explicitly tuned for `Archive`-only search
- there is no evaluation set for Japanese queries
- archived books/comics/video folders are indexed, but archive-specific intent is not ranked explicitly

## Execution Plan

### Phase 1: Define the archive Japanese search slice

1. Lock the first supported scope to `D:\Archive`.
2. Focus the first pass on these categories:
   - `books`
   - `comics`
   - `video`
   - `music`
3. Define the first supported query types:
   - title/series lookup in Japanese
   - topic/genre search in Japanese
   - creator/artist lookup in Japanese
   - archive-only browsing questions
4. Keep `games`, `pictures`, and `Active` content out of the first milestone unless they are needed for shared plumbing.

### Phase 2: Strengthen metadata extraction for Japanese items

1. Upgrade language inference in [catalog_d_drive.py](/C:/Development/projects/ai-disk-organizer/catalog_d_drive.py) so it uses:
   - path text
   - inferred title
   - creator
   - extracted excerpt
2. Distinguish at least:
   - `ja`
   - `en`
   - `mixed`
   - `unknown`
3. Add archive-oriented fields during catalog build:
   - `top_archive_section`
   - `archive_collection`
   - `is_archive_item`
4. Improve title cleanup for Japanese filenames by stripping common release noise:
   - bracketed tags
   - rip/scan group tags
   - volume markers kept separately when possible
5. Preserve both raw filename text and cleaned display text so search can match either form.

### Phase 3: Improve vector source text before changing the model

1. Refactor `vector_source_text()` to build a richer semantic document per item.
2. Concatenate these inputs in priority order:
   - cleaned title
   - raw filename
   - creator / artist / author
   - series
   - category
   - archive section
   - keywords
   - extracted excerpt
   - parent folder chain
3. When `inferred_language` is `ja` or `mixed`, duplicate the highest-value Japanese fields near the front of the vector text so they carry more weight.
4. Add layer intent text for archived items such as `archive collection cold storage library` to help archive-only retrieval.
5. Cap overly long excerpts so paths and titles do not get drowned out.

### Phase 4: Add archive-aware retrieval controls

1. Extend the search path so queries can request `Archive` explicitly.
2. Default Japanese semantic search mode to prefer `layer='Archive'`.
3. Add a lightweight reranking rule after vector search:
   - boost `Archive`
   - boost `ja` and `mixed`
   - boost directory hits for collection-style questions
   - boost books/comics for novel/manga/light-novel style queries
4. Keep keyword and vector retrieval merged, but make the reranker visible and deterministic.
5. Return the match reason in results:
   - keyword hit
   - vector hit
   - archive boost
   - language boost

### Phase 5: Build a Japanese evaluation set

1. Create a checked-in markdown or JSON fixture with 30 to 50 Japanese queries.
2. Include expected paths or path fragments for each query.
3. Cover these cases:
   - title lookup
   - author lookup
   - series lookup
   - vague topic search
   - archive-only search
   - mixed Japanese/English query
4. Add a simple evaluation command that prints:
   - hit@5
   - hit@10
   - misses
   - top wrong-category results
5. Do not tune blindly. Make every retrieval change run against this fixture.

### Phase 6: Expose the feature in CLI and UI

1. Add a dedicated CLI mode such as:

```powershell
python .\catalog_d_drive.py archive-ja-search "<japanese-query>"
```

2. Keep it as a thin wrapper over the existing hybrid search path, not a separate indexing system.
3. Add a preset in [serve_d_drive_library.py](/C:/Development/projects/ai-disk-organizer/serve_d_drive_library.py) for:
   - Archive only
   - Japanese preferred
4. Surface:
   - result title
   - path
   - category
   - language
   - why it matched
5. Keep destructive actions out of this workflow.

### Phase 7: Refresh and operating workflow

1. Rebuild catalog incrementally after archive moves.
2. Rebuild vectors incrementally after metadata changes.
3. Add a repeatable refresh sequence:

```powershell
python .\catalog_d_drive.py build --incremental
python .\catalog_d_drive.py build-vectors --incremental
python .\catalog_d_drive.py qa "<archive-japanese-question>"
```

4. Log model name, vector count, and evaluation score after each refresh.

## Recommended Implementation Order

1. Tighten metadata and language detection.
2. Improve `vector_source_text()` for Japanese archive items.
3. Add archive-aware reranking and match reasons.
4. Create the Japanese evaluation fixture and evaluation command.
5. Add the dedicated archive Japanese search CLI entry point.
6. Add the UI preset and labels.
7. Run a full archive rebuild and validate with the evaluation set.

## Definition of Done

This work is done when all of the following are true:

- Japanese archive queries return grounded paths from `D:\Archive`
- top results are mostly `ja` or `mixed` items when the query is Japanese
- archive-only questions do not get crowded by `Active` results
- the system can explain why an item matched
- retrieval quality is measured by a repeatable evaluation set, not by ad hoc spot checks

## Immediate Next Step

Implement Phase 2 and Phase 3 first in [catalog_d_drive.py](/C:/Development/projects/ai-disk-organizer/catalog_d_drive.py), because better metadata and better vector source text will improve results more cheaply than changing the embedding model or adding another database.

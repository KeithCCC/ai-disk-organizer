import argparse
import contextlib
import io
import logging
import os
import re
import sqlite3
import sys
import time
import zipfile
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Iterable, Mapping

import numpy as np
from pypdf import PdfReader

try:
    from sentence_transformers import SentenceTransformer
except Exception:
    SentenceTransformer = None

try:
    from sklearn.feature_extraction.text import HashingVectorizer
except Exception:
    HashingVectorizer = None

logging.getLogger("pypdf").setLevel(logging.CRITICAL)
logging.getLogger("pypdf._cmap").setLevel(logging.CRITICAL)
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


WORKSPACE = Path(r"C:\Development\projects\ai-disk-organizer")
DEFAULT_DB = WORKSPACE / "data" / "d_drive_catalog.db"
ROOTS = [Path(r"D:\Active"), Path(r"D:\Archive")]
TEXT_EXTENSIONS = {".txt", ".md", ".csv", ".log", ".json", ".ini"}
HTML_EXTENSIONS = {".html", ".htm"}
PDF_EXTENSIONS = {".pdf"}
EPUB_EXTENSIONS = {".epub"}
SKIP_PATH_PARTS = {
    "$recycle.bin",
    "system volume information",
    "cache",
    "code cache",
    "gpucache",
    "grshadercache",
    "dawncache",
    "shadercache",
    "temp",
    "tmp",
    "logs",
    "crashpad",
    "widevinecdm",
}
SKIP_NAME_PATTERNS = [
    re.compile(r"^cache$", re.IGNORECASE),
    re.compile(r"^tmp$", re.IGNORECASE),
    re.compile(r"^temp$", re.IGNORECASE),
]
GENERIC_SEARCH_TERMS = {
    "novel",
    "novels",
    "book",
    "books",
    "comic",
    "comics",
    "manga",
    "music",
    "song",
    "songs",
    "album",
    "albums",
    "video",
    "videos",
    "concert",
    "concerts",
    "movie",
    "movies",
    "tv",
    "game",
    "games",
    "folder",
    "folders",
    "file",
    "files",
}
PREFERRED_EMBED_MODEL = "paraphrase-multilingual-MiniLM-L12-v2"
FALLBACK_WORD_DIMS = 256
FALLBACK_CHAR_DIMS = 128
DEFAULT_VECTOR_BACKEND = os.environ.get("D_DRIVE_VECTOR_BACKEND", "transformer").strip().lower()
VECTOR_INDEX_CATEGORIES = {"books", "comics", "music", "video", "games", "pictures"}
VECTOR_FILE_EXTENSIONS = {
    ".txt", ".md", ".csv", ".json", ".html", ".htm", ".pdf", ".epub",
    ".mp3", ".flac", ".m4a", ".wav", ".aac", ".ogg",
    ".mp4", ".mkv", ".avi", ".mov", ".wmv", ".m4v", ".jpg", ".jpeg", ".png", ".webp",
    ".cbz", ".cbr", ".zip", ".rar", ".7z", ".iso",
}

_ENCODER_CACHE = None
_VECTOR_CACHE: dict[str, dict[str, Any]] = {}


class TextHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        stripped = data.strip()
        if stripped:
            self.parts.append(stripped)

    def get_text(self) -> str:
        return " ".join(self.parts)


@dataclass
class CatalogItem:
    path: str
    parent_path: str
    name: str
    layer: str
    item_type: str
    extension: str
    size_bytes: int
    created_ts: float
    modified_ts: float
    inferred_title: str
    inferred_creator: str
    inferred_series: str
    inferred_category: str
    inferred_language: str
    keywords: str
    text_excerpt: str
    confidence: float


class LocalVectorEncoder:
    def __init__(self) -> None:
        self._model = None
        self._word_vectorizer = None
        self._char_vectorizer = None
        self.model_name = ""
        self.dimensions = 0

        use_transformer = DEFAULT_VECTOR_BACKEND in {"transformer", "sentence-transformer", "sentence_transformer"}
        if use_transformer and SentenceTransformer is not None:
            try:
                self._model = SentenceTransformer(PREFERRED_EMBED_MODEL)
                self.model_name = f"sentence-transformers:{PREFERRED_EMBED_MODEL}"
                self.dimensions = int(self._model.get_sentence_embedding_dimension())
                return
            except Exception:
                self._model = None

        if HashingVectorizer is None:
            raise RuntimeError("No local vector backend is available.")

        self._word_vectorizer = HashingVectorizer(
            n_features=FALLBACK_WORD_DIMS,
            alternate_sign=False,
            norm=None,
            analyzer="word",
            ngram_range=(1, 2),
            lowercase=True,
        )
        self._char_vectorizer = HashingVectorizer(
            n_features=FALLBACK_CHAR_DIMS,
            alternate_sign=False,
            norm=None,
            analyzer="char_wb",
            ngram_range=(3, 5),
            lowercase=True,
        )
        self.model_name = f"hashing:{FALLBACK_WORD_DIMS + FALLBACK_CHAR_DIMS}"
        self.dimensions = FALLBACK_WORD_DIMS + FALLBACK_CHAR_DIMS

    def encode_texts(self, texts: list[str]) -> np.ndarray:
        cleaned = [normalize_whitespace(text)[:4000] or "untitled item" for text in texts]
        if self._model is not None:
            vectors = self._model.encode(
                cleaned,
                batch_size=32,
                show_progress_bar=False,
                normalize_embeddings=True,
                convert_to_numpy=True,
            )
            return np.asarray(vectors, dtype=np.float32)

        word_matrix = self._word_vectorizer.transform(cleaned).astype(np.float32).toarray()
        char_matrix = self._char_vectorizer.transform(cleaned).astype(np.float32).toarray()
        vectors = np.concatenate([word_matrix, char_matrix], axis=1)
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        return vectors / norms


def get_vector_encoder() -> LocalVectorEncoder:
    global _ENCODER_CACHE
    if _ENCODER_CACHE is None:
        _ENCODER_CACHE = LocalVectorEncoder()
    return _ENCODER_CACHE


def get_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build and query a D: drive content catalog.")
    parser.add_argument("--db", default=str(DEFAULT_DB), help="Path to the SQLite catalog database.")
    sub = parser.add_subparsers(dest="command", required=True)

    build = sub.add_parser("build", help="Build or rebuild the content catalog.")
    build.add_argument("--incremental", action="store_true", help="Only add/update changed entries.")
    build.add_argument("--skip-vectors", action="store_true", help="Skip vector index updates.")

    build_vectors = sub.add_parser("build-vectors", help="Build or refresh the vector index.")
    build_vectors.add_argument("--incremental", action="store_true", help="Only add/update changed vectors.")

    search = sub.add_parser("search", help="Run a search against the catalog.")
    search.add_argument("query", help="Search query.")
    search.add_argument("--limit", type=int, default=20)

    vector_search_cmd = sub.add_parser("vector-search", help="Run a vector similarity search.")
    vector_search_cmd.add_argument("query", help="Vector search query.")
    vector_search_cmd.add_argument("--limit", type=int, default=20)

    qa = sub.add_parser("qa", help="Answer a natural-language question from the catalog.")
    qa.add_argument("question", help="Question to answer.")
    qa.add_argument("--limit", type=int, default=10)
    return parser.parse_args()


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        PRAGMA foreign_keys=ON;
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS items (
            id INTEGER PRIMARY KEY,
            path TEXT NOT NULL UNIQUE,
            parent_path TEXT NOT NULL,
            name TEXT NOT NULL,
            layer TEXT NOT NULL,
            item_type TEXT NOT NULL,
            extension TEXT NOT NULL,
            size_bytes INTEGER NOT NULL,
            created_ts REAL NOT NULL,
            modified_ts REAL NOT NULL,
            inferred_title TEXT NOT NULL,
            inferred_creator TEXT NOT NULL,
            inferred_series TEXT NOT NULL,
            inferred_category TEXT NOT NULL,
            inferred_language TEXT NOT NULL,
            keywords TEXT NOT NULL,
            text_excerpt TEXT NOT NULL,
            confidence REAL NOT NULL,
            last_scanned_ts REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_items_parent_path ON items(parent_path);
        CREATE INDEX IF NOT EXISTS idx_items_layer ON items(layer);
        CREATE INDEX IF NOT EXISTS idx_items_item_type ON items(item_type);
        CREATE INDEX IF NOT EXISTS idx_items_extension ON items(extension);
        CREATE INDEX IF NOT EXISTS idx_items_modified_ts ON items(modified_ts);
        CREATE VIRTUAL TABLE IF NOT EXISTS item_fts USING fts5(
            name,
            inferred_title,
            inferred_creator,
            inferred_series,
            inferred_category,
            keywords,
            text_excerpt,
            path,
            content='',
            tokenize='unicode61'
        );
        CREATE TABLE IF NOT EXISTS item_vectors (
            item_id INTEGER PRIMARY KEY,
            model_name TEXT NOT NULL,
            dims INTEGER NOT NULL,
            vector BLOB NOT NULL,
            updated_ts REAL NOT NULL,
            FOREIGN KEY(item_id) REFERENCES items(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_item_vectors_model_name ON item_vectors(model_name);
        CREATE TABLE IF NOT EXISTS runs (
            id INTEGER PRIMARY KEY,
            started_ts REAL NOT NULL,
            completed_ts REAL,
            mode TEXT NOT NULL,
            scanned_items INTEGER NOT NULL DEFAULT 0
        );
        """
    )
    conn.commit()


def clear_catalog(conn: sqlite3.Connection) -> None:
    conn.execute("DELETE FROM item_vectors")
    conn.execute("DELETE FROM items")
    conn.execute("INSERT INTO item_fts(item_fts) VALUES('delete-all')")
    conn.commit()


def normalize_whitespace(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def contains_japanese(text: str) -> bool:
    return bool(re.search(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff]", text))


def japanese_script_runs(text: str) -> list[str]:
    runs = re.findall(r"[\u3040-\u309f]+|[\u30a0-\u30ffー]+|[\u3400-\u4dbf\u4e00-\u9fff]+", text)
    return [run for run in runs if len(run) >= 2]


def japanese_subtokens(text: str) -> list[str]:
    tokens: list[str] = []
    for run in japanese_script_runs(text):
        tokens.append(run)
        if len(run) >= 2:
            tokens.extend(run[i:i + 2] for i in range(len(run) - 1))
        if len(run) >= 3:
            tokens.extend(run[i:i + 3] for i in range(len(run) - 2))
    return tokens


def tokenize_text_for_index(text: str) -> list[str]:
    normalized = normalize_whitespace(text)
    ascii_tokens = re.findall(r"[A-Za-z0-9][A-Za-z0-9\-\+&\.]{1,}", normalized)
    japanese_tokens = japanese_subtokens(normalized) if contains_japanese(normalized) else []
    mixed_runs = re.findall(r"[A-Za-z0-9\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff][A-Za-z0-9\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\-\+&\.]{1,}", normalized)
    seen: set[str] = set()
    ordered: list[str] = []
    for token in ascii_tokens + mixed_runs + japanese_tokens:
        lowered = token.lower()
        if lowered not in seen:
            seen.add(lowered)
            ordered.append(token)
    return ordered


def infer_language(path: Path) -> str:
    text = str(path)
    if re.search(r"[\u3040-\u30ff\u4e00-\u9fff]", text):
        return "ja"
    return "unknown"


def infer_category(path: Path, is_dir: bool) -> str:
    joined = " ".join(path.parts).lower()
    if "books" in joined:
        return "books"
    if "comic" in joined:
        return "comics"
    if any(token in joined for token in ["music", "spotify", "flac", "mp3"]):
        return "music"
    if any(token in joined for token in ["video", "concert", "tv", "rip", "mkv", "mp4", "bdmv"]):
        return "video"
    if any(token in joined for token in ["games", "psp", "nds", "3ds", "retroarch"]):
        return "games"
    if any(token in joined for token in ["picture", "pic", "jpg", "png"]):
        return "pictures"
    if any(token in joined for token in ["dev", "work", "document"]):
        return "work"
    return "folder" if is_dir else "file"


def infer_creator(path: Path) -> str:
    parts = [part for part in path.parts if part not in ("D:\\", "Active", "Archive", "Media", "Reading", "Games", "Work", "Apps", "Inbox")]
    for part in parts:
        if re.search(r"[A-Za-z\u3040-\u30ff\u4e00-\u9fff]", part) and len(part) > 2:
            return part
    return ""


def infer_title(path: Path) -> str:
    name = path.stem if path.is_file() else path.name
    name = re.sub(r"[_\-]+", " ", name)
    name = re.sub(r"\[[^\]]+\]", " ", name)
    name = normalize_whitespace(name)
    return name


def infer_series(path: Path) -> str:
    parts = [part for part in path.parts[-4:]]
    if len(parts) >= 2:
        return parts[-2]
    return ""


def infer_keywords(path: Path, category: str, excerpt: str) -> str:
    base = " ".join(path.parts[-4:]) + " " + category + " " + excerpt[:400]
    return " ".join(tokenize_text_for_index(base)[:80])


def should_skip_path(path: Path) -> bool:
    lowered_parts = [part.lower() for part in path.parts]
    if any(part in SKIP_PATH_PARTS for part in lowered_parts):
        return True
    name = path.name.lower()
    return any(pattern.match(name) for pattern in SKIP_NAME_PATTERNS)


def extract_text(path: Path) -> tuple[str, float]:
    ext = path.suffix.lower()
    try:
        if ext in TEXT_EXTENSIONS:
            text = path.read_text(encoding="utf-8", errors="ignore")
            return normalize_whitespace(text[:20000])[:4000], 0.8
        if ext in HTML_EXTENSIONS:
            parser = TextHTMLParser()
            parser.feed(path.read_text(encoding="utf-8", errors="ignore"))
            return normalize_whitespace(parser.get_text())[:4000], 0.7
        if ext in PDF_EXTENSIONS:
            pages = []
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                reader = PdfReader(str(path))
                for page in reader.pages[:5]:
                    pages.append(page.extract_text() or "")
            return normalize_whitespace(" ".join(pages))[:4000], 0.6
        if ext in EPUB_EXTENSIONS:
            with zipfile.ZipFile(path, "r") as zf:
                content = []
                for name in zf.namelist():
                    lower = name.lower()
                    if lower.endswith((".xhtml", ".html", ".htm")):
                        parser = TextHTMLParser()
                        parser.feed(zf.read(name).decode("utf-8", errors="ignore"))
                        content.append(parser.get_text())
                        if len(" ".join(content)) > 8000:
                            break
                return normalize_whitespace(" ".join(content))[:4000], 0.65
    except Exception:
        return "", 0.15
    return "", 0.1


def iter_catalog_items() -> Iterable[CatalogItem]:
    for root in ROOTS:
        if not root.exists():
            continue
        layer = root.name
        for current_root, dirnames, filenames in os.walk(root):
            current_path = Path(current_root)
            dirnames[:] = [name for name in dirnames if not should_skip_path(current_path / name)]
            dirnames.sort()
            filenames.sort()

            if should_skip_path(current_path):
                continue

            if current_path != root:
                stat = current_path.stat()
                category = infer_category(current_path, is_dir=True)
                title = infer_title(current_path)
                yield CatalogItem(
                    path=str(current_path),
                    parent_path=str(current_path.parent),
                    name=current_path.name,
                    layer=layer,
                    item_type="directory",
                    extension="",
                    size_bytes=0,
                    created_ts=stat.st_ctime,
                    modified_ts=stat.st_mtime,
                    inferred_title=title,
                    inferred_creator=infer_creator(current_path),
                    inferred_series=infer_series(current_path),
                    inferred_category=category,
                    inferred_language=infer_language(current_path),
                    keywords=infer_keywords(current_path, category, ""),
                    text_excerpt="",
                    confidence=0.5,
                )

            for filename in filenames:
                full_path = current_path / filename
                if should_skip_path(full_path):
                    continue
                try:
                    stat = full_path.stat()
                except OSError:
                    continue
                excerpt, confidence = extract_text(full_path)
                category = infer_category(full_path, is_dir=False)
                title = infer_title(full_path)
                yield CatalogItem(
                    path=str(full_path),
                    parent_path=str(full_path.parent),
                    name=full_path.name,
                    layer=layer,
                    item_type="file",
                    extension=full_path.suffix.lower(),
                    size_bytes=stat.st_size,
                    created_ts=stat.st_ctime,
                    modified_ts=stat.st_mtime,
                    inferred_title=title,
                    inferred_creator=infer_creator(full_path),
                    inferred_series=infer_series(full_path),
                    inferred_category=category,
                    inferred_language=infer_language(full_path),
                    keywords=infer_keywords(full_path, category, excerpt),
                    text_excerpt=excerpt,
                    confidence=confidence,
                )


def build_catalog(conn: sqlite3.Connection, incremental: bool) -> int:
    ensure_schema(conn)
    if not incremental:
        clear_catalog(conn)

    now = time.time()
    cur = conn.cursor()
    cur.execute("INSERT INTO runs (started_ts, mode, scanned_items) VALUES (?, ?, 0)", (now, "incremental" if incremental else "full"))
    run_id = cur.lastrowid

    scanned = 0
    for item in iter_catalog_items():
        scanned += 1
        cur.execute(
            """
            INSERT INTO items (
                path, parent_path, name, layer, item_type, extension, size_bytes,
                created_ts, modified_ts, inferred_title, inferred_creator,
                inferred_series, inferred_category, inferred_language,
                keywords, text_excerpt, confidence, last_scanned_ts
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(path) DO UPDATE SET
                parent_path=excluded.parent_path,
                name=excluded.name,
                layer=excluded.layer,
                item_type=excluded.item_type,
                extension=excluded.extension,
                size_bytes=excluded.size_bytes,
                created_ts=excluded.created_ts,
                modified_ts=excluded.modified_ts,
                inferred_title=excluded.inferred_title,
                inferred_creator=excluded.inferred_creator,
                inferred_series=excluded.inferred_series,
                inferred_category=excluded.inferred_category,
                inferred_language=excluded.inferred_language,
                keywords=excluded.keywords,
                text_excerpt=excluded.text_excerpt,
                confidence=excluded.confidence,
                last_scanned_ts=excluded.last_scanned_ts
            """,
            (
                item.path,
                item.parent_path,
                item.name,
                item.layer,
                item.item_type,
                item.extension,
                item.size_bytes,
                item.created_ts,
                item.modified_ts,
                item.inferred_title,
                item.inferred_creator,
                item.inferred_series,
                item.inferred_category,
                item.inferred_language,
                item.keywords,
                item.text_excerpt,
                item.confidence,
                now,
            ),
        )

    if incremental:
        cur.execute("DELETE FROM items WHERE last_scanned_ts < ?", (now,))
    cur.execute("INSERT INTO item_fts(item_fts) VALUES('delete-all')")
    cur.execute(
        """
        INSERT INTO item_fts (rowid, name, inferred_title, inferred_creator, inferred_series, inferred_category, keywords, text_excerpt, path)
        SELECT id, name, inferred_title, inferred_creator, inferred_series, inferred_category, keywords, text_excerpt, path
        FROM items
        """
    )
    cur.execute("UPDATE runs SET completed_ts=?, scanned_items=? WHERE id=?", (time.time(), scanned, run_id))
    conn.commit()
    return scanned


def vector_source_text(row: Mapping[str, Any]) -> str:
    parts = [
        str(row.get("inferred_title") or row.get("name") or ""),
        str(row.get("inferred_creator") or ""),
        str(row.get("inferred_series") or ""),
        str(row.get("inferred_category") or ""),
        str(row.get("keywords") or ""),
        str(row.get("text_excerpt") or "")[:1200],
        str(row.get("path") or ""),
    ]
    base = normalize_whitespace(" ".join(part for part in parts if part))
    tokens = tokenize_text_for_index(base)
    return normalize_whitespace(base + " " + " ".join(tokens[:160]))


def should_vector_index_item(row: Mapping[str, Any]) -> bool:
    category = str(mapping_value(row, "inferred_category") or "")
    item_type = str(mapping_value(row, "item_type") or "")
    extension = str(mapping_value(row, "extension") or "").lower()
    path_lower = str(mapping_value(row, "path") or "").lower()

    if category not in VECTOR_INDEX_CATEGORIES:
        return False
    if item_type == "directory":
        return True
    if extension and extension in VECTOR_FILE_EXTENSIONS:
        return True
    if category in {"books", "comics"} and any(token in path_lower for token in ["books", "comic", "manga", ".txt", ".pdf", ".epub"]):
        return True
    return False


def invalidate_vector_cache(conn: sqlite3.Connection) -> None:
    db_path = get_db_path(conn)
    _VECTOR_CACHE.pop(db_path, None)


def build_vector_index(conn: sqlite3.Connection, incremental: bool, batch_size: int = 96) -> int:
    ensure_schema(conn)
    encoder = get_vector_encoder()
    if getattr(encoder, "_model", None) is not None:
        batch_size = min(batch_size, 24)
    now = time.time()
    cur = conn.cursor()

    if incremental:
        item_query = """
            SELECT
                items.id,
                items.name,
                items.path,
                items.inferred_title,
                items.inferred_creator,
                items.inferred_series,
                items.inferred_category,
                items.keywords,
                items.text_excerpt,
                items.last_scanned_ts,
                item_vectors.updated_ts,
                item_vectors.model_name,
                item_vectors.dims
            FROM items
            LEFT JOIN item_vectors ON item_vectors.item_id = items.id
            WHERE item_vectors.item_id IS NULL
               OR items.last_scanned_ts > item_vectors.updated_ts
               OR item_vectors.model_name != ?
               OR item_vectors.dims != ?
            ORDER BY items.id
        """
        params: tuple[Any, ...] = (encoder.model_name, encoder.dimensions)
    else:
        conn.execute("DELETE FROM item_vectors")
        conn.commit()
        item_query = """
            SELECT
                items.id,
                items.name,
                items.path,
                items.inferred_title,
                items.inferred_creator,
                items.inferred_series,
                items.inferred_category,
                items.keywords,
                items.text_excerpt
            FROM items
            ORDER BY items.id
        """
        params = ()

    rows = conn.execute(item_query, params).fetchall()
    rows = [row for row in rows if should_vector_index_item(row)]
    updated = 0
    for index in range(0, len(rows), batch_size):
        batch = rows[index:index + batch_size]
        texts = [vector_source_text(dict(row)) for row in batch]
        vectors = encoder.encode_texts(texts).astype(np.float16)
        for row, vector in zip(batch, vectors, strict=True):
            cur.execute(
                """
                INSERT INTO item_vectors (item_id, model_name, dims, vector, updated_ts)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(item_id) DO UPDATE SET
                    model_name=excluded.model_name,
                    dims=excluded.dims,
                    vector=excluded.vector,
                    updated_ts=excluded.updated_ts
                """,
                (
                    row["id"],
                    encoder.model_name,
                    encoder.dimensions,
                    sqlite3.Binary(vector.tobytes()),
                    now,
                ),
            )
            updated += 1
        conn.commit()

    conn.execute("DELETE FROM item_vectors WHERE NOT EXISTS (SELECT 1 FROM items WHERE items.id = item_vectors.item_id)")
    eligible_ids = {
        int(row[0])
        for row in conn.execute(
            """
            SELECT id
            FROM items
            WHERE inferred_category IN ('books', 'comics', 'music', 'video', 'games', 'pictures')
              AND (
                item_type = 'directory'
                OR extension IN ('.txt', '.md', '.csv', '.json', '.html', '.htm', '.pdf', '.epub',
                                 '.mp3', '.flac', '.m4a', '.wav', '.aac', '.ogg',
                                 '.mp4', '.mkv', '.avi', '.mov', '.wmv', '.m4v', '.jpg', '.jpeg', '.png', '.webp',
                                 '.cbz', '.cbr', '.zip', '.rar', '.7z', '.iso')
              )
            """
        ).fetchall()
    }
    stored_ids = {int(row[0]) for row in conn.execute("SELECT item_id FROM item_vectors").fetchall()}
    stale_ids = sorted(stored_ids - eligible_ids)
    if stale_ids:
        for index in range(0, len(stale_ids), 900):
            chunk = stale_ids[index:index + 900]
            placeholders = ",".join("?" for _ in chunk)
            conn.execute(f"DELETE FROM item_vectors WHERE item_id IN ({placeholders})", chunk)
    conn.commit()
    invalidate_vector_cache(conn)
    return updated


def fts_query(query: str) -> str:
    tokens = tokenize_text_for_index(query)
    if not tokens:
        return '""'
    return " OR ".join(f'"{token}"' for token in tokens[:12])


def row_to_dict(row: Mapping[str, Any]) -> dict[str, Any]:
    return {key: row[key] for key in row.keys()}


def mapping_value(row: Mapping[str, Any], key: str, default: Any = "") -> Any:
    if hasattr(row, "keys") and key in row.keys():
        return row[key]
    return default


def search_catalog(conn: sqlite3.Connection, query: str, limit: int) -> list[dict[str, Any]]:
    conn.row_factory = sqlite3.Row
    query = query.strip()
    if not query:
        return []

    results = conn.execute(
        """
        SELECT
            items.*,
            bm25(item_fts) AS score
        FROM item_fts
        JOIN items ON items.id = item_fts.rowid
        WHERE item_fts MATCH ?
        ORDER BY score
        LIMIT ?
        """,
        (fts_query(query), limit),
    ).fetchall()

    if not results:
        like = f"%{query}%"
        results = conn.execute(
            """
            SELECT *, 999.0 AS score
            FROM items
            WHERE name LIKE ? OR path LIKE ? OR inferred_title LIKE ? OR keywords LIKE ?
            ORDER BY
                CASE WHEN item_type='directory' THEN 0 ELSE 1 END,
                size_bytes DESC
            LIMIT ?
            """,
            (like, like, like, like, limit),
        ).fetchall()
    return [row_to_dict(row) for row in results]


def get_db_path(conn: sqlite3.Connection) -> str:
    for _, _, filename in conn.execute("PRAGMA database_list").fetchall():
        if filename:
            return filename
    return str(DEFAULT_DB)


def load_vector_matrix(conn: sqlite3.Connection) -> tuple[np.ndarray, np.ndarray, str]:
    db_path = get_db_path(conn)
    db_stat = Path(db_path).stat()
    count_row = conn.execute(
        "SELECT COUNT(*), COALESCE(MAX(updated_ts), 0), COALESCE(MAX(dims), 0), COALESCE(MAX(model_name), '') FROM item_vectors"
    ).fetchone()
    count = int(count_row[0])
    max_updated = float(count_row[1] or 0.0)
    dims = int(count_row[2] or 0)
    model_name = str(count_row[3] or "")

    cached = _VECTOR_CACHE.get(db_path)
    if cached and cached["mtime"] == db_stat.st_mtime and cached["count"] == count and cached["updated"] == max_updated:
        return cached["ids"], cached["matrix"], cached["model_name"]

    rows = conn.execute("SELECT item_id, vector FROM item_vectors ORDER BY item_id").fetchall()
    if not rows or dims <= 0:
        return np.array([], dtype=np.int64), np.empty((0, 0), dtype=np.float16), ""

    ids = np.array([int(row[0]) for row in rows], dtype=np.int64)
    matrix = np.vstack([np.frombuffer(row[1], dtype=np.float16, count=dims) for row in rows])
    _VECTOR_CACHE[db_path] = {
        "mtime": db_stat.st_mtime,
        "count": count,
        "updated": max_updated,
        "ids": ids,
        "matrix": matrix,
        "model_name": model_name,
    }
    return ids, matrix, model_name


def fetch_items_by_ids(conn: sqlite3.Connection, ordered_ids: list[int]) -> list[dict[str, Any]]:
    if not ordered_ids:
        return []
    placeholders = ",".join("?" for _ in ordered_ids)
    rows = conn.execute(f"SELECT * FROM items WHERE id IN ({placeholders})", ordered_ids).fetchall()
    mapped = {int(row["id"]): row_to_dict(row) for row in rows}
    return [mapped[item_id] for item_id in ordered_ids if item_id in mapped]


def vector_search(conn: sqlite3.Connection, query: str, limit: int) -> list[dict[str, Any]]:
    query = normalize_whitespace(query)
    if not query:
        return []

    ids, matrix, model_name = load_vector_matrix(conn)
    if ids.size == 0 or matrix.size == 0:
        return []

    expanded_query = normalize_whitespace(query + " " + " ".join(tokenize_text_for_index(query)[:80]))
    query_vector = get_vector_encoder().encode_texts([expanded_query])[0].astype(np.float32)
    scores = matrix @ query_vector
    top_n = min(limit, ids.shape[0])
    if top_n <= 0:
        return []
    top_idx = np.argpartition(-scores, top_n - 1)[:top_n]
    ranked_idx = top_idx[np.argsort(scores[top_idx])[::-1]]
    ordered_ids = [int(ids[idx]) for idx in ranked_idx]
    items = fetch_items_by_ids(conn, ordered_ids)
    score_map = {int(ids[idx]): float(scores[idx]) for idx in ranked_idx}
    preferred_categories = preferred_vector_categories(query)
    enriched: list[dict[str, Any]] = []
    for item in items:
        item["vector_score"] = score_map.get(int(item["id"]), 0.0)
        item["vector_model"] = model_name
        if preferred_categories:
            category = str(item.get("inferred_category") or "")
            if category in preferred_categories:
                item["vector_score"] += 0.2 - (0.03 * preferred_categories.index(category))
        enriched.append(item)
    enriched.sort(key=lambda item: (-float(item.get("vector_score", 0.0)), str(item["path"])))
    return enriched[:limit]


def hybrid_search(conn: sqlite3.Connection, query: str, limit: int) -> list[dict[str, Any]]:
    keyword_rows = search_catalog(conn, query, max(limit * 4, 30))
    vector_rows = vector_search(conn, query, max(limit * 4, 30))

    merged: dict[int, dict[str, Any]] = {}
    for rank, row in enumerate(vector_rows):
        item = dict(row)
        item["hybrid_score"] = float(item.get("vector_score", 0.0)) + (1.0 / (rank + 1))
        merged[int(item["id"])] = item

    for rank, row in enumerate(keyword_rows):
        item_id = int(row["id"])
        if item_id not in merged:
            item = dict(row)
            item["vector_score"] = 0.0
            item["hybrid_score"] = 0.35 + (1.0 / (rank + 1))
            merged[item_id] = item
        else:
            merged[item_id]["hybrid_score"] += 0.35 + (1.0 / (rank + 1))
            merged[item_id]["score"] = row.get("score", merged[item_id].get("score", 999.0))

    ranked = sorted(
        merged.values(),
        key=lambda row: (
            -float(row.get("hybrid_score", 0.0)),
            -float(row.get("vector_score", 0.0)),
            float(row.get("score", 999.0)),
            str(row["path"]),
        ),
    )
    return ranked[:limit]


def score_row_for_tokens(row: Mapping[str, Any], tokens: list[str]) -> int:
    haystack = " ".join(
        [
            str(row.get("name") or ""),
            str(row.get("inferred_title") or ""),
            str(row.get("inferred_creator") or ""),
            str(row.get("inferred_series") or ""),
            str(row.get("keywords") or ""),
            str(row.get("text_excerpt") or ""),
            str(row.get("path") or ""),
        ]
    ).lower()
    score = 0
    for token in tokens:
        if token and token in haystack:
            score += 1
    if row.get("item_type") == "directory":
        score += 1
    return score


def supplemental_category_matches(
    conn: sqlite3.Connection,
    category_hint: str,
    tokens: list[str],
    limit: int,
) -> list[dict[str, Any]]:
    if not category_hint or not tokens:
        return []

    clauses = []
    params: list[str | int] = [category_hint]
    for token in tokens[:6]:
        like = f"%{token}%"
        clauses.append("(name LIKE ? OR path LIKE ? OR inferred_title LIKE ? OR keywords LIKE ? OR text_excerpt LIKE ?)")
        params.extend([like, like, like, like, like])

    params.append(limit * 8)
    query = f"""
        SELECT *, 999.0 AS score
        FROM items
        WHERE inferred_category = ?
          AND ({' OR '.join(clauses)})
        ORDER BY
            CASE WHEN item_type='directory' THEN 0 ELSE 1 END,
            size_bytes DESC
        LIMIT ?
    """
    return [row_to_dict(row) for row in conn.execute(query, params).fetchall()]


def query_terms(question: str) -> str:
    stopwords = {
        "what", "where", "are", "is", "my", "the", "do", "i", "have",
        "live", "videos", "video", "music", "songs", "albums", "show",
        "me", "for", "of", "in", "on", "a", "an", "to", "and",
        "which", "find", "all", "with", "library", "folder", "folders",
        "files", "file", "there", "that", "this"
    }
    tokens = tokenize_text_for_index(question)
    kept = [token for token in tokens if token.lower() not in stopwords]
    return " ".join(kept) if kept else question


def infer_question_category(question: str) -> str:
    question_lower = question.lower()
    if any(term in question_lower for term in ["novel", "novels", "book", "books", "小説", "本"]):
        return "books"
    if any(term in question_lower for term in ["comic", "comics", "manga", "漫画"]):
        return "comics"
    if any(term in question_lower for term in ["music", "song", "songs", "album", "albums", "音楽"]):
        return "music"
    if any(term in question_lower for term in ["video", "videos", "concert", "concerts", "tv", "movie", "movies", "ライブ", "動画"]):
        return "video"
    if any(term in question_lower for term in ["game", "games", "psp", "nds", "3ds", "ゲーム"]):
        return "games"
    return ""


def preferred_vector_categories(query: str) -> list[str]:
    query_lower = query.lower()
    if any(term in query_lower for term in ["novel", "novels", "book", "books", "小説", "本", "mystery", "mysteries", "ミステリー", "推理", "探偵"]):
        return ["books", "comics"]
    if any(term in query_lower for term in ["comic", "comics", "manga", "漫画"]):
        return ["comics", "books"]
    if any(term in query_lower for term in ["music", "song", "songs", "album", "albums", "音楽"]):
        return ["music", "video"]
    if any(term in query_lower for term in ["video", "videos", "concert", "concerts", "tv", "movie", "movies", "ライブ", "動画"]):
        return ["video", "music"]
    if any(term in query_lower for term in ["game", "games", "psp", "nds", "3ds", "ゲーム"]):
        return ["games"]
    return []


def answer_question(conn: sqlite3.Connection, question: str, limit: int) -> str:
    category_hint = infer_question_category(question)

    focused_query = query_terms(question)
    search_tokens = [
        token.lower()
        for token in tokenize_text_for_index(focused_query)
        if token.lower() not in GENERIC_SEARCH_TERMS
    ]

    results = hybrid_search(conn, focused_query, limit * 8)
    if category_hint and search_tokens:
        extras = supplemental_category_matches(conn, category_hint, search_tokens, limit)
        seen = {row["path"] for row in results}
        for row in extras:
            if row["path"] not in seen:
                results.append(row)
                seen.add(row["path"])

    filtered = [row for row in results if not category_hint or row["inferred_category"] == category_hint]
    if category_hint == "video":
        keyword_tokens = focused_query.lower().split()
        narrowed = [row for row in filtered if any(token in row["path"].lower() for token in keyword_tokens)]
        if narrowed:
            filtered = narrowed
    if category_hint == "music":
        narrowed = [row for row in filtered if row["extension"] in (".mp3", ".flac", ".m4a", ".wav", "", ".mkv", ".mp4")]
        if narrowed:
            filtered = narrowed
    if category_hint == "books":
        narrowed = [row for row in filtered if any(part in row["path"].lower() for part in ["books", ".txt", ".pdf", ".epub"])]
        if narrowed:
            filtered = narrowed
    if search_tokens:
        filtered = sorted(
            filtered,
            key=lambda row: (
                -score_row_for_tokens(row, search_tokens),
                -float(row.get("vector_score", 0.0)),
                -float(row.get("hybrid_score", 0.0)),
                float(row.get("score", 999.0)),
                str(row["path"]),
            ),
        )
    if not filtered:
        filtered = results[:limit]
    else:
        filtered = filtered[:limit]

    if not filtered:
        return "No grounded matches found in the current D: catalog."

    lines = []
    lines.append(f"Question: {question}")
    lines.append(f"Found {len(filtered)} grounded matches.")
    for row in filtered:
        title = row.get("inferred_title") or row.get("name")
        vector_score = row.get("vector_score")
        vector_text = f" | vector {float(vector_score):.3f}" if vector_score is not None else ""
        lines.append(f"- {title} [{row['inferred_category']}, {row['layer']}{vector_text}]")
        lines.append(f"  Path: {row['path']}")
    return "\n".join(lines)


def open_db(path: str) -> sqlite3.Connection:
    db_path = Path(path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def main() -> int:
    args = get_args()
    conn = open_db(args.db)
    ensure_schema(conn)

    if args.command == "build":
        scanned = build_catalog(conn, incremental=args.incremental)
        vector_updates = 0
        if not args.skip_vectors:
            vector_updates = build_vector_index(conn, incremental=args.incremental)
        count = conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]
        vector_count = conn.execute("SELECT COUNT(*) FROM item_vectors").fetchone()[0]
        print(f"Catalog built at {args.db}")
        print(f"Indexed items: {count}")
        print(f"Scanned items this run: {scanned}")
        print(f"Vector entries: {vector_count}")
        if not args.skip_vectors:
            print(f"Vector updates this run: {vector_updates}")
            print(f"Vector model: {get_vector_encoder().model_name}")
        return 0

    if args.command == "build-vectors":
        updates = build_vector_index(conn, incremental=args.incremental)
        vector_count = conn.execute("SELECT COUNT(*) FROM item_vectors").fetchone()[0]
        print(f"Vector index built at {args.db}")
        print(f"Vector entries: {vector_count}")
        print(f"Vector updates this run: {updates}")
        print(f"Vector model: {get_vector_encoder().model_name}")
        return 0

    if args.command == "search":
        rows = search_catalog(conn, args.query, args.limit)
        for row in rows:
            print(f"{row['path']} | {row['inferred_category']} | {row['layer']} | keyword")
        return 0

    if args.command == "vector-search":
        rows = vector_search(conn, args.query, args.limit)
        for row in rows:
            print(f"{row['path']} | {row['inferred_category']} | {row['layer']} | vector={float(row.get('vector_score', 0.0)):.4f}")
        return 0

    if args.command == "qa":
        print(answer_question(conn, args.question, args.limit))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())

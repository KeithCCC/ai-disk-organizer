import html
import sqlite3
import subprocess
import sys
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from catalog_d_drive import DEFAULT_DB, answer_question, ensure_schema, open_db, search_catalog, vector_search


WORKSPACE = Path(r"C:\Development\projects\ai-disk-organizer")
DB_PATH = DEFAULT_DB
HOST = "127.0.0.1"
PORT = 8787


def db_connect() -> sqlite3.Connection:
    conn = open_db(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    ensure_schema(conn)
    return conn


def html_page(title: str, body: str) -> bytes:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{title}</title>
  <style>
    :root {{
      --bg: #f5efe7;
      --panel: rgba(255, 250, 242, 0.95);
      --ink: #1d1b18;
      --muted: #665f55;
      --line: #d9cebf;
      --shadow: 0 20px 54px rgba(66, 47, 29, 0.08);
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: Georgia, "Times New Roman", serif;
      color: var(--ink);
      background:
        radial-gradient(circle at top left, rgba(164,76,47,0.12), transparent 24%),
        radial-gradient(circle at top right, rgba(47,107,70,0.12), transparent 24%),
        linear-gradient(180deg, #faf5ee 0%, var(--bg) 100%);
    }}
    .wrap {{
      width: min(1180px, calc(100% - 32px));
      margin: 0 auto;
      padding: 24px 0 36px;
    }}
    .hero, .panel {{
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 22px;
      box-shadow: var(--shadow);
      padding: 22px;
      margin-bottom: 18px;
    }}
    .eyebrow, .label {{
      text-transform: uppercase;
      letter-spacing: 0.08em;
      font-size: 0.78rem;
      color: var(--muted);
    }}
    h1, h2, h3, p, pre {{ margin-top: 0; }}
    h1 {{
      font-size: clamp(2rem, 4vw, 3.5rem);
      line-height: 0.95;
      margin: 8px 0 14px;
      letter-spacing: -0.04em;
    }}
    .grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
      gap: 14px;
      margin-top: 16px;
    }}
    .stat, .result {{
      padding: 16px;
      border-radius: 16px;
      border: 1px solid var(--line);
      background: rgba(255,255,255,0.55);
    }}
    .stat strong {{
      display: block;
      font-size: 1.7rem;
      margin-top: 6px;
    }}
    .nav {{
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin-top: 18px;
    }}
    .nav a, button {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      padding: 10px 14px;
      border-radius: 999px;
      border: 1px solid var(--line);
      background: #fff;
      color: var(--ink);
      text-decoration: none;
      font: inherit;
      cursor: pointer;
    }}
    form {{
      display: flex;
      gap: 10px;
      flex-wrap: wrap;
    }}
    input[type="text"] {{
      flex: 1;
      min-width: 280px;
      padding: 11px 12px;
      border-radius: 14px;
      border: 1px solid var(--line);
      font: inherit;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
    }}
    th, td {{
      text-align: left;
      padding: 10px 8px;
      border-bottom: 1px solid var(--line);
      vertical-align: top;
    }}
    code, pre {{
      overflow-wrap: anywhere;
      white-space: pre-wrap;
    }}
  </style>
</head>
<body>
  <main class="wrap">
    {body}
  </main>
</body>
</html>""".encode("utf-8")


def human_bytes(value: int) -> str:
    size = float(value or 0)
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if size < 1024 or unit == "TB":
            return f"{size:.2f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024
    return f"{int(value)} B"


def escape(value: str) -> str:
    return html.escape(str(value))


def render_result_card(row: sqlite3.Row) -> str:
    score_line = ""
    if row.get("vector_score") is not None:
        score_line = f"<p>Vector score: {float(row['vector_score']):.3f}</p>"
    return (
        "<div class='result'>"
        f"<div class='label'>{escape(row['inferred_category'])} / {escape(row['layer'])}</div>"
        f"<h3>{escape(row['inferred_title'] or row['name'])}</h3>"
        f"<p>{escape(row['path'])}</p>"
        f"<p>Type: {escape(row['item_type'])} | Size: {human_bytes(row['size_bytes'])}</p>"
        f"{score_line}"
        "</div>"
    )


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/":
            self.respond_html(self.render_home())
            return
        if parsed.path == "/browse":
            params = urllib.parse.parse_qs(parsed.query)
            self.respond_html(self.render_browse(params.get("path", [""])[0]))
            return
        if parsed.path == "/search":
            params = urllib.parse.parse_qs(parsed.query)
            self.respond_html(self.render_search(params.get("q", [""])[0]))
            return
        if parsed.path == "/vector-search":
            params = urllib.parse.parse_qs(parsed.query)
            self.respond_html(self.render_vector_search(params.get("q", [""])[0]))
            return
        if parsed.path == "/qa":
            params = urllib.parse.parse_qs(parsed.query)
            self.respond_html(self.render_qa(params.get("q", [""])[0]))
            return
        if parsed.path == "/recommendations":
            self.respond_html(self.render_recommendations())
            return
        self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        if self.path == "/refresh":
            command = [
                sys.executable,
                str(WORKSPACE / "catalog_d_drive.py"),
                "--db",
                str(DB_PATH),
                "build",
                "--incremental",
            ]
            completed = subprocess.run(command, capture_output=True, text=True)
            output = completed.stdout or completed.stderr or "Refresh complete."
            self.respond_html(self.render_message("Refresh finished", output))
            return
        self.send_error(HTTPStatus.NOT_FOUND)

    def respond_html(self, body: bytes) -> None:
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def render_home(self) -> bytes:
        conn = db_connect()
        totals = conn.execute(
            """
            SELECT
                SUM(CASE WHEN layer='Active' THEN size_bytes ELSE 0 END) AS active_bytes,
                SUM(CASE WHEN layer='Archive' THEN size_bytes ELSE 0 END) AS archive_bytes,
                SUM(CASE WHEN layer='Active' AND item_type='file' THEN 1 ELSE 0 END) AS active_files,
                SUM(CASE WHEN layer='Archive' AND item_type='file' THEN 1 ELSE 0 END) AS archive_files
            FROM items
            """
        ).fetchone()
        recent = conn.execute(
            """
            SELECT path, inferred_category, layer
            FROM items
            WHERE item_type='file'
            ORDER BY modified_ts DESC
            LIMIT 10
            """
        ).fetchall()
        body = f"""
        <section class="hero">
          <div class="eyebrow">Live Library</div>
          <h1>D:\\ content QA</h1>
          <p>Local catalog and QA layer for the reorganized D drive. Use search for direct lookups, QA for natural-language questions, browse for folder inspection, and recommendations for optimization ideas.</p>
          <div class="nav">
            <a href="/search">Search</a>
            <a href="/vector-search">Vector Search</a>
            <a href="/qa">QA</a>
            <a href="/browse?path=D%3A%5CActive">Browse Active</a>
            <a href="/browse?path=D%3A%5CArchive">Browse Archive</a>
            <a href="/recommendations">Recommendations</a>
            <form method="post" action="/refresh"><button type="submit">Refresh Catalog</button></form>
          </div>
          <div class="grid">
            <div class="stat"><div class="label">Active size</div><strong>{human_bytes(totals['active_bytes'] or 0)}</strong></div>
            <div class="stat"><div class="label">Archive size</div><strong>{human_bytes(totals['archive_bytes'] or 0)}</strong></div>
            <div class="stat"><div class="label">Active files</div><strong>{totals['active_files'] or 0:,}</strong></div>
            <div class="stat"><div class="label">Archive files</div><strong>{totals['archive_files'] or 0:,}</strong></div>
          </div>
        </section>
        <section class="panel">
          <h2>Recently updated files</h2>
          <table>
            <thead><tr><th>Path</th><th>Category</th><th>Layer</th></tr></thead>
            <tbody>
              {''.join(f"<tr><td>{escape(row['path'])}</td><td>{escape(row['inferred_category'])}</td><td>{escape(row['layer'])}</td></tr>" for row in recent)}
            </tbody>
          </table>
        </section>
        """
        return html_page("D Drive Live Library", body)

    def render_browse(self, path: str) -> bytes:
        conn = db_connect()
        target = path or r"D:\Active"
        parent = str(Path(target).parent)
        child_dirs = conn.execute(
            "SELECT path, name, layer, inferred_category FROM items WHERE item_type='directory' AND parent_path=? ORDER BY name",
            (target,),
        ).fetchall()
        child_files = conn.execute(
            "SELECT path, name, extension, size_bytes, inferred_category FROM items WHERE item_type='file' AND parent_path=? ORDER BY size_bytes DESC, name LIMIT 200",
            (target,),
        ).fetchall()
        body = f"""
        <section class="hero">
          <div class="eyebrow">Browse</div>
          <h1>{escape(target)}</h1>
          <div class="nav">
            <a href="/">Home</a>
            <a href="/browse?path={urllib.parse.quote(parent)}">Up one level</a>
          </div>
        </section>
        <section class="panel">
          <h2>Directories</h2>
          <div class="grid">
            {''.join(f"<div class='result'><div class='label'>{escape(row['inferred_category'])}</div><h3><a href='/browse?path={urllib.parse.quote(row['path'])}'>{escape(row['name'])}</a></h3><p>{escape(row['path'])}</p></div>" for row in child_dirs) or '<p>No child directories.</p>'}
          </div>
        </section>
        <section class="panel">
          <h2>Files</h2>
          <table>
            <thead><tr><th>Name</th><th>Type</th><th>Size</th><th>Path</th></tr></thead>
            <tbody>
              {''.join(f"<tr><td>{escape(row['name'])}</td><td>{escape(row['extension'] or row['inferred_category'])}</td><td>{human_bytes(row['size_bytes'])}</td><td>{escape(row['path'])}</td></tr>" for row in child_files) or "<tr><td colspan='4'>No files.</td></tr>"}
            </tbody>
          </table>
        </section>
        """
        return html_page("Browse", body)

    def render_search(self, query: str) -> bytes:
        conn = db_connect()
        rows = search_catalog(conn, query, 30) if query else []
        body = f"""
        <section class="hero">
          <div class="eyebrow">Search</div>
          <h1>Catalog search</h1>
          <form method="get" action="/search">
            <input type="text" name="q" value="{escape(query)}" placeholder="Search titles, paths, artists, series, keywords" />
            <button type="submit">Search</button>
          </form>
          <div class="nav"><a href="/">Home</a><a href="/vector-search">Vector search</a><a href="/qa">Ask a question</a></div>
        </section>
        <section class="panel">
          <h2>Results</h2>
          <div class="grid">
            {''.join(render_result_card(row) for row in rows) or '<p>No results yet.</p>'}
          </div>
        </section>
        """
        return html_page("Search", body)

    def render_vector_search(self, query: str) -> bytes:
        conn = db_connect()
        rows = vector_search(conn, query, 30) if query else []
        body = f"""
        <section class="hero">
          <div class="eyebrow">Vector Search</div>
          <h1>Semantic similarity search</h1>
          <p>Uses the local vector index to find conceptually similar items even when exact keywords do not match.</p>
          <form method="get" action="/vector-search">
            <input type="text" name="q" value="{escape(query)}" placeholder="Example: murder mystery novels or Band-Maid live acoustic" />
            <button type="submit">Search</button>
          </form>
          <div class="nav"><a href="/">Home</a><a href="/search">Keyword search</a><a href="/qa">Ask a question</a></div>
        </section>
        <section class="panel">
          <h2>Vector results</h2>
          <div class="grid">
            {''.join(render_result_card(row) for row in rows) or '<p>No vector results yet.</p>'}
          </div>
        </section>
        """
        return html_page("Vector Search", body)

    def render_qa(self, query: str) -> bytes:
        conn = db_connect()
        answer = answer_question(conn, query, 10) if query else "Ask a grounded question about the current D: catalog."
        body = f"""
        <section class="hero">
          <div class="eyebrow">QA</div>
          <h1>Ask the D:\\ library</h1>
          <form method="get" action="/qa">
            <input type="text" name="q" value="{escape(query)}" placeholder="Example: what murder mystery novels do I have?" />
            <button type="submit">Ask</button>
          </form>
          <div class="nav"><a href="/">Home</a><a href="/search">Keyword search</a><a href="/vector-search">Vector search</a></div>
        </section>
        <section class="panel">
          <h2>Answer</h2>
          <pre>{escape(answer)}</pre>
        </section>
        """
        return html_page("QA", body)

    def render_recommendations(self) -> bytes:
        conn = db_connect()
        stale = conn.execute(
            "SELECT path, size_bytes FROM items WHERE item_type='file' AND layer='Active' ORDER BY modified_ts ASC, size_bytes DESC LIMIT 20"
        ).fetchall()
        largest = conn.execute(
            "SELECT parent_path, SUM(size_bytes) AS total_bytes, COUNT(*) AS files FROM items WHERE item_type='file' GROUP BY parent_path ORDER BY total_bytes DESC LIMIT 20"
        ).fetchall()
        body = f"""
        <section class="hero">
          <div class="eyebrow">Recommendations</div>
          <h1>Optimization cues</h1>
          <div class="nav"><a href="/">Home</a><a href="/search">Keyword search</a><a href="/vector-search">Vector search</a></div>
        </section>
        <section class="panel">
          <h2>Largest folders by file payload</h2>
          <table>
            <thead><tr><th>Folder</th><th>Files</th><th>Total size</th></tr></thead>
            <tbody>
              {''.join(f"<tr><td>{escape(row['parent_path'])}</td><td>{row['files']}</td><td>{human_bytes(row['total_bytes'])}</td></tr>" for row in largest)}
            </tbody>
          </table>
        </section>
        <section class="panel">
          <h2>Oldest active files</h2>
          <table>
            <thead><tr><th>Path</th><th>Size</th></tr></thead>
            <tbody>
              {''.join(f"<tr><td>{escape(row['path'])}</td><td>{human_bytes(row['size_bytes'])}</td></tr>" for row in stale)}
            </tbody>
          </table>
        </section>
        """
        return html_page("Recommendations", body)

    def render_message(self, title: str, content: str) -> bytes:
        body = f"""
        <section class="hero">
          <div class="eyebrow">Task</div>
          <h1>{escape(title)}</h1>
          <div class="nav"><a href="/">Home</a></div>
        </section>
        <section class="panel"><pre>{escape(content)}</pre></section>
        """
        return html_page(title, body)


def main() -> int:
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"D drive live library running at http://{HOST}:{PORT}")
    server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

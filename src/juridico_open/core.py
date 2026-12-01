"""Offline retrieval. Legal status is never inferred from capture metadata."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import tempfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

import yaml

from . import __version__
from .articles import extract_articles, extract_chunks, normalize_number

SCHEMA_VERSION = 3
MAX_FRONTMATTER_BYTES = 64 * 1024
NORM_ROOTS = {"federal", "estaduais", "municipais", "reguladores", "jurisprudencia", "tratados"}
AUX_NAMES = {"readme.md", "progresso.md", "cobertura.md", "worklog.md", "license.md"}
AUDIT_DIRECTORIES = {"candidatos", "snapshots", "backup", "auditorias"}
REQUIRED_FIELDS = ("titulo", "tipo", "numero", "fonte")

_ARTICLE_QUERY = re.compile(
    r"^\s*art(?:igo)?\.?\s*(\d{1,3}(?:\.\d{3})+|\d+)(?:[º°o])?"
    r"(?:[-–]([A-Za-z]{1,3}))?\s*$",
    re.IGNORECASE,
)

_DOC_COLUMNS = (
    "tipo",
    "uf",
    "ano",
    "data",
    "urn",
    "versao",
    "revogada",
    "situacao",
    "ementa",
)


def git_blob_sha(raw: bytes) -> str:
    """SHA-1 of the Git blob, to compare bytes on disk with the index."""
    return hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest()


def candidate_norm(path: str, allow_audit: bool = False) -> bool:
    """Only normative trees are indexed; docs, backups and audits are not norms."""
    if path == "constituicao.md":
        return True
    rel = Path(path)
    if len(rel.parts) < 2 or rel.parts[0] not in NORM_ROOTS:
        return False
    if rel.name.lower() in AUX_NAMES:
        return False
    if any(part.startswith("_") for part in rel.parts):
        return False
    if not allow_audit and any(part in AUDIT_DIRECTORIES for part in rel.parts):
        return False
    return True


def _parse_frontmatter(text: str, relative_path: str) -> tuple[dict, int]:
    """Return metadata and the 1-based line where the body starts."""
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        return {}, 1
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            header = "\n".join(lines[1:index])
            if len(header.encode("utf-8", "replace")) > MAX_FRONTMATTER_BYTES:
                raise ValueError(f"Frontmatter too large: {relative_path}")
            try:
                metadata = yaml.safe_load(header) or {}
            except yaml.YAMLError as exc:
                raise ValueError(f"Invalid YAML: {relative_path}") from exc
            if not isinstance(metadata, dict):
                raise ValueError(f"Expected mapping: {relative_path}")
            return metadata, index + 2
    raise ValueError(f"Unterminated YAML: {relative_path}")


def read_document(
    root: Path, relative_path: str, commit: str, blob: str | None = None
) -> dict:
    root = root.resolve()
    rel = Path(relative_path)
    if rel.is_absolute() or ".." in rel.parts:
        raise ValueError(f"Unsafe path: {relative_path}")
    candidate = root / rel
    if any(part.is_symlink() for part in [candidate, *candidate.parents] if part != root.parent):
        raise ValueError(f"Symlink refused: {relative_path}")
    if not candidate.resolve().is_relative_to(root):
        raise ValueError(f"Outside corpus: {relative_path}")
    raw = candidate.read_bytes()
    if blob is not None and git_blob_sha(raw) != blob:
        hint = ""
        if b"\r\n" in raw:
            hint = (
                " (arquivo com CRLF no disco: provável core.autocrlf=true; "
                "rode `git config core.autocrlf false` e refaça o checkout)"
            )
        raise ValueError(f"Content differs from Git revision: {relative_path}{hint}")
    text = raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    metadata, _ = _parse_frontmatter(text, relative_path)
    source = metadata.get("fonte")
    source_origin = "frontmatter" if source else None
    if rel.as_posix() == "constituicao.md" and not source:
        match = re.search(
            r"^> Fonte: \[.*?\]\((https://www\.planalto\.gov\.br/[^\s)]+)\)",
            text,
            re.MULTILINE,
        )
        if match:
            source, source_origin = match.group(1), "text_header"
    return dict(
        path=rel.as_posix(),
        commit=commit,
        sha256=hashlib.sha256(raw).hexdigest(),
        source_url=source,
        source_origin=source_origin,
        metadata=metadata,
        text=text,
    )


def _as_text(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)
    text = str(value).strip()
    return text or None


def _as_flag(value: object) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return int(value)
    text = str(value).strip().lower()
    if text in {"true", "sim", "1", "yes"}:
        return 1
    if text in {"false", "não", "nao", "0", "no"}:
        return 0
    return None


def normalize_metadata(metadata: dict) -> dict:
    """Extract the stable contract without interpreting validity."""
    data = _as_text(metadata.get("data"))
    ano = _as_text(metadata.get("ano")) or (data[:4] if data and data[:4].isdigit() else None)
    return {
        "tipo": _as_text(metadata.get("tipo")),
        "uf": (_as_text(metadata.get("uf")) or "").upper() or None,
        "ano": ano,
        "data": data,
        "urn": _as_text(metadata.get("urn")),
        "versao": _as_text(metadata.get("versao_texto")),
        "revogada": _as_flag(metadata.get("revogada")),
        "situacao": _as_text(metadata.get("situacao")),
        "ementa": _as_text(metadata.get("ementa")),
    }


def _create_schema(db: sqlite3.Connection) -> None:
    db.execute("PRAGMA journal_mode = OFF")
    db.execute("PRAGMA synchronous = OFF")
    db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    db.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    db.execute(
        "CREATE TABLE docs ("
        " id INTEGER PRIMARY KEY,"
        " path TEXT NOT NULL UNIQUE,"
        ' "commit" TEXT NOT NULL,'
        " sha256 TEXT NOT NULL,"
        " source_url TEXT,"
        " source_origin TEXT,"
        " tipo TEXT, uf TEXT, ano TEXT, data TEXT, urn TEXT,"
        " versao TEXT, revogada INTEGER, situacao TEXT, ementa TEXT,"
        " metadata TEXT NOT NULL,"
        " n_articles INTEGER NOT NULL)"
    )
    db.execute(
        "CREATE TABLE articles ("
        " id INTEGER PRIMARY KEY,"
        " doc_id INTEGER NOT NULL,"
        " article_number TEXT,"
        " article_text TEXT NOT NULL,"
        " line_start INTEGER NOT NULL,"
        " line_end INTEGER NOT NULL,"
        " section TEXT)"
    )
    # External content: the FTS index reads article_text from `articles`.
    db.execute(
        "CREATE VIRTUAL TABLE articles_fts USING fts5("
        "article_text, article_number, content='articles', content_rowid='id')"
    )
    db.execute("CREATE INDEX articles_doc ON articles(doc_id)")
    db.execute("CREATE INDEX articles_number ON articles(article_number)")
    for column in ("tipo", "uf", "ano", "versao", "revogada"):
        db.execute(f"CREATE INDEX docs_{column} ON docs({column})")


def _insert_document(db: sqlite3.Connection, doc: dict) -> int:
    values = normalize_metadata(doc["metadata"])
    chunks = extract_chunks(doc["text"])
    cursor = db.execute(
        'INSERT INTO docs (path, "commit", sha256, source_url, source_origin, '
        + ", ".join(_DOC_COLUMNS)
        + ", metadata, n_articles) VALUES ("
        + ", ".join("?" * (5 + len(_DOC_COLUMNS) + 2))
        + ")",
        (
            doc["path"],
            doc["commit"],
            doc["sha256"],
            doc["source_url"],
            doc["source_origin"],
            *[values[column] for column in _DOC_COLUMNS],
            json.dumps(doc["metadata"], default=str, ensure_ascii=False),
            len(chunks),
        ),
    )
    doc_id = int(cursor.lastrowid)
    for chunk in chunks:
        inserted = db.execute(
            "INSERT INTO articles "
            "(doc_id, article_number, article_text, line_start, line_end, section) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                doc_id,
                chunk["article_number"],
                chunk["article_text"],
                chunk["line_start"],
                chunk["line_end"],
                chunk["section"],
            ),
        )
        db.execute(
            "INSERT INTO articles_fts (rowid, article_text, article_number) VALUES (?, ?, ?)",
            (inserted.lastrowid, chunk["article_text"], chunk["article_number"]),
        )
    return len(chunks)


def _write_meta(db: sqlite3.Connection, commit: str, documents: int, articles: int) -> None:
    meta = {
        "schema_version": str(SCHEMA_VERSION),
        "commit": commit,
        "documents": str(documents),
        "articles": str(articles),
        "built_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "tool_version": __version__,
    }
    db.executemany("INSERT INTO meta (key, value) VALUES (?, ?)", meta.items())


def build_index(
    root: Path,
    destination: Path,
    commit: str,
    entries=None,
    progress=None,
    allow_audit: bool = False,
    max_file_bytes: int | None = None,
) -> dict:
    """Build the index in a temporary file and replace the previous one atomically."""
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Expected full Git SHA")
    root = root.resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=destination.parent, suffix=".sqlite")
    os.close(handle)
    documents = articles = excluded = 0
    try:
        with closing(sqlite3.connect(temporary)) as db:
            _create_schema(db)
            if entries is None:
                entries = (
                    (path.relative_to(root).as_posix(), None)
                    for path in sorted(root.rglob("*.md"))
                    if ".git" not in path.relative_to(root).parts
                )
            for relative, blob in entries:
                if not relative.lower().endswith(".md"):
                    continue
                if not candidate_norm(relative, allow_audit):
                    excluded += 1
                    continue
                if max_file_bytes is not None:
                    size = (root / relative).stat().st_size
                    if size > max_file_bytes:
                        raise ValueError(
                            f"Arquivo maior que --max-file-bytes ({size}): {relative}"
                        )
                doc = read_document(root, relative, commit, blob)
                if relative != "constituicao.md" and not all(
                    doc["metadata"].get(field) for field in REQUIRED_FIELDS
                ):
                    excluded += 1
                    continue
                articles += _insert_document(db, doc)
                documents += 1
                if progress is not None:
                    progress(documents, path=relative)
            _write_meta(db, commit, documents, articles)
            db.commit()
        os.replace(temporary, destination)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return {
        "documents": documents,
        "articles": articles,
        "excluded_documents": excluded,
        "commit": commit,
        "schema_version": SCHEMA_VERSION,
    }


def _open_readonly(index: Path) -> sqlite3.Connection:
    return sqlite3.connect(Path(index).resolve().as_uri() + "?mode=ro", uri=True)


def check_schema(db: sqlite3.Connection) -> None:
    try:
        version = db.execute("PRAGMA user_version").fetchone()[0]
    except sqlite3.Error as exc:
        raise ValueError(
            "Rebuild index with juridico-open index (incompatible schema)"
        ) from exc
    if version != SCHEMA_VERSION:
        raise ValueError(
            "Rebuild index with juridico-open index "
            f"(schema {version}, expected {SCHEMA_VERSION})"
        )


def index_info(index: Path) -> dict:
    with closing(_open_readonly(index)) as db:
        check_schema(db)
        meta = dict(db.execute("SELECT key, value FROM meta"))
    return {
        "schema_version": int(meta["schema_version"]),
        "commit": meta.get("commit"),
        "documents": int(meta.get("documents", 0)),
        "articles": int(meta.get("articles", 0)),
        "built_at": meta.get("built_at"),
        "tool_version": meta.get("tool_version"),
    }


def _article_number(query: str) -> str | None:
    match = _ARTICLE_QUERY.match(query)
    if not match:
        return None
    suffix = f"-{match.group(2)}" if match.group(2) else ""
    return normalize_number(match.group(1) + suffix)


def _filter_sql(filters: dict) -> tuple[str, list]:
    clauses: list[str] = []
    params: list = []
    if filters.get("tipo"):
        clauses.append("d.tipo = ? COLLATE NOCASE")
        params.append(filters["tipo"])
    if filters.get("uf"):
        clauses.append("d.uf = ?")
        params.append(str(filters["uf"]).upper())
    if filters.get("ano"):
        clauses.append("d.ano = ?")
        params.append(str(filters["ano"]))
    if filters.get("versao"):
        clauses.append("d.versao LIKE ?")
        params.append(f"%{filters['versao']}%")
    if filters.get("excluir_revogadas"):
        clauses.append("(d.revogada IS NULL OR d.revogada = 0)")
    return ("" if not clauses else " AND " + " AND ".join(clauses)), params


def search(
    index: Path,
    query: str,
    limit: int = 10,
    offset: int = 0,
    filters: dict | None = None,
) -> list[dict]:
    if not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    if offset < 0:
        raise ValueError("offset must be zero or greater")
    tokens = re.findall(r"\w+", query, re.UNICODE)
    if not tokens:
        return []
    literal = " AND ".join('"' + token + '"' for token in tokens)
    where, params = _filter_sql(filters or {})
    number = _article_number(query)
    if number is None:
        order = " ORDER BY bm25(articles_fts, 1.0, 4.0), a.id LIMIT ? OFFSET ?"
        arguments = [literal, *params, limit, offset]
    else:
        order = (
            " ORDER BY CASE WHEN a.article_number = ? THEN 0 ELSE 1 END,"
            " bm25(articles_fts, 1.0, 4.0), a.id LIMIT ? OFFSET ?"
        )
        arguments = [literal, *params, number, limit, offset]
    sql = (
        'SELECT d.path, d."commit", d.sha256, d.source_url, d.source_origin, d.metadata,'
        " a.article_number, a.line_start, a.line_end, a.section,"
        " snippet(articles_fts, 0, '[', ']', ' … ', 40)"
        " FROM articles_fts"
        " JOIN articles a ON a.id = articles_fts.rowid"
        " JOIN docs d ON d.id = a.doc_id"
        f" WHERE articles_fts MATCH ?{where}{order}"
    )
    with closing(_open_readonly(index)) as db:
        check_schema(db)
        rows = db.execute(sql, arguments).fetchall()
    results = []
    for (
        path,
        commit,
        sha256,
        source_url,
        source_origin,
        metadata,
        article_number,
        line_start,
        line_end,
        section,
        snippet,
    ) in rows:
        item = json.loads(metadata)
        item.update(
            path=path,
            commit=commit,
            sha256=sha256,
            source_url=source_url,
            source_origin=source_origin,
            article_number=article_number,
            line_start=line_start,
            line_end=line_end,
            section=section,
            snippet=snippet,
        )
        results.append(item)
    return results


def verify_reference(
    root: Path,
    reference: dict,
    current_commit: str | None = None,
    manifest: dict | None = None,
) -> bool:
    if current_commit is not None and reference["commit"] != current_commit:
        return False
    try:
        if manifest is not None and reference["path"] not in manifest:
            return False
        doc = read_document(
            root,
            reference["path"],
            reference["commit"],
            manifest[reference["path"]] if manifest is not None else None,
        )
        if doc["sha256"] != reference["sha256"]:
            return False
        if doc["source_url"] != reference.get("source_url"):
            return False
        # Só referências de artigo (com article_text) conferem texto e linhas.
        # Resultados de busca trazem article_number, mas não o texto completo.
        if "article_number" in reference and "article_text" in reference:
            keys = ("article_number", "article_text", "line_start", "line_end", "section")
            return any(
                all(reference.get(key) == article[key] for key in keys)
                for article in extract_articles(doc["text"])
            )
        return True
    except (OSError, ValueError, KeyError):
        return False


def verify_references(
    root: Path,
    references,
    current_commit: str | None = None,
    manifest: dict | None = None,
) -> dict:
    results = []
    for reference in references:
        if not isinstance(reference, dict) or not all(
            isinstance(reference.get(key), str) for key in ("path", "commit", "sha256")
        ):
            raise ValueError(
                "Cada referência precisa ser um objeto com path, commit e sha256 strings"
            )
        results.append(
            {
                "path": reference["path"],
                "commit": reference["commit"],
                "verified": verify_reference(root, reference, current_commit, manifest),
            }
        )
    ok = sum(1 for item in results if item["verified"])
    return {
        "verified": bool(results) and ok == len(results),
        "total": len(results),
        "ok": ok,
        "results": results,
    }


def get_article(index: Path, path: str, number: str) -> list[dict]:
    """Return every occurrence; numbering can restart in annexes or ADCT."""
    number = normalize_number(number)
    with closing(_open_readonly(index)) as db:
        check_schema(db)
        rows = db.execute(
            'SELECT d.path, d."commit", d.sha256, d.source_url, d.source_origin, d.metadata,'
            " a.article_number, a.article_text, a.line_start, a.line_end, a.section"
            " FROM articles a JOIN docs d ON d.id = a.doc_id"
            " WHERE a.article_number = ? AND d.path = ? ORDER BY a.id",
            (number, path),
        ).fetchall()
    results = []
    for (
        doc_path,
        commit,
        sha256,
        source_url,
        source_origin,
        metadata,
        article_number,
        article_text,
        line_start,
        line_end,
        section,
    ) in rows:
        item = json.loads(metadata)
        item.update(
            path=doc_path,
            commit=commit,
            sha256=sha256,
            source_url=source_url,
            source_origin=source_origin,
            article_number=article_number,
            article_text=article_text,
            line_start=line_start,
            line_end=line_end,
            section=section,
        )
        results.append(item)
    return results

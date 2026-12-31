"""
core/slide_service.py

CRUD + FTS for slide_decks (songs / freeform slides).

Storage: data/slides/*.txt  (convention, not enforced)
DB: app.db  slide_decks + slides_fts (porter stemming) + slides_fts_prefix
    (unstemmed, for prefix-stable search)
Parser: core.slide_parser
"""

import json
import logging
import os
import sqlite3
from datetime import datetime, timezone
from typing import Optional

from core.database import DB_PATH, get_connection, init_db
from core.slide_parser import parse_slide_txt, parse_deck_format, strip_inline_markup, split_multisong, deck_to_txt

logger = logging.getLogger(__name__)

_SLIDES_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "slides")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _slides_to_fts_text(slides: list[dict]) -> str:
    """Concatenate slide texts for FTS indexing (markup stripped).

    Tagged text stays searchable even where a theme cannot show it.
    """
    parts = []
    for slide in slides:
        parts.append(strip_inline_markup(slide.get("text", "")))
        for target_text in (slide.get("targets") or {}).values():
            parts.append(strip_inline_markup(target_text or ""))
    return " \n ".join(parts)


def section_run_starts(slides: list[dict]) -> list[int]:
    """Start indices of consecutive same-section runs (None groups with None).

    Matches the strip's visual grouping; used for section-hop navigation.
    """
    runs: list[int] = []
    sentinel = object()
    last = sentinel
    for i, slide in enumerate(slides or []):
        sec = (slide or {}).get("section")
        if i == 0 or sec != last:
            runs.append(i)
        last = sec
    return runs


def _fts_sync_deck(conn: sqlite3.Connection, deck_id: int, title: str, slides: list[dict], tags: str | None):
    """Upsert FTS rows for deck_id (both stemmed + prefix tables). Caller must commit."""
    slide_text = _slides_to_fts_text(slides)
    tags = tags or ""
    for table in ("slides_fts", "slides_fts_prefix"):
        # For content='' FTS, delete via rowid, then insert.
        try:
            conn.execute(f"DELETE FROM {table} WHERE rowid = ?", (deck_id,))
        except Exception:
            try:
                conn.execute(
                    f"INSERT INTO {table}({table}, rowid, title, slide_text, tags)"
                    " VALUES('delete', ?, ?, ?, ?)",
                    (deck_id, title, "", tags),
                )
            except Exception:
                pass
        conn.execute(
            f"INSERT INTO {table}(rowid, title, slide_text, tags) VALUES (?, ?, ?, ?)",
            (deck_id, title, slide_text, tags),
        )


def _fts_delete_deck(conn: sqlite3.Connection, deck_id: int, title: str = "", tags: str | None = ""):
    for table in ("slides_fts", "slides_fts_prefix"):
        try:
            conn.execute(f"DELETE FROM {table} WHERE rowid = ?", (deck_id,))
        except Exception:
            try:
                conn.execute(
                    f"INSERT INTO {table}({table}, rowid, title, slide_text, tags)"
                    " VALUES('delete', ?, ?, ?, ?)",
                    (deck_id, title, "", tags or ""),
                )
            except Exception:
                pass


# ── CRUD ────────────────────────────────────────────────────────────────────

def create_deck(
    raw_text: str,
    source_path: str | None = None,
    author: str | None = None,
    year: int | None = None,
    ccli: str | None = None,
    tags: str | None = None,
) -> dict:
    """
    Parse raw_text, insert deck, sync FTS. Returns deck dict.
    Raises ValueError if no title could be parsed (title may be "" — we allow it, but caller can validate).
    """
    parsed = parse_slide_txt(raw_text)
    return create_deck_from_slides(
        title=parsed["title"],
        slides=parsed["slides"],
        source_path=source_path,
        author=author,
        year=year,
        ccli=ccli,
        tags=tags,
        raw_text=raw_text,
    )


def create_deck_from_slides(
    title: str,
    slides: list[dict],
    source_path: str | None = None,
    author: str | None = None,
    year: int | None = None,
    ccli: str | None = None,
    tags: str | None = None,
    raw_text: str = "",
) -> dict:
    """
    Insert a deck from pre-parsed slides (bypasses the txt parser).
    If a deck with the same source_path exists it is updated in place.
    Returns deck dict with "_was_created" flag (True=new row, False=updated).
    """
    init_db()
    slides_json = json.dumps(slides, ensure_ascii=False)
    now = _now_iso()

    conn = get_connection()
    existing = None
    if source_path:
        existing = conn.execute(
            "SELECT id FROM slide_decks WHERE source_path = ?", (source_path,)
        ).fetchone()

    if existing:
        deck_id = existing["id"]
        conn.execute(
            """UPDATE slide_decks
               SET title=?, author=?, year=?, ccli=?, tags=?, raw_text=?, slides_json=?, updated_at=?
               WHERE id=?""",
            (title, author, year, ccli, tags, raw_text, slides_json, now, deck_id),
        )
        _fts_sync_deck(conn, deck_id, title, slides, tags)
        was_created = False
    else:
        cur = conn.execute(
            """INSERT INTO slide_decks
               (title, author, year, ccli, tags, source_path, raw_text, slides_json, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (title, author, year, ccli, tags, source_path, raw_text, slides_json, now, now),
        )
        deck_id = cur.lastrowid
        _fts_sync_deck(conn, deck_id, title, slides, tags)
        was_created = True

    conn.commit()
    conn.close()
    deck = get_deck(deck_id)
    deck["_was_created"] = was_created
    return deck


def get_deck(deck_id: int) -> Optional[dict]:
    conn = get_connection()
    row = conn.execute("SELECT * FROM slide_decks WHERE id = ?", (deck_id,)).fetchone()
    conn.close()
    if not row:
        return None
    return _row_to_deck(row)


def list_decks(order_by: str = "updated_at DESC") -> list[dict]:
    # whitelist order_by to avoid injection
    allowed = {"updated_at DESC", "updated_at ASC", "created_at DESC", "created_at ASC", "title ASC", "title DESC"}
    if order_by not in allowed:
        order_by = "updated_at DESC"
    conn = get_connection()
    rows = conn.execute(f"SELECT * FROM slide_decks ORDER BY {order_by}").fetchall()
    conn.close()
    return [_row_to_deck(r) for r in rows]


def list_deck_summaries(order_by: str = "updated_at DESC") -> list[dict]:
    """Library-list rows WITHOUT slides_json (100k-deck scale safe).

    Returns id/title/slide_count/updated_at (+ lowercase title for fast
    filtering). Full slides load on demand via get_deck().
    """
    allowed = {"updated_at DESC", "updated_at ASC", "created_at DESC", "created_at ASC", "title ASC", "title DESC"}
    if order_by not in allowed:
        order_by = "updated_at DESC"
    conn = get_connection()
    rows = conn.execute(
        f"""SELECT id, title, updated_at,
                   COALESCE(json_array_length(slides_json), 0) AS slide_count
            FROM slide_decks ORDER BY {order_by}"""
    ).fetchall()
    conn.close()
    out = []
    for r in rows:
        title = r["title"] or "(untitled)"
        out.append({"id": r["id"], "title": title,
                    "slide_count": r["slide_count"] or 0,
                    "updated_at": (r["updated_at"] or "")[:10],
                    "_title_lower": title.lower()})
    return out


def update_deck(
    deck_id: int,
    raw_text: str | None = None,
    author: str | None = None,
    year: int | None = None,
    ccli: str | None = None,
    tags: str | None = None,
    source_path: str | None = None,
) -> Optional[dict]:
    """
    Update deck. If raw_text provided, re-parse title/slides. Other fields update if not None.
    Pass tags="" to clear. Returns updated deck or None if not found.
    """
    init_db()
    conn = get_connection()
    row = conn.execute("SELECT * FROM slide_decks WHERE id = ?", (deck_id,)).fetchone()
    if not row:
        conn.close()
        return None

    cur_title = row["title"]
    cur_slides_json = row["slides_json"]
    cur_raw = row["raw_text"]
    cur_author = row["author"]
    cur_year = row["year"]
    cur_ccli = row["ccli"]
    cur_tags = row["tags"]
    cur_source = row["source_path"]

    # Determine new values
    new_raw = cur_raw
    new_title = cur_title
    new_slides_json = cur_slides_json
    new_slides = json.loads(cur_slides_json) if cur_slides_json else []

    if raw_text is not None:
        parsed = parse_slide_txt(raw_text)
        new_raw = raw_text
        new_title = parsed["title"]
        new_slides = parsed["slides"]
        new_slides_json = json.dumps(new_slides, ensure_ascii=False)

    # Use sentinel to allow clearing: if caller passed the param (not default None for update),
    # we can't distinguish "not passed" vs "clear". So we use a trick: inspect call via
    # explicit None means clear for tags/author/ccli/year/source_path — but that also means
    # we can't skip update. Instead caller should fetch and pass through values they want kept.
    # Simpler: only update non-None values for optional fields; to clear, caller uses "".
    # For year, None means no change; to clear year pass -1 or handle externally.
    new_author = author if author is not None else cur_author
    new_year = year if year is not None else cur_year
    new_ccli = ccli if ccli is not None else cur_ccli
    new_tags = tags if tags is not None else cur_tags
    new_source = source_path if source_path is not None else cur_source

    now = _now_iso()
    conn.execute(
        """UPDATE slide_decks
           SET title=?, author=?, year=?, ccli=?, tags=?, source_path=?, raw_text=?, slides_json=?, updated_at=?
           WHERE id=?""",
        (new_title, new_author, new_year, new_ccli, new_tags, new_source, new_raw, new_slides_json, now, deck_id),
    )
    # FTS sync
    _fts_sync_deck(conn, deck_id, new_title, new_slides, new_tags)
    conn.commit()
    conn.close()
    return get_deck(deck_id)


def update_slide(deck_id: int, index: int, text: str) -> Optional[dict]:
    """Update one slide's text in place (section unchanged, indices stable).

    Reuses update_deck so FTS/timestamps stay consistent. Raises IndexError
    for a bad index and ValueError for empty text (an emptied slide would
    vanish on reparse and shift every following index — use the full text
    edit to restructure instead).
    """
    deck = get_deck(deck_id)
    if deck is None:
        return None
    slides = deck.get("slides", [])
    if not (0 <= index < len(slides)):
        raise IndexError(f"slide index {index} out of range (0..{len(slides) - 1})")
    text = (text or "").strip()
    if not text:
        raise ValueError("slide text must not be empty")
    slides[index] = {"section": slides[index].get("section"), "text": text,
                     "marker": slides[index].get("marker")}
    raw = deck_to_txt(deck.get("title") or "", slides, deck.get("format"))
    return update_deck(deck_id, raw_text=raw)


def delete_deck(deck_id: int) -> bool:
    conn = get_connection()
    row = conn.execute("SELECT title, tags FROM slide_decks WHERE id = ?", (deck_id,)).fetchone()
    if not row:
        conn.close()
        return False
    _fts_delete_deck(conn, deck_id, row["title"], row["tags"])
    conn.execute("DELETE FROM slide_decks WHERE id = ?", (deck_id,))
    conn.commit()
    conn.close()
    return True


def _row_to_deck(row: sqlite3.Row) -> dict:
    try:
        slides = json.loads(row["slides_json"]) if row["slides_json"] else []
    except Exception:
        slides = []
    return {
        "id": row["id"],
        "title": row["title"],
        "author": row["author"],
        "year": row["year"],
        "ccli": row["ccli"],
        "tags": row["tags"],
        "source_path": row["source_path"],
        "raw_text": row["raw_text"],
        "format": parse_deck_format(row["raw_text"] or ""),
        "slides": slides,
        "slides_json": row["slides_json"],
        "slide_count": len(slides),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def find_deck_id_for_slides(title: str | None, slides: list) -> int | None:
    """Resolve a deck id for schedule items saved before deck_id existed.

    Matches by title plus exact slide content, so two decks sharing a
    title stay distinct. Returns None when nothing matches.
    """
    if not slides:
        return None
    wanted = [(s.get("section"), s.get("text"), s.get("marker", False),
               s.get("targets") or None) for s in slides
              if isinstance(s, dict)]
    init_db()
    conn = get_connection()
    try:
        if title:
            rows = conn.execute(
                "SELECT id, slides_json FROM slide_decks WHERE title = ?",
                (title,)).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, slides_json FROM slide_decks").fetchall()
    finally:
        conn.close()
    for row in rows:
        try:
            stored = json.loads(row["slides_json"] or "[]")
        except Exception:
            continue
        have = [(s.get("section"), s.get("text"), s.get("marker", False),
                 s.get("targets") or None) for s in stored
                if isinstance(s, dict)]
        if have == wanted:
            return int(row["id"])
    return None


# ── Import / Reparse ────────────────────────────────────────────────────────

def import_txt(path: str, tags: str | None = None,
               theme_data: dict | None = None) -> list[dict]:
    """
    Read txt file at path and create deck(s).

    Multi-song files are supported: a run of \\n × 5+ followed by a title line
    (#/%) splits songs. Single-song files keep classic behavior (deck keyed by
    source_path=abspath, re-import updates in place). Multi-song decks are
    keyed by abspath#<index>; re-import updates existing indexes and removes
    stale extras.

    Returns the list of imported/updated deck dicts.
    """
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    with open(path, "r", encoding="utf-8-sig") as f:
        raw = f.read()

    init_db()
    abs_path = os.path.abspath(path)
    chunks = split_multisong(raw)
    parsed_songs = [parse_slide_txt(c) for c in chunks]
    # Drop fully-empty chunks (no title and no slides) unless it's the only one
    if len(parsed_songs) > 1:
        parsed_songs = [p for p in parsed_songs if p["title"] or p["slides"]]
    if not parsed_songs or not raw.strip():
        return []

    def _attach_warnings(deck, song):
        if deck is not None and theme_data is not None:
            from core.gateways import unresolved_target_names

            deck["_target_warnings"] = unresolved_target_names(
                song["slides"], theme_data)
        return deck

    # All txt imports are keyed by abspath#<index> so files can grow/shrink
    # between 1 and N songs without orphaning decks.
    conn = get_connection()
    existing_rows = conn.execute(
        "SELECT id, source_path FROM slide_decks WHERE source_path = ? OR source_path LIKE ? ORDER BY id",
        (abs_path, abs_path + "#%"),
    ).fetchall()
    conn.close()
    existing_ids = [r["id"] for r in existing_rows]

    def _lookup(source: str) -> int | None:
        row = next((r for r in existing_rows if r["source_path"] == source), None)
        return row["id"] if row else None

    def _cleanup(keep: set[int]):
        for deck_id in existing_ids:
            if deck_id not in keep:
                delete_deck(deck_id)

    if len(parsed_songs) == 1:
        song = parsed_songs[0]
        target = f"{abs_path}#0"
        deck_id = _lookup(target) or _lookup(abs_path)  # legacy plain-abspath decks
        if deck_id:
            d = update_deck(deck_id, raw_text=raw, tags=tags, source_path=target)
            _cleanup({d["id"]} if d else set())
            return [_attach_warnings(d, song)] if d else []
        d = create_deck_from_slides(
            title=song["title"], slides=song["slides"],
            source_path=target, raw_text=raw, tags=tags,
        )
        _cleanup({d["id"]})
        return [_attach_warnings(d, song)]

    # ── Multi-song ──
    decks: list[dict] = []
    for i, song in enumerate(parsed_songs):
        deck = create_deck_from_slides(
            title=song["title"],
            slides=song["slides"],
            source_path=f"{abs_path}#{i}",
            raw_text=chunks[i],
            tags=tags,
        )
        decks.append(_attach_warnings(deck, song))

    _cleanup({d["id"] for d in decks})
    return decks


def import_all_txts(directory: str | None = None) -> list[dict]:
    """Import every .txt/.rcmd in directory (default data/slides)."""
    directory = directory or _SLIDES_DIR
    if not os.path.isdir(directory):
        return []
    decks = []
    for fname in sorted(os.listdir(directory)):
        if fname.lower().endswith((".txt", ".rcmd")):
            path = os.path.join(directory, fname)
            try:
                decks.extend(import_txt(path))
            except Exception:
                continue
    return decks


def reparse_all() -> int:
    """Re-parse raw_text for every txt-sourced deck (after parser change).
    Skips EasyWorship decks (their raw_text is RTF, not our txt format)."""
    init_db()
    conn = get_connection()
    rows = conn.execute(
        "SELECT id, raw_text FROM slide_decks "
        "WHERE source_path IS NULL OR source_path NOT LIKE 'easyworship://%'"
    ).fetchall()
    # Collect to avoid cursor invalidation during update
    items = [(r["id"], r["raw_text"]) for r in rows]
    conn.close()

    count = 0
    for deck_id, raw in items:
        parsed = parse_slide_txt(raw)
        slides = parsed["slides"]
        title = parsed["title"]
        slides_json = json.dumps(slides, ensure_ascii=False)
        now = _now_iso()
        conn2 = get_connection()
        conn2.execute(
            "UPDATE slide_decks SET title=?, slides_json=?, updated_at=? WHERE id=?",
            (title, slides_json, now, deck_id),
        )
        # FTS sync — need tags
        row2 = conn2.execute("SELECT tags FROM slide_decks WHERE id=?", (deck_id,)).fetchone()
        tags = row2["tags"] if row2 else None
        _fts_sync_deck(conn2, deck_id, title, slides, tags)
        conn2.commit()
        conn2.close()
        count += 1
    return count


# ── Search ──────────────────────────────────────────────────────────────────

def search_decks(query: str, limit: int = 20) -> list[dict]:
    """
    Prefix-stable deck search with vernacular folding.

    All query words but the last are exact (porter-stemmed) AND terms;
    the last word is a PREFIX on the unstemmed index — so each keystroke
    narrows (filters) instead of reshuffling, and partial stems never
    go empty mid-word. A trailing space starts no new word (pure filter:
    identical results). To broaden, delete back to the stem ("worship"
    covers the whole worship family). Diacritics fold both sides via
    unicode61 remove_diacritics (Yorùbá ↔ yoruba).
    Ranking: bm25 title 3.0 / slide_text 1.0 / tags 0.5 for multi-word
    queries; title-startswith first, then recency, for single-prefix
    queries. Returns decks ordered by relevance.

    Relevance intent: title match > slide_text match > tags match.
    """
    from core.text_utils import split_search_words, fold_diacritics
    words = split_search_words(query)
    if not words:
        return []

    init_db()
    conn = get_connection()

    complete, last = words[:-1], words[-1]
    prefix_q = "{title slide_text tags} : " + last + "*"
    results = []
    try:
        if complete:
            # Multi-word: porter candidates ranked by bm25, intersected
            # with the prefix set (same rowids, both tables share ids).
            porter_q = " ".join(f'"{w}"' for w in complete)
            rows = conn.execute(
                """
                SELECT d.*, f.rank as rank
                FROM slide_decks d
                JOIN (
                    SELECT rowid, bm25(slides_fts, 3.0, 1.0, 0.5) AS rank
                    FROM slides_fts
                    WHERE slides_fts MATCH ?
                    ORDER BY rank
                ) f ON f.rowid = d.id
                WHERE EXISTS (
                    SELECT 1 FROM slides_fts_prefix p
                    WHERE p.rowid = d.id AND slides_fts_prefix MATCH ?
                )
                ORDER BY f.rank
                """,
                (porter_q, prefix_q),
            ).fetchall()
        else:
            # Single prefix: filter-like; title-startswith first.
            rows = conn.execute(
                """
                SELECT d.* FROM slide_decks d
                JOIN (
                    SELECT rowid FROM slides_fts_prefix
                    WHERE slides_fts_prefix MATCH ?
                    LIMIT ?
                ) f ON f.rowid = d.id
                """,
                (prefix_q, limit),
            ).fetchall()
            # Stable sorts: recency first, then title-startswith grouping.
            rows = sorted(rows, key=lambda r: r["updated_at"] or "",
                          reverse=True)
            rows.sort(key=lambda r: (
                0 if fold_diacritics(r["title"] or "").lower().startswith(last)
                else 1))
    except sqlite3.OperationalError as e:
        # FTS tables missing or query syntax error — return empty.
        # Logged loud: this mask once hid a real MATCH bug as "no hits".
        logger.warning("search_decks query failed for %r: %s", query, e)
        conn.close()
        return []

    conn.close()
    for r in rows[:limit]:
        d = _row_to_deck(r)
        try:
            d["rank"] = r["rank"]
        except Exception:
            pass
        results.append(d)
    return results

import sqlite3
from pathlib import Path

DB_PATH = Path("clips.db")


def _connect(db_path: Path = DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: Path = DB_PATH) -> None:
    """Create the clips, clip_segments, and segment_sframes tables if missing."""
    with _connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS clips (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                drive_file_id TEXT UNIQUE NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS clip_segments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                clip_id INTEGER NOT NULL REFERENCES clips(id) ON DELETE CASCADE,
                start_time TEXT NOT NULL,
                end_time TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS segment_sframes (
                segment_id INTEGER NOT NULL REFERENCES clip_segments(id) ON DELETE CASCADE,
                sframe TEXT NOT NULL,
                UNIQUE(segment_id, sframe)
            );

            CREATE INDEX IF NOT EXISTS idx_segment_sframes_sframe
                ON segment_sframes(sframe);
            """
        )


def save_clip(
    drive_file_id: str,
    segments: list[dict],
    db_path: Path = DB_PATH,
) -> int:
    """Persist an uploaded Drive file ID and its segments/sframes in one transaction."""
    with _connect(db_path) as conn:
        cursor = conn.execute(
            "INSERT INTO clips (drive_file_id) VALUES (?)",
            (drive_file_id,),
        )
        clip_id = cursor.lastrowid

        for segment in segments:
            seg_cursor = conn.execute(
                "INSERT INTO clip_segments (clip_id, start_time, end_time) VALUES (?, ?, ?)",
                (clip_id, segment["start_time"], segment["end_time"]),
            )
            segment_id = seg_cursor.lastrowid

            sframes = {
                s.strip().lower()
                for s in segment.get("sframe", [])
                if isinstance(s, str) and s.strip()
            }
            if sframes:
                conn.executemany(
                    "INSERT OR IGNORE INTO segment_sframes (segment_id, sframe) VALUES (?, ?)",
                    [(segment_id, tag) for tag in sframes],
                )

    return clip_id


def search_by_sframe(tag: str, db_path: Path = DB_PATH) -> list[dict]:
    """Return all clip segments matching the given sframe tag."""
    normalized = tag.strip().lower()
    if not normalized:
        return []

    with _connect(db_path) as conn:
        rows = conn.execute(
            """
            SELECT
                c.drive_file_id,
                cs.start_time,
                cs.end_time
            FROM segment_sframes ss
            JOIN clip_segments cs ON cs.id = ss.segment_id
            JOIN clips c ON c.id = cs.clip_id
            WHERE ss.sframe = ?
            ORDER BY c.id, cs.id;
            """,
            (normalized,),
        ).fetchall()

    return [dict(row) for row in rows]


import sqlite3
import os
import time
import threading
from pathlib import Path

DB_DIR = Path.home() / ".cache" / "file_ind_sys"
DB_PATH = DB_DIR / "index.db"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS files (
    id          INTEGER PRIMARY KEY,
    path        TEXT UNIQUE NOT NULL,
    name        TEXT NOT NULL,
    extension   TEXT,
    size        INTEGER,
    mode        INTEGER,
    uid         INTEGER,
    gid         INTEGER,
    owner       TEXT,
    group_name  TEXT,
    atime       REAL,
    mtime       REAL,
    ctime       REAL,
    btime       REAL,
    mime_type   TEXT,
    mime_encoding TEXT,
    magic       TEXT,
    is_dir      INTEGER DEFAULT 0,
    is_symlink  INTEGER DEFAULT 0,
    inode       INTEGER,
    hardlinks   INTEGER,
    icon_name   TEXT,
    indexed_at  REAL DEFAULT (strftime('%s','now'))
);

CREATE TABLE IF NOT EXISTS metadata_images (
    file_id      INTEGER PRIMARY KEY REFERENCES files(id) ON DELETE CASCADE,
    width        INTEGER,
    height       INTEGER,
    dpi_x        REAL,
    dpi_y        REAL,
    color_mode   TEXT,
    camera_make  TEXT,
    camera_model TEXT,
    date_taken   TEXT,
    gps_lat      REAL,
    gps_lon      REAL,
    has_exif     INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS metadata_media (
    file_id     INTEGER PRIMARY KEY REFERENCES files(id) ON DELETE CASCADE,
    duration    REAL,
    bitrate     INTEGER,
    sample_rate INTEGER,
    channels    INTEGER,
    width       INTEGER,
    height      INTEGER,
    codec       TEXT,
    has_thumbnail INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS metadata_documents (
    file_id      INTEGER PRIMARY KEY REFERENCES files(id) ON DELETE CASCADE,
    title        TEXT,
    author       TEXT,
    page_count   INTEGER,
    word_count   INTEGER,
    created_date TEXT,
    modified_date TEXT
);

CREATE TABLE IF NOT EXISTS tags (
    id   INTEGER PRIMARY KEY,
    name TEXT UNIQUE NOT NULL
);

CREATE TABLE IF NOT EXISTS file_tags (
    file_id INTEGER REFERENCES files(id) ON DELETE CASCADE,
    tag_id  INTEGER REFERENCES tags(id) ON DELETE CASCADE,
    PRIMARY KEY (file_id, tag_id)
);

CREATE INDEX IF NOT EXISTS idx_files_path      ON files(path);
CREATE INDEX IF NOT EXISTS idx_files_mime      ON files(mime_type);
CREATE INDEX IF NOT EXISTS idx_files_mtime     ON files(mtime);
CREATE INDEX IF NOT EXISTS idx_files_btime     ON files(btime);
CREATE INDEX IF NOT EXISTS idx_files_name      ON files(name);
CREATE INDEX IF NOT EXISTS idx_files_extension ON files(extension);
CREATE INDEX IF NOT EXISTS idx_files_is_dir    ON files(is_dir);
CREATE INDEX IF NOT EXISTS idx_files_parent    ON files(path);
CREATE INDEX IF NOT EXISTS idx_files_size      ON files(size);
"""


class Database:
    def __init__(self, db_path: str | os.PathLike | None = None):
        self.db_path = Path(db_path or DB_PATH)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self.conn = sqlite3.connect(str(self.db_path), check_same_thread=False, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        with self._lock:
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.execute("PRAGMA foreign_keys=ON")
            for stmt in SCHEMA_SQL.strip().split(";"):
                stmt = stmt.strip()
                if stmt:
                    self.conn.execute(stmt)

    def close(self):
        self.conn.close()

    def _run(self, sql: str, params=None, *, fetchone=False, fetchall=False):
        with self._lock:
            cur = self.conn.execute(sql, params or [])
            if fetchone:
                return cur.fetchone()
            if fetchall:
                return cur.fetchall()
            return cur

    def upsert_file(self, file_data: dict) -> int:
        sql = """
        INSERT INTO files (path, name, extension, size, mode,
                           uid, gid, owner, group_name,
                           atime, mtime, ctime, btime,
                           mime_type, mime_encoding, magic,
                           is_dir, is_symlink, inode, hardlinks,
                           icon_name, indexed_at)
        VALUES (:path, :name, :extension, :size, :mode,
                :uid, :gid, :owner, :group_name,
                :atime, :mtime, :ctime, :btime,
                :mime_type, :mime_encoding, :magic,
                :is_dir, :is_symlink, :inode, :hardlinks,
                :icon_name, :indexed_at)
        ON CONFLICT(path) DO UPDATE SET
            name          = excluded.name,
            extension     = excluded.extension,
            size          = excluded.size,
            mode          = excluded.mode,
            uid           = excluded.uid,
            gid           = excluded.gid,
            owner         = excluded.owner,
            group_name    = excluded.group_name,
            atime         = excluded.atime,
            mtime         = excluded.mtime,
            ctime         = excluded.ctime,
            btime         = excluded.btime,
            mime_type     = excluded.mime_type,
            mime_encoding = excluded.mime_encoding,
            magic         = excluded.magic,
            is_dir        = excluded.is_dir,
            is_symlink    = excluded.is_symlink,
            inode         = excluded.inode,
            hardlinks     = excluded.hardlinks,
            icon_name     = excluded.icon_name,
            indexed_at    = excluded.indexed_at
        RETURNING id
        """
        row = self._run(sql, file_data, fetchone=True)
        return row["id"] if row else None

    def remove_file(self, path: str):
        self._run("DELETE FROM files WHERE path = ?", (path,))

    def remove_children(self, parent_path: str):
        like = parent_path.rstrip("/") + "/%"
        self._run("DELETE FROM files WHERE path LIKE ?", (like,))

    def get_file(self, path: str) -> dict | None:
        row = self._run("SELECT * FROM files WHERE path = ?", (path,), fetchone=True)
        return dict(row) if row else None

    def get_directory_contents(self, dir_path: str, sort_by: str = "name",
                               order: str = "asc", mime_filter: str | None = None) -> list[dict]:
        path = dir_path.rstrip("/") + "/"
        like = path + "%"

        sql = "SELECT * FROM files WHERE path LIKE ? AND path NOT LIKE ?"
        params = [like, path + "%/%"]

        if mime_filter:
            sql += " AND mime_type LIKE ?"
            params.append(mime_filter + "%")

        sort_col = sort_by if sort_by in ("name", "mtime", "btime", "size", "extension", "mime_type") else "name"
        sort_dir = "ASC" if order.lower() != "desc" else "DESC"
        sql += f" ORDER BY is_dir DESC, {sort_col} {sort_dir}"

        rows = self._run(sql, params, fetchall=True)
        return [dict(r) for r in rows]

    def search_files(self, query: str, limit: int = 100) -> list[dict]:
        sql = """
        SELECT * FROM files
        WHERE name LIKE ? OR path LIKE ?
        ORDER BY is_dir DESC, mtime DESC
        LIMIT ?
        """
        like = f"%{query}%"
        rows = self._run(sql, (like, like, limit), fetchall=True)
        return [dict(r) for r in rows]

    def recent_files(self, limit: int = 50, dir_path: str | None = None) -> list[dict]:
        if dir_path:
            path = dir_path.rstrip("/") + "/"
            sql = """
            SELECT * FROM files
            WHERE (path LIKE ? OR path = ?) AND is_dir = 0
            ORDER BY mtime DESC LIMIT ?
            """
            rows = self._run(sql, (path + "%", dir_path, limit), fetchall=True)
        else:
            sql = """
            SELECT * FROM files WHERE is_dir = 0
            ORDER BY mtime DESC LIMIT ?
            """
            rows = self._run(sql, (limit,), fetchall=True)
        return [dict(r) for r in rows]

    def stats(self) -> dict:
        row = self._run("""
        SELECT
            COUNT(*) AS total_files,
            SUM(CASE WHEN is_dir = 1 THEN 1 ELSE 0 END) AS dirs,
            SUM(CASE WHEN is_dir = 0 THEN 1 ELSE 0 END) AS files,
            COUNT(DISTINCT mime_type) AS mime_types,
            SUM(size) AS total_size
        FROM files
        """, fetchone=True)
        return dict(row)

    def upsert_image_metadata(self, file_id: int, data: dict):
        sql = """
        INSERT INTO metadata_images (file_id, width, height, dpi_x, dpi_y,
                                     color_mode, camera_make, camera_model,
                                     date_taken, gps_lat, gps_lon, has_exif)
        VALUES (:file_id, :width, :height, :dpi_x, :dpi_y,
                :color_mode, :camera_make, :camera_model,
                :date_taken, :gps_lat, :gps_lon, :has_exif)
        ON CONFLICT(file_id) DO UPDATE SET
            width       = excluded.width,
            height      = excluded.height,
            dpi_x       = excluded.dpi_x,
            dpi_y       = excluded.dpi_y,
            color_mode  = excluded.color_mode,
            camera_make = excluded.camera_make,
            camera_model= excluded.camera_model,
            date_taken  = excluded.date_taken,
            gps_lat     = excluded.gps_lat,
            gps_lon     = excluded.gps_lon,
            has_exif    = excluded.has_exif
        """
        data["file_id"] = file_id
        self._run(sql, data)

    def upsert_media_metadata(self, file_id: int, data: dict):
        sql = """
        INSERT INTO metadata_media (file_id, duration, bitrate, sample_rate,
                                    channels, width, height, codec, has_thumbnail)
        VALUES (:file_id, :duration, :bitrate, :sample_rate,
                :channels, :width, :height, :codec, :has_thumbnail)
        ON CONFLICT(file_id) DO UPDATE SET
            duration      = excluded.duration,
            bitrate       = excluded.bitrate,
            sample_rate   = excluded.sample_rate,
            channels      = excluded.channels,
            width         = excluded.width,
            height        = excluded.height,
            codec         = excluded.codec,
            has_thumbnail = excluded.has_thumbnail
        """
        data["file_id"] = file_id
        self._run(sql, data)

    def upsert_document_metadata(self, file_id: int, data: dict):
        sql = """
        INSERT INTO metadata_documents (file_id, title, author, page_count,
                                        word_count, created_date, modified_date)
        VALUES (:file_id, :title, :author, :page_count,
                :word_count, :created_date, :modified_date)
        ON CONFLICT(file_id) DO UPDATE SET
            title         = excluded.title,
            author        = excluded.author,
            page_count    = excluded.page_count,
            word_count    = excluded.word_count,
            created_date  = excluded.created_date,
            modified_date = excluded.modified_date
        """
        data["file_id"] = file_id
        self._run(sql, data)

    def get_full_metadata(self, path: str) -> dict | None:
        file_row = self.get_file(path)
        if not file_row:
            return None

        fid = file_row["id"]
        mime = file_row.get("mime_type", "")
        result = dict(file_row)

        if mime.startswith("image/"):
            row = self._run("SELECT * FROM metadata_images WHERE file_id = ?", (fid,), fetchone=True)
            if row:
                result["image_metadata"] = dict(row)

        if mime.startswith(("audio/", "video/")):
            row = self._run("SELECT * FROM metadata_media WHERE file_id = ?", (fid,), fetchone=True)
            if row:
                result["media_metadata"] = dict(row)

        if mime.startswith("application/pdf") or "document" in mime:
            row = self._run("SELECT * FROM metadata_documents WHERE file_id = ?", (fid,), fetchone=True)
            if row:
                result["doc_metadata"] = dict(row)

        return result

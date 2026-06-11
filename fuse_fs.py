import os
import time
import stat
import json
from datetime import datetime

from fuse import FUSE, FuseOSError, Operations, LoggingMixIn

from .database import Database


def _stat(is_dir: bool = False, mtime: float | None = None) -> dict:
    now = mtime or time.time()
    return {
        "st_mode": (stat.S_IFDIR | 0o555) if is_dir else (stat.S_IFREG | 0o444),
        "st_nlink": 2 if is_dir else 1,
        "st_size": 4096 if is_dir else 0,
        "st_uid": os.getuid(),
        "st_gid": os.getgid(),
        "st_atime": now,
        "st_mtime": now,
        "st_ctime": now,
    }


def _entry_stat(e: dict) -> dict:
    is_dir = bool(e.get("is_dir", False))
    mtime = e.get("mtime") or time.time()
    size = e.get("size", 4096 if is_dir else 0) or 0
    now = time.time()
    return {
        "st_mode": (stat.S_IFDIR | 0o555) if is_dir else (stat.S_IFREG | 0o444),
        "st_nlink": 2 if is_dir else 1,
        "st_size": size,
        "st_uid": os.getuid(),
        "st_gid": os.getgid(),
        "st_atime": mtime,
        "st_mtime": mtime,
        "st_ctime": mtime,
    }


def _top_entries() -> list[tuple[str, dict, int]]:
    return [
        ("all",    _stat(True), 0),
        ("type",   _stat(True), 0),
        ("date",   _stat(True), 0),
        ("recent", _stat(True), 0),
        ("search", _stat(True), 0),
    ]


class FileIndexFS(LoggingMixIn, Operations):
    def __init__(self, db: Database, mount_root: str):
        self._db = db
        self._mount_root = os.path.abspath(mount_root)
        self._now = time.time()

    def _rel(self, path: str) -> str:
        p = os.path.normpath(path)
        if p.startswith(self._mount_root):
            r = p[len(self._mount_root):].strip("/")
            return r
        return p.strip("/")

    def _entries_for(self, rel: str) -> list[tuple[str, dict, int]]:
        parts = [p for p in rel.split("/") if p]
        if not parts:
            return _top_entries()

        top = parts[0]

        if top == "all":
            return self._entries_all(parts[1:])
        elif top == "type":
            return self._entries_type(parts[1:])
        elif top == "date":
            return self._entries_date(parts[1:])
        elif top == "recent":
            return self._entries_recent(parts[1:])
        elif top == "search":
            return self._entries_search(parts[1:])
        return []

    def _entries_all(self, parts: list[str]) -> list[tuple[str, dict, int]]:
        if not parts:
            return _top_entries()

        dir_path = "/" + "/".join(parts)
        if not os.path.isdir(dir_path):
            return []
        try:
            names = os.listdir(dir_path)
        except PermissionError:
            return []

        result = []
        for name in sorted(names):
            fp = os.path.join(dir_path, name)
            try:
                is_dir = os.path.isdir(fp)
                st = os.lstat(fp)
                result.append((name, _stat(is_dir, st.st_mtime), 0))
            except OSError:
                result.append((name, _stat(), 0))
        return result

    def _entries_type(self, parts: list[str]) -> list[tuple[str, dict, int]]:
        categories = {
            "image": "image/", "audio": "audio/",
            "video": "video/", "document": "text/",
            "pdf": "application/pdf", "archive": "application/",
            "executable": "application/x-executable",
        }
        if not parts:
            return [(k, _stat(True), 0) for k in sorted(categories)]

        mime_prefix = categories.get(parts[0])
        if not mime_prefix:
            return []

        results = self._db.conn.execute(
            "SELECT name, size, mtime, is_dir FROM files WHERE mime_type LIKE ? AND is_dir = 0 LIMIT 500",
            (mime_prefix + "%",)
        ).fetchall()

        return [(r["name"], _stat(False, r["mtime"] or time.time()), 0) for r in results]

    def _entries_date(self, parts: list[str]) -> list[tuple[str, dict, int]]:
        now = datetime.now()
        if not parts:
            years = [str(y) for y in range(now.year, now.year - 5, -1)]
            return [(y, _stat(True), 0) for y in years]

        if len(parts) == 1:
            try:
                year = int(parts[0])
            except ValueError:
                return []
            months = [f"{m:02d}" for m in range(1, 13)]
            return [(m, _stat(True), 0) for m in months]

        if len(parts) >= 2:
            try:
                y, m = int(parts[0]), int(parts[1])
            except ValueError:
                return []
            start = datetime(y, m, 1).timestamp()
            end = datetime(y + 1, 1, 1).timestamp() if m == 12 else datetime(y, m + 1, 1).timestamp()
            rows = self._engine.recent(limit=1000).get("items", [])
            matched = [r for r in rows if r.get("mtime") and start <= r["mtime"] < end]
            return [(r["name"], _entry_stat(r), 0) for r in matched]

        return []

    def _entries_recent(self, parts: list[str]) -> list[tuple[str, dict, int]]:
        if parts:
            return []
        results = self._db.conn.execute(
            "SELECT name, size, mtime, is_dir FROM files WHERE is_dir = 0 ORDER BY mtime DESC LIMIT 200"
        ).fetchall()
        return [(r["name"], _stat(False, r["mtime"] or time.time()), 0) for r in results]

    def _entries_search(self, parts: list[str]) -> list[tuple[str, dict, int]]:
        if not parts:
            return [("enter_query_here", _stat(False), 0)]
        query = f"%{parts[0]}%"
        results = self._db.conn.execute(
            "SELECT name, size, mtime, is_dir FROM files WHERE name LIKE ? AND is_dir = 0 LIMIT 200",
            (query,)
        ).fetchall()
        return [(r["name"], _stat(False, r["mtime"] or time.time()), 0) for r in results]

    def readdir(self, path: str, fh):
        rel = self._rel(path)
        entries = self._entries_for(rel)
        yield ".", _stat(True), 0
        yield "..", _stat(True), 0
        yield from entries

    def getxattr(self, path, name, position=0):
        raise FuseOSError(95)

    def listxattr(self, path):
        return []

    def readlink(self, path):
        raise FuseOSError(22)

    def getattr(self, path: str, fh=None):
        rel = self._rel(path)
        if not rel:
            return _stat(True, self._now)

        parts = [p for p in rel.split("/") if p]

        if parts[0] in ("search", "recent") and len(parts) >= 2:
            return _stat(True)

        if parts[0] == "all" and len(parts) >= 2:
            real_path = "/" + "/".join(parts[1:])
            try:
                st = os.lstat(real_path)
                return _stat(os.path.isdir(real_path), st.st_mtime)
            except OSError:
                raise FuseOSError(2)

        entries = self._entries_for(os.path.dirname(rel))
        name = os.path.basename(rel)

        for ename, est, _ in entries:
            if ename == name:
                return est

        raise FuseOSError(2)

    def read(self, path: str, size: int, offset: int, fh):
        rel = self._rel(path)
        parts = [p for p in rel.split("/") if p]

        if len(parts) >= 2 and parts[0] == "all":
            real_path = "/" + "/".join(parts[1:])
            if os.path.isfile(real_path):
                with open(real_path, "rb") as f:
                    f.seek(offset)
                    return f.read(size)

        if len(parts) >= 2 and parts[0] in ("search", "recent") and len(parts) >= 2:
            if parts[0] == "search":
                query = f"%{parts[1]}%"
                results = self._db.conn.execute(
                    "SELECT * FROM files WHERE name LIKE ? AND is_dir = 0 LIMIT 200",
                    (query,)
                ).fetchall()
            else:
                results = self._db.conn.execute(
                    "SELECT * FROM files WHERE is_dir = 0 ORDER BY mtime DESC LIMIT 200"
                ).fetchall()
            data = json.dumps([dict(r) for r in results], indent=2, default=str).encode("utf-8")
            return data[offset:offset + size]

        raise FuseOSError(22)

    def open(self, path: str, flags):
        rel = self._rel(path)
        parts = [p for p in rel.split("/") if p]
        if len(parts) >= 2 and parts[0] == "all":
            real_path = "/" + "/".join(parts[1:])
            if os.path.isfile(real_path):
                return 0
        if parts and parts[0] in ("search", "recent") and len(parts) >= 2:
            return 0
        raise FuseOSError(2)

    def access(self, path, mode):
        return 0

    def statfs(self, path):
        return {
            "f_bsize": 4096,
            "f_frsize": 4096,
            "f_blocks": 1000000,
            "f_bfree": 500000,
            "f_bavail": 500000,
            "f_files": 100000,
            "f_ffree": 50000,
        }

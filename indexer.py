import os
import time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

from .database import Database
from .extractor import extract_all
from .icon_map import mime_to_icon


EXCLUDE_DIRS = {
    "/proc", "/sys", "/dev", "/run", "/tmp", "/lost+found",
    "/var/cache", "/var/log", "/var/tmp",
    ".cache", ".thumbnails", ".Trash", "recycle.bin",
    ".git", "__pycache__", "node_modules", ".npm",
    ".mypy_cache", ".pytest_cache", ".tox", ".venv",
    "venv", ".virtualenv", ".eggs", "egg-info",
    ".snapshots", ".btrfs",
}

EXCLUDE_PATTERNS = {
    ".tmp", ".temp", ".swp", ".swo", ".~", ".bak",
    ".log", ".core", ".dmp",
}


def _should_exclude(path: str, name: str) -> bool:
    if name.startswith("."):
        return True
    if any(p in path for p in EXCLUDE_DIRS):
        return True
    ext = os.path.splitext(name)[1].lower()
    if ext in EXCLUDE_PATTERNS:
        return True
    return False


def _index_file(path: str, db: Database) -> None:
    try:
        info = extract_all(path)
        if "icon_name" not in info or not info["icon_name"]:
            info["icon_name"] = mime_to_icon(info.get("mime_type", ""), info.get("is_dir", False))
        file_id = db.upsert_file(info)

        extra = info.pop("_image_metadata", None) or info.pop("_media_metadata", None) or info.pop("_doc_metadata", None)
        if extra and file_id:
            mime = info.get("mime_type", "")
            if mime.startswith("image/"):
                db.upsert_image_metadata(file_id, extra)
            elif mime.startswith(("audio/", "video/")):
                db.upsert_media_metadata(file_id, extra)
            elif "pdf" in mime or "document" in mime:
                db.upsert_document_metadata(file_id, extra)

    except Exception as e:
        print(f"[ERROR] {path}: {e}")


class Indexer:
    def __init__(self, db: Database, workers: int = 4):
        self.db = db
        self.workers = workers

    def index_path(self, path: str, recursive: bool = True) -> dict:
        path = os.path.abspath(path)
        if not os.path.exists(path):
            return {"error": f"Path does not exist: {path}"}

        stats = {"scanned": 0, "indexed": 0, "errors": 0, "skipped": 0}
        files_to_index: list[str] = []

        if os.path.isfile(path):
            files_to_index.append(path)
        else:
            if recursive:
                for root, dirs, names in os.walk(path):
                    dirs[:] = [d for d in dirs if not _should_exclude(os.path.join(root, d), d)]
                    for name in names:
                        fp = os.path.join(root, name)
                        if _should_exclude(fp, name):
                            stats["skipped"] += 1
                            continue
                        files_to_index.append(fp)
                        stats["scanned"] += 1
            else:
                try:
                    for entry in os.scandir(path):
                        if _should_exclude(entry.path, entry.name):
                            stats["skipped"] += 1
                            continue
                        files_to_index.append(entry.path)
                        stats["scanned"] += 1
                except PermissionError:
                    stats["errors"] += 1

        total = len(files_to_index)
        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            fut_to_path = {pool.submit(_index_file, fp, self.db): fp for fp in files_to_index}
            for i, fut in enumerate(as_completed(fut_to_path), 1):
                fp = fut_to_path[fut]
                try:
                    fut.result()
                    stats["indexed"] += 1
                except Exception:
                    stats["errors"] += 1

                if i % 1000 == 0:
                    print(f"[PROGRESS] {i}/{total} files indexed ({path})")

        stats["total"] = total
        return stats

    def update_path(self, path: str) -> dict:
        return self.index_path(path, recursive=True)

    def remove_path(self, path: str):
        path = os.path.abspath(path)
        self.db.remove_file(path)
        self.db.remove_children(path)

    def reindex_path(self, path: str) -> dict:
        self.remove_path(path)
        return self.index_path(path)

    def scan_changes(self, path: str) -> list[dict]:
        path = os.path.abspath(path)
        changes = []
        known_paths: set[str] = set()

        rows = self.db.get_directory_contents(path)
        for row in rows:
            known_paths.add(row["path"])

        current_paths: set[str] = set()
        if os.path.isdir(path):
            try:
                for entry in os.scandir(path):
                    current_paths.add(entry.path)
            except PermissionError:
                pass

        for fp in current_paths - known_paths:
            changes.append({"type": "added", "path": fp})

        for fp in known_paths - current_paths:
            changes.append({"type": "removed", "path": fp})

        for fp in current_paths & known_paths:
            try:
                current_mtime = os.path.getmtime(fp)
                db_entry = self.db.get_file(fp)
                if db_entry and abs(current_mtime - (db_entry.get("mtime") or 0)) > 0.01:
                    changes.append({"type": "modified", "path": fp})
            except Exception:
                pass

        return changes

    def stats(self) -> dict:
        return self.db.stats()

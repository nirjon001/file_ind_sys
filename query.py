from .database import Database
from .icon_map import mime_to_icon, get_mime_category


class QueryEngine:
    def __init__(self, db: Database):
        self.db = db

    def list_directory(self, dir_path: str, sort_by: str = "name",
                       order: str = "asc", mime_filter: str | None = None) -> dict:
        if not dir_path:
            dir_path = "/"

        rows = self.db.get_directory_contents(dir_path, sort_by, order, mime_filter)
        items = [_enrich(r) for r in rows]

        folders = [i for i in items if i["is_dir"]]
        files = [i for i in items if not i["is_dir"]]

        return {
            "path": dir_path,
            "total": len(items),
            "folders": len(folders),
            "files": len(files),
            "items": folders + files,
        }

    def search(self, query: str, limit: int = 100) -> dict:
        rows = self.db.search_files(query, limit)
        items = [_enrich(r) for r in rows]
        return {
            "query": query,
            "total": len(items),
            "items": items,
        }

    def recent(self, limit: int = 50, dir_path: str | None = None) -> dict:
        rows = self.db.recent_files(limit, dir_path)
        items = [_enrich(r) for r in rows]
        return {
            "total": len(items),
            "items": items,
        }

    def file_details(self, path: str) -> dict | None:
        row = self.db.get_full_metadata(path)
        if not row:
            return None
        return _enrich(row)

    def stats(self) -> dict:
        return self.db.stats()


def _enrich(row: dict) -> dict:
    if "is_dir" in row and "icon_name" not in row:
        row["icon_name"] = mime_to_icon(
            row.get("mime_type", ""),
            bool(row.get("is_dir", 0))
        )

    if "mime_type" in row:
        row["category"] = get_mime_category(row["mime_type"])
        row["icon_name"] = mime_to_icon(
            row["mime_type"],
            bool(row.get("is_dir", 0))
        )

    for time_field in ("atime", "mtime", "ctime", "btime", "indexed_at"):
        if time_field in row and row[time_field] is not None:
            row[f"{time_field}_formatted"] = _format_time(row[time_field])

    if "size" in row and row["size"] is not None:
        row["size_formatted"] = _format_size(row["size"])

    return row


def _format_time(ts: float) -> str:
    import datetime
    dt = datetime.datetime.fromtimestamp(ts)
    now = datetime.datetime.now()
    if dt.date() == now.date():
        return f"Today {dt.strftime('%I:%M %p').lstrip('0').lower()}"
    yesterday = now - datetime.timedelta(days=1)
    if dt.date() == yesterday.date():
        return f"Yesterday {dt.strftime('%I:%M %p').lstrip('0').lower()}"
    if dt.year == now.year:
        return dt.strftime("%b %d, %I:%M %p").lstrip("0").replace(" 0", " ")
    return dt.strftime("%b %d %Y, %I:%M %p").lstrip("0").replace(" 0", " ")


def _format_size(size: int) -> str:
    if size < 1024:
        return f"{size} B"
    elif size < 1024 ** 2:
        return f"{size / 1024:.1f} KB"
    elif size < 1024 ** 3:
        return f"{size / 1024 ** 2:.1f} MB"
    else:
        return f"{size / 1024 ** 3:.2f} GB"

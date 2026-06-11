import argparse
import json
import sys
import os
from pathlib import Path
from datetime import datetime

from .database import Database
from .indexer import Indexer
from .query import QueryEngine
from .watcher import FileWatcher
from .dbus_service import DBusService, DBUS_NAME
from .fuse_fs import FileIndexFS


def _print_json(data):
    print(json.dumps(data, indent=2, default=str))


def _print_table(items, fields: list[str] | None = None):
    if not items:
        print("(no results)")
        return

    if fields is None:
        keys = list(items[0].keys())
        fields = [k for k in keys if not k.endswith("_formatted") and k not in (
            "mode", "uid", "gid", "inode", "hardlinks", "indexed_at",
            "mime_encoding", "magic"
        )]

    rows = []
    for item in items:
        row = []
        for f in fields:
            val = item.get(f"{f}_formatted") or item.get(f, "")
            row.append(str(val)[:50])
        rows.append(row)

    col_widths = []
    for i, f in enumerate(fields):
        header = f.replace("_", " ").title()
        max_w = len(header)
        for r in rows:
            max_w = max(max_w, len(r[i]))
        col_widths.append(min(max_w + 2, 52))
        fields[i] = header

    sep = "  ".join("─" * w for w in col_widths)
    header_line = "  ".join(f"{h:<{w}}" for h, w in zip(fields, col_widths))
    print(header_line)
    print(sep)
    for r in rows:
        line = "  ".join(f"{r[i]:<{col_widths[i]}}" for i in range(len(fields)))
        print(line)


def cli_scan(args):
    db = Database()
    indexer = Indexer(db, workers=args.workers)
    target = args.path or os.getcwd()

    print(f"Scanning: {target}")
    start = datetime.now()
    stats = indexer.index_path(target, recursive=args.recursive)
    elapsed = (datetime.now() - start).total_seconds()

    print(f"\nDone in {elapsed:.1f}s")
    print(f"  Scanned: {stats['scanned']}")
    print(f"  Indexed: {stats['indexed']}")
    print(f"  Skipped: {stats['skipped']}")
    print(f"  Errors:  {stats['errors']}")

    if args.json:
        _print_json(stats)

    db.close()


def cli_ls(args):
    db = Database()
    qe = QueryEngine(db)
    target = args.path or os.getcwd()

    result = qe.list_directory(
        dir_path=target,
        sort_by=args.sort,
        order=args.order,
        mime_filter=args.mime,
    )

    if args.json:
        _print_json(result)
    else:
        fields = ["name", "extension", "size_formatted", "mtime_formatted",
                   "mime_type", "category", "icon_name"]
        _print_table(result["items"], fields)

    db.close()


def cli_search(args):
    db = Database()
    qe = QueryEngine(db)
    result = qe.search(args.query, limit=args.limit)

    if args.json:
        _print_json(result)
    else:
        print(f"Found {result['total']} results for '{args.query}':\n")
        fields = ["name", "path", "size_formatted", "mtime_formatted", "category"]
        _print_table(result["items"], fields)

    db.close()


def cli_recent(args):
    db = Database()
    qe = QueryEngine(db)
    result = qe.recent(limit=args.limit, dir_path=args.path)

    if args.json:
        _print_json(result)
    else:
        print(f"Recent {result['total']} files:\n")
        fields = ["name", "path", "size_formatted", "mtime_formatted", "category"]
        _print_table(result["items"], fields)

    db.close()


def cli_info(args):
    db = Database()
    qe = QueryEngine(db)
    target = args.path or os.getcwd()

    info = qe.file_details(target)
    if info:
        if args.json:
            _print_json(info)
        else:
            print(f"File: {info.get('name', 'unknown')}")
            for k, v in info.items():
                if not k.endswith("_formatted") and v is not None:
                    display = str(v)[:80]
                    print(f"  {k.replace('_', ' ').title()}: {display}")
    else:
        print("Not indexed yet. Run 'file-index scan <path>' first.")

    db.close()


def cli_stats(args):
    db = Database()
    stats = db.stats()

    if args.json:
        _print_json(stats)
    else:
        print("Index Statistics:")
        print(f"  Total Entries:  {stats.get('total_files', 0)}")
        print(f"  Directories:    {stats.get('dirs', 0)}")
        print(f"  Files:          {stats.get('files', 0)}")
        print(f"  MIME Types:     {stats.get('mime_types', 0)}")
        total_size = stats.get("total_size", 0) or 0
        if total_size > 1024 ** 3:
            print(f"  Total Size:     {total_size / 1024 ** 3:.2f} GB")
        elif total_size > 1024 ** 2:
            print(f"  Total Size:     {total_size / 1024 ** 2:.2f} MB")
        else:
            print(f"  Total Size:     {total_size / 1024 ** 2:.2f} MB")

    db.close()


def cli_watch(args):
    db = Database()
    targets = args.path or [os.getcwd()]

    def on_change(change_type, path):
        ts = datetime.now().strftime("%H:%M:%S")
        print(f"[{ts}] {change_type}: {path}")

    watcher = FileWatcher(on_change=on_change, db=db)
    for t in targets:
        watcher.add_watch(t)

    print(f"Watching {len(targets)} directories...")
    print("Press Ctrl+C to stop")
    watcher.start()

    try:
        import time
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nStopping...")
    finally:
        watcher.stop()
        db.close()


def cli_daemon(args):
    from .daemon import FileIndexDaemon

    daemon = FileIndexDaemon(
        paths=args.path or [os.path.expanduser("~")],
        enable_dbus=not args.no_dbus,
        enable_fuse=args.fuse,
        mount_point=args.mount_point,
        workers=args.workers,
    )
    daemon.run()


def cli_dbus(args):
    db = Database()
    svc = DBusService(db)
    print(f"[DBUS] Starting D-Bus service '{DBUS_NAME}'...")
    print("  File managers can query at org.file_index")
    if args.detach:
        svc.start_async()
        print("  Service running in background. Press Ctrl+C to stop.")
        try:
            import time
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            svc.stop()
    else:
        svc.run_forever()


def cli_fuse(args):
    db = Database()
    mount_point = os.path.abspath(args.mount_point)
    os.makedirs(mount_point, exist_ok=True)

    from fuse import FUSE

    fs = FileIndexFS(db, mount_root=mount_point)
    print(f"[FUSE] Mounting index at {mount_point}")
    print(f"  Browse: cd {mount_point}")
    print(f"  Structure: all/  type/  date/  recent/  search/")
    print("  Press Ctrl+C to unmount")

    FUSE(fs, mount_point, foreground=True, ro=True, allow_other=False)


def cli_install_service(args):
    from .service import install_all
    paths = args.path or [os.path.expanduser("~")]
    install_all(paths=paths, mount_point=args.mount_point)


def cli_remove_service(args):
    from .service import remove_all
    remove_all()


def cli_gui(args):
    from .gui import main as gui_main
    sys.exit(gui_main())


def main():
    parser = argparse.ArgumentParser(
        prog="file-index",
        description="File indexing system for Linux — rich metadata, icons, search, FUSE, D-Bus"
    )
    parser.add_argument("--json", action="store_true", help="Output in JSON format")

    sub = parser.add_subparsers(dest="command", required=True)

    p_scan = sub.add_parser("scan", help="Scan and index files")
    p_scan.add_argument("path", nargs="?", help="Directory to scan (default: cwd)")
    p_scan.add_argument("--workers", type=int, default=4, help="Thread count")
    p_scan.add_argument("--no-recursive", dest="recursive", action="store_false", default=True)

    p_ls = sub.add_parser("ls", help="List directory contents from index")
    p_ls.add_argument("path", nargs="?", help="Directory path")
    p_ls.add_argument("--sort", default="name", choices=["name", "mtime", "btime", "size", "extension"])
    p_ls.add_argument("--order", default="asc", choices=["asc", "desc"])
    p_ls.add_argument("--mime", help="Filter by MIME type (e.g. 'image/')")

    p_search = sub.add_parser("search", help="Search indexed files")
    p_search.add_argument("query", help="Search term")
    p_search.add_argument("--limit", type=int, default=100)

    p_recent = sub.add_parser("recent", help="List recently modified files")
    p_recent.add_argument("--limit", type=int, default=50)
    p_recent.add_argument("--path", help="Restrict to directory")

    p_info = sub.add_parser("info", help="Show full metadata for a file")
    p_info.add_argument("path", nargs="?", help="File path")

    p_stats = sub.add_parser("stats", help="Show index statistics")

    p_watch = sub.add_parser("watch", help="Watch directory for changes")
    p_watch.add_argument("path", nargs="*", help="Directories to watch")

    p_daemon = sub.add_parser("daemon", help="Run full daemon (scan + watch + dbus [+ fuse])")
    p_daemon.add_argument("path", nargs="*", help="Directories to index (default: $HOME)")
    p_daemon.add_argument("--workers", type=int, default=4, help="Thread count")
    p_daemon.add_argument("--no-dbus", action="store_true", help="Disable D-Bus service")
    p_daemon.add_argument("--fuse", action="store_true", help="Enable FUSE mount")
    p_daemon.add_argument("--mount-point", default=os.path.expanduser("~/file-index"),
                          help="FUSE mount point (default: ~/file-index)")

    p_dbus = sub.add_parser("dbus", help="Start D-Bus service for file manager queries")
    p_dbus.add_argument("--detach", action="store_true", help="Run in background")

    p_fuse = sub.add_parser("fuse", help="Mount index as FUSE filesystem")
    p_fuse.add_argument("--mount-point", default=os.path.expanduser("~/file-index"),
                        help="Mount point (default: ~/file-index)")

    p_install = sub.add_parser("install-service", help="Install systemd user service")
    p_install.add_argument("path", nargs="*", help="Directories to index (default: $HOME)")
    p_install.add_argument("--mount-point", default=os.path.expanduser("~/file-index"),
                           help="FUSE mount point")

    p_remove = sub.add_parser("remove-service", help="Remove systemd user service")

    p_gui = sub.add_parser("gui", help="Launch the file manager GUI")

    args = parser.parse_args()

    if args.command == "scan":
        cli_scan(args)
    elif args.command == "ls":
        cli_ls(args)
    elif args.command == "search":
        cli_search(args)
    elif args.command == "recent":
        cli_recent(args)
    elif args.command == "info":
        cli_info(args)
    elif args.command == "stats":
        cli_stats(args)
    elif args.command == "watch":
        cli_watch(args)
    elif args.command == "daemon":
        cli_daemon(args)
    elif args.command == "dbus":
        cli_dbus(args)
    elif args.command == "fuse":
        cli_fuse(args)
    elif args.command == "install-service":
        cli_install_service(args)
    elif args.command == "remove-service":
        cli_remove_service(args)
    elif args.command == "gui":
        cli_gui(args)


if __name__ == "__main__":
    main()

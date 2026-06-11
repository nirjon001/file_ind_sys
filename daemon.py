import os
import sys
import time
import signal
import argparse
from pathlib import Path

from .database import Database
from .indexer import Indexer
from .watcher import FileWatcher
from .dbus_service import DBusService
from .fuse_fs import FileIndexFS
from .service import install_all, remove_all
from . import __version__


class FileIndexDaemon:
    def __init__(self, paths: list[str], enable_dbus: bool = True,
                 enable_fuse: bool = False, mount_point: str | None = None,
                 workers: int = 4):
        self.paths = [os.path.abspath(p) for p in paths]
        self.enable_dbus = enable_dbus
        self.enable_fuse = enable_fuse
        self.mount_point = mount_point or os.path.expanduser("~/file-index")
        self.workers = workers
        self._running = True

        self.db = Database()
        self.indexer = Indexer(self.db, workers=workers)
        self.watcher = FileWatcher(db=self.db)
        self.dbus_service = DBusService(self.db) if enable_dbus else None
        self.fuse = None

    def initial_scan(self):
        for path in self.paths:
            print(f"[DAEMON] Initial scan: {path}")
            stats = self.indexer.index_path(path, recursive=True)
            print(f"         Indexed: {stats['indexed']}, Errors: {stats['errors']}")

    def start_watcher(self):
        for path in self.paths:
            self.watcher.add_watch(path)
        self.watcher.start()
        print(f"[DAEMON] Watching {len(self.paths)} directories")

    def start_dbus(self):
        if self.dbus_service:
            self.dbus_service.start_async()
            print("[DAEMON] D-Bus service running")
        else:
            print("[DAEMON] D-Bus service disabled")

    def start_fuse(self):
        if not self.enable_fuse:
            print("[DAEMON] FUSE mount disabled")
            return

        try:
            mount_point = os.path.abspath(self.mount_point)
            os.makedirs(mount_point, exist_ok=True)

            from fuse import FUSE

            fs = FileIndexFS(self.db, mount_root=mount_point)
            fuse_thread = FUSE(
                fs,
                mount_point,
                foreground=False,
                allow_other=False,
                ro=True,
            )
            self.fuse = fuse_thread
            print(f"[DAEMON] FUSE mounted at {mount_point}")
            print(f"         Browse: cd {mount_point}")
            print(f"         Structure: all/, type/, date/, recent/, search/")
        except Exception as e:
            print(f"[DAEMON] FUSE mount failed: {e}")
            print("         Install fuse: sudo apt install fuse3")
            print("         And ensure /dev/fuse exists")

    def stop(self):
        self._running = False
        self.watcher.stop()
        if self.fuse:
            import subprocess
            subprocess.run(["fusermount", "-u", self.mount_point], check=False)
        if self.dbus_service:
            self.dbus_service.stop()
        self.db.close()
        print("[DAEMON] Shutdown complete")

    def run(self):
        print(f"File Index Daemon v{__version__}")
        print(f"  Paths: {self.paths}")
        print(f"  DBus: {'enabled' if self.enable_dbus else 'disabled'}")
        print(f"  FUSE: {self.mount_point if self.enable_fuse else 'disabled'}")

        self.initial_scan()
        self.start_watcher()
        self.start_dbus()
        self.start_fuse()

        def handle_signal(sig, frame):
            print(f"\n[DAEMON] Signal {sig}, shutting down...")
            self.stop()
            sys.exit(0)

        signal.signal(signal.SIGINT, handle_signal)
        signal.signal(signal.SIGTERM, handle_signal)

        print("[DAEMON] Running. Press Ctrl+C to stop.")
        while self._running:
            time.sleep(1)


def main():
    parser = argparse.ArgumentParser(description="File Index Daemon")
    parser.add_argument("--paths", nargs="*", default=[os.path.expanduser("~")],
                        help="Directories to index (default: $HOME)")
    parser.add_argument("--no-dbus", action="store_true", help="Disable D-Bus service")
    parser.add_argument("--fuse", action="store_true", help="Enable FUSE mount")
    parser.add_argument("--mount-point", default=os.path.expanduser("~/file-index"),
                        help="FUSE mount point")
    parser.add_argument("--workers", type=int, default=4, help="Scan thread count")
    parser.add_argument("--install-service", action="store_true",
                        help="Install systemd user service")
    parser.add_argument("--uninstall-service", action="store_true",
                        help="Remove systemd user service")

    args = parser.parse_args()

    if args.install_service:
        install_all(paths=args.paths, mount_point=args.mount_point)
        return

    if args.uninstall_service:
        remove_all()
        return

    daemon = FileIndexDaemon(
        paths=args.paths,
        enable_dbus=not args.no_dbus,
        enable_fuse=args.fuse,
        mount_point=args.mount_point,
        workers=args.workers,
    )
    daemon.run()


if __name__ == "__main__":
    main()

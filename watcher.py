import os
import time
import threading
from pathlib import Path

try:
    import inotify.adapters
    import inotify.constants
    HAS_INOTIFY = True
except ImportError:
    HAS_INOTIFY = False


_INOTIFY_MASK = (
    inotify.constants.IN_CREATE |
    inotify.constants.IN_DELETE |
    inotify.constants.IN_MODIFY |
    inotify.constants.IN_MOVED_FROM |
    inotify.constants.IN_MOVED_TO |
    inotify.constants.IN_CLOSE_WRITE |
    inotify.constants.IN_ATTRIB
) if HAS_INOTIFY else 0


class FileWatcher:
    def __init__(self, on_change=None, db=None):
        self._on_change = on_change
        self._db = db
        self._thread = None
        self._running = False
        self._watched_dirs: set[str] = set()

    def add_watch(self, directory: str):
        self._watched_dirs.add(os.path.abspath(directory))

    def remove_watch(self, directory: str):
        self._watched_dirs.discard(os.path.abspath(directory))

    def start(self):
        if not HAS_INOTIFY:
            print("[WARN] pyinotify not installed, using fallback polling watcher")
            self._start_fallback()
            return

        self._running = True
        self._thread = threading.Thread(target=self._inotify_loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False

    def _inotify_loop(self):
        if not self._watched_dirs:
            return

        i = inotify.adapters.Inotify()

        for d in self._watched_dirs:
            if os.path.isdir(d):
                try:
                    i.add_watch(d, _INOTIFY_MASK)
                    print(f"[WATCH] {d}")
                except Exception as e:
                    print(f"[WATCH] Failed to watch {d}: {e}")

        debounce: dict[str, float] = {}

        try:
            for event in i.event_gen(yield_nones=False, timeout_s=1):
                if not self._running:
                    break
                if event is None:
                    continue

                header, type_names, watch_path, filename = event
                if not filename:
                    continue

                full_path = os.path.join(watch_path, filename)
                now = time.time()

                if full_path in debounce and (now - debounce[full_path]) < 0.5:
                    continue
                debounce[full_path] = now

                event_types = set(type_names)

                if event_types & {"IN_DELETE", "IN_MOVED_FROM"}:
                    self._handle_deleted(full_path)
                elif event_types & {"IN_CREATE", "IN_MOVED_TO"}:
                    self._handle_created(full_path)
                elif event_types & {"IN_MODIFY", "IN_CLOSE_WRITE"}:
                    self._handle_modified(full_path)
                elif event_types & {"IN_ATTRIB"}:
                    self._handle_modified(full_path)

        except Exception as e:
            print(f"[WATCH] Error: {e}")
        finally:
            try:
                i.remove_watch(i._watch_manager._wd_to_path.keys())
            except Exception:
                pass

    def _handle_created(self, path: str):
        if self._db and os.path.exists(path):
            try:
                from .extractor import extract_all
                from .icon_map import mime_to_icon
                info = extract_all(path)
                if "icon_name" not in info or not info["icon_name"]:
                    info["icon_name"] = mime_to_icon(info.get("mime_type", ""), info.get("is_dir", False))
                file_id = self._db.upsert_file(info)

                extra = info.pop("_image_metadata", None) or info.pop("_media_metadata", None) or info.pop("_doc_metadata", None)
                if extra and file_id:
                    mime = info.get("mime_type", "")
                    if mime.startswith("image/"):
                        self._db.upsert_image_metadata(file_id, extra)
                    elif mime.startswith(("audio/", "video/")):
                        self._db.upsert_media_metadata(file_id, extra)
                    elif "pdf" in mime or "document" in mime:
                        self._db.upsert_document_metadata(file_id, extra)

                if self._on_change:
                    self._on_change("created", path)
            except Exception as e:
                print(f"[WATCH] Error indexing {path}: {e}")

    def _handle_modified(self, path: str):
        self._handle_created(path)

    def _handle_deleted(self, path: str):
        if self._db:
            self._db.remove_file(path)
            self._db.remove_children(path)
            if self._on_change:
                self._on_change("deleted", path)

    def _start_fallback(self):
        self._running = True

        def poll():
            last_state: dict[str, float] = {}
            for d in self._watched_dirs:
                if os.path.isdir(d):
                    for root, dirs, files in os.walk(d):
                        for name in dirs + files:
                            fp = os.path.join(root, name)
                            try:
                                last_state[fp] = os.path.getmtime(fp)
                            except Exception:
                                pass

            while self._running:
                time.sleep(2)
                for d in self._watched_dirs:
                    if not os.path.isdir(d):
                        continue
                    current: dict[str, float] = {}
                    try:
                        for root, dirs, files in os.walk(d):
                            for name in dirs + files:
                                fp = os.path.join(root, name)
                                try:
                                    current[fp] = os.path.getmtime(fp)
                                except Exception:
                                    current[fp] = -1
                    except Exception:
                        continue

                    for fp in current:
                        if fp not in last_state:
                            self._handle_created(fp)
                        elif current[fp] != last_state[fp]:
                            self._handle_modified(fp)

                    for fp in last_state:
                        if fp not in current:
                            self._handle_deleted(fp)

                    last_state = current

        self._thread = threading.Thread(target=poll, daemon=True)
        self._thread.start()

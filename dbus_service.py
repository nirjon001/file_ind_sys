import json
import os
from threading import Thread

from dasbus.connection import SessionMessageBus
from dasbus.server.interface import dbus_interface
from dasbus.typing import Str, Int, List, Bool, ObjPath, Variant

from .database import Database
from .indexer import Indexer
from .query import QueryEngine

DBUS_NAME = "org.file_index"
DBUS_PATH = "/org/file_index"
DBUS_IFACE = "org.file_index"


@dbus_interface(DBUS_IFACE)
class FileIndexInterface:
    def __init__(self, db: Database):
        self._db = db
        self._engine = QueryEngine(db)
        self._indexer = Indexer(db)

    def ListDirectory(self, path: Str, sort_by: Str = "name",
                      order: Str = "asc", mime_filter: Str = "") -> Str:
        result = self._engine.list_directory(
            dir_path=path,
            sort_by=sort_by,
            order=order,
            mime_filter=mime_filter if mime_filter else None,
        )
        return json.dumps(result)

    def Search(self, query: Str, limit: Int = 100) -> Str:
        result = self._engine.search(query, limit=limit)
        return json.dumps(result)

    def RecentFiles(self, limit: Int = 50, dir_path: Str = "") -> Str:
        result = self._engine.recent(
            limit=limit,
            dir_path=dir_path if dir_path else None,
        )
        return json.dumps(result)

    def FileDetails(self, path: Str) -> Str:
        result = self._engine.file_details(path)
        return json.dumps(result)

    def Stats(self) -> Str:
        result = self._engine.stats()
        return json.dumps(result)

    def IndexPath(self, path: Str, recursive: Bool = True) -> Str:
        stats = self._indexer.index_path(path, recursive=recursive)
        return json.dumps(stats)

    def ReindexPath(self, path: Str) -> Str:
        stats = self._indexer.reindex_path(path)
        return json.dumps(stats)

    def Ping(self) -> Str:
        return "pong"


class DBusService:
    def __init__(self, db: Database):
        self._db = db
        self._bus = None
        self._interface = FileIndexInterface(db)
        self._thread = None

    def start(self):
        self._bus = SessionMessageBus()
        self._bus.publish_object(DBUS_PATH, self._interface)
        self._bus.register_service(DBUS_NAME)
        print(f"[DBUS] Service '{DBUS_NAME}' published on {DBUS_PATH}")

    def run_forever(self):
        from dasbus.loop import EventLoop
        loop = EventLoop()
        self.start()
        print("[DBUS] Listening for requests...")
        loop.run()

    def start_async(self):
        self._thread = Thread(target=self.run_forever, daemon=True)
        self._thread.start()

    def stop(self):
        if self._bus:
            self._bus.disconnect()

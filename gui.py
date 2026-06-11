import sys
import os
import time
from datetime import datetime
from pathlib import Path

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QSplitter, QTreeWidget, QTreeWidgetItem, QHeaderView, QLabel,
    QLineEdit, QPushButton, QTabWidget, QTextEdit, QFrame,
    QAbstractItemView, QMenu, QToolBar, QStatusBar, QComboBox,
    QScrollArea, QGridLayout, QToolButton, QStyledItemDelegate,
    QStyle, QFileIconProvider, QListView, QListWidget, QListWidgetItem,
)
from PyQt6.QtCore import Qt, QSize, QTimer, QThread, pyqtSignal, QUrl
from PyQt6.QtGui import QIcon, QFont, QPixmap, QAction, QColor, QPalette, QDesktopServices

from .database import Database
from .query import QueryEngine, _format_time, _format_size
from .icon_map import mime_to_icon, get_mime_category
from .indexer import Indexer

STYLESHEET = """
QMainWindow { background: #1a1a2e; }
QWidget { background: #1a1a2e; color: #e0e0e0; font-family: 'Ubuntu', 'Segoe UI', sans-serif; }
QTreeWidget {
    background: #16213e;
    border: 1px solid #0f3460;
    border-radius: 8px;
    padding: 4px;
    font-size: 13px;
    outline: none;
}
QTreeWidget::item {
    padding: 6px 8px;
    border-radius: 4px;
}
QTreeWidget::item:selected { background: #0f3460; color: #e94560; }
QTreeWidget::item:hover { background: #1a1a3e; }
QTreeWidget::branch:has-children:!has-siblings:closed,
QTreeWidget::branch:closed:has-children:has-siblings { border-image: none; image: none; }
QTreeWidget::branch:open:has-children:!has-siblings,
QTreeWidget::branch:open:has-children:has-siblings { border-image: none; image: none; }
QHeaderView::section {
    background: #0f3460; color: #e94560; padding: 8px;
    border: none; border-right: 1px solid #1a1a2e; font-weight: bold;
    font-size: 12px; text-transform: uppercase;
}
QLineEdit {
    background: #16213e; border: 2px solid #0f3460; border-radius: 20px;
    padding: 8px 16px; font-size: 14px; color: #e0e0e0;
}
QLineEdit:focus { border-color: #e94560; }
QPushButton {
    background: #0f3460; border: none; border-radius: 20px;
    padding: 8px 20px; color: #e0e0e0; font-size: 13px; font-weight: bold;
}
QPushButton:hover { background: #e94560; color: white; }
QLabel { color: #e0e0e0; }
QSplitter::handle { background: #0f3460; width: 2px; }
QTextEdit {
    background: #16213e; border: 1px solid #0f3460; border-radius: 8px;
    padding: 8px; font-size: 12px; color: #e0e0e0;
}
QStatusBar { background: #0f3460; color: #888; font-size: 11px; }
QToolBar { background: #16213e; border: none; spacing: 8px; padding: 4px; }
QComboBox {
    background: #16213e; border: 1px solid #0f3460; border-radius: 12px;
    padding: 6px 12px; color: #e0e0e0; font-size: 12px;
}
QComboBox::drop-down { border: none; }
QComboBox QAbstractItemView { background: #16213e; color: #e0e0e0; selection-background-color: #0f3460; }
QListWidget, QListWidget QAbstractItemView {
    background: #16213e; border: 1px solid #0f3460; border-radius: 8px;
    font-size: 12px; outline: none;
}
QListWidget::item { padding: 8px; border-radius: 4px; }
QListWidget::item:selected { background: #0f3460; color: #e94560; }
QListWidget::item:hover { background: #1a1a3e; }
QTabWidget::pane { background: #16213e; border: 1px solid #0f3460; border-radius: 8px; }
QTabBar::tab { background: #16213e; color: #888; padding: 8px 16px; border: none; }
QTabBar::tab:selected { color: #e94560; border-bottom: 2px solid #e94560; }
QScrollBar:vertical {
    background: #16213e; width: 8px; border-radius: 4px;
}
QScrollBar::handle:vertical {
    background: #0f3460; border-radius: 4px; min-height: 30px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
"""


class SidebarWidget(QWidget):
    navigation_requested = pyqtSignal(str)

    def __init__(self, db: Database):
        super().__init__()
        self._db = db
        self.setFixedWidth(220)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(4)

        title = QLabel("File Index")
        title.setStyleSheet("font-size: 18px; font-weight: bold; color: #e94560; padding: 8px;")
        layout.addWidget(title)

        layout.addWidget(QLabel(""))
        places_label = QLabel("PLACES")
        places_label.setStyleSheet("font-size: 10px; color: #888; letter-spacing: 2px; padding: 4px 8px;")
        layout.addWidget(places_label)

        places = [
            ("🏠 Home", os.path.expanduser("~")),
            ("⬇ Downloads", os.path.expanduser("~/Downloads")),
            ("📄 Documents", os.path.expanduser("~/Documents")),
            ("🖥 Desktop", os.path.expanduser("~/Desktop")),
            ("📷 Pictures", os.path.expanduser("~/Pictures")),
        ]
        for label, path in places:
            btn = QPushButton(label)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda checked, p=path: self.navigation_requested.emit(p))
            layout.addWidget(btn)

        layout.addWidget(QLabel(""))
        cat_label = QLabel("CATEGORIES")
        cat_label.setStyleSheet("font-size: 10px; color: #888; letter-spacing: 2px; padding: 4px 8px;")
        layout.addWidget(cat_label)

        cats = [
            ("🖼 Images", "image/"),
            ("🎵 Audio", "audio/"),
            ("🎬 Video", "video/"),
            ("📕 PDFs", "application/pdf"),
            ("📦 Archives", "application/zip,application/gzip,application/x-tar,application/x-rar"),
            ("📝 Documents", "text/"),
        ]
        for label, mime in cats:
            btn = QPushButton(label)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda checked, m=mime: self._show_category(m))
            layout.addWidget(btn)

        layout.addWidget(QLabel(""))
        tools_label = QLabel("TOOLS")
        tools_label.setStyleSheet("font-size: 10px; color: #888; letter-spacing: 2px; padding: 4px 8px;")
        layout.addWidget(tools_label)

        recent_btn = QPushButton("⏱ Recent Files")
        recent_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        recent_btn.clicked.connect(lambda: self._show_recent())
        layout.addWidget(recent_btn)

        stats_btn = QPushButton("📊 Statistics")
        stats_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        stats_btn.clicked.connect(lambda: self._show_stats())
        layout.addWidget(stats_btn)

        layout.addStretch()

        self._category_callback = None

    def set_category_callback(self, callback):
        self._category_callback = callback

    def _show_category(self, mime_filter: str):
        if self._category_callback:
            self._category_callback(mime_filter)

    def _show_recent(self):
        self.navigation_requested.emit("__recent__")

    def _show_stats(self):
        self.navigation_requested.emit("__stats__")


class FileTreeWidget(QTreeWidget):
    def __init__(self, db: Database, parent=None):
        super().__init__(parent)
        self._db = db
        self._engine = QueryEngine(db)
        self._current_path = os.path.expanduser("~")

        self.setColumnCount(6)
        self.setHeaderLabels(["Name", "Size", "Modified", "Type", "Category", "Icon"])
        self.header().setStretchLastSection(False)
        self.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.header().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.header().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.header().setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.header().setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)

        self.setSortingEnabled(True)
        self.setAnimated(True)
        self.setIndentation(16)
        self.setRootIsDecorated(True)
        self.setAlternatingRowColors(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)

        self.setStyleSheet("""
            QTreeWidget { alternate-background-color: #1a1a3e; }
        """)

        self.itemDoubleClicked.connect(self._on_double_click)
        self.itemClicked.connect(self._on_click)

        self._on_select_callback = None

    def set_on_select(self, callback):
        self._on_select_callback = callback

    def navigate(self, path: str):
        self._current_path = path
        self.load_directory(path)

    def load_directory(self, path: str):
        self.clear()
        self._current_path = path

        if path == "__recent__":
            self._load_recent()
            return
        if path == "__stats__":
            self._load_stats()
            return
        if path.startswith("__category__"):
            mime_filter = path.replace("__category__", "")
            self._load_category(mime_filter)
            return
        if path.startswith("__search__"):
            query = path.replace("__search__", "")
            self._load_search(query)
            return

        try:
            result = self._engine.list_directory(path)
        except Exception:
            result = {"items": []}

        for item in result.get("items", []):
            self._add_item(item)

        if not result.get("items"):
            try:
                entries = sorted(os.listdir(path)) if os.path.isdir(path) else []
                for name in entries:
                    fp = os.path.join(path, name)
                    try:
                        st = os.lstat(fp)
                        is_dir = os.path.isdir(fp)
                        item_data = {
                            "name": name,
                            "path": fp,
                            "size": st.st_size if not is_dir else 0,
                            "mtime": st.st_mtime,
                            "is_dir": is_dir,
                            "extension": os.path.splitext(name)[1].lstrip(".").lower(),
                        }
                    except OSError:
                        continue
                    self._add_item(item_data)
            except PermissionError:
                pass

    def _add_item(self, item: dict):
        name = item.get("name", "?")
        ext = item.get("extension", "")
        is_dir = bool(item.get("is_dir", False))

        tree_item = QTreeWidgetItem()
        tree_item.setText(0, name)
        tree_item.setData(0, Qt.ItemDataRole.UserRole, item)

        size = item.get("size", 0) or 0
        tree_item.setText(1, _format_size(size) if not is_dir else "")

        mtime = item.get("mtime")
        tree_item.setText(2, _format_time(mtime) if mtime else "")

        mime = item.get("mime_type", item.get("magic", ext))
        tree_item.setText(3, mime[:40] if mime else ext.upper())

        cat = item.get("category", get_mime_category(mime) if mime else "Other")
        tree_item.setText(4, cat)

        icon_name = item.get("icon_name", mime_to_icon(mime, is_dir))
        tree_item.setText(5, icon_name)

        if is_dir:
            tree_item.setIcon(0, QIcon.fromTheme("folder", QIcon()))
        else:
            icon = QIcon.fromTheme(icon_name, QIcon.fromTheme("text-x-generic", QIcon()))
            tree_item.setIcon(0, icon)

        self.addTopLevelItem(tree_item)

    def _load_recent(self):
        result = self._engine.recent(limit=200)
        for item in result.get("items", []):
            self._add_item(item)

    def _load_stats(self):
        stats = self._engine.stats()
        items = [
            {"name": "Total Entries", "size": stats.get("total_files", 0), "is_dir": False,
             "mtime": time.time(), "mime_type": "text/plain", "extension": ""},
            {"name": "Directories", "size": stats.get("dirs", 0), "is_dir": False,
             "mtime": time.time(), "mime_type": "text/plain", "extension": ""},
            {"name": "Files", "size": stats.get("files", 0), "is_dir": False,
             "mtime": time.time(), "mime_type": "text/plain", "extension": ""},
            {"name": "MIME Types", "size": stats.get("mime_types", 0), "is_dir": False,
             "mtime": time.time(), "mime_type": "text/plain", "extension": ""},
        ]
        for item in items:
            self._add_item(item)

    def _load_category(self, mime_filter: str):
        mime_prefix = mime_filter.split(",")[0].strip()
        rows = self._db.conn.execute(
            "SELECT * FROM files WHERE mime_type LIKE ? AND is_dir = 0 ORDER BY mtime DESC LIMIT 500",
            (mime_prefix + "%",)
        ).fetchall()
        for row in rows:
            self._add_item(dict(row))

    def _load_search(self, query: str):
        result = self._engine.search(query, limit=200)
        for item in result.get("items", []):
            self._add_item(item)

    def _on_double_click(self, item: QTreeWidgetItem, column: int):
        data = item.data(0, Qt.ItemDataRole.UserRole)
        if not data:
            return
        path = data.get("path", "")
        is_dir = bool(data.get("is_dir", False))
        if is_dir and path and os.path.isdir(path):
            self.navigate(path)

    def _on_click(self, item: QTreeWidgetItem, column: int):
        data = item.data(0, Qt.ItemDataRole.UserRole)
        if data and self._on_select_callback:
            self._on_select_callback(data)

    def current_path(self):
        return self._current_path


class PreviewPanel(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedWidth(300)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)

        self._icon_label = QLabel()
        self._icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._icon_label.setFixedHeight(180)
        self._icon_label.setStyleSheet("background: #16213e; border-radius: 8px;")
        layout.addWidget(self._icon_label)

        self._name_label = QLabel("Select a file")
        self._name_label.setStyleSheet("font-size: 16px; font-weight: bold; color: #e94560;")
        self._name_label.setWordWrap(True)
        layout.addWidget(self._name_label)

        self._info = QTextEdit()
        self._info.setReadOnly(True)
        self._info.setStyleSheet("background: #16213e; border: 1px solid #0f3460; border-radius: 8px;")
        layout.addWidget(self._info, 1)

    def show_file(self, data: dict):
        if not data:
            return

        name = data.get("name", "?")
        self._name_label.setText(name)

        is_dir = bool(data.get("is_dir", False))
        mime = data.get("mime_type", "")

        icon_name = data.get("icon_name", mime_to_icon(mime, is_dir))
        icon = QIcon.fromTheme(icon_name, QIcon.fromTheme("text-x-generic", QIcon()))
        self._icon_label.setPixmap(icon.pixmap(96, 96))

        info_lines = []

        path = data.get("path", "")
        if path:
            info_lines.append(f"<b>Path:</b> {path}")

        size = data.get("size", 0) or 0
        if size > 0:
            info_lines.append(f"<b>Size:</b> {_format_size(size)} ({size:,} bytes)")

        mtime = data.get("mtime")
        if mtime:
            info_lines.append(f"<b>Modified:</b> {_format_time(mtime)}")

        btime = data.get("btime")
        if btime:
            info_lines.append(f"<b>Created:</b> {_format_time(btime)}")

        mime_type = data.get("mime_type", "")
        if mime_type:
            info_lines.append(f"<b>Type:</b> {mime_type}")

        magic = data.get("magic", "")
        if magic:
            info_lines.append(f"<b>Description:</b> {magic}")

        ext = data.get("extension", "")
        if ext:
            info_lines.append(f"<b>Extension:</b> .{ext}")

        cat = data.get("category", "")
        if cat:
            info_lines.append(f"<b>Category:</b> {cat}")

        icon_name = data.get("icon_name", "")
        if icon_name:
            info_lines.append(f"<b>Icon:</b> {icon_name}")

        owner = data.get("owner", "")
        group = data.get("group_name", "")
        if owner or group:
            info_lines.append(f"<b>Owner:</b> {owner}:{group}")

        permissions = data.get("mode")
        if permissions:
            perm_str = ""
            perm = permissions & 0o777
            perm_str += "r" if perm & 0o400 else "-"
            perm_str += "w" if perm & 0o200 else "-"
            perm_str += "x" if perm & 0o100 else "-"
            perm_str += "r" if perm & 0o040 else "-"
            perm_str += "w" if perm & 0o020 else "-"
            perm_str += "x" if perm & 0o010 else "-"
            perm_str += "r" if perm & 0o004 else "-"
            perm_str += "w" if perm & 0o002 else "-"
            perm_str += "x" if perm & 0o001 else "-"
            info_lines.append(f"<b>Permissions:</b> {perm_str}")

        inode = data.get("inode")
        if inode:
            info_lines.append(f"<b>Inode:</b> {inode}")

        if mime.startswith("image/"):
            img_meta = data.get("image_metadata")
            if not img_meta:
                row = self._get_image_metadata(path)
                if row:
                    img_meta = dict(row)
            if img_meta:
                w, h = img_meta.get("width"), img_meta.get("height")
                if w and h:
                    info_lines.append(f"<b>Dimensions:</b> {w}×{h}px")
                dpi_x, dpi_y = img_meta.get("dpi_x"), img_meta.get("dpi_y")
                if dpi_x and dpi_y:
                    info_lines.append(f"<b>DPI:</b> {dpi_x:.0f}×{dpi_y:.0f}")
                color = img_meta.get("color_mode", "")
                if color:
                    info_lines.append(f"<b>Color Mode:</b> {color}")
                make = img_meta.get("camera_make", "")
                model = img_meta.get("camera_model", "")
                if make or model:
                    info_lines.append(f"<b>Camera:</b> {make or ''} {model or ''}")
                date_taken = img_meta.get("date_taken", "")
                if date_taken:
                    info_lines.append(f"<b>Date Taken:</b> {date_taken}")
                lat, lon = img_meta.get("gps_lat"), img_meta.get("gps_lon")
                if lat and lon:
                    info_lines.append(f"<b>GPS:</b> {lat:.4f}, {lon:.4f}")

        if mime.startswith(("audio/", "video/")):
            media_meta = data.get("media_metadata")
            if not media_meta:
                row = self._get_media_metadata(path)
                if row:
                    media_meta = dict(row)
            if media_meta:
                dur = media_meta.get("duration")
                if dur:
                    mins, secs = divmod(int(dur), 60)
                    info_lines.append(f"<b>Duration:</b> {mins}:{secs:02d}")
                bitrate = media_meta.get("bitrate")
                if bitrate:
                    info_lines.append(f"<b>Bitrate:</b> {bitrate} kbps")
                sr = media_meta.get("sample_rate")
                if sr:
                    info_lines.append(f"<b>Sample Rate:</b> {sr} Hz")
                ch = media_meta.get("channels")
                if ch:
                    info_lines.append(f"<b>Channels:</b> {ch}")
                codec = media_meta.get("codec")
                if codec:
                    info_lines.append(f"<b>Codec:</b> {codec}")
                w, h = media_meta.get("width"), media_meta.get("height")
                if w and h:
                    info_lines.append(f"<b>Resolution:</b> {w}×{h}")

        if "pdf" in mime or "document" in mime:
            doc_meta = data.get("doc_metadata")
            if not doc_meta:
                row = self._get_doc_metadata(path)
                if row:
                    doc_meta = dict(row)
            if doc_meta:
                title = doc_meta.get("title")
                if title:
                    info_lines.append(f"<b>Title:</b> {title}")
                author = doc_meta.get("author")
                if author:
                    info_lines.append(f"<b>Author:</b> {author}")
                pages = doc_meta.get("page_count")
                if pages:
                    info_lines.append(f"<b>Pages:</b> {pages}")
                words = doc_meta.get("word_count")
                if words:
                    info_lines.append(f"<b>Words:</b> {words:,}")
                created = doc_meta.get("created_date")
                if created:
                    info_lines.append(f"<b>Created:</b> {created}")

        self._info.setHtml("<br>".join(info_lines))

    def _get_image_metadata(self, path: str):
        from .database import DB_PATH
        db = Database()
        try:
            fp = db.get_file(path)
            if fp:
                return db.conn.execute("SELECT * FROM metadata_images WHERE file_id = ?", (fp["id"],)).fetchone()
        finally:
            db.close()
        return None

    def _get_media_metadata(self, path: str):
        from .database import DB_PATH
        db = Database()
        try:
            fp = db.get_file(path)
            if fp:
                return db.conn.execute("SELECT * FROM metadata_media WHERE file_id = ?", (fp["id"],)).fetchone()
        finally:
            db.close()
        return None

    def _get_doc_metadata(self, path: str):
        from .database import DB_PATH
        db = Database()
        try:
            fp = db.get_file(path)
            if fp:
                return db.conn.execute("SELECT * FROM metadata_documents WHERE file_id = ?", (fp["id"],)).fetchone()
        finally:
            db.close()
        return None

    def clear(self):
        self._name_label.setText("Select a file")
        self._icon_label.clear()
        self._info.clear()


class FileManagerWindow(QMainWindow):
    def __init__(self, db: Database):
        super().__init__()
        self._db = db
        self._engine = QueryEngine(db)

        self.setWindowTitle("File Index Manager")
        self.setMinimumSize(1200, 750)
        self.setStyleSheet(STYLESHEET)

        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        toolbar = QToolBar()
        self.addToolBar(toolbar)
        back_btn = QAction("← Back", self)
        back_btn.triggered.connect(self._go_back)
        toolbar.addAction(back_btn)

        self._path_bar = QLineEdit()
        self._path_bar.setPlaceholderText("Path or search query...")
        self._path_bar.returnPressed.connect(self._navigate_to_path)
        toolbar.addWidget(self._path_bar)

        search_btn = QPushButton("🔍")
        search_btn.setFixedWidth(40)
        search_btn.clicked.connect(self._do_search)
        toolbar.addWidget(search_btn)

        refresh_btn = QPushButton("↻")
        refresh_btn.setFixedWidth(40)
        refresh_btn.clicked.connect(self._refresh)
        toolbar.addWidget(refresh_btn)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        self._sidebar = SidebarWidget(db)
        self._sidebar.navigation_requested.connect(self._on_navigation)
        self._sidebar.set_category_callback(self._on_category)
        splitter.addWidget(self._sidebar)

        self._file_tree = FileTreeWidget(db)
        self._file_tree.set_on_select(self._on_file_selected)
        splitter.addWidget(self._file_tree)

        self._preview = PreviewPanel()
        splitter.addWidget(self._preview)

        splitter.setSizes([220, 680, 300])
        main_layout.addWidget(splitter, 1)

        self._status = QStatusBar()
        self.setStatusBar(self._status)

        self._history: list[str] = []
        self._current_path = os.path.expanduser("~")
        self._navigate_to(self._current_path)

    def _navigate_to(self, path: str):
        self._history.append(self._current_path)
        self._current_path = path
        self._path_bar.setText(path if not path.startswith("__") else "")
        self._file_tree.navigate(path)
        self._preview.clear()

        label = path.replace("__recent__", "Recent Files") \
                     .replace("__stats__", "Statistics") \
                     .replace("__category__", "Category: ")
        self._status.showMessage(f"📍 {label}")

    def _navigate_to_path(self):
        text = self._path_bar.text().strip()
        if not text:
            return
        if os.path.exists(text):
            self._navigate_to(os.path.abspath(text))
        else:
            self._do_search()

    def _do_search(self):
        query = self._path_bar.text().strip()
        if query:
            self._navigate_to(f"__search__{query}")

    def _go_back(self):
        if self._history:
            prev = self._history.pop()
            self._current_path = prev
            self._file_tree.navigate(prev)
            self._path_bar.setText(prev if not prev.startswith("__") else "")
            self._preview.clear()

    def _refresh(self):
        self._file_tree.navigate(self._current_path)

    def _on_navigation(self, path: str):
        self._navigate_to(path)

    def _on_category(self, mime_filter: str):
        self._navigate_to(f"__category__{mime_filter}")

    def _on_file_selected(self, data: dict):
        self._preview.show_file(data)
        path = data.get("path", "")
        if path and os.path.exists(path):
            self._status.showMessage(f"📍 {path}")


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("File Index Manager")
    app.setOrganizationName("file_ind_sys")

    icon_theme = QIcon.fromTheme("folder")
    app.setWindowIcon(icon_theme)

    db = Database()

    window = FileManagerWindow(db)
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()

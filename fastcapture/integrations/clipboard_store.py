"""Persistent clipboard records. External files are referenced by path."""
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
import os
import shutil
import sqlite3

from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QImage, QImageReader

from .animated_webp import convert_gif
from .clipboard_search import history_matcher, text_preview


def png_bytes(image):
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer, "PNG"):
        raise ValueError("PNG encoding failed")
    return bytes(data)


class HistoryStore:
    PAGE_SIZE = 96

    def __init__(self, path):
        self.path = Path(path)
        self.assets = self.path.parent / "clipboard-files"
        self.inline = self.path.parent / "clipboard-inline"
        self.converted = self.path.parent / "clipboard-converted"
        self.exports = self.path.parent / "clipboard-paste"
        self._init_lock = Lock()
        self._initialized = False

    @contextmanager
    def connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path, timeout=15)
        try:
            with self._init_lock:
                if not self._initialized:
                    db.execute("PRAGMA journal_mode=WAL")
                    db.execute("""CREATE TABLE IF NOT EXISTS entries (
                        id INTEGER PRIMARY KEY AUTOINCREMENT, digest TEXT NOT NULL UNIQUE,
                        kind TEXT NOT NULL, text TEXT, image BLOB, thumb BLOB,
                        width INTEGER NOT NULL, height INTEGER NOT NULL,
                        created INTEGER NOT NULL, size INTEGER NOT NULL)""")
                    columns = {row[1] for row in db.execute("PRAGMA table_info(entries)")}
                    for name, declaration in (
                        ("asset", "TEXT"), ("gif_asset", "TEXT"), ("gif_reason", "TEXT"),
                        ("source_path", "TEXT"), ("converted_path", "TEXT"),
                        ("owned", "INTEGER NOT NULL DEFAULT 0"),
                        ("clicks", "INTEGER NOT NULL DEFAULT 0")):
                        if name not in columns:
                            db.execute(f"ALTER TABLE entries ADD COLUMN {name} {declaration}")
                    for ident, asset, gif in db.execute(
                            "SELECT id,asset,gif_asset FROM entries WHERE asset IS NOT NULL AND source_path IS NULL"):
                        db.execute("UPDATE entries SET source_path=?,converted_path=?,owned=1 WHERE id=?",
                                   (str(self.assets / asset), str(self.assets / gif) if gif else None, ident))
                    db.execute("CREATE INDEX IF NOT EXISTS entries_kind_created ON entries(kind,created DESC)")
                    # Bulk cleanup checks these paths after the history has been cleared.
                    db.execute("CREATE INDEX IF NOT EXISTS entries_source_path ON entries(source_path)")
                    db.execute("CREATE INDEX IF NOT EXISTS entries_converted_path ON entries(converted_path)")
                    db.commit()
                    # Adopt existing GIFs and release only app-owned WebP copies.
                    obsolete = []
                    for ident, source, gif, owned in db.execute(
                            "SELECT id,source_path,converted_path,owned FROM entries WHERE converted_path IS NOT NULL"
                            ).fetchall():
                        if not Path(gif).is_file():
                            continue
                        db.execute("""UPDATE entries SET source_path=?,converted_path=NULL,owned=1,
                                   text=?,asset=NULL,gif_asset=NULL,gif_reason=NULL WHERE id=?""",
                                   (gif, Path(gif).name, ident))
                        if owned and source:
                            obsolete.append(source)
                    db.commit()
                    self._remove_unreferenced(db, obsolete)
                    self._initialized = True
            with db:
                yield db
        finally:
            db.close()

    def put_inline(self, payload, extension):
        digest = sha256(payload).hexdigest()
        folder = self.inline / digest
        folder.mkdir(parents=True, exist_ok=True)
        destination = folder / ("clipboard" + extension)
        if not destination.exists():
            with NamedTemporaryFile(dir=folder, delete=False) as out:
                temporary = Path(out.name)
                out.write(payload)
            try:
                temporary.replace(destination)
            finally:
                temporary.unlink(missing_ok=True)
        return destination

    def add(self, kind, value, created):
        if kind == "image":
            payload = png_bytes(value)
            source = self.put_inline(payload, ".png")
            thumb = png_bytes(value.scaled(96, 96, Qt.AspectRatioMode.KeepAspectRatio,
                                            Qt.TransformationMode.SmoothTransformation))
            width, height = value.width(), value.height()
            digest = sha256(b"image" + payload).hexdigest()
            text, size = None, len(payload)
        else:
            text, source, thumb, width, height = value, None, None, 0, 0
            digest = sha256(kind.encode() + value.encode("utf-8")).hexdigest()
            size = len(value.encode("utf-8"))
        self.upsert(digest, kind, text, thumb, width, height, created, size, source, None,
                    kind == "image")

    def upsert(self, digest, kind, text, thumb, width, height, created, size, source, converted, owned,
               reason=None):
        with self.connect() as db:
            previous = db.execute("SELECT source_path,converted_path,owned FROM entries WHERE digest=?",
                                  (digest,)).fetchone()
            db.execute("""INSERT INTO entries
                (digest,kind,text,thumb,width,height,created,size,source_path,converted_path,owned,gif_reason)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(digest) DO UPDATE SET
                created=excluded.created, text=excluded.text, size=excluded.size,
                kind=excluded.kind, width=excluded.width, height=excluded.height,
                thumb=excluded.thumb, source_path=excluded.source_path,
                converted_path=excluded.converted_path, owned=excluded.owned, gif_reason=excluded.gif_reason""",
                       (digest, kind, text, thumb, width, height, created, size,
                        str(source) if source else None, str(converted) if converted else None, int(owned), reason))
        if previous:
            old_source, old_gif, old_owned = previous
            with self.connect() as db:
                self._remove_unreferenced(db, [p for p in (old_source if old_owned else None, old_gif) if p])

    def add_file(self, source, created, owned=False):
        source = Path(source).resolve()
        if not source.is_file():
            raise OSError(f"文件不存在或无法读取：{source}")
        stat = source.stat()
        reader = QImageReader(str(source))
        reader.setAutoTransform(True)
        kind, thumb, width, height = "file", None, 0, 0
        if reader.canRead() and reader.size().isValid():
            size = reader.size()
            width, height = size.width(), size.height()
            reader.setScaledSize(size.scaled(QSize(96, 96), Qt.AspectRatioMode.KeepAspectRatio))
            image = reader.read()
            if not image.isNull():
                kind, thumb = "image_file", png_bytes(image)
        # Release Qt's file handle before removing an app-owned WebP on Windows.
        del reader
        converted, reason = None, None
        if source.suffix.casefold() == ".webp":
            try:
                converted = self.prepare_webp(source)
            except (OSError, ValueError, ImportError, OverflowError):
                # Retain the original WebP when conversion is unavailable.
                reason = "codec"
        digest = sha256(("path:" + os.path.normcase(str(source))).encode()).hexdigest()
        original, original_owned = source, owned
        if converted:
            # Keep the GIF as the history entry. External source files are never removed.
            source, converted, owned = converted, None, True
        self.upsert(digest, kind, source.name, thumb, width, height, created, stat.st_size,
                    source, converted, owned, reason)
        if source != original and original_owned:
            with self.connect() as db:
                self._remove_unreferenced(db, [str(original)])

    def prepare_webp(self, source):
        source = Path(source)
        stat = source.stat()
        # Inline paths already include the content hash and remain stable across copies.
        identity = str(source) if source.is_relative_to(self.inline.resolve()) else (
            f"{source}:{stat.st_size}:{stat.st_mtime_ns}")
        key = sha256(identity.encode()).hexdigest()
        destination = self.converted / key / (source.stem + ".gif")
        if destination.is_file() or convert_gif(source, destination):
            return destination
        return None

    def add_webp(self, data, created):
        self.add_file(self.put_inline(data, ".webp"), created, owned=True)

    def rows(self, query, category, offset=0, mode="all"):
        conditions = {"0": "kind='text'", "1": "kind IN ('image','image_file')",
                      "2": "kind='file'", "-1": "1"}
        condition = conditions[str(category)]
        order = "created DESC,id DESC"
        if category == 1:
            order = """CASE WHEN id IN (SELECT id FROM top_images) THEN 0 ELSE 1 END,
                CASE WHEN id IN (SELECT id FROM top_images) THEN clicks ELSE 0 END DESC,
                created DESC,id DESC"""
        with self.connect() as db:
            # Search the full record before truncating previews. Keep blank searches
            # and the initial latest-category lookup free of per-row callbacks.
            preview = "substr(text,1,512)"
            params = []
            query = query.strip()
            if query and category != -1:
                if mode == "date":
                    # Filter by local copy date without loading long text into Python.
                    condition += " AND instr(date(created / 1000000000,'unixepoch','localtime'),?)=1"
                    params.append(query)
                else:
                    db.create_function("matches", 5, history_matcher(query, category, mode))
                    condition += " AND matches(text,source_path,kind,width,height)"
                    if category == 0:
                        needle = query if mode == "phrase" else query.split()[0]
                        db.create_function("preview", 2, text_preview)
                        preview = "preview(text,?)"
                        params.append(needle.casefold())
            return db.execute(f"""WITH top_images AS (
                SELECT id FROM entries WHERE kind IN ('image','image_file') AND clicks>0
                ORDER BY clicks DESC,created DESC,id DESC LIMIT 10)
                SELECT id,kind,{preview},thumb,width,height,created,converted_path,clicks,gif_reason,
                       CASE WHEN kind='file' AND owned=0 THEN source_path END
                FROM entries WHERE {condition}
                ORDER BY {order} LIMIT ? OFFSET ?""",
                              (*params, 1 if category == -1 else self.PAGE_SIZE, offset)).fetchall()

    def item(self, ident, original=False):
        with self.connect() as db:
            row = db.execute("SELECT kind,text,image,source_path,converted_path,owned,asset FROM entries WHERE id=?",
                             (ident,)).fetchone()
            if not row:
                return None
            kind, text, blob, source, converted, owned, legacy_asset = row
            if kind in ("image", "image_file"):
                db.execute("UPDATE entries SET clicks=clicks+1 WHERE id=?", (ident,))
        if kind == "image":
            image = QImage(source) if source else QImage.fromData(blob, "PNG")
            return kind, text, image, None
        if (kind == "image_file" and legacy_asset and source and not converted and
                not original and Path(source).suffix.casefold() == ".webp"):
            # Older records may have kept an animation in WebP after exact conversion failed.
            try:
                generated = self.prepare_webp(source)
            except (OSError, ValueError, ImportError, OverflowError):
                generated = None
            if generated:
                with self.connect() as db:
                    db.execute("""UPDATE entries SET source_path=?,converted_path=NULL,owned=1,
                               text=?,asset=NULL,gif_asset=NULL,gif_reason=NULL WHERE id=?""",
                               (str(generated), generated.name, ident))
                with self.connect() as db:
                    if owned:
                        self._remove_unreferenced(db, [source])
                source, converted, owned, text = str(generated), None, True, generated.name
        path = converted if converted and not original else source
        if kind == "image_file" and (not path or not Path(path).is_file()):
            raise FileNotFoundError("原文件已移动或删除")
        if kind == "image_file" and (owned or (converted and not original)):
            # A pasted file must remain available after its history entry is removed.
            source_file = Path(path)
            stat = source_file.stat()
            key = sha256(f"{source_file}:{stat.st_size}:{stat.st_mtime_ns}".encode()).hexdigest()
            folder = self.exports / key
            folder.mkdir(parents=True, exist_ok=True)
            exported = folder / source_file.name
            if not exported.exists():
                with NamedTemporaryFile(dir=folder, delete=False) as out:
                    temporary = Path(out.name)
                try:
                    shutil.copy2(source_file, temporary)
                    temporary.replace(exported)
                finally:
                    temporary.unlink(missing_ok=True)
            path = str(exported)
        preview = None
        if kind == "image_file" and path and Path(path).suffix.casefold() not in (".gif", ".webp"):
            preview = QImage(path)
        return kind, text, path, preview

    def file_source(self, ident, original=False):
        with self.connect() as db:
            row = db.execute("SELECT kind,source_path,converted_path FROM entries WHERE id=?",
                             (ident,)).fetchone()
            if not row:
                raise FileNotFoundError("记录已删除")
            kind, source, converted = row
            if kind == "image_file":
                db.execute("UPDATE entries SET clicks=clicks+1 WHERE id=?", (ident,))
        path = converted if converted and not original else source
        if not path or not Path(path).is_file():
            raise FileNotFoundError("原文件已移动或删除")
        return path

    def delete(self, ident=None, defer_cleanup=False):
        # Only generated files are eligible for removal. Never unlink an external source.
        where, args = (" WHERE id=?", (ident,)) if ident is not None else ("", ())
        with self.connect() as db:
            # Take the snapshot and delete in one transaction, including during imports.
            db.execute("BEGIN IMMEDIATE")
            candidates = db.execute("SELECT source_path,converted_path,owned FROM entries" + where,
                                    args).fetchall()
            db.execute("DELETE FROM entries" + where, args)
        cleanup = {value for source, converted, owned in candidates
                   for value in (source if owned else None, converted) if value}
        if not defer_cleanup:
            self.cleanup(cleanup)
        return cleanup

    def cleanup(self, candidates):
        # Small transactions keep new clipboard imports responsive during disk cleanup.
        paths = list(candidates)
        for start in range(0, len(paths), 64):
            with self.connect() as db:
                db.execute("BEGIN IMMEDIATE")
                self._remove_unreferenced(db, paths[start:start + 64])

    def _remove_unreferenced(self, db, candidates):
        roots = [p.resolve() for p in (self.assets, self.inline, self.converted)]
        for value in set(candidates):
            if db.execute("SELECT 1 FROM entries WHERE source_path=? OR converted_path=? LIMIT 1",
                          (str(value), str(value))).fetchone():
                continue
            path = Path(value).resolve()
            if any(path.is_relative_to(root) for root in roots):
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass

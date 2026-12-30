
import time
import os
import hashlib
import threading
import weakref
import urllib.request
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QObject, Signal, Qt, QRect, QTimer
from PySide6.QtGui import QImage, QPixmap, QPainter, QPainterPath, QColor, QBrush

__all__ = ["AvatarCache", "AvatarLoader", "default_avatar_url", "circular_pixmap"]




_AVATAR_EXECUTOR = ThreadPoolExecutor(max_workers=8, thread_name_prefix="11tool-image")


class DiskImageCache:
    _dir = None
    _lock = threading.Lock()
    MAX_BYTES = 256 * 1024 * 1024

    @classmethod
    def _cache_dir(cls):
        if cls._dir is not None:
            return cls._dir
        base = None
        try:
            from PySide6.QtCore import QStandardPaths
            base = QStandardPaths.writableLocation(QStandardPaths.CacheLocation)
        except Exception:
            base = None
        if not base:
            import tempfile
            base = os.path.join(tempfile.gettempdir(), "11tool")
        leaf = os.path.basename(os.path.normpath(base)) if base else ""
        if leaf != "11tool":
            base = os.path.join(base, "11tool")
        d = os.path.join(base, "images")
        try:
            os.makedirs(d, exist_ok=True)
        except Exception:
            d = None
        cls._dir = d
        return d

    @staticmethod
    def _key(url):
        return hashlib.sha1(url.encode("utf-8", "ignore")).hexdigest()

    @classmethod
    def get(cls, url):
        d = cls._cache_dir()
        if not d:
            return None
        fp = os.path.join(d, cls._key(url))
        try:
            if not os.path.isfile(fp):
                return None
            with open(fp, "rb") as fh:
                data = fh.read()
            if not data:
                return None
            img = QImage.fromData(data)
            return None if img.isNull() else img
        except Exception:
            return None

    @classmethod
    def put(cls, url, data):
        d = cls._cache_dir()
        if not d or not data:
            return
        fp = os.path.join(d, cls._key(url))
        try:
            tmp = fp + ".part"
            with open(tmp, "wb") as fh:
                fh.write(data)
            os.replace(tmp, fp)
        except Exception:
            return
        if cls._lock.acquire(blocking=False):
            try:
                cls._maybe_trim(d)
            finally:
                cls._lock.release()

    @classmethod
    def _maybe_trim(cls, d):
        try:
            entries = []
            total = 0
            with os.scandir(d) as it:
                for e in it:
                    try:
                        st = e.stat()
                    except Exception:
                        continue
                    if not e.is_file():
                        continue
                    entries.append((st.st_mtime, st.st_size, e.path))
                    total += st.st_size
            if total <= cls.MAX_BYTES:
                return
            entries.sort()
            for _mt, size, path in entries:
                if total <= cls.MAX_BYTES * 0.8:
                    break
                try:
                    os.remove(path)
                    total -= size
                except Exception:
                    continue
        except Exception:
            pass




_DEFAULT_COLORS = [
    "#5865f2", "#3ba55d", "#eb459e", "#ed4245", "#faa61a", "#ff73fa",
]


def default_avatar_url(user_id: str, discriminator: str = "0") -> str:
    try:
        if discriminator and discriminator != "0":
            idx = int(discriminator) % 5
        else:
            idx = (int(user_id) >> 22) % 6 if user_id else 0
    except (ValueError, TypeError):
        idx = 0
    return f"https://cdn.discordapp.com/embed/avatars/{idx}.png"


def _initials(name: str) -> str:
    name = (name or "?").strip()
    if not name:
        return "?"
    parts = name.split()
    if len(parts) >= 2:
        return (parts[0][0] + parts[1][0]).upper()
    return name[:2].upper()


def _color_for(name: str) -> QColor:
    if not name:
        return QColor(_DEFAULT_COLORS[0])
    return QColor(_DEFAULT_COLORS[sum(ord(c) for c in name) % len(_DEFAULT_COLORS)])


def circular_pixmap(src: QPixmap, size: int) -> QPixmap:
    if src is None or src.isNull():
        out = QPixmap(size, size)
        out.fill(Qt.transparent)
        return out
    scaled = src.scaled(size, size, Qt.KeepAspectRatioByExpanding,
                        Qt.SmoothTransformation)
    out = QPixmap(size, size)
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.Antialiasing)
    path = QPainterPath()
    path.addEllipse(0, 0, size, size)
    p.setClipPath(path)
    
    x = (size - scaled.width()) // 2
    y = (size - scaled.height()) // 2
    p.drawPixmap(x, y, scaled)
    p.end()
    return out


def placeholder_pixmap(name: str, size: int, rounded: bool = True) -> QPixmap:
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    path = QPainterPath()
    if rounded:
        path.addEllipse(0, 0, size, size)
    else:
        path.addRoundedRect(0, 0, size, size, 10, 10)
    p.setClipPath(path)
    p.fillRect(0, 0, size, size, QBrush(_color_for(name)))
    
    p.setPen(QColor("#ffffff"))
    f = p.font()
    f.setBold(True)
    f.setPointSize(max(8, int(size * 0.38)))
    p.setFont(f)
    p.drawText(QRect(0, 0, size, size), Qt.AlignCenter, _initials(name))
    p.end()
    return pix


class AvatarCache:
    _cache: "OrderedDict[str, QPixmap]" = OrderedDict()
    _lock = threading.Lock()
    MAX_ENTRIES = 1024

    @classmethod
    def get(cls, url: str):
        if not url:
            return None
        with cls._lock:
            pix = cls._cache.get(url)
            if pix is not None:
                
                cls._cache.move_to_end(url)
            return pix

    @classmethod
    def put(cls, url: str, pix: QPixmap):
        if not url or pix is None or pix.isNull():
            return
        with cls._lock:
            cls._cache[url] = pix
            cls._cache.move_to_end(url)
            while len(cls._cache) > cls.MAX_ENTRIES:
                cls._cache.popitem(last=False)

    @classmethod
    def clear(cls):
        with cls._lock:
            cls._cache.clear()


class AvatarLoader(QObject):
    loaded = Signal(object)
    _worker_loaded = Signal(object)

    _USER_AGENT = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/129.0.0.0 Safari/537.36"
    )
    _inflight_lock = threading.Lock()
    _inflight: dict[str, list] = {}

    def __init__(self, url: str = "", parent=None):
        super().__init__(parent)
        self._url = url
        self._generation = 0
        self._worker_loaded.connect(self._emit_loaded, Qt.QueuedConnection)

    @staticmethod
    def _candidate_urls(url: str) -> list[str]:
        if not url or "cdn.discordapp.com/" not in url:
            return [url] if url else []
        path, sep, query = url.partition("?")
        base, dot, ext = path.rpartition(".")
        if not dot:
            return [url]
        ext = ext.lower()
        extensions = [ext]
        if ext in ("gif", "webp"):
            extensions.extend(x for x in ("webp", "gif", "png") if x not in extensions)
        elif ext == "png":
            extensions.append("webp")
        return [base + "." + item + (sep + query if sep else "") for item in extensions]

    def _deliver_cached(self, pix, generation: int):
        if generation == self._generation:
            self.loaded.emit(pix)

    def _emit_loaded(self, result):
        try:
            generation, source_url, image = result
        except Exception:
            return
        if generation != self._generation:
            return
        pix = image
        if isinstance(image, QImage) and not image.isNull():
            pix = QPixmap.fromImage(image)
            AvatarCache.put(source_url, pix)
        self.loaded.emit(pix)

    def start(self, url: str = ""):
        if url:
            self._url = url
        self._generation += 1
        generation = self._generation
        target_url = self._url
        if not target_url:
            self.loaded.emit(None)
            return

        cached = AvatarCache.get(target_url)
        if cached is not None:
            QTimer.singleShot(0, lambda p=cached, g=generation: self._deliver_cached(p, g))
            return

        key = target_url
        submit_worker = False
        with self._inflight_lock:
            waiting = self._inflight.get(key)
            if waiting is None:
                self._inflight[key] = [(weakref.ref(self), generation)]
                submit_worker = True
            else:
                waiting.append((weakref.ref(self), generation))
        if not submit_worker:
            return
        try:
            _AVATAR_EXECUTOR.submit(self._fetch_shared, key)
        except RuntimeError:
            with self._inflight_lock:
                listeners = self._inflight.pop(key, [])
            for ref, gen in listeners:
                loader = ref()
                if loader is not None:
                    try:
                        loader._worker_loaded.emit((gen, key, None))
                    except RuntimeError:
                        pass

    @classmethod
    def _fetch_shared(cls, source_url: str):
        image = None
        headers = {
            "User-Agent": cls._USER_AGENT,
            "Accept": "image/webp,image/png,image/gif,image/jpeg,image/*,*/*;q=0.8",
            "Referer": "https://discord.com/",
        }
        cached_img = DiskImageCache.get(source_url)
        if cached_img is not None:
            image = cached_img
        for candidate in [] if image is not None else cls._candidate_urls(source_url):
            for attempt in range(2):
                try:
                    req = urllib.request.Request(candidate, headers=headers)
                    with urllib.request.urlopen(req, timeout=8) as resp:
                        data = resp.read()
                    decoded = QImage.fromData(data)
                    if not decoded.isNull():
                        image = decoded
                        DiskImageCache.put(source_url, data)
                        break
                except Exception:
                    if attempt == 0:
                        time.sleep(0.2)
            if image is not None:
                break

        with cls._inflight_lock:
            listeners = cls._inflight.pop(source_url, [])
        for ref, generation in listeners:
            loader = ref()
            if loader is None:
                continue
            try:
                loader._worker_loaded.emit((generation, source_url, image))
            except RuntimeError:
                
                pass



class ImageBytesLoader(QObject):
    loaded = Signal(object)
    _worker_loaded = Signal(object)

    def __init__(self, urls=None, parent=None):
        super().__init__(parent)
        self._urls = list(urls or [])
        self._generation = 0
        self._worker_loaded.connect(self._emit_loaded, Qt.QueuedConnection)

    def start(self, urls=None):
        if urls is not None:
            self._urls = list(urls or [])
        self._generation += 1
        generation = self._generation
        try:
            _AVATAR_EXECUTOR.submit(self._fetch, generation, tuple(self._urls))
        except RuntimeError:
            self.loaded.emit(None)

    def _fetch(self, generation, urls):
        data = None
        headers = {
            "User-Agent": AvatarLoader._USER_AGENT,
            "Accept": "image/webp,image/gif,image/png,image/*,*/*;q=0.8",
            "Referer": "https://discord.com/",
        }
        for url in urls:
            if not url:
                continue
            try:
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=8) as response:
                    candidate = response.read()
                if candidate and not QImage.fromData(candidate).isNull():
                    data = candidate
                    break
            except Exception:
                continue
        try:
            self._worker_loaded.emit((generation, data))
        except RuntimeError:
            pass

    def _emit_loaded(self, result):
        try:
            generation, data = result
        except Exception:
            return
        if generation == self._generation:
            self.loaded.emit(data)

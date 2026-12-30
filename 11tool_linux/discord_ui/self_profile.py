
import base64
import mimetypes

from PySide6.QtCore import Qt, Signal, QRectF, QByteArray, QBuffer, QIODevice, QSize
from PySide6.QtGui import QPixmap, QPainter, QColor, QPainterPath, QBrush, QPen, QLinearGradient, QMovie
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QFrame,
    QFileDialog, QWidget, QApplication, QMessageBox,
)

from . import theme
from .i18n import t, current_language
from .avatar import AvatarLoader, ImageBytesLoader, circular_pixmap, placeholder_pixmap, default_avatar_url
from .profile import _badge_list, _primary_guild, _BadgeBox


def _kr(en, ko):
    return ko if current_language() == "ko" else en


def _profile_user(me):
    data = dict(me or {}) if isinstance(me, dict) else {}
    nested = data.get("user")
    if isinstance(nested, dict):
        merged = dict(data)
        merged.update(nested)
        data = merged
    return data


def _user_avatar_urls(me):
    data = _profile_user(me)
    uid = str(data.get("id") or "")
    candidates = []
    for key in ("avatar_url", "display_avatar_url", "avatarURL"):
        value = data.get(key)
        if isinstance(value, str) and value.startswith(("https://", "http://", "data:image/")):
            candidates.append(value)
    avatar = data.get("avatar") or data.get("avatar_hash") or data.get("avatarHash")
    if isinstance(avatar, dict):
        avatar = avatar.get("url") or avatar.get("hash")
    if isinstance(avatar, str) and avatar:
        if avatar.startswith(("https://", "http://", "data:image/")):
            candidates.append(avatar)
        elif uid:
            
            
            if avatar.startswith("a_"):
                candidates.append(f"https://cdn.discordapp.com/avatars/{uid}/{avatar}.gif?size=256")
            candidates.append(f"https://cdn.discordapp.com/avatars/{uid}/{avatar}.webp?size=256")
            candidates.append(f"https://cdn.discordapp.com/avatars/{uid}/{avatar}.png?size=256")
    
    
    candidates.append(default_avatar_url(uid, str(data.get("discriminator") or "0")))
    out = []
    for url in candidates:
        if url and url not in out:
            out.append(url)
    return out


def _user_avatar_url(me):
    urls = _user_avatar_urls(me)
    return urls[0] if urls else ""


def _user_banner_url(me):
    data = _profile_user(me)
    for key in ("banner_url", "profile_banner_url"):
        value = data.get(key)
        if isinstance(value, str) and value.startswith(("https://", "http://")):
            return value
    uid = str(data.get("id") or "")
    banner = data.get("banner") or data.get("banner_hash") or data.get("bannerHash")
    if not (uid and banner):
        return ""
    if isinstance(banner, str) and banner.startswith(("https://", "http://")):
        return banner
    ext = "gif" if str(banner).startswith("a_") else "png"
    return f"https://cdn.discordapp.com/banners/{uid}/{banner}.{ext}?size=600"


class _ProfileHeader(QWidget):
    def __init__(self, display_name, parent=None):
        super().__init__(parent)
        self.setFixedHeight(190)
        self._banner = None
        self._accent = QColor("#5865f2")
        self._avatar = QLabel(self)
        self._avatar.setFixedSize(116, 116)
        self._avatar.setStyleSheet(
            f"background:{theme.BG_POPUP_SOLID};border:5px solid {theme.BG_POPUP_SOLID};"
            "border-radius:56px;padding:0;margin:0;"
        )
        self._avatar.setPixmap(placeholder_pixmap(display_name, 106, rounded=True))
        self._avatar.setAlignment(Qt.AlignCenter)
        self._avatar.move(22, 74)
        self._decoration = QLabel(self)
        self._decoration.setFixedSize(116, 116)
        self._decoration.setStyleSheet("background:transparent;border:0;padding:0;margin:0;")
        self._decoration.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._decoration.move(22, 74)
        self._avatar.raise_()

    def set_decoration(self, pixmap):
        self._decoration.setMovie(None)
        if pixmap is None or pixmap.isNull():
            self._decoration.clear(); self._decoration.hide(); return
        self._decoration.setPixmap(pixmap.scaled(116, 116, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self._decoration.setAlignment(Qt.AlignCenter)
        self._decoration.show(); self._decoration.raise_()

    def set_decoration_movie(self, movie):
        if movie is None or not movie.isValid():
            self.set_decoration(None)
            return
        movie.setScaledSize(QSize(116, 116))
        self._decoration.setMovie(movie)
        self._decoration.show(); self._decoration.raise_()
        movie.start()

    def set_avatar(self, pixmap):
        if pixmap is not None and not pixmap.isNull():
            self._avatar.setPixmap(circular_pixmap(pixmap, 106))
            self._avatar.setAlignment(Qt.AlignCenter)

    def set_banner(self, pixmap):
        self._banner = pixmap
        self.update()

    def set_accent(self, color):
        try:
            self._accent = QColor(color)
            if not self._accent.isValid():
                self._accent = QColor("#5865f2")
        except Exception:
            self._accent = QColor("#5865f2")
        self.update()

    def resizeEvent(self, event):
        self._avatar.move(22, 74)
        self._decoration.move(22, 74)
        self._avatar.raise_()
        self._decoration.raise_()
        super().resizeEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect())
        path = QPainterPath(); path.addRoundedRect(rect, 13, 13)
        p.setClipPath(path)
        if self._banner is not None and not self._banner.isNull():
            scaled = self._banner.scaled(self.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            x = (self.width() - scaled.width()) // 2
            y = (self.height() - scaled.height()) // 2
            p.drawPixmap(x, y, scaled)
            p.fillRect(0, 0, self.width(), self.height(), QColor(4, 8, 15, 38))
        else:
            grad = QLinearGradient(0, 0, self.width(), self.height())
            base = QColor(self._accent)
            c1 = QColor(min(255, base.red() + 35), min(255, base.green() + 35), min(255, base.blue() + 45), 255)
            c2 = QColor(max(0, base.red() - 50), max(0, base.green() - 50), max(0, base.blue() - 45), 255)
            grad.setColorAt(0, c1); grad.setColorAt(1, c2)
            p.fillRect(rect, QBrush(grad))
        gloss = QLinearGradient(0, 0, 0, self.height())
        gloss.setColorAt(0, QColor(255, 255, 255, 62))
        gloss.setColorAt(0.35, QColor(255, 255, 255, 8))
        gloss.setColorAt(1, QColor(0, 0, 0, 55))
        p.fillRect(rect, QBrush(gloss))
        p.setClipping(False)
        p.setPen(QPen(QColor(235, 242, 255, 44), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(rect.adjusted(.5, .5, -.5, -.5), 13, 13)


class SelfProfileDialog(QDialog):
    submitted = Signal(dict)
    primary_guild_clicked = Signal(object)

    def __init__(self, me: dict, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(414, 620)
        self.setMinimumSize(414, 580)
        self.setMaximumSize(414, 900)
        self._me = _profile_user(me)
        self._avatar_data_uri = None
        self._banner_data_uri = None
        self._avatar_loader = None
        self._banner_loader = None
        self._decoration_loader = None
        self._decoration_movie = None
        self._decoration_buffer = None
        self._avatar_loaded_ok = False
        self._allow_close = False
        self._saving = False
        
        

        root = QVBoxLayout(self); root.setContentsMargins(8, 8, 8, 8)
        card = QFrame(); card.setObjectName("selfProfileCard")
        card.setStyleSheet(
            "QFrame#selfProfileCard{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,"
            "stop:0 rgba(37,45,64,0.98),stop:0.28 rgba(17,22,33,0.99),"
            "stop:1 rgba(7,10,17,0.99));border:1px solid rgba(225,235,255,0.16);border-radius:16px;}"
        )
        root.addWidget(card)
        cl = QVBoxLayout(card); cl.setContentsMargins(16, 16, 16, 16); cl.setSpacing(11)

        header_row = QHBoxLayout()
        title = QLabel(_kr("PROFILE", "프로필"))
        title.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;font-size:8pt;font-weight:800;letter-spacing:1px;")
        header_row.addWidget(title, 1)
        close = QPushButton("×"); close.setFixedSize(30, 30); close.setCursor(Qt.PointingHandCursor)
        close.setStyleSheet(self._button_css(quiet=True)); close.clicked.connect(self.reject)
        header_row.addWidget(close)
        cl.addLayout(header_row)

        display_name = self._me.get("global_name") or self._me.get("username") or "Bot"
        self._header = _ProfileHeader(display_name)
        self._header.set_accent(self._accent_color())
        cl.addWidget(self._header)

        self._display_name = QLabel(display_name)
        self._display_name.setStyleSheet(f"color:{theme.TXT_PRIMARY};background:transparent;font-size:19pt;font-weight:850;")
        cl.addWidget(self._display_name)
        username = str(self._me.get("username") or "bot")
        username_row = QWidget(); username_row.setStyleSheet("background:transparent;border:0;")
        username_layout = QHBoxLayout(username_row)
        username_layout.setContentsMargins(0, 0, 0, 0); username_layout.setSpacing(7)
        self._username_label = QLabel(f"@{username}")
        self._username_label.setStyleSheet(f"color:{theme.TXT_MUTED};background:transparent;border:0;font-size:9.5pt;")
        username_layout.addWidget(self._username_label)
        self._bot_chip = QLabel("BOT")
        self._bot_chip.setAlignment(Qt.AlignCenter); self._bot_chip.setFixedHeight(17)
        self._bot_chip.setStyleSheet(
            "QLabel{background:#5865f2;color:#ffffff;"
            "border:0;border-radius:3px;padding:1px 4px;"
            "font-size:7pt;font-weight:900;letter-spacing:0.35px;}"
        )
        username_layout.addWidget(self._bot_chip); username_layout.addStretch(1)
        cl.addWidget(username_row, 0, Qt.AlignLeft)
        self._badge_row = QWidget(); self._badge_row.setStyleSheet("background:transparent;border:0;")
        self._badge_layout = QHBoxLayout(self._badge_row); self._badge_layout.setContentsMargins(0, 0, 0, 0); self._badge_layout.setSpacing(6)
        self._render_badges()
        cl.addWidget(self._badge_row)

        about = QFrame()
        about.setStyleSheet("QFrame{background:rgba(4,8,15,0.42);border:1px solid rgba(220,230,255,0.08);border-radius:10px;}")
        about_layout = QVBoxLayout(about); about_layout.setContentsMargins(13, 10, 13, 10); about_layout.setSpacing(5)
        about_title = QLabel(_kr("ABOUT ME", "자기소개"))
        about_title.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;border:0;font-size:8pt;font-weight:800;letter-spacing:0.6px;")
        about_layout.addWidget(about_title)
        self._bio_label = QLabel(str(self._me.get("bio") or _kr(
            "Bot accounts cannot edit About Me through Discord's supported API.",
            "Discord 공식 봇 API에서는 봇 자기소개를 편집할 수 없습니다."
        )))
        self._bio_label.setWordWrap(True)
        self._bio_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self._bio_label.setStyleSheet(f"color:{theme.TXT_NORMAL};background:transparent;border:0;font-size:9pt;")
        about_layout.addWidget(self._bio_label)
        cl.addWidget(about)

        uid = str(self._me.get("id") or "")
        created = self._created_from_id(uid)
        info = QFrame(); info.setStyleSheet(
            "QFrame{background:rgba(4,8,15,0.44);border:1px solid rgba(220,230,255,0.08);border-radius:10px;}"
        )
        il = QVBoxLayout(info); il.setContentsMargins(13, 10, 13, 10); il.setSpacing(5)
        id_lbl = QLabel(f"ID  ·  {uid or '—'}")
        id_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        id_lbl.setStyleSheet(f"color:{theme.TXT_MUTED};background:transparent;border:0;font-size:8.5pt;")
        il.addWidget(id_lbl)
        self._created_label = QLabel(f"{_kr('Discord account created', 'Discord 계정 생성일')}  ·  {created or '—'}")
        self._created_label.setStyleSheet(f"color:{theme.TXT_MUTED};background:transparent;border:0;font-size:8.5pt;")
        il.addWidget(self._created_label)
        cl.addWidget(info)

        
        edit_toggle = QHBoxLayout()
        self._edit_btn = QPushButton(_kr("Edit Profile", "프로필 편집"))
        self._edit_btn.setFixedHeight(38); self._edit_btn.setCursor(Qt.PointingHandCursor)
        self._edit_btn.setStyleSheet(self._button_css(primary=True))
        self._edit_btn.clicked.connect(self._toggle_edit)
        edit_toggle.addWidget(self._edit_btn, 1)
        copy_id = QPushButton(_kr("Copy ID", "ID 복사")); copy_id.setFixedHeight(38); copy_id.setCursor(Qt.PointingHandCursor)
        copy_id.setStyleSheet(self._button_css(quiet=True)); copy_id.clicked.connect(lambda: QApplication.clipboard().setText(str(self._me.get("id") or "")))
        edit_toggle.addWidget(copy_id)
        cl.addLayout(edit_toggle)

        self._editor = QFrame()
        self._editor.setVisible(False)
        self._editor.setStyleSheet(
            "QFrame{background:rgba(4,8,15,0.50);border:1px solid rgba(220,230,255,0.10);border-radius:10px;}"
        )
        el = QVBoxLayout(self._editor); el.setContentsMargins(12, 12, 12, 12); el.setSpacing(8)
        el.addWidget(_field_label(_kr("BOT USERNAME", "봇 사용자명")))
        self._name_input = QLineEdit(username); self._name_input.setMaxLength(32); self._style_input(self._name_input)
        el.addWidget(self._name_input)
        bio_note = QLabel(_kr(
            "About Me is read-only for bot accounts through Discord's supported API. You can edit the bot username, avatar and banner below.",
            "Discord 공식 봇 API에서는 봇의 자기소개를 수정할 수 없습니다. 아래에서 봇 사용자명, 프로필 사진, 배너를 편집할 수 있습니다."
        ))
        bio_note.setWordWrap(True)
        bio_note.setStyleSheet(
            f"color:{theme.TXT_FAINT};background:rgba(255,255,255,0.025);"
            "border:1px solid rgba(220,230,255,0.08);border-radius:8px;padding:9px;font-size:8pt;"
        )
        el.addWidget(bio_note)
        upload_row = QHBoxLayout()
        self._avatar_btn = QPushButton(_kr("Change avatar", "프로필 사진 변경")); self._avatar_btn.clicked.connect(self._pick_avatar)
        self._banner_btn = QPushButton(_kr("Change banner", "배너 변경")); self._banner_btn.clicked.connect(self._pick_banner)
        for btn in (self._avatar_btn, self._banner_btn):
            btn.setCursor(Qt.PointingHandCursor); btn.setFixedHeight(34); btn.setStyleSheet(self._button_css())
            upload_row.addWidget(btn)
        el.addLayout(upload_row)
        self._save_btn = QPushButton(_kr("Save profile changes", "프로필 변경 저장"))
        self._save_btn.setCursor(Qt.PointingHandCursor); self._save_btn.setFixedHeight(36)
        self._save_btn.setStyleSheet(self._button_css(primary=True)); self._save_btn.clicked.connect(self._submit)
        el.addWidget(self._save_btn)
        cl.addWidget(self._editor)

        self._avatar_urls = _user_avatar_urls(self._me)
        self._avatar_candidate_index = 0
        self._avatar_loader = AvatarLoader(self._avatar_urls[0] if self._avatar_urls else "", self)
        self._avatar_loader.loaded.connect(self._on_avatar_loaded)
        self._avatar_loader.start(self._avatar_urls[0] if self._avatar_urls else "")
        banner_url = _user_banner_url(self._me)
        if banner_url:
            self._banner_loader = AvatarLoader(banner_url, self)
            self._banner_loader.loaded.connect(self._on_banner_loaded)
            self._banner_loader.start()
        self._load_decoration(self._me)
        self._initial_username = str(self._me.get("username") or "")

    def _load_decoration(self, user):
        data = user.get("avatar_decoration_data") if isinstance(user, dict) else None
        asset = data.get("asset") if isinstance(data, dict) else (user.get("avatar_decoration") if isinstance(user, dict) else None)
        if isinstance(asset, dict):
            asset = asset.get("asset") or asset.get("url")
        asset = str(asset or "").strip()
        if not asset:
            self._header.set_decoration(None)
            if self._decoration_movie is not None:
                self._decoration_movie.stop()
                self._decoration_movie = None
            return
        
        
        
        url = f"https://cdn.discordapp.com/avatar-decoration-presets/{asset}.png?size=256"
        if self._decoration_loader is None:
            self._decoration_loader = ImageBytesLoader([url], self)
            self._decoration_loader.loaded.connect(self._on_decoration_data)
        self._decoration_loader.start([url])

    def _on_decoration_data(self, data):
        if not data:
            self._header.set_decoration(None)
            return
        try:
            if self._decoration_movie is not None:
                self._decoration_movie.stop()
                self._decoration_movie.deleteLater()
                self._decoration_movie = None
            if self._decoration_buffer is not None:
                self._decoration_buffer.close()
                self._decoration_buffer.deleteLater()
                self._decoration_buffer = None
            buffer = QBuffer(self)
            buffer.setData(QByteArray(data))
            buffer.open(QIODevice.ReadOnly)
            movie = QMovie(buffer)
            movie.setCacheMode(QMovie.CacheAll)
            movie.setScaledSize(QSize(116, 116))
            if movie.isValid() and movie.frameCount() > 1:
                self._decoration_buffer = buffer
                self._decoration_movie = movie
                self._header.set_decoration_movie(movie)
                return
            movie.stop()
            movie.deleteLater()
            buffer.close()
            buffer.deleteLater()
        except Exception:
            pass
        pix = QPixmap()
        if pix.loadFromData(data):
            self._header.set_decoration(pix)

    def _on_decoration_loaded(self, pixmap):
        if pixmap is not None and not pixmap.isNull():
            self._header.set_decoration(pixmap)

    def _on_avatar_loaded(self, pixmap):
        if pixmap is not None and not pixmap.isNull():
            self._header.set_avatar(pixmap)
            self._avatar_loaded_ok = True
            return
        self._avatar_loaded_ok = False
        urls = getattr(self, "_avatar_urls", [])
        next_index = int(getattr(self, "_avatar_candidate_index", 0)) + 1
        if next_index < len(urls):
            self._avatar_candidate_index = next_index
            if self._avatar_loader is None:
                self._avatar_loader = AvatarLoader(urls[next_index], self)
                self._avatar_loader.loaded.connect(self._on_avatar_loaded)
            self._avatar_loader.start(urls[next_index])

    def _on_banner_loaded(self, pixmap):
        if pixmap is not None and not pixmap.isNull():
            self._header.set_banner(pixmap)

    def update_user_profile(self, me):
        if not isinstance(me, dict) or not (me.get("id") or (isinstance(me.get("user"), dict) and me["user"].get("id"))):
            return
        old_urls = list(getattr(self, "_avatar_urls", []))
        self._me = _profile_user(me)
        name = self._me.get("global_name") or self._me.get("username") or "Bot"
        self._display_name.setText(name)
        self._username_label.setText(f"@{self._me.get('username') or 'bot'}")
        if hasattr(self, "_bio_label"):
            self._bio_label.setText(str(self._me.get("bio") or _kr(
                "Bot accounts cannot edit About Me through Discord's supported API.",
                "Discord 공식 봇 API에서는 봇 자기소개를 편집할 수 없습니다."
            )))
        self._avatar_urls = _user_avatar_urls(self._me)
        if self._avatar_urls != old_urls or self._avatar_loader is None or not self._avatar_loaded_ok:
            self._header.set_avatar(placeholder_pixmap(name, 106, rounded=True))
            self._avatar_candidate_index = 0
            self._avatar_loaded_ok = False
            if self._avatar_loader is None:
                self._avatar_loader = AvatarLoader(self._avatar_urls[0] if self._avatar_urls else "", self)
                self._avatar_loader.loaded.connect(self._on_avatar_loaded)
            self._avatar_loader.start(self._avatar_urls[0] if self._avatar_urls else "")
        uid = str(self._me.get("id") or "")
        created = self._created_from_id(uid)
        self._created_label.setText(f"{_kr('Discord account created', 'Discord 계정 생성일')}  ·  {created or '—'}")
        banner_url = _user_banner_url(self._me)
        if banner_url:
            if self._banner_loader is None:
                self._banner_loader = AvatarLoader(banner_url, self)
                self._banner_loader.loaded.connect(self._on_banner_loaded)
            self._banner_loader.start(banner_url)
        else:
            self._header.set_banner(None)
            self._header.set_accent(self._accent_color())
        self._render_badges()
        self._load_decoration(self._me)
        self._initial_username = str(self._me.get("username") or self._initial_username)
        
        
        self._avatar_data_uri = ""
        self._banner_data_uri = ""


    def _render_badges(self):
        while self._badge_layout.count():
            item = self._badge_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        keys = _badge_list(self._me, bool(self._me.get("bot")), None)
        primary = _primary_guild(self._me)
        if not keys and not primary:
            self._badge_row.hide()
            return
        badge_box = _BadgeBox(keys, primary, self._badge_row)
        badge_box.guild_clicked.connect(self.primary_guild_clicked.emit)
        self._badge_layout.addWidget(badge_box)
        self._badge_row.show()

    def _accent_color(self):
        value = self._me.get("accent_color", self._me.get("banner_color"))
        try:
            return f"#{int(value) & 0xFFFFFF:06x}" if value is not None else theme.BRAND
        except (TypeError, ValueError):
            return theme.BRAND

    @staticmethod
    def _created_from_id(user_id):
        try:
            from datetime import datetime, timezone
            epoch_ms = (int(user_id) >> 22) + 1420070400000
            return datetime.fromtimestamp(epoch_ms / 1000, timezone.utc).astimezone().strftime("%Y. %m. %d.")
        except Exception:
            return ""

    @staticmethod
    def _button_css(primary=False, quiet=False):
        if primary:
            return (
                "QPushButton{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,"
                "stop:0 rgba(139,152,255,0.92),stop:1 rgba(78,93,207,0.92));"
                "color:white;border:1px solid rgba(228,235,255,0.28);border-radius:9px;"
                "font-size:9.5pt;font-weight:750;padding:0 13px;}"
                "QPushButton:hover{background:rgba(145,159,255,0.98);border-color:rgba(255,255,255,0.42);}"
            )
        bg = "rgba(255,255,255,0.025)" if quiet else "rgba(255,255,255,0.055)"
        return (
            f"QPushButton{{background:{bg};color:{theme.TXT_NORMAL};"
            "border:1px solid rgba(220,230,255,0.13);border-radius:8px;padding:0 10px;font-size:8.5pt;font-weight:650;}"
            "QPushButton:hover{background:rgba(135,150,255,0.13);border-color:rgba(160,175,255,0.30);color:white;}"
        )

    @staticmethod
    def _style_input(widget):
        widget.setMinimumHeight(36)
        widget.setStyleSheet(
            f"QLineEdit{{background:{theme.BG_INPUT};color:{theme.TXT_NORMAL};"
            f"border:1px solid {theme.DIV_INPUT};border-radius:8px;padding:0 11px;font-size:9.5pt;}}"
            f"QLineEdit:focus{{border-color:{theme.BRAND};}}"
        )

    def _toggle_edit(self):
        shown = not self._editor.isVisible()
        self._editor.setVisible(shown)
        self._edit_btn.setText(_kr("Hide editor", "편집 닫기") if shown else _kr("Edit Profile", "프로필 편집"))
        self.setFixedHeight(760 if shown else 620)

    def _pick_image(self, kind):
        path, _ = QFileDialog.getOpenFileName(
            self, _kr("Choose image", "이미지 선택"), "",
            "Images (*.png *.jpg *.jpeg *.gif *.webp *.apng)"
        )
        if not path:
            return
        try:
            with open(path, "rb") as f:
                raw = f.read()
            if not raw:
                return
            if len(raw) > 10 * 1024 * 1024:
                from PySide6.QtWidgets import QMessageBox
                QMessageBox.warning(self, _kr("Image too large", "이미지가 너무 큽니다"), _kr("Choose an image smaller than 10 MiB.", "10MiB 미만의 이미지를 선택해 주세요."))
                return
            mime = mimetypes.guess_type(path)[0] or "image/png"
            data_uri = f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"
            pix = QPixmap()
            pix.loadFromData(raw)
            if kind == "avatar":
                self._avatar_data_uri = data_uri
                if not pix.isNull():
                    self._header.set_avatar(pix)
            else:
                self._banner_data_uri = data_uri
                if not pix.isNull():
                    self._header.set_banner(pix)
        except OSError:
            return

    def _pick_avatar(self):
        self._pick_image("avatar")

    def _pick_banner(self):
        self._pick_image("banner")

    def is_dirty(self):
        current_name = self._name_input.text().strip()
        return bool(
            current_name != str(self._me.get("username") or "")
            or self._avatar_data_uri
            or self._banner_data_uri
        )

    def reject(self):
        if getattr(self, "_saving", False):
            return
        if self.is_dirty() and not getattr(self, "_allow_close", False):
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Warning)
            box.setWindowTitle(_kr("Unsaved changes", "저장하지 않은 변경 사항"))
            box.setText(_kr(
                "You have unsaved profile changes. Save before closing?",
                "저장하지 않은 프로필 변경 사항이 있습니다. 저장하고 닫을까요?"
            ))
            save = box.addButton(_kr("Save Changes", "변경 사항 저장"), QMessageBox.AcceptRole)
            discard = box.addButton(_kr("Discard", "저장하지 않기"), QMessageBox.DestructiveRole)
            box.addButton(_kr("Cancel", "취소"), QMessageBox.RejectRole)
            box.exec()
            if box.clickedButton() is save:
                self._submit()
                return
            if box.clickedButton() is not discard:
                return
        self._allow_close = True
        super().reject()

    def closeEvent(self, event):
        
        
        if self._allow_close:
            event.accept()
            return
        event.ignore()
        self.reject()

    def _submit(self):
        payload = {}
        new_name = self._name_input.text().strip()
        if new_name and new_name != self._me.get("username", ""):
            payload["username"] = new_name
        if self._avatar_data_uri:
            payload["avatar"] = self._avatar_data_uri
        if self._banner_data_uri:
            payload["banner"] = self._banner_data_uri
        if not payload:
            self._toggle_edit()
            return
        self.set_saving(True)
        self.submitted.emit(payload)

    def set_saving(self, saving: bool):
        saving = bool(saving)
        self._saving = saving
        if hasattr(self, "_save_btn"):
            self._save_btn.setEnabled(not saving)
            self._save_btn.setText(_kr("Saving…", "저장 중…") if saving else _kr("Save profile changes", "프로필 변경 저장"))
        if hasattr(self, "_name_input"):
            self._name_input.setEnabled(not saving)
        if hasattr(self, "_avatar_btn"):
            self._avatar_btn.setEnabled(not saving)
        if hasattr(self, "_banner_btn"):
            self._banner_btn.setEnabled(not saving)

    def save_succeeded(self, profile):
        if isinstance(profile, dict):
            user_data = profile.get("user") if isinstance(profile.get("user"), dict) else profile
            if isinstance(user_data, dict) and user_data.get("id"):
                self.update_user_profile(user_data)
        self._avatar_data_uri = None
        self._banner_data_uri = None
        self._initial_username = str(self._me.get("username") or "")
        self.set_saving(False)
        self._allow_close = True
        self.accept()


def _field_label(text):
    label = QLabel(text)
    label.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;font-size:8pt;font-weight:800;letter-spacing:0.6px;")
    return label

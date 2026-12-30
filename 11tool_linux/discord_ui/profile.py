
from PySide6.QtCore import Qt, QRect, QRectF, Signal, QByteArray, QBuffer, QIODevice, QSize
from PySide6.QtGui import QPainter, QPainterPath, QColor, QBrush, QPixmap, QPen, QFont, QFontMetrics, QLinearGradient, QMovie, QImage
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QWidget, QFrame, QSizePolicy,
)

from . import theme
from . import badges as _badges
from .i18n import t
from .avatar import AvatarLoader, ImageBytesLoader, circular_pixmap, placeholder_pixmap, default_avatar_url


def _badge_list(user: dict, is_bot: bool = False, member: dict = None) -> list:
    user = user if isinstance(user, dict) else {}
    member = member if isinstance(member, dict) else {}
    sources = [user]
    nested = member.get("user")
    if isinstance(nested, dict) and nested is not user:
        sources.append(nested)

    bitfield = 0
    aliases = {
        "staff": "staff", "partner": "partner", "hypesquad": "hypesquad_events",
        "hypesquad_events": "hypesquad_events", "bug_hunter_1": "bug_hunter_1",
        "bug_hunter_2": "bug_hunter_2", "early_supporter": "early_supporter",
        "verified_bot": "verified_bot", "verified_bot_developer": "verified_bot_dev",
        "verified_bot_dev": "verified_bot_dev", "certified_moderator": "certified_moderator",
        "active_developer": "active_developer",
        "hypesquad_house_1": "hs_bravery", "hypesquad_bravery": "hs_bravery",
        "hypesquad_house_2": "hs_brilliance", "hypesquad_brilliance": "hs_brilliance",
        "hypesquad_house_3": "hs_balance", "hypesquad_balance": "hs_balance",
        "bug_hunter_level_1": "bug_hunter_1", "bug_hunter_level_2": "bug_hunter_2",
        "premium_early_supporter": "early_supporter",
        "discord_employee": "staff", "partnered_server_owner": "partner",
        "hypesquad_online_house_1": "hs_bravery",
        "hypesquad_online_house_2": "hs_brilliance",
        "hypesquad_online_house_3": "hs_balance",
        "verified_developer": "verified_bot_dev",
        "early_verified_bot_developer": "verified_bot_dev",
        "moderator_programs_alumni": "certified_moderator",
        "bot_http_interactions": "bot_http_interactions",
    }
    named = set()
    for source in sources:
        for field in ("public_flags", "flags"):
            raw = source.get(field)
            if raw is None:
                continue
            try:
                bitfield |= int(raw)
                continue
            except (TypeError, ValueError, OverflowError):
                pass
            values = ([key for key, enabled in raw.items() if enabled]
                      if isinstance(raw, dict) else raw if isinstance(raw, (list, tuple, set)) else [])
            for value in values:
                key = str(value).strip().lower()
                if key in aliases:
                    named.add(aliases[key])
    keys = set(_badges.decode(bitfield)) | named
    for source in sources:
        try:
            if int(source.get("premium_type") or 0) > 0:
                keys.add("nitro")
        except (TypeError, ValueError):
            pass
    if member.get("premium_since"):
        keys.add("server_booster")
    ordered = list(_badges._ORDER) + ["nitro", "server_booster"]
    return [key for key in ordered if key in keys]


def _primary_guild(user: dict, member: dict = None):
    user = user if isinstance(user, dict) else {}
    member = member if isinstance(member, dict) else {}
    nested = member.get("user") if isinstance(member.get("user"), dict) else {}
    value = user.get("primary_guild") or member.get("primary_guild") or nested.get("primary_guild")
    if not isinstance(value, dict):
        return None
    
    
    if "identity_enabled" in value and value.get("identity_enabled") is not True:
        return None
    gid = str(value.get("identity_guild_id") or value.get("guild_id") or value.get("id") or "").strip()
    badge = str(value.get("badge") or value.get("badge_hash") or "").strip()
    tag = str(value.get("tag") or "").strip()
    if not gid or not (badge or tag):
        return None
    return {"guild_id": gid, "badge": badge, "tag": tag}

def _avatar_decoration_asset(*objects) -> str:
    for obj in objects:
        if not isinstance(obj, dict):
            continue
        data = obj.get("avatar_decoration_data")
        if isinstance(data, dict) and data.get("asset"):
            return str(data.get("asset")).strip()
        legacy = obj.get("avatar_decoration")
        if isinstance(legacy, dict):
            legacy = legacy.get("asset") or legacy.get("url")
        if isinstance(legacy, str) and legacy.strip():
            return legacy.strip()
    return ""




def _norm_presence(member: dict) -> str:
    user = member.get("user", {}) or {}
    p = (member.get("presence") or member.get("status") or user.get("status")
         or ("online" if user.get("bot") else "unknown"))
    p = {"invisible": "offline", "sleep": "idle", "do_not_disturb": "dnd"}.get(str(p).lower(), str(p).lower())
    return p if p in {"online", "idle", "dnd", "offline"} else "unknown"


class _StatusPip(QWidget):
    _SIZE = 28

    def __init__(self, presence: str, parent=None):
        super().__init__(parent)
        self._color = QColor(theme.status_color(presence))
        self._presence = presence
        self.setFixedSize(self._SIZE, self._SIZE)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def set_status(self, presence: str):
        self._presence = str(presence or "unknown").lower()
        self._color = QColor(theme.status_color(self._presence))
        self.update()

    def paintEvent(self, _ev):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        s = self._SIZE
        
        p.setPen(Qt.NoPen); p.setBrush(QColor(theme.BG_POPUP_SOLID))
        p.drawEllipse(0, 0, s, s)
        
        p.setBrush(self._color)
        p.drawEllipse(5, 5, s - 10, s - 10)
        
        if self._presence == "idle":
            p.setBrush(QColor(theme.BG_POPUP_SOLID))
            p.drawEllipse(2, 1, s - 12, s - 12)
        elif self._presence == "dnd":
            p.setBrush(QColor(theme.BG_POPUP_SOLID))
            p.drawRoundedRect(QRectF(7, s / 2 - 2, s - 14, 4), 2, 2)


class _BadgeBox(QWidget):
    guild_clicked = Signal(object)

    def __init__(self, keys=None, primary_guild=None, parent=None):
        super().__init__(parent)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(8, 5, 8, 5)
        self._layout.setSpacing(5)
        self._badge_row = QHBoxLayout()
        self._badge_row.setContentsMargins(0, 0, 0, 0)
        self._badge_row.setSpacing(5)
        self._tag_row = QHBoxLayout()
        self._tag_row.setContentsMargins(0, 0, 0, 0)
        self._tag_row.setSpacing(0)
        self._layout.addLayout(self._badge_row)
        self._layout.addLayout(self._tag_row)
        self._tag_loader = None
        self._tag_badge_label = None
        self._tag_button = None
        self._badge_loaders = []
        self._primary_guild = None
        self.set_badges(keys or [], primary_guild)

    @staticmethod
    def _clear_row(layout):
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def set_badges(self, keys, primary_guild=None):
        self._clear_row(self._badge_row)
        self._clear_row(self._tag_row)
        self._tag_badge_label = None
        self._tag_button = None
        self._badge_loaders = []
        if self._tag_loader is not None:
            try:
                self._tag_loader.loaded.disconnect(self._on_tag_badge_loaded)
            except (RuntimeError, TypeError):
                pass
            self._tag_loader = None

        valid_keys = list(dict.fromkeys(list(keys or [])))[:8]
        for key in valid_keys:
            label = QLabel()
            label.setFixedSize(22, 22)
            label.setAlignment(Qt.AlignCenter)
            label.setPixmap(_badges.badge_pixmap(key, 20))
            label.setToolTip(_badges.label_for(key))
            label.setStyleSheet("background:transparent;border:0;")
            label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            self._badge_row.addWidget(label, 0, Qt.AlignVCenter)
            asset_url = _badges.badge_asset_url(key)
            if asset_url:
                loader = AvatarLoader(asset_url, self)
                loader.loaded.connect(lambda pix, target=label: self._apply_badge_asset(target, pix))
                self._badge_loaders.append(loader)
                loader.start()
        self._badge_row.addStretch(1)
        self._badge_row.setEnabled(bool(valid_keys))

        tag = primary_guild if isinstance(primary_guild, dict) else None
        self._primary_guild = dict(tag) if tag else None
        if tag:
            tag_button = QPushButton()
            tag_button.setCursor(Qt.PointingHandCursor)
            tag_button.setFocusPolicy(Qt.NoFocus)
            raw_tag = str(tag.get("tag") or "SERVER").strip() or "SERVER"
            tag_button.setToolTip(raw_tag + " · Open server information")
            tag_button.setFixedHeight(30)
            tag_button.setMinimumWidth(120)
            tag_button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            tag_button.setStyleSheet(
                "QPushButton{background:rgba(255,255,255,0.055);color:#e9edfa;"
                "border:1px solid rgba(220,230,255,0.16);border-radius:8px;padding:0 8px;text-align:left;}"
                "QPushButton:hover{background:rgba(125,142,255,0.16);"
                "border-color:rgba(170,185,255,0.42);}"
                "QPushButton:pressed{background:rgba(90,105,205,0.20);}"
            )
            tag_layout = QHBoxLayout(tag_button)
            tag_layout.setContentsMargins(5, 1, 9, 1)
            tag_layout.setSpacing(8)
            badge_label = QLabel("✦")
            badge_label.setAlignment(Qt.AlignCenter)
            badge_label.setFixedSize(20, 20)
            badge_label.setStyleSheet("background:transparent;border:0;color:#dbe2ff;font-size:11pt;")
            badge_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            self._tag_badge_label = badge_label
            tag_layout.addWidget(badge_label, 0, Qt.AlignVCenter)
            tag_text = QLabel(raw_tag)
            tag_text.setMinimumWidth(0)
            tag_text.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            tag_text.setToolTip(raw_tag)
            tag_text.setText(QFontMetrics(tag_text.font()).elidedText(
                raw_tag, Qt.TextElideMode.ElideRight, 280
            ))
            tag_text.setStyleSheet(
                "color:#e9edfa;background:transparent;border:0;"
                "font-size:8.5pt;font-weight:850;letter-spacing:0.35px;"
            )
            tag_text.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            tag_layout.addWidget(tag_text, 1)
            tag_button.clicked.connect(lambda _checked=False, data=dict(tag): self.guild_clicked.emit(data))
            self._tag_button = tag_button
            self._tag_row.addWidget(tag_button, 1)

            gid = str(tag.get("guild_id") or "")
            badge_hash = str(tag.get("badge") or "")
            if gid and badge_hash:
                url = f"https://cdn.discordapp.com/guild-tag-badges/{gid}/{badge_hash}.png?size=64"
                self._tag_loader = AvatarLoader(url, self)
                self._tag_loader.loaded.connect(self._on_tag_badge_loaded)
                self._tag_loader.start()

        self._badge_row.setEnabled(bool(valid_keys))
        self.setVisible(bool(valid_keys or tag))
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.adjustSize()

    @staticmethod
    def _apply_badge_asset(target, pix):
        if target is None or pix is None or pix.isNull():
            return
        try:
            target.setPixmap(pix.scaled(20, 20, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        except RuntimeError:
            pass

    def _on_tag_badge_loaded(self, pix):
        target = self._tag_badge_label
        if target is None or pix is None or pix.isNull():
            return
        try:
            target.setText("")
            target.setPixmap(pix.scaled(20, 20, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        except RuntimeError:
            self._tag_badge_label = None

    def paintEvent(self, _ev):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        path = QPainterPath(); path.addRoundedRect(r, 9, 9)
        fill = QLinearGradient(r.topLeft(), r.bottomRight())
        fill.setColorAt(0.0, QColor(46, 55, 76, 245))
        fill.setColorAt(1.0, QColor(13, 18, 28, 248))
        p.fillPath(path, QBrush(fill))
        p.setPen(QPen(QColor(225, 235, 255, 28), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 9, 9)



_CARD_W = 360
_BANNER_H = 88
_AVATAR = 84
_AVATAR_RING = 6   


class ProfilePopup(QDialog):

    message_requested = Signal()
    primary_guild_clicked = Signal(object)

    def __init__(self, member: dict, roles: list, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)

        self._member_data = dict(member or {})
        user = member.get("user", {}) or {}
        if not isinstance(user, dict):
            user = {}
        self._user_data = dict(user)
        self._uid = str(user.get("id") or member.get("user_id") or member.get("id") or "")
        self._name = member.get("nick") or user.get("global_name") or user.get("username") or "User"
        self._username = user.get("username", "")
        self._global = user.get("global_name", "")
        self._is_bot = user.get("bot", False)
        self._accent = self._pick_accent(member, roles)
        self._badge_box = None
        self._banner_loader = None
        self._decoration_loader = None
        self._decoration_buffer = None
        self._decoration_movie = None

        
        role_ids = [str(r) for r in (member.get("roles") or [])]
        role_lookup = {str(r.get("id")): r for r in (roles or [])}
        self._member_roles = [role_lookup[rid] for rid in role_ids
                              if rid in role_lookup and role_lookup[rid].get("name") != "@everyone"]
        self._joined = member.get("joined_at")
        self._created = user.get("created_at") or self._created_at_from_snowflake(self._uid)

        
        self._card = _Card(self)
        self._card.accent = self._accent
        root = QVBoxLayout(self); root.setContentsMargins(14, 14, 14, 14); root.addWidget(self._card)

        cl = QVBoxLayout(self._card)
        cl.setContentsMargins(0, 0, 0, 0); cl.setSpacing(0)

        
        
        banner_spacer = QWidget(); banner_spacer.setFixedHeight(_BANNER_H - 38)
        banner_spacer.setStyleSheet("background:transparent;")
        cl.addWidget(banner_spacer)

        
        av_row = QHBoxLayout(); av_row.setContentsMargins(18, 0, 18, 0); av_row.setSpacing(0)
        self._av_row = av_row
        self._avatar_lbl = QLabel()
        sz = _AVATAR + _AVATAR_RING * 2
        self._avatar_lbl.setFixedSize(sz, sz)
        self._avatar_lbl.setStyleSheet("background:transparent;border:0;margin:0;padding:0;")
        self._avatar_lbl.setToolTip(self._username or self._name)
        self._avatar_lbl.setPixmap(self._ringed(placeholder_pixmap(self._name, _AVATAR, rounded=True)))
        
        presence = _norm_presence(member)
        self._pip = _StatusPip(presence, self._avatar_lbl)
        
        pip_x = _AVATAR_RING + _AVATAR - _StatusPip._SIZE + 2
        pip_y = pip_x
        self._pip.move(pip_x, pip_y)
        self._decoration_lbl = QLabel(self._avatar_lbl)
        self._decoration_lbl.setGeometry(0, 0, sz, sz)
        self._decoration_lbl.setAlignment(Qt.AlignCenter)
        self._decoration_lbl.setStyleSheet("background:transparent;border:0;padding:0;margin:0;")
        self._decoration_lbl.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._decoration_lbl.raise_()
        av_row.addWidget(self._avatar_lbl); av_row.addStretch()
        self._avatar_lbl.raise_()
        self._decoration_lbl.raise_()
        self._pip.raise_()

        
        
        
        badge_keys = _badge_list(user, self._is_bot, self._member_data)
        primary = _primary_guild(user, self._member_data)
        cl.addLayout(av_row)

        
        body = QVBoxLayout(); body.setContentsMargins(20, 6, 20, 18); body.setSpacing(0)

        
        name_lbl = QLabel(self._name)
        name_lbl.setWordWrap(True)
        name_lbl.setStyleSheet(f"color:{theme.TXT_PRIMARY};background:transparent;font-size:17pt;font-weight:800;")
        body.addWidget(name_lbl)
        
        
        username_row = QWidget()
        username_layout = QHBoxLayout(username_row)
        username_layout.setContentsMargins(0, 0, 0, 0)
        username_layout.setSpacing(7)
        uname_lbl = QLabel(self._username or "")
        uname_lbl.setStyleSheet(f"color:{theme.TXT_MUTED};background:transparent;font-size:10pt;")
        username_layout.addWidget(uname_lbl)
        if self._is_bot:
            _verified = bool(int((member.get("user", {}) or {}).get("public_flags") or 0) & (1 << 16))
            bot_chip = QLabel("\u2713 APP" if _verified else "APP")
            bot_chip.setAlignment(Qt.AlignCenter)
            bot_chip.setFixedHeight(16)
            bot_chip.setStyleSheet(
                "QLabel{background:#5865f2;color:#ffffff;"
                "border:0;border-radius:3px;padding:0px 5px;"
                "font-size:7.5pt;font-weight:600;}"
            )
            username_layout.addWidget(bot_chip)
        username_layout.addStretch(1)
        body.addWidget(username_row)
        presence_text = {
            "online": "Online", "idle": "Idle", "dnd": "Do Not Disturb",
            "offline": "Offline", "invisible": "Offline", "unknown": "Presence unavailable",
        }.get(_norm_presence(member), "Presence unavailable")
        status_lbl = QLabel(f"●  {presence_text}")
        status_lbl.setStyleSheet(
            f"color:{theme.status_color(_norm_presence(member))};background:transparent;"
            f"font-size:{theme.FS_SMALL}pt;font-weight:650;padding-top:4px;"
        )
        body.addWidget(status_lbl)
        self._status_label = status_lbl
        self._badge_host = QWidget()
        self._badge_host.setStyleSheet("background:transparent;border:0;")
        self._badge_host_layout = QHBoxLayout(self._badge_host)
        self._badge_host_layout.setContentsMargins(0, 7, 0, 2)
        self._badge_host_layout.setSpacing(0)
        self._badge_box = None
        if badge_keys or primary:
            self._badge_box = _BadgeBox(badge_keys, primary, self._badge_host)
            self._badge_box.guild_clicked.connect(self.primary_guild_clicked)
            self._badge_host_layout.addWidget(self._badge_box, 1)
            self._badge_host.setVisible(True)
        else:
            self._badge_host.setVisible(False)
        body.addWidget(self._badge_host)
        self._body_layout = body
        self._bio_header = None
        self._bio_label = None

        
        
        
        has_info = bool(self._joined) or bool(self._created) or bool(self._member_roles)
        info = _InfoPanel()
        il = QVBoxLayout(info); il.setContentsMargins(14, 12, 14, 12); il.setSpacing(10)

        if has_info:
            body.addSpacing(12)

        if self._joined:
            il.addWidget(self._section(_member_since_label(), self._fmt_date(self._joined)))
        if self._created:
            il.addWidget(self._section(_account_created_label(), self._fmt_date(self._created)))

        if bool(member.get("_is_owner") or member.get("is_owner")):
            owner_chip = QLabel("♛  SERVER OWNER")
            owner_chip.setStyleSheet(
                "color:#f2c66d;background:rgba(242,198,109,0.10);"
                "border:1px solid rgba(242,198,109,0.24);border-radius:8px;"
                "padding:5px 9px;font-size:8pt;font-weight:800;letter-spacing:0.4px;"
            )
            il.addWidget(owner_chip, 0, Qt.AlignLeft)

        if self._member_roles:
            roles_hdr = QLabel(_t_roles())
            roles_hdr.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;font-size:8pt;font-weight:700;letter-spacing:0.6px;")
            il.addWidget(roles_hdr)
            
            chips_html = []
            for r in self._member_roles[:12]:
                col_int = r.get("color", 0) or 0
                dot = f"#{col_int:06x}" if col_int else theme.TXT_MUTED
                nm = (r.get("name") or "role").replace("<", "&lt;").replace(">", "&gt;")
                chips_html.append(
                    f"<span style='background:{theme.BG_RAIL_SOLID};color:{theme.TXT_NORMAL};"
                    f"font-size:8pt;padding:2px 7px;border-radius:9px;'>"
                    f"<span style='color:{dot};'>●</span>&nbsp;{nm}</span>"
                )
            chips = QLabel("&nbsp;".join(chips_html))
            chips.setTextFormat(Qt.RichText); chips.setWordWrap(True)
            chips.setStyleSheet("background:transparent;")
            il.addWidget(chips)

        if has_info:
            body.addWidget(info)
        elif info is not None:
            info.deleteLater()
        body.addSpacing(14)

        
        btn_row = QHBoxLayout(); btn_row.setSpacing(8)
        msg_btn = QPushButton(t("Message"))
        msg_btn.setCursor(Qt.PointingHandCursor); msg_btn.setFixedHeight(38)
        msg_btn.setStyleSheet(
            "QPushButton{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,"
            "stop:0 rgba(132,147,255,0.82),stop:1 rgba(76,91,205,0.78));color:#f7f8ff;"
            "border:1px solid rgba(190,201,255,0.34);border-radius:9px;"
            "font-size:9.5pt;font-weight:750;}"
            "QPushButton:hover{background:rgba(137,152,255,0.94);"
            "border:1px solid rgba(220,228,255,0.55);}"
            "QPushButton:pressed{background:rgba(65,73,132,210);}"
        )
        msg_btn.clicked.connect(self._on_message)
        btn_row.addWidget(msg_btn, 1)
        close_btn = QPushButton(t("Close"))
        close_btn.setCursor(Qt.PointingHandCursor); close_btn.setFixedSize(90, 38)
        close_btn.setStyleSheet(
            f"QPushButton{{background:rgba(255,255,255,0.045);color:{theme.TXT_NORMAL};"
            "border:1px solid rgba(220,230,255,0.13);border-radius:9px;font-size:9.5pt;}"
            "QPushButton:hover{background:rgba(255,255,255,0.10);"
            "border:1px solid rgba(220,230,255,0.24);color:white;}"
        )
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        copy_btn = QPushButton(_copy_id_label())
        copy_btn.setCursor(Qt.PointingHandCursor); copy_btn.setFixedHeight(38)
        copy_btn.setStyleSheet(
            "QPushButton{background:rgba(255,255,255,0.035);color:#cbd3e4;"
            "border:1px solid rgba(220,230,255,0.13);border-radius:9px;font-size:8.5pt;padding:0 10px;}"
            "QPushButton:hover{background:rgba(255,255,255,0.085);color:white;"
            "border-color:rgba(220,230,255,0.25);}"
        )
        copy_btn.clicked.connect(self._copy_user_id)
        btn_row.addWidget(copy_btn)
        body.addLayout(btn_row)

        cl.addLayout(body)

        
        self._card.setFixedWidth(_CARD_W)
        self.adjustSize()

        
        avatar_hash = user.get("avatar"); uid = user.get("id", "")
        if avatar_hash:
            
            ext = "webp" if str(avatar_hash).startswith("a_") else "png"
            url = f"https://cdn.discordapp.com/avatars/{uid}/{avatar_hash}.{ext}?size=160"
        else:
            url = default_avatar_url(uid, user.get("discriminator", "0"))
        self._loader = AvatarLoader(url, self)
        self._loader.loaded.connect(self._on_avatar)
        self._loader.start()
        
        
        self.apply_full_user(user)

    
    def _ringed(self, circ_pix: QPixmap) -> QPixmap:
        sz = _AVATAR + _AVATAR_RING * 2
        out = QPixmap(sz, sz); out.fill(Qt.transparent)
        p = QPainter(out); p.setRenderHint(QPainter.Antialiasing)
        
        p.setPen(Qt.NoPen); p.setBrush(QColor(theme.BG_POPUP_SOLID))
        p.drawEllipse(0, 0, sz, sz)
        
        p.drawPixmap(_AVATAR_RING, _AVATAR_RING, circ_pix)
        p.end()
        return out

    def _on_avatar(self, pix):
        if pix and not pix.isNull():
            self._avatar_lbl.setPixmap(self._ringed(circular_pixmap(pix, _AVATAR)))

    def _section(self, header: str, value: str) -> QWidget:
        w = QWidget(); w.setStyleSheet("background:transparent;")
        v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(2)
        h = QLabel(header)
        h.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;font-size:8pt;font-weight:700;letter-spacing:0.6px;")
        val = QLabel(value)
        val.setStyleSheet(f"color:{theme.TXT_NORMAL};background:transparent;font-size:9.5pt;")
        v.addWidget(h); v.addWidget(val)
        return w

    @staticmethod
    def _created_at_from_snowflake(user_id: str) -> str:
        try:
            from datetime import datetime, timezone
            epoch_ms = ((int(user_id) >> 22) + 1420070400000)
            return datetime.fromtimestamp(epoch_ms / 1000, timezone.utc).isoformat()
        except Exception:
            return ""

    @staticmethod
    def _fmt_date(iso: str) -> str:
        try:
            from datetime import datetime
            d = datetime.fromisoformat(iso.replace("Z", "+00:00"))
            return d.strftime("%Y. %m. %d.")
        except Exception:
            return (iso or "")[:10]

    @staticmethod
    def _pick_accent(member, roles):
        role_lookup = {str(r.get("id")): r for r in (roles or [])}
        best_pos = -1; best = theme.BRAND
        for rid in (member.get("roles") or []):
            r = role_lookup.get(str(rid))
            if r and r.get("color") and r.get("position", 0) > best_pos:
                best_pos = r.get("position", 0); best = f"#{r.get('color'):06x}"
        return best

    def user_id(self):
        return self._uid

    def _load_avatar_decoration(self, asset: str):
        asset = str(asset or "").strip()
        if not asset:
            self._decoration_lbl.clear()
            self._decoration_lbl.hide()
            if self._decoration_movie is not None:
                self._decoration_movie.stop()
            return
        
        
        
        urls = [f"https://cdn.discordapp.com/avatar-decoration-presets/{asset}.png?size=256"]
        if self._decoration_loader is None:
            self._decoration_loader = ImageBytesLoader(urls, self)
            self._decoration_loader.loaded.connect(self._on_avatar_decoration_data)
        self._decoration_lbl.show()
        self._decoration_loader.start(urls)

    def _on_avatar_decoration_data(self, data):
        if not data:
            self._decoration_lbl.clear()
            self._decoration_lbl.hide()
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
            movie.setScaledSize(QSize(self._avatar_lbl.width(), self._avatar_lbl.height()))
            if movie.isValid() and movie.frameCount() != 1:
                self._decoration_buffer = buffer
                self._decoration_movie = movie
                self._decoration_lbl.setMovie(movie)
                movie.start()
                self._decoration_lbl.raise_()
                self._pip.raise_()
                return
            movie.stop()
            movie.deleteLater()
            buffer.close()
            buffer.deleteLater()
        except Exception:
            pass
        pix = QPixmap()
        if pix.loadFromData(data):
            size = self._avatar_lbl.size()
            self._decoration_lbl.setMovie(None)
            self._decoration_lbl.setPixmap(pix.scaled(size, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            self._decoration_lbl.setAlignment(Qt.AlignCenter)
            self._decoration_lbl.raise_()
            self._pip.raise_()

    def apply_presence(self, payload: dict):
        if not isinstance(payload, dict):
            return
        status = str(payload.get("status") or "unknown").lower()
        status = {"invisible": "offline", "sleep": "idle", "do_not_disturb": "dnd"}.get(status, status)
        if status not in {"online", "idle", "dnd", "offline"}:
            status = "unknown"
        text = {
            "online": "Online", "idle": "Idle", "dnd": "Do Not Disturb",
            "offline": "Offline", "unknown": "Presence unavailable",
        }.get(status, "Presence unavailable")
        if getattr(self, "_status_label", None) is not None:
            self._status_label.setText(f"●  {text}")
            self._status_label.setStyleSheet(
                f"color:{theme.status_color(status)};background:transparent;"
                f"font-size:{theme.FS_SMALL}pt;font-weight:650;padding-top:4px;"
            )
        if getattr(self, "_pip", None) is not None:
            self._pip.set_status(status)

    def apply_full_user(self, full_user: dict):
        if not isinstance(full_user, dict):
            return
        nested = full_user.get("user") if isinstance(full_user.get("user"), dict) else None
        enriched = dict(full_user)
        if nested:
            enriched.update(nested)
        self._user_data.update(enriched)
        user = self._user_data

        bio = str(user.get("bio") or user.get("about_me") or self._member_data.get("bio") or "").strip()
        if bio:
            if self._bio_label is None:
                self._bio_header = QLabel(_about_me_label())
                self._bio_header.setStyleSheet(
                    f"color:{theme.TXT_FAINT};background:transparent;font-size:8pt;"
                    "font-weight:800;letter-spacing:0.7px;padding-top:10px;"
                )
                self._bio_label = QLabel()
                self._bio_label.setWordWrap(True)
                self._bio_label.setTextFormat(Qt.PlainText)
                self._bio_label.setStyleSheet(
                    f"color:{theme.TXT_NORMAL};background:transparent;font-size:9pt;"
                    "padding-top:4px;"
                )
                self._body_layout.insertWidget(3, self._bio_header)
                self._body_layout.insertWidget(4, self._bio_label)
            self._bio_label.setText(bio)

        
        
        keys = _badge_list(user, self._is_bot, self._member_data)
        primary = _primary_guild(user, self._member_data)
        if self._badge_box is None and (keys or primary):
            self._badge_box = _BadgeBox(keys, primary, self._badge_host)
            self._badge_box.guild_clicked.connect(self.primary_guild_clicked)
            self._badge_host_layout.addWidget(self._badge_box, 1)
        elif self._badge_box is not None:
            self._badge_box.set_badges(keys, primary)
        self._badge_host.setVisible(bool(keys or primary))

        
        
        decoration = _avatar_decoration_asset(self._member_data, user)
        self._load_avatar_decoration(decoration)

        
        banner_hash = user.get("banner")
        if banner_hash:
            if isinstance(banner_hash, str) and banner_hash.startswith(("https://", "http://")):
                url = banner_hash
            else:
                ext = "webp" if str(banner_hash).startswith("a_") else "png"
                url = f"https://cdn.discordapp.com/banners/{self._uid}/{banner_hash}.{ext}?size=480"
            if self._banner_loader is None:
                self._banner_loader = AvatarLoader(url, self)
                self._banner_loader.loaded.connect(self._on_banner)
            self._banner_loader.start(url)

        accent_color = user.get("accent_color")
        if accent_color is not None:
            try:
                self._card.accent = f"#{int(accent_color) & 0xFFFFFF:06x}"
                self._card.update()
            except (TypeError, ValueError):
                pass
        self.adjustSize()

    def _on_banner(self, pix):
        if pix and not pix.isNull():
            self._card.set_banner(pix)

    def _copy_user_id(self):
        try:
            from PySide6.QtWidgets import QApplication
            app = QApplication.instance()
            if app is not None and self._uid:
                app.clipboard().setText(self._uid)
        except Exception:
            pass

    def _on_message(self):
        self.message_requested.emit()
        self.accept()


def _t_roles():
    from .i18n import current_language
    return "역할" if current_language() == "ko" else "ROLES"


def _member_since_label():
    from .i18n import current_language
    return "서버 가입일" if current_language() == "ko" else "MEMBER SINCE"


def _account_created_label():
    from .i18n import current_language
    return "계정 생성일" if current_language() == "ko" else "DISCORD MEMBER SINCE"


def _about_me_label():
    from .i18n import current_language
    return "자기소개" if current_language() == "ko" else "ABOUT ME"


def _copy_id_label():
    from .i18n import current_language
    return "ID 복사" if current_language() == "ko" else "Copy ID"


class _Card(QWidget):
    accent = theme.BRAND
    _banner_pix = None

    def set_banner(self, pix):
        self._banner_pix = pix
        self.update()

    def paintEvent(self, _ev):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        radius = 14.0
        path = QPainterPath(); path.addRoundedRect(r, radius, radius)
        p.setClipPath(path)
        
        body_fill = QLinearGradient(r.topLeft(), r.bottomRight())
        body_fill.setColorAt(0.0, QColor(30, 37, 53, 248))
        body_fill.setColorAt(0.42, QColor(17, 22, 33, 250))
        body_fill.setColorAt(1.0, QColor(10, 14, 22, 252))
        p.fillRect(r, QBrush(body_fill))
        
        banner = QRectF(r.left(), r.top(), r.width(), float(_BANNER_H))
        if self._banner_pix is not None and not self._banner_pix.isNull():
            bw = max(1, int(banner.width()))
            bh = max(1, int(banner.height()))
            scaled = self._banner_pix.scaled(
                bw, bh, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            
            
            p.save()
            p.setClipRect(banner.toRect(), Qt.IntersectClip)
            dx = int(banner.left() + (bw - scaled.width()) / 2)
            dy = int(banner.top() + (bh - scaled.height()) / 2)
            p.drawPixmap(dx, dy, scaled)
            p.restore()
        else:
            p.fillRect(banner, QColor(self.accent))
            p.fillRect(QRectF(r.left(), r.top(), r.width(), 2.0), QColor(255, 255, 255, 40))
        p.setClipping(False)
        rim = QLinearGradient(r.topLeft(), r.bottomRight())
        rim.setColorAt(0.0, QColor(235, 242, 255, 74))
        rim.setColorAt(0.42, QColor(160, 175, 215, 26))
        rim.setColorAt(1.0, QColor(235, 242, 255, 52))
        p.setPen(QPen(QBrush(rim), 1.1)); p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r, radius, radius)


class _InfoPanel(QWidget):
    def paintEvent(self, _ev):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        path = QPainterPath(); path.addRoundedRect(r, 8, 8)
        p.fillPath(path, QColor(theme.BG_RAIL_SOLID))


class GuildInfoDialog(QDialog):
    def __init__(self, tag_data=None, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(430, 330)
        self._tag_data = dict(tag_data or {})
        self._icon_loader = None
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        card = QFrame(self)
        card.setObjectName("guildInfoGlassCard")
        card.setStyleSheet(
            "QFrame#guildInfoGlassCard{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,"
            "stop:0 rgba(38,46,65,0.99),stop:0.38 rgba(17,22,33,0.99),"
            "stop:1 rgba(7,10,17,0.99));border:1px solid rgba(225,235,255,0.17);border-radius:16px;}"
        )
        root.addWidget(card)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(11)
        top = QHBoxLayout()
        self._icon = QLabel("◆")
        self._icon.setFixedSize(56, 56)
        self._icon.setAlignment(Qt.AlignCenter)
        self._icon.setStyleSheet("background:rgba(255,255,255,0.06);border:1px solid rgba(220,230,255,0.12);border-radius:16px;color:#dbe2ff;font-size:20pt;")
        top.addWidget(self._icon)
        self._tag_badge = QLabel("✦")
        self._tag_badge.setFixedSize(28, 28)
        self._tag_badge.setAlignment(Qt.AlignCenter)
        self._tag_badge.setStyleSheet(
            "background:rgba(255,255,255,0.045);color:#dbe2ff;"
            "border:1px solid rgba(220,230,255,0.12);border-radius:8px;font-size:11pt;"
        )
        self._tag_badge.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        top.addWidget(self._tag_badge, 0, Qt.AlignVCenter)
        self._tag_badge_loader = None
        tag_gid = str(self._tag_data.get("guild_id") or "")
        tag_hash = str(self._tag_data.get("badge") or "")
        if tag_gid and tag_hash:
            tag_url = f"https://cdn.discordapp.com/guild-tag-badges/{tag_gid}/{tag_hash}.png?size=64"
            self._tag_badge_loader = AvatarLoader(tag_url, self)
            self._tag_badge_loader.loaded.connect(self._on_tag_badge)
            self._tag_badge_loader.start()
        title_col = QVBoxLayout()
        self._name = QLabel("Server information")
        self._name.setWordWrap(True)
        self._name.setStyleSheet(f"color:{theme.TXT_PRIMARY};background:transparent;font-size:16pt;font-weight:850;")
        self._tag = QLabel(str(self._tag_data.get("tag") or "SERVER"))
        self._tag.setStyleSheet("color:#dce3ff;background:rgba(112,128,255,0.13);border:1px solid rgba(160,174,255,0.26);border-radius:7px;padding:3px 8px;font-size:8pt;font-weight:850;letter-spacing:0.5px;")
        title_col.addWidget(self._name)
        title_col.addWidget(self._tag, 0, Qt.AlignLeft)
        top.addLayout(title_col, 1)
        layout.addLayout(top)
        self._description = QLabel("Loading server details…")
        self._description.setWordWrap(True)
        self._description.setStyleSheet(f"color:{theme.TXT_NORMAL};background:rgba(255,255,255,0.035);border:1px solid rgba(220,230,255,0.08);border-radius:10px;padding:11px;font-size:9pt;")
        layout.addWidget(self._description)
        self._stats = QLabel("")
        self._stats.setWordWrap(True)
        self._stats.setStyleSheet(f"color:{theme.TXT_MUTED};background:transparent;font-size:8.5pt;")
        layout.addWidget(self._stats)
        self._id = QLabel(f"ID  {self._tag_data.get('guild_id') or '—'}")
        self._id.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self._id.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;font-size:8pt;")
        layout.addWidget(self._id)
        buttons = QHBoxLayout()
        buttons.addStretch()
        close = QPushButton("Close" if not _is_korean() else "닫기")
        close.setCursor(Qt.PointingHandCursor)
        close.setFixedSize(88, 34)
        close.setStyleSheet(
            f"QPushButton{{background:rgba(255,255,255,0.055);color:{theme.TXT_NORMAL};"
            "border:1px solid rgba(220,230,255,0.14);border-radius:8px;font-weight:650;}"
            "QPushButton:hover{background:rgba(255,255,255,0.10);color:white;}"
        )
        close.clicked.connect(self.accept)
        buttons.addWidget(close)
        layout.addLayout(buttons)

    def apply_guild(self, guild):
        if not isinstance(guild, dict):
            return
        name = str(guild.get("name") or "Server")
        self._name.setText(name)
        profile_data = guild.get("profile") if isinstance(guild.get("profile"), dict) else {}
        self._tag.setText(str(self._tag_data.get("tag") or profile_data.get("tag") or "SERVER"))
        desc = str(guild.get("description") or "No server description is available.")
        if guild.get("_is_preview"):
            desc = (desc + "\n\nPreview information from a discoverable server.").strip()
        self._description.setText(desc)
        member_count = guild.get("approximate_member_count") or guild.get("member_count")
        online_count = guild.get("approximate_presence_count")
        boost = guild.get("premium_tier")
        rows = []
        if member_count is not None:
            rows.append(f"Members  ·  {member_count:,}")
        if online_count is not None:
            rows.append(f"Online  ·  {online_count:,}")
        if boost is not None:
            rows.append(f"Boost level  ·  {boost}")
        if guild.get("verification_level") is not None:
            rows.append(f"Verification level  ·  {guild.get('verification_level')}")
        features = guild.get("features") or []
        if features:
            rows.append("Features  ·  " + ", ".join(str(x).replace("_", " ").title() for x in features[:5]))
        self._stats.setText("\n".join(rows) if rows else "Some server details are not available to this bot.")
        icon_hash = guild.get("icon")
        gid = str(guild.get("id") or self._tag_data.get("guild_id") or "")
        if icon_hash and gid:
            ext = "webp" if str(icon_hash).startswith("a_") else "png"
            url = f"https://cdn.discordapp.com/icons/{gid}/{icon_hash}.{ext}?size=128"
            if self._icon_loader is None:
                self._icon_loader = AvatarLoader(url, self)
                self._icon_loader.loaded.connect(self._on_icon)
            self._icon_loader.start(url)

    def _on_icon(self, pix):
        if pix is not None and not pix.isNull():
            self._icon.setText("")
            self._icon.setPixmap(pix.scaled(56, 56, Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def _on_tag_badge(self, pix):
        if pix is not None and not pix.isNull():
            self._tag_badge.setText("")
            self._tag_badge.setPixmap(pix.scaled(22, 22, Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def set_unavailable(self, detail=""):
        message = detail or "The bot cannot read this server's details. The tag and server ID are still available."
        self._description.setText(message)
        self._stats.setText("Some server details are unavailable to this bot.")


def _is_korean():
    from .i18n import current_language
    return current_language() == "ko"


from PySide6.QtCore import Qt, Signal, QRect, QSize, QTimer
from PySide6.QtGui import QPainter, QColor, QIcon
from PySide6.QtWidgets import (
    QFrame, QVBoxLayout, QHBoxLayout, QWidget, QScrollArea, QLabel,
    QSizePolicy, QMenu, QPushButton,
)

from . import theme
from . import icons
from . import badges as _badges
from .i18n import t as _t
from .avatar import AvatarLoader, circular_pixmap, placeholder_pixmap, default_avatar_url

import html as _html_mod

_CROWN_URI = icons.crown_svg_uri("#f0b232", 13)


_BADGE_URI_CACHE = {}


def _badge_uri(key: str, size: int = 13) -> str:
    ck = (key, size)
    hit = _BADGE_URI_CACHE.get(ck)
    if hit is not None:
        return hit
    uri = ""
    try:
        from PySide6.QtCore import QByteArray, QBuffer, QIODevice
        import base64 as _b64
        pm = _badges.badge_pixmap(key, size)
        if pm is not None and not pm.isNull():
            ba = QByteArray()
            buf = QBuffer(ba)
            buf.open(QIODevice.WriteOnly)
            pm.save(buf, "PNG")
            buf.close()
            uri = "data:image/png;base64," + _b64.b64encode(bytes(ba)).decode("ascii")
    except Exception:
        uri = ""
    _BADGE_URI_CACHE[ck] = uri
    return uri


def _html_escape(s: str) -> str:
    return _html_mod.escape(s or "")


def _highest_role_color(member: dict, roles_by_id: dict) -> str | None:
    best_pos = -1
    best_color = None
    for rid in member.get("roles", []) or []:
        r = roles_by_id.get(str(rid))
        if not r:
            continue
        col = r.get("color", 0)
        pos = r.get("position", 0)
        if col and pos > best_pos:
            best_pos = pos
            best_color = f"#{col:06x}"
    return best_color


def _app_tag_text(verified=False):
    return ("\u2713 APP" if verified else "APP")


class _StatusDot(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._color = QColor(theme.STATUS_UNKNOWN if hasattr(theme, "STATUS_UNKNOWN") else "#7b8190")
        self.setFixedSize(12, 12)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    def set_status(self, presence: str):
        self._color = QColor(theme.status_color(presence))
        self.update()

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        
        p.setBrush(QColor(theme.BG_SIDEBAR)); p.setPen(Qt.NoPen)
        p.drawEllipse(0, 0, 12, 12)
        p.setBrush(self._color)
        p.drawEllipse(2, 2, 8, 8)


class _MemberRow(QWidget):
    clicked = Signal(object)  
    action_requested = Signal(str, object)

    def __init__(self, member: dict, roles_by_id: dict, owner_id: str = "", guild_id: str = "", parent=None):
        super().__init__(parent)
        self.member = member
        self.setMinimumHeight(theme.ROW_H_MEMBER)
        self.setAttribute(Qt.WA_StyledBackground)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, False)
        self.setFocusPolicy(Qt.NoFocus)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.NoFocus)
        self._hover = False
        user = member.get("user", {}) or {}
        name = member.get("nick") or user.get("global_name") or user.get("username") or "?"
        is_bot = user.get("bot", False)
        verified_bot = bool(is_bot and (int(user.get("public_flags") or 0) & (1 << 16)))
        public_flags = int(user.get("public_flags") or 0)
        is_owner = bool(owner_id) and str(user.get("id")) == str(owner_id)
        if is_owner:
            self.member["_is_owner"] = True
        color = _highest_role_color(member, roles_by_id) or (
            theme.BRAND if is_bot else theme.TXT_NORMAL
        )
        self.setMinimumHeight(theme.ROW_H_MEMBER)
        lay = QHBoxLayout(self); lay.setContentsMargins(9, 3, 9, 3); lay.setSpacing(11)

        
        wrap = QWidget(); wrap.setFixedSize(34, 34)
        self._avatar_lbl = QLabel(wrap)
        self._avatar_lbl.setFixedSize(32, 32); self._avatar_lbl.move(0, 1)
        self._avatar_lbl.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._avatar_lbl.setPixmap(placeholder_pixmap(name, 32, rounded=True))
        self._status = _StatusDot(wrap)
        self._status.move(20, 20)
        self._status.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        presence = (member.get("presence") or member.get("status") or
                    user.get("status") or ("online" if is_bot else "unknown"))
        if isinstance(presence, dict):
            presence = presence.get("status") or presence.get("presence") or "unknown"
        presence = str(presence or "unknown").strip().lower()
        presence = {"invisible": "offline", "sleep": "idle", "do_not_disturb": "dnd"}.get(presence, presence)
        if presence not in {"online", "idle", "dnd", "offline"}:
            presence = "unknown"
        self._status.set_status(presence)
        self.setToolTip({"online": "Online", "idle": "Idle", "dnd": "Do Not Disturb", "offline": "Offline", "unknown": "Presence unavailable"}.get(presence, presence))
        wrap.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        lay.addWidget(wrap)

        
        self._name_text = name
        self._name_color = color
        self._is_bot = is_bot
        self._verified_bot = verified_bot
        self._badge_keys = _badges.decode(public_flags) if public_flags else []
        self._is_owner = is_owner
        self._name_lbl = QLabel()
        self._name_lbl.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._name_lbl.setFocusPolicy(Qt.NoFocus)
        self._name_lbl.setTextFormat(Qt.RichText)
        self._name_lbl.setStyleSheet(f"background:transparent;font-size:{theme.FS_BODY}pt;")
        self._render_name()
        lay.addWidget(self._name_lbl, 1)

        
        
        uid = str(user.get("id") or member.get("user_id") or "")
        guild_avatar = member.get("avatar")
        user_avatar = user.get("avatar")
        self._avatar_fallback_url = ""
        self._avatar_fallback_used = False
        if guild_avatar and guild_id and uid:
            ext = "webp" if str(guild_avatar).startswith("a_") else "png"
            url = f"https://cdn.discordapp.com/guilds/{guild_id}/users/{uid}/avatars/{guild_avatar}.{ext}?size=64"
            if user_avatar:
                user_ext = "webp" if str(user_avatar).startswith("a_") else "png"
                self._avatar_fallback_url = f"https://cdn.discordapp.com/avatars/{uid}/{user_avatar}.{user_ext}?size=64"
            else:
                self._avatar_fallback_url = default_avatar_url(uid, user.get("discriminator", "0")) if uid else ""
        elif user_avatar and uid:
            ext = "webp" if str(user_avatar).startswith("a_") else "png"
            url = f"https://cdn.discordapp.com/avatars/{uid}/{user_avatar}.{ext}?size=64"
        else:
            url = default_avatar_url(uid, user.get("discriminator", "0")) if uid else ""
        self._loader = AvatarLoader(url, self) if url else None
        if self._loader:
            self._loader.loaded.connect(self._on_avatar)
            self._loader.start()

    def _render_name(self):
        name_html = _html_escape(self._name_text)
        suffix = ""
        if self._is_bot:
            
            suffix += (
                f" <span style='background-color:#5865f2;color:#ffffff;"
                f"border:0;font-size:7pt;font-weight:600;"
                f"padding:0px 4px;border-radius:3px;'>{_app_tag_text(self._verified_bot)}</span>"
            )
        if self._is_owner:
            
            suffix += (
                f" <img src='{_CROWN_URI}' width='13' height='13' style='vertical-align:middle;'/>"
                f" <span style='color:#f2c66d;font-size:6pt;font-weight:850;letter-spacing:0.4px;'>OWNER</span>"
            )
        for _bk in (self._badge_keys or [])[:5]:
            _uri = _badge_uri(_bk)
            if _uri:
                suffix += (f" <img src='{_uri}' width='13' height='13'"
                           f" style='vertical-align:middle;'/>")
        weight = "600" if self._is_bot else "500"
        self._name_lbl.setText(
            f"<span style='color:{self._name_color};font-weight:{weight}'>{name_html}</span> {suffix}"
        )

    def mark_owner(self):
        self._is_owner = True
        self.setToolTip("Server Owner")
        self._render_name()

    def _on_avatar(self, pix):
        if pix and not pix.isNull():
            self._avatar_lbl.setPixmap(circular_pixmap(pix, 32))
            return
        if self._avatar_fallback_url and not self._avatar_fallback_used:
            self._avatar_fallback_used = True
            self._loader.start(self._avatar_fallback_url)

    def enterEvent(self, _):
        self._hover = True
        self.setStyleSheet(
            "_MemberRow{background:rgba(180,195,230,0.085);"
            "border:1px solid rgba(220,230,255,0.055);border-radius:8px;}"
        )

    def leaveEvent(self, _):
        self._hover = False
        self.setStyleSheet("")

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self.clicked.emit(self.member)
            ev.accept()
            return
        elif ev.button() == Qt.RightButton:
            menu = QMenu(self)
            menu.setStyleSheet(
                f"QMenu{{background:{theme.BG_POPUP};color:{theme.TXT_NORMAL};padding:5px;}}"
                f"QMenu::item{{padding:7px 28px 7px 10px;border-radius:4px;}}"
                f"QMenu::item:selected{{background:{theme.BG_SELECTED};color:{theme.TXT_PRIMARY};}}"
            )
            for key, label in (("profile", "View Profile"), ("dm", "Message"),
                               ("timeout", "Timeout"), ("kick", "Kick"), ("ban", "Ban")):
                action = menu.addAction(_t(label))
                action.triggered.connect(lambda _=False, k=key: self.action_requested.emit(k, self.member))
            menu.exec(self.mapToGlobal(ev.pos()))
            ev.accept()
            return
        super().mousePressEvent(ev)


class MemberPanel(QFrame):
    member_clicked = Signal(object)
    member_action_requested = Signal(str, object)
    refresh_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("discordMembers")
        self.setMinimumWidth(theme.MEMBER_MIN)
        self.setMaximumWidth(theme.MEMBER_MAX)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        self.setStyleSheet(
            "QFrame#discordMembers{"
            "background:qlineargradient(x1:0,y1:0,x2:0.8,y2:1,"
            "stop:0 rgba(32,39,55,0.89),stop:0.18 rgba(13,17,26,0.94),"
            "stop:1 rgba(7,10,17,0.97));"
            "border:1px solid rgba(220,230,255,0.12);border-radius:12px;}"
        )
        root = QVBoxLayout(self); root.setContentsMargins(0, 12, 0, 10); root.setSpacing(4)

        hdr = QFrame(); hdr.setStyleSheet("background:transparent;")
        hh = QHBoxLayout(hdr); hh.setContentsMargins(14, 0, 10, 5); hh.setSpacing(6)
        title = QLabel(_t("Members"))
        title.setStyleSheet(
            f"color:{theme.TXT_PRIMARY};background:transparent;"
            f"font-size:{theme.FS_BODY}pt;font-weight:700;"
        )
        hh.addWidget(title, 1)
        reload_btn = QPushButton()
        reload_btn.setIcon(QIcon(icons.refresh_icon(15, theme.TXT_MUTED)))
        reload_btn.setIconSize(QSize(15, 15)); reload_btn.setFixedSize(28, 28)
        reload_btn.setToolTip(_t("Refresh members")); reload_btn.setCursor(Qt.PointingHandCursor)
        reload_btn.setStyleSheet(
            "QPushButton{background:rgba(255,255,255,0.035);border:1px solid rgba(220,230,255,0.08);border-radius:8px;}"
            "QPushButton:hover{background:rgba(140,155,255,0.15);border-color:rgba(160,175,255,0.25);}"
        )
        reload_btn.clicked.connect(self.refresh_requested)
        hh.addWidget(reload_btn)
        root.addWidget(hdr)
        self._count = QLabel("—")
        self._count.setStyleSheet(
            f"color:{theme.TXT_FAINT};background:transparent;"
            f"font-size:{theme.FS_TINY}pt;padding:0 15px 7px 15px;"
        )
        root.addWidget(self._count)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True); self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._scroll.setStyleSheet(
            "QScrollArea{background:transparent;border:0;}"
            "QScrollBar:vertical{background:transparent;width:6px;margin:4px 1px;}"
            "QScrollBar::handle:vertical{background:rgba(164,178,212,0.28);border-radius:3px;min-height:28px;}"
            "QScrollBar::handle:vertical:hover{background:rgba(190,202,232,0.48);}"
            "QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0px;}"
        )
        inner = QWidget(); inner.setStyleSheet("background:transparent;")
        self._lay = QVBoxLayout(inner); self._lay.setContentsMargins(9, 2, 9, 12)
        self._lay.setSpacing(3); self._lay.setAlignment(Qt.AlignTop)
        self._scroll.setWidget(inner)
        root.addWidget(self._scroll, 1)

    
    def show_loading(self, message: str = "Loading members…"):
        self._clear()
        self._count.setText("—")
        lbl = QLabel(_t(message))
        lbl.setAlignment(Qt.AlignCenter)
        lbl.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;border:0;padding:20px 14px;font-size:{theme.FS_SMALL}pt;")
        self._lay.addWidget(lbl)

    def set_members(self, members: list, roles: list, owner_id: str = "", guild_id: str = ""):
        old_scroll = self._scroll.verticalScrollBar().value()
        self._clear()
        self._owner_id = str(owner_id or "")
        self._guild_id = str(guild_id or "")
        normalized = []
        seen_ids = set()
        for member in (members or []):
            user = member.get("user", {}) or {}
            uid = str(user.get("id") or member.get("user_id") or "")
            if uid and uid not in seen_ids:
                seen_ids.add(uid)
                normalized.append(member)
        members = normalized
        roles_by_id = {str(r.get("id")): r for r in (roles or [])}
        if not members:
            self._count.setText("0 members")
            empty = QLabel(_t("No members to show.\nEnable the SERVER MEMBERS intent to list members."))
            empty.setWordWrap(True); empty.setAlignment(Qt.AlignCenter)
            empty.setStyleSheet(f"color:{theme.TXT_FAINT};padding:20px 14px;background:transparent;font-size:{theme.FS_SMALL}pt;")
            self._lay.addWidget(empty)
            QTimer.singleShot(0, lambda value=old_scroll: self._scroll.verticalScrollBar().setValue(value))
            return

        hoist_roles = sorted(
            [r for r in (roles or []) if r.get("hoist")],
            key=lambda r: -(r.get("position", 0))
        )
        def assign_role(member):
            mrole_ids = {str(x) for x in (member.get("roles") or [])}
            for r in hoist_roles:
                if str(r.get("id")) in mrole_ids:
                    return r.get("name") or "Members"
            return None

        def _name_key(x):
            u = x.get("user", {})
            return (u.get("global_name") or u.get("username") or "").lower()

        
        
        
        
        
        def _presence_of(m):
            u = m.get("user", {}) or {}
            p = m.get("presence") or m.get("status") or u.get("status")
            if not p:
                return None
            normalized = {"invisible": "offline", "sleep": "idle", "do_not_disturb": "dnd"}.get(str(p).lower(), str(p).lower())
            return normalized if normalized in {"online", "idle", "dnd", "offline"} else None

        has_presence = any(_presence_of(m) is not None for m in members)
        total = len(members)

        if not has_presence:
            
            self._count.setText(f"{total} {_t('members')}")
            assigned = set()
            for r in hoist_roles:
                name = r.get("name") or "Members"
                ms = [m for m in members if name == assign_role(m)]
                
                ms = [m for m in ms if id(m) not in assigned]
                if not ms:
                    continue
                for m in ms:
                    assigned.add(id(m))
                self._add_header(f"{name} — {len(ms)}")
                for m in sorted(ms, key=_name_key):
                    self._add_row(m, roles_by_id)
            rest = [m for m in members if id(m) not in assigned]
            if rest:
                self._add_header(f"{_t('Members')} — {len(rest)}")
                for m in sorted(rest, key=_name_key):
                    self._add_row(m, roles_by_id)
            QTimer.singleShot(0, lambda value=old_scroll: self._scroll.verticalScrollBar().setValue(value))
            return

        
        hoist_groups: dict = {}
        online_plain: list = []
        offline_members: list = []
        for m in members:
            presence = _presence_of(m) or "offline"
            if presence == "offline":
                offline_members.append(m)
                continue
            rolename = assign_role(m)
            if rolename:
                hoist_groups.setdefault(rolename, []).append(m)
            else:
                online_plain.append(m)

        online_total = sum(len(v) for v in hoist_groups.values()) + len(online_plain)
        self._count.setText(f"{total} {_t('members')}   ·   {online_total} {_t('online')}")

        for r in hoist_roles:
            name = r.get("name") or "Members"
            ms = hoist_groups.get(name)
            if not ms:
                continue
            self._add_header(f"{name} — {len(ms)}")
            for m in sorted(ms, key=_name_key):
                self._add_row(m, roles_by_id)
        if online_plain:
            self._add_header(f"{_t('Online')} — {len(online_plain)}")
            for m in sorted(online_plain, key=_name_key):
                self._add_row(m, roles_by_id)
        if offline_members:
            self._add_header(f"{_t('Offline')} — {len(offline_members)}")
            for m in sorted(offline_members, key=_name_key):
                self._add_row(m, roles_by_id)

        
        QTimer.singleShot(0, lambda value=old_scroll: self._scroll.verticalScrollBar().setValue(value))

    def update_presence(self, user_id: str, presence: str):
        user_id = str(user_id or "")
        for i in range(self._lay.count()):
            w = self._lay.itemAt(i).widget()
            if isinstance(w, _MemberRow):
                uid = str((w.member.get("user", {}) or {}).get("id") or w.member.get("user_id") or "")
                if uid == user_id:
                    normalized = str(presence or "unknown").lower()
                    normalized = {"invisible": "offline", "sleep": "idle", "do_not_disturb": "dnd"}.get(normalized, normalized)
                    old = str(w.member.get("presence") or "unknown").lower()
                    w.member["presence"] = normalized
                    w._status.set_status(normalized)
                    w.setToolTip({"online": "Online", "idle": "Idle", "dnd": "Do Not Disturb", "offline": "Offline", "unknown": "Presence unavailable"}.get(normalized, normalized))
                    return old != normalized
        return False

    def apply_owner(self, owner_id: str):
        owner_id = str(owner_id or "")
        if not owner_id or owner_id == getattr(self, "_owner_id", ""):
            return
        self._owner_id = owner_id
        
        for i in range(self._lay.count()):
            w = self._lay.itemAt(i).widget()
            if isinstance(w, _MemberRow):
                uid = str((w.member.get("user", {}) or {}).get("id"))
                if uid == owner_id:
                    w.member["_is_owner"] = True
                    w.mark_owner()
                    break

    def _add_header(self, text):
        lbl = QLabel(text)
        lbl.setStyleSheet(
            f"color:{theme.TXT_FAINT};background:transparent;"
            f"font-size:{theme.FS_TINY}pt;font-weight:800;letter-spacing:0.9px;"
            f"padding:12px 11px 4px 11px;"
        )
        self._lay.addWidget(lbl)

    def _add_row(self, member, roles_by_id):
        row = _MemberRow(
            member, roles_by_id,
            owner_id=getattr(self, "_owner_id", ""),
            guild_id=getattr(self, "_guild_id", ""),
        )
        row.clicked.connect(self.member_clicked.emit)
        row.action_requested.connect(self.member_action_requested.emit)
        self._lay.addWidget(row)

    def _clear(self):
        while self._lay.count():
            it = self._lay.takeAt(0)
            if it:
                widget = it.widget()
                if widget is not None:
                    widget.setParent(None)
                    widget.deleteLater()

    def show_error(self, msg: str):
        self._clear()
        self._count.setText("—")
        lbl = QLabel(msg)
        lbl.setWordWrap(True); lbl.setAlignment(Qt.AlignCenter)
        lbl.setStyleSheet(f"color:{theme.WARN};padding:20px 14px;background:transparent;font-size:{theme.FS_SMALL}pt;")
        self._lay.addWidget(lbl)

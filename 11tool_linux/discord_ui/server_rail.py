
from PySide6.QtCore import Qt, Signal, QRect, QPointF, QSize
from PySide6.QtGui import QPainter, QPainterPath, QColor, QPen, QBrush, QPixmap, QIcon
from PySide6.QtWidgets import (
    QFrame, QVBoxLayout, QWidget, QScrollArea, QAbstractButton, QPushButton,
)

from . import theme
from . import icons
from .avatar import AvatarLoader, circular_pixmap, placeholder_pixmap


class _GuildIcon(QAbstractButton):
    def __init__(self, guild: dict, parent=None):
        super().__init__(parent)
        self.guild = guild
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(theme.RAIL_W - 16, 48)
        self.setToolTip(guild.get("name", "server"))
        
        
        self._pix: QPixmap | None = icons.server_placeholder_icon(guild.get("name", "?"), 48)
        self._hover = False
        self._unread = 0
        
        gid = guild.get("id")
        icon_hash = guild.get("icon")
        if gid and icon_hash:
            
            if str(icon_hash).startswith(("https://", "http://")):
                url = str(icon_hash)
            else:
                ext = "webp" if str(icon_hash).startswith("a_") else "png"
                url = f"https://cdn.discordapp.com/icons/{gid}/{icon_hash}.{ext}?size=96"
            self._loader = AvatarLoader(url, self)
            self._loader.loaded.connect(self._on_icon)
            self._loader.start()
        

    def set_unread(self, n: int):
        if n != self._unread:
            self._unread = int(n or 0)
            self.update()

    
    def enterEvent(self, _ev):
        self._hover = True; self.update()

    def leaveEvent(self, _ev):
        self._hover = False; self.update()

    def _on_icon(self, pix):
        if pix and not pix.isNull():
            
            
            scaled = pix.scaled(48, 48, Qt.KeepAspectRatioByExpanding,
                               Qt.SmoothTransformation)
            sx = max(0, (scaled.width() - 48) // 2)
            sy = max(0, (scaled.height() - 48) // 2)
            self._pix = scaled.copy(sx, sy, 48, 48)
            self.update()

    
    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = theme.R_ICON_HOVER if (self.isChecked() or self._hover) else theme.R_ICON_IDLE
        rect = QRect((self.width() - 48) // 2, (self.height() - 48) // 2, 48, 48)
        path = QPainterPath(); path.addRoundedRect(rect, r, r); p.setClipPath(path)
        if self._pix:
            x = rect.x() + (rect.width() - self._pix.width()) // 2
            y = rect.y() + (rect.height() - self._pix.height()) // 2
            p.drawPixmap(x, y, self._pix)
        else:
            p.fillRect(rect, QColor(theme.BG_SELECTED))
        p.setClipping(False)

        
        marker_h = 40 if self.isChecked() else (20 if self._hover else 8) if self._unread else 0
        if self.isChecked() or self._hover or self._unread > 0:
            marker_y = (48 - marker_h) // 2
            p.setBrush(QBrush(QColor("#ffffff")))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(QRect(-4, marker_y, 8, marker_h), 4, 4)

        
        if self._unread > 0:
            txt = str(self._unread) if self._unread < 100 else "99+"
            w = max(18, 8 * len(txt) + 8)
            bx = rect.right() - w + 2
            by = rect.bottom() - 16
            p.setBrush(QBrush(QColor(theme.DANGER)))
            p.setPen(QPen(QColor(theme.BG_RAIL), 2))
            p.drawRoundedRect(QRect(bx, by, w, 16), 8, 8)
            p.setPen(QColor("#ffffff"))
            f = p.font(); f.setBold(True); f.setPointSize(8); p.setFont(f)
            p.drawText(QRect(bx, by, w, 16), Qt.AlignCenter, txt)


class _HomeButton(QPushButton):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._home_pix = icons.discord_home_image_icon(44)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._home_pix and not self._home_pix.isNull():
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            side = min(44, self.width() - 4, self.height() - 4)
            x = (self.width() - side) // 2
            y = (self.height() - side) // 2
            clip = QPainterPath()
            clip.addRoundedRect(QRect(x, y, side, side), theme.R_ICON_HOVER, theme.R_ICON_HOVER)
            p.setClipPath(clip)
            p.drawPixmap(QRect(x, y, side, side), self._home_pix)
            p.end()


class ServerRail(QFrame):
    dm_clicked = Signal()
    guild_clicked = Signal(object)  

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("discordServerRail")
        self.setFixedWidth(theme.RAIL_W)
        self.setStyleSheet(
            "QFrame#discordServerRail{"
            "background:qlineargradient(x1:0,y1:0,x2:0.8,y2:1,"
            "stop:0 rgba(34,41,58,0.92),stop:0.16 rgba(9,13,22,0.97),"
            "stop:1 rgba(5,8,14,0.97));"
            "border:1px solid rgba(220,230,255,0.13);border-radius:13px;}"
        )
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 12, 0, 12)
        lay.setSpacing(9)
        lay.setAlignment(Qt.AlignTop | Qt.AlignHCenter)

        
        self._dm_btn = _HomeButton()
        self._dm_btn.setCursor(Qt.PointingHandCursor)
        self._dm_btn.setFixedSize(48, 48)
        self._dm_btn.setToolTip("Direct Messages")
        self._dm_btn.setCheckable(True)
        self._dm_btn.setChecked(True)
        self._dm_btn.setStyleSheet(
            f"QPushButton{{background:{theme.BRAND};color:white;border:0;"
            f"border-radius:{theme.R_ICON_IDLE}px;font-size:15pt;font-weight:800;}}"
            f"QPushButton:hover{{background:{theme.BRAND_HOVER};"
            f"border-radius:{theme.R_ICON_HOVER}px;}}"
            f"QPushButton:checked{{border-radius:{theme.R_ICON_HOVER}px;}}"
        )
        self._dm_btn.clicked.connect(self._on_dm_click)
        lay.addWidget(self._dm_btn, 0, Qt.AlignHCenter)

        
        divider = QFrame(); divider.setFixedHeight(2); divider.setFixedWidth(32)
        divider.setStyleSheet("background:rgba(220,230,255,0.17);border:0;border-radius:1px;")
        lay.addWidget(divider, 0, Qt.AlignHCenter)

        
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._scroll.setStyleSheet(
            "QScrollArea{background:transparent;border:0;}"
            " QScrollBar:vertical{background:transparent;width:4px;}"
            " QScrollBar::handle:vertical{background:#45474f;border-radius:2px;}"
        )
        inner = QWidget(); inner.setStyleSheet("background:transparent;")
        self._icon_lay = QVBoxLayout(inner)
        self._icon_lay.setContentsMargins(0, 0, 0, 0); self._icon_lay.setSpacing(8)
        self._icon_lay.setAlignment(Qt.AlignTop | Qt.AlignHCenter)
        self._scroll.setWidget(inner)
        lay.addWidget(self._scroll, 1)

        self._icons: list[_GuildIcon] = []

    
    def set_guilds(self, guilds: list):
        for i in self._icons:
            if i is not None:
                i.setParent(None)
                i.deleteLater()
        self._icons = []
        for g in guilds or []:
            icon = _GuildIcon(g)
            icon.clicked.connect(lambda _c=False, gg=g, ii=icon: self._on_guild_click(gg, ii))
            self._icon_lay.addWidget(icon, 0, Qt.AlignHCenter)
            self._icons.append(icon)

    def select_dm(self):
        self._dm_btn.setChecked(True)
        for i in self._icons:
            i.setChecked(False)

    def select_guild(self, gid: str):
        self._dm_btn.setChecked(False)
        for i in self._icons:
            i.setChecked(i.guild.get("id") == gid)

    def set_unread(self, gid: str, count: int):
        for i in self._icons:
            if i.guild.get("id") == gid:
                i.set_unread(count); return

    
    def _on_dm_click(self):
        self.select_dm()
        self.dm_clicked.emit()

    def _on_guild_click(self, guild, icon):
        self.select_guild(guild.get("id"))
        self.guild_clicked.emit(guild)

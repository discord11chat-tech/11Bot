
from PySide6.QtCore import Qt, Signal, QSize, QTimer
import os
import sys
import traceback
from PySide6.QtGui import QPainter, QColor, QIcon


def _qicon(pix):
    return QIcon(pix)
from PySide6.QtWidgets import (
    QFrame, QVBoxLayout, QHBoxLayout, QWidget, QScrollArea, QPushButton,
    QLineEdit, QLabel, QSizePolicy,
)

from . import theme
from . import icons
from .i18n import t
from .avatar import AvatarLoader, circular_pixmap, placeholder_pixmap, default_avatar_url


class _ChannelButton(QPushButton):
    def __init__(self, channel: dict, parent=None):
        super().__init__(parent)
        self.channel = channel
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(theme.ROW_H_CHAN)
        name = channel.get("name", "")
        try:
            channel_type = int(channel.get("type", -1))
        except (TypeError, ValueError):
            channel_type = -1
        
        icon_map = {
            0: icons.hash_icon(18, theme.TXT_FAINT),
            2: icons.voice_icon(18, theme.TXT_FAINT),
            5: icons.announcement_icon(18, theme.TXT_FAINT),
            10: icons.thread_icon(18, theme.TXT_FAINT),
            11: icons.thread_icon(18, theme.TXT_FAINT),
            12: icons.thread_icon(18, theme.TXT_FAINT),
            13: icons.voice_icon(18, theme.TXT_FAINT),
            15: icons.forum_icon(18, theme.TXT_FAINT),
            16: icons.forum_icon(18, theme.TXT_FAINT),
        }
        self.setText(name)
        if channel_type in icon_map:
            self.setIcon(_qicon(icon_map[channel_type]))
            self.setIconSize(QSize(18, 18))
        self.setToolTip(name)
        self.setStyleSheet(
            f"QPushButton{{background:transparent;border:1px solid transparent;color:{theme.TXT_MUTED};"
            f"text-align:left;padding:5px 11px;border-radius:8px;"
            f"font-size:{theme.FS_BODY}pt;font-weight:550;}}"
            f"QPushButton:hover{{background:rgba(190,205,245,0.075);color:{theme.TXT_PRIMARY};}}"
            f"QPushButton:checked{{background:rgba(112,128,255,0.17);"
            f"border-color:rgba(140,155,255,0.16);color:{theme.TXT_PRIMARY};font-weight:700;}}"
        )


class _CategoryHeader(QPushButton):
    collapsed_changed = Signal(str, bool)  

    def __init__(self, category_id: str, name: str, parent=None):
        super().__init__(parent)
        self.category_id = category_id
        self._collapsed = False
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(24)
        self._name = (name or "CATEGORY").upper()
        self.setText(f"▼  {self._name}")
        self.setStyleSheet(
            f"QPushButton{{background:transparent;border:0;color:{theme.TXT_FAINT};"
            f"text-align:left;padding:8px 7px 5px 7px;font-size:{theme.FS_TINY}pt;font-weight:800;"
            f"letter-spacing:0.9px;}}"
            f"QPushButton:hover{{color:{theme.TXT_PRIMARY};}}"
        )
        self.clicked.connect(self._toggle)

    def _toggle(self):
        self._collapsed = not self._collapsed
        self.setText(f"{'▶' if self._collapsed else '▼'}  {self._name}")
        self.collapsed_changed.emit(self.category_id, self._collapsed)


class _DMAvatarLabel(QLabel):
    clicked = Signal()

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self.clicked.emit()
            ev.accept()
            return
        super().mousePressEvent(ev)


class _DMRow(QWidget):
    clicked = Signal()
    profile_clicked = Signal()

    def __init__(self, dm: dict, parent=None):
        super().__init__(parent)
        self.dm = dm
        self.setAttribute(Qt.WA_StyledBackground)
        self.setMinimumHeight(theme.ROW_H_DM)
        self.setCursor(Qt.PointingHandCursor)
        self._selected = False
        self._hover = False
        self.setMinimumHeight(theme.ROW_H_DM)
        lay = QHBoxLayout(self); lay.setContentsMargins(9, 6, 9, 6); lay.setSpacing(11)

        name = dm.get("display_name") or "Direct message"
        self._avatar_lbl = _DMAvatarLabel()
        self._avatar_lbl.setFixedSize(36, 36)
        self._avatar_lbl.setCursor(Qt.PointingHandCursor)
        self._avatar_lbl.setToolTip(t("View profile"))
        self._avatar_lbl.setPixmap(placeholder_pixmap(name, 36, rounded=True))
        self._avatar_lbl.clicked.connect(self.profile_clicked)
        lay.addWidget(self._avatar_lbl)

        txt_lay = QVBoxLayout(); txt_lay.setContentsMargins(0, 0, 0, 0); txt_lay.setSpacing(1)
        self._name_lbl = QLabel(name)
        self._name_lbl.setStyleSheet(f"color:{theme.TXT_NORMAL};background:transparent;font-size:{theme.FS_BODY}pt;font-weight:650;")
        txt_lay.addWidget(self._name_lbl)
        last = dm.get("last_message") or ""
        if last:
            self._preview = QLabel(last[:60])
            self._preview.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;font-size:{theme.FS_SMALL}pt;")
            txt_lay.addWidget(self._preview)
        lay.addLayout(txt_lay, 1)

        avatar_url = dm.get("avatar_url")
        if avatar_url:
            self._loader = AvatarLoader(avatar_url, self)
            self._loader.loaded.connect(self._on_avatar)
            self._loader.start()

    def _on_avatar(self, pix):
        if pix and not pix.isNull():
            self._avatar_lbl.setPixmap(circular_pixmap(pix, 36))

    def set_selected(self, sel: bool):
        self._selected = sel; self._refresh_bg()

    def enterEvent(self, _):  self._hover = True; self._refresh_bg()
    def leaveEvent(self, _):  self._hover = False; self._refresh_bg()

    def _refresh_bg(self):
        if self._selected:
            bg = theme.BG_SELECTED
            self._name_lbl.setStyleSheet(f"color:{theme.TXT_PRIMARY};background:transparent;font-size:{theme.FS_BODY}pt;font-weight:650;")
        elif self._hover:
            bg = theme.BG_HOVER
            self._name_lbl.setStyleSheet(f"color:{theme.TXT_PRIMARY};background:transparent;font-size:{theme.FS_BODY}pt;font-weight:650;")
        else:
            bg = "transparent"
            self._name_lbl.setStyleSheet(f"color:{theme.TXT_NORMAL};background:transparent;font-size:{theme.FS_BODY}pt;font-weight:600;")
        self.setStyleSheet(f"_DMRow{{background:{bg};border:1px solid rgba(210,220,255,0.04);border-radius:9px;}}" if bg != "transparent"
                           else "")

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(ev)


class _ClickableFrame(QFrame):
    clicked = Signal()
    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(ev)


class Sidebar(QFrame):
    channel_selected = Signal(object)  
    dm_selected      = Signal(object)  
    dm_profile_requested = Signal(object, object)  
    new_dm_requested = Signal()        
    self_profile_clicked = Signal()    

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("discordSidebar")
        self.setMinimumWidth(theme.SIDEBAR_MIN)
        self.setMaximumWidth(theme.SIDEBAR_MAX)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        self.setStyleSheet(
            "QFrame#discordSidebar{"
            "background:qlineargradient(x1:0,y1:0,x2:0.8,y2:1,"
            "stop:0 rgba(42,50,69,0.90),stop:0.14 rgba(17,22,33,0.94),"
            "stop:0.62 rgba(12,16,25,0.94),stop:1 rgba(5,8,14,0.97));"
            "border:1px solid rgba(224,233,255,0.14);border-radius:13px;}"
        )
        root = QVBoxLayout(self); root.setContentsMargins(0, 0, 0, 10); root.setSpacing(2)

        
        self._header_frame = QFrame()
        self._header_frame.setFixedHeight(54)
        self._header_frame.setStyleSheet(
            f"QFrame{{background:transparent;border:0;border-bottom:1px solid {theme.DIV_SOFT};}}"
        )
        hf = QHBoxLayout(self._header_frame); hf.setContentsMargins(15, 0, 12, 0); hf.setSpacing(10)
        self._header_icon = QLabel()
        self._header_icon.setFixedSize(30, 30)
        self._header_icon.setVisible(False)
        hf.addWidget(self._header_icon)
        self._header = QLabel(t("Direct Messages"))
        self._header.setStyleSheet(
            f"color:{theme.TXT_PRIMARY};background:transparent;font-size:11pt;font-weight:750;"
        )
        hf.addWidget(self._header, 1)
        self._header_icon_loader = None
        self._header_icon_seq = 0
        root.addWidget(self._header_frame)

        
        
        
        self._search_shell = QFrame()
        self._search_shell.setObjectName("sidebarSearchShell")
        self._search_shell.setFixedHeight(36)
        self._search_shell.setStyleSheet(
            "QFrame#sidebarSearchShell{background:rgba(4,7,13,0.62);"
            "border:1px solid rgba(220,230,255,0.14);border-radius:9px;}"
            "QFrame#sidebarSearchShell:hover{background:rgba(7,10,18,0.78);"
            "border-color:rgba(220,230,255,0.23);}"
        )
        search_row = QHBoxLayout(self._search_shell)
        search_row.setContentsMargins(10, 0, 10, 0)
        search_row.setSpacing(8)
        self._search_icon = QLabel()
        self._search_icon.setFixedSize(16, 16)
        self._search_icon.setAlignment(Qt.AlignCenter)
        self._search_icon.setPixmap(icons.search_icon(15, theme.TXT_FAINT))
        self._search_icon.setStyleSheet("background:transparent;border:0;")
        search_row.addWidget(self._search_icon, 0, Qt.AlignVCenter)
        self._search = QLineEdit()
        self._search.setPlaceholderText(t("Find or start a conversation"))
        self._search.setMinimumWidth(0)
        self._search.setFixedHeight(30)
        self._search.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._search.setStyleSheet(
            "QLineEdit{background:transparent;border:0;border-radius:0;"
            "color:#e6ebf5;padding:0;margin:0;font-size:9pt;selection-background-color:rgba(119,135,255,0.38); }"
            f"QLineEdit:focus{{background:transparent;border:0;color:{theme.TXT_PRIMARY};}}"
        )
        search_row.addWidget(self._search, 1)
        
        root.addWidget(self._search_shell)
        self._search_timer = QTimer(self); self._search_timer.setSingleShot(True)
        self._search_timer.timeout.connect(self._apply_search)
        self._search.textChanged.connect(lambda _: self._search_timer.start(150))

        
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
        self._inner = QWidget(); self._inner.setStyleSheet("background:transparent;")
        self._lay = QVBoxLayout(self._inner); self._lay.setContentsMargins(10, 4, 7, 10)
        self._lay.setSpacing(2); self._lay.setAlignment(Qt.AlignTop)
        self._scroll.setWidget(self._inner)
        root.addWidget(self._scroll, 1)

        
        self._self_panel = _ClickableFrame()
        self._self_panel.setFixedHeight(58)
        self._self_panel.setCursor(Qt.PointingHandCursor)
        self._self_panel.setToolTip(t("Edit Profile"))
        self._self_panel.setStyleSheet(
            "_ClickableFrame{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,"
            "stop:0 rgba(255,255,255,0.075),stop:0.18 rgba(25,31,45,0.92),"
            "stop:1 rgba(8,12,20,0.96));border:1px solid rgba(220,230,255,0.12);border-radius:10px;}"
            "_ClickableFrame:hover{background:rgba(120,137,255,0.13);border-color:rgba(150,165,255,0.28);}"
        )
        self._self_panel.clicked.connect(self.self_profile_clicked)
        sp = QHBoxLayout(self._self_panel); sp.setContentsMargins(10, 7, 10, 7); sp.setSpacing(10)
        self._self_avatar = QLabel()
        self._self_avatar.setFixedSize(36, 36)
        self._self_avatar.setPixmap(placeholder_pixmap("?", 36, rounded=True))
        sp.addWidget(self._self_avatar)
        txt = QVBoxLayout(); txt.setContentsMargins(0, 0, 0, 0); txt.setSpacing(0)
        self._self_name = QLabel("—")
        self._self_name.setStyleSheet(f"color:{theme.TXT_PRIMARY};background:transparent;font-size:{theme.FS_BODY}pt;font-weight:700;")
        self._self_sub = QLabel("")
        self._self_sub.setStyleSheet(f"color:{theme.STATUS_ONLINE};background:transparent;font-size:{theme.FS_TINY}pt;")
        txt.addWidget(self._self_name); txt.addWidget(self._self_sub)
        sp.addLayout(txt, 1)
        self._self_loader = None
        root.addWidget(self._self_panel)

        self._mode = "dm"
        self._guild = None
        self._channel_btns: list[_ChannelButton] = []
        self._dm_rows:     list[_DMRow] = []
        self._category_headers: dict = {}  
        self._category_members: dict = {}  

    def set_dm_landing_expanded(self, expanded: bool):
        if expanded:
            self.setMinimumWidth(theme.SIDEBAR_MIN)
            self.setMaximumWidth(16777215)
            self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        else:
            self.setMinimumWidth(theme.SIDEBAR_MIN)
            self.setMaximumWidth(theme.SIDEBAR_MAX)
            self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        self.updateGeometry()

    def set_dm_conversation_mode(self, active: bool):
        if active:
            
            
            self.setMinimumWidth(190)
            self.setMaximumWidth(224)
        else:
            self.setMinimumWidth(theme.SIDEBAR_MIN)
            self.setMaximumWidth(theme.SIDEBAR_MAX)
        self.updateGeometry()

    
    def show_dms(self, dms: list):
        self._mode = "dm"
        self._guild = None
        self._header.setText(t("Direct Messages"))
        self._header_icon.setVisible(False)
        self._search.setPlaceholderText(t("Find or start a conversation"))
        self._search.blockSignals(True)
        self._search.clear()
        self._search.blockSignals(False)
        self._clear()
        self._dm_rows = []
        self._channel_btns = []
        self._category_headers = {}
        self._category_members = {}

        
        dm_hdr = QFrame(); dm_hdr.setStyleSheet("background:transparent;")
        dh = QHBoxLayout(dm_hdr); dh.setContentsMargins(8, 8, 4, 2); dh.setSpacing(4)
        lbl = QLabel(t("Direct Messages").upper())
        lbl.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;font-size:8pt;font-weight:700;letter-spacing:0.6px;")
        dh.addWidget(lbl, 1)
        plus = QPushButton()
        plus.setIcon(_qicon(icons.plus_icon(14, theme.TXT_FAINT))); plus.setIconSize(QSize(14, 14))
        plus.setFixedSize(20, 20); plus.setCursor(Qt.PointingHandCursor)
        plus.setToolTip(t("New DM"))
        plus.setStyleSheet(
            "QPushButton{background:rgba(255,255,255,0.035);border:1px solid transparent;border-radius:6px;}"
            "QPushButton:hover{background:rgba(145,160,220,0.13);border-color:rgba(220,230,255,0.16);}"
        )
        plus.clicked.connect(self.new_dm_requested)
        dh.addWidget(plus)
        self._lay.addWidget(dm_hdr)

        if not dms:
            empty = QLabel(t("No accessible DMs yet.\nBot accounts only see DMs created with them."))
            empty.setAlignment(Qt.AlignCenter); empty.setWordWrap(True)
            empty.setStyleSheet(f"color:{theme.TXT_FAINT};padding:30px 20px;background:transparent;font-size:9pt;")
            self._lay.addWidget(empty)
            return
        for dm in dms:
            row = _DMRow(dm)
            row.clicked.connect(lambda d=dm, r=row: self._on_dm_click(d, r))
            row.profile_clicked.connect(
                lambda d=dm, a=row._avatar_lbl: self.dm_profile_requested.emit(d, a)
            )
            self._lay.addWidget(row)
            self._dm_rows.append(row)

    def show_loading_channels(self, guild: dict):
        self._mode = "guild"
        self._guild = guild
        self._header.setText(guild.get("name", ""))
        self._search.setPlaceholderText(t("Search channels"))
        self._search.blockSignals(True)
        self._search.clear()
        self._search.blockSignals(False)
        self._clear()
        self._dm_rows = []
        self._channel_btns = []
        self._category_headers = {}
        self._category_members = {}
        loading = QLabel(t("Loading channels…"))
        loading.setAlignment(Qt.AlignCenter)
        loading.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;border:0;padding:24px 12px;font-size:{theme.FS_SMALL}pt;")
        self._lay.addWidget(loading)

    def show_channel_error(self, message: str):
        details = str(message or "Unknown channel rendering error")
        self._clear()
        self._channel_btns = []
        self._dm_rows = []
        self._category_headers = {}
        self._category_members = {}
        lbl = QLabel(f"{t('Could not load channels')}\n{details.splitlines()[0]}")
        lbl.setWordWrap(True)
        lbl.setAlignment(Qt.AlignCenter)
        lbl.setToolTip(details)
        lbl.setStyleSheet(f"color:{theme.WARN};background:transparent;border:0;padding:20px 12px;font-size:{theme.FS_SMALL}pt;")
        self._lay.addWidget(lbl)
        
        try:
            base = os.path.dirname(os.path.abspath(sys.argv[0] or os.getcwd()))
            path = os.path.join(base, "11tool_channel_render_error.log")
            with open(path, "a", encoding="utf-8") as fp:
                fp.write("\n" + "=" * 72 + "\n")
                fp.write(details + "\n")
        except Exception:
            pass

    def set_server_icon(self, url: str, name: str):
        self._header_icon_seq += 1
        request_seq = self._header_icon_seq
        self._header_icon.setVisible(True)
        self._header_icon.setPixmap(placeholder_pixmap(name, 26, rounded=True))
        if url:
            self._header_icon_loader = AvatarLoader(url, self)

            def apply_icon(pix):
                if request_seq != self._header_icon_seq:
                    return
                if pix and not pix.isNull():
                    self._header_icon.setPixmap(circular_pixmap(pix, 26))

            self._header_icon_loader.loaded.connect(apply_icon)
            self._header_icon_loader.start()

    def show_channels(self, guild: dict, channels: list):
        stage = "start"
        row_errors = []
        try:
            stage = "resolve server"
            if not isinstance(guild, dict):
                guild = self._guild if isinstance(self._guild, dict) else {}
            self._mode = "guild"
            self._guild = guild
            guild_name = str(guild.get("name") or "")
            self._header.setText(guild_name)

            stage = "reset search and previous rows"
            self._search.setPlaceholderText(t("Search channels"))
            self._search.blockSignals(True)
            self._search.clear()
            self._search.blockSignals(False)
            self._clear()
            self._dm_rows = []
            self._channel_btns = []
            self._category_headers = {}
            self._category_members = {}

            stage = "normalize API response"
            if isinstance(channels, dict):
                channels = channels.get("channels")
            if not isinstance(channels, (list, tuple)):
                raise TypeError(
                    f"channels must be a list, got {type(channels).__name__}"
                )

            normalized = []
            for index, raw in enumerate(channels):
                if not isinstance(raw, dict):
                    row_errors.append(f"row {index}: ignored non-object channel ({type(raw).__name__})")
                    continue
                ch = dict(raw)
                try:
                    ch["type"] = int(ch.get("type", -1))
                except (TypeError, ValueError):
                    row_errors.append(f"row {index}: invalid channel type {ch.get('type')!r}")
                    continue
                normalized.append(ch)

            stage = "group channels"
            visible_types = {0, 2, 5, 10, 11, 12, 13, 15, 16}
            categories = {
                str(c.get("id")): c for c in normalized
                if c.get("type") == 4 and c.get("id") not in (None, "")
            }
            visible = [c for c in normalized if c.get("type") in visible_types]
            groups = {}
            for ch in visible:
                parent = ch.get("parent_id")
                parent_key = str(parent) if parent not in (None, "") else None
                if parent_key not in categories:
                    parent_key = None
                groups.setdefault(parent_key, []).append(ch)

            def safe_position(item):
                try:
                    return int(item.get("position", 0) or 0)
                except (TypeError, ValueError, OverflowError):
                    return 0

            def safe_name(item):
                return str(item.get("name") or "").casefold()

            def _add_channel(ch):
                try:
                    btn = _ChannelButton(ch)
                    btn.clicked.connect(
                        lambda _c=False, c=ch, b=btn: self._on_channel_click(c, b)
                    )
                    self._lay.addWidget(btn)
                    self._channel_btns.append(btn)
                    return btn
                except Exception as exc:
                    row_errors.append(
                        f"channel {ch.get('id', '?')} ({ch.get('name', '?')}): "
                        f"{type(exc).__name__}: {exc}"
                    )
                    return None

            stage = "render uncategorized channels"
            uncategorized = sorted(
                groups.get(None, []),
                key=lambda c: (safe_position(c), safe_name(c)),
            )
            for ch in uncategorized:
                _add_channel(ch)

            stage = "render category groups"
            cat_order = sorted(
                [cid for cid in groups if cid is not None],
                key=lambda cid: (safe_position(categories[cid]), safe_name(categories[cid])),
            )
            for cid in cat_order:
                category = categories[cid]
                try:
                    hdr = _CategoryHeader(cid, str(category.get("name") or ""))
                    hdr.collapsed_changed.connect(self._on_category_collapse)
                    self._lay.addWidget(hdr)
                    self._category_headers[cid] = hdr
                    members = []
                    for ch in sorted(groups[cid], key=lambda c: (safe_position(c), safe_name(c))):
                        btn = _add_channel(ch)
                        if btn is not None:
                            members.append(btn)
                    self._category_members[cid] = members
                except Exception as exc:
                    row_errors.append(
                        f"category {cid}: {type(exc).__name__}: {exc}"
                    )
                    
                    for ch in sorted(groups[cid], key=lambda c: (safe_position(c), safe_name(c))):
                        _add_channel(ch)

            stage = "finish channel list"
            if not self._channel_btns:
                empty_text = (
                    t("No visible channels in this server.")
                    if not row_errors else t("Channels could not be rendered; see the error log.")
                )
                empty = QLabel(empty_text)
                empty.setWordWrap(True)
                empty.setAlignment(Qt.AlignCenter)
                empty.setStyleSheet(
                    f"color:{theme.TXT_FAINT};background:transparent;border:0;"
                    f"padding:24px 12px;font-size:{theme.FS_SMALL}pt;"
                )
                if row_errors:
                    empty.setToolTip("\n".join(row_errors))
                self._lay.addWidget(empty)

            if row_errors:
                try:
                    base = os.path.dirname(os.path.abspath(sys.argv[0] or os.getcwd()))
                    path = os.path.join(base, "11tool_channel_render_error.log")
                    with open(path, "a", encoding="utf-8") as fp:
                        fp.write("\n" + "=" * 72 + "\n")
                        fp.write("Some channel rows could not be rendered:\n")
                        fp.write("\n".join(row_errors) + "\n")
                except Exception:
                    pass
                if not self._channel_btns:
                    self.show_channel_error(
                        "Some channel rows could not be rendered:\n" + "\n".join(row_errors)
                    )

        except Exception as exc:
            details = (
                f"Channel rendering failed during: {stage}\n"
                f"{type(exc).__name__}: {exc}\n\n"
                f"{traceback.format_exc()}"
            )
            try:
                self.show_channel_error(details)
            except Exception:
                
                raise RuntimeError(details) from exc

    def _on_category_collapse(self, cid, collapsed):
        for btn in self._category_members.get(cid, []):
            btn.setVisible(not collapsed)

    
    def _on_channel_click(self, channel, btn):
        
        
        was_selected = bool(btn.isChecked())
        for other in self._channel_btns:
            other.setChecked(False)
        if was_selected:
            self.channel_selected.emit(None)
            return
        btn.setChecked(True)
        self.channel_selected.emit(channel)

    def select_first_channel(self):
        candidate = None
        for btn in self._channel_btns:
            try:
                channel_type = int(btn.channel.get("type", -1))
            except (TypeError, ValueError):
                channel_type = -1
            if channel_type in {0, 2, 5, 13, 15, 16}:
                candidate = btn
                break
        for btn in self._channel_btns:
            btn.setChecked(btn is candidate)
        if candidate is not None:
            self.channel_selected.emit(dict(candidate.channel))
            return True
        return False

    def _on_dm_click(self, dm, row):
        for r in self._dm_rows: r.set_selected(r is row)
        self.dm_selected.emit(dm)

    
    def _clear(self):
        while self._lay.count():
            it = self._lay.takeAt(0)
            if it:
                widget = it.widget()
                if widget is not None:
                    widget.setParent(None)
                    widget.deleteLater()

    def _apply_search(self):
        q = (self._search.text() or "").strip().lower()
        if self._mode == "guild":
            for btn in self._channel_btns:
                visible = (not q) or (q in (btn.channel.get("name") or "").lower())
                btn.setVisible(visible)
            
            for cid, hdr in self._category_headers.items():
                any_visible = any(b.isVisible() for b in self._category_members.get(cid, []))
                hdr.setVisible(any_visible)
        else:  
            for row in self._dm_rows:
                nm = (row.dm.get("display_name") or "").lower()
                row.setVisible((not q) or (q in nm))

    
    def set_self_user(self, me: dict):
        name = me.get("global_name") or me.get("username") or "bot"
        disc = me.get("discriminator", "0")
        uname = me.get("username", "")
        self._self_name.setText(name)
        sub = uname + (f"#{disc}" if disc and disc != "0" else "")
        self._self_sub.setText(sub + "  ·  Online")
        uid = me.get("id", "")
        avatar_hash = me.get("avatar")
        if avatar_hash:
            ext = "webp" if str(avatar_hash).startswith("a_") else "png"
            url = f"https://cdn.discordapp.com/avatars/{uid}/{avatar_hash}.{ext}?size=64"
        else:
            url = default_avatar_url(uid, disc)
        if url:
            self._self_loader = AvatarLoader(url, self)
            self._self_loader.loaded.connect(self._on_self_avatar)
            self._self_loader.start()

    def _on_self_avatar(self, pix):
        if pix and not pix.isNull():
            self._self_avatar.setPixmap(self._with_presence(circular_pixmap(pix, 32)))

    def _with_presence(self, pix, color=None):
        from PySide6.QtGui import QPixmap, QPen
        size = 36
        canvas = QPixmap(size, size)
        canvas.fill(Qt.transparent)
        p = QPainter(canvas)
        p.setRenderHint(QPainter.Antialiasing)
        off = (size - pix.width()) // 2
        p.drawPixmap(off, off, pix)
        dot = 12
        dx, dy = size - dot - 1, size - dot - 1
        p.setPen(QPen(QColor(10, 13, 20), 3))
        p.setBrush(QColor(color or theme.STATUS_ONLINE))
        p.drawEllipse(dx, dy, dot, dot)
        p.end()
        return canvas

    
    def selected_channel(self):
        for b in self._channel_btns:
            if b.isChecked():
                return b.channel
        return None

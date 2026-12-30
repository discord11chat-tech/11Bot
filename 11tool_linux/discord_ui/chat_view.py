
import html as _html
import os
import re
import threading
from pathlib import Path
from datetime import datetime, timedelta

from PySide6.QtCore import Qt, Signal, QTimer, QSize, QUrl, QPoint, QByteArray, QBuffer, QIODevice
from PySide6.QtGui import QTextCursor, QIcon, QTextDocument, QKeyEvent, QAction, QMovie, QImage, QPixmap
from PySide6.QtWidgets import (
    QFrame, QVBoxLayout, QHBoxLayout, QWidget, QScrollArea, QLineEdit,
    QPushButton, QLabel, QTextBrowser, QTextEdit, QSizePolicy, QFileDialog, QMessageBox, QMenu,
    QGridLayout, QComboBox, QInputDialog, QApplication,
)

from . import theme
from . import icons
from .avatar import AvatarLoader, ImageBytesLoader, circular_pixmap, placeholder_pixmap
from .i18n import t as _t, current_language


_GROUPING_GAP = timedelta(minutes=7)
_ATTACH_URI = icons.attach_svg_uri("#b5bac1", 14)


class _ComposerEdit(QTextEdit):
    send_requested = Signal()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and not (event.modifiers() & Qt.ShiftModifier):
            self.send_requested.emit()
            event.accept()
            return
        super().keyPressEvent(event)


def _fmt_size(size: int) -> str:
    if not size:
        return ""
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size / (1024 * 1024):.1f} MB"


def _dl_href(url: str, filename: str) -> str:
    import base64 as _b64, json as _json
    blob = _b64.urlsafe_b64encode(_json.dumps({"u": url, "f": filename}).encode("utf-8")).decode("ascii")
    return f"dldl:{blob}"


def _ts_parse(ts: str):
    try:
        if ts.endswith("Z"):
            ts = ts[:-1] + "+00:00"
        return datetime.fromisoformat(ts.split(".")[0])
    except Exception:
        return None


def _ampm(dt: datetime) -> str:
    h = dt.hour
    am = h < 12
    h12 = h % 12 or 12
    mark = _t("AM") if am else _t("PM")
    if current_language() == "ko":
        return f"{mark} {h12}:{dt.minute:02d}"
    return f"{h12}:{dt.minute:02d} {mark}"


def _fmt_time(dt: datetime | None) -> str:
    if not dt:
        return ""
    now = datetime.now()
    t = _ampm(dt)
    if dt.date() == now.date():
        return _t("Today at {t}").replace("{t}", t)
    if dt.date() == (now - timedelta(days=1)).date():
        return _t("Yesterday at {t}").replace("{t}", t)
    return f"{dt.strftime('%y. %m. %d.')} {t}"


def _fmt_date_divider(dt: datetime) -> str:
    if current_language() == "ko":
        return f"{dt.year}년 {dt.month}월 {dt.day}일"
    return dt.strftime("%B %d, %Y")


def _fmt_short(dt: datetime | None) -> str:
    return dt.strftime("%H:%M") if dt else ""


def _is_image(filename: str, content_type: str = "") -> bool:
    return (str(content_type or "").lower().startswith("image/") or
            bool(re.search(r"\.(png|jpe?g|webp|gif|bmp|svg|avif)$", (filename or "").lower())))


class ChatView(QFrame):
    send_requested = Signal(str)
    refresh_requested = Signal()
    members_toggle_requested = Signal()
    header_clicked = Signal()
    user_avatar_clicked = Signal(object)  
    attachments_send_requested = Signal(str, object, bool)
    sticker_send_requested = Signal(str)
    message_action_requested = Signal(str, object)
    embed_requested = Signal()
    poll_requested = Signal()
    _download_finished = Signal(str, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._scroll_generation = 0
        self._download_finished.connect(self._download_done, Qt.QueuedConnection)
        self.setObjectName("discordChat")
        self.setMinimumWidth(320)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setStyleSheet(
            "QFrame#discordChat{"
            "background:qlineargradient(x1:0,y1:0,x2:0.8,y2:1,"
            "stop:0 rgba(39,47,66,0.88),stop:0.18 rgba(18,22,32,0.89),"
            "stop:0.72 rgba(15,19,28,0.92),stop:1 rgba(7,10,17,0.96));"
            "border:1px solid rgba(220,230,255,0.14);border-radius:13px;}"
        )
        root = QVBoxLayout(self); root.setContentsMargins(0, 0, 0, 0); root.setSpacing(0)

        
        self._title = QLabel("#  " + _t("Select a channel"))
        self._title.setStyleSheet(
            f"color:{theme.TXT_PRIMARY};background:transparent;"
            f"font-size:11pt;font-weight:750;padding:0 18px;"
        )
        
        self._title.mousePressEvent = self._on_title_click
        self._meta = QLabel("")
        self._meta.setStyleSheet(
            f"color:{theme.TXT_FAINT};background:transparent;font-size:{theme.FS_SMALL}pt;"
        )
        self._search_input = QLineEdit()
        self._search_input.setPlaceholderText(_t("Search loaded messages"))
        self._search_input.setClearButtonEnabled(True)
        self._search_input.setFixedSize(178, 30)
        self._search_input.setStyleSheet(
            "QLineEdit{background:rgba(4,7,13,0.54);border:1px solid rgba(220,230,255,0.12);"
            "border-radius:8px;color:#e9edf7;padding:0 10px;font-size:8.5pt;}"
            "QLineEdit:hover{border-color:rgba(220,230,255,0.20);}"
            f"QLineEdit:focus{{background:rgba(7,11,20,0.82);border-color:{theme.BRAND};}}"
        )
        self._search_input.returnPressed.connect(self._find_loaded_message)
        self._search_input.setToolTip(_t("Search within messages currently loaded"))

        self._members_btn = QPushButton()
        self._members_btn.setCheckable(True)
        self._members_btn.setIcon(QIcon(icons.members_icon(18, theme.TXT_NORMAL)))
        self._members_btn.setIconSize(QSize(18, 18))
        self._members_btn.setFixedSize(32, 32)
        self._members_btn.setCursor(Qt.PointingHandCursor)
        self._members_btn.setToolTip(_t("Toggle member list"))
        self._members_btn.setStyleSheet(
            "QPushButton{background:transparent;border:1px solid transparent;border-radius:8px;}"
            "QPushButton:hover{background:rgba(190,205,245,0.09);border-color:rgba(220,230,255,0.10);}"
            f"QPushButton:checked{{background:rgba(119,135,255,0.17);border-color:rgba(150,165,255,0.26);}}"
        )
        self._members_btn.clicked.connect(self.members_toggle_requested)

        self._refresh_btn = QPushButton()
        self._refresh_btn.setIcon(QIcon(icons.refresh_icon(18, theme.TXT_NORMAL)))
        self._refresh_btn.setIconSize(QSize(18, 18))
        self._refresh_btn.setToolTip("Refresh messages")
        self._refresh_btn.setFixedSize(32, 32)
        self._refresh_btn.setCursor(Qt.PointingHandCursor)
        self._refresh_btn.setStyleSheet(
            f"QPushButton{{background:transparent;border:0;color:{theme.TXT_NORMAL};"
            f"font-size:18pt;}}"
            f"QPushButton:hover{{color:white;background:{theme.BG_SELECTED};"
            f"border-radius:{theme.R_BTN}px;}}"
        )
        self._refresh_btn.clicked.connect(self.refresh_requested)
        hdr = QHBoxLayout(); hdr.setContentsMargins(4, 8, 12, 8); hdr.setSpacing(10)
        hdr.addWidget(self._title, 1); hdr.addWidget(self._meta)
        hdr.addWidget(self._search_input); hdr.addWidget(self._members_btn); hdr.addWidget(self._refresh_btn)
        self._header_line = QFrame()
        self._header_line.setObjectName("chatHeader")
        self._header_line.setFixedHeight(54)
        self._header_line.setStyleSheet(
            "QFrame#chatHeader{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,"
            "stop:0 rgba(255,255,255,0.075),stop:0.28 rgba(150,165,205,0.025),"
            "stop:1 rgba(4,7,13,0.12));"
            "border:0;border-bottom:1px solid rgba(220,230,255,0.11);"
            "border-top-left-radius:12px;border-top-right-radius:12px;}"
        )
        self._header_line.setLayout(hdr)
        root.addWidget(self._header_line)
        self._header_divider = QFrame(); self._header_divider.setFixedHeight(1)
        self._header_divider.setStyleSheet("background:transparent;border:0;")
        root.addWidget(self._header_divider)

        self._unselected_placeholder = QLabel("Select a channel to view messages")
        self._unselected_placeholder.setAlignment(Qt.AlignCenter)
        self._unselected_placeholder.setWordWrap(True)
        self._unselected_placeholder.setStyleSheet(
            f"color:{theme.TXT_FAINT};background:transparent;border:0;"
            "font-size:10pt;padding:28px;"
        )
        self._unselected_placeholder.hide()
        root.addWidget(self._unselected_placeholder, 1)

        
        self._browser = QTextBrowser()
        self._browser.setReadOnly(True)
        
        
        self._browser.setOpenExternalLinks(False)
        self._browser.setOpenLinks(False)
        self._browser.anchorClicked.connect(self._on_anchor_clicked)
        self._browser.setContextMenuPolicy(Qt.CustomContextMenu)
        self._browser.customContextMenuRequested.connect(self._on_chat_context_menu)
        self._browser.setStyleSheet(
            "QTextBrowser{background:rgba(5,8,14,0.12);border:0;"
            f"color:{theme.TXT_NORMAL};padding:18px 20px 12px 18px;"
            f"font-family:{theme.FONT_STACK};font-size:10pt;"
            f"selection-background-color:rgba(119,135,255,0.38);}}"
            "QScrollBar:vertical{background:transparent;width:7px;margin:6px 2px;}"
            "QScrollBar::handle:vertical{background:rgba(163,177,210,0.30);border-radius:3px;min-height:30px;}"
            "QScrollBar::handle:vertical:hover{background:rgba(183,196,230,0.48);}"
        )
        root.addWidget(self._browser, 1)

        
        composer = QFrame(); composer.setObjectName("chatComposer")
        composer.setStyleSheet(
            "QFrame#chatComposer{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,"
            "stop:0 rgba(35,43,61,0.25),stop:0.18 rgba(12,16,25,0.56),"
            "stop:1 rgba(5,8,14,0.82));"
            "border:0;border-top:1px solid rgba(220,230,255,0.085);"
            "border-bottom-left-radius:12px;border-bottom-right-radius:12px;}"
        )
        self._composer = composer
        composer_layout = QVBoxLayout(composer)
        composer_layout.setContentsMargins(12, 4, 12, 5)
        composer_layout.setSpacing(4)

        pending_row = QHBoxLayout()
        pending_row.setContentsMargins(4, 0, 4, 0)
        pending_row.setSpacing(6)
        self._pending_cards = QWidget()
        self._pending_cards_lay = QHBoxLayout(self._pending_cards)
        self._pending_cards_lay.setContentsMargins(0, 0, 0, 0)
        self._pending_cards_lay.setSpacing(8)
        self._pending_cards_lay.addStretch()
        self._pending_cards.setStyleSheet("background:transparent;")
        pending_row.addWidget(self._pending_cards, 1)
        self._pending_files_label = QLabel("")
        self._pending_files_label.setVisible(False)
        self._clear_files_btn = QPushButton("×")
        self._clear_files_btn.setFixedSize(22, 22)
        self._clear_files_btn.setCursor(Qt.PointingHandCursor)
        self._clear_files_btn.setToolTip(_t("Remove attached files"))
        self._clear_files_btn.setStyleSheet(
            "QPushButton{background:rgba(255,255,255,0.045);color:#c6ccda;border:1px solid rgba(220,230,255,0.11);border-radius:7px;font-size:12pt;}"
            "QPushButton:hover{background:rgba(240,100,115,0.15);color:#ffb2b9;}"
        )
        self._clear_files_btn.clicked.connect(self._clear_pending_files)
        pending_row.addWidget(self._clear_files_btn)
        self._pending_files_row = QWidget()
        self._pending_files_row.setLayout(pending_row)
        self._pending_files_row.setVisible(False)
        composer_layout.addWidget(self._pending_files_row)

        self.setAcceptDrops(True)
        self._drop_overlay = QLabel(_t("Drop files to attach"), self)
        self._drop_overlay.setAlignment(Qt.AlignCenter)
        self._drop_overlay.setStyleSheet(
            "background:rgba(88,101,242,0.18);color:#ffffff;"
            "border:2px dashed rgba(140,155,255,0.75);border-radius:12px;"
            "font-size:13pt;font-weight:700;")
        self._drop_overlay.setVisible(False)
        self._drop_overlay.setAttribute(Qt.WA_TransparentForMouseEvents)

        input_row = QHBoxLayout()
        input_row.setContentsMargins(0, 0, 0, 0)
        input_row.setSpacing(9)
        self._attach_btn = QPushButton()
        self._attach_btn.setIcon(QIcon(icons.attach_icon(19, theme.TXT_MUTED)))
        self._attach_btn.setIconSize(QSize(19, 19))
        self._attach_btn.setFixedSize(32, 32)
        self._attach_btn.setCursor(Qt.PointingHandCursor)
        self._attach_btn.setToolTip(_t("Attach files"))
        self._attach_btn.setStyleSheet(
            "QPushButton{background:transparent;border:0;border-radius:8px;}"
            "QPushButton:hover{background:rgba(255,255,255,0.08);}"
            "QPushButton:disabled{background:transparent;}"
        )
        self._attach_btn.setFocusPolicy(Qt.NoFocus)
        self._attach_btn.clicked.connect(self._pick_attachments)
        input_row.addWidget(self._attach_btn, 0, Qt.AlignVCenter)

        from .compose_dialogs import compose_icon
        self._embed_btn = QPushButton()
        self._embed_btn.setIcon(QIcon(compose_icon("embed", theme.TXT_MUTED, 19)))
        self._embed_btn.setIconSize(QSize(19, 19))
        self._embed_btn.setFixedSize(32, 32)
        self._embed_btn.setCursor(Qt.PointingHandCursor)
        self._embed_btn.setToolTip(_t("Create Embed"))
        self._embed_btn.setStyleSheet(
            "QPushButton{background:transparent;border:0;border-radius:8px;}"
            "QPushButton:hover{background:rgba(255,255,255,0.08);}"
        )
        self._embed_btn.setFocusPolicy(Qt.NoFocus)
        self._embed_btn.clicked.connect(lambda: self.embed_requested.emit())
        input_row.addWidget(self._embed_btn, 0, Qt.AlignVCenter)

        self._poll_btn = QPushButton()
        self._poll_btn.setIcon(QIcon(compose_icon("poll", theme.TXT_MUTED, 19)))
        self._poll_btn.setIconSize(QSize(19, 19))
        self._poll_btn.setFixedSize(32, 32)
        self._poll_btn.setCursor(Qt.PointingHandCursor)
        self._poll_btn.setToolTip(_t("Create Poll"))
        self._poll_btn.setStyleSheet(
            "QPushButton{background:transparent;border:0;border-radius:8px;}"
            "QPushButton:hover{background:rgba(255,255,255,0.08);}"
        )
        self._poll_btn.setFocusPolicy(Qt.NoFocus)
        self._poll_btn.clicked.connect(lambda: self.poll_requested.emit())
        input_row.addWidget(self._poll_btn, 0, Qt.AlignVCenter)

        self._emoji_btn = QPushButton("☺")
        self._emoji_btn.setFixedSize(32, 32)
        self._emoji_btn.setCursor(Qt.PointingHandCursor)
        self._emoji_btn.setFocusPolicy(Qt.NoFocus)
        self._emoji_btn.setToolTip(_t("Insert emoji"))
        self._emoji_btn.setStyleSheet(
            "QPushButton{background:transparent;color:#b5bac1;border:0;"
            "border-radius:8px;font-size:16pt;}"
            "QPushButton:hover{background:rgba(255,255,255,0.08);color:#dbdee1;}"
            "QPushButton:disabled{color:#5b6070;}"
        )
        self._emoji_btn.clicked.connect(lambda: self._show_media_picker('emoji'))

        self._gif_btn = QPushButton("GIF")
        self._gif_btn.setFixedSize(34, 32)
        self._gif_btn.setCursor(Qt.PointingHandCursor)
        self._gif_btn.setFocusPolicy(Qt.NoFocus)
        self._gif_btn.setToolTip(_t("Attach a GIF / animated image file"))
        self._gif_btn.setStyleSheet(
            "QPushButton{background:transparent;color:#b5bac1;border:0;"
            "border-radius:8px;font-size:8.5pt;font-weight:800;}"
            "QPushButton:hover{background:rgba(255,255,255,0.08);color:#dbdee1;}"
            "QPushButton:disabled{color:#5b6070;}"
        )
        self._gif_btn.clicked.connect(lambda: self._show_media_picker('gif'))

        self._sticker_btn = QPushButton("◈")
        self._sticker_btn.setFixedSize(32, 32)
        self._sticker_btn.setCursor(Qt.PointingHandCursor)
        self._sticker_btn.setFocusPolicy(Qt.NoFocus)
        self._sticker_btn.setEnabled(False)
        self._sticker_btn.setToolTip(_t("This server has no stickers"))
        self._sticker_btn.setStyleSheet(
            "QPushButton{background:transparent;color:#b5bac1;border:0;"
            "border-radius:8px;font-size:13pt;}"
            "QPushButton:hover{background:rgba(255,255,255,0.08);color:#dbdee1;}"
            "QPushButton:disabled{color:#5b6070;}")
        self._sticker_btn.clicked.connect(lambda: self._show_media_picker('sticker'))

        self._input = _ComposerEdit()
        self._input.setPlaceholderText(_t("Send a message"))
        self._input.setFixedHeight(34)
        self._input.document().documentLayout().documentSizeChanged.connect(
            self._autosize_input)
        self._input.setAcceptRichText(False)
        self._input.setTabChangesFocus(True)
        self._input.send_requested.connect(self._on_send_click)
        self._input.setStyleSheet(
            "QTextEdit{background:transparent;border:0;color:#dbdee1;"
            "padding:6px 2px;font-size:10.5pt;}"
        )
        self._input.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        input_row.addWidget(self._input, 1)
        for _b in (self._gif_btn, self._sticker_btn, self._emoji_btn):
            input_row.addWidget(_b, 0, Qt.AlignVCenter)
        self._send_btn = QPushButton()
        self._send_btn.setCursor(Qt.PointingHandCursor)
        self._send_btn.setFocusPolicy(Qt.NoFocus)
        self._send_btn.setFixedSize(34, 32)
        self._send_btn.setIcon(QIcon(icons.send_icon(17, "#ffffff")))
        self._send_btn.setIconSize(QSize(16, 16))
        self._send_btn.setToolTip(_t("Send message"))
        self._send_btn.setStyleSheet(
            "QPushButton{background:transparent;border:0;border-radius:8px;padding:0;}"
            "QPushButton:hover{background:rgba(255,255,255,0.08);}"
            "QPushButton:disabled{background:transparent;}"
        )
        self._send_btn.clicked.connect(self._on_send_click)
        input_row.addWidget(self._send_btn, 0, Qt.AlignVCenter)

        bar = QFrame()
        bar.setObjectName("composerBar")
        bar.setStyleSheet(
            "QFrame#composerBar{background:#383a40;border:0;border-radius:8px;}")
        bar_lay = QHBoxLayout(bar)
        bar_lay.setContentsMargins(8, 2, 8, 2)
        bar_lay.setSpacing(4)
        bar_lay.addLayout(input_row)
        composer_layout.addWidget(bar)
        root.addWidget(composer)

        self._pending_files = []
        self._guild_emojis = []
        self._guild_stickers = []

        
        self._messages: list = []
        self._bot_user_id = ""
        self._html_cache = ""
        self._chat_avatar_loaders = []
        self._chat_avatar_pixmaps = {}
        self._chat_movies = {}
        self._chat_movie_buffers = []
        self._chat_animated_loaders = []
        
        
        
        self._roles = []
        self._members_index = {}
        self._message_authors_index = {}
        self._pending_files = []
        self._guild_emojis = []
        self._resource_refresh_pending = False
        self._emoji_popup = None
        self._emoji_items = []
        self._emoji_loaders = []
        self._voice_channel = None
        self._voice_states = []

    
    def set_roles(self, roles: list):
        if not isinstance(roles, (list, tuple)):
            roles = []
        self._roles = [
            dict(role) for role in roles
            if isinstance(role, dict) and role.get("id") is not None
        ]

    def set_members_index(self, members: list):
        index = {}
        if isinstance(members, (list, tuple)):
            for member in members:
                if not isinstance(member, dict):
                    continue
                user = member.get("user")
                user = dict(user) if isinstance(user, dict) else {}
                user_id = str(user.get("id") or member.get("user_id") or "").strip()
                if not user_id:
                    continue
                normalized = dict(member)
                normalized["user"] = user
                index[user_id] = normalized
        self._members_index = index

    def set_guild_stickers(self, stickers):
        self._guild_stickers = [dict(s) for s in (stickers or [])
                                if isinstance(s, dict) and s.get("id") and s.get("name")]
        btn = getattr(self, "_sticker_btn", None)
        if btn is not None:
            btn.setEnabled(bool(self._guild_stickers))
            btn.setToolTip(_t("Send a sticker") if self._guild_stickers
                           else _t("This server has no stickers"))

    def _show_media_picker(self, start_tab="emoji"):
        popup = QFrame(self, Qt.Popup | Qt.FramelessWindowHint)
        popup.setObjectName("mediaPickerGlass")
        popup.setFixedSize(400, 420)
        popup.setStyleSheet(
            "QFrame#mediaPickerGlass{background:#151923;border:1px solid "
            "rgba(220,230,255,0.18);border-radius:13px;}"
            "QLineEdit{background:rgba(0,0,0,0.30);color:#edf1fb;border:1px solid "
            "rgba(120,140,255,0.55);border-radius:8px;padding:7px 10px;font-size:10pt;}"
            "QPushButton{background:transparent;border:0;border-radius:8px;}"
            "QPushButton:hover{background:rgba(135,150,255,0.19);}")
        lay = QVBoxLayout(popup)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(8)

        tabs_row = QHBoxLayout()
        tabs_row.setSpacing(4)
        tab_btns = {}
        for key, lbl in (("gif", _t("GIF")), ("sticker", _t("Stickers")), ("emoji", _t("Emoji"))):
            b = QPushButton(lbl)
            b.setCheckable(True)
            b.setFixedHeight(30)
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet(
                "QPushButton{background:transparent;color:#aeb6c8;border:0;"
                "border-radius:7px;padding:0 12px;font-size:9pt;font-weight:700;}"
                "QPushButton:hover{background:rgba(255,255,255,0.06);color:#e6ebf7;}"
                "QPushButton:checked{background:rgba(255,255,255,0.10);color:#ffffff;}")
            tabs_row.addWidget(b)
            tab_btns[key] = b
        tabs_row.addStretch()
        lay.addLayout(tabs_row)

        search = QLineEdit()
        search.setClearButtonEnabled(True)
        lay.addWidget(search)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet(
            "QScrollArea{background:transparent;border:0;}"
            "QScrollBar:vertical{width:6px;background:transparent;}"
            "QScrollBar::handle:vertical{background:rgba(190,200,225,0.24);border-radius:3px;}")
        content = QWidget()
        content.setStyleSheet("background:transparent;")
        scroll.viewport().setStyleSheet("background:transparent;")
        grid = QGridLayout(content)
        grid.setContentsMargins(2, 2, 2, 2)
        grid.setSpacing(6)
        grid.setAlignment(Qt.AlignTop)
        scroll.setWidget(content)
        lay.addWidget(scroll, 1)

        hint = QLabel("")
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;font-size:8pt;")
        lay.addWidget(hint)

        self._picker_loaders = []
        state = {"tab": start_tab}

        def clear_grid():
            while grid.count():
                it = grid.takeAt(0)
                w = it.widget()
                if w is not None:
                    w.deleteLater()

        def build(term=""):
            clear_grid()
            term = (term or "").strip().lower()
            tab = state["tab"]
            if tab == "emoji":
                hint.setText("")
                self._fill_emoji_grid(grid, term, popup)
            elif tab == "sticker":
                if not self._guild_stickers:
                    hint.setText(_t("This server has no stickers"))
                else:
                    hint.setText("")
                self._fill_sticker_grid(grid, term, popup)
            else:
                hint.setText(_t("Pick a GIF file, or paste a GIF link into the message box."))
                self._fill_gif_grid(grid, popup)

        def pick_tab(key):
            state["tab"] = key
            for k, b in tab_btns.items():
                b.setChecked(k == key)
            search.setVisible(key != "gif")
            ph = {"emoji": _t("Search emoji"), "sticker": _t("Search stickers")}.get(key, "")
            search.setPlaceholderText(ph)
            search.clear()
            build("")

        for k, b in tab_btns.items():
            b.clicked.connect(lambda _=False, key=k: pick_tab(key))
        search.textChanged.connect(build)
        pick_tab(start_tab if start_tab in tab_btns else "emoji")

        anchor_btn = getattr(self, "_emoji_btn", None) or self._sticker_btn
        popup.move(anchor_btn.mapToGlobal(QPoint(0, -popup.height() - 8)))
        popup.show()
        self._media_popup = popup

    def _fill_sticker_grid(self, grid, term, popup):
        col = row = 0
        for st in self._guild_stickers:
            nm = str(st.get("name") or "")
            if term and term not in nm.lower():
                continue
            b = QPushButton()
            b.setFixedSize(76, 76)
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(nm)
            b.setIconSize(QSize(68, 68))
            sid = str(st.get("id"))
            fmt = int(st.get("format_type", 1) or 1)
            ext = {1: "png", 2: "png", 4: "gif"}.get(fmt)
            if ext:
                try:
                    ldr = ImageBytesLoader(
                        f"https://cdn.discordapp.com/stickers/{sid}.{ext}?size=160")
                    ldr.loaded.connect(lambda pix, btn=b: self._set_emoji_button_pixmap(btn, pix))
                    self._picker_loaders.append(ldr)
                    ldr.start()
                except Exception:
                    b.setText(nm[:6])
            else:
                b.setText(nm[:6])
            b.clicked.connect(lambda _=False, i=sid, p=popup: (p.close(),
                                                              self.sticker_send_requested.emit(i)))
            grid.addWidget(b, row, col)
            col += 1
            if col >= 4:
                col = 0
                row += 1

    def _fill_gif_grid(self, grid, popup):
        pick = QPushButton("\U0001F4C1  " + _t("Choose GIF file…"))
        pick.setMinimumHeight(44)
        pick.setCursor(Qt.PointingHandCursor)
        pick.setStyleSheet(
            "QPushButton{background:rgba(255,255,255,0.05);color:#e6ebf7;border:1px solid "
            "rgba(220,230,255,0.14);border-radius:9px;font-size:10pt;text-align:left;padding-left:12px;}"
            "QPushButton:hover{background:rgba(135,150,255,0.16);}")
        pick.clicked.connect(lambda: (popup.close(), self._pick_gif_file()))
        grid.addWidget(pick, 0, 0, 1, 4)

        link = QPushButton("\U0001F517  " + _t("Insert GIF link…"))
        link.setMinimumHeight(44)
        link.setCursor(Qt.PointingHandCursor)
        link.setStyleSheet(pick.styleSheet())
        link.clicked.connect(lambda: (popup.close(), self._insert_gif_link()))
        grid.addWidget(link, 1, 0, 1, 4)

    def _show_sticker_picker(self):
        if not self._guild_stickers:
            return
        popup = QFrame(self, Qt.Popup | Qt.FramelessWindowHint)
        popup.setObjectName("stickerPickerGlass")
        popup.setFixedSize(340, 300)
        popup.setStyleSheet(
            "QFrame#stickerPickerGlass{background:#151923;border:1px solid "
            "rgba(220,230,255,0.18);border-radius:13px;}"
            "QLineEdit{background:rgba(0,0,0,0.28);color:#edf1fb;border:1px solid "
            "rgba(220,230,255,0.12);border-radius:8px;padding:6px 9px;}"
            "QPushButton{background:transparent;border:0;border-radius:8px;}"
            "QPushButton:hover{background:rgba(135,150,255,0.19);}")
        lay = QVBoxLayout(popup)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(8)
        search = QLineEdit()
        search.setPlaceholderText(_t("Search stickers"))
        search.setClearButtonEnabled(True)
        lay.addWidget(search)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet(
            "QScrollArea{background:transparent;border:0;}"
            "QScrollBar:vertical{width:6px;background:transparent;}"
            "QScrollBar::handle:vertical{background:rgba(190,200,225,0.24);border-radius:3px;}")
        content = QWidget()
        grid = QGridLayout(content)
        grid.setContentsMargins(2, 2, 2, 2)
        grid.setSpacing(6)
        scroll.setWidget(content)
        lay.addWidget(scroll, 1)

        self._sticker_loaders = []

        def rebuild(term=""):
            while grid.count():
                it = grid.takeAt(0)
                w = it.widget()
                if w is not None:
                    w.deleteLater()
            term = (term or "").strip().lower()
            col = row = 0
            for st in self._guild_stickers:
                nm = str(st.get("name") or "")
                if term and term not in nm.lower():
                    continue
                b = QPushButton()
                b.setFixedSize(72, 72)
                b.setCursor(Qt.PointingHandCursor)
                b.setToolTip(nm)
                b.setIconSize(QSize(64, 64))
                sid = str(st.get("id"))
                fmt = int(st.get("format_type", 1) or 1)
                ext = {1: "png", 2: "png", 4: "gif"}.get(fmt)
                if ext:
                    try:
                        ldr = ImageBytesLoader(
                            f"https://cdn.discordapp.com/stickers/{sid}.{ext}?size=160")
                        ldr.loaded.connect(
                            lambda pix, btn=b: self._set_emoji_button_pixmap(btn, pix))
                        self._sticker_loaders.append(ldr)
                        ldr.start()
                    except Exception:
                        b.setText(nm[:6])
                else:
                    b.setText(nm[:6])
                b.clicked.connect(
                    lambda _=False, i=sid, pop=popup: (pop.close(),
                                                       self.sticker_send_requested.emit(i)))
                grid.addWidget(b, row, col)
                col += 1
                if col >= 4:
                    col = 0
                    row += 1

        rebuild()
        search.textChanged.connect(rebuild)
        anchor = self._sticker_btn.mapToGlobal(QPoint(0, -popup.height() - 8))
        popup.move(anchor)
        popup.show()

    def set_guild_emojis(self, emojis):
        self._guild_emojis = [dict(e) for e in (emojis or []) if isinstance(e, dict) and e.get("id") and e.get("name")]

    def _insert_emoji(self, value):
        if not value:
            return
        cursor = self._input.textCursor()
        cursor.insertText(str(value))
        self._input.setTextCursor(cursor)
        self._input.setFocus(Qt.OtherFocusReason)

    def _show_emoji_picker(self):
        if self._emoji_popup is not None:
            try:
                self._emoji_popup.close()
                self._emoji_popup.deleteLater()
            except RuntimeError:
                pass
            self._emoji_popup = None

        popup = QFrame(self, Qt.Popup | Qt.FramelessWindowHint)
        popup.setObjectName("emojiPickerGlass")
        popup.setFixedSize(320, 292)
        popup.setStyleSheet(
            "QFrame#emojiPickerGlass{background:#151923;border:1px solid rgba(220,230,255,0.18);border-radius:13px;}"
            "QLineEdit{background:rgba(0,0,0,0.28);color:#edf1fb;border:1px solid rgba(220,230,255,0.12);border-radius:8px;padding:6px 9px;}"
            "QPushButton{background:transparent;color:#edf1fb;border:0;border-radius:7px;font-size:17pt;}"
            "QPushButton:hover{background:rgba(135,150,255,0.19);}"
            "QComboBox{background:rgba(255,255,255,0.045);color:#e9edf7;border:1px solid rgba(220,230,255,0.12);border-radius:7px;padding:5px 8px;}"
        )
        layout = QVBoxLayout(popup)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)
        search = QLineEdit()
        search.setPlaceholderText(_t("Search emoji"))
        search.setClearButtonEnabled(True)
        layout.addWidget(search)
        top = QHBoxLayout()
        category = QComboBox()
        for category_key in ("All", "Faces", "People", "Nature", "Food", "Objects", "Symbols", "Server"):
            category.addItem(_t(category_key), category_key)
        top.addWidget(category, 1)
        layout.addLayout(top)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("QScrollArea{background:transparent;border:0;}QScrollBar:vertical{width:6px;background:transparent;}QScrollBar::handle:vertical{background:rgba(190,200,225,0.24);border-radius:3px;}")
        content = QWidget()
        grid = QGridLayout(content)
        grid.setContentsMargins(2, 2, 2, 2)
        grid.setSpacing(3)
        scroll.setWidget(content)
        layout.addWidget(scroll, 1)

        groups = {
            "Faces": "😀 😃 😄 😁 😆 😅 😂 🙂 🙃 😉 😊 😇 🥰 😍 🤩 😘 😋 😛 😜 🤪 🤗 🤔 🫡 🥳 😎 😭 😢 😡 🤯 😴 🫠 🥹 🤨 😬 🙄",
            "People": "👍 👎 👏 🙌 🤝 🙏 💪 👌 ✌️ 🤞 👋 🫶 🧑‍💻 👨‍💻 👩‍💻 🧑‍🎨 🧑‍🚀 🧑‍🎤",
            "Nature": "🐱 🐶 🐼 🦊 🐸 🐵 🐧 🐦 🦋 🌸 🌹 🌻 🌈 🌙 ☀️ ⭐ 🌟 🌊 🍀",
            "Food": "☕ 🍵 🍕 🍔 🍟 🍰 🎂 🍩 🍪 🍫 🍿 🍎 🍓 🍉 🥑",
            "Objects": "🎮 🎧 🎵 🎤 📷 💻 📱 🚀 ⚽ 🏆 🎁 💡 📌 🔔",
            "Symbols": "❤️ 🧡 💛 💚 💙 💜 🖤 🤍 💯 🔥 ✨ ✅ ❌ ⚡ ♻️ ➕ ➖",
        }
        self._emoji_items = []
        for group, value in groups.items():
            for emoji in value.split():
                self._emoji_items.append({"category": group, "label": emoji, "value": emoji, "custom": False})
        for emoji in self._guild_emojis:
            name = str(emoji.get("name") or "emoji")
            eid = str(emoji.get("id") or "")
            if not eid:
                continue
            animated = bool(emoji.get("animated"))
            marker = f"<{ 'a' if animated else ''}:{name}:{eid}>"
            self._emoji_items.append({"category": "Server", "label": f":{name}:", "value": marker, "custom": True, "id": eid, "name": name, "animated": animated})

        def rebuild(*_):
            while grid.count():
                item = grid.takeAt(0)
                w = item.widget()
                if w is not None:
                    w.deleteLater()
            query = search.text().strip().casefold()
            selected = str(category.currentData() or "All")
            visible = []
            for item in self._emoji_items:
                if selected != "All" and selected != item["category"] and not (selected == "Server" and item["custom"]):
                    continue
                if query and query not in item["label"].casefold() and query not in item["value"].casefold():
                    continue
                visible.append(item)
            for idx, item in enumerate(visible):
                button = QPushButton(item["label"] if not item["custom"] else item["name"][:4])
                button.setFixedSize(34, 34)
                button.setToolTip(item["label"])
                if item["custom"]:
                    button.setStyleSheet("QPushButton{font-size:7pt;font-weight:700;color:#bfc8e3;}QPushButton:hover{background:rgba(135,150,255,0.19);}")
                    eid = item["id"]
                    ext = "gif" if item.get("animated") else "png"
                    loader = AvatarLoader(f"https://cdn.discordapp.com/emojis/{eid}.{ext}?size=64", popup)
                    loader.loaded.connect(lambda pix, target=button: self._set_emoji_button_pixmap(target, pix))
                    self._emoji_loaders.append(loader)
                    loader.start()
                button.clicked.connect(lambda _checked=False, value=item["value"]: (self._insert_emoji(value), popup.close()))
                grid.addWidget(button, idx // 8, idx % 8)
            if not visible:
                empty = QLabel(_t("No emoji found"))
                empty.setAlignment(Qt.AlignCenter)
                empty.setStyleSheet(f"color:{theme.TXT_FAINT};padding:20px;")
                grid.addWidget(empty, 0, 0, 1, 8)

        search.textChanged.connect(rebuild)
        category.currentTextChanged.connect(rebuild)
        rebuild()
        self._emoji_popup = popup
        popup.destroyed.connect(lambda *_: setattr(self, "_emoji_popup", None))
        anchor = self._emoji_btn.mapToGlobal(QPoint(0, -popup.height() - 8))
        popup.move(anchor)
        popup.show()
        search.setFocus(Qt.PopupFocusReason)

    def _build_emoji_items(self):
        groups = {
            "Smileys": "😀 😄 😁 😂 🤣 😊 😇 🙂 😉 😍 🤩 😘 😜 🤔 🤨 😐 😴 😎 🥳 😭 😤 😡",
            "Gestures": "👍 👎 👌 ✌️ 🤞 🤟 🤘 👏 🙌 🙏 💪 🫡 👋",
            "Food": "☕ 🍵 🍕 🍔 🍟 🍰 🎂 🍩 🍪 🍫 🍿 🍎 🍓 🍉 🥑",
            "Objects": "🎮 🎧 🎵 🎤 📷 💻 📱 🚀 ⚽ 🏆 🎁 💡 📌 🔔",
            "Symbols": "❤️ 🧡 💛 💚 💙 💜 🖤 🤍 💯 🔥 ✨ ✅ ❌ ⚡ ♻️ ➕ ➖",
        }
        items = []
        for group, value in groups.items():
            for emoji in value.split():
                items.append({"category": group, "label": emoji, "value": emoji, "custom": False})
        for emoji in self._guild_emojis:
            name = str(emoji.get("name") or "emoji")
            eid = str(emoji.get("id") or "")
            if not eid:
                continue
            animated = bool(emoji.get("animated"))
            marker = f"<{'a' if animated else ''}:{name}:{eid}>"
            items.append({"category": "Server", "label": f":{name}:", "value": marker,
                          "custom": True, "id": eid, "name": name, "animated": animated})
        return items

    def _fill_emoji_grid(self, grid, term, popup):
        items = self._build_emoji_items()
        q = (term or "").strip().casefold()
        visible = [it for it in items
                   if not q or q in it["label"].casefold() or q in it["value"].casefold()]
        for idx, item in enumerate(visible):
            button = QPushButton(item["label"] if not item["custom"] else item["name"][:4])
            button.setFixedSize(36, 36)
            button.setCursor(Qt.PointingHandCursor)
            button.setToolTip(item["label"])
            if item["custom"]:
                button.setStyleSheet(
                    "QPushButton{font-size:7pt;font-weight:700;color:#bfc8e3;}"
                    "QPushButton:hover{background:rgba(135,150,255,0.19);}")
                ext = "gif" if item.get("animated") else "png"
                loader = AvatarLoader(
                    f"https://cdn.discordapp.com/emojis/{item['id']}.{ext}?size=64", popup)
                loader.loaded.connect(
                    lambda pix, target=button: self._set_emoji_button_pixmap(target, pix))
                self._picker_loaders.append(loader)
                loader.start()
            else:
                button.setStyleSheet(
                    "QPushButton{font-size:15pt;}"
                    "QPushButton:hover{background:rgba(135,150,255,0.19);}")
            button.clicked.connect(
                lambda _c=False, v=item["value"], p=popup: (self._insert_emoji(v), p.close()))
            grid.addWidget(button, idx // 8, idx % 8)
        if not visible:
            empty = QLabel(_t("No emoji found"))
            empty.setAlignment(Qt.AlignCenter)
            empty.setStyleSheet(f"color:{theme.TXT_FAINT};padding:20px;")
            grid.addWidget(empty, 0, 0, 1, 8)

    def _pick_gif_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, _t("Choose GIF file…"), "",
            "GIF / 이미지 (*.gif *.png *.jpg *.jpeg *.webp);;" + _t("All files (*)"))
        if path:
            self.add_pending_files([path])

    def _insert_gif_link(self):
        url, ok = QInputDialog.getText(self, _t("Insert GIF link…"), "URL:")
        if ok and url.strip():
            cur = self._input.toPlainText()
            self._input.setPlainText((cur + " " + url.strip()).strip())
            self._input.setFocus()

    @staticmethod
    def _set_emoji_button_pixmap(button, pix):
        if pix is None or pix.isNull():
            return
        try:
            button.setText("")
            button.setIcon(QIcon(pix))
            button.setIconSize(QSize(26, 26))
        except RuntimeError:
            pass

    def _pick_gif(self):
        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu{background:#171c28;color:#edf1fb;border:1px solid rgba(220,230,255,0.18);border-radius:9px;padding:5px;}"
            "QMenu::item{padding:8px 14px;border-radius:6px;}QMenu::item:selected{background:rgba(130,145,255,0.20);}"
        )
        file_action = menu.addAction(_t("Choose GIF file…"))
        link_action = menu.addAction(_t("Insert GIF link…"))
        picked = menu.exec(self._gif_btn.mapToGlobal(QPoint(0, self._gif_btn.height())))
        if picked is file_action:
            paths, _ = QFileDialog.getOpenFileNames(
                self, _t("Choose GIF"), "",
                "GIF and animated images (*.gif *.webp *.apng);;GIF files (*.gif);;All files (*)"
            )
            self._add_pending_paths(paths)
        elif picked is link_action:
            url, ok = QInputDialog.getText(self, _t("Insert GIF link"), _t("Paste a GIF or Tenor link:"))
            url = str(url or "").strip()
            if ok and url.startswith(("https://", "http://")):
                self._insert_emoji(url)

    def _add_pending_paths(self, paths):
        if not paths:
            return
        merged = list(dict.fromkeys(self._pending_files + list(paths)))
        if len(merged) > 10:
            QMessageBox.warning(self, _t("Too many files"), _t("You can attach up to 10 files to one message."))
            merged = merged[:10]
        self._pending_files = merged
        self._refresh_pending_files()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        ov = getattr(self, "_drop_overlay", None)
        if ov is not None and ov.isVisible():
            ov.resize(self.size())
        if hasattr(self, "_search_input") and hasattr(self, "_header_line"):
            want_search = self.width() >= 510
            self._search_input.setVisible(want_search and self._header_line.isVisible())

    def _on_title_click(self, ev):
        if getattr(self, "_title_clickable", False):
            self.header_clicked.emit()

    def _find_loaded_message(self):
        query = self._search_input.text().strip()
        if not query:
            return
        if not self._browser.find(query):
            cursor = self._browser.textCursor()
            cursor.movePosition(QTextCursor.Start)
            self._browser.setTextCursor(cursor)
            self._browser.find(query)

    def _activate_chat_ui(self):
        self._unselected_placeholder.hide()
        self._browser.show()
        self._header_line.setVisible(True)
        self._header_divider.setVisible(True)
        self._title.setVisible(True)
        self._refresh_btn.setVisible(True)
        self._members_btn.setVisible(getattr(self, "_members_toggle_enabled", False))
        self._search_input.setVisible(self.width() >= 510)
        self._composer.setVisible(True)

    def show_channel_unselected(self, context=""):
        self._title_clickable = False
        self._title.setCursor(Qt.ArrowCursor)
        self._header_line.hide()
        self._header_divider.hide()
        self._search_input.hide()
        self._members_btn.hide()
        self._refresh_btn.hide()
        self._browser.hide()
        self._composer.hide()
        self._unselected_placeholder.hide()
        self.set_enabled(False)

    def show_voice_channel(self, channel, voice_states=None):
        self._activate_chat_ui()
        self._voice_channel = dict(channel or {})
        self._voice_states = list(voice_states or [])
        self._composer.hide()
        self._members_btn.setVisible(False)
        self._refresh_btn.setVisible(True)
        name = _html.escape(str((channel or {}).get("name") or "Voice"))
        connected = []
        streamers = []
        for state in self._voice_states:
            if not isinstance(state, dict):
                continue
            user = state.get("user") if isinstance(state.get("user"), dict) else {}
            label = _html.escape(str(user.get("global_name") or user.get("username") or state.get("username") or "User"))
            badges = []
            if state.get("self_mute") or state.get("mute"):
                badges.append("<span style='color:#ff9aa4;font-size:8pt;'>MIC MUTED</span>")
            if state.get("self_deaf") or state.get("deaf"):
                badges.append("<span style='color:#ff9aa4;font-size:8pt;'>DEAFENED</span>")
            state_html = " &nbsp; ".join(badges) if badges else "<span style='color:#8c93a6;font-size:8pt;'>CONNECTED</span>"
            connected.append(
                "<div style='display:flex;align-items:center;justify-content:space-between;gap:12px;"
                "padding:10px 12px;margin:5px 0;background:rgba(26,32,46,0.78);"
                "border:1px solid rgba(220,230,255,0.10);border-radius:9px;'>"
                f"<span style='font-size:10pt;font-weight:650;color:{theme.TXT_PRIMARY};'>{label}</span>"
                f"<span>{state_html}</span></div>"
            )
            if bool(state.get("self_stream")):
                streamers.append(
                    "<div style='display:flex;align-items:center;justify-content:space-between;gap:12px;"
                    "padding:11px 13px;margin:6px 0;background:rgba(237,66,69,0.09);"
                    "border:1px solid rgba(237,66,69,0.26);border-radius:10px;'>"
                    f"<span style='font-size:10pt;font-weight:750;color:{theme.TXT_PRIMARY};'>{label}</span>"
                    "<span style='background:#ed4245;color:white;border-radius:5px;"
                    "padding:3px 8px;font-size:8pt;font-weight:850;'>LIVE · SCREEN SHARE</span></div>"
                )
        if not connected:
            connected_html = f"<div style='color:{theme.TXT_FAINT};padding:14px 4px;'>{_t('No one is connected to this voice channel yet.')}</div>"
        else:
            connected_html = "".join(connected)
        if not streamers:
            streams_html = f"<div style='color:{theme.TXT_FAINT};padding:14px 4px;'>{_t('No active screen shares.')}</div>"
        else:
            streams_html = "".join(streamers)
        self._browser.setHtml(
            f"<div style='padding:24px;color:{theme.TXT_NORMAL};'>"
            f"<div style='font-size:21pt;font-weight:850;color:{theme.TXT_PRIMARY};'>🔊 {name}</div>"
            f"<div style='font-size:9pt;color:{theme.TXT_FAINT};margin:7px 0 22px;'>"
            f"{len(self._voice_states)} {_t('connected')}</div>"
            f"<div style='font-size:8pt;font-weight:850;letter-spacing:1px;color:#ff858e;margin-bottom:8px;'>"
            f"{_t('SCREEN SHARES')}</div>{streams_html}"
            f"<div style='font-size:8pt;font-weight:850;letter-spacing:1px;color:{theme.TXT_FAINT};"
            f"margin:22px 0 8px;'>{_t('IN VOICE')}</div>{connected_html}"
            f"<div style='margin-top:22px;padding:12px 14px;background:rgba(120,135,255,0.08);"
            f"border:1px solid rgba(140,155,255,0.16);border-radius:9px;color:{theme.TXT_MUTED};font-size:9pt;'>"
            f"{_t('Screen-share activity can be detected, but Discord does not provide bots with the live stream video.')}</div></div>"
        )
        self._browser.moveCursor(QTextCursor.Start)

    def set_member_toggle_visible(self, enabled: bool):
        self._members_toggle_enabled = bool(enabled)
        self._members_btn.setVisible(self._members_toggle_enabled and self._header_line.isVisible())
        if not enabled:
            self._members_btn.setChecked(False)

    def set_member_toggle_checked(self, checked: bool):
        self._members_btn.setChecked(bool(checked))

    def show_dm_landing(self):
        self._title_clickable = False
        self._title.setText("")
        self._meta.setText("")
        self._header_line.setVisible(False)
        self._header_divider.setVisible(False)
        self._search_input.clear()
        self._composer.setVisible(False)
        self._unselected_placeholder.hide()
        self._browser.show()
        self._browser.setHtml(
            f"<div style='text-align:center;padding:90px 20px;color:{theme.TXT_FAINT};'>"
            f"<div style='font-size:14pt;font-weight:600;color:{theme.TXT_NORMAL};'>"
            f"{_t('Select a conversation')}</div>"
            f"<div style='margin-top:8px;'>{_t('Choose a DM from the left to view messages.')}</div>"
            f"</div>"
        )
        self.set_enabled(False)

    def set_title(self, title: str, meta: str = "", clickable: bool = False):
        self._activate_chat_ui()
        self._title_clickable = clickable
        self._title.setCursor(Qt.PointingHandCursor if clickable else Qt.ArrowCursor)
        self._title.setText(title)
        self._meta.setText(meta)

    def set_enabled(self, enabled: bool):
        self._input.setEnabled(enabled)
        self._send_btn.setEnabled(enabled)
        self._attach_btn.setEnabled(enabled)
        self._clear_files_btn.setEnabled(enabled)
        if hasattr(self, "_emoji_btn"):
            self._emoji_btn.setEnabled(enabled)
        if hasattr(self, "_gif_btn"):
            self._gif_btn.setEnabled(enabled)
        if enabled:
            self._input.setFocus()

    def prefill_reply(self, author_name: str):
        mention = f"@{author_name} " if author_name else ""
        cur = self._input.toPlainText().strip()
        if not cur.startswith(mention.strip()):
            self._input.setPlainText((mention + cur).strip() + (" " if cur else ""))
        self._input.moveCursor(QTextCursor.End)
        self._input.setFocus()

    def show_loading(self):
        self._activate_chat_ui()
        self._browser.setHtml(
            f"<div style='color:{theme.TXT_FAINT};padding:16px;font-style:italic;'>"
            f"{_t('Loading messages…')}</div>"
        )

    def show_error(self, msg: str):
        self._activate_chat_ui()
        self._browser.setHtml(
            f"<div style='color:{theme.DANGER};padding:16px;'>"
            f"{_html.escape(msg)}</div>"
        )

    def show_server_welcome(self, server_name: str):
        self._activate_chat_ui()
        sn = _html.escape(server_name or "this server")
        self._browser.setHtml(
            f"<div style='text-align:center;padding:80px 16px;'>"
            f"<div style='font-size:28pt;font-weight:800;color:{theme.TXT_PRIMARY};'>"
            f"{_t('Welcome to')}<br>{sn}</div>"
            f"<div style='color:{theme.TXT_MUTED};margin-top:10px;font-size:12pt;'>"
            f"{_t('This is the beginning of this server.')}</div>"
            f"<div style='color:{theme.TXT_FAINT};margin-top:6px;font-size:10pt;'>"
            f"{_t('Pick a channel on the left to start reading.')}</div>"
            f"</div>"
        )
        self.set_enabled(False)

    def show_empty(self, where: str = "this channel"):
        self._activate_chat_ui()
        self._browser.setHtml(
            f"<div style='color:{theme.TXT_FAINT};padding:48px 16px;text-align:center;'>"
            f"<div style='font-size:24pt;'>💬</div>"
            f"<div style='font-size:12pt;font-weight:600;margin-top:12px;color:{theme.TXT_NORMAL};'>"
            f"{_t('No messages yet')}</div>"
            f"<div style='margin-top:6px;'>Nothing has been posted in {_html.escape(where)}.</div>"
            f"</div>"
        )

    def render_messages(self, messages: list, bot_user_id: str = "",
                        channel_name: str = "", reached_start: bool = True):
        self._activate_chat_ui()
        self._messages = list(messages)
        self._bot_user_id = str(bot_user_id or "")
        self._message_authors_index = {}
        for message in self._messages:
            author = message.get("author") if isinstance(message, dict) else None
            if isinstance(author, dict) and author.get("id") is not None:
                self._message_authors_index[str(author.get("id"))] = dict(author)
        def key(m):
            dt = _ts_parse(m.get("timestamp", "")) or datetime.min
            return dt
        self._messages.sort(key=key)
        html = self._build_html(self._messages, bot_user_id,
                                channel_name=channel_name, reached_start=reached_start)
        self._html_cache = html
        self._browser.setHtml(html)
        self._load_chat_avatars(self._messages)
        self._load_chat_media(self._messages)
        self._browser.moveCursor(QTextCursor.End)
        self._schedule_scroll_to_bottom()

    def _schedule_scroll_to_bottom(self):
        self._scroll_generation += 1
        generation = self._scroll_generation

        def apply():
            if generation != self._scroll_generation:
                return
            bar = self._browser.verticalScrollBar()
            bar.setValue(bar.maximum())

        
        
        
        for delay in (0, 40, 140, 300):
            QTimer.singleShot(delay, apply)

    def clear(self):
        self._scroll_generation += 1
        self._browser.clear()
        self._messages = []
        self._message_authors_index = {}

    def append_local_message(self, content: str, author: dict, attachments=None, message=None):
        now = datetime.now().astimezone().isoformat()
        msg = dict(message) if isinstance(message, dict) else {}
        msg.update({"id": msg.get("id") or "local", "type": 0,
                    "content": content, "timestamp": msg.get("timestamp") or now,
                    "author": msg.get("author") or (author or {}),
                    "attachments": attachments if attachments is not None else msg.get("attachments", [])})
        self._messages.append(msg)
        author_id = str((author or {}).get("id") or "")
        if author_id:
            self._message_authors_index[author_id] = dict(author or {})
            self._bot_user_id = author_id
        html = self._build_html(self._messages, author_id,
                                reached_start=False)
        self._html_cache = html
        self._browser.setHtml(html)
        self._load_chat_avatars(self._messages)
        self._load_chat_media(self._messages)
        self._browser.moveCursor(QTextCursor.End)
        self._schedule_scroll_to_bottom()

    
    def _render_message_body(self, m) -> str:
        parts = []

        system_type = int(m.get("type", 0) or 0)
        if system_type != 0:
            system_text = self._system_message_text(m, system_type)
            if system_text:
                parts.append(
                    f"<div style='margin:4px 0;padding:8px 12px;background:{theme.BG_SELECTED};"
                    f"border-left:3px solid {theme.BRAND};border-radius:4px;color:{theme.TXT_NORMAL};'>"
                    f"{_html.escape(system_text)}</div>"
                )

        body = self._render_content(m.get("content") or "")
        if body:
            parts.append(body)

        attachments = m.get("attachments") or []
        if isinstance(attachments, dict):
            attachments = [attachments]
        for att in attachments:
            fname = att.get("filename") or "attachment"
            url = att.get("url") or att.get("proxy_url") or ""
            ctype = att.get("content_type") or att.get("contentType") or ""
            size_text = _fmt_size(int(att.get("size", 0) or 0))
            dl_href = _dl_href(url, fname)
            if _is_image(fname, ctype) and url:
                parts.append(
                    f"<div style='margin:6px 0;'>"
                    f"<img src='{_html.escape(url)}' style='max-width:400px;max-height:300px;"
                    f"border-radius:8px;' alt='{_html.escape(fname)}'/><br>"
                    f"<a href='{dl_href}' style='color:#e0e4ff;"
                    f"background-color:rgba(112,128,255,0.12);border:1px solid rgba(160,174,255,0.28);"
                    f"font-size:8pt;font-weight:700;letter-spacing:0.3px;"
                    f"text-decoration:none;padding:5px 10px;border-radius:6px;'>"
                    f"&#8595;&nbsp; {_html.escape(fname)}{(' &middot; ' + size_text) if size_text else ''}</a></div>"
                )
            else:
                parts.append(
                    f"<table cellpadding='0' cellspacing='0' style='margin:6px 0;'><tr><td "
                    f"style='background:{theme.BG_RAIL};border:1px solid {theme.DIV_SOFT};"
                    f"border-radius:8px;padding:12px 14px;'>"
                    f"<img src='{_ATTACH_URI}' width='18' height='18' style='vertical-align:middle;'/> "
                    f"<span style='color:{theme.TXT_LINK};font-weight:600;'>{_html.escape(fname)}</span>"
                    f"<span style='color:{theme.TXT_FAINT};font-size:8pt;'>"
                    f"{('&nbsp;&nbsp;' + size_text) if size_text else ''}</span>"
                    f"&nbsp;&nbsp;&nbsp;"
                    f"<a href='{dl_href}' style='background:rgba(145,158,255,0.22);color:#f1f3ff;"
                    f"border:1px solid rgba(175,188,255,0.36);text-decoration:none;"
                    f"padding:7px 14px;border-radius:8px;font-size:8pt;"
                    f"font-weight:800;letter-spacing:0.35px;'>"
                    f"&#8595;&nbsp; {_t('Download')}</a>"
                    f"</td></tr></table>"
                )

        for emb in (m.get("embeds") or []):
            title = emb.get("title") or ""
            desc = emb.get("description") or ""
            col = emb.get("color", 0) or 0
            bar_color = f"#{col:06x}" if col else "#5865f2"
            eparts = []
            emb_author = (emb.get("author") or {}).get("name")
            if emb_author:
                eparts.append(f"<div style='color:{theme.TXT_MUTED};font-size:9pt;'>{_html.escape(emb_author)}</div>")
            if title:
                t_html = f"<b>{_html.escape(title)}</b>"
                if emb.get("url"):
                    t_html = f"<a href='{_html.escape(emb['url'])}' style='color:{theme.TXT_LINK};'>{t_html}</a>"
                eparts.append(t_html)
            if desc:
                eparts.append(f"<div style='margin-top:4px;'>{_html.escape(desc[:1000]).replace(chr(10), '<br>')}</div>")
            for field in (emb.get("fields") or []):
                eparts.append(
                    f"<div style='margin-top:6px;'><b>{_html.escape(str(field.get('name') or ''))}</b><br>"
                    f"{_html.escape(str(field.get('value') or '')).replace(chr(10), '<br>')}</div>")
            image = (emb.get("image") or {}).get("url") or (emb.get("thumbnail") or {}).get("url")
            if image:
                eparts.append(f"<img src='{_html.escape(image)}' style='max-width:380px;max-height:220px;border-radius:4px;margin-top:6px;'/>")
            footer = (emb.get("footer") or {}).get("text")
            if footer:
                eparts.append(f"<div style='color:{theme.TXT_FAINT};font-size:8pt;margin-top:6px;'>{_html.escape(footer)}</div>")
            if eparts:
                parts.append(
                    f"<table cellpadding='0' cellspacing='0' style='margin:6px 0;'><tr>"
                    f"<td style='background:{bar_color};width:3px;'></td>"
                    f"<td style='background:{theme.BG_POPUP_SOLID};padding:10px 14px;'>"
                    + "".join(eparts) + "</td></tr></table>"
                )

        for sticker in (m.get("sticker_items") or m.get("stickers") or []):
            sid = sticker.get("id")
            fmt = sticker.get("format_type", 1)
            ext = "gif" if fmt == 4 else "png"
            if sid:
                url = f"https://cdn.discordapp.com/stickers/{sid}.{ext}?size=160"
                parts.append(
                    f"<div style='margin:6px 0;'><img src='{url}' style='max-width:160px;max-height:160px;'/></div>")

        if m.get("edited_timestamp"):
            parts.append(
                f"<span style='color:{theme.TXT_FAINT};font-size:{theme.FS_TINY}pt;'> " + _t('(edited)') + "</span>")

        return "".join(parts)

    def _build_html(self, messages: list, bot_user_id: str,
                    channel_name: str = "", reached_start: bool = True) -> str:
        out = ["<div style='height:10px;'></div>"]

        if reached_start and channel_name:
            cn = _html.escape(channel_name)
            out.append(
                f"<div style='padding:20px 16px 8px 16px;'>"
                f"<div style='font-size:26pt;font-weight:800;color:{theme.TXT_PRIMARY};'>"
                f"{_t('Welcome to')} #{cn}!</div>"
                f"<div style='color:{theme.TXT_MUTED};margin-top:4px;font-size:11pt;'>"
                f"{_t('This is the start of the')} #{cn} {_t('channel.')}</div>"
                f"<div style='border-bottom:1px solid {theme.DIV_SOFT};margin-top:16px;'></div>"
                f"</div>"
            )

        if not messages:
            if reached_start and channel_name:
                return "<div>" + "".join(out) + "</div>"
            return (f"<div style='color:{theme.TXT_FAINT};padding:48px 16px;text-align:center;'>"
                    f"{_t('No messages')}</div>")

        AV = 40
        GUTTER = 56

        def flush(group):
            if not group:
                return
            head = group[0]
            author = head.get("author", {}) or {}
            uid = str(author.get("id") or "")
            uname = author.get("global_name") or author.get("username") or "Unknown"
            is_bot = bool(author.get("bot", False))
            flags = int(author.get("public_flags") or 0)
            verified = bool(is_bot and (flags & (1 << 16)))
            ts = _ts_parse(head.get("timestamp", ""))

            if uid:
                avatar_cell = (
                    f"<a href='user://{_html.escape(uid)}'>"
                    f"<img src='avatar://{_html.escape(uid)}' width='{AV}' height='{AV}'/></a>")
            else:
                initial = _html.escape((uname or "?")[:1].upper())
                avatar_cell = (
                    f"<table cellpadding='0' cellspacing='0'><tr><td width='{AV}' height='{AV}' "
                    f"align='center' valign='middle' style='background:#404249;color:#fff;"
                    f"font-weight:700;'>{initial}</td></tr></table>")

            badge = ""
            if is_bot:
                badge = (f"&nbsp;<span style='background-color:#5865f2;color:#ffffff;"
                         f"font-size:7.5pt;font-weight:600;padding:0px 4px;border-radius:3px;'>"
                         f"{'&#10003; APP' if verified else 'APP'}</span>")

            name_color = theme.BRAND if is_bot else theme.TXT_PRIMARY
            header = (
                f"<div style='margin:0 0 2px 0;'>"
                f"<a href='user://{_html.escape(uid)}' style='color:{name_color};"
                f"text-decoration:none;font-weight:600;font-size:11pt;'>{_html.escape(uname)}</a>"
                f"{badge}&nbsp;&nbsp;"
                f"<span style='color:{theme.TXT_FAINT};font-size:{theme.FS_SMALL}pt;'>"
                f"{_html.escape(_fmt_time(ts))}</span></div>"
            )

            bodies = []
            for idx, msg in enumerate(group):
                ref = msg.get("referenced_message")
                if ref:
                    ref_auth = (ref.get("author") or {}).get("username") or "someone"
                    ref_body = (ref.get("content") or "").strip()[:140]
                    bodies.append(
                        f"<div style='color:{theme.TXT_FAINT};font-size:9pt;margin:0 0 3px 0;"
                        f"border-left:2px solid #4e5058;padding-left:8px;'>"
                        f"<b>@{_html.escape(ref_auth)}</b> {_html.escape(ref_body)}</div>")
                mts = _ts_parse(msg.get("timestamp", ""))
                tip = _html.escape(_fmt_short(mts)) if mts else ""
                inner = self._render_message_body(msg)
                if not inner:
                    continue
                mid = _html.escape(str(msg.get("id") or ""))
                bodies.append(
                    f"<a href='msg://{mid}' style='color:inherit;text-decoration:none;'>"
                    f"<div style='color:{theme.TXT_NORMAL};line-height:1.42;"
                    f"margin:{'0' if idx == 0 else '2px'} 0 0 0;' title='{tip}'>{inner}</div>"
                    f"</a>")

            out.append(
                f"<table width='100%' cellpadding='0' cellspacing='0' "
                f"style='margin:14px 0 0 0;'><tr>"
                f"<td width='{GUTTER}' valign='top' style='padding:2px 0 0 16px;'>{avatar_cell}</td>"
                f"<td valign='top' style='padding-right:16px;'>{header}{''.join(bodies)}</td>"
                f"</tr></table>"
            )

        group = []
        prev_uid = None
        prev_time = None
        prev_bot = False
        prev_date = None

        for m in messages:
            mdt = _ts_parse(m.get("timestamp", ""))
            mdate = mdt.date() if mdt else None
            author = m.get("author", {}) or {}
            uid = str(author.get("id") or "")
            is_bot = bool(author.get("bot", False))

            if mdate is not None and mdate != prev_date:
                flush(group); group = []
                prev_uid, prev_time = None, None
                label = _html.escape(_fmt_date_divider(mdt))
                out.append(
                    f"<div style='text-align:center;margin:18px 16px 2px 16px;"
                    f"border-top:1px solid {theme.DIV_SOFT};'>"
                    f"<span style='color:{theme.TXT_FAINT};font-size:8pt;font-weight:700;"
                    f"background:{theme.BG_CHAT_SOLID};padding:0 8px;'>{label}</span></div>")
            prev_date = mdate

            close = (prev_time is not None and mdt is not None
                     and (mdt - prev_time) <= _GROUPING_GAP)
            if group and uid == prev_uid and close and is_bot == prev_bot and not m.get("referenced_message"):
                group.append(m)
            else:
                flush(group)
                group = [m]
            prev_uid, prev_time, prev_bot = uid, mdt, is_bot

        flush(group)
        return "<div>" + "".join(out) + "</div>"
    def _load_chat_avatars(self, messages):
        self._chat_avatar_loaders = []
        seen = set()
        for message in messages:
            author = message.get("author", {}) or {}
            uid = str(author.get("id") or "")
            if not uid or uid in seen:
                continue
            seen.add(uid)
            if uid not in self._chat_avatar_pixmaps:
                try:
                    nm = author.get("global_name") or author.get("username") or "?"
                    ph = circular_pixmap(placeholder_pixmap(nm, 40), 40)
                    self._chat_avatar_pixmaps[uid] = ph
                    self._browser.document().addResource(
                        QTextDocument.ImageResource, QUrl(f"avatar://{uid}"), ph)
                except Exception:
                    pass
            url = self._avatar_url(uid, author.get("avatar"))
            loader = AvatarLoader(url, self)
            loader.loaded.connect(lambda pix, u=uid: self._on_chat_avatar(u, pix))
            self._chat_avatar_loaders.append(loader)
            loader.start()

    def _on_chat_avatar(self, uid, pix):
        if not pix or pix.isNull():
            return
        self._chat_avatar_pixmaps[uid] = circular_pixmap(pix, 40)
        self._browser.document().addResource(
            QTextDocument.ImageResource, QUrl(f"avatar://{uid}"),
            self._chat_avatar_pixmaps[uid]
        )
        
        self._schedule_resource_refresh()

    def _schedule_resource_refresh(self):
        if not self._html_cache or self._resource_refresh_pending:
            return
        self._resource_refresh_pending = True
        QTimer.singleShot(45, self._refresh_chat_resources)

    def _refresh_chat_resources(self):
        self._resource_refresh_pending = False
        if not self._html_cache:
            return
        bar = self._browser.verticalScrollBar()
        was_at_bottom = bar.value() >= bar.maximum() - 3
        old_value = bar.value()
        cursor = self._browser.textCursor()
        self._browser.setHtml(self._html_cache)
        self._browser.setTextCursor(cursor)
        if was_at_bottom:
            self._schedule_scroll_to_bottom()
        else:
            QTimer.singleShot(0, lambda v=old_value, sb=bar: sb.setValue(min(v, sb.maximum())))

    @staticmethod
    def _animated_media_url(url):
        return bool(re.search(r"\.(gif|apng|webp)(?:[?#]|$)", str(url or "").lower()))

    def _load_chat_media(self, messages):
        urls = set()
        animated_urls = set()
        for message in messages:
            attachments = message.get("attachments") or []
            if isinstance(attachments, dict):
                attachments = [attachments]
            for att in attachments:
                url = str(att.get("url") or att.get("proxy_url") or "")
                fname = str(att.get("filename") or "")
                ctype = str(att.get("content_type") or att.get("contentType") or "").lower()
                if _is_image(fname, ctype) and url:
                    urls.add(url)
                    if "gif" in ctype or self._animated_media_url(fname) or self._animated_media_url(url):
                        animated_urls.add(url)
            for emb in (message.get("embeds") or []):
                for obj in (emb.get("image"), emb.get("thumbnail")):
                    if isinstance(obj, dict) and obj.get("url"):
                        url = str(obj["url"])
                        urls.add(url)
                        if self._animated_media_url(url):
                            animated_urls.add(url)
            for sticker in (message.get("sticker_items") or message.get("stickers") or []):
                sid = sticker.get("id")
                if sid:
                    urls.add(f"https://cdn.discordapp.com/stickers/{sid}.png?size=160")
            escaped_content = _html.escape(message.get("content") or "")
            for animated, eid in re.findall(r"&lt;(a?):[A-Za-z0-9_~]+:(\d+)&gt;", escaped_content):
                url = f"https://cdn.discordapp.com/emojis/{eid}.{'gif' if animated else 'png'}?size=32"
                urls.add(url)
                if animated:
                    animated_urls.add(url)

        
        for movie in list(self._chat_movies.values()):
            try:
                movie.stop()
                movie.deleteLater()
            except RuntimeError:
                pass
        self._chat_movies.clear()
        for buffer in list(self._chat_movie_buffers):
            try:
                buffer.close()
                buffer.deleteLater()
            except RuntimeError:
                pass
        self._chat_movie_buffers = []
        self._chat_media_loaders = []
        self._chat_animated_loaders = []
        for url in urls:
            if url in animated_urls:
                loader = ImageBytesLoader([url], self)
                loader.loaded.connect(lambda data, u=url: self._on_animated_chat_media(u, data))
                self._chat_animated_loaders.append(loader)
                loader.start()
            else:
                loader = AvatarLoader(url, self)
                loader.loaded.connect(lambda pix, u=url: self._on_chat_media(u, pix))
                self._chat_media_loaders.append(loader)
                loader.start()

    def _on_animated_chat_media(self, url, data):
        if not data:
            return
        buffer = QBuffer(self)
        buffer.setData(QByteArray(data))
        if not buffer.open(QIODevice.ReadOnly):
            return
        movie = QMovie(buffer, QByteArray(), self)
        if not movie.isValid():
            movie.deleteLater()
            image = QImage.fromData(data)
            if not image.isNull():
                self._browser.document().addResource(
                    QTextDocument.ImageResource, QUrl(url), QPixmap.fromImage(image)
                )
                self._schedule_resource_refresh()
            return
        try:
            movie.jumpToFrame(0)
            frame_size = movie.currentPixmap().size()
            if frame_size.isValid() and frame_size.width() > 420:
                movie.setScaledSize(frame_size.scaled(420, 300, Qt.KeepAspectRatio))
        except Exception:
            pass
        self._chat_movie_buffers.append(buffer)
        self._chat_movies[url] = movie
        movie.frameChanged.connect(lambda _frame, u=url, m=movie: self._on_animated_chat_frame(u, m))
        movie.start()
        self._on_animated_chat_frame(url, movie)

    def _on_animated_chat_frame(self, url, movie):
        try:
            pix = movie.currentPixmap()
            if pix is None or pix.isNull():
                return
            self._browser.document().addResource(QTextDocument.ImageResource, QUrl(url), pix)
            self._schedule_resource_refresh()
        except RuntimeError:
            pass

    def _on_chat_media(self, url, pix):
        if not pix or pix.isNull():
            return
        self._browser.document().addResource(QTextDocument.ImageResource, QUrl(url), pix)
        self._schedule_resource_refresh()

    @staticmethod
    def _avatar_url(uid: str, avatar_hash: str) -> str:
        if not uid:
            return ""
        if not avatar_hash:
            
            from .avatar import default_avatar_url
            return default_avatar_url(uid)
        ext = "webp" if str(avatar_hash).startswith("a_") else "png"
        return f"https://cdn.discordapp.com/avatars/{uid}/{avatar_hash}.{ext}?size=64"

    @staticmethod
    def _render_content(raw: str) -> str:
        if not raw:
            return ""
        txt = _html.escape(raw)
        
        txt = re.sub(r"```([\s\S]*?)```", r"<pre style='background:#2b2d31;padding:8px 10px;border-radius:4px;margin:4px 0;'>\1</pre>", txt)
        txt = re.sub(r"`([^`\n]+)`", r"<code style='background:#2b2d31;padding:1px 4px;border-radius:3px;'>\1</code>", txt)
        txt = re.sub(r"\*\*([^*\n]+)\*\*", r"<b>\1</b>", txt)
        txt = re.sub(r"\*([^*\n]+)\*", r"<i>\1</i>", txt)
        txt = re.sub(r"__([^_\n]+)__", r"<u>\1</u>", txt)
        
        txt = re.sub(r"&lt;@!?(\d+)&gt;", lambda m: f"<span style='background:#4e5058;color:#c9cdcf;border-radius:3px;padding:0 3px;'>@user</span>", txt)
        txt = re.sub(r"&lt;#(\d+)&gt;", lambda m: f"<span style='color:{theme.BRAND};'>#channel</span>", txt)
        txt = re.sub(r"&lt;@&amp;(\d+)&gt;", lambda m: f"<span style='background:#4e5058;color:#c9cdcf;border-radius:3px;padding:0 3px;'>@role</span>", txt)
        
        txt = re.sub(
            r"&lt;(a?):([A-Za-z0-9_~]+):(\d+)&gt;",
            lambda m: f"<img src='https://cdn.discordapp.com/emojis/{m.group(3)}.{'gif' if m.group(1) else 'png'}?size=32' width='22' height='22' style='vertical-align:middle;' alt=':{m.group(2)}:'/>",
            txt,
        )
        
        txt = re.sub(r"(https?://[^\s<]+)", r"<a href='\1' style='color:" + theme.TXT_LINK + r";'>\1</a>", txt)
        
        txt = txt.replace("\n", "<br>")
        return f"<div>{txt}</div>"

    @staticmethod
    def _system_message_text(message: dict, message_type: int) -> str:
        names = {7: "Welcome to the server!", 8: "A member boosted this server.",
                 9: "This server reached a new boost level.", 10: "This server reached a new boost level.",
                 11: "This server reached a new boost level.", 12: "A member started a thread.",
                 6: "A pinned message was added."}
        return names.get(message_type, "")

    
    def _pick_attachments(self):
        paths, _selected = QFileDialog.getOpenFileNames(
            self, _t("Attach files"), "", _t("All files (*)")
        )
        if not paths:
            return
        self.add_pending_files(paths)

    def _refresh_pending_files(self):
        lay = self._pending_cards_lay
        while lay.count():
            it = lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.deleteLater()
        if not self._pending_files:
            self._pending_files_row.setVisible(False)
            return
        for path in self._pending_files:
            lay.addWidget(self._make_attach_card(path))
        lay.addStretch()
        self._pending_files_row.setVisible(True)

    def _make_attach_card(self, path):
        from PySide6.QtGui import QPixmap
        card = QFrame()
        card.setFixedHeight(54)
        card.setStyleSheet(
            "QFrame{background:rgba(255,255,255,0.045);border:1px solid "
            "rgba(220,230,255,0.12);border-radius:8px;}")
        cl = QHBoxLayout(card)
        cl.setContentsMargins(8, 6, 6, 6)
        cl.setSpacing(8)

        name = Path(path).name
        thumb = QLabel()
        thumb.setFixedSize(40, 40)
        thumb.setStyleSheet("background:rgba(0,0,0,0.25);border:0;border-radius:5px;")
        thumb.setAlignment(Qt.AlignCenter)
        if _is_image(name):
            try:
                pm = QPixmap(path)
                if not pm.isNull():
                    thumb.setPixmap(pm.scaled(40, 40, Qt.KeepAspectRatioByExpanding,
                                              Qt.SmoothTransformation))
            except Exception:
                pass
        if not thumb.pixmap():
            ext = (Path(path).suffix or "?").lstrip(".").upper()[:4]
            thumb.setText(ext)
            thumb.setStyleSheet(
                "background:rgba(0,0,0,0.25);border:0;border-radius:5px;"
                f"color:{theme.TXT_MUTED};font-size:8pt;font-weight:700;")
        cl.addWidget(thumb)

        info = QVBoxLayout()
        info.setContentsMargins(0, 0, 0, 0)
        info.setSpacing(1)
        short = name if len(name) <= 22 else name[:19] + "…"
        n = QLabel(short)
        n.setToolTip(name)
        n.setStyleSheet(f"color:{theme.TXT_NORMAL};background:transparent;border:0;"
                        f"font-size:{theme.FS_SMALL}pt;font-weight:600;")
        info.addWidget(n)
        try:
            sz = _fmt_size(os.path.getsize(path))
        except Exception:
            sz = ""
        s = QLabel(sz)
        s.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;border:0;font-size:8pt;")
        info.addWidget(s)
        cl.addLayout(info)

        rm = QPushButton("×")
        rm.setFixedSize(18, 18)
        rm.setCursor(Qt.PointingHandCursor)
        rm.setStyleSheet(
            "QPushButton{background:transparent;color:#aeb4c2;border:0;font-size:11pt;}"
            "QPushButton:hover{color:#ffb2b9;}")
        rm.clicked.connect(lambda _=False, p=path: self._remove_pending_file(p))
        cl.addWidget(rm, 0, Qt.AlignTop)
        return card

    def _remove_pending_file(self, path):
        self._pending_files = [p for p in self._pending_files if p != path]
        self._refresh_pending_files()

    def add_pending_files(self, paths):
        merged = list(dict.fromkeys(self._pending_files + [os.fspath(p) for p in paths]))
        if len(merged) > 10:
            QMessageBox.warning(self, _t("Too many files"),
                                _t("You can attach up to 10 files to one message."))
            merged = merged[:10]
        self._pending_files = merged
        self._refresh_pending_files()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self._set_drop_active(True)
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dragLeaveEvent(self, event):
        self._set_drop_active(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        self._set_drop_active(False)
        md = event.mimeData()
        if not md.hasUrls():
            super().dropEvent(event)
            return
        paths = []
        for u in md.urls():
            p = u.toLocalFile()
            if p and os.path.isfile(p):
                paths.append(p)
        if paths:
            self.add_pending_files(paths)
            self._input.setFocus()
        event.acceptProposedAction()

    def _set_drop_active(self, on):
        ov = getattr(self, "_drop_overlay", None)
        if ov is None:
            return
        ov.setVisible(bool(on))
        if on:
            ov.resize(self.size())
            ov.raise_()

    def _clear_pending_files(self):
        self._pending_files = []
        self._refresh_pending_files()

    def _autosize_input(self, *_):
        try:
            doc_h = self._input.document().size().height()
            h = int(max(34, min(120, doc_h + 12)))
            if h != self._input.height():
                self._input.setFixedHeight(h)
        except Exception:
            pass

    def _on_send_click(self):
        text = self._input.toPlainText().strip()
        if not text and not self._pending_files:
            return
        spoiler = bool(re.search(r"\{\{\s*spoiler\s*\}\}", text, re.I))
        if spoiler:
            text = re.sub(r"\{\{\s*spoiler\s*\}\}", " ", text, flags=re.I)
            text = re.sub(r"[ \t]{2,}", " ", text).strip()
        if self._pending_files:
            self.attachments_send_requested.emit(text, list(self._pending_files), spoiler)
        else:
            self.send_requested.emit(text)

    def clear_input(self):
        self._input.clear()
        self._clear_pending_files()

    
    def _on_anchor_clicked(self, qurl):
        href = qurl.toString()
        if qurl.scheme().lower() == "msg" or href.startswith("msg://"):

            return
        if qurl.scheme().lower() == "user" or href.startswith("user://"):
            uid = str(qurl.host() or qurl.path().lstrip("/") or "").strip()
            author = self._message_authors_index.get(uid)
            if author:
                self.user_avatar_clicked.emit(dict(author))
            return
        if href.startswith("dldl:"):
            import base64 as _b64, json as _json
            try:
                data = _json.loads(_b64.urlsafe_b64decode(href[5:].encode("ascii")).decode("utf-8"))
                self._download_attachment(data.get("u", ""), data.get("f", "attachment"))
            except Exception as ex:
                QMessageBox.warning(self, _t("Download failed"), str(ex))
            return
        
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(qurl)

    def _find_message(self, message_id):
        for m in self._messages:
            if str(m.get("id") or "") == str(message_id):
                return m
        return None

    def _on_chat_context_menu(self, pos):
        href = self._browser.anchorAt(pos)
        if not href.startswith("msg://"):
            self._browser.createStandardContextMenu(pos).exec(self._browser.mapToGlobal(pos))
            return
        mid = href[len("msg://"):]
        msg = self._find_message(mid)
        if not msg:
            return
        author = msg.get("author") or {}
        is_own = bool(self._bot_user_id) and str(author.get("id") or "") == self._bot_user_id
        system_msg = int(msg.get("type", 0) or 0) != 0

        menu = QMenu(self)
        menu.setStyleSheet(
            f"QMenu{{background:{theme.BG_POPUP};color:{theme.TXT_NORMAL};"
            f"border:1px solid {theme.GLASS_BORDER};border-radius:9px;padding:5px;}}"
            f"QMenu::item{{padding:7px 26px 7px 12px;border-radius:6px;}}"
            f"QMenu::item:selected{{background:{theme.BG_SELECTED};color:{theme.TXT_PRIMARY};}}"
            f"QMenu::separator{{height:1px;background:{theme.DIV_SOFT};margin:5px 8px;}}"
        )
        act_copy = menu.addAction(_t("Copy text"))
        act_copy_id = menu.addAction(_t("Copy message ID"))
        act_reply = None if system_msg else menu.addAction(_t("Reply"))
        act_react = None if system_msg else menu.addAction(_t("Add reaction…"))
        menu.addSeparator()
        pinned = bool(msg.get("pinned"))
        act_pin = menu.addAction(_t("Unpin message") if pinned else _t("Pin message"))
        act_edit = None
        act_delete = None
        if is_own and not system_msg:
            menu.addSeparator()
            act_edit = menu.addAction(_t("Edit message"))
            act_delete = menu.addAction(_t("Delete message"))
        elif not system_msg:

            act_delete = menu.addAction(_t("Delete message"))

        chosen = menu.exec(self._browser.mapToGlobal(pos))
        if chosen is None:
            return
        if chosen is act_copy:
            QApplication.clipboard().setText(str(msg.get("content") or ""))
        elif chosen is act_copy_id:
            QApplication.clipboard().setText(str(msg.get("id") or ""))
        elif act_reply is not None and chosen is act_reply:
            self.message_action_requested.emit("reply", msg)
        elif act_react is not None and chosen is act_react:
            self.message_action_requested.emit("react", msg)
        elif chosen is act_pin:
            self.message_action_requested.emit("unpin" if pinned else "pin", msg)
        elif act_edit is not None and chosen is act_edit:
            self.message_action_requested.emit("edit", msg)
        elif act_delete is not None and chosen is act_delete:
            self.message_action_requested.emit("delete", msg)

    def _download_attachment(self, url: str, filename: str):
        if not url:
            QMessageBox.warning(self, _t("Download failed"), _t("This attachment has no URL."))
            return
        
        save_path, _sel = QFileDialog.getSaveFileName(
            self, _t("Save attachment"), filename
        )
        if not save_path:
            return
        
        def worker():
            err = None
            try:
                import urllib.request as _ur
                req = _ur.Request(url, headers={"User-Agent": "Mozilla/5.0 11tool/1.0"})
                with _ur.urlopen(req, timeout=30) as resp:
                    data = resp.read()
                with open(save_path, "wb") as f:
                    f.write(data)
            except Exception as ex:
                err = str(ex)
            try:
                self._download_finished.emit(save_path, err)
            except RuntimeError:
                pass
        threading.Thread(target=worker, daemon=True).start()

    def _download_done(self, path, err):
        if err:
            QMessageBox.warning(self, _t("Download failed"), err)
        else:
            QMessageBox.information(
                self, _t("Download complete"),
                f"{_t('Saved to')}:\n{path}",
            )

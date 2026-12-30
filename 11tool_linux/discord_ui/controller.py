
import threading
import time
import traceback
import os
import tempfile
from datetime import datetime, timedelta, timezone
from PySide6.QtCore import Qt, Signal, QTimer, QObject, QEvent, QSize
from PySide6.QtGui import (QFont, QColor, QPainter, QPainterPath, QLinearGradient, QPen, QBrush, QPixmap, QIcon)
from PySide6.QtWidgets import QGraphicsDropShadowEffect
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QStackedWidget, QFrame, QPushButton,
    QLineEdit, QLabel, QScrollArea, QSizePolicy, QComboBox, QMessageBox, QInputDialog,
    QSplitter, QApplication, QDialog,
)

from . import theme
from . import icons
from .i18n import t
from .server_rail import ServerRail
from .sidebar import Sidebar
from .chat_view import ChatView
from .member_panel import MemberPanel
from .profile import ProfilePopup, GuildInfoDialog
from .server_settings import ServerSettingsDialog


class _LoginGlassCard(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setStyleSheet("background:transparent;border:0;")

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect().adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(r.x(), r.y(), r.width(), r.height(), theme.R_PANEL + 5, theme.R_PANEL + 5)
        p.setClipPath(path)

        base = QColor(theme.BG_POPUP_SOLID)
        base.setAlpha(242)
        p.fillRect(r, base)
        gloss = QLinearGradient(r.topLeft(), r.bottomLeft())
        hi = QColor(theme.TXT_PRIMARY); hi.setAlpha(22)
        lo = QColor(theme.TXT_PRIMARY); lo.setAlpha(0)
        gloss.setColorAt(0.0, hi)
        gloss.setColorAt(0.42, lo)
        p.fillRect(r, QBrush(gloss))
        p.setClipping(False)

        rim = QColor(theme.GLASS_RIM)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(rim, 1.25))
        p.drawRoundedRect(r.adjusted(0.7, 0.7, -0.7, -0.7), theme.R_PANEL + 5, theme.R_PANEL + 5)
        p.end()



class _AsyncBridge(QObject):
    completed = Signal(object)


class _ProfileOutsideClickFilter(QObject):
    def __init__(self, popup, parent=None):
        super().__init__(parent)
        self._popup = popup

    def eventFilter(self, watched, event):
        if event.type() == QEvent.MouseButtonPress:
            popup = self._popup
            try:
                if popup is not None and popup.isVisible():
                    app = QApplication.instance()
                    modal = app.activeModalWidget() if app is not None else None
                    
                    
                    if modal is not None and modal is not popup:
                        return False
                    try:
                        point = event.globalPosition().toPoint()
                    except AttributeError:
                        point = event.globalPos()
                    if not popup.frameGeometry().contains(point):
                        popup.close()
                        
                        
                        return False
            except RuntimeError:
                pass
        return False


class _EmbeddedPageOutsideClickFilter(QObject):
    def __init__(self, page, ignore_widget=None, parent=None):
        super().__init__(parent)
        self._page = page
        self._ignore_widget = ignore_widget

    def eventFilter(self, watched, event):
        if event.type() != QEvent.MouseButtonPress:
            return False
        page = self._page
        try:
            if page is None or not page.isVisible():
                return False
            if watched is self._ignore_widget:
                return False
            from PySide6.QtWidgets import QApplication
            app = QApplication.instance()
            modal = app.activeModalWidget() if app is not None else None
            if modal is not None and modal is not page:
                return False
            try:
                point = event.globalPosition().toPoint()
            except AttributeError:
                point = event.globalPos()
            inside = page.rect().contains(page.mapFromGlobal(point))
            if not inside:
                page.reject()
                return False
        except RuntimeError:
            return False
        return False


class DiscordPage(QWidget):

    logged_in = Signal(object)
    logged_out = Signal()

    def __init__(self, api, parent=None, load_dm_cache=None, save_dm_cache=None):
        super().__init__(parent)
        self._api = api
        if getattr(self, "_api_count_timer", None) is not None:
            self._api_count_timer.stop()
        self._token = ""
        self._me = {}
        self._guilds = []
        self._guild_owner_by_id = {}
        self._current_guild = None
        self._current_channel = None
        self._current_roles = []
        self._mode = "dm"  
        self._members_request_seq = 0
        self._channel_request_seq = 0
        self._member_cache_by_guild = {}
        self._guild_channels_by_id = {}
        self._workspace_layout_seq = 0
        self._members_panel_visible = True
        self._api_windows = [(3600, "1h"), (600, "10m"), (60, "1m")]
        self._api_window_idx = 0

        
        
        
        self._load_dm_cache = load_dm_cache or (lambda: [])
        self._save_dm_cache = save_dm_cache or (lambda _d: None)
        self._dm_channels = []     
        self._dm_gateway = None
        self._voice_states_by_guild = {}
        self._presence_gateway_available = False
        self._presence_rebuild_timer = QTimer(self)
        self._presence_rebuild_timer.setSingleShot(True)
        self._presence_rebuild_timer.setInterval(900)
        self._presence_rebuild_timer.timeout.connect(self._apply_current_channel_members)
        self._shutting_down = False
        self._profile_click_filter = None
        self._profile_popup = None
        self._guild_info_dialog = None
        self._self_profile_click_filter = None
        self._self_profile_dialog = None
        self._server_settings_dialog = None
        self._settings_click_filter = None
        self._self_profile_dialog = None

        
        
        self.setStyleSheet(
            "background:transparent;border:0;"
            "QWidget{font-family:'Pretendard','Segoe UI','Noto Sans KR',sans-serif;}"
            "QLabel{border:0;outline:0;}"
        )
        root = QVBoxLayout(self); root.setContentsMargins(0, 0, 0, 0)
        self._stack = QStackedWidget(); self._stack.setStyleSheet("background:transparent;")
        root.addWidget(self._stack)

        self._stack.addWidget(self._build_login())
        self._stack.addWidget(self._build_main())
        self._stack.setCurrentIndex(0)

        self._bridge = _AsyncBridge(self)
        self._bridge.completed.connect(self._on_async_done, Qt.QueuedConnection)
        self._api_count_timer = QTimer(self)
        self._api_count_timer.setInterval(1000)
        self._api_count_timer.timeout.connect(self._refresh_api_call_count)

        
        
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self.shutdown)

    
    def shutdown(self):
        if self._shutting_down:
            return
        self._shutting_down = True
        self._close_profile_popup()
        timer = getattr(self, "_member_refresh_timer", None)
        if timer is not None:
            timer.stop()
        self._stop_dm_gateway(timeout_ms=12000)

    def closeEvent(self, event):
        self.shutdown()
        super().closeEvent(event)

    def logout(self):
        self._close_profile_popup()
        self._stop_dm_gateway(timeout_ms=10000)
        self._token = ""
        self._me = {}
        self._guilds = []
        self._guild_owner_by_id = {}
        self._presence_gateway_available = False
        if self._presence_rebuild_timer is not None:
            self._presence_rebuild_timer.stop()
        self._current_guild = None
        self._current_channel = None
        self._dm_channels = []
        self._token_input.clear()
        self._login_status.setText("")
        self._login_btn.setEnabled(True)
        self._stack.setCurrentIndex(0)
        self.logged_out.emit()

    def is_logged_in(self):
        try:
            return self._stack.currentIndex() != 0
        except Exception:
            return False

    def refresh_saved_tokens(self, labeled_tokens):
        self._saved_combo.blockSignals(True)
        self._saved_combo.clear()
        if labeled_tokens:
            self._saved_combo.addItem(t("Select token"), "")
            for label, tok in labeled_tokens:
                self._saved_combo.addItem(label, tok)
            self._saved_combo.setVisible(True)
        else:
            self._saved_combo.setVisible(False)
        self._saved_combo.blockSignals(False)

    
    def _build_login(self):
        
        w = QWidget(); w.setAttribute(Qt.WA_TranslucentBackground)
        w.setStyleSheet("background:transparent; QLabel{border:0;outline:0;}")
        lay = QVBoxLayout(w); lay.setContentsMargins(24, 24, 24, 24); lay.setSpacing(0); lay.addStretch()

        card = _LoginGlassCard()
        card.setObjectName("botLoginGlassCard")
        card.setFixedWidth(420)
        shadow = QGraphicsDropShadowEffect(card)
        shadow.setBlurRadius(28); shadow.setOffset(0, 10)
        shadow.setColor(QColor(0, 0, 0, 118))
        card.setGraphicsEffect(shadow)
        cl = QVBoxLayout(card); cl.setContentsMargins(30, 28, 30, 28); cl.setSpacing(13)

        logo = QLabel()
        logo.setAlignment(Qt.AlignCenter)
        logo.setPixmap(icons.discord_home_image_icon(48))
        logo.setStyleSheet("background:transparent;border:0;outline:0;")
        logo.setFixedSize(52, 52)
        
        
        cl.addWidget(logo, 0, Qt.AlignHCenter)
        title = QLabel(t("Welcome back!")); title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet(f"color:{theme.TXT_PRIMARY};background:transparent;border:0;outline:0;font-size:13pt;font-weight:650;")
        cl.addWidget(title)
        sub = QLabel(t("Log in to your bot workspace.")); sub.setAlignment(Qt.AlignCenter)
        sub.setStyleSheet(f"color:{theme.TXT_MUTED};background:transparent;border:0;outline:0;font-size:10pt;")
        cl.addWidget(sub)

        cl.addSpacing(8)
        self._token_input = QLineEdit()
        self._token_input.setPlaceholderText(t("Bot token"))
        self._token_input.setEchoMode(QLineEdit.Password)
        self._token_input.setMinimumHeight(40)
        self._token_input.setStyleSheet(
            f"QLineEdit{{background:{theme.BG_INPUT};border:1px solid {theme.GLASS_BORDER};"
            f"border-radius:{theme.R_BTN}px;color:{theme.TXT_PRIMARY};padding:0 12px;font-size:10pt;}}"
            f"QLineEdit:focus{{border:1px solid {theme.BRAND};}}"
        )
        self._token_input.setClearButtonEnabled(True)
        self._token_input.returnPressed.connect(self._do_login)
        cl.addWidget(self._token_input)

        self._saved_combo = QComboBox(); self._saved_combo.setFixedHeight(30)
        self._saved_combo.setStyleSheet(
            f"QComboBox{{background:{theme.BG_INPUT};border:1px solid {theme.GLASS_BORDER};"
            f"border-radius:{theme.R_BTN}px;color:{theme.TXT_NORMAL};padding:3px 10px;font-size:9pt;}}"
            f"QComboBox:hover{{border-color:{theme.BRAND};}}"
            f"QComboBox QAbstractItemView{{background:{theme.BG_POPUP_SOLID};color:{theme.TXT_PRIMARY};selection-background-color:{theme.BRAND};}}"
        )
        self._saved_combo.currentIndexChanged.connect(self._on_saved_pick)
        self._saved_combo.setVisible(False)
        cl.addWidget(self._saved_combo)

        self._login_btn = QPushButton(t("Login"))
        self._login_btn.setMinimumHeight(42); self._login_btn.setCursor(Qt.PointingHandCursor)
        self._login_btn.setFocusPolicy(Qt.NoFocus)
        self._login_btn.setAutoDefault(False)
        self._login_btn.setDefault(False)
        self._login_btn.setStyleSheet(
            f"QPushButton{{background:{theme.BRAND};color:white;border:1px solid {theme.GLASS_RIM};"
            f"border-radius:{theme.R_BTN}px;font-size:11pt;font-weight:700;}}"
            f"QPushButton:hover{{background:{theme.BRAND_HOVER};}}"
            f"QPushButton:disabled{{background:{theme.BG_SIDEBAR_SOLID};color:{theme.TXT_FAINT};border:1px solid {theme.GLASS_BORDER};}}"
        )
        self._login_btn.clicked.connect(self._do_login)
        cl.addWidget(self._login_btn)

        self._login_status = QLabel(""); self._login_status.setAlignment(Qt.AlignCenter)
        self._login_status.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;border:0;outline:0;font-size:9pt;")
        self._login_status.setWordWrap(True)
        cl.addWidget(self._login_status)

        center = QHBoxLayout(); center.addStretch(); center.addWidget(card); center.addStretch()
        lay.addLayout(center); lay.addStretch()
        return w

    def _on_saved_pick(self, idx):
        if idx <= 0: return
        tok = self._saved_combo.itemData(idx)
        if tok: self._token_input.setText(tok)

    def _do_login(self):
        tok = self._token_input.text().strip()
        if not tok:
            self._set_status(t("Enter a bot token"), color=theme.DANGER); return
        self._login_btn.setEnabled(False)
        self._set_status(t("Connecting…"))
        self._token = tok
        
        def work():
            ok, me = self._api.me(tok, is_bot=True)
            if not ok or not isinstance(me, dict) or not me.get("id"):
                raise RuntimeError(t("Invalid bot token"))
            return me
        self._run_async(work, self._after_connect, tag="login_connect")

    def _after_connect(self, status, payload):
        if status == "err":
            self._login_btn.setEnabled(True)
            self._set_status(payload, color=theme.DANGER); return
        self._me = payload
        
        
        self._guilds = []
        self._guild_owner_by_id = {}
        self._presence_gateway_available = False
        self._rail.set_guilds([])
        self._sidebar.set_self_user(self._me)
        name = (self._me.get("global_name") or self._me.get("username") or "bot")
        self._set_acct_text(f"{t('Logged in as')} {name}  ·  Loading…")
        self._stack.setCurrentIndex(1)
        self._refresh_api_call_count()
        self._api_count_timer.start()
        self._mode = "dm"
        self._sidebar.set_dm_conversation_mode(False)
        self._sidebar.set_dm_landing_expanded(True)
        self._members.setVisible(False)
        self._current_channel = None
        self._current_dm_recipient = None
        self._chat.show_dm_landing()
        self._chat.setVisible(False)
        self._dm_channels = list(self._load_dm_cache() or [])
        self._start_dm_gateway()
        self._load_dms()
        self.logged_in.emit(self._me)
        self._set_status(t("Connected · Loading servers…"), color=theme.BRAND)
        
        def work2():
            ok, guilds = self._api.guilds(self._token, is_bot=True)
            if not ok or not isinstance(guilds, list):
                raise RuntimeError(t("Failed to list guilds"))
            return guilds
        self._run_async(work2, self._after_ready, tag="login_ready")

    def _after_ready(self, status, payload):
        if status == "err":
            self._set_acct_text(t("Connected · Server list unavailable"))
            self._set_status(payload, color=theme.WARN); return
        self._guilds = payload
        for guild in self._guilds:
            if isinstance(guild, dict):
                known_owner = self._guild_owner_by_id.get(str(guild.get("id") or ""))
                if known_owner:
                    guild["owner_id"] = known_owner
        self._login_btn.setEnabled(True)
        self._set_status("")
        
        self._rail.set_guilds(self._guilds)
        self._sidebar.set_self_user(self._me)
        name = (self._me.get("global_name") or self._me.get("username") or "bot")
        self._set_acct_text(f"{t('Logged in as')} {name}  ·  {len(self._guilds)} {t('servers')}")

    
    def _start_dm_gateway(self):
        try:
            from .dm_gateway import DMGateway
        except Exception:
            return
        if self._shutting_down:
            return
        
        if not self._stop_dm_gateway(timeout_ms=10000):
            self._set_status(t("Previous DM connection is still shutting down"), color=theme.WARN)
            return
        gateway = DMGateway(self._token, self)
        self._dm_gateway = gateway
        gateway.dm_seen.connect(self._on_dm_seen, Qt.QueuedConnection)
        gateway.status.connect(self._on_dm_status, Qt.QueuedConnection)
        gateway.presence_snapshot.connect(self._on_presence_snapshot, Qt.QueuedConnection)
        gateway.presence_update.connect(self._on_presence_update, Qt.QueuedConnection)
        gateway.guild_owner.connect(self._on_gateway_guild_owner, Qt.QueuedConnection)
        gateway.presence_ready.connect(self._on_presence_ready, Qt.QueuedConnection)
        gateway.guild_members_changed.connect(self._on_gateway_members_changed, Qt.QueuedConnection)
        gateway.voice_snapshot.connect(self._on_voice_snapshot, Qt.QueuedConnection)
        gateway.voice_update.connect(self._on_voice_update, Qt.QueuedConnection)
        gateway.start()

    def _release_finished_dm_gateway(self, gateway):
        if self._dm_gateway is gateway:
            self._dm_gateway = None
        try:
            gateway.deleteLater()
        except RuntimeError:
            pass

    def _stop_dm_gateway(self, timeout_ms=10000):
        gateway = self._dm_gateway
        if gateway is None:
            return True
        try:
            gateway.dm_seen.disconnect(self._on_dm_seen)
        except (RuntimeError, TypeError):
            pass
        try:
            gateway.status.disconnect(self._on_dm_status)
        except (RuntimeError, TypeError):
            pass
        for signal_name, slot in (
            ("presence_snapshot", self._on_presence_snapshot),
            ("presence_update", self._on_presence_update),
            ("guild_owner", self._on_gateway_guild_owner),
            ("presence_ready", self._on_presence_ready),
            ("guild_members_changed", self._on_gateway_members_changed),
            ("voice_snapshot", self._on_voice_snapshot),
            ("voice_update", self._on_voice_update),
        ):
            try:
                getattr(gateway, signal_name).disconnect(slot)
            except (RuntimeError, TypeError, AttributeError):
                pass

        try:
            stopped = gateway.stop(timeout_ms=timeout_ms)
        except Exception:
            stopped = not gateway.isRunning()

        if stopped:
            if self._dm_gateway is gateway:
                self._dm_gateway = None
            try:
                gateway.deleteLater()
            except RuntimeError:
                pass
            return True

        
        
        try:
            gateway.finished.connect(
                lambda g=gateway: self._release_finished_dm_gateway(g),
                Qt.QueuedConnection,
            )
        except (RuntimeError, TypeError):
            pass
        return False

    def _on_dm_seen(self, channel):
        if self._shutting_down:
            return
        cid = channel.get("id")
        if not cid:
            return
        merged = False
        for i, existing in enumerate(self._dm_channels):
            if existing.get("id") == cid:
                self._dm_channels[i] = channel  
                merged = True
                break
        if not merged:
            self._dm_channels.insert(0, channel)
        
        self._dm_channels = self._dm_channels[:100]
        try:
            self._save_dm_cache(self._dm_channels)
        except Exception:
            pass
        if self._mode == "dm":
            self._load_dms()

    def _on_dm_status(self, text):
        
        pass

    def _refresh_api_call_count(self):
        if not getattr(self, "_token", "") or not hasattr(self, "_api_count_lbl"):
            return
        secs, label = self._api_windows[self._api_window_idx]
        try:
            counter = getattr(self._api, "request_count_window", None)
            if callable(counter):
                count = int(counter(self._token, secs))
            else:
                count = int(self._api.request_count(self._token))
            self._api_count_lbl.setText(f"API · {label}  {count:,}")
            self._api_count_lbl.setToolTip(
                t("Requests sent by 11tool with this bot token in the last {w}. Click to change the window.")
                .replace("{w}", label)
            )
        except Exception:
            self._api_count_lbl.setText(f"API · {label}  —")

    def _on_api_count_clicked(self, event):
        self._api_window_idx = (self._api_window_idx + 1) % len(self._api_windows)
        self._refresh_api_call_count()

    def _set_acct_text(self, text):
        self._acct_lbl.setToolTip(text)
        fm = self._acct_lbl.fontMetrics()
        avail = max(40, self._acct_lbl.width() or 240)
        self._acct_lbl.setText(fm.elidedText(text, Qt.ElideRight, avail))

    def _set_status(self, text, color=theme.TXT_FAINT):
        self._login_status.setText(text)
        self._login_status.setStyleSheet(f"color:{color};background:transparent;border:0;outline:0;font-size:9pt;")

    
    def _build_main(self):
        w = QWidget()
        w.setObjectName("discordWorkspace")
        w.setStyleSheet("QWidget#discordWorkspace{background:transparent;}")
        root = QVBoxLayout(w)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(8)

        
        bar = QFrame()
        bar.setObjectName("discordTopbar")
        bar.setFixedHeight(48)
        bar.setStyleSheet(
            "QFrame#discordTopbar{"
            "background:qlineargradient(x1:0,y1:0,x2:1,y2:1,"
            "stop:0 rgba(42,49,68,0.88),stop:0.22 rgba(17,21,31,0.94),"
            "stop:1 rgba(8,11,18,0.96));"
            "border:1px solid rgba(220,230,255,0.13);border-radius:12px;}"
        )
        hl = QHBoxLayout(bar)
        hl.setContentsMargins(12, 5, 10, 5)
        hl.setSpacing(10)

        self._api_count_lbl = QLabel("API · 1h  0")
        self._api_count_lbl.setAlignment(Qt.AlignCenter)
        self._api_count_lbl.setMinimumWidth(112)
        self._api_count_lbl.setCursor(Qt.PointingHandCursor)
        self._api_count_lbl.setToolTip(t("Click to cycle the window: 1h -> 10m -> 1m."))
        self._api_count_lbl.setStyleSheet(
            "QLabel{background:rgba(255,255,255,0.055);"
            "border:1px solid rgba(255,255,255,0.12);border-radius:8px;"
            "color:#dce3f2;padding:5px 10px;font-size:8.5pt;font-weight:700;}"
            "QLabel:hover{background:rgba(130,145,255,0.17);border-color:rgba(150,165,255,0.35);}"
        )
        self._api_count_lbl.mousePressEvent = self._on_api_count_clicked
        hl.addWidget(self._api_count_lbl)
        self._refresh_data_btn = QPushButton()
        self._refresh_data_btn.setFixedSize(32, 32)
        self._refresh_data_btn.setCursor(Qt.PointingHandCursor)
        self._refresh_data_btn.setFocusPolicy(Qt.NoFocus)
        self._refresh_data_btn.setAutoDefault(False)
        self._refresh_data_btn.setToolTip('Refresh server channels and members')
        self._refresh_data_btn.setStyleSheet(
            "QPushButton{background:rgba(255,255,255,0.045);border:1px solid rgba(255,255,255,0.10);border-radius:8px;}"
            "QPushButton:hover{background:rgba(130,145,255,0.17);border-color:rgba(150,165,255,0.35);}"
            "QPushButton:pressed{background:rgba(130,145,255,0.28);}"
        )
        refresh_pm = QPixmap(18, 18)
        refresh_pm.fill(Qt.transparent)
        qp = QPainter(refresh_pm)
        qp.setRenderHint(QPainter.Antialiasing)
        qp.setPen(QPen(QColor(theme.TXT_NORMAL), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        qp.drawArc(3, 3, 12, 12, 35 * 16, 285 * 16)
        qp.drawLine(12, 2, 16, 3)
        qp.drawLine(16, 3, 15, 7)
        qp.end()
        self._refresh_data_btn.setIcon(QIcon(refresh_pm))
        self._refresh_data_btn.setIconSize(QSize(18, 18))
        self._refresh_data_btn.clicked.connect(self._refresh_current_guild_data)
        hl.addWidget(self._refresh_data_btn)
        divider = QFrame()
        divider.setFixedSize(1, 22)
        divider.setStyleSheet("background:rgba(220,230,255,0.15);border:0;")
        hl.addWidget(divider)

        self._acct_lbl = QLabel("")
        self._acct_lbl.setMinimumWidth(0)
        self._acct_lbl.setToolTip(t("Bot session information"))
        self._acct_lbl.setStyleSheet(
            f"color:{theme.TXT_NORMAL};background:transparent;font-size:9pt;font-weight:600;"
        )
        hl.addWidget(self._acct_lbl, 1)

        self._back_btn = QPushButton("↩  " + t("Log out"))
        self._back_btn.setCursor(Qt.PointingHandCursor)
        self._back_btn.setFixedHeight(32)
        self._back_btn.setStyleSheet(
            "QPushButton{background:rgba(255,255,255,0.045);"
            "border:1px solid rgba(255,255,255,0.10);border-radius:8px;"
            f"color:{theme.TXT_MUTED};padding:0 12px;font-size:8.5pt;font-weight:600;}}"
            "QPushButton:hover{background:rgba(240,105,117,0.12);"
            "border-color:rgba(240,105,117,0.32);color:#ff9ca4;}"
        )
        self._back_btn.clicked.connect(self.logout)
        hl.addWidget(self._back_btn)

        self._gear_btn = QPushButton()
        self._gear_btn.setIcon(QIcon(icons.gear_icon(17, theme.TXT_NORMAL)))
        self._gear_btn.setIconSize(QSize(17, 17))
        self._gear_btn.setCursor(Qt.PointingHandCursor)
        self._gear_btn.setFixedSize(32, 32)
        self._gear_btn.setToolTip(t("Server Settings"))
        self._gear_btn.setStyleSheet(
            "QPushButton{background:rgba(255,255,255,0.045);"
            "border:1px solid rgba(255,255,255,0.10);border-radius:8px;}"
            "QPushButton:hover{background:rgba(130,145,255,0.17);"
            "border-color:rgba(150,165,255,0.35);}"
        )
        self._gear_btn.clicked.connect(self._open_server_settings)
        hl.addWidget(self._gear_btn)
        root.addWidget(bar)

        
        splitter = QSplitter(Qt.Horizontal)
        splitter.setObjectName("discordWorkspaceSplitter")
        splitter.setHandleWidth(7)
        splitter.setChildrenCollapsible(False)
        splitter.setStyleSheet(
            "QSplitter#discordWorkspaceSplitter{background:transparent;border:0;}"
            "QSplitter::handle:horizontal{background:transparent;width:7px;margin:8px 1px;}"
            "QSplitter::handle:horizontal:hover{background:rgba(140,155,255,0.20);"
            "border-radius:3px;}"
        )

        self._rail = ServerRail()
        self._rail.setMinimumWidth(theme.RAIL_W)
        self._rail.setMaximumWidth(theme.RAIL_W)
        self._rail.dm_clicked.connect(self._on_rail_dm)
        self._rail.guild_clicked.connect(self._on_rail_guild)
        splitter.addWidget(self._rail)

        self._sidebar = Sidebar()
        self._sidebar.channel_selected.connect(self._on_channel_selected)
        self._sidebar.dm_selected.connect(self._on_dm_selected)
        self._sidebar.dm_profile_requested.connect(self._on_dm_profile_clicked)
        self._sidebar.new_dm_requested.connect(self._open_new_dm_dialog)
        self._sidebar.self_profile_clicked.connect(self._open_self_profile)
        splitter.addWidget(self._sidebar)

        self._chat = ChatView()
        self._chat.send_requested.connect(self._on_send)
        self._chat.attachments_send_requested.connect(self._on_send_with_files)
        self._chat.sticker_send_requested.connect(self._on_send_sticker)
        self._chat.refresh_requested.connect(self._reload_messages)
        self._chat.members_toggle_requested.connect(self._toggle_member_panel)
        self._chat.header_clicked.connect(self._on_header_clicked)
        self._chat.user_avatar_clicked.connect(self._on_chat_user_avatar_clicked)
        self._chat.message_action_requested.connect(self._on_message_action)
        self._chat.embed_requested.connect(self._on_embed_requested)
        self._chat.poll_requested.connect(self._on_poll_requested)
        self._chat.setMinimumWidth(320)
        splitter.addWidget(self._chat)

        self._members = MemberPanel()
        self._members.setMinimumWidth(theme.MEMBER_MIN)
        self._members.setMaximumWidth(theme.MEMBER_MAX)
        self._members.member_clicked.connect(self._open_profile_popup)
        self._members.member_action_requested.connect(self._on_member_action)
        self._members.refresh_requested.connect(self._refresh_members)
        splitter.addWidget(self._members)

        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 0)
        splitter.setStretchFactor(2, 1)
        splitter.setStretchFactor(3, 0)
        self._workspace_splitter = splitter
        self._main_content_stack = QStackedWidget()
        self._main_content_stack.setObjectName("discordMainContentStack")
        self._main_content_stack.setStyleSheet("QStackedWidget#discordMainContentStack{background:transparent;border:0;}")
        self._main_content_stack.addWidget(splitter)
        self._workspace_page = splitter
        root.addWidget(self._main_content_stack, 1)
        QTimer.singleShot(0, lambda s=splitter: s.setSizes([
            theme.RAIL_W, 270, max(380, s.width() - theme.RAIL_W - 270 - theme.MEMBER_W - 21), theme.MEMBER_W
        ]))

        
        self._member_refresh_timer = QTimer(self)
        self._member_refresh_timer.setInterval(0)
        self._member_refresh_timer.timeout.connect(self._refresh_members)
        return w

    def _toggle_member_panel(self):
        if self._mode != "guild" or not self._current_guild:
            return
        visible = not bool(self._members_panel_visible)
        self._members_panel_visible = visible
        self._members.setVisible(visible)
        self._chat.set_member_toggle_checked(visible)
        if visible and not self._members_cache_is_ready():
            self._members.show_loading()
            self._load_members(self._current_guild)

    def _members_cache_is_ready(self):
        gid = str((self._current_guild or {}).get("id") or "")
        return bool(gid and gid in self._member_cache_by_guild)

    def _apply_workspace_presentation(self, mode: str):
        splitter = getattr(self, "_workspace_splitter", None)
        if splitter is None:
            return
        self._workspace_layout_seq += 1
        layout_seq = self._workspace_layout_seq

        def apply():
            if layout_seq != self._workspace_layout_seq:
                return
            if splitter is not getattr(self, "_workspace_splitter", None):
                return
            if mode == "guild":
                if self._mode != "guild" or not self._current_guild:
                    return
            elif self._mode != "dm":
                return

            total = max(1, splitter.width())
            rail = theme.RAIL_W
            handles = splitter.handleWidth() * 3
            usable = max(1, total - handles)

            
            
            for index in range(4):
                splitter.setCollapsible(index, False)

            if mode == "dm_home":
                self._rail.show()
                self._sidebar.show()
                self._sidebar.set_dm_landing_expanded(True)
                self._sidebar.set_dm_conversation_mode(False)
                self._chat.hide()
                self._members.hide()
                self._sidebar.setMinimumWidth(theme.SIDEBAR_MIN)
                self._sidebar.setMaximumWidth(16777215)
                splitter.setStretchFactor(0, 0)
                splitter.setStretchFactor(1, 1)
                splitter.setStretchFactor(2, 0)
                splitter.setStretchFactor(3, 0)
                splitter.setSizes([rail, max(theme.SIDEBAR_MIN, usable - rail), 0, 0])
            elif mode == "dm_chat":
                self._rail.show()
                self._sidebar.show()
                self._chat.show()
                self._members.hide()
                self._sidebar.set_dm_landing_expanded(False)
                self._sidebar.set_dm_conversation_mode(True)
                self._sidebar.setMinimumWidth(190)
                self._sidebar.setMaximumWidth(224)
                self._chat.setMinimumWidth(320)
                splitter.setStretchFactor(0, 0)
                splitter.setStretchFactor(1, 0)
                splitter.setStretchFactor(2, 1)
                splitter.setStretchFactor(3, 0)
                sidebar_w = 214
                splitter.setSizes([rail, sidebar_w, max(320, usable - rail - sidebar_w), 0])
            else:  
                self._rail.show()
                self._sidebar.show()
                self._chat.show()
                self._members.setVisible(bool(self._members_panel_visible))
                self._sidebar.set_dm_landing_expanded(False)
                self._sidebar.set_dm_conversation_mode(False)
                self._sidebar.setMinimumWidth(theme.SIDEBAR_MIN)
                self._sidebar.setMaximumWidth(theme.SIDEBAR_MAX)
                self._chat.setMinimumWidth(300)
                self._members.setMinimumWidth(174)
                self._members.setMaximumWidth(theme.MEMBER_MAX)
                splitter.setStretchFactor(0, 0)
                splitter.setStretchFactor(1, 0)
                splitter.setStretchFactor(2, 1)
                splitter.setStretchFactor(3, 0)
                sidebar_w = min(270, max(theme.SIDEBAR_MIN, int(usable * 0.25)))
                member_w = min(theme.MEMBER_MAX, max(174, theme.MEMBER_W)) if self._members_panel_visible else 0
                chat_w = max(300, usable - rail - sidebar_w - member_w)
                splitter.setSizes([rail, sidebar_w, chat_w, member_w])

            splitter.updateGeometry()
            splitter.update()

        
        
        QTimer.singleShot(0, apply)
        QTimer.singleShot(90, apply)

    
    def _on_rail_dm(self):
        self._close_profile_popup()
        self._channel_request_seq += 1  
        self._mode = "dm"
        self._member_refresh_timer.stop()
        self._members_panel_visible = False
        self._members.setVisible(False)
        self._chat.set_member_toggle_visible(False)
        self._current_guild = None
        self._current_channel = None
        self._current_dm_recipient = None
        self._current_roles = []
        self._rail.select_dm()
        self._sidebar.set_dm_conversation_mode(False)
        self._sidebar.set_dm_landing_expanded(True)
        self._load_dms()
        self._chat.clear()
        self._chat.show_dm_landing()
        self._chat.setVisible(False)
        self._chat.set_roles([])
        self._chat.set_members_index([])
        self._chat.set_guild_emojis([])
        self._members.set_members([], [])
        self._apply_workspace_presentation("dm_home")

    def _on_rail_guild(self, guild):
        self._close_profile_popup()
        self._sidebar.set_dm_landing_expanded(False)
        self._sidebar.set_dm_conversation_mode(False)
        self._chat.setVisible(True)
        self._mode = "guild"
        self._current_guild = guild
        self._members_panel_visible = True
        self._apply_workspace_presentation("guild")
        self._sidebar.show()
        self._chat.show()
        self._members.setVisible(True)
        self._chat.set_member_toggle_visible(True)
        self._chat.set_member_toggle_checked(True)
        self._current_channel = None
        self._current_dm_recipient = None
        self._current_roles = []
        self._chat.set_roles([])
        self._chat.set_members_index([])
        self._members.show_loading()
        self._rail.select_guild(str(guild.get("id") or ""))
        self._chat.show_channel_unselected(guild.get("name", ""))
        
        
        gid = str(guild.get("id") or "")
        cached_channels = self._guild_channels_by_id.get(gid)
        cached_members = self._member_cache_by_guild.get(gid)
        if cached_channels is not None:
            self._sidebar.show_channels(guild, cached_channels)
            self._sidebar.updateGeometry()
        else:
            self._sidebar.show_loading_channels(guild)
        if cached_members is not None:
            self._apply_cached_members(gid)
        else:
            self._members.show_loading()
        
        icon_url = ""
        if hasattr(self._api, "guild_icon_url") and guild.get("icon"):
            try:
                icon_url = self._api.guild_icon_url(guild.get("id"), guild.get("icon"), size=64)
            except Exception:
                icon_url = ""
        self._sidebar.set_server_icon(icon_url, guild.get("name", ""))
        if cached_channels is None:
            self._load_channels(guild)
        self._load_full_guild(guild)
        if cached_members is None:
            self._load_members(guild)
        self._load_chat_emojis(guild)
        self._load_chat_stickers(guild)
        

    def _load_full_guild(self, guild):
        gid = guild.get("id"); token = self._token
        if not hasattr(self._api, "guild"):
            return
        def work():
            ok, full = self._api.guild(token, gid, is_bot=True)
            if not ok or not isinstance(full, dict):
                return None
            return full
        def done(status, payload):
            if status != "ok" or not payload:
                return
            if not self._current_guild or str(self._current_guild.get("id") or "") != str(gid or ""):
                return
            
            
            perms = self._current_guild.get("permissions")
            self._current_guild.update(payload)
            if payload.get("owner_id"):
                self._guild_owner_by_id[str(gid)] = str(payload.get("owner_id"))
            if perms is not None:
                self._current_guild["permissions"] = perms
            
            if self._current_roles is not None and self._mode == "guild":
                owner_id = self._current_guild.get("owner_id", "")
                
                self._members.apply_owner(owner_id)
        self._run_async(work, done, tag="full_guild")

    
    def _load_dms(self):
        from .dm_gateway import dm_display
        rows = []
        for ch in self._dm_channels:
            try:
                rows.append(dm_display(ch))
            except Exception:
                continue
        
        def _key(r):
            raw = r.get("_raw", {})
            return raw.get("last_message_id") or ""
        rows.sort(key=_key, reverse=True)
        self._sidebar.show_dms(rows)

    def _apply_cached_members(self, guild_id):
        gid = str(guild_id or "")
        mems = self._member_cache_by_guild.get(gid)
        if mems is None or not self._current_guild or str(self._current_guild.get("id") or "") != gid:
            return
        visible = self._members_visible_in_channel(mems, self._current_channel)
        owner_id = (self._current_guild or {}).get("owner_id", "")
        self._members.set_members(visible, self._current_roles, owner_id=owner_id, guild_id=gid)
        self._members.setVisible(self._mode == "guild" and self._members_panel_visible)
        self._chat.set_roles(self._current_roles)
        self._chat.set_members_index(mems)

    def _refresh_current_guild_data(self):
        guild = self._current_guild
        if self._mode != "guild" or not guild:
            return
        gid = str(guild.get("id") or "")
        self._guild_channels_by_id.pop(gid, None)
        self._member_cache_by_guild.pop(gid, None)
        self._sidebar.show_loading_channels(guild)
        self._members.show_loading()
        self._load_channels(guild)
        self._load_members(guild)
        self._load_chat_emojis(guild)
        self._load_chat_stickers(guild)

    def _load_channels(self, guild):
        self._channel_request_seq += 1
        request_seq = self._channel_request_seq
        gid = str(guild.get("id") or "")
        token = self._token

        def work():
            ok, channels = self._api.guild_channels(token, gid, is_bot=True)
            if not ok:
                raise RuntimeError(str(channels))
            if isinstance(channels, dict):
                wrapped = channels.get("channels")
                if isinstance(wrapped, list):
                    channels = wrapped
                else:
                    raise RuntimeError("Discord channel response was not a list.")
            if not isinstance(channels, list):
                raise RuntimeError(
                    f"Discord channel response type was {type(channels).__name__}, expected list."
                )
            return channels

        def done(status, payload):
            current = self._current_guild or {}
            current_gid = str(current.get("id") or "")
            if request_seq != self._channel_request_seq or current_gid != gid:
                return
            if status == "err":
                self._sidebar.show_channel_error(str(payload))
                return
            try:
                self._guild_channels_by_id[gid] = list(payload)
                if self._mode == "guild" and self._current_guild and str(self._current_guild.get("id") or "") == gid:
                    self._sidebar.show()
                self._sidebar.show_channels(guild, payload)
                self._sidebar.updateGeometry()
                
                if self._mode == "guild" and self._current_channel is None:
                    selected = self._sidebar.select_first_channel()
                    if not selected:
                        self._chat.show_channel_unselected(guild.get("name", ""))
                
                
                
                if self._mode == "guild":
                    self._sidebar.show()
                    self._chat.show()
                    self._members.setVisible(bool(self._members_panel_visible))
            except Exception as exc:
                details = (
                    f"Channel rendering failed in controller callback\n"
                    f"{type(exc).__name__}: {exc}\n\n{traceback.format_exc()}"
                )
                traceback.print_exc()
                self._sidebar.show_channel_error(details)

        self._run_async(work, done, tag="channels")

    def _load_members(self, guild):
        gid = guild.get("id"); token = self._token
        self._members_request_seq += 1
        request_seq = self._members_request_seq
        def work():
            def request_with_rate_limit_retry(request_fn, label):
                last_result = (False, {"status": 0, "error": f"{label} failed"})
                for attempt in range(8):
                    result = request_fn()
                    if not isinstance(result, tuple) or len(result) != 2:
                        raise RuntimeError(f"{label} returned an invalid response")
                    ok, payload = result
                    last_result = (ok, payload)
                    if ok:
                        return True, payload
                    info = payload if isinstance(payload, dict) else {}
                    try:
                        status_code = int(info.get("status", 0) or 0)
                    except (TypeError, ValueError):
                        status_code = 0
                    if status_code != 429:
                        return False, payload
                    nested = info.get("data") if isinstance(info.get("data"), dict) else {}
                    retry_after = info.get("retry_after", nested.get("retry_after", 1.0))
                    try:
                        delay = float(retry_after)
                    except (TypeError, ValueError):
                        delay = min(2.0 ** attempt, 15.0)
                    
                    time.sleep(max(0.5, delay) + 0.25)
                return last_result

            if hasattr(self._api, "guild_roles"):
                ok_r, roles = request_with_rate_limit_retry(
                    lambda: self._api.guild_roles(token, gid, is_bot=True),
                    "Guild roles"
                )
            else:
                ok_r, roles = False, []

            mems = []
            after = None
            seen = set()
            
            
            for page_index in range(100):
                def fetch_page():
                    try:
                        return self._api.guild_members(
                            token, gid, limit=1000, is_bot=True, after=after
                        )
                    except TypeError:
                        
                        if page_index:
                            raise RuntimeError(
                                "Member pagination is unavailable; refusing to show a partial roster."
                            )
                        return self._api.guild_members(token, gid, limit=1000, is_bot=True)

                ok_m, batch = request_with_rate_limit_retry(fetch_page, f"Guild members page {page_index + 1}")
                if not ok_m:
                    raise RuntimeError(str(batch))
                if not isinstance(batch, list):
                    raise RuntimeError("Discord returned an invalid member list.")
                if not batch:
                    break
                page_ids = []
                for member in batch:
                    if not isinstance(member, dict):
                        continue
                    user = member.get("user") if isinstance(member.get("user"), dict) else {}
                    uid = str(user.get("id") or member.get("user_id") or "").strip()
                    if uid:
                        page_ids.append(uid)
                        if uid not in seen:
                            seen.add(uid)
                            mems.append(member)
                numeric_ids = []
                for uid in page_ids:
                    try:
                        numeric_ids.append(int(uid))
                    except (TypeError, ValueError):
                        continue
                if not numeric_ids:
                    raise RuntimeError("Discord returned a member page without valid user IDs.")
                next_after = str(max(numeric_ids))
                try:
                    previous_after = int(after) if after else 0
                except (TypeError, ValueError):
                    previous_after = 0
                if int(next_after) <= previous_after:
                    raise RuntimeError(
                        "Member pagination cursor did not advance; refusing to publish an incomplete roster."
                    )
                after = next_after
                
                time.sleep(0.20)
            else:
                raise RuntimeError(
                    "The member list exceeded the safe pagination limit; keeping the previous complete roster."
                )
            return (roles if ok_r and isinstance(roles, list) else []), mems
        def done(status, payload):
            if not self._current_guild or str(self._current_guild.get("id") or "") != str(gid or ""):
                return
            if request_seq != self._members_request_seq:
                return
            if status == "err":
                
                
                self._members.show_error(str(payload))
                return
            roles, mems = payload
            
            
            
            self._member_cache_by_guild[str(gid)] = list(mems)
            self._current_roles = roles
            owner_id = (self._current_guild or {}).get("owner_id", "")
            visible_members = self._members_visible_in_channel(mems, self._current_channel)
            self._members.set_members(
                visible_members, roles, owner_id=owner_id, guild_id=str(gid)
            )
            self._members.setVisible(self._mode == "guild" and self._members_panel_visible)
            self._chat.set_roles(roles)
            self._chat.set_members_index(mems)
            self._request_guild_presence_snapshot(str(gid))
        self._run_async(work, done, tag="members")

    def _on_presence_ready(self, available, message=""):
        self._presence_gateway_available = bool(available)
        if message:
            
            try:
                self._members.setToolTip(message)
            except RuntimeError:
                pass
        if self._presence_gateway_available and self._current_guild:
            self._request_guild_presence_snapshot(str(self._current_guild.get("id") or ""))

    def _request_guild_presence_snapshot(self, guild_id):
        gateway = getattr(self, "_dm_gateway", None)
        if gateway is None or not self._presence_gateway_available:
            return
        try:
            gateway.request_guild_presences(str(guild_id))
        except (RuntimeError, AttributeError):
            pass

    @staticmethod
    def _presence_payload_status(payload):
        if not isinstance(payload, dict):
            return "unknown"
        status = str(payload.get("status") or payload.get("presence") or "unknown").lower()
        aliases = {"do_not_disturb": "dnd", "invisible": "offline", "sleep": "idle"}
        status = aliases.get(status, status)
        return status if status in {"online", "idle", "dnd", "offline"} else "unknown"

    def _on_gateway_guild_owner(self, guild_id, owner_id):
        gid, oid = str(guild_id or ""), str(owner_id or "")
        if not gid or not oid:
            return
        self._guild_owner_by_id[gid] = oid
        guild = next((g for g in self._guilds if str(g.get("id") or "") == gid), None)
        if guild is not None:
            guild["owner_id"] = oid
        if self._current_guild and str(self._current_guild.get("id") or "") == gid:
            self._current_guild["owner_id"] = oid
            self._members.apply_owner(oid)

    def _on_presence_snapshot(self, guild_id, rows):
        gid = str(guild_id or "")
        cache = self._member_cache_by_guild.get(gid)
        if cache is None or not isinstance(rows, (list, tuple)):
            return
        presence_by_id = {}
        for row in rows:
            if not isinstance(row, dict):
                continue
            user = row.get("user") if isinstance(row.get("user"), dict) else {}
            uid = str(user.get("id") or row.get("user_id") or "")
            if uid:
                presence_by_id[uid] = row
        changed = False
        active_popup = getattr(self, "_profile_popup", None)
        for member in cache:
            if not isinstance(member, dict):
                continue
            user = member.get("user") if isinstance(member.get("user"), dict) else {}
            uid = str(user.get("id") or member.get("user_id") or "")
            if not uid:
                continue
            data = presence_by_id.get(uid)
            status = self._presence_payload_status(data) if data is not None else "unknown"
            member["presence"] = status
            if data is not None:
                member["activities"] = list(data.get("activities") or [])
                member["client_status"] = dict(data.get("client_status") or {})
            else:
                member["activities"] = []
                member["client_status"] = {}
            
            
            
            if self._current_guild and str(self._current_guild.get("id") or "") == gid:
                changed = self._members.update_presence(uid, status) or changed
            if active_popup is not None and str(active_popup.user_id()) == uid and data is not None:
                try:
                    active_popup.apply_presence(data)
                except (AttributeError, RuntimeError):
                    pass
        if changed and self._current_guild and str(self._current_guild.get("id") or "") == gid:
            if self._presence_rebuild_timer is not None:
                self._presence_rebuild_timer.start()

    def _on_presence_update(self, guild_id, payload):
        gid = str(guild_id or "")
        if not isinstance(payload, dict):
            return
        user = payload.get("user") if isinstance(payload.get("user"), dict) else {}
        uid = str(user.get("id") or payload.get("user_id") or "")
        if not gid or not uid:
            return
        status = self._presence_payload_status(payload)
        cache = self._member_cache_by_guild.get(gid) or []
        found = False
        old_status = "unknown"
        for member in cache:
            if not isinstance(member, dict):
                continue
            muser = member.get("user") if isinstance(member.get("user"), dict) else {}
            mid = str(muser.get("id") or member.get("user_id") or "")
            if mid == uid:
                old_status = self._presence_payload_status({"status": member.get("presence") or member.get("status")})
                member["presence"] = status
                member["activities"] = list(payload.get("activities") or [])
                member["client_status"] = dict(payload.get("client_status") or {})
                found = True
                break
        if self._current_guild and str(self._current_guild.get("id") or "") == gid:
            
            
            if found:
                self._members.update_presence(uid, status)
            if found and old_status != status and self._presence_rebuild_timer is not None:
                self._presence_rebuild_timer.start()
        popup = getattr(self, "_profile_popup", None)
        if popup is not None and str(popup.user_id()) == uid:
            try:
                popup.apply_presence(payload)
            except (AttributeError, RuntimeError):
                pass

    def _on_gateway_members_changed(self, guild_id):
        return

    def _refresh_members(self):
        if self._mode == "guild" and self._current_guild:
            self._load_members(self._current_guild)

    def _on_member_action(self, action, member):
        if action == "profile":
            self._open_profile_popup(member)
            return
        user = member.get("user", {}) or {}
        uid = str(user.get("id") or member.get("user_id") or "")
        if not uid or not self._current_guild:
            return
        if action == "dm":
            self._open_dm_with_user(uid); return
        labels = {"kick": "Kick", "ban": "Ban", "timeout": "Timeout"}
        if action == "timeout":
            minutes, ok = QInputDialog.getInt(self, t("Timeout"), t("Timeout minutes"), 10, 1, 40320)
            if not ok:
                return
        else:
            answer = QMessageBox.question(
                self, t(labels[action]),
                f"{labels[action]} {user.get('global_name') or user.get('username') or uid}?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return
        gid = self._current_guild.get("id")
        token = self._token
        def work():
            if action == "kick" and getattr(self._api, "kick_member", None):
                return self._api.kick_member(token, gid, uid, is_bot=True)
            if action == "ban" and getattr(self._api, "ban_member", None):
                return self._api.ban_member(token, gid, uid, is_bot=True)
            if action == "timeout" and getattr(self._api, "timeout_member", None):
                until = (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat().replace("+00:00", "Z")
                return self._api.timeout_member(token, gid, uid, until, is_bot=True)
            return False, {"error": "This action is not available"}
        def done(status, payload):
            if status == "err" or not payload[0]:
                QMessageBox.warning(self, t("Action failed"), str(payload[1] if isinstance(payload, tuple) else payload))
            else:
                self._refresh_members()
        self._run_async(work, done, tag=f"member_{action}")

    def _on_message_action(self, action, message):
        if not self._current_channel:
            return
        cid = str(self._current_channel.get("id") or "")
        mid = str(message.get("id") or "")
        if not cid or not mid:
            return
        author = message.get("author") or {}
        author_name = author.get("global_name") or author.get("username") or ""
        token = self._token

        if action == "reply":
            self._chat.prefill_reply(author_name)
            return

        if action == "react":
            emoji, ok = QInputDialog.getText(self, t("Add reaction"), t("Emoji (e.g. 👍 or name:id)"))
            if not ok or not emoji.strip():
                return
            def work():
                if getattr(self._api, "add_reaction", None):
                    return self._api.add_reaction(token, cid, mid, emoji.strip(), is_bot=True)
                return False, {"error": "This action is not available"}
            def done(status, payload):
                if status == "err" or not payload[0]:
                    QMessageBox.warning(self, t("Action failed"), str(payload[1] if isinstance(payload, tuple) else payload))
            self._run_async(work, done, tag=f"msg_{action}")
            return

        if action == "delete":
            answer = QMessageBox.question(
                self, t("Delete message"), t("Delete this message?"),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return
            def work():
                if getattr(self._api, "delete_message", None):
                    return self._api.delete_message(token, cid, mid, is_bot=True)
                return False, {"error": "This action is not available"}
            def done(status, payload):
                if status == "err" or not payload[0]:
                    QMessageBox.warning(self, t("Action failed"), str(payload[1] if isinstance(payload, tuple) else payload))
                else:
                    self._reload_messages()
            self._run_async(work, done, tag=f"msg_{action}")
            return

        if action in ("pin", "unpin"):
            def work():
                fn = getattr(self._api, "pin_message" if action == "pin" else "unpin_message", None)
                if fn:
                    return fn(token, cid, mid, is_bot=True)
                return False, {"error": "This action is not available"}
            def done(status, payload):
                if status == "err" or not payload[0]:
                    QMessageBox.warning(self, t("Action failed"), str(payload[1] if isinstance(payload, tuple) else payload))
                else:
                    self._reload_messages()
            self._run_async(work, done, tag=f"msg_{action}")
            return

        if action == "edit":
            new_text, ok = QInputDialog.getMultiLineText(
                self, t("Edit message"), t("New content"), str(message.get("content") or ""))
            if not ok:
                return
            def work():
                if getattr(self._api, "edit_message", None):
                    return self._api.edit_message(token, cid, mid, {"content": new_text}, is_bot=True)
                return False, {"error": "This action is not available"}
            def done(status, payload):
                if status == "err" or not payload[0]:
                    QMessageBox.warning(self, t("Action failed"), str(payload[1] if isinstance(payload, tuple) else payload))
                else:
                    self._reload_messages()
            self._run_async(work, done, tag=f"msg_{action}")
            return

    @staticmethod
    def _as_permission_int(value):
        try:
            return int(str(value or "0"))
        except (TypeError, ValueError):
            return 0

    def _members_visible_in_channel(self, members, channel):
        if not isinstance(channel, dict):
            return list(members or [])
        overwrites = channel.get("permission_overwrites")
        if overwrites is None:
            overwrites = channel.get("permissionOverwrites")
        if not isinstance(overwrites, list):
            return list(members or [])

        guild = self._current_guild or {}
        guild_id = str(guild.get("id") or "")
        role_rows = [r for r in (self._current_roles or []) if isinstance(r, dict)]
        roles_by_id = {str(r.get("id")): r for r in role_rows if r.get("id") is not None}
        if not guild_id or not roles_by_id or guild_id not in roles_by_id:
            return list(members or [])
        if any("permissions" not in role for role in roles_by_id.values()):
            return list(members or [])

        everyone = self._as_permission_int(roles_by_id[guild_id].get("permissions"))
        administrator_bit = 1 << 3
        view_channel_bit = 1 << 10

        
        everyone_overwrite = None
        role_overwrites = {}
        member_overwrites = {}
        for row in overwrites:
            if not isinstance(row, dict):
                continue
            oid = str(row.get("id") or "")
            raw_type = row.get("type", 0)
            try:
                otype = int(raw_type)
            except (TypeError, ValueError):
                otype = 1 if str(raw_type).lower() in ("member", "user") else 0
            item = (
                self._as_permission_int(row.get("allow")),
                self._as_permission_int(row.get("deny")),
            )
            if otype == 0 and oid == guild_id:
                everyone_overwrite = item
            elif otype == 0:
                role_overwrites[oid] = item
            elif otype == 1:
                member_overwrites[oid] = item

        visible = []
        for member in (members or []):
            if not isinstance(member, dict):
                continue
            user = member.get("user") if isinstance(member.get("user"), dict) else {}
            uid = str(user.get("id") or member.get("user_id") or "")
            if not uid:
                continue
            if uid == str(guild.get("owner_id") or ""):
                visible.append(member)
                continue
            member_role_ids = {str(rid) for rid in (member.get("roles") or [])}
            permissions = everyone
            known_roles = []
            for rid in member_role_ids:
                role = roles_by_id.get(rid)
                if role is not None:
                    permissions |= self._as_permission_int(role.get("permissions"))
                    known_roles.append(rid)
            if permissions & administrator_bit:
                visible.append(member)
                continue

            
            if everyone_overwrite:
                allow, deny = everyone_overwrite
                permissions = (permissions & ~deny) | allow

            
            role_allow = role_deny = 0
            for rid in known_roles:
                pair = role_overwrites.get(rid)
                if pair:
                    role_allow |= pair[0]
                    role_deny |= pair[1]
            permissions = (permissions & ~role_deny) | role_allow

            
            pair = member_overwrites.get(uid)
            if pair:
                permissions = (permissions & ~pair[1]) | pair[0]

            if permissions & view_channel_bit:
                visible.append(member)
        return visible

    def _apply_current_channel_members(self):
        guild = self._current_guild or {}
        gid = str(guild.get("id") or "")
        if not gid:
            return
        all_members = self._member_cache_by_guild.get(gid)
        if all_members is None:
            return
        visible = self._members_visible_in_channel(all_members, self._current_channel)

        def _fingerprint(members):
            out = []
            for m in members:
                u = m.get("user", {}) or {}
                out.append((
                    str(u.get("id") or m.get("user_id") or ""),
                    u.get("global_name") or u.get("username") or "",
                    m.get("presence") or m.get("status") or u.get("status") or "",
                    tuple(sorted(str(x) for x in (m.get("roles") or []))),
                    m.get("nick") or "",
                ))
            return tuple(sorted(out))

        fp = (gid, str(self._current_channel.get("id")) if self._current_channel else "", _fingerprint(visible))
        if getattr(self, "_last_member_panel_fp", None) != fp:
            self._last_member_panel_fp = fp
            self._members.set_members(
                visible, self._current_roles,
                owner_id=str(guild.get("owner_id") or ""), guild_id=gid,
            )
        self._chat.set_members_index(all_members)

    def _voice_states_for_channel(self, channel):
        guild_id = str((self._current_guild or {}).get("id") or "")
        channel_id = str((channel or {}).get("id") or "")
        states = self._voice_states_by_guild.get(guild_id, {})
        return [dict(row) for row in states.values()
                if isinstance(row, dict) and str(row.get("channel_id") or "") == channel_id]

    def _on_voice_snapshot(self, guild_id, rows):
        gid = str(guild_id or "")
        if not gid:
            return
        snapshot = {}
        for row in (rows or []):
            if not isinstance(row, dict):
                continue
            uid = str(row.get("user_id") or (row.get("user") or {}).get("id") or "")
            if uid:
                snapshot[uid] = dict(row)
        self._voice_states_by_guild[gid] = snapshot
        if self._current_guild and str(self._current_guild.get("id") or "") == gid and self._current_channel:
            try:
                if int(self._current_channel.get("type", 0)) in (2, 13):
                    self._chat.show_voice_channel(self._current_channel, self._voice_states_for_channel(self._current_channel))
            except (TypeError, ValueError):
                pass

    def _on_voice_update(self, guild_id, row):
        gid = str(guild_id or "")
        if not gid or not isinstance(row, dict):
            return
        uid = str(row.get("user_id") or (row.get("user") or {}).get("id") or "")
        if not uid:
            return
        states = self._voice_states_by_guild.setdefault(gid, {})
        if row.get("channel_id") in (None, ""):
            states.pop(uid, None)
        else:
            states[uid] = dict(row)
        if self._current_guild and str(self._current_guild.get("id") or "") == gid and self._current_channel:
            try:
                if int(self._current_channel.get("type", 0)) in (2, 13):
                    self._chat.show_voice_channel(self._current_channel, self._voice_states_for_channel(self._current_channel))
            except (TypeError, ValueError):
                pass

    def _on_channel_selected(self, channel):
        self._close_profile_popup()
        if not isinstance(channel, dict):
            self._current_channel = None
            self._members.setVisible(False)
            self._apply_current_channel_members()
            self._chat.show_channel_unselected((self._current_guild or {}).get("name", ""))
            return
        self._current_channel = dict(channel)
        if self._mode == "guild":
            self._members.setVisible(bool(self._members_panel_visible))
        self._apply_current_channel_members()
        try:
            channel_type = int(channel.get("type", 0))
        except (TypeError, ValueError):
            channel_type = 0
        if channel_type in (2, 13):
            self._chat.set_title(f"🔊  {channel.get('name', '')}", "Voice channel")
            self._chat.show_voice_channel(channel, self._voice_states_for_channel(channel))
            self._chat.set_enabled(False)
            return
        self._chat.set_title(f"#  {channel.get('name', '')}", "Loading full history…")
        self._chat.show_loading()
        cid = channel.get("id"); token = self._token
        cname = channel.get("name", "")
        def work():
            ok, msgs = self._api.channel_messages_all(token, cid, is_bot=True, max_pages=10, page_size=100)
            if not ok: raise RuntimeError("Fetch failed")
            return cid, msgs
        def done(status, payload):
            if status == "err":
                self._chat.show_error(str(payload)); return
            cid_got, msgs = payload
            if not self._current_channel or self._current_channel.get("id") != cid_got:
                return
            
            reached_start = len(msgs) < 1000
            if not msgs:
                self._chat.set_title(f"#  {cname}", "")
                self._chat.render_messages([], bot_user_id=(self._me.get("id") or ""),
                                           channel_name=cname, reached_start=True)
                self._chat.set_enabled(True)
                return
            self._chat.set_title(f"#  {cname}", f"{len(msgs)} {t('messages')}")
            self._chat.render_messages(msgs, bot_user_id=(self._me.get("id") or ""),
                                       channel_name=cname, reached_start=reached_start)
            self._chat.set_enabled(True)
        self._chat.set_enabled(False)
        self._run_async(work, done, tag="messages")

    def _on_dm_selected(self, dm):
        self._close_profile_popup()
        self._sidebar.set_dm_landing_expanded(False)
        self._sidebar.set_dm_conversation_mode(True)
        self._chat.setVisible(True)
        self._apply_workspace_presentation("dm_chat")
        self._channel_request_seq += 1  
        self._mode = "dm"
        self._members.setVisible(False)
        self._chat.set_member_toggle_visible(False)
        self._rail.select_dm()
        
        self._current_dm_recipient = dm.get("_recipient") or dm.get("recipient") or None
        if not self._current_dm_recipient:
            raw = dm.get("_raw") or {}
            recs = raw.get("recipients") or []
            if recs:
                self._current_dm_recipient = {"user": recs[0]}
        self._current_channel = {"id": dm.get("id"), "name": dm.get("display_name", "dm"), "type": 1}
        self._chat.set_title(f"@  {dm.get('display_name', '')}", t("Loading…"), clickable=True)
        self._chat.show_loading()
        cid = dm.get("id"); token = self._token
        def work():
            ok, msgs = self._api.channel_messages_all(token, cid, is_bot=True, max_pages=5, page_size=100)
            if not ok: raise RuntimeError("Fetch failed")
            return cid, msgs
        def done(status, payload):
            if status == "err":
                self._chat.show_error(str(payload)); return
            cid_got, msgs = payload
            if not self._current_channel or self._current_channel.get("id") != cid_got:
                return
            if not msgs:
                self._chat.show_empty(f"@{dm.get('display_name', '')}"); return
            self._chat.set_title(f"@  {dm.get('display_name', '')}", f"{len(msgs)} {t('messages')}", clickable=True)
            self._chat.render_messages(msgs, bot_user_id=(self._me.get("id") or ""))
            self._chat.set_enabled(True)
        self._chat.set_enabled(False)
        self._run_async(work, done, tag="dm_messages")

    def _on_header_clicked(self):
        if self._mode == "dm" and getattr(self, "_current_dm_recipient", None):
            self._open_profile_popup(self._current_dm_recipient)

    def _reload_messages(self):
        if self._current_channel:
            if self._mode == "dm":
                self._on_dm_selected({"id": self._current_channel["id"],
                                      "display_name": self._current_channel.get("name", "")})
            else:
                self._on_channel_selected(self._current_channel)

    def _confirm_long_message_conversion(self):
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle(t("Message is too long"))
        box.setText(t("This message exceeds the bot message limit of 2,000 characters."))
        box.setInformativeText(t("Send the full text as a .txt attachment, or return to editing?"))
        convert = box.addButton(t("Convert to attachment"), QMessageBox.AcceptRole)
        edit = box.addButton(t("Keep editing"), QMessageBox.RejectRole)
        box.setDefaultButton(edit)
        box.exec()
        return box.clickedButton() is convert

    def _send_long_message_as_file(self, text, existing_paths=None):
        if not self._current_channel:
            return
        if not getattr(self._api, "send_message_file", None):
            QMessageBox.warning(self, t("Send failed"), t("This API adapter does not support file uploads."))
            return
        paths = list(existing_paths or [])
        if len(paths) >= 10:
            QMessageBox.warning(self, t("Too many files"), t("A message can contain up to 10 attachments. Remove one file before converting the message to a text attachment."))
            return
        self._chat.set_enabled(False)
        cid = str(self._current_channel.get("id") or "")
        token = self._token
        content = str(text or "")

        def work():
            with tempfile.TemporaryDirectory(prefix="11tool-message-") as temp_dir:
                text_path = os.path.join(temp_dir, "message.txt")
                with open(text_path, "w", encoding="utf-8", newline="") as handle:
                    handle.write(content)
                
                
                upload_paths = [text_path] + paths
                ok, result = self._api.send_message_file(
                    token, cid, "", upload_paths, is_bot=True
                )
                if not ok:
                    raise RuntimeError(str(result))
                if not isinstance(result, dict):
                    raise RuntimeError("Discord returned an invalid message response.")
                return result

        def done(status, result):
            self._chat.set_enabled(True)
            if status == "err":
                QMessageBox.warning(self, t("Send failed"), str(result))
                return
            self._chat.clear_input()
            self._chat.append_local_message(
                "", self._me, attachments=result.get("attachments") or [], message=result
            )
            QTimer.singleShot(900, self._reload_messages)

        self._run_async(work, done, tag="send_long_as_file")

    def _on_send(self, text):
        if not self._current_channel:
            return
        text = str(text or "")
        if len(text) > 2000:
            if self._confirm_long_message_conversion():
                self._send_long_message_as_file(text)
            return
        self._chat.set_enabled(False)
        cid = self._current_channel.get("id"); token = self._token
        def work():
            ok, result = self._api.send_message(token, cid, {"content": text}, is_bot=True)
            if not ok: raise RuntimeError(str(result))
            return result
        def done(status, payload):
            self._chat.set_enabled(True)
            if status == "err":
                QMessageBox.warning(self, t("Send failed"), str(payload))
                return
            self._chat.clear_input()
            
            
            self._chat.append_local_message(text, self._me, message=payload if isinstance(payload, dict) else None)
            QTimer.singleShot(900, self._reload_messages)
        self._run_async(work, done, tag="send")

    def _on_send_with_files(self, text, file_paths, spoiler=False):
        if not self._current_channel:
            return
        text = str(text or "")
        file_paths = list(file_paths or [])
        if len(text) > 2000:
            if self._confirm_long_message_conversion():
                self._send_long_message_as_file(text, file_paths)
            return
        if not getattr(self._api, "send_message_file", None):
            QMessageBox.warning(self, t("Send failed"), t("This API adapter does not support file uploads."))
            return
        self._chat.set_enabled(False)
        cid = str(self._current_channel.get("id") or "")
        token = self._token
        selected_paths = list(file_paths)
        _spoiler = bool(spoiler)

        def work():
            ok, result = self._api.send_message_file(
                token, cid, text or "", selected_paths, is_bot=True, spoiler=_spoiler)
            if not ok:
                raise RuntimeError(str(result))
            if not isinstance(result, dict):
                raise RuntimeError("Discord returned an invalid message response.")
            return result

        def done(status, result):
            self._chat.set_enabled(True)
            if status == "err":
                QMessageBox.warning(self, t("Send failed"), str(result))
                return
            self._chat.clear_input()
            self._chat.append_local_message(
                text or "", self._me,
                attachments=result.get("attachments") or [],
                message=result,
            )
            QTimer.singleShot(900, self._reload_messages)

        self._run_async(work, done, tag="send_files")

    def _on_embed_requested(self):
        if not self._current_channel:
            return
        from .compose_dialogs import EmbedComposeDialog, embed_to_message_body
        dlg = EmbedComposeDialog(self)
        if dlg.exec() != QDialog.Accepted:
            return
        payload = dlg.result_payload()
        if not payload:
            return
        body = embed_to_message_body(payload)
        cid = self._current_channel.get("id")
        token = self._token
        file_path = payload.get("file") or None

        def work():
            ok, result = self._api.send_message(token, cid, body, is_bot=True)
            if not ok:
                raise RuntimeError(str(result))
            if file_path:
                ok2, result2 = self._api.send_message_file(
                    token, cid, "", [file_path], is_bot=True)
                if ok2 and isinstance(result2, dict):
                    return result2
            return result

        def done(status, result):
            if status == "err":
                QMessageBox.warning(self, t("Send failed"), str(result))
                return
            self._chat.append_local_message(
                "", self._me, message=result if isinstance(result, dict) else None)
            QTimer.singleShot(900, self._reload_messages)

        self._run_async(work, done, tag="send_embed")

    def _on_poll_requested(self):
        if not self._current_channel:
            return
        from .compose_dialogs import PollComposeDialog, poll_to_message_body
        dlg = PollComposeDialog(self)
        if dlg.exec() != QDialog.Accepted:
            return
        payload = dlg.result_payload()
        if not payload:
            return
        text = poll_to_message_body(payload)
        cid = self._current_channel.get("id")
        token = self._token

        def work():
            ok, result = self._api.send_message(token, cid, {"content": text}, is_bot=True)
            if not ok:
                raise RuntimeError(str(result))
            return result

        def done(status, result):
            if status == "err":
                QMessageBox.warning(self, t("Send failed"), str(result))
                return
            self._chat.append_local_message(text, self._me, message=result if isinstance(result, dict) else None)
            QTimer.singleShot(900, self._reload_messages)

        self._run_async(work, done, tag="send_poll")

    def _on_chat_user_avatar_clicked(self, user):
        if not isinstance(user, dict) or not user.get("id"):
            return
        self._open_profile_popup({"user": dict(user)}, anchor_widget=self._chat)

    def _on_dm_profile_clicked(self, dm, anchor_widget=None):
        raw = dm.get("_raw") if isinstance(dm, dict) else {}
        recipients = raw.get("recipients") if isinstance(raw, dict) else []
        recipient = recipients[0] if isinstance(recipients, list) and recipients else None
        if not isinstance(recipient, dict):
            uid = str((dm or {}).get("recipient_id") or "")
            recipient = {"id": uid, "username": (dm or {}).get("display_name") or "User"}
        if recipient.get("id"):
            self._open_profile_popup({"user": recipient}, anchor_widget=anchor_widget)

    def _open_primary_guild_info(self, tag_data):
        data = dict(tag_data or {}) if isinstance(tag_data, dict) else {}
        gid = str(data.get("guild_id") or "").strip()
        dialog = GuildInfoDialog(data, self)
        if self._guild_info_dialog is not None:
            try:
                self._guild_info_dialog.close()
                self._guild_info_dialog.deleteLater()
            except RuntimeError:
                pass
        self._guild_info_dialog = dialog
        dialog.finished.connect(lambda _r=0, target=dialog: self._clear_guild_info_dialog(target))
        
        
        cached = None
        for item in list(getattr(self, "_guilds", []) or []):
            if str((item or {}).get("id") or "") == gid:
                cached = item
                break
        if cached is None and isinstance(self._current_guild, dict) and str(self._current_guild.get("id") or "") == gid:
            cached = self._current_guild
        if cached:
            dialog.apply_guild(cached)
        dialog.show()
        dialog.raise_()
        if not gid or not getattr(self._api, "guild", None):
            dialog.set_unavailable("The tag data is available, but the bot cannot fetch this server's full details.")
            return
        token = self._token
        def work():
            ok, result = self._api.guild(token, gid, is_bot=True)
            if ok and isinstance(result, dict):
                return result
            
            
            preview_fn = getattr(self._api, "guild_preview", None)
            if preview_fn is not None:
                preview_ok, preview = preview_fn(token, gid, is_bot=True)
                if preview_ok and isinstance(preview, dict):
                    preview["_is_preview"] = True
                    return preview
            raise RuntimeError(str(result))
        def done(status, result):
            if self._guild_info_dialog is not dialog:
                return
            try:
                if status == "ok" and isinstance(result, dict):
                    dialog.apply_guild(result)
                else:
                    dialog.set_unavailable(
                        "The server is not discoverable or the bot cannot access its details. "
                        "The tag and server ID are still shown from the user's profile."
                    )
            except RuntimeError:
                pass
        self._run_async(work, done, tag="primary_guild_info")

    def _clear_guild_info_dialog(self, dialog):
        if getattr(self, "_guild_info_dialog", None) is dialog:
            self._guild_info_dialog = None
        try:
            dialog.deleteLater()
        except RuntimeError:
            pass

    def _load_chat_stickers(self, guild):
        if not getattr(self._api, "guild_stickers", None):
            self._chat.set_guild_stickers([])
            return
        gid = str((guild or {}).get("id") or "")
        if not gid:
            self._chat.set_guild_stickers([])
            return
        token = self._token

        def work():
            ok, result = self._api.guild_stickers(token, gid, is_bot=True)
            if not ok or not isinstance(result, list):
                return []
            return result

        def done(status, result):
            if (status == "ok" and self._mode == "guild" and self._current_guild
                    and str(self._current_guild.get("id") or "") == gid):
                self._chat.set_guild_stickers(result or [])

        self._run_async(work, done, tag="chat_stickers")

    def _on_send_sticker(self, sticker_id):
        if not self._current_channel:
            return
        sid = str(sticker_id or "")
        if not sid:
            return
        cid = self._current_channel.get("id")
        token = self._token
        self._chat.set_enabled(False)

        def work():
            ok, result = self._api.send_message(
                token, cid, {"content": "", "sticker_ids": [sid]}, is_bot=True)
            if not ok:
                raise RuntimeError(str(result))
            return result

        def done(status, payload):
            self._chat.set_enabled(True)
            if status == "err":
                QMessageBox.warning(self, t("Send failed"), str(payload))
                return
            QTimer.singleShot(600, self._reload_messages)

        self._run_async(work, done, tag="send_sticker")

    def _load_chat_emojis(self, guild):
        if not getattr(self._api, "guild_emojis", None):
            self._chat.set_guild_emojis([])
            return
        gid = str((guild or {}).get("id") or "")
        if not gid:
            self._chat.set_guild_emojis([])
            return
        token = self._token
        def work():
            ok, result = self._api.guild_emojis(token, gid, is_bot=True)
            if not ok or not isinstance(result, list):
                return []
            return result
        def done(status, result):
            if status == "ok" and self._mode == "guild" and self._current_guild and str(self._current_guild.get("id") or "") == gid:
                self._chat.set_guild_emojis(result or [])
        self._run_async(work, done, tag="chat_emojis")

    def _remove_profile_dismiss_filter(self):
        app = None
        try:
            from PySide6.QtWidgets import QApplication
            app = QApplication.instance()
        except Exception:
            pass
        filt = getattr(self, "_profile_click_filter", None)
        if app is not None and filt is not None:
            try:
                app.removeEventFilter(filt)
            except RuntimeError:
                pass
        if filt is not None:
            try:
                filt.deleteLater()
            except RuntimeError:
                pass
        self._profile_click_filter = None

    def _on_profile_popup_finished(self, popup):
        if getattr(self, "_profile_popup", None) is popup:
            self._profile_popup = None
            self._remove_profile_dismiss_filter()
        try:
            popup.deleteLater()
        except RuntimeError:
            pass

    def _close_profile_popup(self):
        self._remove_profile_dismiss_filter()
        popup = getattr(self, "_profile_popup", None)
        self._profile_popup = None
        if popup is not None:
            try:
                popup.close()
            except RuntimeError:
                pass

    def _open_profile_popup(self, member, anchor_widget=None):
        user = member.get("user", {}) if isinstance(member, dict) else {}
        if not isinstance(user, dict):
            user = {}
        uid = str(user.get("id") or (member.get("user_id") if isinstance(member, dict) else "") or "")
        
        self._show_profile(member, anchor_widget=anchor_widget)
        if not uid or not getattr(self._api, "user", None):
            return
        
        token = self._token
        def work():
            ok, u = self._api.user(token, uid, is_bot=True)
            if not ok or not isinstance(u, dict):
                return None
            return u
        def done(status, full_user):
            if status != "ok" or not full_user:
                return
            popup = getattr(self, "_profile_popup", None)
            if popup is not None and str(popup.user_id()) == uid:
                try:
                    popup.apply_full_user(full_user)
                except Exception:
                    pass
        self._run_async(work, done, tag="user_full")

    def _show_profile(self, member, anchor_widget=None):
        
        self._close_profile_popup()
        if isinstance(member, dict) and self._mode == "guild" and self._current_guild:
            member = dict(member)
            user = member.get("user") if isinstance(member.get("user"), dict) else {}
            owner_id = str((self._current_guild or {}).get("owner_id") or self._guild_owner_by_id.get(
                str((self._current_guild or {}).get("id") or ""), ""
            ))
            if owner_id and str(user.get("id") or member.get("user_id") or "") == owner_id:
                member["_is_owner"] = True
        popup = ProfilePopup(member, self._current_roles, self)
        self._profile_popup = popup
        popup.finished.connect(lambda _result=0, target=popup: self._on_profile_popup_finished(target))
        try:
            from PySide6.QtWidgets import QApplication
            app = QApplication.instance()
            if app is not None:
                click_filter = _ProfileOutsideClickFilter(popup, self)
                self._profile_click_filter = click_filter
                app.installEventFilter(click_filter)
        except Exception:
            self._profile_click_filter = None
        user = member.get("user", {}) if isinstance(member, dict) else {}
        uid = str((user or {}).get("id") or (member.get("user_id") if isinstance(member, dict) else "") or "")
        popup.message_requested.connect(lambda _uid=uid: self._open_dm_with_user(_uid))
        popup.primary_guild_clicked.connect(self._open_primary_guild_info)
        if anchor_widget is not None:
            from PySide6.QtWidgets import QApplication
            anchor = anchor_widget.mapToGlobal(anchor_widget.rect().topRight())
            x = anchor.x() + 10
            y = anchor.y() - 8
            screen = QApplication.screenAt(anchor) or QApplication.primaryScreen()
            if screen is not None:
                area = screen.availableGeometry()
                if x + popup.width() > area.right():
                    x = anchor.x() - popup.width() - 10
                if y + popup.height() > area.bottom():
                    y = area.bottom() - popup.height()
                if y < area.top():
                    y = area.top()
            popup.move(x, y)
        else:
            r = self._members.mapToGlobal(self._members.rect().topLeft())
            popup.move(r.x() - popup.width() + 40, r.y() + 60)
        popup.show()
        popup.raise_()

    
    def _open_new_dm_dialog(self):
        from .new_dm import NewDMDialog
        dlg = NewDMDialog(self)
        dlg.submitted.connect(self._open_dm_with_user)
        dlg.exec()

    def _open_self_profile(self):
        from .self_profile import SelfProfileDialog
        existing = getattr(self, "_self_profile_dialog", None)
        if existing is not None:
            try:
                existing.raise_(); existing.activateWindow(); return
            except RuntimeError:
                self._self_profile_dialog = None
        dlg = SelfProfileDialog(self._me, self)
        dlg._consume_outside_click = True
        self._self_profile_dialog = dlg
        
        
        try:
            avatar_label = getattr(self._sidebar, "_self_avatar", None)
            sidebar_pixmap = avatar_label.pixmap() if avatar_label is not None else None
            if sidebar_pixmap is not None and not sidebar_pixmap.isNull():
                dlg._header.set_avatar(sidebar_pixmap)
                dlg._avatar_loaded_ok = True
        except (RuntimeError, AttributeError):
            pass
        dlg.submitted.connect(self._apply_self_profile)
        dlg.primary_guild_clicked.connect(self._open_primary_guild_info)
        dlg.finished.connect(lambda _result=0, target=dlg: self._clear_self_profile_dialog(target))
        try:
            app = QApplication.instance()
            if app is not None:
                filt = _ProfileOutsideClickFilter(dlg, self)
                self._self_profile_click_filter = filt
                app.installEventFilter(filt)
        except Exception:
            self._self_profile_click_filter = None
        
        
        token = self._token
        def work():
            ok, me = self._api.me(token, is_bot=True)
            if not ok or not isinstance(me, dict) or not me.get("id"):
                raise RuntimeError(str(me))
            return me
        def done(status, me):
            if status != "ok" or not isinstance(me, dict):
                return
            self._me = me
            try:
                if self._self_profile_dialog is dlg:
                    dlg.update_user_profile(me)
                    self._sidebar.set_self_user(me)
            except RuntimeError:
                pass
        self._run_async(work, done, tag="refresh_self_profile")
        
        
        dlg.show()
        dlg.raise_()

    def _clear_self_profile_dialog(self, dialog):
        if getattr(self, "_self_profile_dialog", None) is dialog:
            self._self_profile_dialog = None
            filt = getattr(self, "_self_profile_click_filter", None)
            if filt is not None:
                try:
                    app = QApplication.instance()
                    if app is not None:
                        app.removeEventFilter(filt)
                    filt.deleteLater()
                except RuntimeError:
                    pass
                self._self_profile_click_filter = None

    def _apply_self_profile(self, payload):
        if not isinstance(payload, dict) or not payload:
            return
        user_payload = {key: payload[key] for key in ("username", "avatar", "banner") if key in payload}
        if not user_payload:
            return
        edit_user = getattr(self._api, "edit_current_user", None)
        if not edit_user:
            QMessageBox.warning(self, t("Could not update profile."), t("Could not update profile."))
            return
        dialog = getattr(self, "_self_profile_dialog", None)
        if dialog is not None:
            dialog.set_saving(True)
        token = self._token

        def work():
            ok, result = edit_user(token, user_payload, is_bot=True)
            if not ok or not isinstance(result, dict):
                raise RuntimeError(str(result))
            return result

        def done(status, result):
            dialog_now = getattr(self, "_self_profile_dialog", None)
            if status == "err":
                if dialog_now is not None:
                    dialog_now.set_saving(False)
                QMessageBox.warning(self, t("Could not update profile."), str(result))
                return
            if isinstance(result, dict) and result.get("id"):
                self._me = result
            try:
                if dialog_now is not None:
                    dialog_now.save_succeeded({"user": self._me})
                self._sidebar.set_self_user(self._me)
            except RuntimeError:
                pass
            QMessageBox.information(self, t("Edit Profile"), t("Profile updated."))

        self._run_async(work, done, tag="edit_self")

    def _open_dm_with_user(self, user_id: str):
        user_id = str(user_id or "").strip()
        if not user_id or not hasattr(self._api, "create_dm"):
            return
        token = self._token
        def work():
            ok, ch = self._api.create_dm(token, user_id, is_bot=True)
            if not ok or not isinstance(ch, dict) or not ch.get("id"):
                raise RuntimeError("create_dm failed")
            return ch
        def done(status, payload):
            if status == "err":
                QMessageBox.warning(
                    self, t("Could not open a DM with that user."),
                    t("The bot may not share a server with them, or DMs are closed."),
                )
                return
            ch = payload
            
            self._on_dm_seen(ch)
            self._mode = "dm"
            self._rail.select_dm()
            recips = ch.get("recipients") or []
            disp = (recips[0].get("global_name") or recips[0].get("username")) if recips else "DM"
            self._on_dm_selected({"id": ch.get("id"), "display_name": disp or "DM"})
        self._run_async(work, done, tag="create_dm")

    def _open_server_settings(self):
        existing = getattr(self, "_server_settings_dialog", None)
        if existing is not None:
            try:
                if self._main_content_stack.currentWidget() is existing:
                    existing.reject()
                else:
                    self._main_content_stack.setCurrentWidget(existing)
                    existing.show()
                return
            except RuntimeError:
                self._server_settings_dialog = None

        if not self._current_guild:
            QMessageBox.information(self, t("Server Settings"), t("Select a server first to open its settings."))
            return
        
        self._close_profile_popup()
        perms = self._as_permission_int(self._current_guild.get("permissions", 0))
        can_manage = bool(perms & ((1 << 5) | (1 << 3)))
        gid = str(self._current_guild.get("id") or "")
        channels = self._guild_channels_by_id.get(gid, [])
        dlg = ServerSettingsDialog(
            self._current_guild, can_manage, channels=channels,
            roles=self._current_roles, permissions=perms,
            bot_user_id=str((self._me or {}).get("id") or ""), parent=self
        )
        
        dlg.setWindowFlags(Qt.Widget | Qt.FramelessWindowHint)
        dlg.setWindowModality(Qt.NonModal)
        self._server_settings_dialog = dlg
        dlg.save_requested.connect(self._apply_server_settings)
        dlg.action_requested.connect(self._on_server_settings_action)
        dlg.finished.connect(lambda _result=0, target=dlg: self._clear_server_settings_dialog(target))
        self._main_content_stack.addWidget(dlg)
        self._main_content_stack.setCurrentWidget(dlg)
        dlg.show()
        try:
            from PySide6.QtWidgets import QApplication
            app = QApplication.instance()
            if app is not None:
                filt = _EmbeddedPageOutsideClickFilter(dlg, self._gear_btn, self)
                self._settings_click_filter = filt
                app.installEventFilter(filt)
        except Exception:
            self._settings_click_filter = None
        
        self._refresh_server_settings_catalogs(gid, dlg)

    def _clear_server_settings_dialog(self, dialog):
        if getattr(self, "_server_settings_dialog", None) is dialog:
            self._server_settings_dialog = None
        filt = getattr(self, "_settings_click_filter", None)
        if filt is not None:
            try:
                from PySide6.QtWidgets import QApplication
                app = QApplication.instance()
                if app is not None:
                    app.removeEventFilter(filt)
                filt.deleteLater()
            except RuntimeError:
                pass
            self._settings_click_filter = None
        stack = getattr(self, "_main_content_stack", None)
        if stack is not None:
            try:
                if stack.currentWidget() is dialog:
                    stack.setCurrentWidget(self._workspace_page)
                stack.removeWidget(dialog)
                dialog.setParent(None)
                dialog.deleteLater()
            except RuntimeError:
                pass

    def _refresh_server_settings_catalogs(self, guild_id, dialog=None, keys=None):
        token = self._token
        gid = str(guild_id or "")
        requested_keys = set(keys) if keys else None
        permissions = self._as_permission_int(getattr(dialog, "_permissions", 0)) if dialog is not None else 0
        if not gid or not token:
            return

        def work():
            result = {}
            endpoint_map = {
                "channels": ("guild_channels", "list"), "roles": ("guild_roles", "list"),
                "emojis": ("guild_emojis", "list"), "stickers": ("guild_stickers", "list"),
                "bans": ("guild_bans", "list"), "invites": ("guild_invites", "list"),
                "webhooks": ("guild_webhooks", "list"), "audit_logs": ("guild_audit_log", "dict"),
                "automod_rules": ("guild_automod_rules", "list"),
                "welcome_screen": ("guild_welcome_screen", "dict"),
                "widget_settings": ("guild_widget_settings", "dict"),
                "scheduled_events": ("guild_scheduled_events", "list"),
                "integrations": ("guild_integrations", "list"),
                "onboarding": ("guild_onboarding", "dict"),
                "active_threads": ("guild_active_threads", "dict"),
                "vanity_url": ("guild_vanity_url", "dict"),
                "soundboard_sounds": ("guild_soundboard_sounds", "dict"),
                "incident_actions": ("guild_incident_actions", "dict"),
                "member_verification": ("guild_member_verification", "dict"),
            }
            permission_gates = {
                "bans": bool(permissions & ((1 << 2) | (1 << 7) | (1 << 3))),
                "invites": bool(permissions & ((1 << 5) | (1 << 7) | (1 << 3))),
                "webhooks": bool(permissions & ((1 << 29) | (1 << 3))),
                "audit_logs": bool(permissions & ((1 << 7) | (1 << 3))),
                "automod_rules": bool(permissions & ((1 << 5) | (1 << 3))),
                "welcome_screen": bool(permissions & ((1 << 5) | (1 << 3))),
                "widget_settings": bool(permissions & ((1 << 5) | (1 << 3))),
                "integrations": bool(permissions & ((1 << 5) | (1 << 3))),
                "onboarding": bool(permissions & ((1 << 5) | (1 << 3))),
                "vanity_url": bool(permissions & ((1 << 5) | (1 << 3))),
                "incident_actions": bool(permissions & ((1 << 5) | (1 << 3))),
                "member_verification": bool(permissions & ((1 << 5) | (1 << 3))),
            }
            for key, (method_name, expected) in endpoint_map.items():
                if requested_keys is not None and key not in requested_keys:
                    continue
                if key in permission_gates and not permission_gates[key]:
                    result[key] = None
                    continue
                method = getattr(self._api, method_name, None)
                if not callable(method):
                    result[key] = None
                    continue
                try:
                    if key == "bans":
                        ok, data = method(token, gid, limit=1000, is_bot=True)
                    elif key == "audit_logs":
                        ok, data = method(token, gid, limit=100, is_bot=True)
                    else:
                        ok, data = method(token, gid, is_bot=True)
                    valid = isinstance(data, list) if expected == "list" else isinstance(data, dict)
                    result[key] = data if ok and valid else None
                except Exception:
                    result[key] = None
            return result

        def done(status, payload):
            if status != "ok" or not isinstance(payload, dict):
                return
            if payload.get("channels") is not None:
                self._guild_channels_by_id[gid] = payload["channels"]
            if payload.get("roles") is not None and self._current_guild and str(self._current_guild.get("id") or "") == gid:
                self._current_roles = payload["roles"]
            target = dialog or getattr(self, "_server_settings_dialog", None)
            if target is not None:
                try:
                    target.update_catalogs(**payload)
                except RuntimeError:
                    pass
        self._run_async(work, done, tag="server_settings_catalogs")

    def _on_server_settings_action(self, payload):
        if not isinstance(payload, dict):
            return
        dialog = getattr(self, "_server_settings_dialog", None)
        guild = dict(getattr(dialog, "_guild", {}) or {}) if dialog is not None else dict(self._current_guild or {})
        gid = str(guild.get("id") or "")
        token = self._token
        action = str(payload.get("action") or "")
        if not gid or not token or not action:
            return

        def work():
            kwargs = {"is_bot": True}
            if action == "role_create":
                method, args = "create_role", (token, gid, payload.get("body") or {})
            elif action == "role_edit":
                method, args = "edit_role", (token, gid, str(payload.get("id") or ""), payload.get("body") or {})
            elif action == "role_delete":
                method, args = "delete_role", (token, gid, str(payload.get("id") or ""))
            elif action == "role_position":
                method, args = "edit_role_positions", (token, gid, [{"id": str(payload.get("id") or ""), "position": int(payload.get("position") or 1)}])
            elif action == "channel_create":
                method, args = "create_channel", (token, gid, payload.get("body") or {})
            elif action == "channel_edit":
                method, args = "edit_channel", (token, str(payload.get("id") or ""), payload.get("body") or {})
            elif action == "channel_delete":
                method, args = "delete_channel", (token, str(payload.get("id") or ""))
            elif action == "channel_overwrite_set":
                method, args = "set_channel_permission_overwrite", (
                    token, str(payload.get("channel_id") or ""), str(payload.get("overwrite_id") or ""),
                    str(payload.get("allow") or "0"), str(payload.get("deny") or "0"),
                    int(payload.get("overwrite_type", 0) or 0),
                )
                kwargs["reason"] = str(payload.get("reason") or "Updated channel permissions")
            elif action == "channel_overwrite_delete":
                method, args = "delete_channel_permission_overwrite", (
                    token, str(payload.get("channel_id") or ""), str(payload.get("overwrite_id") or ""),
                )
                kwargs["reason"] = str(payload.get("reason") or "Removed channel permission override")
            elif action == "emoji_create":
                method, args = "create_emoji", (token, gid, payload.get("name") or "emoji", payload.get("image") or "")
            elif action == "emoji_delete":
                method, args = "delete_emoji", (token, gid, str(payload.get("id") or ""))
            elif action == "sticker_create":
                method, args = "create_sticker", (
                    token, gid, payload.get("name") or "sticker", payload.get("description") or "",
                    payload.get("tags") or "🙂", payload.get("file_bytes") or b"", payload.get("file_ext") or "png",
                )
            elif action == "sticker_delete":
                method, args = "delete_sticker", (token, gid, str(payload.get("id") or ""))
            elif action == "ban_unban":
                method, args = "unban_member", (token, gid, str(payload.get("id") or ""))
            elif action == "member_kick":
                method, args = "kick_member", (token, gid, str(payload.get("id") or ""))
                kwargs["reason"] = str(payload.get("reason") or "")
            elif action == "member_ban":
                method, args = "ban_member", (token, gid, str(payload.get("id") or ""))
                kwargs["reason"] = str(payload.get("reason") or "")
            elif action == "member_timeout":
                minutes = max(1, min(40320, int(payload.get("minutes") or 10)))
                until = (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat(timespec="seconds").replace("+00:00", "Z")
                method, args = "timeout_member", (token, gid, str(payload.get("id") or ""), until)
                kwargs["reason"] = str(payload.get("reason") or "")
            elif action == "member_role_add":
                method, args = "add_member_role", (token, gid, str(payload.get("id") or ""), str(payload.get("role_id") or ""))
            elif action == "member_role_remove":
                method, args = "remove_member_role", (token, gid, str(payload.get("id") or ""), str(payload.get("role_id") or ""))
            elif action == "member_nickname":
                method, args = "edit_guild_member", (
                    token, gid, str(payload.get("id") or ""), {"nick": payload.get("nickname") or None},
                )
                kwargs["reason"] = str(payload.get("reason") or "Updated member nickname")
            elif action == "invite_create":
                method, args = "create_invite", (token, str(payload.get("channel_id") or ""), payload.get("body") or {})
            elif action == "invite_delete":
                method, args = "delete_invite", (token, str(payload.get("code") or ""))
            elif action == "webhook_create":
                method, args = "create_webhook", (token, str(payload.get("channel_id") or ""), str(payload.get("name") or "11tool webhook"))
            elif action == "webhook_edit":
                method, args = "edit_webhook", (token, str(payload.get("id") or ""), payload.get("body") or {})
            elif action == "webhook_delete":
                method, args = "delete_webhook", (token, str(payload.get("id") or ""))
            elif action == "automod_create":
                method, args = "create_automod_rule", (token, gid, payload.get("body") or {})
            elif action == "automod_edit":
                method, args = "edit_automod_rule", (token, gid, str(payload.get("id") or ""), payload.get("body") or {})
            elif action == "automod_delete":
                method, args = "delete_automod_rule", (token, gid, str(payload.get("id") or ""))
            elif action == "welcome_screen_save":
                method, args = "edit_guild_welcome_screen", (token, gid, payload.get("body") or {})
            elif action == "widget_save":
                method, args = "edit_guild_widget_settings", (token, gid, payload.get("body") or {})
            elif action == "scheduled_event_create":
                method, args = "create_scheduled_event", (token, gid, payload.get("body") or {})
                kwargs["reason"] = str(payload.get("reason") or "Created scheduled event")
            elif action == "scheduled_event_delete":
                method, args = "delete_scheduled_event", (token, gid, str(payload.get("id") or ""))
                kwargs["reason"] = str(payload.get("reason") or "Deleted scheduled event")
            elif action == "scheduled_event_cancel":
                method, args = "edit_scheduled_event", (token, gid, str(payload.get("id") or ""), {"status": 4})
                kwargs["reason"] = str(payload.get("reason") or "Cancelled scheduled event")
            elif action == "integration_delete":
                method, args = "delete_guild_integration", (token, gid, str(payload.get("id") or ""))
                kwargs["reason"] = str(payload.get("reason") or "Removed guild integration")
            elif action == "onboarding_save":
                method, args = "edit_guild_onboarding", (token, gid, payload.get("body") or {})
                kwargs["reason"] = str(payload.get("reason") or "Updated server onboarding")
            elif action == "soundboard_create":
                method, args = "create_guild_soundboard_sound", (token, gid, payload.get("body") or {})
                kwargs["reason"] = "Added a server soundboard sound"
            elif action == "soundboard_edit":
                method, args = "edit_guild_soundboard_sound", (token, gid, str(payload.get("id") or ""), payload.get("body") or {})
                kwargs["reason"] = "Updated a server soundboard sound"
            elif action == "soundboard_delete":
                method, args = "delete_guild_soundboard_sound", (token, gid, str(payload.get("id") or ""))
                kwargs["reason"] = "Deleted a server soundboard sound"
            elif action == "incident_actions_save":
                method, args = "edit_guild_incident_actions", (token, gid, payload.get("body") or {})
                kwargs["reason"] = "Updated guild incident actions"
            elif action == "member_verification_save":
                method, args = "edit_guild_member_verification", (token, gid, payload.get("body") or {})
                kwargs["reason"] = "Updated membership screening"
            elif action == "thread_archive":
                method, args = "edit_channel", (token, str(payload.get("id") or ""), {"archived": True})
            else:
                raise RuntimeError(f"Unsupported server action: {action}")

            api_method = getattr(self._api, method, None)
            if not callable(api_method):
                raise RuntimeError(f"This API operation is not available in the current build: {method}")
            ok, result = api_method(*args, **kwargs)
            if not ok:
                raise RuntimeError(str(result))
            return result

        def done(status, result):
            if status == "err":
                QMessageBox.warning(self, t("Server action failed"), str(result))
                return
            
            
            current_dialog = getattr(self, "_server_settings_dialog", None)
            if current_dialog is not None and str(getattr(current_dialog, "_guild", {}).get("id") or "") == gid:
                refresh_keys = {
                    "role_create": ["roles"], "role_edit": ["roles"], "role_delete": ["roles"], "role_position": ["roles"],
                    "channel_create": ["channels"], "channel_edit": ["channels"], "channel_delete": ["channels"],
                    "channel_overwrite_set": ["channels"], "channel_overwrite_delete": ["channels"],
                    "emoji_create": ["emojis"], "emoji_delete": ["emojis"],
                    "sticker_create": ["stickers"], "sticker_delete": ["stickers"],
                    "ban_unban": ["bans"], "invite_create": ["invites"], "invite_delete": ["invites"],
                    "webhook_create": ["webhooks"], "webhook_edit": ["webhooks"], "webhook_delete": ["webhooks"],
                    "automod_create": ["automod_rules"], "automod_edit": ["automod_rules"], "automod_delete": ["automod_rules"],
                    "welcome_screen_save": ["welcome_screen"], "widget_save": ["widget_settings"],
                    "scheduled_event_create": ["scheduled_events"], "scheduled_event_delete": ["scheduled_events"],
                    "scheduled_event_cancel": ["scheduled_events"],
                    "integration_delete": ["integrations"], "onboarding_save": ["onboarding"],
                    "thread_archive": ["active_threads"],
                    "soundboard_create": ["soundboard_sounds"], "soundboard_edit": ["soundboard_sounds"],
                    "soundboard_delete": ["soundboard_sounds"], "incident_actions_save": ["incident_actions"],
                    "member_verification_save": ["member_verification"],
                }
                self._refresh_server_settings_catalogs(gid, current_dialog, refresh_keys.get(action, ["audit_logs"]))
            if action in ("member_kick", "member_ban", "member_timeout", "member_role_add", "member_role_remove", "member_nickname", "ban_unban"):

                current_guild = self._current_guild
                if self._mode == "guild" and isinstance(current_guild, dict) and str(current_guild.get("id") or "") == gid:
                    self._load_members(current_guild)
            if action == "invite_create" and isinstance(result, dict) and result.get("code"):
                code = str(result.get("code"))
                QMessageBox.information(self, "초대 링크 생성 완료", f"https://discord.gg/{code}")
            else:
                QMessageBox.information(self, "완료", "서버 변경 사항을 적용했습니다.")
        self._run_async(work, done, tag=f"server_action:{action}")

    def _apply_server_settings(self, payload):
        active_settings = getattr(self, "_server_settings_dialog", None)
        target_guild = getattr(active_settings, "_guild", None) if active_settings is not None else None
        if not isinstance(target_guild, dict):
            target_guild = self._current_guild
        if not isinstance(target_guild, dict):
            return
        gid = str(target_guild.get("id") or "")
        token = self._token
        if not gid:
            return
        def work():
            ok, res = self._api.edit_guild(token, gid, payload, is_bot=True)
            if not ok:
                raise RuntimeError(str(res))
            return True
        dialog = getattr(self, "_server_settings_dialog", None)
        def done(status, result):
            target = getattr(self, "_server_settings_dialog", None)
            if target is not None and str((getattr(target, "_guild", {}) or {}).get("id") or "") == gid:
                try:
                    if status == "err":
                        target.save_failed()
                    else:
                        target.save_succeeded(payload)
                except RuntimeError:
                    pass
            if status == "err":
                QMessageBox.warning(self, t("Save failed"), str(result))
                return
            
            
            current = self._current_guild
            if isinstance(current, dict) and str(current.get("id") or "") == gid:
                current.update(payload)
            QMessageBox.information(self, t("Saved"), t("Server settings updated."))
        self._run_async(work, done, tag="edit_guild")

    
    def _run_async(self, fn, done_cb, tag=""):
        bridge = self._bridge
        def worker():
            try:
                res = ("ok", fn())
            except Exception as ex:
                res = ("err", str(ex))
            
            
            if self._shutting_down:
                return
            try:
                bridge.completed.emit((tag, res, done_cb))
            except RuntimeError:
                pass
        threading.Thread(target=worker, daemon=True).start()

    def _on_async_done(self, triple):
        if self._shutting_down:
            return
        tag, res, done_cb = triple
        status, payload = res
        try:
            done_cb(status, payload)
        except Exception:
            traceback.print_exc()

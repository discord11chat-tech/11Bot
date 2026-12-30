
from PySide6.QtCore import Qt, Signal, QRectF, QDateTime
from PySide6.QtGui import QPainter, QColor, QPainterPath, QBrush, QPen, QLinearGradient
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QTextEdit, QFrame,
    QPushButton, QComboBox, QScrollArea, QWidget, QStackedWidget, QCheckBox,
    QFileDialog, QMessageBox, QInputDialog, QSpinBox, QColorDialog, QApplication, QDateTimeEdit,
)

from . import theme
from .i18n import t, current_language
import base64
import mimetypes
import os
import re
import json


def _kr(en, ko):
    return ko if current_language() == "ko" else en


class ServerSettingsDialog(QDialog):
    save_requested = Signal(dict)
    action_requested = Signal(dict)

    def __init__(self, guild: dict, can_manage: bool, channels=None, roles=None,
                 permissions=0, emojis=None, stickers=None, bans=None, bot_user_id="",
                 invites=None, webhooks=None, audit_logs=None, automod_rules=None,
                 welcome_screen=None, widget_settings=None, scheduled_events=None,
                 integrations=None, onboarding=None, active_threads=None, vanity_url=None,
                 soundboard_sounds=None, incident_actions=None, member_verification=None, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet("QLabel{border:0;outline:0;} QFrame{outline:0;}")
        self.resize(1080, 780)
        self.setMinimumSize(920, 660)
        self._guild = dict(guild or {})
        self._can_manage = bool(can_manage)
        self._permissions = int(permissions or 0)
        admin = bool(self._permissions & (1 << 3))
        self._can_manage_roles = admin or bool(self._permissions & (1 << 28))
        self._can_manage_channels = admin or bool(self._permissions & (1 << 4))
        self._can_manage_expressions = admin or bool(self._permissions & ((1 << 30) | (1 << 43)))
        self._can_manage_all_expressions = admin or bool(self._permissions & (1 << 30))
        self._bot_user_id = str(bot_user_id or "")
        self._can_view_bans = admin or bool(self._permissions & ((1 << 2) | (1 << 7)))
        self._can_unban = admin or bool(self._permissions & (1 << 2))
        self._can_kick = admin or bool(self._permissions & (1 << 1))
        self._can_ban = admin or bool(self._permissions & (1 << 2))
        self._can_timeout = admin or bool(self._permissions & (1 << 40))
        self._can_create_invites = admin or bool(self._permissions & (1 << 0))
        self._can_view_invites = admin or bool(self._permissions & ((1 << 5) | (1 << 7)))
        self._can_delete_invites = admin or bool(self._permissions & ((1 << 4) | (1 << 5)))
        self._can_manage_webhooks = admin or bool(self._permissions & (1 << 29))
        self._can_view_audit = admin or bool(self._permissions & (1 << 7))
        self._can_manage_guild = admin or bool(self._permissions & (1 << 5))
        self._can_create_events = admin or bool(self._permissions & (1 << 44))
        self._can_manage_events = admin or bool(self._permissions & (1 << 33))
        self._can_manage_threads = admin or bool(self._permissions & (1 << 34))
        self._can_manage_onboarding = self._can_manage_guild and self._can_manage_roles
        self._can_manage_incidents = self._can_manage_guild
        self._can_manage_screening = self._can_manage_guild
        self._can_create_soundboard = admin or bool(self._permissions & (1 << 43))
        self._can_manage_soundboard = admin or bool(self._permissions & (1 << 30))
        self._channels = [c for c in (channels or []) if isinstance(c, dict)]
        self._roles = [r for r in (roles or []) if isinstance(r, dict)]
        self._emojis = [e for e in (emojis or []) if isinstance(e, dict)]
        self._stickers = [x for x in (stickers or []) if isinstance(x, dict)]
        self._bans = [b for b in (bans or []) if isinstance(b, dict)]
        self._invites = [x for x in (invites or []) if isinstance(x, dict)]
        self._webhooks = [x for x in (webhooks or []) if isinstance(x, dict)]
        self._audit_logs = audit_logs if isinstance(audit_logs, dict) else {}
        self._automod_rules = [x for x in (automod_rules or []) if isinstance(x, dict)]
        self._welcome_screen = welcome_screen if isinstance(welcome_screen, dict) else {}
        self._widget_settings = widget_settings if isinstance(widget_settings, dict) else {}
        self._scheduled_events = [x for x in (scheduled_events or []) if isinstance(x, dict)]
        self._integrations = [x for x in (integrations or []) if isinstance(x, dict)]
        self._onboarding = onboarding if isinstance(onboarding, dict) else {}
        self._active_threads = active_threads if isinstance(active_threads, dict) else {}
        self._vanity_url = vanity_url if isinstance(vanity_url, dict) else {}
        raw_sounds = soundboard_sounds if isinstance(soundboard_sounds, dict) else {}
        self._soundboard_sounds = raw_sounds.get("items", []) if isinstance(raw_sounds.get("items"), list) else (soundboard_sounds if isinstance(soundboard_sounds, list) else [])
        self._incident_actions = incident_actions if isinstance(incident_actions, dict) else {}
        self._member_verification = member_verification if isinstance(member_verification, dict) else {}
        self._guild_image_payload = {}
        self._allow_close = False
        self._initial_save_payload = None
        self._save_in_progress = False
        self._close_after_save = False

        root = QVBoxLayout(self); root.setContentsMargins(0, 0, 0, 0)
        shell = _Shell(); root.addWidget(shell)
        sl = QHBoxLayout(shell); sl.setContentsMargins(0, 0, 0, 0); sl.setSpacing(0)

        
        nav = QFrame(); nav.setObjectName("settingsNav"); nav.setFixedWidth(232)
        nav.setStyleSheet(
            "QFrame#settingsNav{background:qlineargradient(x1:0,y1:0,x2:0.8,y2:1,"
            "stop:0 rgba(42,50,69,0.94),stop:0.18 rgba(13,18,28,0.96),"
            "stop:1 rgba(6,9,15,0.98));border-top-left-radius:13px;"
            "border-bottom-left-radius:13px;border:0;border-right:1px solid rgba(220,230,255,0.11);}"
        )
        nav_outer = QVBoxLayout(nav); nav_outer.setContentsMargins(0, 0, 0, 0); nav_outer.setSpacing(0)
        nav_scroll = QScrollArea(); nav_scroll.setWidgetResizable(True); nav_scroll.setFrameShape(QFrame.NoFrame)
        nav_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        nav_scroll.setStyleSheet("QScrollArea{background:transparent;border:0;} QScrollBar:vertical{background:transparent;width:5px;} QScrollBar::handle:vertical{background:rgba(170,185,220,0.25);border-radius:2px;min-height:24px;} QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0;}")
        nav_body = QWidget(); nav_body.setStyleSheet("background:transparent;")
        nl = QVBoxLayout(nav_body); nl.setContentsMargins(12, 18, 12, 18); nl.setSpacing(3)
        nav_scroll.setWidget(nav_body); nav_outer.addWidget(nav_scroll)
        nav_caption = QLabel(_kr("SERVER SETTINGS", "서버 설정"))
        nav_caption.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;border:0;font-size:8pt;font-weight:800;letter-spacing:1px;padding:0 8px 2px 8px;")
        nl.addWidget(nav_caption)
        gname = QLabel(guild.get("name", "").upper())
        gname.setWordWrap(True)
        gname.setStyleSheet(f"color:{theme.TXT_NORMAL};background:transparent;border:0;font-size:9pt;font-weight:700;letter-spacing:0.3px;padding:2px 8px 10px 8px;")
        nl.addWidget(gname)
        sep = QFrame(); sep.setFixedHeight(1); sep.setStyleSheet(f"background:{theme.DIV_SOFT};border:0;")
        nl.addWidget(sep)
        nl.addSpacing(8)

        self._nav_btns = []
        self._stack = QStackedWidget(); self._stack.setStyleSheet("background:transparent;")

        self._page_titles = []
        self._add_section(nl, _kr("Overview", "개요"), self._build_overview(guild, can_manage))
        self._add_section(nl, _kr("Roles", "역할"), self._build_roles())
        self._add_section(nl, _kr("Channels", "채널"), self._build_channels())
        self._add_section(nl, _kr("Emojis", "이모지"), self._build_emojis())
        self._add_section(nl, _kr("Stickers", "스티커"), self._build_stickers())
        self._add_section(nl, _kr("Bans", "차단 목록"), self._build_bans())
        self._add_section(nl, _kr("Moderation", "멤버 관리"), self._build_moderation())
        self._add_section(nl, _kr("Invites", "초대 링크"), self._build_invites())
        self._add_section(nl, _kr("Webhooks", "웹후크"), self._build_webhooks())
        self._add_section(nl, _kr("AutoMod", "자동 관리"), self._build_automod())
        self._add_section(nl, _kr("Audit Log", "감사 로그"), self._build_audit_log())
        self._add_section(nl, _kr("Welcome Screen", "환영 화면"), self._build_welcome_screen())
        self._add_section(nl, _kr("Server Widget", "서버 위젯"), self._build_widget_settings())
        self._add_section(nl, _kr("Safety Setup", "안전 설정"), self._build_safety(guild, can_manage))
        self._add_section(nl, _kr("Engagement", "참여 설정"), self._build_engagement(guild, can_manage))
        self._add_section(nl, _kr("Notifications", "알림"), self._build_notifications(guild, can_manage))
        self._add_section(nl, _kr("Scheduled Events", "예약 이벤트"), self._build_scheduled_events())
        self._add_section(nl, _kr("Integrations", "연동"), self._build_integrations())
        self._add_section(nl, _kr("Onboarding", "신규 멤버 온보딩"), self._build_onboarding())
        self._add_section(nl, _kr("Active Threads", "활성 스레드"), self._build_active_threads())
        self._add_section(nl, _kr("Soundboard", "사운드보드"), self._build_soundboard())
        self._add_section(nl, _kr("Incident Actions", "긴급 보안 조치"), self._build_incident_actions())
        self._add_section(nl, _kr("Membership Screening", "가입 인증"), self._build_member_verification())
        nl.addStretch()
        if self._nav_btns:
            self._nav_btns[0].setChecked(True)
            self._stack.setCurrentIndex(0)
        sl.addWidget(nav)

        
        right = QFrame(); right.setObjectName("settingsContent"); right.setStyleSheet(
            "QFrame#settingsContent{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,"
            "stop:0 rgba(35,42,60,0.88),stop:0.16 rgba(17,22,33,0.94),"
            "stop:0.76 rgba(12,16,25,0.97),stop:1 rgba(6,9,15,0.98));"
            "border-top-right-radius:13px;border-bottom-right-radius:13px;border:0;}"
        )
        rl = QVBoxLayout(right); rl.setContentsMargins(0, 0, 0, 0); rl.setSpacing(0)

        
        hdr = QHBoxLayout(); hdr.setContentsMargins(28, 18, 16, 6)
        self._title = QLabel(_kr("Server Overview", "서버 개요"))
        self._title.setStyleSheet(f"color:{theme.TXT_PRIMARY};background:transparent;border:0;font-size:16pt;font-weight:800;")
        hdr.addWidget(self._title, 1)
        close = QPushButton("✕"); close.setFixedSize(30, 30); close.setCursor(Qt.PointingHandCursor)
        close.setStyleSheet(
            "QPushButton{background:rgba(255,255,255,0.035);border:1px solid rgba(220,230,255,0.12);"
            "border-radius:15px;color:#a6afc0;font-size:11pt;font-weight:600;}"
            "QPushButton:hover{background:rgba(240,105,117,0.16);border-color:rgba(240,105,117,0.36);color:#ffadb4;}"
        )
        close.clicked.connect(self.reject)
        hdr.addWidget(close)
        rl.addLayout(hdr)

        if not can_manage:
            warn = QLabel(_kr("Some settings require Manage Server. Other tools are enabled separately when the bot has their specific permissions.", "일부 설정에는 서버 관리 권한이 필요합니다. 그 외 도구는 봇이 해당 기능의 개별 권한을 보유한 경우 사용할 수 있습니다."))
            warn.setWordWrap(True)
            warn.setStyleSheet(
                "background:qlineargradient(x1:0,y1:0,x2:1,y2:0,"
                "stop:0 rgba(240,178,50,0.13),stop:1 rgba(240,178,50,0.045));"
                "border:1px solid rgba(240,190,90,0.22);border-radius:9px;"
                "color:#f2c979;padding:10px 14px;margin:0 24px;font-size:9pt;"
            )
            rl.addWidget(warn)

        rl.addWidget(self._stack, 1)

        
        foot = QHBoxLayout(); foot.setContentsMargins(28, 10, 28, 18)
        foot.addStretch()
        cancel = QPushButton(t("Cancel")); cancel.setFixedSize(96, 38); cancel.setCursor(Qt.PointingHandCursor)
        cancel.setStyleSheet(f"QPushButton{{background:transparent;color:{theme.TXT_NORMAL};border:0;font-size:10pt;}} QPushButton:hover{{color:white;}}")
        cancel.clicked.connect(self.reject)
        self._save_btn = QPushButton(t("Save Changes")); self._save_btn.setFixedSize(150, 38); self._save_btn.setCursor(Qt.PointingHandCursor)
        self._save_btn.setStyleSheet(
            "QPushButton{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,"
            "stop:0 rgba(145,158,255,0.96),stop:0.5 rgba(104,122,246,0.96),"
            "stop:1 rgba(76,91,205,0.98));color:white;"
            "border:1px solid rgba(235,240,255,0.27);border-radius:9px;font-size:9.5pt;font-weight:750;}"
            "QPushButton:hover{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,"
            "stop:0 rgba(159,171,255,1),stop:1 rgba(91,108,226,1));border-color:rgba(255,255,255,0.42);}"
            "QPushButton:disabled{background:rgba(95,105,145,0.28);color:#788197;border-color:rgba(255,255,255,0.06);}"
        )
        self._save_btn.setEnabled(can_manage)
        self._save_btn.clicked.connect(self._on_save)
        foot.addWidget(cancel); foot.addWidget(self._save_btn)
        rl.addLayout(foot)

        sl.addWidget(right, 1)
        
        
        self._initial_save_payload = self._collect_save_payload()

    
    def _add_section(self, nav_layout, title, page):
        idx = self._stack.count()
        self._stack.addWidget(page)
        self._page_titles.append(title)
        btn = QPushButton(title)
        btn.setCheckable(True); btn.setCursor(Qt.PointingHandCursor); btn.setMinimumHeight(32)
        btn.setStyleSheet(
            f"QPushButton{{background:transparent;border:1px solid transparent;color:{theme.TXT_MUTED};"
            f"text-align:left;padding:5px 11px;border-radius:8px;font-size:9.5pt;font-weight:600;}}"
            "QPushButton:hover{background:rgba(190,205,245,0.075);"
            "border-color:rgba(220,230,255,0.075);color:#e7ebf5;}"
            "QPushButton:checked{background:rgba(119,135,255,0.17);"
            "border-color:rgba(155,170,255,0.20);color:#ffffff;}"
        )
        def _sel():
            for b in self._nav_btns: b.setChecked(b is btn)
            self._stack.setCurrentIndex(idx)
            self._title.setText(title)
        btn.clicked.connect(_sel)
        nav_layout.addWidget(btn)
        self._nav_btns.append(btn)

    
    def _page_scroll(self):
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet(
            "QScrollArea{background:transparent;border:0;}"
            "QScrollBar:vertical{background:transparent;width:6px;margin:4px 1px;}"
            "QScrollBar::handle:vertical{background:rgba(164,178,212,0.30);border-radius:3px;min-height:28px;}"
            "QScrollBar::handle:vertical:hover{background:rgba(190,202,232,0.48);}"
            "QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0px;}"
            "QScrollBar::sub-page:vertical,QScrollBar::add-page:vertical{background:transparent;}"
        )
        body = QWidget(); body.setStyleSheet("background:transparent;")
        lay = QVBoxLayout(body); lay.setContentsMargins(28, 8, 28, 16); lay.setSpacing(14)
        scroll.setWidget(body)
        return scroll, lay

    def _build_overview(self, guild, can_manage):
        scroll, bl = self._page_scroll()
        bl.addWidget(_section_label(_kr("SERVER NAME", "서버 이름")))
        self._name_input = QLineEdit(guild.get("name", "")); self._name_input.setMaxLength(100)
        self._style_input(self._name_input); self._name_input.setMinimumHeight(38)
        bl.addWidget(self._name_input)

        bl.addWidget(_section_label(_kr("DESCRIPTION", "서버 설명")))
        self._desc_input = QTextEdit(); self._desc_input.setPlainText(guild.get("description", "") or "")
        self._desc_input.setFixedHeight(90); self._style_input(self._desc_input)
        bl.addWidget(self._desc_input)

        bl.addWidget(_section_label(_kr("SERVER BRANDING", "서버 브랜딩")))
        image_row = QHBoxLayout()
        self._icon_btn = self._action_button(_kr("Upload server icon", "서버 아이콘 업로드"), lambda: self._pick_guild_image("icon"))
        self._banner_btn = self._action_button(_kr("Upload server banner", "서버 배너 업로드"), lambda: self._pick_guild_image("banner"))
        self._icon_btn.setEnabled(can_manage); self._banner_btn.setEnabled(can_manage)
        image_row.addWidget(self._icon_btn); image_row.addWidget(self._banner_btn); image_row.addStretch()
        bl.addLayout(image_row)
        if self._guild.get("icon"):
            icon_hint = QLabel(_kr("Current server icon is set. Uploading a new image replaces it.", "현재 서버 아이콘이 설정되어 있습니다. 새 이미지를 업로드하면 교체됩니다."))
            icon_hint.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;font-size:8pt;")
            bl.addWidget(icon_hint)

        detail = QLabel(_kr(
            "The server name and description are displayed to members across Discord.",
            "서버 이름과 설명은 Discord 곳곳에 표시됩니다."
        ))
        detail.setWordWrap(True)
        detail.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;font-size:9pt;")
        bl.addWidget(detail)
        bl.addStretch()
        if not can_manage:
            for w in (self._name_input, self._desc_input): w.setEnabled(False)
        return scroll


    def _pick_guild_image(self, field):
        path, _ = QFileDialog.getOpenFileName(
            self, _kr("Choose server image", "서버 이미지 선택"), "",
            "Images (*.png *.jpg *.jpeg *.gif *.webp)"
        )
        if not path:
            return
        try:
            with open(path, "rb") as handle:
                raw = handle.read()
        except OSError as exc:
            QMessageBox.warning(self, _kr("File error", "파일 오류"), str(exc))
            return
        if not raw:
            return
        mime = mimetypes.guess_type(path)[0] or "image/png"
        self._guild_image_payload[field] = f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"
        button = self._icon_btn if field == "icon" else self._banner_btn
        button.setText(_kr("Icon selected ✓", "아이콘 선택됨 ✓") if field == "icon" else _kr("Banner selected ✓", "배너 선택됨 ✓"))

    def _catalog_row(self, icon_text, title, detail="", accent=None):
        row = QFrame(); row.setObjectName("catalogRow")
        row.setStyleSheet(
            "QFrame#catalogRow{background:rgba(230,238,255,0.035);"
            "border:1px solid rgba(220,230,255,0.075);border-radius:9px;}"
            "QFrame#catalogRow:hover{background:rgba(230,238,255,0.065);"
            "border-color:rgba(220,230,255,0.13);}"
        )
        h = QHBoxLayout(row); h.setContentsMargins(12, 8, 12, 8); h.setSpacing(11)
        marker = QLabel(icon_text); marker.setFixedWidth(24); marker.setAlignment(Qt.AlignCenter)
        marker.setStyleSheet(
            f"color:{accent or theme.TXT_MUTED};background:transparent;"
            "font-size:12pt;font-weight:800;border:0;"
        )
        h.addWidget(marker)
        col = QVBoxLayout(); col.setContentsMargins(0, 0, 0, 0); col.setSpacing(2)
        name = QLabel(title); name.setTextInteractionFlags(Qt.TextSelectableByMouse)
        name.setStyleSheet(f"color:{theme.TXT_PRIMARY};background:transparent;font-size:9.5pt;font-weight:650;border:0;")
        col.addWidget(name)
        if detail:
            sub = QLabel(detail); sub.setWordWrap(True)
            sub.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;font-size:8pt;border:0;")
            col.addWidget(sub)
        h.addLayout(col, 1)
        return row

    def _action_button(self, label, callback, destructive=False):
        button = QPushButton(label)
        button.setCursor(Qt.PointingHandCursor)
        button.setFixedHeight(29)
        if destructive:
            button.setStyleSheet(
                "QPushButton{background:rgba(235,85,100,0.10);color:#ff9ca7;"
                "border:1px solid rgba(235,100,120,0.22);border-radius:7px;padding:0 9px;font-size:8pt;font-weight:700;}"
                "QPushButton:hover{background:rgba(235,85,100,0.20);border-color:rgba(235,100,120,0.42);}"
            )
        else:
            button.setStyleSheet(
                "QPushButton{background:rgba(255,255,255,0.055);color:#dce4f5;"
                "border:1px solid rgba(220,230,255,0.13);border-radius:7px;padding:0 9px;font-size:8pt;font-weight:700;}"
                "QPushButton:hover{background:rgba(130,145,255,0.16);border-color:rgba(155,170,255,0.32);}"
            )
        button.clicked.connect(callback)
        return button

    def _emit_action(self, payload):
        self.action_requested.emit(payload)

    def _open_role_editor(self, role=None):
        dlg = _RoleEditorDialog(role=role, parent=self)
        if dlg.exec() == QDialog.Accepted:
            body = dlg.payload()
            if role:
                self._emit_action({"action": "role_edit", "id": str(role.get("id") or ""), "body": body})
            else:
                self._emit_action({"action": "role_create", "body": body})

    def _delete_role(self, role):
        rid = str(role.get("id") or "")
        name = role.get("name") or "role"
        if not rid:
            return
        answer = QMessageBox.question(
            self, _kr("Delete role", "역할 삭제"),
            _kr(f"Delete the role '{name}'? This cannot be undone.", f"'{name}' 역할을 삭제할까요? 되돌릴 수 없습니다."),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if answer == QMessageBox.Yes:
            self._emit_action({"action": "role_delete", "id": rid})

    def _build_roles(self):
        scroll, bl = self._page_scroll()
        top = QHBoxLayout()
        intro = QLabel(_kr("Manage server roles and their permission bitfields.", "서버 역할과 역할 권한을 관리합니다."))
        intro.setWordWrap(True)
        intro.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;font-size:8.5pt;")
        top.addWidget(intro, 1)
        add_btn = self._action_button(_kr("+ Create role", "+ 역할 만들기"), lambda: self._open_role_editor())
        add_btn.setEnabled(self._can_manage_roles)
        top.addWidget(add_btn)
        bl.addLayout(top)
        if not self._can_manage_roles:
            note = QLabel(_kr("Requires Manage Roles. The bot can only manage roles below its highest role.", "역할 관리 권한이 필요합니다. 봇의 가장 높은 역할보다 아래에 있는 역할만 관리할 수 있습니다."))
            note.setWordWrap(True); note.setStyleSheet("color:#e7bf78;background:rgba(230,170,70,0.08);border:1px solid rgba(230,170,70,0.18);border-radius:8px;padding:9px;font-size:8pt;")
            bl.addWidget(note)
        def _role_sort(role):
            try: position = int(role.get("position", 0) or 0)
            except (TypeError, ValueError): position = 0
            return position, str(role.get("name") or "").lower()
        roles = sorted(self._roles, key=_role_sort, reverse=True)
        if not roles:
            empty = QLabel(_kr("No role data was returned for this server.", "서버 역할 데이터가 없습니다."))
            empty.setStyleSheet(f"color:{theme.TXT_MUTED};background:transparent;padding:14px 2px;")
            bl.addWidget(empty)
        for role in roles:
            color_value = role.get("color", 0) or 0
            color = f"#{int(color_value) & 0xFFFFFF:06x}" if color_value else theme.TXT_MUTED
            flags = []
            if role.get("hoist"): flags.append(_kr("Separate", "별도 표시"))
            if role.get("mentionable"): flags.append(_kr("Mentionable", "멘션 가능"))
            if role.get("managed"): flags.append(_kr("Integration managed", "연동 관리"))
            if not flags: flags.append(_kr("Standard role", "일반 역할"))
            row = self._catalog_row("●", role.get("name") or "Role", " · ".join(flags), color)
            rid = str(role.get("id") or "")
            is_everyone = rid == str(self._guild.get("id") or "")
            locked = bool(role.get("managed")) or is_everyone
            try: role_position = int(role.get("position", 0) or 0)
            except (TypeError, ValueError): role_position = 0
            up_btn = self._action_button("↑", lambda rid=rid, pos=role_position: self._emit_action({"action": "role_position", "id": rid, "position": pos + 1}))
            down_btn = self._action_button("↓", lambda rid=rid, pos=role_position: self._emit_action({"action": "role_position", "id": rid, "position": max(1, pos - 1)}))
            up_btn.setFixedWidth(30); down_btn.setFixedWidth(30)
            up_btn.setEnabled(self._can_manage_roles and not locked)
            down_btn.setEnabled(self._can_manage_roles and not locked and role_position > 1)
            edit_btn = self._action_button(_kr("Edit", "편집"), lambda r=role: self._open_role_editor(r))
            edit_btn.setEnabled(self._can_manage_roles and not locked)
            del_btn = self._action_button(_kr("Delete", "삭제"), lambda r=role: self._delete_role(r), destructive=True)
            del_btn.setEnabled(self._can_manage_roles and not locked)
            row.layout().addWidget(up_btn)
            row.layout().addWidget(down_btn)
            row.layout().addWidget(edit_btn)
            row.layout().addWidget(del_btn)
            bl.addWidget(row)
        bl.addStretch()
        return scroll

    def _open_channel_editor(self, channel=None):
        dlg = _ChannelEditorDialog(self._channels, channel=channel, parent=self)
        if dlg.exec() == QDialog.Accepted:
            body = dlg.payload()
            if channel:
                self._emit_action({"action": "channel_edit", "id": str(channel.get("id") or ""), "body": body})
            else:
                self._emit_action({"action": "channel_create", "body": body})

    def _open_channel_permissions(self, channel):
        if not self._can_manage_roles:
            QMessageBox.information(self, _kr("Permission required", "권한 필요"), _kr("Manage Roles is required to edit channel permission overrides.", "채널 권한 덮어쓰기를 수정하려면 역할 관리 권한이 필요합니다."))
            return
        dialog = _ChannelPermissionsDialog(channel, self._roles, str(self._guild.get("id") or ""), self)
        if dialog.exec() == QDialog.Accepted:
            try:
                data = dialog.payload()
            except ValueError as exc:
                QMessageBox.information(self, _kr("Invalid target", "대상 오류"), str(exc)); return
            if data["allow"] == 0 and data["deny"] == 0:
                if data.get("has_overwrite"):
                    self._emit_action({"action": "channel_overwrite_delete", "channel_id": data["channel_id"], "overwrite_id": data["overwrite_id"]})
            else:
                self._emit_action({"action": "channel_overwrite_set", **data})

    def _delete_channel(self, channel):
        cid = str(channel.get("id") or "")
        name = channel.get("name") or "channel"
        if not cid:
            return
        answer = QMessageBox.question(
            self, _kr("Delete channel", "채널 삭제"),
            _kr(f"Delete #{name}? This cannot be undone.", f"#{name} 채널을 삭제할까요? 되돌릴 수 없습니다."),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if answer == QMessageBox.Yes:
            self._emit_action({"action": "channel_delete", "id": cid})

    def _build_channels(self):
        scroll, bl = self._page_scroll()
        top = QHBoxLayout()
        intro = QLabel(_kr("Create, edit and remove server channels. Discord permissions and channel type rules still apply.", "서버 채널을 만들고 편집하거나 삭제합니다. Discord 권한 및 채널 유형 규칙이 적용됩니다."))
        intro.setWordWrap(True); intro.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;font-size:8.5pt;")
        top.addWidget(intro, 1)
        add_btn = self._action_button(_kr("+ Create channel", "+ 채널 만들기"), lambda: self._open_channel_editor())
        add_btn.setEnabled(self._can_manage_channels)
        top.addWidget(add_btn)
        bl.addLayout(top)
        if not self._can_manage_channels:
            note = QLabel(_kr("Requires Manage Channels.", "채널 관리 권한이 필요합니다."))
            note.setStyleSheet("color:#e7bf78;background:rgba(230,170,70,0.08);border:1px solid rgba(230,170,70,0.18);border-radius:8px;padding:9px;font-size:8pt;")
            bl.addWidget(note)
        labels = {0: "#", 2: "◖", 4: "▾", 5: "▤", 13: "◖", 15: "▦", 16: "▧"}
        names = {0: "Text", 2: "Voice", 4: "Category", 5: "Announcement", 13: "Stage", 15: "Forum", 16: "Media"}
        def _channel_sort(channel):
            try: position = int(channel.get("position", 0) or 0)
            except (TypeError, ValueError): position = 0
            return position, str(channel.get("name") or "").lower()
        rows = sorted(self._channels, key=_channel_sort)
        categories = {str(c.get("id")): c for c in rows if int(c.get("type", -1) or -1) == 4}
        if not rows:
            empty = QLabel(_kr("No channel data was returned for this server.", "서버 채널 데이터가 없습니다."))
            empty.setStyleSheet(f"color:{theme.TXT_MUTED};background:transparent;padding:14px 2px;")
            bl.addWidget(empty)
        for channel in rows:
            try: kind = int(channel.get("type", -1))
            except (TypeError, ValueError): kind = -1
            name = channel.get("name") or "channel"
            parent_name = categories.get(str(channel.get("parent_id") or ""), {}).get("name")
            detail = names.get(kind, "Channel")
            if parent_name: detail += f" · {parent_name}"
            if channel.get("topic"): detail += f" · {str(channel.get('topic'))[:90]}"
            if channel.get("nsfw"): detail += " · NSFW"
            row = self._catalog_row(labels.get(kind, "#"), name, detail, theme.BRAND if kind in (0, 5, 15, 16) else theme.TXT_MUTED)
            edit_btn = self._action_button(_kr("Edit", "편집"), lambda c=channel: self._open_channel_editor(c))
            edit_btn.setEnabled(self._can_manage_channels)
            perm_btn = self._action_button(_kr("Permissions", "권한"), lambda c=channel: self._open_channel_permissions(c))
            perm_btn.setEnabled(self._can_manage_roles)
            delete_btn = self._action_button(_kr("Delete", "삭제"), lambda c=channel: self._delete_channel(c), destructive=True)
            delete_btn.setEnabled(self._can_manage_channels)
            row.layout().addWidget(edit_btn); row.layout().addWidget(perm_btn); row.layout().addWidget(delete_btn)
            bl.addWidget(row)
        bl.addStretch()
        return scroll

    def _pick_expression_file(self, kind):
        if kind == "emoji":
            path, _ = QFileDialog.getOpenFileName(self, _kr("Choose emoji image", "이모지 이미지 선택"), "", "Images (*.png *.jpg *.jpeg *.gif *.webp)")
        else:
            path, _ = QFileDialog.getOpenFileName(self, _kr("Choose sticker file", "스티커 파일 선택"), "", "Sticker files (*.png *.apng *.json)")
        if not path:
            return
        try:
            with open(path, "rb") as f: raw = f.read()
        except OSError as exc:
            QMessageBox.warning(self, _kr("File error", "파일 오류"), str(exc)); return
        if not raw:
            return
        name_default = re.sub(r"[^A-Za-z0-9_]", "_", os.path.splitext(os.path.basename(path))[0])[:32] or ("emoji" if kind == "emoji" else "sticker")
        name, ok = QInputDialog.getText(self, _kr("Expression name", "표현 이름"), _kr("Name", "이름"), text=name_default)
        if not ok or not name.strip():
            return
        name = name.strip()
        if kind == "emoji":
            if len(raw) > 256 * 1024:
                QMessageBox.warning(self, _kr("File too large", "파일이 너무 큽니다"), _kr("Emoji files must be 256 KiB or smaller.", "이모지 파일은 256KiB 이하여야 합니다.")); return
            ext = os.path.splitext(path)[1].lower()
            mime = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp"}.get(ext, "image/png")
            data = f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"
            self._emit_action({"action": "emoji_create", "name": name, "image": data})
        else:
            ext = os.path.splitext(path)[1].lower().lstrip(".")
            if len(raw) > 512 * 1024:
                QMessageBox.warning(self, _kr("File too large", "파일이 너무 큽니다"), _kr("Sticker files must be 512 KiB or smaller.", "스티커 파일은 512KiB 이하여야 합니다.")); return
            description, ok = QInputDialog.getText(self, _kr("Sticker description", "스티커 설명"), _kr("Description", "설명"))
            if not ok: return
            tag, ok = QInputDialog.getText(self, _kr("Sticker tag", "스티커 태그"), _kr("Emoji tag", "이모지 태그"), text="🙂")
            if not ok or not tag.strip(): return
            self._emit_action({"action": "sticker_create", "name": name, "description": description, "tags": tag.strip(), "file_bytes": raw, "file_ext": ext})

    def _delete_expression(self, kind, item):
        iid = str(item.get("id") or "")
        if not iid: return
        name = item.get("name") or kind
        answer = QMessageBox.question(
            self, _kr("Delete expression", "표현 삭제"),
            _kr(f"Delete '{name}'?", f"'{name}'을(를) 삭제할까요?"),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if answer == QMessageBox.Yes:
            self._emit_action({"action": f"{kind}_delete", "id": iid})

    def _build_emojis(self):
        scroll, bl = self._page_scroll()
        top = QHBoxLayout(); intro = QLabel(_kr("Upload and manage custom server emoji.", "서버 커스텀 이모지를 업로드하고 관리합니다."))
        intro.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;font-size:8.5pt;"); top.addWidget(intro, 1)
        add = self._action_button(_kr("+ Upload emoji", "+ 이모지 업로드"), lambda: self._pick_expression_file("emoji")); add.setEnabled(self._can_manage_expressions); top.addWidget(add); bl.addLayout(top)
        if not self._can_manage_expressions:
            note = QLabel(_kr("Requires Create Guild Expressions or Manage Guild Expressions.", "서버 표현 만들기 또는 관리 권한이 필요합니다."))
            note.setStyleSheet("color:#e7bf78;background:rgba(230,170,70,0.08);border:1px solid rgba(230,170,70,0.18);border-radius:8px;padding:9px;font-size:8pt;"); bl.addWidget(note)
        for item in self._emojis:
            animated = " · GIF" if item.get("animated") else ""
            row = self._catalog_row(":", item.get("name") or "emoji", f"{item.get('id', '')}{animated}", theme.BRAND)
            delete = self._action_button(_kr("Delete", "삭제"), lambda e=item: self._delete_expression("emoji", e), destructive=True)
            creator = item.get("user") if isinstance(item.get("user"), dict) else {}
            own_item = str(creator.get("id") or "") == self._bot_user_id and bool(self._bot_user_id)
            delete.setEnabled((self._can_manage_all_expressions or own_item) and not item.get("managed")); row.layout().addWidget(delete); bl.addWidget(row)
        if not self._emojis:
            empty = QLabel(_kr("No custom emoji were returned.", "커스텀 이모지가 없습니다.")); empty.setStyleSheet(f"color:{theme.TXT_MUTED};background:transparent;padding:14px 2px;"); bl.addWidget(empty)
        bl.addStretch(); return scroll

    def _build_stickers(self):
        scroll, bl = self._page_scroll()
        top = QHBoxLayout(); intro = QLabel(_kr("Upload and manage custom server stickers.", "서버 커스텀 스티커를 업로드하고 관리합니다."))
        intro.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;font-size:8.5pt;"); top.addWidget(intro, 1)
        add = self._action_button(_kr("+ Upload sticker", "+ 스티커 업로드"), lambda: self._pick_expression_file("sticker")); add.setEnabled(self._can_manage_expressions); top.addWidget(add); bl.addLayout(top)
        if not self._can_manage_expressions:
            note = QLabel(_kr("Requires Create Guild Expressions or Manage Guild Expressions.", "서버 표현 만들기 또는 관리 권한이 필요합니다."))
            note.setStyleSheet("color:#e7bf78;background:rgba(230,170,70,0.08);border:1px solid rgba(230,170,70,0.18);border-radius:8px;padding:9px;font-size:8pt;"); bl.addWidget(note)
        for item in self._stickers:
            detail = item.get("description") or item.get("tags") or str(item.get("id") or "")
            row = self._catalog_row("▧", item.get("name") or "sticker", detail, theme.BRAND)
            delete = self._action_button(_kr("Delete", "삭제"), lambda x=item: self._delete_expression("sticker", x), destructive=True)
            creator = item.get("user") if isinstance(item.get("user"), dict) else {}
            own_item = str(creator.get("id") or "") == self._bot_user_id and bool(self._bot_user_id)
            delete.setEnabled(self._can_manage_all_expressions or own_item); row.layout().addWidget(delete); bl.addWidget(row)
        if not self._stickers:
            empty = QLabel(_kr("No custom stickers were returned.", "커스텀 스티커가 없습니다.")); empty.setStyleSheet(f"color:{theme.TXT_MUTED};background:transparent;padding:14px 2px;"); bl.addWidget(empty)
        bl.addStretch(); return scroll

    def _build_bans(self):
        scroll, bl = self._page_scroll()
        bl.addWidget(QLabel(_kr("Banned members", "차단된 멤버")))
        if not self._can_view_bans:
            note = QLabel(_kr("Requires Ban Members or View Audit Log.", "멤버 차단 또는 감사 로그 보기 권한이 필요합니다."))
            note.setStyleSheet("color:#e7bf78;background:rgba(230,170,70,0.08);border:1px solid rgba(230,170,70,0.18);border-radius:8px;padding:9px;font-size:8pt;"); bl.addWidget(note)
        for ban in self._bans:
            user = ban.get("user") if isinstance(ban.get("user"), dict) else {}
            uid = str(user.get("id") or "")
            name = user.get("global_name") or user.get("username") or uid or "Unknown user"
            detail = f"{uid} · {ban.get('reason') or _kr('No reason provided', '사유 없음')}"
            row = self._catalog_row("⊘", name, detail, "#e47787")
            unban = self._action_button(_kr("Unban", "차단 해제"), lambda u=uid: self._emit_action({"action": "ban_unban", "id": u}), destructive=False)
            unban.setEnabled(self._can_unban and bool(uid)); row.layout().addWidget(unban); bl.addWidget(row)
        if not self._bans:
            empty = QLabel(_kr("No ban records loaded.", "불러온 차단 기록이 없습니다.")); empty.setStyleSheet(f"color:{theme.TXT_MUTED};background:transparent;padding:14px 2px;"); bl.addWidget(empty)
        bl.addStretch(); return scroll

    def update_catalogs(self, channels=None, roles=None, emojis=None, stickers=None, bans=None,
                        invites=None, webhooks=None, audit_logs=None, automod_rules=None,
                        welcome_screen=None, widget_settings=None, scheduled_events=None,
                        integrations=None, onboarding=None, active_threads=None, vanity_url=None,
                        soundboard_sounds=None, incident_actions=None, member_verification=None):
        if channels is not None: self._channels = [x for x in channels if isinstance(x, dict)]
        if roles is not None: self._roles = [x for x in roles if isinstance(x, dict)]
        if emojis is not None: self._emojis = [x for x in emojis if isinstance(x, dict)]
        if stickers is not None: self._stickers = [x for x in stickers if isinstance(x, dict)]
        if bans is not None: self._bans = [x for x in bans if isinstance(x, dict)]
        if invites is not None: self._invites = [x for x in invites if isinstance(x, dict)]
        if webhooks is not None: self._webhooks = [x for x in webhooks if isinstance(x, dict)]
        if audit_logs is not None: self._audit_logs = audit_logs if isinstance(audit_logs, dict) else {}
        if automod_rules is not None: self._automod_rules = [x for x in automod_rules if isinstance(x, dict)]
        if welcome_screen is not None: self._welcome_screen = welcome_screen if isinstance(welcome_screen, dict) else {}
        if widget_settings is not None: self._widget_settings = widget_settings if isinstance(widget_settings, dict) else {}
        if scheduled_events is not None: self._scheduled_events = [x for x in scheduled_events if isinstance(x, dict)]
        if integrations is not None: self._integrations = [x for x in integrations if isinstance(x, dict)]
        if onboarding is not None: self._onboarding = onboarding if isinstance(onboarding, dict) else {}
        if active_threads is not None: self._active_threads = active_threads if isinstance(active_threads, dict) else {}
        if vanity_url is not None: self._vanity_url = vanity_url if isinstance(vanity_url, dict) else {}
        if soundboard_sounds is not None:
            raw = soundboard_sounds if isinstance(soundboard_sounds, dict) else {}
            self._soundboard_sounds = raw.get("items", []) if isinstance(raw.get("items"), list) else (soundboard_sounds if isinstance(soundboard_sounds, list) else [])
        if incident_actions is not None: self._incident_actions = incident_actions if isinstance(incident_actions, dict) else {}
        if member_verification is not None: self._member_verification = member_verification if isinstance(member_verification, dict) else {}
        current = self._stack.currentIndex()
        builders = {
            1: self._build_roles, 2: self._build_channels,
            3: self._build_emojis, 4: self._build_stickers, 5: self._build_bans,
            6: self._build_moderation, 7: self._build_invites, 8: self._build_webhooks,
            9: self._build_automod, 10: self._build_audit_log,
            11: self._build_welcome_screen, 12: self._build_widget_settings,
            16: self._build_scheduled_events, 17: self._build_integrations,
            18: self._build_onboarding, 19: self._build_active_threads,
            20: self._build_soundboard, 21: self._build_incident_actions,
            22: self._build_member_verification,
        }
        for index, builder in builders.items():
            old = self._stack.widget(index)
            if old is None:
                continue
            new_widget = builder()
            self._stack.removeWidget(old)
            self._stack.insertWidget(index, new_widget)
            old.deleteLater()
        self._stack.setCurrentIndex(min(current, self._stack.count() - 1))

    def _build_moderation(self):
        scroll, bl = self._page_scroll()
        intro = QLabel(_kr("Moderate members using the bot's granted permissions. Discord role hierarchy still applies.", "봇에 부여된 권한으로 멤버를 관리합니다. Discord 역할 계층 제한은 그대로 적용됩니다."))
        intro.setWordWrap(True); intro.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;font-size:8.5pt;")
        bl.addWidget(intro)
        bl.addWidget(_section_label(_kr("TARGET MEMBER ID", "대상 멤버 ID")))
        self._moderation_user_id = QLineEdit(); self._moderation_user_id.setPlaceholderText("UserIdHere"); self._style_input(self._moderation_user_id)
        bl.addWidget(self._moderation_user_id)
        bl.addWidget(_section_label(_kr("SERVER NICKNAME", "서버 별명")))
        nick_row = QHBoxLayout()
        self._moderation_nickname = QLineEdit(); self._moderation_nickname.setPlaceholderText(_kr("Leave blank to clear nickname", "비우면 별명이 제거됩니다")); self._style_input(self._moderation_nickname)
        nick_row.addWidget(self._moderation_nickname, 1)
        nick_btn = self._action_button(_kr("Update nickname", "별명 변경"), lambda: self._moderation_action("member_nickname"))
        nick_btn.setEnabled(bool(self._permissions & ((1 << 27) | (1 << 3))))
        nick_row.addWidget(nick_btn); bl.addLayout(nick_row)
        bl.addWidget(_section_label(_kr("AUDIT REASON", "감사 로그 사유")))
        self._moderation_reason = QLineEdit(); self._moderation_reason.setPlaceholderText(_kr("Optional reason", "선택 사항")); self._style_input(self._moderation_reason)
        bl.addWidget(self._moderation_reason)
        actions = QHBoxLayout()
        kick = self._action_button(_kr("Kick member", "멤버 추방"), lambda: self._moderation_action("member_kick"), destructive=True)
        ban = self._action_button(_kr("Ban member", "멤버 차단"), lambda: self._moderation_action("member_ban"), destructive=True)
        kick.setEnabled(self._can_kick); ban.setEnabled(self._can_ban)
        actions.addWidget(kick); actions.addWidget(ban); actions.addStretch(); bl.addLayout(actions)
        timeout_row = QHBoxLayout()
        timeout_row.addWidget(QLabel(_kr("Timeout duration", "타임아웃 시간")))
        self._timeout_minutes = QSpinBox(); self._timeout_minutes.setRange(1, 40320); self._timeout_minutes.setValue(10); self._timeout_minutes.setSuffix(_kr(" minutes", "분")); self._style_input(self._timeout_minutes)
        timeout_row.addWidget(self._timeout_minutes)
        timeout_btn = self._action_button(_kr("Apply timeout", "타임아웃 적용"), lambda: self._moderation_action("member_timeout"))
        timeout_btn.setEnabled(self._can_timeout); timeout_row.addWidget(timeout_btn); bl.addLayout(timeout_row)

        bl.addWidget(_section_label(_kr("MEMBER ROLE ASSIGNMENT", "멤버 역할 지정")))
        role_row = QHBoxLayout()
        self._member_role_combo = QComboBox()
        def _role_position(role):
            try: return int(role.get("position", 0) or 0)
            except (TypeError, ValueError): return 0
        for role in sorted(self._roles, key=_role_position, reverse=True):
            rid = str(role.get("id") or "")
            if rid and rid != str(self._guild.get("id") or ""):
                self._member_role_combo.addItem(role.get("name") or rid, rid)
        self._style_input(self._member_role_combo); self._member_role_combo.setMinimumHeight(36)
        role_row.addWidget(self._member_role_combo, 1)
        add_role = self._action_button(_kr("Add role", "역할 추가"), lambda: self._moderation_action("member_role_add"))
        remove_role = self._action_button(_kr("Remove role", "역할 제거"), lambda: self._moderation_action("member_role_remove"), destructive=True)
        add_role.setEnabled(self._can_manage_roles); remove_role.setEnabled(self._can_manage_roles)
        role_row.addWidget(add_role); role_row.addWidget(remove_role); bl.addLayout(role_row)
        note = QLabel(_kr("Use the numeric Discord user ID. The bot cannot moderate the server owner or members whose highest role is equal to or above the bot's highest role.", "숫자 Discord 사용자 ID를 입력하세요. 서버 소유자 또는 봇보다 높거나 같은 최고 역할을 가진 멤버는 관리할 수 없습니다."))
        note.setWordWrap(True); note.setStyleSheet("color:#e7bf78;background:rgba(230,170,70,0.08);border:1px solid rgba(230,170,70,0.18);border-radius:8px;padding:9px;font-size:8pt;")
        bl.addWidget(note); bl.addStretch()
        return scroll

    def _moderation_action(self, action):
        user_id = self._moderation_user_id.text().strip()
        if not user_id or user_id == "UserIdHere":
            QMessageBox.information(self, _kr("Member ID required", "멤버 ID 필요"), _kr("Enter a numeric Discord user ID.", "숫자로 된 Discord 사용자 ID를 입력하세요."))
            return
        reason = self._moderation_reason.text().strip()
        labels = {"member_kick": _kr("kick", "추방"), "member_ban": _kr("ban", "차단"), "member_timeout": _kr("timeout", "타임아웃")}
        if action in ("member_kick", "member_ban"):
            label = labels[action]
            answer = QMessageBox.question(self, _kr("Confirm moderation", "멤버 조치 확인"),
                _kr(f"Are you sure you want to {label} user {user_id}?", f"사용자 {user_id}에게 {label} 조치를 적용할까요?"),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if answer != QMessageBox.Yes: return
        payload = {"action": action, "id": user_id, "reason": reason}
        if action == "member_timeout": payload["minutes"] = int(self._timeout_minutes.value())
        if action == "member_nickname":
            payload["nickname"] = self._moderation_nickname.text().strip()
        if action in ("member_role_add", "member_role_remove"):
            role_id = self._member_role_combo.currentData()
            if not role_id:
                return
            payload["role_id"] = str(role_id)
        self._emit_action(payload)

    def _build_invites(self):
        scroll, bl = self._page_scroll()
        intro = QLabel(_kr("Create shareable invite links and inspect active server invites.", "공유 가능한 초대 링크를 만들고 서버의 활성 초대를 확인합니다."))
        intro.setWordWrap(True); intro.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;font-size:8.5pt;"); bl.addWidget(intro)
        bl.addWidget(_section_label(_kr("CREATE INVITE", "초대 링크 만들기")))
        self._invite_channel = self._channel_combo({0, 2, 5, 13, 15, 16}, None)
        bl.addWidget(self._invite_channel)
        options = QHBoxLayout()
        self._invite_age = QComboBox()
        for value, label in [(0, _kr("Never expires", "만료 안 함")), (1800, "30 minutes"), (3600, "1 hour"), (21600, "6 hours"), (43200, "12 hours"), (86400, "1 day"), (604800, "7 days")]: self._invite_age.addItem(label, value)
        self._style_input(self._invite_age); options.addWidget(self._invite_age)
        self._invite_uses = QComboBox()
        for value in (0, 1, 5, 10, 25, 50, 100): self._invite_uses.addItem(_kr("Unlimited uses", "사용 횟수 무제한") if value == 0 else f"{value} uses", value)
        self._style_input(self._invite_uses); options.addWidget(self._invite_uses)
        bl.addLayout(options)
        self._invite_temporary = QCheckBox(_kr("Grant temporary membership", "임시 멤버십 부여"))
        self._invite_temporary.setStyleSheet(f"color:{theme.TXT_NORMAL};background:transparent;padding:4px;")
        bl.addWidget(self._invite_temporary)
        create = self._action_button(_kr("Generate invite", "초대 링크 생성"), self._create_invite)
        create.setEnabled(self._can_create_invites); bl.addWidget(create)
        vanity_code = str((self._vanity_url or {}).get("code") or "")
        vanity_uses = (self._vanity_url or {}).get("uses")
        if vanity_code:
            vanity = self._catalog_row("✦", "Vanity URL", f"discord.gg/{vanity_code} · {vanity_uses or 0} uses", theme.BRAND)
            copy_vanity = self._action_button(_kr("Copy", "복사"), lambda code=vanity_code: QApplication.clipboard().setText(f"https://discord.gg/{code}"))
            vanity.layout().addWidget(copy_vanity); bl.addWidget(vanity)
        bl.addWidget(_section_label(_kr("ACTIVE INVITES", "활성 초대")))
        if not self._can_view_invites:
            note = QLabel(_kr("Viewing guild invites requires Manage Server or View Audit Log. Creating invites requires Create Instant Invite in the selected channel.", "초대 목록 조회에는 서버 관리 또는 감사 로그 보기 권한이 필요합니다. 초대 생성에는 선택한 채널의 초대 만들기 권한이 필요합니다."))
            note.setWordWrap(True); note.setStyleSheet("color:#e7bf78;background:rgba(230,170,70,0.08);border:1px solid rgba(230,170,70,0.18);border-radius:8px;padding:9px;font-size:8pt;"); bl.addWidget(note)
        channel_names = {str(c.get("id")): c.get("name") or "channel" for c in self._channels}
        for invite in self._invites:
            code = str(invite.get("code") or "")
            channel = invite.get("channel") if isinstance(invite.get("channel"), dict) else {}
            cid = str(channel.get("id") or invite.get("channel_id") or "")
            uses = invite.get("uses", 0); maximum = invite.get("max_uses", 0)
            detail = f"#{channel_names.get(cid, channel.get('name') or cid or 'unknown')} · {uses}/{maximum or '∞'} · {code}"
            row = self._catalog_row("↗", code or "Invite", detail, theme.BRAND)
            copy_btn = self._action_button(_kr("Copy", "복사"), lambda c=code: QApplication.clipboard().setText(f"https://discord.gg/{c}"))
            copy_btn.setEnabled(bool(code)); row.layout().addWidget(copy_btn)
            delete_btn = self._action_button(_kr("Revoke", "폐기"), lambda c=code: self._emit_action({"action": "invite_delete", "code": c}), destructive=True)
            delete_btn.setEnabled(self._can_delete_invites and bool(code)); row.layout().addWidget(delete_btn)
            bl.addWidget(row)
        if not self._invites:
            empty = QLabel(_kr("No invite records loaded. Some invites may be hidden without sufficient permissions.", "초대 기록이 없거나 조회 권한이 부족합니다.")); empty.setStyleSheet(f"color:{theme.TXT_MUTED};background:transparent;padding:10px 2px;"); bl.addWidget(empty)
        bl.addStretch(); return scroll

    def _create_invite(self):
        channel_id = self._invite_channel.currentData()
        if not channel_id:
            QMessageBox.information(self, _kr("Choose a channel", "채널 선택"), _kr("Select a channel for this invite.", "초대 링크를 생성할 채널을 선택하세요.")); return
        body = {"max_age": int(self._invite_age.currentData() or 0), "max_uses": int(self._invite_uses.currentData() or 0), "temporary": self._invite_temporary.isChecked(), "unique": True}
        self._emit_action({"action": "invite_create", "channel_id": str(channel_id), "body": body})

    def _build_webhooks(self):
        scroll, bl = self._page_scroll()
        intro = QLabel(_kr("Manage integrations that post messages to selected channels. Webhook tokens are never displayed in this panel.", "선택한 채널에 메시지를 게시하는 연동을 관리합니다. 웹후크 토큰은 이 화면에 표시하지 않습니다."))
        intro.setWordWrap(True); intro.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;font-size:8.5pt;"); bl.addWidget(intro)
        create_row = QHBoxLayout()
        self._webhook_channel = self._channel_combo({0, 5, 15, 16}, None)
        self._webhook_name = QLineEdit("11tool webhook"); self._style_input(self._webhook_name)
        create_row.addWidget(self._webhook_channel, 1); create_row.addWidget(self._webhook_name, 1)
        bl.addLayout(create_row)
        create = self._action_button(_kr("Create webhook", "웹후크 생성"), self._create_webhook)
        create.setEnabled(self._can_manage_webhooks); bl.addWidget(create)
        if not self._can_manage_webhooks:
            note = QLabel(_kr("Requires Manage Webhooks.", "웹후크 관리 권한이 필요합니다.")); note.setStyleSheet("color:#e7bf78;background:rgba(230,170,70,0.08);border:1px solid rgba(230,170,70,0.18);border-radius:8px;padding:9px;font-size:8pt;"); bl.addWidget(note)
        channel_names = {str(c.get("id")): c.get("name") or "channel" for c in self._channels}
        for webhook in self._webhooks:
            wid = str(webhook.get("id") or "")
            name = webhook.get("name") or "Webhook"
            cid = str(webhook.get("channel_id") or "")
            row = self._catalog_row("⌁", name, f"#{channel_names.get(cid, cid or 'unknown channel')} · {webhook.get('type', 'webhook')} · {wid}", theme.BRAND)
            edit = self._action_button(_kr("Rename", "이름 변경"), lambda w=webhook: self._rename_webhook(w))
            edit.setEnabled(self._can_manage_webhooks); row.layout().addWidget(edit)
            delete = self._action_button(_kr("Delete", "삭제"), lambda i=wid: self._emit_action({"action": "webhook_delete", "id": i}), destructive=True)
            delete.setEnabled(self._can_manage_webhooks and bool(wid)); row.layout().addWidget(delete)
            bl.addWidget(row)
        if not self._webhooks:
            empty = QLabel(_kr("No webhooks were returned for this server.", "서버 웹후크가 없습니다.")); empty.setStyleSheet(f"color:{theme.TXT_MUTED};background:transparent;padding:10px 2px;"); bl.addWidget(empty)
        bl.addStretch(); return scroll

    def _create_webhook(self):
        channel_id = self._webhook_channel.currentData()
        name = self._webhook_name.text().strip() or "11tool webhook"
        if channel_id:
            self._emit_action({"action": "webhook_create", "channel_id": str(channel_id), "name": name})

    def _rename_webhook(self, webhook):
        name, ok = QInputDialog.getText(self, _kr("Rename webhook", "웹후크 이름 변경"), _kr("New webhook name", "새 웹후크 이름"), text=str(webhook.get("name") or "Webhook"))
        if ok and name.strip():
            self._emit_action({"action": "webhook_edit", "id": str(webhook.get("id") or ""), "body": {"name": name.strip()}})

    def _build_automod(self):
        scroll, bl = self._page_scroll()
        intro = QLabel(_kr("Manage AutoMod rules. This quick creator builds a message-send keyword filter that blocks matching messages.", "자동 관리 규칙을 관리합니다. 빠른 생성 기능은 키워드가 포함된 메시지를 차단하는 규칙을 만듭니다."))
        intro.setWordWrap(True); intro.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;font-size:8.5pt;"); bl.addWidget(intro)
        create = self._action_button(_kr("+ Create keyword rule", "+ 키워드 규칙 만들기"), self._create_automod_rule)
        create.setEnabled(self._can_manage_guild); bl.addWidget(create)
        if not self._can_manage_guild:
            note = QLabel(_kr("Managing AutoMod rules requires Manage Server.", "자동 관리 규칙에는 서버 관리 권한이 필요합니다.")); note.setStyleSheet("color:#e7bf78;background:rgba(230,170,70,0.08);border:1px solid rgba(230,170,70,0.18);border-radius:8px;padding:9px;font-size:8pt;"); bl.addWidget(note)
        for rule in self._automod_rules:
            rid = str(rule.get("id") or "")
            enabled = bool(rule.get("enabled"))
            trigger = rule.get("trigger_metadata") if isinstance(rule.get("trigger_metadata"), dict) else {}
            keywords = trigger.get("keyword_filter") or []
            detail = f"Trigger {rule.get('trigger_type', '?')} · " + (", ".join(str(x) for x in keywords[:4]) or _kr("No keyword preview", "키워드 미리보기 없음"))
            row = self._catalog_row("◎", rule.get("name") or "AutoMod rule", detail, "#79c7a3" if enabled else theme.TXT_MUTED)
            toggle = self._action_button(_kr("Disable" if enabled else "Enable", "끄기" if enabled else "켜기"), lambda r=rid, v=enabled: self._emit_action({"action": "automod_edit", "id": r, "body": {"enabled": not v}}))
            toggle.setEnabled(self._can_manage_guild and bool(rid)); row.layout().addWidget(toggle)
            delete = self._action_button(_kr("Delete", "삭제"), lambda r=rid: self._emit_action({"action": "automod_delete", "id": r}), destructive=True)
            delete.setEnabled(self._can_manage_guild and bool(rid)); row.layout().addWidget(delete)
            bl.addWidget(row)
        if not self._automod_rules:
            empty = QLabel(_kr("No AutoMod rules loaded. This feature is available on supported server configurations.", "불러온 자동 관리 규칙이 없습니다. 지원되는 서버 구성에서 사용할 수 있습니다.")); empty.setStyleSheet(f"color:{theme.TXT_MUTED};background:transparent;padding:10px 2px;"); bl.addWidget(empty)
        bl.addStretch(); return scroll

    def _create_automod_rule(self):
        text, ok = QInputDialog.getText(self, _kr("New keyword rule", "새 키워드 규칙"), _kr("Keywords separated by commas", "쉼표로 구분한 키워드"))
        if not ok: return
        keywords = [x.strip() for x in text.split(",") if x.strip()]
        if not keywords:
            QMessageBox.information(self, _kr("Keywords required", "키워드 필요"), _kr("Enter at least one keyword.", "키워드를 하나 이상 입력하세요.")); return
        if len(keywords) > 100:
            QMessageBox.information(self, _kr("Too many keywords", "키워드가 너무 많음"), _kr("Keep the rule to 100 keywords or fewer.", "키워드는 100개 이하로 입력하세요.")); return
        body = {"name": "11tool keyword filter", "event_type": 1, "trigger_type": 1,
                "trigger_metadata": {"keyword_filter": keywords},
                "actions": [{"type": 1, "metadata": {"custom_message": "This message was blocked by the server AutoMod rule."}}],
                "enabled": True}
        self._emit_action({"action": "automod_create", "body": body})

    def _build_audit_log(self):
        scroll, bl = self._page_scroll()
        intro = QLabel(_kr("Recent server moderation and configuration events. Requires View Audit Log.", "최근 서버 조정 및 설정 변경 기록입니다. 감사 로그 보기 권한이 필요합니다."))
        intro.setWordWrap(True); intro.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;font-size:8.5pt;"); bl.addWidget(intro)
        if not self._can_view_audit:
            note = QLabel(_kr("The bot does not have View Audit Log.", "봇에 감사 로그 보기 권한이 없습니다.")); note.setStyleSheet("color:#e7bf78;background:rgba(230,170,70,0.08);border:1px solid rgba(230,170,70,0.18);border-radius:8px;padding:9px;font-size:8pt;"); bl.addWidget(note)
        users = {str(x.get("id")): x for x in (self._audit_logs.get("users") or []) if isinstance(x, dict)}
        entries = self._audit_logs.get("audit_log_entries") or []
        for entry in entries:
            if not isinstance(entry, dict): continue
            executor = users.get(str(entry.get("user_id") or ""), {})
            executor_name = executor.get("global_name") or executor.get("username") or str(entry.get("user_id") or "Unknown")
            action_type = entry.get("action_type", "?")
            target = str(entry.get("target_id") or "—")
            reason = entry.get("reason") or _kr("No audit reason", "사유 없음")
            row = self._catalog_row("◷", f"{executor_name} · action {action_type}", f"Target {target} · {reason}", theme.TXT_MUTED)
            bl.addWidget(row)
        if not entries:
            empty = QLabel(_kr("No audit entries loaded.", "감사 로그가 없거나 조회 권한이 없습니다.")); empty.setStyleSheet(f"color:{theme.TXT_MUTED};background:transparent;padding:10px 2px;"); bl.addWidget(empty)
        bl.addStretch(); return scroll

    def _build_welcome_screen(self):
        scroll, bl = self._page_scroll()
        data = self._welcome_screen or {}
        self._welcome_enabled = QCheckBox(_kr("Enable Discord Welcome Screen", "Discord 환영 화면 사용")); self._welcome_enabled.setChecked(bool(data.get("enabled")))
        self._welcome_enabled.setStyleSheet(f"color:{theme.TXT_NORMAL};background:transparent;padding:5px;"); bl.addWidget(self._welcome_enabled)
        bl.addWidget(_section_label(_kr("WELCOME DESCRIPTION", "환영 화면 설명")))
        self._welcome_description = QTextEdit(); self._welcome_description.setPlainText(data.get("description") or ""); self._welcome_description.setFixedHeight(92); self._style_input(self._welcome_description); bl.addWidget(self._welcome_description)
        bl.addWidget(_section_label(_kr("WELCOME CHANNELS", "환영 채널")))
        current = {str(x.get("channel_id")): x for x in (data.get("welcome_channels") or []) if isinstance(x, dict)}
        self._welcome_channel_checks = []
        for channel in self._channels:
            try: kind = int(channel.get("type", -1))
            except (TypeError, ValueError): kind = -1
            if kind not in (0, 5): continue
            cid = str(channel.get("id") or "")
            if not cid: continue
            old = current.get(cid, {})
            check = QCheckBox(f"# {channel.get('name') or cid}"); check.setChecked(cid in current)
            check.setStyleSheet(f"color:{theme.TXT_NORMAL};background:transparent;padding:4px;")
            desc = QLineEdit(old.get("description") or channel.get("name") or ""); self._style_input(desc); desc.setPlaceholderText(_kr("Short channel description", "채널 설명"))
            row = QHBoxLayout(); row.addWidget(check); row.addWidget(desc, 1); bl.addLayout(row)
            self._welcome_channel_checks.append((cid, check, desc, old))
        save = self._action_button(_kr("Save welcome screen", "환영 화면 저장"), self._save_welcome_screen)
        save.setEnabled(self._can_manage_guild); bl.addWidget(save)
        if not self._can_manage_guild:
            self._welcome_enabled.setEnabled(False); self._welcome_description.setEnabled(False)
            for _, c, d, _old in self._welcome_channel_checks: c.setEnabled(False); d.setEnabled(False)
        bl.addStretch(); return scroll

    def _save_welcome_screen(self):
        selected = []
        for cid, check, desc, old in self._welcome_channel_checks:
            if check.isChecked():
                item = {"channel_id": cid, "description": desc.text().strip() or "Welcome!"}
                if old.get("emoji_id"): item["emoji_id"] = old.get("emoji_id")
                elif old.get("emoji_name"): item["emoji_name"] = old.get("emoji_name")
                selected.append(item)
        if len(selected) > 5:
            QMessageBox.information(self, _kr("Too many welcome channels", "환영 채널 초과"), _kr("Discord allows up to five welcome channels.", "환영 채널은 최대 5개까지 지정할 수 있습니다.")); return
        body = {"enabled": self._welcome_enabled.isChecked(), "description": self._welcome_description.toPlainText().strip(), "welcome_channels": selected}
        self._emit_action({"action": "welcome_screen_save", "body": body})

    def _build_widget_settings(self):
        scroll, bl = self._page_scroll()
        data = self._widget_settings or {}
        self._widget_enabled = QCheckBox(_kr("Enable server widget", "서버 위젯 사용")); self._widget_enabled.setChecked(bool(data.get("enabled")))
        self._widget_enabled.setStyleSheet(f"color:{theme.TXT_NORMAL};background:transparent;padding:5px;"); bl.addWidget(self._widget_enabled)
        bl.addWidget(_section_label(_kr("WIDGET INVITE CHANNEL", "위젯 초대 채널")))
        self._widget_channel = self._channel_combo({0, 5}, data.get("channel_id")); bl.addWidget(self._widget_channel)
        save = self._action_button(_kr("Save widget settings", "위젯 설정 저장"), lambda: self._emit_action({"action": "widget_save", "body": {"enabled": self._widget_enabled.isChecked(), "channel_id": self._widget_channel.currentData()}}))
        save.setEnabled(self._can_manage_guild); bl.addWidget(save)
        if not self._can_manage_guild:
            self._widget_enabled.setEnabled(False); self._widget_channel.setEnabled(False)
            note = QLabel(_kr("Requires Manage Server. The widget is available only when enabled for this server.", "서버 관리 권한이 필요합니다. 서버에서 위젯 기능을 사용할 수 있어야 합니다.")); note.setWordWrap(True); note.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;font-size:8pt;"); bl.addWidget(note)
        bl.addStretch(); return scroll

    def _build_scheduled_events(self):
        scroll, bl = self._page_scroll()
        intro = QLabel(_kr("Create and manage scheduled stage, voice, and external events. Channel-level permissions and event ownership still apply.", "스테이지·음성·외부 예약 이벤트를 만들고 관리합니다. 채널 권한과 이벤트 소유권 제한은 그대로 적용됩니다."))
        intro.setWordWrap(True); intro.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;font-size:8.5pt;"); bl.addWidget(intro)
        if self._can_create_events:
            card = QFrame(); card.setStyleSheet("QFrame{background:rgba(5,9,16,0.44);border:1px solid rgba(220,230,255,0.10);border-radius:10px;}")
            form = QVBoxLayout(card); form.setContentsMargins(14, 13, 14, 13); form.setSpacing(8)
            form.addWidget(_section_label(_kr("NEW EVENT", "새 이벤트")))
            self._event_name = QLineEdit(); self._event_name.setMaxLength(100); self._event_name.setPlaceholderText(_kr("Event name", "이벤트 이름")); self._style_input(self._event_name); form.addWidget(self._event_name)
            self._event_description = QLineEdit(); self._event_description.setMaxLength(1000); self._event_description.setPlaceholderText(_kr("Description (optional)", "설명 (선택 사항)")); self._style_input(self._event_description); form.addWidget(self._event_description)
            self._event_type_combo = QComboBox(); self._event_type_combo.addItem(_kr("Voice channel", "음성 채널"), 2); self._event_type_combo.addItem(_kr("Stage channel", "스테이지 채널"), 1); self._event_type_combo.addItem(_kr("External location", "외부 장소"), 3); self._style_input(self._event_type_combo); self._event_type_combo.setMinimumHeight(36); form.addWidget(self._event_type_combo)
            self._event_channel_combo = self._channel_combo({2, 13}, None); form.addWidget(self._event_channel_combo)
            self._event_location = QLineEdit(); self._event_location.setMaxLength(100); self._event_location.setPlaceholderText(_kr("External location", "외부 장소")); self._style_input(self._event_location); self._event_location.setVisible(False); form.addWidget(self._event_location)
            times = QHBoxLayout()
            self._event_start = QDateTimeEdit(QDateTime.currentDateTime().addSecs(3600)); self._event_start.setCalendarPopup(True); self._event_start.setDisplayFormat("yyyy-MM-dd HH:mm"); self._style_input(self._event_start); self._event_start.setMinimumHeight(36)
            self._event_end = QDateTimeEdit(QDateTime.currentDateTime().addSecs(7200)); self._event_end.setCalendarPopup(True); self._event_end.setDisplayFormat("yyyy-MM-dd HH:mm"); self._style_input(self._event_end); self._event_end.setMinimumHeight(36)
            times.addWidget(self._event_start, 1); times.addWidget(self._event_end, 1); form.addLayout(times)
            self._event_type_combo.currentIndexChanged.connect(self._sync_event_type)
            self._sync_event_type()
            create = self._action_button(_kr("Create scheduled event", "예약 이벤트 만들기"), self._create_scheduled_event); create.setEnabled(self._can_create_events); form.addWidget(create)
            bl.addWidget(card)
        elif not self._can_manage_events:
            note = QLabel(_kr("Requires Create Events to create your own events, or Manage Events to manage events created by others.", "이벤트 생성에는 이벤트 만들기 권한, 다른 사용자의 이벤트 관리에는 이벤트 관리 권한이 필요합니다."))
            note.setWordWrap(True); note.setStyleSheet("color:#e7bf78;background:rgba(230,170,70,0.08);border:1px solid rgba(230,170,70,0.18);border-radius:8px;padding:9px;font-size:8pt;"); bl.addWidget(note)
        bl.addWidget(_section_label(_kr("SCHEDULED EVENTS", "예약 이벤트 목록")))
        for event in self._scheduled_events:
            eid = str(event.get("id") or "")
            name = event.get("name") or _kr("Untitled event", "이름 없는 이벤트")
            start = str(event.get("scheduled_start_time") or "")[:16].replace("T", " ")
            end = str(event.get("scheduled_end_time") or "")[:16].replace("T", " ")
            try: event_status = int(event.get("status") or 0)
            except (TypeError, ValueError): event_status = 0
            status_name = {1: "Scheduled", 2: "Active", 3: "Completed", 4: "Canceled"}.get(event_status, "Unknown")
            count = event.get("user_count")
            detail = f"{status_name} · {start}" + (f" → {end}" if end else "") + (f" · {count} interested" if count is not None else "")
            row = self._catalog_row("◷", name, detail, theme.BRAND)
            own = str(event.get("creator_id") or "") == self._bot_user_id
            can_change = self._can_manage_events or (self._can_create_events and own)
            if event_status == 1:
                cancel = self._action_button(_kr("Cancel", "취소"), lambda x=eid: self._emit_action({"action": "scheduled_event_cancel", "id": x}), destructive=True)
                cancel.setEnabled(can_change); row.layout().addWidget(cancel)
            delete = self._action_button(_kr("Delete", "삭제"), lambda x=eid: self._delete_scheduled_event(x), destructive=True)
            delete.setEnabled(can_change); row.layout().addWidget(delete); bl.addWidget(row)
        if not self._scheduled_events:
            empty = QLabel(_kr("No scheduled events returned.", "예약 이벤트가 없거나 조회할 수 없습니다.")); empty.setStyleSheet(f"color:{theme.TXT_MUTED};background:transparent;padding:10px 2px;"); bl.addWidget(empty)
        bl.addStretch(); return scroll

    def _sync_event_type(self):
        if not hasattr(self, "_event_type_combo"):
            return
        external = int(self._event_type_combo.currentData() or 2) == 3
        self._event_channel_combo.setVisible(not external)
        self._event_location.setVisible(external)
        self._event_end.setEnabled(external)

    def _create_scheduled_event(self):
        name = self._event_name.text().strip()
        if not name:
            QMessageBox.information(self, _kr("Event name required", "이벤트 이름 필요"), _kr("Enter an event name.", "이벤트 이름을 입력하세요.")); return
        kind = int(self._event_type_combo.currentData() or 2)
        start = self._event_start.dateTime().toUTC().toString(Qt.DateFormat.ISODate)
        end = self._event_end.dateTime().toUTC().toString(Qt.DateFormat.ISODate)
        start_dt = self._event_start.dateTime().toUTC()
        end_dt = self._event_end.dateTime().toUTC()
        body = {"name": name, "privacy_level": 2, "entity_type": kind, "scheduled_start_time": start}
        description = self._event_description.text().strip()
        if description: body["description"] = description
        if kind == 3:
            location = self._event_location.text().strip()
            if not location:
                QMessageBox.information(self, _kr("Location required", "장소 필요"), _kr("Enter an external event location.", "외부 이벤트 장소를 입력하세요.")); return
            if end_dt <= start_dt:
                QMessageBox.information(self, _kr("Invalid event time", "잘못된 이벤트 시간"), _kr("The end time must be after the start time.", "종료 시간은 시작 시간 이후여야 합니다.")); return
            body["channel_id"] = None; body["entity_metadata"] = {"location": location}; body["scheduled_end_time"] = end
        else:
            channel_id = self._event_channel_combo.currentData()
            if not channel_id:
                QMessageBox.information(self, _kr("Voice channel required", "음성 채널 필요"), _kr("Select a voice or stage channel.", "음성 또는 스테이지 채널을 선택하세요.")); return
            body["channel_id"] = str(channel_id)
        self._emit_action({"action": "scheduled_event_create", "body": body})

    def _delete_scheduled_event(self, event_id):
        answer = QMessageBox.question(self, _kr("Delete event", "이벤트 삭제"), _kr("Delete this scheduled event?", "이 예약 이벤트를 삭제할까요?"), QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer == QMessageBox.Yes:
            self._emit_action({"action": "scheduled_event_delete", "id": str(event_id)})

    def _build_integrations(self):
        scroll, bl = self._page_scroll()
        intro = QLabel(_kr("Connected services and external integrations for this server. Removing an integration can also remove its webhooks or connected bot.", "서버에 연결된 서비스와 외부 연동입니다. 연동을 제거하면 관련 웹후크나 연결된 봇도 제거될 수 있습니다."))
        intro.setWordWrap(True); intro.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;font-size:8.5pt;"); bl.addWidget(intro)
        if not self._can_manage_guild:
            note = QLabel(_kr("Requires Manage Server.", "서버 관리 권한이 필요합니다.")); note.setStyleSheet("color:#e7bf78;background:rgba(230,170,70,0.08);border:1px solid rgba(230,170,70,0.18);border-radius:8px;padding:9px;font-size:8pt;"); bl.addWidget(note)
        for integration in self._integrations:
            iid = str(integration.get("id") or "")
            app = integration.get("application") if isinstance(integration.get("application"), dict) else {}
            account = integration.get("user") if isinstance(integration.get("user"), dict) else {}
            name = app.get("name") or account.get("username") or integration.get("name") or integration.get("type") or "Integration"
            detail = f"{integration.get('type') or 'service'} · {integration.get('sync_state') or 'connected'}"
            row = self._catalog_row("↔", str(name), detail, theme.TXT_MUTED)
            remove = self._action_button(_kr("Disconnect", "연결 해제"), lambda x=iid: self._delete_integration(x), destructive=True)
            remove.setEnabled(self._can_manage_guild and bool(iid)); row.layout().addWidget(remove); bl.addWidget(row)
        if not self._integrations:
            empty = QLabel(_kr("No integrations were returned, or the bot lacks Manage Server.", "연동이 없거나 봇에 서버 관리 권한이 없습니다.")); empty.setStyleSheet(f"color:{theme.TXT_MUTED};background:transparent;padding:12px 2px;"); bl.addWidget(empty)
        bl.addStretch(); return scroll

    def _delete_integration(self, integration_id):
        answer = QMessageBox.question(self, _kr("Disconnect integration", "연동 연결 해제"), _kr("This may remove its managed webhooks or connected bot. Continue?", "관리형 웹후크 또는 연결된 봇도 제거될 수 있습니다. 계속할까요?"), QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer == QMessageBox.Yes:
            self._emit_action({"action": "integration_delete", "id": str(integration_id)})

    def _build_onboarding(self):
        scroll, bl = self._page_scroll()
        data = self._onboarding or {}
        intro = QLabel(_kr("Configure the server's Channels & Roles onboarding flow. Prompts are edited as the exact Discord API structure so advanced options remain available.", "서버의 채널 및 역할 온보딩을 설정합니다. 고급 옵션을 유지할 수 있도록 질문은 Discord API 원본 구조(JSON)로 편집합니다."))
        intro.setWordWrap(True); intro.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;font-size:8.5pt;"); bl.addWidget(intro)
        self._onboarding_enabled = QCheckBox(_kr("Enable onboarding", "온보딩 사용")); self._onboarding_enabled.setChecked(bool(data.get("enabled"))); self._onboarding_enabled.setStyleSheet(f"color:{theme.TXT_NORMAL};background:transparent;padding:5px;"); bl.addWidget(self._onboarding_enabled)
        self._onboarding_mode = QComboBox(); self._onboarding_mode.addItem(_kr("Default — default channels only", "기본 — 기본 채널만 계산"), 0); self._onboarding_mode.addItem(_kr("Advanced — channels and prompts", "고급 — 기본 채널과 질문 계산"), 1)
        idx = self._onboarding_mode.findData(int(data.get("mode", 0) or 0)); self._onboarding_mode.setCurrentIndex(idx if idx >= 0 else 0); self._style_input(self._onboarding_mode); self._onboarding_mode.setMinimumHeight(36); bl.addWidget(self._onboarding_mode)
        bl.addWidget(_section_label(_kr("DEFAULT CHANNELS", "기본 채널")))
        default_ids = {str(x) for x in (data.get("default_channel_ids") or [])}
        self._onboarding_channel_checks = []
        for channel in self._channels:
            try: kind = int(channel.get("type", -1))
            except (TypeError, ValueError): kind = -1
            if kind not in (0, 5): continue
            cid = str(channel.get("id") or "")
            if not cid: continue
            check = QCheckBox(f"# {channel.get('name') or cid}"); check.setChecked(cid in default_ids); check.setStyleSheet(f"color:{theme.TXT_NORMAL};background:transparent;padding:3px;")
            bl.addWidget(check); self._onboarding_channel_checks.append((cid, check))
        bl.addWidget(_section_label(_kr("PROMPTS JSON", "질문 설정 JSON")))
        self._onboarding_prompts = QTextEdit(); self._onboarding_prompts.setAcceptRichText(False); self._onboarding_prompts.setMinimumHeight(220)
        self._onboarding_prompts.setPlainText(json.dumps(data.get("prompts") or [], ensure_ascii=False, indent=2)); self._style_input(self._onboarding_prompts); bl.addWidget(self._onboarding_prompts)
        save = self._action_button(_kr("Save onboarding", "온보딩 저장"), self._save_onboarding); save.setEnabled(self._can_manage_onboarding); bl.addWidget(save)
        if not self._can_manage_onboarding:
            note = QLabel(_kr("Requires both Manage Server and Manage Roles.", "서버 관리와 역할 관리 권한이 모두 필요합니다.")); note.setStyleSheet("color:#e7bf78;background:rgba(230,170,70,0.08);border:1px solid rgba(230,170,70,0.18);border-radius:8px;padding:9px;font-size:8pt;"); bl.addWidget(note)
        bl.addStretch(); return scroll

    def _save_onboarding(self):
        try:
            prompts = json.loads(self._onboarding_prompts.toPlainText() or "[]")
        except json.JSONDecodeError as exc:
            QMessageBox.warning(self, _kr("Invalid JSON", "JSON 오류"), f"{exc.msg} · line {exc.lineno}"); return
        if not isinstance(prompts, list) or any(not isinstance(x, dict) for x in prompts):
            QMessageBox.warning(self, _kr("Invalid prompts", "질문 형식 오류"), _kr("Prompts must be a JSON array of objects.", "질문은 객체로 구성된 JSON 배열이어야 합니다.")); return
        default_channels = [cid for cid, check in self._onboarding_channel_checks if check.isChecked()]
        if self._onboarding_enabled.isChecked() and len(default_channels) < 7:
            answer = QMessageBox.question(self, _kr("Onboarding requirements", "온보딩 조건"), _kr("Discord requires at least 7 default channels when onboarding is enabled. Save anyway?", "온보딩을 켜려면 Discord에서 기본 채널이 최소 7개 필요합니다. 그래도 저장할까요?"), QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if answer != QMessageBox.Yes: return
        body = {"enabled": self._onboarding_enabled.isChecked(), "mode": int(self._onboarding_mode.currentData() or 0), "default_channel_ids": default_channels, "prompts": prompts}
        self._emit_action({"action": "onboarding_save", "body": body})

    def _build_active_threads(self):
        scroll, bl = self._page_scroll()
        intro = QLabel(_kr("Review active public and private threads visible to the bot. Threads can be archived when Manage Threads is granted.", "봇이 볼 수 있는 활성 공개·비공개 스레드를 확인합니다. 스레드 관리 권한이 있으면 보관할 수 있습니다."))
        intro.setWordWrap(True); intro.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;font-size:8.5pt;"); bl.addWidget(intro)
        threads = self._active_threads.get("threads") or []
        channel_names = {str(x.get("id")): x.get("name") for x in self._channels if isinstance(x, dict)}
        for thread in threads:
            if not isinstance(thread, dict): continue
            tid = str(thread.get("id") or "")
            parent = channel_names.get(str(thread.get("parent_id") or ""), _kr("Unknown parent", "상위 채널 없음"))
            detail = f"{parent} · {thread.get('message_count', 0)} messages · {thread.get('member_count', 0)} members"
            row = self._catalog_row("⌁", thread.get("name") or "Thread", detail, theme.TXT_MUTED)
            archive = self._action_button(_kr("Archive", "보관"), lambda x=tid: self._emit_action({"action": "thread_archive", "id": x}), destructive=True)
            archive.setEnabled(self._can_manage_threads and bool(tid)); row.layout().addWidget(archive); bl.addWidget(row)
        if not threads:
            empty = QLabel(_kr("No active threads returned, or the bot cannot view them.", "활성 스레드가 없거나 봇에 조회 권한이 없습니다.")); empty.setStyleSheet(f"color:{theme.TXT_MUTED};background:transparent;padding:12px 2px;"); bl.addWidget(empty)
        bl.addStretch(); return scroll

    def _build_soundboard(self):
        scroll, bl = self._page_scroll()
        intro = QLabel(_kr("Manage this server's custom soundboard sounds. Discord limits each uploaded audio file to 512 KB and 5.2 seconds; MP3 and OGG are supported.", "서버의 사용자 지정 사운드보드 사운드를 관리합니다. Discord 제한은 파일당 512KB 및 5.2초이며 MP3·OGG를 지원합니다."))
        intro.setWordWrap(True); intro.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;font-size:8.5pt;"); bl.addWidget(intro)
        if self._can_create_soundboard:
            add = self._action_button(_kr("Add sound", "사운드 추가"), self._create_soundboard_sound)
            bl.addWidget(add, 0, Qt.AlignLeft)
        elif not self._can_manage_soundboard:
            note = QLabel(_kr("Create Guild Expressions is required to add your own sounds; Manage Guild Expressions is required to manage sounds created by others.", "자신의 사운드 추가에는 서버 표현 만들기 권한, 다른 사용자의 사운드 관리에는 서버 표현 관리 권한이 필요합니다."))
            note.setWordWrap(True); note.setStyleSheet("color:#e7bf78;background:rgba(230,170,70,0.08);border:1px solid rgba(230,170,70,0.18);border-radius:8px;padding:9px;font-size:8pt;"); bl.addWidget(note)
        bl.addWidget(_section_label(_kr("SERVER SOUNDS", "서버 사운드")))
        for sound in self._soundboard_sounds:
            if not isinstance(sound, dict): continue
            sid = str(sound.get("sound_id") or sound.get("id") or "")
            name = str(sound.get("name") or _kr("Unnamed sound", "이름 없는 사운드"))
            try: volume = float(sound.get("volume", 1.0) or 0)
            except (TypeError, ValueError): volume = 1.0
            creator = sound.get("user") if isinstance(sound.get("user"), dict) else {}
            owner = str(creator.get("id") or "")
            can_edit = self._can_manage_soundboard or (self._can_create_soundboard and owner and owner == self._bot_user_id)
            detail = f"{round(volume * 100)}% volume" + (f" · {creator.get('username')}" if creator.get("username") else "")
            row = self._catalog_row("♫", name, detail, theme.BRAND)
            edit = self._action_button(_kr("Edit", "수정"), lambda x=sound: self._edit_soundboard_sound(x))
            delete = self._action_button(_kr("Delete", "삭제"), lambda x=sid: self._delete_soundboard_sound(x), destructive=True)
            edit.setEnabled(bool(sid) and can_edit); delete.setEnabled(bool(sid) and can_edit)
            row.layout().addWidget(edit); row.layout().addWidget(delete); bl.addWidget(row)
        if not self._soundboard_sounds:
            empty = QLabel(_kr("No custom sounds were returned, or this server does not have soundboard access.", "사용자 지정 사운드가 없거나 이 서버에서 사운드보드를 사용할 수 없습니다.")); empty.setStyleSheet(f"color:{theme.TXT_MUTED};background:transparent;padding:12px 2px;"); bl.addWidget(empty)
        bl.addStretch(); return scroll

    def _create_soundboard_sound(self):
        path, _ = QFileDialog.getOpenFileName(self, _kr("Choose sound", "사운드 선택"), "", "Audio (*.mp3 *.ogg)")
        if not path: return
        try:
            with open(path, "rb") as audio_file:
                raw = audio_file.read()
        except OSError as exc:
            QMessageBox.warning(self, _kr("Could not read audio", "오디오를 읽을 수 없음"), str(exc)); return
        if not raw or len(raw) > 512 * 1024:
            QMessageBox.warning(self, _kr("Invalid audio size", "잘못된 오디오 크기"), _kr("Choose a non-empty MP3/OGG file no larger than 512 KB.", "512KB 이하의 비어 있지 않은 MP3/OGG 파일을 선택하세요.")); return
        name, ok = QInputDialog.getText(self, _kr("Sound name", "사운드 이름"), _kr("Name (2–32 characters)", "이름 (2~32자)"))
        if not ok: return
        name = name.strip()
        if not 2 <= len(name) <= 32:
            QMessageBox.information(self, _kr("Invalid name", "이름 오류"), _kr("The sound name must be 2–32 characters.", "사운드 이름은 2~32자여야 합니다.")); return
        emoji, ok = QInputDialog.getText(self, _kr("Sound emoji", "사운드 이모지"), _kr("Optional Unicode emoji", "선택 사항: 유니코드 이모지"), text="🔊")
        if not ok: return
        mime = "audio/ogg" if path.lower().endswith(".ogg") else "audio/mpeg"
        data_uri = f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"
        body = {"name": name, "sound": data_uri, "volume": 1.0, "emoji_name": emoji.strip() or None}
        self._emit_action({"action": "soundboard_create", "body": body})

    def _edit_soundboard_sound(self, sound):
        sid = str(sound.get("sound_id") or sound.get("id") or "")
        if not sid: return
        name, ok = QInputDialog.getText(self, _kr("Edit sound", "사운드 수정"), _kr("Name", "이름"), text=str(sound.get("name") or ""))
        if not ok: return
        volume, ok = QInputDialog.getDouble(self, _kr("Sound volume", "사운드 음량"), _kr("Volume (0.0–1.0)", "음량 (0.0~1.0)"), float(sound.get("volume", 1.0) or 0), 0.0, 1.0, 2)
        if not ok: return
        self._emit_action({"action": "soundboard_edit", "id": sid, "body": {"name": name.strip(), "volume": volume}})

    def _delete_soundboard_sound(self, sound_id):
        answer = QMessageBox.question(self, _kr("Delete sound", "사운드 삭제"), _kr("Permanently delete this soundboard sound?", "이 사운드보드 사운드를 영구 삭제할까요?"), QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer == QMessageBox.Yes: self._emit_action({"action": "soundboard_delete", "id": str(sound_id)})

    def _build_incident_actions(self):
        scroll, bl = self._page_scroll()
        data = self._incident_actions or {}
        intro = QLabel(_kr("Temporarily pause server invites or direct messages during a raid or security incident. These actions automatically expire.", "레이드나 보안 사고가 발생했을 때 서버 초대 또는 다이렉트 메시지를 일시 중지합니다. 설정은 자동으로 만료됩니다."))
        intro.setWordWrap(True); intro.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;font-size:8.5pt;"); bl.addWidget(intro)
        def remaining(field):
            raw = data.get(field)
            if not raw: return 0
            try:
                from datetime import datetime, timezone
                dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
                secs = (dt - datetime.now(timezone.utc)).total_seconds()
                return max(0, secs)
            except Exception: return 0
        options = [("0", _kr("Disabled", "사용 안 함")), ("3600", _kr("1 hour", "1시간")), ("21600", _kr("6 hours", "6시간")), ("43200", _kr("12 hours", "12시간")), ("86400", _kr("24 hours", "24시간"))]
        bl.addWidget(_section_label(_kr("PAUSE INVITES", "초대 일시 중지")))
        self._incident_invites = QComboBox()
        for value, label in options: self._incident_invites.addItem(label, int(value))
        secs = remaining("invites_disabled_until")
        self._incident_invites.setCurrentIndex(0 if secs <= 0 else min(range(1, len(options)), key=lambda i: abs(int(options[i][0]) - secs)))
        self._style_input(self._incident_invites); self._incident_invites.setMinimumHeight(36); bl.addWidget(self._incident_invites)
        bl.addWidget(_section_label(_kr("PAUSE DIRECT MESSAGES", "다이렉트 메시지 일시 중지")))
        self._incident_dms = QComboBox()
        for value, label in options: self._incident_dms.addItem(label, int(value))
        secs = remaining("dms_disabled_until")
        self._incident_dms.setCurrentIndex(0 if secs <= 0 else min(range(1, len(options)), key=lambda i: abs(int(options[i][0]) - secs)))
        self._style_input(self._incident_dms); self._incident_dms.setMinimumHeight(36); bl.addWidget(self._incident_dms)
        save = self._action_button(_kr("Apply incident actions", "긴급 보안 조치 적용"), self._save_incident_actions)
        save.setEnabled(self._can_manage_incidents); bl.addWidget(save)
        if not self._can_manage_incidents:
            note = QLabel(_kr("Requires Manage Server. Discord may enforce a maximum active duration.", "서버 관리 권한이 필요합니다. Discord에서 최대 유지 시간을 제한할 수 있습니다.")); note.setWordWrap(True); note.setStyleSheet("color:#e7bf78;background:rgba(230,170,70,0.08);border:1px solid rgba(230,170,70,0.18);border-radius:8px;padding:9px;font-size:8pt;"); bl.addWidget(note)
        bl.addStretch(); return scroll

    def _save_incident_actions(self):
        from datetime import datetime, timezone, timedelta
        body = {}
        for combo, field in ((self._incident_invites, "invites_disabled_until"), (self._incident_dms, "dms_disabled_until")):
            seconds = int(combo.currentData() or 0)
            body[field] = (datetime.now(timezone.utc) + timedelta(seconds=seconds)).isoformat(timespec="seconds").replace("+00:00", "Z") if seconds else None
        self._emit_action({"action": "incident_actions_save", "body": body})

    def _build_member_verification(self):
        scroll, bl = self._page_scroll()
        data = self._member_verification or {}
        intro = QLabel(_kr("Configure the membership screening form shown to new members. Form fields are kept in Discord's API JSON shape so advanced rules are preserved.", "새 멤버에게 표시되는 가입 인증 양식을 설정합니다. 고급 규칙을 유지할 수 있도록 필드는 Discord API JSON 형식으로 편집합니다."))
        intro.setWordWrap(True); intro.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;font-size:8.5pt;"); bl.addWidget(intro)
        self._screening_enabled = QCheckBox(_kr("Enable membership screening", "멤버십 인증 사용")); self._screening_enabled.setChecked(bool(data.get("enabled"))); self._screening_enabled.setStyleSheet(f"color:{theme.TXT_NORMAL};background:transparent;padding:5px;"); bl.addWidget(self._screening_enabled)
        bl.addWidget(_section_label(_kr("FORM DESCRIPTION", "인증 설명")))
        self._screening_description = QTextEdit(); self._screening_description.setAcceptRichText(False); self._screening_description.setMaximumHeight(90); self._screening_description.setPlainText(str(data.get("description") or "")); self._style_input(self._screening_description); bl.addWidget(self._screening_description)
        fields = data.get("form_fields") or []
        if isinstance(fields, str):
            try: fields = json.loads(fields)
            except Exception: fields = []
        self._screening_fields = QTextEdit(); self._screening_fields.setAcceptRichText(False); self._screening_fields.setMinimumHeight(230); self._screening_fields.setPlainText(json.dumps(fields, ensure_ascii=False, indent=2)); self._style_input(self._screening_fields); bl.addWidget(self._screening_fields)
        save = self._action_button(_kr("Save membership screening", "가입 인증 저장"), self._save_member_verification)
        save.setEnabled(self._can_manage_screening); bl.addWidget(save)
        if not self._can_manage_screening:
            note = QLabel(_kr("Requires Manage Server. This API is marked unstable by Discord, so some server configurations may reject edits.", "서버 관리 권한이 필요합니다. Discord에서 불안정 API로 표시했으므로 일부 서버 설정은 변경이 거부될 수 있습니다.")); note.setWordWrap(True); note.setStyleSheet("color:#e7bf78;background:rgba(230,170,70,0.08);border:1px solid rgba(230,170,70,0.18);border-radius:8px;padding:9px;font-size:8pt;"); bl.addWidget(note)
        bl.addStretch(); return scroll

    def _save_member_verification(self):
        try:
            fields = json.loads(self._screening_fields.toPlainText() or "[]")
        except json.JSONDecodeError as exc:
            QMessageBox.warning(self, _kr("Invalid JSON", "JSON 오류"), f"{exc.msg} · line {exc.lineno}"); return
        if not isinstance(fields, list):
            QMessageBox.warning(self, _kr("Invalid fields", "필드 형식 오류"), _kr("Form fields must be a JSON array.", "인증 필드는 JSON 배열이어야 합니다.")); return
        body = {"enabled": self._screening_enabled.isChecked(), "description": self._screening_description.toPlainText().strip(), "form_fields": json.dumps(fields, ensure_ascii=False)}
        self._emit_action({"action": "member_verification_save", "body": body})

    def _build_safety(self, guild, can_manage):
        scroll, bl = self._page_scroll()
        bl.addWidget(_section_label(_kr("VERIFICATION LEVEL", "인증 수준")))
        self._verif_combo = QComboBox()
        options = [
            _kr("None — Unrestricted", "없음 — 제한 없음"),
            _kr("Low — Verified email", "낮음 — 이메일 인증"),
            _kr("Medium — Registered for 5 minutes", "중간 — 계정 생성 5분 경과"),
            _kr("High — Member for 10 minutes", "높음 — 서버 가입 10분 경과"),
            _kr("Highest — Verified phone", "최고 — 전화번호 인증"),
        ]
        for i, name in enumerate(options): self._verif_combo.addItem(name, i)
        self._verif_combo.setCurrentIndex(max(0, min(4, int(guild.get("verification_level", 0) or 0))))
        self._style_input(self._verif_combo); self._verif_combo.setMinimumHeight(38)
        bl.addWidget(self._verif_combo)

        bl.addWidget(_section_label(_kr("EXPLICIT CONTENT FILTER", "미디어 콘텐츠 필터")))
        self._filter_combo = QComboBox()
        self._filter_combo.addItem(_kr("Don't scan any media", "미디어를 검사하지 않음"), 0)
        self._filter_combo.addItem(_kr("Scan media from members without roles", "역할이 없는 멤버의 미디어 검사"), 1)
        self._filter_combo.addItem(_kr("Scan media from all members", "모든 멤버의 미디어 검사"), 2)
        self._filter_combo.setCurrentIndex(max(0, min(2, int(guild.get("explicit_content_filter", 0) or 0))))
        self._style_input(self._filter_combo); self._filter_combo.setMinimumHeight(38)
        bl.addWidget(self._filter_combo)

        info = QLabel(_kr(
            "These controls correspond to the verification and media-filter settings available through the Discord guild API. Some safety controls are managed separately in the Discord client.",
            "이 항목은 Discord 서버 API에서 설정할 수 있는 인증 수준과 미디어 필터입니다. 일부 안전 설정은 Discord 클라이언트에서 별도로 관리됩니다."
        ))
        info.setWordWrap(True)
        info.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;font-size:9pt;padding-top:8px;")
        bl.addWidget(info); bl.addStretch()
        if not can_manage:
            self._verif_combo.setEnabled(False); self._filter_combo.setEnabled(False)
        return scroll

    def _channel_combo(self, allowed_types, selected_id):
        combo = QComboBox()
        combo.addItem(_kr("No channel", "채널 사용 안 함"), None)
        rows = []
        for channel in self._channels:
            try:
                channel_type = int(channel.get("type", -1))
            except (TypeError, ValueError):
                continue
            if channel_type in allowed_types:
                rows.append(channel)
        def _channel_position(channel):
            try:
                return int(channel.get("position", 0) or 0)
            except (TypeError, ValueError):
                return 0
        rows.sort(key=lambda c: (_channel_position(c), str(c.get("name") or "").lower()))
        for channel in rows:
            try: channel_type = int(channel.get("type", -1))
            except (TypeError, ValueError): channel_type = -1
            prefix = "#" if channel_type in (0, 5) else "◖"
            combo.addItem(f"{prefix}  {channel.get('name') or 'channel'}", str(channel.get("id")))
        index = combo.findData(str(selected_id)) if selected_id else 0
        combo.setCurrentIndex(index if index >= 0 else 0)
        self._style_input(combo); combo.setMinimumHeight(38)
        return combo

    def _build_engagement(self, guild, can_manage):
        scroll, bl = self._page_scroll()
        bl.addWidget(_section_label(_kr("AFK VOICE CHANNEL", "자리 비움 음성 채널")))
        self._afk_channel_combo = self._channel_combo({2, 13}, guild.get("afk_channel_id"))
        bl.addWidget(self._afk_channel_combo)

        bl.addWidget(_section_label(_kr("INACTIVE TIMEOUT", "자리 비움 시간")))
        self._afk_combo = QComboBox()
        for secs, label in [(60, "1 " + _kr("minute", "분")), (300, "5 " + _kr("minutes", "분")),
                            (900, "15 " + _kr("minutes", "분")), (1800, "30 " + _kr("minutes", "분")),
                            (3600, "1 " + _kr("hour", "시간"))]:
            self._afk_combo.addItem(label, secs)
        afk_index = self._afk_combo.findData(int(guild.get("afk_timeout", 300) or 300))
        self._afk_combo.setCurrentIndex(afk_index if afk_index >= 0 else 1)
        self._style_input(self._afk_combo); self._afk_combo.setMinimumHeight(38)
        bl.addWidget(self._afk_combo)

        bl.addWidget(_section_label(_kr("SYSTEM MESSAGES CHANNEL", "시스템 메시지 채널")))
        self._system_channel_combo = self._channel_combo({0, 5}, guild.get("system_channel_id"))
        bl.addWidget(self._system_channel_combo)
        info = QLabel(_kr(
            "Choose where welcome and server system messages are posted. Discord only allows channels the bot can access.",
            "환영 및 서버 시스템 메시지를 게시할 채널을 선택합니다. 봇이 접근할 수 있는 채널만 선택할 수 있습니다."
        ))
        info.setWordWrap(True); info.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;font-size:9pt;")
        bl.addWidget(info); bl.addStretch()
        if not can_manage:
            for w in (self._afk_channel_combo, self._afk_combo, self._system_channel_combo): w.setEnabled(False)
        return scroll

    def _build_notifications(self, guild, can_manage):
        scroll, bl = self._page_scroll()
        bl.addWidget(_section_label(_kr("DEFAULT NOTIFICATIONS", "기본 알림")))
        self._notif_combo = QComboBox()
        self._notif_combo.addItem(_kr("All messages", "모든 메시지"), 0)
        self._notif_combo.addItem(_kr("Only @mentions", "@멘션만"), 1)
        nidx = self._notif_combo.findData(int(guild.get("default_message_notifications", 0) or 0))
        self._notif_combo.setCurrentIndex(nidx if nidx >= 0 else 0)
        self._style_input(self._notif_combo); self._notif_combo.setMinimumHeight(38)
        bl.addWidget(self._notif_combo)

        bl.addWidget(_section_label(_kr("SYSTEM MESSAGE OPTIONS", "시스템 메시지 옵션")))
        flags = int(guild.get("system_channel_flags", 0) or 0)
        self._system_flag_checks = []
        flag_rows = [
            (1, _kr("Suppress welcome messages", "신규 멤버 알림 숨기기")),
            (2, _kr("Suppress Nitro boost messages", "부스트 알림 숨기기")),
            (4, _kr("Suppress server reminder notifications", "서버 알림 안내 숨기기")),
            (8, _kr("Suppress join notification replies", "가입 알림 답글 숨기기")),
        ]
        for bit, label in flag_rows:
            check = QCheckBox(label); check.setChecked(bool(flags & bit))
            check.setStyleSheet(
                f"QCheckBox{{color:{theme.TXT_NORMAL};background:transparent;spacing:10px;font-size:9.5pt;padding:7px 2px;}}"
                f"QCheckBox::indicator{{width:17px;height:17px;border-radius:5px;border:1px solid rgba(220,230,255,0.24);background:rgba(4,7,13,0.62);}}"
                f"QCheckBox::indicator:checked{{background:{theme.BRAND};border-color:{theme.BRAND};}}"
            )
            bl.addWidget(check); self._system_flag_checks.append((bit, check))
        bl.addStretch()
        if not can_manage:
            self._notif_combo.setEnabled(False)
            for _, check in self._system_flag_checks: check.setEnabled(False)
        return scroll

    @staticmethod
    def _dialog_button_css():
        return (
            "QPushButton{background:rgba(255,255,255,0.055);color:#e8edfa;"
            "border:1px solid rgba(220,230,255,0.16);border-radius:8px;padding:0 14px;font-weight:700;}"
            "QPushButton:hover{background:rgba(130,145,255,0.16);border-color:rgba(155,170,255,0.34);}"
        )

    def _style_input(self, w):
        w.setStyleSheet(
            f"background:rgba(4,7,13,0.66);border:1px solid {theme.DIV_INPUT};border-radius:9px;"
            f"color:{theme.TXT_NORMAL};padding:7px 11px;font-size:9.5pt;"
            "selection-background-color:rgba(119,135,255,0.40);"
            "QComboBox{padding-right:26px;}"
            "QComboBox:hover,QLineEdit:hover,QTextEdit:hover{border-color:rgba(220,230,255,0.28);}"
            f"QComboBox:focus,QLineEdit:focus,QTextEdit:focus{{border-color:{theme.BRAND};}}"
            "QComboBox::drop-down{width:24px;border:0;}"
            "QComboBox QAbstractItemView{background:#121824;color:#e7ebf5;"
            "border:1px solid rgba(220,230,255,0.16);selection-background-color:rgba(119,135,255,0.28);"
            "outline:0;padding:4px;}"
        )

    def _collect_save_payload(self):
        system_flags = 0
        for bit, check in getattr(self, "_system_flag_checks", []):
            if check.isChecked():
                system_flags |= bit
        payload = {
            "name": self._name_input.text().strip(),
            "description": self._desc_input.toPlainText().strip(),
            "afk_timeout": self._afk_combo.currentData(),
            "afk_channel_id": self._afk_channel_combo.currentData(),
            "system_channel_id": self._system_channel_combo.currentData(),
            "system_channel_flags": system_flags,
            "verification_level": self._verif_combo.currentData(),
            "default_message_notifications": self._notif_combo.currentData(),
            "explicit_content_filter": self._filter_combo.currentData(),
        }
        payload.update(self._guild_image_payload)
        return payload

    def is_dirty(self):
        try:
            return self._collect_save_payload() != (self._initial_save_payload or {})
        except (AttributeError, RuntimeError):
            return False

    def _confirm_discard_or_save(self):
        if not self.is_dirty():
            return "discard"
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle(_kr("Unsaved changes", "저장하지 않은 변경 사항"))
        box.setText(_kr(
            "You have unsaved server settings. Save your changes before closing?",
            "저장하지 않은 서버 설정 변경 사항이 있습니다. 저장하고 닫을까요?"
        ))
        save = box.addButton(_kr("Save Changes", "변경 사항 저장"), QMessageBox.AcceptRole)
        discard = box.addButton(_kr("Discard Changes", "저장하지 않기"), QMessageBox.DestructiveRole)
        box.addButton(_kr("Cancel", "취소"), QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is save:
            return "save"
        if box.clickedButton() is discard:
            return "discard"
        return "cancel"

    def reject(self):
        if getattr(self, "_save_in_progress", False):
            self._close_after_save = True
            return
        if getattr(self, "_allow_close", False):
            super().reject()
            return
        decision = self._confirm_discard_or_save()
        if decision == "save":
            self._on_save(close_after=True)
        elif decision == "discard":
            self._allow_close = True
            super().reject()

    def closeEvent(self, event):
        
        
        if self._allow_close:
            event.accept()
            return
        event.ignore()
        self.reject()

    def _on_save(self, close_after=False):
        if self._save_in_progress:
            self._close_after_save = self._close_after_save or bool(close_after)
            return
        payload = self._collect_save_payload()
        if not self.is_dirty():
            if close_after:
                self._allow_close = True
                self.accept()
            return
        self._save_in_progress = True
        self._close_after_save = bool(close_after)
        self._save_btn.setEnabled(False)
        self._save_btn.setText(_kr("Saving…", "저장 중…"))
        self.save_requested.emit(payload)

    def save_succeeded(self, payload=None):
        if isinstance(payload, dict):
            self._guild.update(payload)
        self._initial_save_payload = self._collect_save_payload()
        self._save_in_progress = False
        self._save_btn.setEnabled(True)
        self._save_btn.setText(t("Save Changes"))
        should_close = self._close_after_save
        self._close_after_save = False
        if should_close:
            self._allow_close = True
            self.accept()

    def save_failed(self):
        self._save_in_progress = False
        self._close_after_save = False
        self._save_btn.setEnabled(True)
        self._save_btn.setText(t("Save Changes"))


class _Shell(QFrame):
    def paintEvent(self, _ev):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        path = QPainterPath(); path.addRoundedRect(r, 14, 14)
        fill = QLinearGradient(r.topLeft(), r.bottomRight())
        fill.setColorAt(0.0, QColor(37, 45, 64, 250))
        fill.setColorAt(0.22, QColor(17, 22, 33, 252))
        fill.setColorAt(1.0, QColor(8, 12, 20, 253))
        p.fillPath(path, QBrush(fill))
        p.setPen(QPen(QColor(225, 235, 255, 38), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 14, 14)


def _section_label(text):
    lbl = QLabel(text)
    lbl.setStyleSheet(
        f"color:{theme.TXT_FAINT};background:transparent;border:0;outline:0;"
        f"font-size:{theme.FS_TINY}pt;font-weight:700;letter-spacing:0.8px;"
    )
    return lbl


class _ChannelPermissionsDialog(QDialog):
    def __init__(self, channel, roles, guild_id, parent=None):
        super().__init__(parent)
        self._channel = dict(channel or {})
        self._guild_id = str(guild_id or "")
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(610, 700)
        root = QVBoxLayout(self); root.setContentsMargins(8, 8, 8, 8)
        shell = _Shell(); root.addWidget(shell)
        layout = QVBoxLayout(shell); layout.setContentsMargins(18, 16, 18, 16); layout.setSpacing(9)
        title = QLabel(_kr("Channel permission overrides", "채널 권한 덮어쓰기"))
        title.setStyleSheet(f"color:{theme.TXT_PRIMARY};background:transparent;font-size:14pt;font-weight:800;")
        layout.addWidget(title)
        self._target = QComboBox()
        role_rows = sorted([r for r in (roles or []) if isinstance(r, dict)], key=lambda r: int(r.get("position", 0) or 0), reverse=True)
        everyone = next((r for r in role_rows if str(r.get("id") or "") == self._guild_id), {"id": self._guild_id, "name": "@everyone"})
        self._target.addItem(f"@everyone · {self._guild_id}", (self._guild_id, 0))
        for role in role_rows:
            rid = str(role.get("id") or "")
            if not rid or rid == self._guild_id: continue
            self._target.addItem(f"@{role.get('name') or rid}", (rid, 0))
        self._target.setStyleSheet(ServerSettingsDialog._dialog_button_css())
        self._target.currentIndexChanged.connect(self._load_target)
        layout.addWidget(self._target)
        member_row = QHBoxLayout()
        self._member_mode = QCheckBox(_kr("Use member-specific override", "특정 멤버 권한 설정"))
        self._member_mode.setStyleSheet(f"color:{theme.TXT_NORMAL};background:transparent;padding:3px;")
        self._member_id = QLineEdit(); self._member_id.setPlaceholderText(_kr("Numeric user ID", "숫자 사용자 ID")); self._member_id.setEnabled(False)
        self._member_id.setStyleSheet(f"background:{theme.BG_INPUT};color:{theme.TXT_NORMAL};border:1px solid {theme.DIV_INPUT};border-radius:8px;padding:7px 10px;")
        self._member_mode.toggled.connect(self._member_id.setEnabled)
        self._member_mode.toggled.connect(self._load_target)
        self._member_id.editingFinished.connect(self._load_target)
        member_row.addWidget(self._member_mode); member_row.addWidget(self._member_id, 1)
        layout.addLayout(member_row)
        hint = QLabel(_kr("Checked = Allow · Unchecked = Deny · Partially checked = Inherit from role/server", "체크 = 허용 · 해제 = 거부 · 부분 체크 = 상위 역할/서버 설정 상속"))
        hint.setWordWrap(True); hint.setStyleSheet(f"color:{theme.TXT_FAINT};background:transparent;font-size:8.5pt;")
        layout.addWidget(hint)
        self._checks = []
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QFrame.NoFrame)
        body = QWidget(); body.setStyleSheet("background:transparent;")
        body_layout = QVBoxLayout(body); body_layout.setContentsMargins(3, 3, 3, 3); body_layout.setSpacing(4)
        perms = []
        
        
        server_only_bits = {
            1 << 1, 1 << 2, 1 << 3, 1 << 5, 1 << 7,
            1 << 19, 1 << 26, 1 << 27, 1 << 30, 1 << 40,
            1 << 41, 1 << 43, 1 << 47,
        }
        for label, bit in _RoleEditorDialog._PERMISSIONS:
            if bit in server_only_bits:
                continue
            perms.append((label, bit))
        for label, bit in perms:
            check = QCheckBox(label); check.setTristate(True); check.setCheckState(Qt.PartiallyChecked)
            check.setStyleSheet(f"QCheckBox{{color:{theme.TXT_NORMAL};background:rgba(255,255,255,0.025);border:1px solid rgba(220,230,255,0.07);border-radius:6px;padding:6px 9px;spacing:8px;}} QCheckBox::indicator{{width:16px;height:16px;}}")
            body_layout.addWidget(check); self._checks.append((bit, check))
        scroll.setWidget(body); layout.addWidget(scroll, 1)
        buttons = QHBoxLayout(); buttons.addStretch()
        cancel = QPushButton(_kr("Cancel", "취소")); cancel.clicked.connect(self.reject)
        save = QPushButton(_kr("Save overrides", "권한 저장")); save.clicked.connect(self.accept)
        for button in (cancel, save):
            button.setFixedHeight(36); button.setCursor(Qt.PointingHandCursor); button.setStyleSheet(ServerSettingsDialog._dialog_button_css())
        buttons.addWidget(cancel); buttons.addWidget(save); layout.addLayout(buttons)
        self._load_target()

    def _load_target(self, *_):
        member_mode = bool(getattr(self, "_member_mode", None) and self._member_mode.isChecked())
        target = self._target.currentData()
        target_id = self._member_id.text().strip() if member_mode else (str(target[0]) if target else self._guild_id)
        overwrite_type = 1 if member_mode else 0
        overwrite = next((x for x in (self._channel.get("permission_overwrites") or []) if isinstance(x, dict) and str(x.get("id") or "") == target_id and int(x.get("type", 0) or 0) == overwrite_type), {})
        try: allow = int(overwrite.get("allow", 0) or 0)
        except (TypeError, ValueError): allow = 0
        try: deny = int(overwrite.get("deny", 0) or 0)
        except (TypeError, ValueError): deny = 0
        for bit, check in self._checks:
            if allow & bit: check.setCheckState(Qt.Checked)
            elif deny & bit: check.setCheckState(Qt.Unchecked)
            else: check.setCheckState(Qt.PartiallyChecked)

    def payload(self):
        member_mode = bool(self._member_mode.isChecked())
        target = self._target.currentData()
        target_id = self._member_id.text().strip() if member_mode else (str(target[0]) if target else self._guild_id)
        if not target_id or (member_mode and not target_id.isdigit()):
            raise ValueError(_kr("Enter a numeric user ID.", "숫자로 된 사용자 ID를 입력하세요."))
        allow = deny = 0
        for bit, check in self._checks:
            state = check.checkState()
            if state == Qt.Checked: allow |= bit
            elif state == Qt.Unchecked: deny |= bit
        overwrite_type = 1 if member_mode else 0
        exists = any(
            isinstance(item, dict)
            and str(item.get("id") or "") == target_id
            and int(item.get("type", 0) or 0) == overwrite_type
            for item in (self._channel.get("permission_overwrites") or [])
        )
        return {"channel_id": str(self._channel.get("id") or ""), "overwrite_id": target_id, "overwrite_type": overwrite_type, "allow": allow, "deny": deny, "has_overwrite": exists}


class _RoleEditorDialog(QDialog):
    _PERMISSIONS = [
        ("Create Invites", 1 << 0), ("Kick Members", 1 << 1), ("Ban Members", 1 << 2),
        ("Administrator", 1 << 3), ("Manage Channels", 1 << 4), ("Manage Server", 1 << 5),
        ("Add Reactions", 1 << 6), ("View Audit Log", 1 << 7), ("Priority Speaker", 1 << 8),
        ("Stream", 1 << 9), ("View Channels", 1 << 10), ("Send Messages", 1 << 11),
        ("Send TTS Messages", 1 << 12), ("Manage Messages", 1 << 13), ("Embed Links", 1 << 14),
        ("Attach Files", 1 << 15), ("Read Message History", 1 << 16), ("Mention Everyone", 1 << 17),
        ("Use External Emojis", 1 << 18), ("View Guild Insights", 1 << 19), ("Connect", 1 << 20),
        ("Speak", 1 << 21), ("Mute Members", 1 << 22), ("Deafen Members", 1 << 23),
        ("Move Members", 1 << 24), ("Use Voice Activity", 1 << 25), ("Change Own Nickname", 1 << 26),
        ("Manage Nicknames", 1 << 27), ("Manage Roles", 1 << 28), ("Manage Webhooks", 1 << 29),
        ("Manage Expressions", 1 << 30), ("Use Application Commands", 1 << 31),
        ("Request to Speak", 1 << 32), ("Manage Events", 1 << 33), ("Manage Threads", 1 << 34),
        ("Create Public Threads", 1 << 35), ("Create Private Threads", 1 << 36),
        ("Use External Stickers", 1 << 37), ("Send Messages in Threads", 1 << 38),
        ("Use Activities", 1 << 39), ("Moderate Members", 1 << 40),
        ("View Creator Monetization Analytics", 1 << 41), ("Use Soundboard", 1 << 42),
        ("Create Guild Expressions", 1 << 43), ("Create Events", 1 << 44),
        ("Use External Sounds", 1 << 45), ("Send Voice Messages", 1 << 46),
        ("Set Voice Channel Status", 1 << 48), ("Send Polls", 1 << 49),
        ("Use External Apps", 1 << 50), ("Pin Messages", 1 << 51),
        ("Bypass Slowmode", 1 << 52),
    ]

    def __init__(self, role=None, parent=None):
        super().__init__(parent)
        self._role = dict(role or {})
        try: self._original_color = int(self._role.get("color", 0) or 0) & 0xFFFFFF
        except (TypeError, ValueError): self._original_color = 0
        self._color = QColor(f"#{self._original_color:06x}") if self._original_color else QColor("#5865f2")
        self._color_changed = False
        self.setWindowTitle(_kr("Edit role" if role else "Create role", "역할 편집" if role else "역할 만들기"))
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(520, 650)
        root = QVBoxLayout(self); root.setContentsMargins(8, 8, 8, 8)
        shell = _Shell(); root.addWidget(shell)
        lay = QVBoxLayout(shell); lay.setContentsMargins(20, 18, 20, 18); lay.setSpacing(10)
        title = QLabel(_kr("Role settings", "역할 설정")); title.setStyleSheet(f"color:{theme.TXT_PRIMARY};background:transparent;font-size:15pt;font-weight:800;")
        lay.addWidget(title)
        lay.addWidget(_section_label(_kr("ROLE NAME", "역할 이름")))
        self._name = QLineEdit(self._role.get("name") or "New role"); self._name.setMaxLength(100)
        self._style(self._name); lay.addWidget(self._name)
        color_row = QHBoxLayout()
        color_label = QLabel(_kr("Role color", "역할 색상")); color_label.setStyleSheet(f"color:{theme.TXT_NORMAL};background:transparent;")
        color_row.addWidget(color_label, 1)
        self._color_btn = QPushButton(self._color.name().upper()); self._color_btn.setFixedHeight(34); self._color_btn.setCursor(Qt.PointingHandCursor)
        self._update_color_button(); self._color_btn.clicked.connect(self._choose_color)
        color_row.addWidget(self._color_btn); lay.addLayout(color_row)
        self._hoist = QCheckBox(_kr("Display role members separately", "멤버 목록에 역할을 별도로 표시")); self._hoist.setChecked(bool(self._role.get("hoist")))
        self._mention = QCheckBox(_kr("Allow anyone to @mention this role", "누구나 이 역할을 멘션할 수 있도록 허용")); self._mention.setChecked(bool(self._role.get("mentionable")))
        for check in (self._hoist, self._mention):
            check.setStyleSheet(f"QCheckBox{{color:{theme.TXT_NORMAL};background:transparent;spacing:8px;padding:3px 0;}} QCheckBox::indicator{{width:16px;height:16px;}}")
            lay.addWidget(check)
        lay.addWidget(_section_label(_kr("PERMISSIONS", "권한")))
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QFrame.NoFrame)
        body = QWidget(); body.setStyleSheet("background:transparent;")
        pl = QVBoxLayout(body); pl.setContentsMargins(3, 3, 3, 3); pl.setSpacing(5)
        try: current = int(self._role.get("permissions", 0) or 0)
        except (TypeError, ValueError): current = 0
        self._original_permissions = current
        self._editable_permission_mask = 0
        for _, permission_bit in self._PERMISSIONS:
            self._editable_permission_mask |= permission_bit
        self._perm_checks = []
        for label, bit in self._PERMISSIONS:
            check = QCheckBox(label); check.setChecked(bool(current & bit))
            check.setStyleSheet(f"QCheckBox{{color:{theme.TXT_NORMAL};background:rgba(255,255,255,0.025);border:1px solid rgba(220,230,255,0.07);border-radius:6px;padding:7px 9px;spacing:8px;}} QCheckBox::indicator{{width:16px;height:16px;}}")
            pl.addWidget(check); self._perm_checks.append((bit, check))
        scroll.setWidget(body); lay.addWidget(scroll, 1)
        self._admin_warning = QLabel(_kr("Administrator grants every permission and bypasses channel overwrites.", "관리자 권한은 모든 권한을 부여하고 채널 권한 덮어쓰기를 우회합니다."))
        self._admin_warning.setWordWrap(True); self._admin_warning.setStyleSheet("color:#f1c878;background:rgba(230,170,70,0.09);border:1px solid rgba(230,170,70,0.18);border-radius:7px;padding:8px;font-size:8pt;")
        self._admin_warning.setVisible(any(bit == (1 << 3) and c.isChecked() for bit, c in self._perm_checks)); lay.addWidget(self._admin_warning)
        admin_check = next((c for bit, c in self._perm_checks if bit == (1 << 3)), None)
        if admin_check: admin_check.toggled.connect(self._admin_warning.setVisible)
        buttons = QHBoxLayout(); buttons.addStretch()
        cancel = QPushButton(_kr("Cancel", "취소")); cancel.clicked.connect(self.reject)
        save = QPushButton(_kr("Save role", "역할 저장")); save.clicked.connect(self.accept)
        for b in (cancel, save): b.setFixedHeight(36); b.setCursor(Qt.PointingHandCursor); b.setStyleSheet(ServerSettingsDialog._dialog_button_css())
        buttons.addWidget(cancel); buttons.addWidget(save); lay.addLayout(buttons)

    @staticmethod
    def _style(widget):
        widget.setMinimumHeight(36)
        widget.setStyleSheet(f"background:rgba(4,7,13,0.66);border:1px solid {theme.DIV_INPUT};border-radius:8px;color:{theme.TXT_NORMAL};padding:0 10px;")

    def _update_color_button(self):
        fg = "#ffffff" if self._color.lightness() < 150 else "#10131b"
        self._color_btn.setStyleSheet(f"QPushButton{{background:{self._color.name()};color:{fg};border:1px solid rgba(255,255,255,0.26);border-radius:8px;padding:0 15px;font-weight:800;}}")
        self._color_btn.setText(self._color.name().upper())

    def _choose_color(self):
        from PySide6.QtWidgets import QColorDialog
        color = QColorDialog.getColor(self._color, self, _kr("Role color", "역할 색상"))
        if color.isValid():
            self._color = color
            self._color_changed = True
            self._update_color_button()

    def payload(self):
        permissions = self._original_permissions & ~self._editable_permission_mask
        for bit, check in self._perm_checks:
            if check.isChecked(): permissions |= bit
        return {
            "name": self._name.text().strip() or "New role",
            "permissions": str(permissions),
            "color": (self._color.rgb() & 0xFFFFFF) if self._color_changed else self._original_color,
            "hoist": self._hoist.isChecked(),
            "mentionable": self._mention.isChecked(),
        }


class _ChannelEditorDialog(QDialog):
    _TYPES = [(0, "Text"), (2, "Voice"), (4, "Category"), (5, "Announcement"), (13, "Stage"), (15, "Forum"), (16, "Media")]

    def __init__(self, channels, channel=None, parent=None):
        super().__init__(parent)
        self._channel = dict(channel or {})
        self._channels = [c for c in channels if isinstance(c, dict)]
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(500, 530)
        root = QVBoxLayout(self); root.setContentsMargins(8, 8, 8, 8)
        shell = _Shell(); root.addWidget(shell)
        lay = QVBoxLayout(shell); lay.setContentsMargins(20, 18, 20, 18); lay.setSpacing(10)
        title = QLabel(_kr("Edit channel" if channel else "Create channel", "채널 편집" if channel else "채널 만들기"))
        title.setStyleSheet(f"color:{theme.TXT_PRIMARY};background:transparent;font-size:15pt;font-weight:800;"); lay.addWidget(title)
        lay.addWidget(_section_label(_kr("CHANNEL NAME", "채널 이름")))
        self._name = QLineEdit(self._channel.get("name") or "new-channel"); self._name.setMaxLength(100); self._style(self._name); lay.addWidget(self._name)
        lay.addWidget(_section_label(_kr("CHANNEL TYPE", "채널 유형")))
        self._type = QComboBox()
        current_type = int(self._channel.get("type", 0) or 0)
        for value, label in self._TYPES: self._type.addItem(label, value)
        ix = self._type.findData(current_type); self._type.setCurrentIndex(ix if ix >= 0 else 0)
        self._style(self._type); self._type.setMinimumHeight(36); lay.addWidget(self._type)
        if channel: self._type.setEnabled(False)
        lay.addWidget(_section_label(_kr("CATEGORY", "카테고리")))
        self._parent = QComboBox(); self._parent.addItem(_kr("No category", "카테고리 없음"), None)
        for c in self._channels:
            try: is_category = int(c.get("type", -1)) == 4
            except (TypeError, ValueError): is_category = False
            if is_category and str(c.get("id")) != str(self._channel.get("id") or ""):
                self._parent.addItem(c.get("name") or "category", str(c.get("id")))
        selected_parent = self._parent.findData(str(self._channel.get("parent_id"))) if self._channel.get("parent_id") else 0
        self._parent.setCurrentIndex(selected_parent if selected_parent >= 0 else 0); self._style(self._parent); lay.addWidget(self._parent)
        lay.addWidget(_section_label(_kr("TOPIC / DESCRIPTION", "주제 / 설명")))
        self._topic = QTextEdit(); self._topic.setPlainText(self._channel.get("topic") or ""); self._topic.setFixedHeight(82)
        self._topic.setStyleSheet(f"background:rgba(4,7,13,0.66);border:1px solid {theme.DIV_INPUT};border-radius:8px;color:{theme.TXT_NORMAL};padding:8px;")
        lay.addWidget(self._topic)
        self._nsfw = QCheckBox(_kr("Age-restricted channel", "연령 제한 채널")); self._nsfw.setChecked(bool(self._channel.get("nsfw")))
        self._slow = QSpinBox(); self._slow.setRange(0, 21600); self._slow.setSuffix(_kr(" sec slowmode", "초 슬로우모드")); self._slow.setValue(int(self._channel.get("rate_limit_per_user", 0) or 0)); self._style(self._slow)
        for check in (self._nsfw,): check.setStyleSheet(f"QCheckBox{{color:{theme.TXT_NORMAL};background:transparent;spacing:8px;}}")
        lay.addWidget(self._nsfw)
        slow_row = QHBoxLayout(); slow_row.addWidget(QLabel(_kr("Slowmode", "슬로우모드"))); slow_row.addWidget(self._slow); lay.addLayout(slow_row)
        buttons = QHBoxLayout(); buttons.addStretch()
        cancel = QPushButton(_kr("Cancel", "취소")); cancel.clicked.connect(self.reject)
        save = QPushButton(_kr("Save channel", "채널 저장")); save.clicked.connect(self.accept)
        for b in (cancel, save): b.setFixedHeight(36); b.setCursor(Qt.PointingHandCursor); b.setStyleSheet(ServerSettingsDialog._dialog_button_css())
        buttons.addWidget(cancel); buttons.addWidget(save); lay.addLayout(buttons)
        self._type.currentIndexChanged.connect(self._sync_fields)
        self._sync_fields()

    @staticmethod
    def _style(widget):
        widget.setStyleSheet(f"background:rgba(4,7,13,0.66);border:1px solid {theme.DIV_INPUT};border-radius:8px;color:{theme.TXT_NORMAL};padding:6px 10px;")

    def _sync_fields(self):
        kind = int(self._type.currentData() or 0)
        topic_supported = kind in (0, 5, 15, 16)
        nsfw_supported = kind in (0, 2, 5, 13, 15, 16)
        self._topic.setEnabled(topic_supported)
        self._nsfw.setEnabled(nsfw_supported)
        self._slow.setEnabled(kind in (0, 2, 5, 13, 15, 16))

    def payload(self):
        kind = int(self._type.currentData() or 0)
        body = {"name": self._name.text().strip() or "new-channel"}
        if not self._channel:
            body["type"] = kind
        parent_id = self._parent.currentData()
        body["parent_id"] = parent_id
        if kind in (0, 5, 15, 16):
            body["topic"] = self._topic.toPlainText().strip()
        if kind in (0, 2, 5, 13, 15, 16):
            body["nsfw"] = self._nsfw.isChecked()
            body["rate_limit_per_user"] = int(self._slow.value())
        return body

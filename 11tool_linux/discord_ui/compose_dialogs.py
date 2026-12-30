
import os

from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QWidget, QFrame, QLabel, QLineEdit,
    QTextEdit, QPushButton, QFileDialog, QMessageBox, QColorDialog,
)

from . import theme
from .i18n import t as _t


def compose_icon(kind, color="#ffffff", size=18):
    pm_size = size
    from PySide6.QtGui import QPixmap
    pm = QPixmap(pm_size, pm_size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    c = QColor(color)
    pen = QPen(c, 1.6)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    s = pm_size
    if kind == "embed":
        p.drawRoundedRect(3, 3, s - 6, s - 6, 2, 2)
        p.setPen(QPen(c, 1.2))
        p.drawLine(6, 7, s - 6, 7)
        p.drawLine(6, 10, s - 7, 10)
        p.drawLine(6, 13, s - 9, 13)
        p.setBrush(c)
        p.setPen(Qt.NoPen)
        p.drawRect(3, 3, 2, s - 6)
    elif kind == "poll":
        p.drawLine(4, s - 4, s - 4, s - 4)
        p.setBrush(c)
        p.setPen(Qt.NoPen)
        p.drawRect(5, s - 7, 2, 3)
        p.drawRect(9, s - 10, 2, 6)
        p.drawRect(13, s - 13, 2, 9)
    p.end()
    return pm


def _panel():
    frame = QFrame()
    frame.setStyleSheet(
        f"QFrame{{background:{theme.BG_POPUP_SOLID};border:1px solid {theme.GLASS_BORDER};"
        f"border-radius:{theme.R_PANEL}px;}}"
    )
    return frame


def _lineedit():
    return (
        f"QLineEdit{{background:{theme.BG_INPUT};border:1px solid {theme.DIV_INPUT};"
        f"border-radius:7px;color:{theme.TXT_NORMAL};padding:6px 10px;font-size:10pt;}}"
        f"QLineEdit:focus{{border:1px solid {theme.BRAND};}}"
    )


def _label(text, size=10, bold=False, color=None):
    lbl = QLabel(text)
    weight = "700" if bold else "400"
    lbl.setStyleSheet(f"color:{color or theme.TXT_FAINT};font-size:{size}pt;font-weight:{weight};background:transparent;")
    return lbl


def _flat_btn(text, accent=False):
    btn = QPushButton(text)
    btn.setCursor(Qt.PointingHandCursor)
    if accent:
        btn.setStyleSheet(
            f"QPushButton{{background:{theme.BRAND};color:#ffffff;border:0;border-radius:7px;"
            f"font-size:10pt;font-weight:700;}}"
            f"QPushButton:hover{{background:{theme.BRAND_HOVER};}}"
            f"QPushButton:pressed{{background:{theme.BRAND_PRESS};}}"
        )
    else:
        btn.setStyleSheet(
            f"QPushButton{{background:transparent;color:{theme.TXT_MUTED};"
            f"border:1px solid {theme.DIV_INPUT};border-radius:7px;font-size:10pt;}}"
            f"QPushButton:hover{{background:{theme.BG_HOVER};color:{theme.TXT_NORMAL};}}"
        )
    return btn


class EmbedComposeDialog(QDialog):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(_t("Create Embed"))
        self.setFixedSize(520, 600)
        self.setStyleSheet(f"QDialog{{background:{theme.BG_CHAT_SOLID};}}")
        self._color = "#5865F2"
        self._file = ""
        self._result = None

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        panel = _panel()
        root.addWidget(panel)
        v = QVBoxLayout(panel)
        v.setContentsMargins(22, 20, 22, 20)
        v.setSpacing(10)

        hdr = QHBoxLayout()
        hdr.addWidget(_label(_t("Create Embed"), size=13, bold=True, color=theme.TXT_PRIMARY))
        hdr.addStretch()
        close = _flat_btn(_t("Close"))
        close.setFixedSize(80, 28)
        close.clicked.connect(self.reject)
        hdr.addWidget(close)
        v.addLayout(hdr)

        v.addWidget(_label(_t("Side color")))
        color_row = QHBoxLayout()
        self._color_btn = QPushButton()
        self._color_btn.setFixedSize(36, 28)
        self._color_btn.setCursor(Qt.PointingHandCursor)
        self._color_btn.clicked.connect(self._pick_color)
        self._color_hex = QLineEdit(self._color)
        self._color_hex.setFixedHeight(28)
        self._color_hex.setStyleSheet(_lineedit())
        self._color_hex.textChanged.connect(self._on_hex)
        color_row.addWidget(self._color_btn)
        color_row.addWidget(self._color_hex, 1)
        v.addLayout(color_row)

        v.addWidget(_label(_t("Title")))
        self._title_in = QLineEdit()
        self._title_in.setStyleSheet(_lineedit())
        self._title_in.setFixedHeight(30)
        self._title_in.textChanged.connect(self._refresh_preview)
        v.addWidget(self._title_in)

        v.addWidget(_label(_t("Description")))
        self._desc_in = QTextEdit()
        self._desc_in.setStyleSheet(
            f"QTextEdit{{background:{theme.BG_INPUT};border:1px solid {theme.DIV_INPUT};"
            f"border-radius:7px;color:{theme.TXT_NORMAL};padding:6px 10px;font-size:10pt;}}"
        )
        self._desc_in.setFixedHeight(100)
        self._desc_in.textChanged.connect(self._refresh_preview)
        v.addWidget(self._desc_in)

        file_row = QHBoxLayout()
        self._file_lbl = _label(_t("(no attachment)"), size=9)
        file_row.addWidget(self._file_lbl, 1)
        pick = _flat_btn(_t("Attach"))
        pick.setFixedSize(90, 28)
        pick.clicked.connect(self._pick_file)
        file_row.addWidget(pick)
        clr = _flat_btn(_t("Clear"))
        clr.setFixedSize(72, 28)
        clr.clicked.connect(self._clear_file)
        file_row.addWidget(clr)
        v.addLayout(file_row)

        v.addSpacing(6)
        v.addWidget(_label(_t("Preview"), bold=True))
        self._preview = QFrame()
        self._preview.setMinimumHeight(140)
        v.addWidget(self._preview)

        row = QHBoxLayout()
        row.addStretch()
        self._send_btn = _flat_btn(_t("Send"), accent=True)
        self._send_btn.setFixedSize(120, 34)
        self._send_btn.clicked.connect(self._on_send)
        row.addWidget(self._send_btn)
        v.addLayout(row)
        v.addStretch()

        self._paint_color_btn()
        self._refresh_preview()

    def _paint_color_btn(self):
        self._color_btn.setStyleSheet(
            f"background:{self._color};border:1px solid {theme.DIV_INPUT};border-radius:6px;"
        )

    def _pick_color(self):
        c = QColorDialog.getColor(QColor(self._color), self, _t("Pick embed color"))
        if c.isValid():
            self._color = c.name()
            self._color_hex.setText(self._color)
            self._paint_color_btn()
            self._refresh_preview()

    def _on_hex(self, s):
        s = s.strip()
        if s.startswith("#") and len(s) in (4, 7):
            try:
                QColor(s)
                self._color = s
                self._paint_color_btn()
                self._refresh_preview()
            except Exception:
                pass

    def _pick_file(self):
        p, _ = QFileDialog.getOpenFileName(self, _t("Pick attachment"), "", "All (*)")
        if p:
            self._file = p
            self._file_lbl.setText(os.path.basename(p))

    def _clear_file(self):
        self._file = ""
        self._file_lbl.setText(_t("(no attachment)"))

    def _refresh_preview(self):
        title = self._title_in.text()
        desc = self._desc_in.toPlainText()
        pr = self._preview
        for ch in pr.findChildren(QWidget):
            ch.setParent(None)
            ch.deleteLater()
        pr.setStyleSheet(f"QFrame{{background:{theme.BG_POPUP};border:0;border-radius:6px;}}")
        lay = QHBoxLayout(pr)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        bar = QFrame()
        bar.setFixedWidth(4)
        bar.setStyleSheet(f"background:{self._color};border-top-left-radius:6px;border-bottom-left-radius:6px;")
        lay.addWidget(bar)
        inner = QWidget()
        inner.setStyleSheet("background:transparent;")
        ilay = QVBoxLayout(inner)
        ilay.setContentsMargins(14, 10, 14, 10)
        ilay.setSpacing(6)
        tlbl = _label(title or _t("(no title)"), size=11, bold=True,
                      color=theme.TXT_PRIMARY if title else theme.TXT_FAINT)
        tlbl.setWordWrap(True)
        ilay.addWidget(tlbl)
        dlbl = _label(desc or _t("(no description)"), size=10,
                      color=theme.TXT_NORMAL if desc else theme.TXT_FAINT)
        dlbl.setWordWrap(True)
        ilay.addWidget(dlbl)
        if self._file:
            ilay.addWidget(_label(f"📎 {os.path.basename(self._file)}", size=9))
        lay.addWidget(inner, 1)

    def _on_send(self):
        self._result = {
            "color": self._color,
            "title": self._title_in.text().strip(),
            "description": self._desc_in.toPlainText().strip(),
            "file": self._file or None,
        }
        self.accept()

    def result_payload(self):
        return self._result


class PollComposeDialog(QDialog):

    _EMOJI = ["🇦", "🇧", "🇨", "🇩", "🇪", "🇫", "🇬", "🇭", "🇮", "🇯"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(_t("Create Poll"))
        self.setFixedSize(480, 440)
        self.setStyleSheet(f"QDialog{{background:{theme.BG_CHAT_SOLID};}}")
        self._result = None

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        panel = _panel()
        root.addWidget(panel)
        v = QVBoxLayout(panel)
        v.setContentsMargins(22, 20, 22, 20)
        v.setSpacing(10)

        hdr = QHBoxLayout()
        hdr.addWidget(_label(_t("Create Poll"), size=13, bold=True, color=theme.TXT_PRIMARY))
        hdr.addStretch()
        close = _flat_btn(_t("Close"))
        close.setFixedSize(80, 28)
        close.clicked.connect(self.reject)
        hdr.addWidget(close)
        v.addLayout(hdr)

        v.addWidget(_label(_t("Question")))
        self._q_in = QLineEdit()
        self._q_in.setStyleSheet(_lineedit())
        self._q_in.setFixedHeight(30)
        self._q_in.setPlaceholderText(_t("What should we have for dinner?"))
        self._q_in.textChanged.connect(self._refresh_preview)
        v.addWidget(self._q_in)

        v.addWidget(_label(_t("Options (comma separated — e.g. Pizza, Sushi, Noodles)")))
        self._opts_in = QLineEdit()
        self._opts_in.setStyleSheet(_lineedit())
        self._opts_in.setFixedHeight(30)
        self._opts_in.setPlaceholderText(_t("예, 아니요"))
        self._opts_in.textChanged.connect(self._refresh_preview)
        v.addWidget(self._opts_in)

        v.addSpacing(8)
        v.addWidget(_label(_t("Preview"), bold=True))
        self._preview = QFrame()
        self._preview.setMinimumHeight(170)
        v.addWidget(self._preview)

        row = QHBoxLayout()
        row.addStretch()
        self._send_btn = _flat_btn(_t("Send"), accent=True)
        self._send_btn.setFixedSize(120, 34)
        self._send_btn.clicked.connect(self._on_send)
        row.addWidget(self._send_btn)
        v.addLayout(row)
        v.addStretch()

        self._refresh_preview()

    def _parse_opts(self):
        raw = self._opts_in.text()
        return [p.strip() for p in raw.split(",") if p.strip()][:10]

    def _refresh_preview(self):
        pr = self._preview
        for ch in pr.findChildren(QWidget):
            ch.setParent(None)
            ch.deleteLater()
        pr.setStyleSheet(
            f"QFrame{{background:{theme.BG_POPUP};border:1px solid {theme.GLASS_BORDER};border-radius:8px;}}"
        )
        v = QVBoxLayout(pr)
        v.setContentsMargins(16, 12, 16, 12)
        v.setSpacing(6)
        q = self._q_in.text().strip() or _t("(question goes here)")
        v.addWidget(_label("📊 " + q, size=11, bold=True, color=theme.TXT_PRIMARY))
        opts = self._parse_opts()
        if not opts:
            v.addWidget(_label(_t("(add at least two options)"), size=9))
        else:
            for i, o in enumerate(opts):
                em = self._EMOJI[i] if i < len(self._EMOJI) else f"{i + 1}."
                v.addWidget(_label(f"{em}  {o}", size=10, color=theme.TXT_NORMAL))
        v.addStretch()

    def _on_send(self):
        opts = self._parse_opts()
        if not self._q_in.text().strip() or len(opts) < 2:
            QMessageBox.warning(self, _t("Poll"), _t("Enter a question and at least two options."))
            return
        self._result = {
            "question": self._q_in.text().strip(),
            "options": opts,
            "emoji": self._EMOJI[:len(opts)],
        }
        self.accept()

    def result_payload(self):
        return self._result


def poll_to_message_body(payload):
    lines = [f"**📊 {payload.get('question', '')}**"]
    emoji = payload.get("emoji") or []
    options = payload.get("options") or []
    for i, opt in enumerate(options):
        em = emoji[i] if i < len(emoji) else f"{i + 1}."
        lines.append(f"{em} {opt}")
    return "\n".join(lines)


def embed_to_message_body(payload):
    try:
        color_int = int(str(payload.get("color") or "#5865F2").lstrip("#"), 16)
    except Exception:
        color_int = 0x5865F2
    embed = {"color": color_int}
    if payload.get("title"):
        embed["title"] = payload["title"]
    if payload.get("description"):
        embed["description"] = payload["description"]
    return {"embeds": [embed]}

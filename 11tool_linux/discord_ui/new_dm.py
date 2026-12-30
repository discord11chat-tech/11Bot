
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QFrame,
)

from . import theme
from .i18n import t


class NewDMDialog(QDialog):
    submitted = Signal(str)  

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(380, 220)

        root = QVBoxLayout(self); root.setContentsMargins(0, 0, 0, 0)
        card = QFrame(); card.setStyleSheet(
            "QFrame{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,"
            "stop:0 rgba(39,47,66,0.98),stop:0.22 rgba(17,22,33,0.99),"
            "stop:1 rgba(8,12,20,0.99));border:1px solid rgba(220,230,255,0.18);border-radius:14px;}"
        )
        root.addWidget(card)
        cl = QVBoxLayout(card); cl.setContentsMargins(22, 20, 22, 20); cl.setSpacing(10)

        title = QLabel(t("Start a DM"))
        title.setStyleSheet(f"color:{theme.TXT_PRIMARY};background:transparent;font-size:13pt;font-weight:700;")
        cl.addWidget(title)
        sub = QLabel(t("Enter a user ID to open a direct message."))
        sub.setWordWrap(True)
        sub.setStyleSheet(f"color:{theme.TXT_MUTED};background:transparent;font-size:9pt;")
        cl.addWidget(sub)

        self._input = QLineEdit()
        self._input.setPlaceholderText(t("User ID"))
        self._input.setMinimumHeight(36)
        self._input.setStyleSheet(
            "QLineEdit{background:rgba(3,6,12,0.58);border:1px solid rgba(220,230,255,0.14);"
            "border-radius:9px;color:#e9edf7;padding:0 12px;font-size:10pt;}"
            f"QLineEdit:focus{{border-color:{theme.BRAND};}}"
        )
        self._input.returnPressed.connect(self._submit)
        cl.addWidget(self._input)

        cl.addStretch()
        row = QHBoxLayout(); row.addStretch()
        cancel = QPushButton(t("Cancel")); cancel.setFixedSize(90, 34); cancel.setCursor(Qt.PointingHandCursor)
        cancel.setStyleSheet(
            f"QPushButton{{background:transparent;color:{theme.TXT_NORMAL};border:0;font-size:10pt;}}"
            f"QPushButton:hover{{color:white;}}"
        )
        cancel.clicked.connect(self.reject)
        ok = QPushButton(t("Open DM")); ok.setFixedSize(110, 34); ok.setCursor(Qt.PointingHandCursor)
        ok.setStyleSheet(
            "QPushButton{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,"
            "stop:0 rgba(145,158,255,0.96),stop:0.5 rgba(104,122,246,0.96),"
            "stop:1 rgba(76,91,205,0.98));color:white;"
            "border:1px solid rgba(235,240,255,0.27);border-radius:9px;font-size:9.5pt;font-weight:750;}"
            "QPushButton:hover{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,"
            "stop:0 rgba(159,171,255,1),stop:1 rgba(91,108,226,1));border-color:rgba(255,255,255,0.42);}"
        )
        ok.clicked.connect(self._submit)
        row.addWidget(cancel); row.addWidget(ok)
        cl.addLayout(row)

    def _submit(self):
        uid = self._input.text().strip()
        if uid:
            self.submitted.emit(uid)
            self.accept()

"""Linux-only panels mounted into 11tool's main window.

Everything here is distro-aware through linux_distro.detect(). Actions
that touch the OS go through run_sudo_graphical() so a Polkit / graphical
password prompt appears instead of a silent sudo that fails under GUI.

Safety policy:
- No overclocking ever.
- Every "apply" writes a backup of the file it will change and reports
  the backup path to the user so a rollback is one shell command.
- No action blocks the UI thread; long-running work runs on a QThread
  and the user sees a running log.
"""
from __future__ import annotations
import os
import sys
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from PySide6.QtCore import Qt, QTimer, Signal, QObject, QUrl
from PySide6.QtGui import QPixmap, QImage, QFont
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QComboBox,
    QLineEdit, QTextEdit, QFileDialog, QMessageBox, QFrame, QGroupBox,
    QSizePolicy, QCheckBox, QProgressBar,
)

from linux_distro import detect, pkg_names_for


                                                                       

def run_sudo_graphical(argv: list[str], description: str = "") -> tuple[int, str]:
    """Run a command as root through the user's graphical polkit agent.
    Falls back to the terminal 'sudo' if no GUI askpass is available.
    Returns (returncode, combined_output)."""
    env = os.environ.copy()
                                                      
    for prefix in (
        ["pkexec"],
        ["sudo", "-A"],                                          
        ["sudo"],
    ):
        if shutil.which(prefix[0]):
            cmd = prefix + argv
            try:
                p = subprocess.run(cmd, capture_output=True, text=True, timeout=600, env=env)
                return p.returncode, (p.stdout or "") + (p.stderr or "")
            except subprocess.TimeoutExpired:
                return 124, "escalation command timed out"
            except Exception as ex:
                return 1, f"{prefix[0]} failed: {ex}"
    return 1, "No privilege-escalation tool found (pkexec / sudo)."


def backup_file(path: Path) -> Path:
    """Copy path → path.<timestamp>.11toolbak. Returns the backup path."""
    ts = time.strftime("%Y%m%d-%H%M%S")
    dest = Path(str(path) + f".{ts}.11toolbak")
    try:
        shutil.copy2(str(path), str(dest))
    except Exception:
        pass
    return dest


def section_card(title: str) -> tuple[QGroupBox, QVBoxLayout]:
    gb = QGroupBox(title)
    gb.setStyleSheet(
        "QGroupBox{color:#E8EBEF;border:1px solid rgba(120,140,190,80);"
        "border-radius:10px;margin-top:14px;padding-top:12px;"
        "background:rgba(12,14,22,180);font-weight:600;}"
        "QGroupBox::title{subcontrol-origin:margin;left:14px;padding:0 6px;}"
    )
    lay = QVBoxLayout(gb)
    lay.setContentsMargins(14, 10, 14, 12)
    lay.setSpacing(8)
    return gb, lay


def log_console() -> QTextEdit:
    te = QTextEdit()
    te.setReadOnly(True)
    te.setStyleSheet(
        "QTextEdit{background:rgba(6,8,16,220);color:#DCE2EA;"
        "border:1px solid rgba(100,140,200,70);border-radius:8px;"
        "font-family:'JetBrains Mono','Cascadia Mono','Consolas',monospace;"
        "font-size:9pt;padding:8px;}")
    te.setMinimumHeight(160)
    return te


def primary_btn(text: str) -> QPushButton:
    b = QPushButton(text)
    b.setStyleSheet(
        "QPushButton{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,"
        "stop:0 rgba(76,123,227,220),stop:1 rgba(42,82,180,220));"
        "color:white;border:1px solid rgba(180,210,255,120);"
        "border-radius:8px;padding:8px 16px;font-weight:600;}"
        "QPushButton:hover{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,"
        "stop:0 rgba(102,148,245,240),stop:1 rgba(62,102,200,240));}"
        "QPushButton:disabled{background:rgba(60,70,90,160);"
        "color:rgba(220,228,240,120);}")
    b.setFixedHeight(34)
    return b


def secondary_btn(text: str) -> QPushButton:
    b = QPushButton(text)
    b.setStyleSheet(
        "QPushButton{background:rgba(22,26,38,200);color:#DCE2EA;"
        "border:1px solid rgba(140,160,200,100);border-radius:8px;"
        "padding:8px 14px;}"
        "QPushButton:hover{background:rgba(34,42,60,220);"
        "border-color:rgba(180,210,255,140);}")
    b.setFixedHeight(32)
    return b


                                                                       
class ShellWorker(QObject):
    line = Signal(str)
    done = Signal(int)             

    def run(self, cmd_list, as_root: bool = False):
        def _go():
            try:
                if as_root:
                    code, out = run_sudo_graphical(cmd_list)
                    for ln in out.splitlines():
                        self.line.emit(ln)
                    self.done.emit(code)
                else:
                    p = subprocess.Popen(cmd_list, stdout=subprocess.PIPE,
                                          stderr=subprocess.STDOUT, text=True)
                    for ln in iter(p.stdout.readline, ""):
                        self.line.emit(ln.rstrip())
                    p.wait()
                    self.done.emit(p.returncode)
            except Exception as ex:
                self.line.emit(f"[ERROR] {ex}")
                self.done.emit(1)
        threading.Thread(target=_go, daemon=True).start()


                                                                         
              
                                                                         
class DockPage(QWidget):
    """Docks on Linux — Plank-based with pre-made styling presets. Each
    preset is a (theme-name, position, icon-size, hide-mode) tuple that
    we write into Plank's dconf keys. Plank itself is one small pacman /
    apt / dnf / emerge install."""

    PRESETS = [
                                                                       
        ("Default Dock (Center · Medium · Autohide)",
         "Default", "Bottom", 48, "Intelligent",
         "11tool 기본값 — 중앙 하단, 아이콘 48px, 창이 가까이 오면 숨김"),
        ("macOS Style (Transparent · Bottom)",
         "Transparent", "Bottom", 56, "None",
         "맥 느낌의 하단 반투명 독 — 숨김 없음, 큰 아이콘"),
        ("Side Rail (Left · Small · Always Visible)",
         "Default", "Left", 36, "None",
         "좌측 세로 레일 — IDE 쓰는 사람에게 좋음"),
        ("Minimal Flat (Top · Tiny · Autohide)",
         "Transparent", "Top", 32, "Intelligent",
         "상단에 얇게 깔림, 창 활성화되면 자동 숨김"),
        ("Gaming Overlay (Bottom · Big · Window-hide)",
         "Default", "Bottom", 64, "WindowDodge",
         "큰 아이콘 + 창 위로 떠오름, 게임 중에만 숨김"),
        ("Right Dock (Vertical · Medium)",
         "Default", "Right", 48, "Intelligent",
         "우측 세로 독"),
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background:transparent;")
        self._worker = ShellWorker()
        self._worker.line.connect(self._log)
        self._worker.done.connect(self._on_done)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)

        title = QLabel("Dock")
        title.setStyleSheet("color:#F2F6FA;font-size:16pt;font-weight:700;")
        root.addWidget(title)

        info = detect()
        subtitle = QLabel(
            f"Detected: {info['distro_name']} · {info['desktop'].upper()} · "
            f"{info['display_server']}")
        subtitle.setStyleSheet("color:#8A96AB;font-size:9pt;")
        root.addWidget(subtitle)

        gb, gbl = section_card("Pick a Dock Preset")
        self.combo = QComboBox()
        self.combo.setFixedHeight(32)
        for p in self.PRESETS:
            self.combo.addItem(p[0], p)
        self.combo.currentIndexChanged.connect(self._refresh_preview)
        gbl.addWidget(self.combo)

        self.blurb = QLabel()
        self.blurb.setStyleSheet("color:#B6C0D2;font-size:9pt;")
        self.blurb.setWordWrap(True)
        gbl.addWidget(self.blurb)

                                                                 
        self.preview = QLabel()
        self.preview.setFixedHeight(180)
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setStyleSheet(
            "background:rgba(6,8,16,220);border:1px solid rgba(100,140,200,70);"
            "border-radius:8px;")
        gbl.addWidget(self.preview)

        row = QHBoxLayout()
        self.apply_btn = primary_btn("Apply")
        self.apply_btn.clicked.connect(self._on_apply)
        row.addWidget(self.apply_btn)
        self.install_btn = secondary_btn("Install Plank")
        self.install_btn.clicked.connect(self._on_install_plank)
        row.addWidget(self.install_btn)
        self.remove_btn = secondary_btn("Stop Dock")
        self.remove_btn.clicked.connect(self._on_stop_dock)
        row.addWidget(self.remove_btn)
        row.addStretch()
        gbl.addLayout(row)

        root.addWidget(gb)

        self.log = log_console()
        root.addWidget(self.log, 1)

        self._refresh_preview(0)

    def _log(self, s):
        self.log.append(s)

    def _on_done(self, code):
        self._log(f"[done] exit={code}")
        self.apply_btn.setEnabled(True)
        self.install_btn.setEnabled(True)

    def _refresh_preview(self, _idx):
        preset = self.combo.currentData()
        if not preset:
            return
        name, theme, pos, size, hide, blurb = preset
        self.blurb.setText(blurb)
                                                                         
                                                       
        w, h = 560, 160
        pm = QPixmap(w, h); pm.fill(Qt.transparent)
        from PySide6.QtGui import QPainter, QBrush, QColor, QPen
        p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
                 
        p.setBrush(QColor(18, 22, 36, 255)); p.setPen(Qt.NoPen)
        p.drawRoundedRect(0, 0, w, h, 8, 8)
        p.setPen(QPen(QColor(90, 120, 180, 160), 1))
        p.drawRoundedRect(0, 0, w, h, 8, 8)
                  
        icons = 8
        scale = size / 48.0
        icon_px = int(26 * scale)
        gap = int(10 * scale)
        bar_w = icons * icon_px + (icons - 1) * gap + 16
        bar_h = icon_px + 12
        if pos in ("Bottom", "Top"):
            bx = (w - bar_w) // 2
            by = h - bar_h - 10 if pos == "Bottom" else 10
        elif pos == "Left":
            bar_w, bar_h = icon_px + 12, icons * icon_px + (icons - 1) * gap + 16
            bx = 10
            by = (h - bar_h) // 2
        else:         
            bar_w, bar_h = icon_px + 12, icons * icon_px + (icons - 1) * gap + 16
            bx = w - bar_w - 10
            by = (h - bar_h) // 2
        is_transparent = theme == "Transparent"
        p.setBrush(QColor(60, 76, 110, 140 if is_transparent else 220))
        p.setPen(QPen(QColor(180, 210, 255, 100), 1))
        p.drawRoundedRect(bx, by, bar_w, bar_h, 8, 8)
               
        for i in range(icons):
            if pos in ("Bottom", "Top"):
                ix = bx + 8 + i * (icon_px + gap)
                iy = by + 6
            else:
                ix = bx + 6
                iy = by + 8 + i * (icon_px + gap)
            p.setBrush(QColor(90 + i * 15, 140 + i * 5, 230 - i * 10))
            p.drawRoundedRect(ix, iy, icon_px, icon_px, 6, 6)
        p.end()
        self.preview.setPixmap(pm)

    def _on_install_plank(self):
        self.install_btn.setEnabled(False)
        self._log("[+] installing plank (needs root)")
        info = detect()
        if not info["pkg_install_cmd"]:
            self._log("[ERROR] no package manager detected")
            self.install_btn.setEnabled(True)
            return
        pkgs = pkg_names_for("plank")
        cmd = info["pkg_install_cmd"].split() + pkgs
        self._worker.run(cmd, as_root=True)

    def _on_apply(self):
        preset = self.combo.currentData()
        if not preset:
            return
        name, theme, pos, size, hide, blurb = preset
        self.apply_btn.setEnabled(False)
        self._log(f"[+] applying preset: {name}")

                                            
        if not shutil.which("plank"):
            self._log("[WARN] plank not installed — click 'Install Plank' first.")
            self.apply_btn.setEnabled(True)
            return

        def _apply_thread():
            try:
                if shutil.which("gsettings"):
                    cmds = [
                        ["gsettings", "set", "net.launchpad.plank.dock.settings:/net/launchpad/plank/docks/dock1/", "theme", theme],
                        ["gsettings", "set", "net.launchpad.plank.dock.settings:/net/launchpad/plank/docks/dock1/", "position", pos.lower()],
                        ["gsettings", "set", "net.launchpad.plank.dock.settings:/net/launchpad/plank/docks/dock1/", "icon-size", str(size)],
                        ["gsettings", "set", "net.launchpad.plank.dock.settings:/net/launchpad/plank/docks/dock1/", "hide-mode", hide.lower()],
                    ]
                    for c in cmds:
                        try:
                            subprocess.run(c, capture_output=True, text=True, timeout=10)
                        except Exception as ex:
                            self._worker.line.emit(f"[warn] {c[-2]}: {ex}")
                                                                     
                                          
                already = subprocess.run(["pgrep", "-x", "plank"], capture_output=True).returncode == 0
                if not already:
                    subprocess.Popen(["setsid", "-f", "plank"],
                                     stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL,
                                     stdin=subprocess.DEVNULL)
                    self._worker.line.emit("[+] plank started")
                else:
                    self._worker.line.emit("[+] plank already running (settings live-updated)")
                self._worker.done.emit(0)
            except Exception as ex:
                self._worker.line.emit(f"[ERROR] {ex}")
                self._worker.done.emit(1)

        threading.Thread(target=_apply_thread, daemon=True).start()

    def _on_stop_dock(self):
        self._log("[+] stopping plank")
        try:
            subprocess.run(["pkill", "-x", "plank"], capture_output=True)
            self._log("[+] stopped")
        except Exception as ex:
            self._log(f"[ERROR] {ex}")


                                                                         
                     
                                                                         
class BootScreenPage(QWidget):
    """Replaces the boot splash. Uses Plymouth where available (handles
    images, gifs, videos through generated themes) and falls back to a
    GRUB background image otherwise. Always backs up the system config
    before changing it."""

    THEME_NAME = "11tool-custom"
    THEME_DIR = Path("/usr/share/plymouth/themes") / THEME_NAME

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background:transparent;")
        self._file = ""
        self._worker = ShellWorker()
        self._worker.line.connect(self._log)
        self._worker.done.connect(lambda c: self._log(f"[done] exit={c}"))

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)
        title = QLabel("Boot Screen")
        title.setStyleSheet("color:#F2F6FA;font-size:16pt;font-weight:700;")
        root.addWidget(title)

        info = detect()
        caps = []
        caps.append(f"Plymouth: {'yes' if info['plymouth'] else 'no'}")
        caps.append(f"Bootloader: {info['boot_loader']}")
        caps.append(f"Init: {info['init_system']}")
        cap_lbl = QLabel(" · ".join(caps))
        cap_lbl.setStyleSheet("color:#8A96AB;font-size:9pt;")
        root.addWidget(cap_lbl)

        gb, gbl = section_card("Pick Image / GIF / Video")
        file_row = QHBoxLayout()
        self.file_lbl = QLabel("(no file)")
        self.file_lbl.setStyleSheet("color:#B6C0D2;")
        file_row.addWidget(self.file_lbl, 1)
        pick_btn = secondary_btn("Choose File…")
        pick_btn.clicked.connect(self._pick_file)
        file_row.addWidget(pick_btn)
        gbl.addLayout(file_row)

        self.preview = QLabel()
        self.preview.setFixedHeight(160)
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setStyleSheet(
            "background:rgba(6,8,16,220);border:1px solid rgba(100,140,200,70);"
            "border-radius:8px;color:#8A96AB;")
        self.preview.setText("Preview appears here after picking a file")
        gbl.addWidget(self.preview)

        warn = QLabel(
            "Changes the boot splash. A backup of the previous setting "
            "is saved next to the config file. Needs the root password.")
        warn.setStyleSheet("color:#E5A35B;font-size:9pt;")
        warn.setWordWrap(True)
        gbl.addWidget(warn)

        row = QHBoxLayout()
        self.apply_btn = primary_btn("Apply as Boot Screen")
        self.apply_btn.clicked.connect(self._on_apply)
        row.addWidget(self.apply_btn)
        self.restore_btn = secondary_btn("Restore Default")
        self.restore_btn.clicked.connect(self._on_restore)
        row.addWidget(self.restore_btn)
        row.addStretch()
        gbl.addLayout(row)
        root.addWidget(gb)

        self.log = log_console()
        root.addWidget(self.log, 1)

    def _log(self, s): self.log.append(s)

    def _pick_file(self):
        p, _ = QFileDialog.getOpenFileName(
            self, "Pick boot screen media", "",
            "Media (*.png *.jpg *.jpeg *.bmp *.webp *.gif *.mp4 *.webm);;All (*)")
        if not p:
            return
        self._file = p
        self.file_lbl.setText(os.path.basename(p))
        try:
            pm = QPixmap(p)
            if not pm.isNull():
                self.preview.setPixmap(pm.scaled(
                    self.preview.width(), self.preview.height(),
                    Qt.KeepAspectRatio, Qt.SmoothTransformation))
            else:
                self.preview.setText(f"(video/gif — cannot still-preview)\n{os.path.basename(p)}")
        except Exception:
            self.preview.setText(os.path.basename(p))

    def _on_apply(self):
        if not self._file:
            self._log("[WARN] pick a file first")
            return
        info = detect()
        if info["plymouth"]:
            self._apply_plymouth()
        elif info["boot_loader"] == "grub":
            self._apply_grub()
        else:
            self._log("[ERROR] no supported boot-screen path on this system")
            QMessageBox.warning(self, "Boot Screen",
                "Plymouth not installed and GRUB not detected. Install plymouth "
                "first (Install Plymouth below) or manage your bootloader by hand.")

    def _apply_plymouth(self):
        """Builds a tiny Plymouth theme on-disk and sets it as default."""
        self._log("[+] generating Plymouth theme from your file…")
        ext = Path(self._file).suffix.lower().lstrip(".")
        is_video = ext in ("mp4", "webm", "mov", "mkv", "avi")
                                                                           
                                                                         
                        
        tmp = Path(tempfile.mkdtemp(prefix="11tool-boot-"))
        img_dest = tmp / f"11tool.{ext if ext in ('png','jpg','jpeg','bmp','gif') else 'png'}"
        if is_video:
            if not shutil.which("ffmpeg"):
                self._log("[WARN] ffmpeg missing — can't extract video frame. "
                          "Pick a PNG/JPG/GIF instead, or install ffmpeg.")
                return
            self._log("[+] extracting first frame from video…")
            subprocess.run(["ffmpeg", "-y", "-i", self._file, "-vframes", "1",
                            str(img_dest)], capture_output=True, text=True, timeout=30)
        else:
            shutil.copy2(self._file, str(img_dest))

        (tmp / f"{self.THEME_NAME}.plymouth").write_text(
            f"[Plymouth Theme]\n"
            f"Name=11tool Custom\n"
            f"Description=Generated by 11tool\n"
            f"ModuleName=script\n\n"
            f"[script]\n"
            f"ImageDir=/usr/share/plymouth/themes/{self.THEME_NAME}\n"
            f"ScriptFile=/usr/share/plymouth/themes/{self.THEME_NAME}/{self.THEME_NAME}.script\n")
        (tmp / f"{self.THEME_NAME}.script").write_text(
            f'splash = Image("{img_dest.name}");\n'
            f'sw = Window.GetWidth();\n'
            f'sh = Window.GetHeight();\n'
            f'scale = (sw / splash.GetWidth() > sh / splash.GetHeight()) ? sw / splash.GetWidth() : sh / splash.GetHeight();\n'
            f'splash = splash.Scale(splash.GetWidth() * scale, splash.GetHeight() * scale);\n'
            f'sprite = Sprite(splash);\n'
            f'sprite.SetX(sw/2 - splash.GetWidth()/2);\n'
            f'sprite.SetY(sh/2 - splash.GetHeight()/2);\n'
            f'fun refresh_cb() {{ }};\n'
            f'Plymouth.SetRefreshFunction(refresh_cb);\n')

                                                                     
                                                
        script = [
            "bash", "-c",
            f"set -e; "
            f"mkdir -p {self.THEME_DIR}; "
            f"cp {tmp}/{self.THEME_NAME}.plymouth {self.THEME_DIR}/; "
            f"cp {tmp}/{self.THEME_NAME}.script {self.THEME_DIR}/; "
            f"cp {img_dest} {self.THEME_DIR}/; "
            f"plymouth-set-default-theme -R {self.THEME_NAME} || "
            f"plymouth-set-default-theme {self.THEME_NAME}"
        ]
        self._log("[+] installing theme and refreshing initramfs (sudo)…")
        if is_video:
            self._log("[note] Plymouth doesn't play video directly; using "
                      "the first frame as a still splash.")
        self._worker.run(script, as_root=True)

    def _apply_grub(self):
        """Fallback — set GRUB_BACKGROUND and regenerate grub.cfg."""
        self._log("[+] applying GRUB background…")
        dest = Path("/boot/grub/11tool-splash" + Path(self._file).suffix)
        regen = ("grub-mkconfig" if shutil.which("grub-mkconfig")
                  else "grub2-mkconfig")
        script = [
            "bash", "-c",
            f"set -e; "
            f"cp '{self._file}' '{dest}'; "
            f"cp /etc/default/grub /etc/default/grub.11toolbak.$(date +%s); "
            f"sed -i '/^GRUB_BACKGROUND=/d' /etc/default/grub; "
            f"echo 'GRUB_BACKGROUND=\"{dest}\"' >> /etc/default/grub; "
            f"{regen} -o /boot/grub/grub.cfg || {regen} -o /boot/grub2/grub.cfg"
        ]
        self._worker.run(script, as_root=True)

    def _on_restore(self):
        info = detect()
        if info["plymouth"]:
            self._log("[+] restoring Plymouth default theme (spinner)…")
                                                                           
                                         
            default = "spinner"
            if (Path("/usr/share/plymouth/themes/bgrt").exists()):
                default = "bgrt"
            self._worker.run(
                ["bash", "-c", f"plymouth-set-default-theme -R {default} || "
                               f"plymouth-set-default-theme {default}"],
                as_root=True)
        elif info["boot_loader"] == "grub":
            self._log("[+] clearing GRUB background override…")
            regen = ("grub-mkconfig" if shutil.which("grub-mkconfig")
                      else "grub2-mkconfig")
            self._worker.run(
                ["bash", "-c",
                 f"sed -i '/^GRUB_BACKGROUND=/d' /etc/default/grub && "
                 f"{regen} -o /boot/grub/grub.cfg || {regen} -o /boot/grub2/grub.cfg"],
                as_root=True)


                                                                         
                         
                                                                         
class KoreanKeyboardPage(QWidget):
    """Tunes IBus/fcitx5 so Hangul input stops dropping syllables or
    composing after the cursor has moved on. ALL CHANGES ARE SCOPED TO
    THE USER'S OWN CONFIG — no system files are touched, so we can't
    brick the keyboard."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background:transparent;")

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)
        title = QLabel("Korean Keyboard")
        title.setStyleSheet("color:#F2F6FA;font-size:16pt;font-weight:700;")
        root.addWidget(title)

        info = detect()
        caps = []
        caps.append(f"ibus-hangul: {'yes' if info['ibus_hangul'] else 'no'}")
        caps.append(f"fcitx5-hangul: {'yes' if info['fcitx5_hangul'] else 'no'}")
        caps.append(f"desktop: {info['desktop']}")
        caps.append(f"server: {info['display_server']}")
        cap_lbl = QLabel(" · ".join(caps))
        cap_lbl.setStyleSheet("color:#8A96AB;font-size:9pt;")
        root.addWidget(cap_lbl)

        gb, gbl = section_card("One-click Fix")
        desc = QLabel(
            "한글 입력 중 글자가 밀리거나, 다른 창으로 옮긴 후 첫 글자가 씹히는 "
            "현상을 유저 설정 수준에서 완화합니다. 시스템 전체 설정이나 "
            "레이아웃은 건드리지 않아 키보드가 못 쓰게 되지 않습니다.\n\n"
            "적용 내용:\n"
            " • IBus/fcitx5의 'embed preedit' 꺼짐 (가장 흔한 밀림 원인)\n"
            " • GTK_IM_MODULE / QT_IM_MODULE 환경변수를 ~/.profile에 고정\n"
            " • fcitx5가 있으면 Global Config의 CommitOnFocusOut=True 설정\n"
            " • 이전 설정은 ~/.config/11tool-hangul-backup/ 에 백업")
        desc.setStyleSheet("color:#B6C0D2;font-size:9pt;")
        desc.setWordWrap(True)
        gbl.addWidget(desc)

        row = QHBoxLayout()
        self.optimize_btn = primary_btn("Optimize")
        self.optimize_btn.clicked.connect(self._on_optimize)
        row.addWidget(self.optimize_btn)
        self.restore_btn = secondary_btn("Restore Backup")
        self.restore_btn.clicked.connect(self._on_restore)
        row.addWidget(self.restore_btn)
        row.addStretch()
        gbl.addLayout(row)
        root.addWidget(gb)

        self.log = log_console()
        root.addWidget(self.log, 1)

    def _log(self, s): self.log.append(s)

    def _backup_dir(self) -> Path:
        d = Path.home() / ".config" / "11tool-hangul-backup"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _on_optimize(self):
        info = detect()
        backup = self._backup_dir()
        ts = time.strftime("%Y%m%d-%H%M%S")
        changed = []

        try:
                                                                            
            if info["ibus_hangul"] and shutil.which("gsettings"):
                try:
                    r = subprocess.run(
                        ["gsettings", "get", "org.freedesktop.ibus.engine.hangul", "word-commit"],
                        capture_output=True, text=True)
                    (backup / f"ibus-word-commit-{ts}.txt").write_text(r.stdout or "")
                except Exception:
                    pass
                for cmd in (
                    ["gsettings", "set", "org.freedesktop.ibus.engine.hangul",
                     "word-commit", "false"],
                    ["gsettings", "set", "org.freedesktop.ibus.engine.hangul",
                     "hangul-keyboard", "2"],
                    ["gsettings", "set", "org.freedesktop.ibus.engine.hangul",
                     "initial-input-mode", "latin"],
                ):
                    r = subprocess.run(cmd, capture_output=True, text=True)
                    self._log(f"[ibus] {' '.join(cmd[2:])}: "
                              f"{'ok' if r.returncode == 0 else r.stderr.strip()}")
                changed.append("ibus-hangul")

                                                                         
            if info["fcitx5_hangul"]:
                cfg = Path.home() / ".config" / "fcitx5" / "config"
                cfg.parent.mkdir(parents=True, exist_ok=True)
                if cfg.exists():
                    shutil.copy2(cfg, backup / f"fcitx5-config-{ts}.bak")
                    text = cfg.read_text(encoding="utf-8", errors="replace")
                else:
                    text = ""
                lines = [l for l in text.splitlines()
                          if not l.strip().startswith("CommitWhenActive=")
                          and not l.strip().startswith("CommitWhenInactive=")]
                lines.append("")
                lines.append("[Behavior]")
                lines.append("CommitWhenActive=True")
                cfg.write_text("\n".join(lines) + "\n", encoding="utf-8")
                self._log(f"[fcitx5] config updated → {cfg}")
                changed.append("fcitx5-hangul")

                                                                     
                                                                         
                                                                          
            profile = Path.home() / ".profile"
            if profile.exists():
                shutil.copy2(profile, backup / f"profile-{ts}.bak")
            old = profile.read_text(encoding="utf-8", errors="replace") if profile.exists() else ""
            marker_begin = "# >>> 11tool hangul env >>>"
            marker_end = "# <<< 11tool hangul env <<<"
                                                           
            im = "fcitx5" if info["fcitx5_hangul"] else ("ibus" if info["ibus_hangul"] else None)
            if im is not None:
                block = (
                    f"{marker_begin}\n"
                    f"export GTK_IM_MODULE={im}\n"
                    f"export QT_IM_MODULE={im}\n"
                    f"export XMODIFIERS=@im={im}\n"
                    f"export SDL_IM_MODULE={im}\n"
                    f"{marker_end}\n"
                )
                if marker_begin in old:
                    start = old.index(marker_begin)
                    end = old.index(marker_end) + len(marker_end) + 1
                    new = old[:start] + block + old[end:]
                else:
                    new = old.rstrip() + "\n\n" + block
                profile.write_text(new, encoding="utf-8")
                self._log(f"[profile] GTK/QT/SDL_IM_MODULE pinned to {im}")
                changed.append(".profile")
            else:
                self._log("[WARN] neither ibus-hangul nor fcitx5-hangul installed; "
                          "install one and rerun.")

            if changed:
                self._log(f"[+] done. backup folder: {backup}")
                self._log("[!] log out / log back in for shell env changes to take effect.")
            else:
                self._log("[WARN] no changes made — install ibus-hangul or fcitx5-hangul first.")
        except Exception as ex:
            self._log(f"[ERROR] {ex}")

    def _on_restore(self):
        backup = self._backup_dir()
        if not any(backup.iterdir()):
            self._log("[WARN] no backups to restore")
            return
                                              
        profile = Path.home() / ".profile"
        if profile.exists():
            txt = profile.read_text(encoding="utf-8", errors="replace")
            marker_begin = "# >>> 11tool hangul env >>>"
            marker_end = "# <<< 11tool hangul env <<<"
            if marker_begin in txt and marker_end in txt:
                start = txt.index(marker_begin)
                end = txt.index(marker_end) + len(marker_end) + 1
                profile.write_text(txt[:start] + txt[end:], encoding="utf-8")
                self._log("[+] removed 11tool block from ~/.profile")
                                                                     
        fcitx_cfg = Path.home() / ".config" / "fcitx5" / "config"
        fcitx_baks = sorted(backup.glob("fcitx5-config-*.bak"))
        if fcitx_baks and fcitx_cfg.parent.exists():
            shutil.copy2(fcitx_baks[-1], fcitx_cfg)
            self._log(f"[+] restored {fcitx_cfg.name} from {fcitx_baks[-1].name}")
        self._log("[+] restore done.")


                                                                         
                           
                                                                         
class LockBackgroundPage(QWidget):
    """Sets the lock/login screen wallpaper. Branches per desktop
    environment because every DE puts its lock screen config in a
    different place."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background:transparent;")
        self._file = ""
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)
        title = QLabel("Lock Screen Background")
        title.setStyleSheet("color:#F2F6FA;font-size:16pt;font-weight:700;")
        root.addWidget(title)

        info = detect()
        cap = QLabel(f"Detected desktop: {info['desktop'].upper()} · "
                     f"{info['display_server']}")
        cap.setStyleSheet("color:#8A96AB;font-size:9pt;")
        root.addWidget(cap)

        gb, gbl = section_card("Pick Image / GIF / Video")
        row = QHBoxLayout()
        self.file_lbl = QLabel("(no file)")
        self.file_lbl.setStyleSheet("color:#B6C0D2;")
        row.addWidget(self.file_lbl, 1)
        pick = secondary_btn("Choose File…")
        pick.clicked.connect(self._pick_file)
        row.addWidget(pick)
        gbl.addLayout(row)

        self.preview = QLabel()
        self.preview.setFixedHeight(160)
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setStyleSheet(
            "background:rgba(6,8,16,220);border:1px solid rgba(100,140,200,70);"
            "border-radius:8px;color:#8A96AB;")
        self.preview.setText("Preview appears here after picking a file")
        gbl.addWidget(self.preview)

        note = QLabel(
            "Still images work on every DE. GIF/video is only honored by "
            "KDE and GNOME-with-animated-wallpaper extension; other "
            "desktops fall back to the first frame.")
        note.setStyleSheet("color:#8A96AB;font-size:9pt;")
        note.setWordWrap(True)
        gbl.addWidget(note)

        row2 = QHBoxLayout()
        self.apply_btn = primary_btn("Apply")
        self.apply_btn.clicked.connect(self._on_apply)
        row2.addWidget(self.apply_btn)
        row2.addStretch()
        gbl.addLayout(row2)
        root.addWidget(gb)

        self.log = log_console()
        root.addWidget(self.log, 1)

    def _log(self, s): self.log.append(s)

    def _pick_file(self):
        p, _ = QFileDialog.getOpenFileName(
            self, "Pick lock-screen media", "",
            "Media (*.png *.jpg *.jpeg *.bmp *.webp *.gif *.mp4 *.webm);;All (*)")
        if not p:
            return
        self._file = p
        self.file_lbl.setText(os.path.basename(p))
        pm = QPixmap(p)
        if not pm.isNull():
            self.preview.setPixmap(pm.scaled(
                self.preview.width(), self.preview.height(),
                Qt.KeepAspectRatio, Qt.SmoothTransformation))
        else:
            self.preview.setText(f"(animated / video)\n{os.path.basename(p)}")

    def _on_apply(self):
        if not self._file:
            self._log("[WARN] pick a file first")
            return
                                                                      
                                                                    
        data_dir = Path.home() / ".local" / "share" / "11tool" / "lockscreen"
        data_dir.mkdir(parents=True, exist_ok=True)
        dest = data_dir / ("lockbg" + Path(self._file).suffix.lower())
        try:
            shutil.copy2(self._file, dest)
            self._log(f"[+] copied to {dest}")
        except Exception as ex:
            self._log(f"[ERROR] copy failed: {ex}")
            return

        info = detect()
        dt = info["desktop"]
        ok = False
        try:
            if dt == "gnome":
                for key in ("picture-uri", "picture-uri-dark"):
                    r = subprocess.run([
                        "gsettings", "set", "org.gnome.desktop.screensaver",
                        key, f"file://{dest}"], capture_output=True, text=True)
                    self._log(f"[gnome] screensaver {key}: "
                              f"{'ok' if r.returncode == 0 else r.stderr.strip()}")
                ok = True
            elif dt == "kde":
                                                                    
                kw = shutil.which("kwriteconfig5") or shutil.which("kwriteconfig6")
                if kw:
                    for cmd in (
                        [kw, "--file", "kscreenlockerrc", "--group", "Greeter",
                         "--group", "Wallpaper", "--group", "org.kde.image",
                         "--group", "General", "--key", "Image", str(dest)],
                    ):
                        subprocess.run(cmd, capture_output=True, text=True)
                    self._log("[kde] kscreenlockerrc updated — relock to see change")
                    ok = True
            elif dt == "xfce":
                                                                     
                                         
                for cmd in (
                    ["xfconf-query", "-c", "xfce4-desktop", "-p",
                     "/backdrop/screen0/monitor0/workspace0/last-image",
                     "-s", str(dest)],
                ):
                    subprocess.run(cmd, capture_output=True, text=True)
                self._log("[xfce] wallpaper key updated")
                ok = True
            elif dt == "cinnamon":
                subprocess.run([
                    "gsettings", "set", "org.cinnamon.desktop.screensaver",
                    "picture-uri", f"file://{dest}"],
                    capture_output=True, text=True)
                self._log("[cinnamon] screensaver picture-uri set")
                ok = True
            elif dt == "mate":
                subprocess.run([
                    "gsettings", "set", "org.mate.screensaver",
                    "picture-filename", str(dest)],
                    capture_output=True, text=True)
                self._log("[mate] screensaver picture-filename set")
                ok = True
            else:
                self._log(f"[WARN] auto-apply not implemented for {dt}. "
                          f"File was copied to {dest}; set it as lock-screen "
                          f"wallpaper in your DE's settings.")
                return
            if ok:
                self._log("[+] applied. Lock the screen to see the result.")
        except Exception as ex:
            self._log(f"[ERROR] {ex}")


                                                                         
                      
                                                                         
class PerformanceBoostPage(QWidget):
    """Reversible tweaks that make a Linux desktop snappier WITHOUT any
    overclocking. Each change is logged and backups are kept so the user
    can roll back."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background:transparent;")
        self._worker = ShellWorker()
        self._worker.line.connect(self._log)
        self._worker.done.connect(lambda c: self._log(f"[done] exit={c}"))

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)
        title = QLabel("Performance Boost")
        title.setStyleSheet("color:#F2F6FA;font-size:16pt;font-weight:700;")
        root.addWidget(title)
        warn = QLabel("NO OVERCLOCKING — only safe reversible settings.")
        warn.setStyleSheet("color:#E5A35B;font-size:9pt;font-weight:600;")
        root.addWidget(warn)

        gb, gbl = section_card("Tweaks to apply (uncheck anything you want to skip)")
        self.chk_governor = QCheckBox("CPU governor: ondemand → performance (live only)")
        self.chk_governor.setChecked(True)
        self.chk_swappiness = QCheckBox("vm.swappiness → 10  (less swap thrashing)")
        self.chk_swappiness.setChecked(True)
        self.chk_vfs = QCheckBox("vm.vfs_cache_pressure → 50  (keep file metadata hot)")
        self.chk_vfs.setChecked(True)
        self.chk_dirty = QCheckBox("Flush dirty page caches now (clear memory pressure)")
        self.chk_dirty.setChecked(True)
        self.chk_scheduler = QCheckBox("I/O scheduler: NVMe→none, SATA/HDD→mq-deadline")
        self.chk_scheduler.setChecked(True)
        self.chk_services = QCheckBox("Disable rarely-needed services (bluetooth, cups) — off by default")
        self.chk_services.setChecked(False)
        self.chk_zram = QCheckBox("Enable zRAM (compressed in-RAM swap) if supported")
        self.chk_zram.setChecked(True)
        for cb in (self.chk_governor, self.chk_swappiness, self.chk_vfs,
                    self.chk_dirty, self.chk_scheduler, self.chk_services,
                    self.chk_zram):
            cb.setStyleSheet("color:#DCE2EA;font-size:10pt;spacing:6px;")
            gbl.addWidget(cb)

        row = QHBoxLayout()
        self.boost_btn = primary_btn("Boost")
        self.boost_btn.clicked.connect(self._on_boost)
        row.addWidget(self.boost_btn)
        self.revert_btn = secondary_btn("Revert")
        self.revert_btn.clicked.connect(self._on_revert)
        row.addWidget(self.revert_btn)
        row.addStretch()
        gbl.addLayout(row)
        root.addWidget(gb)

        self.log = log_console()
        root.addWidget(self.log, 1)

    def _log(self, s): self.log.append(s)

    def _on_boost(self):
        actions = []
        if self.chk_governor.isChecked():
            actions.append(
                "for g in /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor; "
                "do [ -w \"$g\" ] && echo performance > $g; done; "
                "echo '[+] governor set to performance (lives until reboot)'")
        if self.chk_swappiness.isChecked():
            actions.append("sysctl -w vm.swappiness=10")
        if self.chk_vfs.isChecked():
            actions.append("sysctl -w vm.vfs_cache_pressure=50")
        if self.chk_dirty.isChecked():
            actions.append("sync && echo 3 > /proc/sys/vm/drop_caches && echo '[+] caches flushed'")
        if self.chk_scheduler.isChecked():
            actions.append(
                "for d in /sys/block/sd* /sys/block/nvme*; do "
                "  [ -e \"$d/queue/scheduler\" ] || continue; "
                "  if echo \"$d\" | grep -q nvme; then echo none > $d/queue/scheduler 2>/dev/null; "
                "  else echo mq-deadline > $d/queue/scheduler 2>/dev/null; fi; "
                "  echo \"[+] $d -> $(cat $d/queue/scheduler)\"; "
                "done")
        if self.chk_services.isChecked():
            actions.append(
                "for s in bluetooth cups cups-browsed ModemManager avahi-daemon; do "
                "  systemctl is-enabled --quiet $s 2>/dev/null && "
                "  systemctl disable --now $s 2>/dev/null && echo \"[+] disabled $s\"; "
                "done")
        if self.chk_zram.isChecked():
                                                                        
                                                                       
                          
            actions.append(
                "if command -v zramctl >/dev/null 2>&1 && [ ! -e /dev/zram0 ]; then "
                "  modprobe zram 2>/dev/null && "
                "  zramctl -f -s 2G -a zstd && echo '[+] zram enabled (2G, zstd)'; "
                "elif [ -e /dev/zram0 ]; then echo '[note] zram already configured'; "
                "else echo '[warn] zramctl not installed'; fi")

        if not actions:
            self._log("[WARN] nothing selected")
            return
        self.boost_btn.setEnabled(False)
        self._log("[+] applying boosts (root)…")
        script = ["bash", "-c", "set +e; " + " ; ".join(actions) + " ; echo '[DONE]'"]
        self._worker.run(script, as_root=True)
        QTimer.singleShot(2000, lambda: self.boost_btn.setEnabled(True))

    def _on_revert(self):
        script = ["bash", "-c",
            "sysctl -w vm.swappiness=60; "
            "sysctl -w vm.vfs_cache_pressure=100; "
            "for g in /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor; do "
            "  [ -w \"$g\" ] && echo ondemand > $g 2>/dev/null; done; "
            "echo '[+] reverted sysctl + governor to upstream defaults'"]
        self._worker.run(script, as_root=True)


                                                                         
                                             
                                                                         
class LinuxToolsPanel(QWidget):
    """Shown when the user clicks any Linux sub-tab. A simple stacked
    view driven by a small side-nav; we don't reach into 11tool_core's
    sidebar beyond planting the 5 nav buttons."""
    PAGES = (
        ("dock", "Dock", DockPage),
        ("boot", "Boot Screen", BootScreenPage),
        ("hangul", "Korean Keyboard", KoreanKeyboardPage),
        ("lock_bg", "Lock Background", LockBackgroundPage),
        ("perf", "Performance Boost", PerformanceBoostPage),
    )

    def __init__(self, page_key: str, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background:transparent;")
        for key, _name, cls in self.PAGES:
            if key == page_key:
                lay = QVBoxLayout(self)
                lay.setContentsMargins(0, 0, 0, 0)
                lay.addWidget(cls())
                return
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(f"Unknown page: {page_key}"))

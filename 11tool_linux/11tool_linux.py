"""11tool — Linux entry point.

Thin wrapper around 11tool_core that applies Linux-only behaviour the
Windows build doesn't want:

- XDG-aware config / cache / data directories under ~/.config/11tool,
  ~/.cache/11tool, ~/.local/share/11tool  (overridable by XDG_* env)
- Single-instance file lock: a second launch raises the already-open
  window over DBus instead of starting a duplicate process
- QSystemTrayIcon integration so closing the window parks the app in
  the tray with Show / Hide / Quit entries (no accidental quit from
  the window's X button)
- Native desktop-notification bridge via the tray icon
- Correct WM_CLASS / applicationName so the window's launcher icon
  matches the one registered by install.sh
- Graceful handling of SIGINT / SIGTERM from systemd or the terminal
  so logs don't fill with QObject destroyed warnings

Nothing in 11tool_core.py had to change — this file imports it and
patches app startup via a Qt event hook. That way the Windows build
keeps using 11tool.py untouched.
"""

from __future__ import annotations
import os
import sys
import signal
import fcntl
import socket
import threading
from pathlib import Path


                                                                        
def _xdg_dir(env_var: str, fallback: str) -> Path:
    v = os.environ.get(env_var, "").strip()
    base = Path(v) if v else Path.home() / fallback
    d = base / "11tool"
    d.mkdir(parents=True, exist_ok=True)
    return d


XDG_CONFIG = _xdg_dir("XDG_CONFIG_HOME", ".config")
XDG_CACHE = _xdg_dir("XDG_CACHE_HOME", ".cache")
XDG_DATA = _xdg_dir("XDG_DATA_HOME", ".local/share")

                                                                        
                                                                       
                                                                
os.environ.setdefault("ELEVEN_TOOL_CONFIG_DIR", str(XDG_CONFIG))
os.environ.setdefault("ELEVEN_TOOL_CACHE_DIR", str(XDG_CACHE))
os.environ.setdefault("ELEVEN_TOOL_DATA_DIR", str(XDG_DATA))


                                                                       
 
                                                                      
                                                                   
                                                                 
                                                         
_LOCK_PATH = XDG_CACHE / "11tool.lock"
_SOCKET_PATH = XDG_CACHE / "11tool.wake.sock"
_lock_fh = None


def _acquire_single_instance() -> bool:
    """True if we're the only instance; False if another is running
    (and we already asked it to come to the front)."""
    global _lock_fh
    _lock_fh = open(_LOCK_PATH, "w")
    try:
        fcntl.flock(_lock_fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        _send_wake()
        return False
    _lock_fh.write(str(os.getpid()))
    _lock_fh.flush()
    return True


def _send_wake() -> None:
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        s.sendto(b"raise", str(_SOCKET_PATH))
        s.close()
    except Exception:
        pass


def _start_wake_listener(on_wake) -> None:
    """Listen for 'raise' on the wake socket so a 2nd launch pops us up."""
    try:
        if _SOCKET_PATH.exists():
            _SOCKET_PATH.unlink()
    except Exception:
        pass
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        s.bind(str(_SOCKET_PATH))
    except Exception:
        return

    def _loop():
        while True:
            try:
                data, _ = s.recvfrom(16)
                if data:
                    on_wake()
            except Exception:
                break

    threading.Thread(target=_loop, daemon=True).start()


                                                                        
def _mount_linux_tab(win):
    """Inject a LINUX top-nav section with 5 sub-tabs into the running
    MainWindow. We never touch 11tool_core.py — everything plugs in
    from the outside so the Windows build stays byte-identical."""
    try:
        from linux_tools import LinuxToolsPanel
    except Exception as ex:
        print(f"[11tool] linux_tools import failed: {ex}")
        return

    try:
        sidebar = getattr(win, "_sidebar", None)
        content = getattr(win, "_content", None)
        page_index = getattr(win, "_page_index", None)
        if sidebar is None or content is None or page_index is None:
            return

                                                                        
        keys = [
            ("linux_dock",   "dock",    "dock"),
            ("linux_boot",   "boot",    "boot screen"),
            ("linux_hangul", "hangul",  "korean keyboard"),
            ("linux_lock",   "lock_bg", "lock background"),
            ("linux_perf",   "perf",    "performance boost"),
        ]
        for pkey, inner_key, _label in keys:
            panel = LinuxToolsPanel(inner_key)
            idx = content.addWidget(panel)
            page_index[pkey] = idx

                                                                     
                                                                      
                                                                      
                                      
        core = sys.modules.get("eleven_tool_core")
        if core is None:
            return
        NavButton = getattr(core, "NavButton", None)
        if NavButton is None:
            return

        from PySide6.QtWidgets import QWidget, QVBoxLayout
        from PySide6.QtCore import Qt

        linux_section_btn = NavButton("LINUX", depth=0)
        linux_container = QWidget()
        linux_container.setStyleSheet("background:transparent;")
        linux_container.setVisible(False)
        lc = QVBoxLayout(linux_container)
        lc.setContentsMargins(0, 2, 0, 2)
        lc.setSpacing(4)

        sub_buttons = {}
        for pkey, _inner, label_text in keys:
            b = NavButton(label_text, depth=1)
            b.clicked.connect(lambda _c=False, k=pkey: win._select_page(k))
            lc.addWidget(b)
            sub_buttons[pkey] = b

        def _toggle_linux():
            linux_container.setVisible(not linux_container.isVisible())
        linux_section_btn.clicked.connect(_toggle_linux)

                                                                 
                                                                       
                 
        try:
            outer_lay = sidebar.layout()
                                                                      
                                                                         
                                                                      
                                                           
            outer_lay.addWidget(linux_section_btn)
            outer_lay.addWidget(linux_container)
        except Exception as ex:
            print(f"[11tool] sidebar mount failed: {ex}")
            return

                                                                       
                                                        
        orig_switch = win._switch_page
        def _patched_switch(key):
            try:
                orig_switch(key)
            except Exception:
                pass
            for pkey, btn in sub_buttons.items():
                try:
                    btn.setChecked(key == pkey)
                except Exception:
                    pass
            try:
                linux_section_btn.setChecked(key.startswith("linux_"))
                if key.startswith("linux_") and not linux_container.isVisible():
                    linux_container.setVisible(True)
            except Exception:
                pass
        win._switch_page = _patched_switch

        print("[11tool] LINUX tab mounted with 5 sub-pages")
    except Exception as ex:
        print(f"[11tool] _mount_linux_tab failed: {ex}")


def _install_desktop_integration(app, win):
    from PySide6.QtWidgets import QSystemTrayIcon, QMenu
    from PySide6.QtGui import QIcon, QAction
    from PySide6.QtCore import QTimer, Qt, QMetaObject

                                                                       
                                                       
    here = Path(__file__).parent
    for candidate in (here / "assets" / "11tool_512.png",
                      here / "assets" / "11tool.png"):
        if candidate.exists():
            app.setWindowIcon(QIcon(str(candidate)))
            try:
                win.setWindowIcon(QIcon(str(candidate)))
            except Exception:
                pass
            break

                                                                  
                                           
    app.setApplicationName("11tool")
    app.setApplicationDisplayName("11tool")
    app.setDesktopFileName("11tool")

    tray = None
    if QSystemTrayIcon.isSystemTrayAvailable():
        tray = QSystemTrayIcon(app.windowIcon(), parent=app)
        menu = QMenu()
        show_act = QAction("Show 11tool", menu)
        hide_act = QAction("Hide window", menu)
        quit_act = QAction("Quit 11tool", menu)
        menu.addAction(show_act)
        menu.addAction(hide_act)
        menu.addSeparator()
        menu.addAction(quit_act)
        tray.setContextMenu(menu)
        tray.setToolTip("11tool — Discord Management Suite")

        def _show():
            win.showNormal(); win.raise_(); win.activateWindow()
        def _hide():
            win.hide()
        def _quit():
            app.quit()
        show_act.triggered.connect(_show)
        hide_act.triggered.connect(_hide)
        quit_act.triggered.connect(_quit)

        def _on_activated(reason):
            if reason == QSystemTrayIcon.Trigger:
                if win.isVisible() and not win.isMinimized():
                    _hide()
                else:
                    _show()
        tray.activated.connect(_on_activated)
        tray.show()
        win._tray = tray                                     

                                                                        
                                                                        
                 
        orig_close = win.closeEvent
        def _close_to_tray(ev):
            if getattr(win, "_really_quit", False):
                try:
                    orig_close(ev)
                except Exception:
                    pass
                ev.accept()
                return
            ev.ignore()
            win.hide()
            try:
                tray.showMessage(
                    "11tool",
                    "Still running in the tray. Click the icon to bring it back.",
                    QSystemTrayIcon.Information, 2500)
            except Exception:
                pass
        win.closeEvent = _close_to_tray

        def _real_quit():
            win._really_quit = True
            app.quit()
        quit_act.triggered.disconnect()
        quit_act.triggered.connect(_real_quit)

                                                                     
                                         
    def _sig_handler(*_):
        try:
            if tray is not None:
                tray.hide()
        except Exception:
            pass
        app.quit()
    signal.signal(signal.SIGINT, _sig_handler)
    signal.signal(signal.SIGTERM, _sig_handler)
                                                             
    sig_timer = QTimer(); sig_timer.start(500); sig_timer.timeout.connect(lambda: None)
    win._sig_timer = sig_timer

                                                                       
    def _wake():
        try:
            QMetaObject.invokeMethod(win, "showNormal", Qt.QueuedConnection)
            QMetaObject.invokeMethod(win, "raise_", Qt.QueuedConnection)
            QMetaObject.invokeMethod(win, "activateWindow", Qt.QueuedConnection)
        except Exception:
            pass
    _start_wake_listener(_wake)


def main():
    if not _acquire_single_instance():
        print("[11tool] Another instance is already running; asked it to come forward.")
        return 0

                                                                    
                                                   
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "eleven_tool_core",
        str(Path(__file__).resolve().parent / "11tool_core.py"))
    core = importlib.util.module_from_spec(spec)
    sys.modules["eleven_tool_core"] = core
    spec.loader.exec_module(core)

                                                                         
                                                                       
                                                                        
                                                                      
                    
    from PySide6.QtWidgets import QApplication
    _real_exec = QApplication.exec
    called = {"once": False}

    def _patched_exec(self, *a, **kw):
        if not called["once"]:
            called["once"] = True
            try:
                win = None
                for w in self.topLevelWidgets():
                    if type(w).__name__ == "MainWindow":
                        win = w; break
                if win is not None:
                    _install_desktop_integration(self, win)
                    _mount_linux_tab(win)
            except Exception as ex:
                print(f"[11tool] desktop integration setup failed: {ex}")
        return _real_exec(self, *a, **kw)

    QApplication.exec = _patched_exec
    return core.main()


if __name__ == "__main__":
    sys.exit(main() or 0)

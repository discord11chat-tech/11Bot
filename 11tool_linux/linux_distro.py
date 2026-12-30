"""Linux distribution + environment auto-detection.

Everything in Linux Tools branches on the result of detect(). The
module caches the probe for the lifetime of the process — the answer
doesn't change under us while we run.

Fields returned by detect():
    distro_id       : 'arch' | 'gentoo' | 'ubuntu' | 'debian' | 'fedora'
                       | 'opensuse' | 'void' | 'nix' | 'alpine' | 'unknown'
    distro_like     : list of parent IDs (e.g. ['debian'] for ubuntu)
    distro_name     : pretty name from /etc/os-release
    pkg_manager     : 'pacman' | 'portage' | 'apt' | 'dnf' | 'zypper'
                       | 'xbps' | 'nix' | 'apk' | None
    pkg_install_cmd : fully-formed sudo install prefix, e.g.
                       "sudo pacman -S --needed --noconfirm"
    desktop         : 'gnome' | 'kde' | 'xfce' | 'cinnamon' | 'mate'
                       | 'budgie' | 'lxqt' | 'pantheon' | 'sway'
                       | 'hyprland' | 'i3' | 'unknown'
    display_server  : 'x11' | 'wayland' | 'unknown'
    init_system     : 'systemd' | 'openrc' | 'runit' | 's6' | 'unknown'
    boot_loader     : 'grub' | 'systemd-boot' | 'rEFInd' | 'unknown'
    plymouth        : bool — Plymouth binary present
    ibus_hangul     : bool — ibus-hangul installed
    fcitx5_hangul   : bool — fcitx5-hangul installed
    has_sudo        : bool — the 'sudo' binary exists on PATH
"""
from __future__ import annotations
import os
import shutil
import subprocess
from pathlib import Path


_CACHE = None


def _os_release() -> dict:
    data = {}
    for candidate in ("/etc/os-release", "/usr/lib/os-release"):
        p = Path(candidate)
        if not p.exists():
            continue
        try:
            for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                if "=" not in line or line.startswith("#"):
                    continue
                k, v = line.split("=", 1)
                data[k.strip()] = v.strip().strip('"').strip("'")
            break
        except Exception:
            pass
    return data


def _detect_pkg_manager():
                                                                        
                                                                       
    bins = (
        ("pacman", "sudo pacman -S --needed --noconfirm"),
        ("emerge", "sudo emerge --ask=n --noreplace"),
        ("apt-get", "sudo apt-get install -y"),
        ("dnf", "sudo dnf install -y"),
        ("zypper", "sudo zypper install -y --no-confirm"),
        ("xbps-install", "sudo xbps-install -y"),
        ("nix-env", "nix-env -i"),
        ("apk", "sudo apk add"),
    )
    for b, cmd in bins:
        if shutil.which(b):
            name = {"pacman": "pacman", "emerge": "portage", "apt-get": "apt",
                    "dnf": "dnf", "zypper": "zypper", "xbps-install": "xbps",
                    "nix-env": "nix", "apk": "apk"}[b]
            return name, cmd
    return None, None


def _detect_desktop():
    xdg = (os.environ.get("XDG_CURRENT_DESKTOP") or "").lower()
    sess = (os.environ.get("DESKTOP_SESSION") or "").lower()
    probe = f"{xdg}:{sess}"
    for key, name in (
        ("gnome", "gnome"), ("kde", "kde"), ("plasma", "kde"),
        ("xfce", "xfce"), ("cinnamon", "cinnamon"), ("mate", "mate"),
        ("budgie", "budgie"), ("lxqt", "lxqt"), ("lxde", "lxde"),
        ("pantheon", "pantheon"), ("deepin", "deepin"),
        ("sway", "sway"), ("hyprland", "hyprland"),
        ("i3", "i3"), ("bspwm", "bspwm"), ("awesome", "awesome"),
    ):
        if key in probe:
            return name
    return "unknown"


def _detect_display_server():
    sess = (os.environ.get("XDG_SESSION_TYPE") or "").lower()
    if sess in ("x11", "wayland"):
        return sess
    if os.environ.get("WAYLAND_DISPLAY"):
        return "wayland"
    if os.environ.get("DISPLAY"):
        return "x11"
    return "unknown"


def _detect_init():
    if Path("/run/systemd/system").exists():
        return "systemd"
    if shutil.which("openrc"):
        return "openrc"
    if Path("/etc/runit").exists():
        return "runit"
    if Path("/etc/s6").exists():
        return "s6"
                                   
    try:
        with open("/proc/1/comm", "r") as f:
            comm = f.read().strip()
        if comm == "systemd":
            return "systemd"
        if comm in ("openrc-init", "init"):
            return "openrc"
    except Exception:
        pass
    return "unknown"


def _detect_boot_loader():
    if Path("/boot/grub").exists() or Path("/boot/grub2").exists()\
            or shutil.which("grub-mkconfig") or shutil.which("grub2-mkconfig"):
        return "grub"
    if Path("/boot/loader/loader.conf").exists() or shutil.which("bootctl"):
        return "systemd-boot"
    if Path("/boot/EFI/refind").exists() or Path("/boot/EFI/REFIND").exists():
        return "rEFInd"
    return "unknown"


def detect(force: bool = False) -> dict:
    global _CACHE
    if _CACHE is not None and not force:
        return _CACHE

    rel = _os_release()
    distro_id = (rel.get("ID") or "").lower()
    distro_like = [t.strip().lower() for t in (rel.get("ID_LIKE") or "").split() if t.strip()]

                                     
    if distro_id in ("archarm", "arcolinux", "manjaro", "endeavouros"):
        distro_like = list(set(distro_like + ["arch"]))
    if distro_id in ("linuxmint", "elementary", "pop", "zorin"):
        distro_like = list(set(distro_like + ["ubuntu", "debian"]))

    pkg_name, pkg_cmd = _detect_pkg_manager()

    _CACHE = {
        "distro_id": distro_id or "unknown",
        "distro_like": distro_like,
        "distro_name": rel.get("PRETTY_NAME") or rel.get("NAME") or "Linux",
        "pkg_manager": pkg_name,
        "pkg_install_cmd": pkg_cmd,
        "desktop": _detect_desktop(),
        "display_server": _detect_display_server(),
        "init_system": _detect_init(),
        "boot_loader": _detect_boot_loader(),
        "plymouth": bool(shutil.which("plymouth-set-default-theme")),
        "ibus_hangul": bool(shutil.which("ibus")) and _file_exists_any(
            "/usr/share/ibus-hangul", "/usr/lib/ibus-hangul"),
        "fcitx5_hangul": bool(shutil.which("fcitx5")) and _file_exists_any(
            "/usr/share/fcitx5/addon/hangul.conf",
            "/usr/share/fcitx5/inputmethod/hangul.conf"),
        "has_sudo": bool(shutil.which("sudo")),
        "home": str(Path.home()),
    }
    return _CACHE


def _file_exists_any(*paths) -> bool:
    for p in paths:
        if Path(p).exists():
            return True
    return False


def pkg_names_for(role: str) -> list[str]:
    """Return the distro-specific package names for a semantic 'role'.
    Falls back to the most common upstream name when a distro isn't
    explicitly mapped."""
    info = detect()
    distro = info["distro_id"]
    like = info["distro_like"]
    is_arch = distro == "arch" or "arch" in like
    is_debian = distro in ("debian", "ubuntu") or "debian" in like or "ubuntu" in like
    is_fedora = distro in ("fedora", "rhel", "centos") or "fedora" in like or "rhel" in like
    is_gentoo = distro == "gentoo" or "gentoo" in like
    is_suse = distro in ("opensuse", "opensuse-tumbleweed", "opensuse-leap", "sles") or "suse" in like
    is_void = distro == "void"

    table = {
        "plank": {
            "arch": ["plank"], "debian": ["plank"],
            "fedora": ["plank"], "gentoo": ["x11-misc/plank"],
            "suse": ["plank"], "void": ["plank"],
        },
        "plymouth": {
            "arch": ["plymouth"], "debian": ["plymouth", "plymouth-themes"],
            "fedora": ["plymouth", "plymouth-plugin-script"],
            "gentoo": ["sys-boot/plymouth"], "suse": ["plymouth"],
            "void": ["plymouth"],
        },
        "ibus-hangul": {
            "arch": ["ibus-hangul"], "debian": ["ibus-hangul"],
            "fedora": ["ibus-hangul"], "gentoo": ["app-i18n/ibus-hangul"],
            "suse": ["ibus-hangul"], "void": ["ibus-hangul"],
        },
        "fcitx5-hangul": {
            "arch": ["fcitx5-hangul"], "debian": ["fcitx5-hangul"],
            "fedora": ["fcitx5-hangul"], "gentoo": ["app-i18n/fcitx-hangul"],
            "suse": ["fcitx5-hangul"], "void": ["fcitx5-hangul"],
        },
        "ffmpeg": {
            "arch": ["ffmpeg"], "debian": ["ffmpeg"], "fedora": ["ffmpeg"],
            "gentoo": ["media-video/ffmpeg"], "suse": ["ffmpeg"],
            "void": ["ffmpeg"],
        },
    }
    mapping = table.get(role, {})
    if is_arch and "arch" in mapping: return mapping["arch"]
    if is_debian and "debian" in mapping: return mapping["debian"]
    if is_fedora and "fedora" in mapping: return mapping["fedora"]
    if is_gentoo and "gentoo" in mapping: return mapping["gentoo"]
    if is_suse and "suse" in mapping: return mapping["suse"]
    if is_void and "void" in mapping: return mapping["void"]
    return [role]                        

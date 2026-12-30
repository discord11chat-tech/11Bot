#!/usr/bin/env bash

set -euo pipefail

SELF_DIR="$(cd -P "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

MODE="user"
NO_DEPS=0
for arg in "$@"; do
    case "$arg" in
        --system)   MODE="system" ;;
        --no-deps)  NO_DEPS=1 ;;
        --uninstall) exec bash "$SELF_DIR/uninstall.sh" ;;
        --help|-h)
            cat <<EOF
Usage: ./install.sh [options]

Options:
  --system     Install to /opt/11tool for all users (needs sudo)
  --no-deps    Skip the pip install step (you promise deps are satisfied)
  --uninstall  Remove a previous install instead
  --help       Show this help

Default is a per-user install under ~/.local/share/11tool.
EOF
            exit 0 ;;
    esac
done

if [ "$MODE" = "system" ]; then
    APP_HOME="/opt/11tool"
    BIN_DIR="/usr/local/bin"
    ICON_ROOT="/usr/share/icons/hicolor"
    DESKTOP_DIR="/usr/share/applications"
    SUDO=""
    if [ "$(id -u)" -ne 0 ]; then
        SUDO="sudo"
        echo "[11tool] --system needs sudo; you may be prompted."
    fi
else
    APP_HOME="$HOME/.local/share/11tool"
    BIN_DIR="$HOME/.local/bin"
    ICON_ROOT="$HOME/.local/share/icons/hicolor"
    DESKTOP_DIR="$HOME/.local/share/applications"
    SUDO=""
fi

echo "[11tool] install mode: $MODE"
echo "[11tool] app dir:      $APP_HOME"
echo "[11tool] launcher:     $BIN_DIR/11tool"
echo "[11tool] desktop:      $DESKTOP_DIR/11tool.desktop"
echo ""

echo "[11tool] copying files…"
$SUDO mkdir -p "$APP_HOME" "$BIN_DIR" "$DESKTOP_DIR"
$SUDO cp -r "$SELF_DIR"/* "$APP_HOME/"
$SUDO rm -f "$APP_HOME/install.sh" "$APP_HOME/uninstall.sh" "$APP_HOME/make_icon.py"
$SUDO chmod +x "$APP_HOME/11tool"

echo "[11tool] registering launcher at $BIN_DIR/11tool"
$SUDO ln -sfn "$APP_HOME/11tool" "$BIN_DIR/11tool"

echo "[11tool] installing icons…"
if [ -d "$APP_HOME/assets/icons/hicolor" ]; then
    for size_dir in "$APP_HOME/assets/icons/hicolor"/*; do
        size="$(basename "$size_dir")"
        dest="$ICON_ROOT/$size/apps"
        $SUDO mkdir -p "$dest"
        if [ -f "$size_dir/apps/11tool.png" ]; then
            $SUDO install -m 0644 "$size_dir/apps/11tool.png" "$dest/11tool.png"
        fi
    done
fi

echo "[11tool] writing .desktop entry…"
TMP_DESKTOP="$(mktemp)"
sed "s|^Exec=.*|Exec=$BIN_DIR/11tool %U|g; s|^TryExec=.*|TryExec=$BIN_DIR/11tool|g" \
    "$APP_HOME/11tool.desktop" > "$TMP_DESKTOP"
$SUDO install -m 0644 "$TMP_DESKTOP" "$DESKTOP_DIR/11tool.desktop"
rm -f "$TMP_DESKTOP"

if command -v update-desktop-database >/dev/null 2>&1; then
    $SUDO update-desktop-database "$DESKTOP_DIR" >/dev/null 2>&1 || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    $SUDO gtk-update-icon-cache -q -t "$ICON_ROOT" 2>/dev/null || true
fi

if [ "$NO_DEPS" -ne 1 ]; then
    echo "[11tool] installing Python dependencies…"
    PYTHON_BIN="$(command -v python3 || command -v python || true)"
    if [ -z "$PYTHON_BIN" ]; then
        echo "[11tool] WARNING: python3 not on PATH — install it then rerun with --no-deps"
    else
        PIP_FLAGS="--quiet --upgrade --break-system-packages"
        if [ "$MODE" = "user" ]; then
            PIP_FLAGS="$PIP_FLAGS --user"
        fi
        REQS=(PySide6 cryptography aiohttp discord.py geoip2 maxminddb py7zr PySocks yt-dlp imageio-ffmpeg)
        "$PYTHON_BIN" -m pip install $PIP_FLAGS "${REQS[@]}" || {
            echo "[11tool] pip install returned non-zero — trying without --user"
            "$PYTHON_BIN" -m pip install --quiet --upgrade --break-system-packages "${REQS[@]}" || true
        }
    fi
fi

if [ "$MODE" = "user" ] && ! printf '%s' ":$PATH:" | grep -q ":$HOME/.local/bin:"; then
    echo ""
    echo "[11tool] NOTE: $HOME/.local/bin isn't on your PATH."
    echo "          Add this to your ~/.bashrc or ~/.zshrc so the 'll11tool' command works:"
    echo "              export PATH=\"\$HOME/.local/bin:\$PATH\""
fi

echo ""
echo "[11tool] install complete."
echo "[11tool] launch from your app menu, or run:  11tool"
echo ""
echo "[11tool] Linux tools (LINUX side-nav tab) perform some actions as root"
echo "          via pkexec or sudo. If you want graphical password prompts"
echo "          rather than terminal ones, install 'polkit' (and either"
echo "          polkit-gnome, polkit-kde-agent, or lxqt-policykit — depends"
echo "          on your desktop) so those commands get a GUI prompt."

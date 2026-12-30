#!/usr/bin/env bash
set -euo pipefail

PURGE=0
SYSTEM=0
for arg in "$@"; do
    case "$arg" in
        --purge)  PURGE=1 ;;
        --system) SYSTEM=1 ;;
        --help|-h)
            cat <<EOF
Usage: ./uninstall.sh [options]

Options:
  --system   Remove a /opt/11tool install (needs sudo)
  --purge    Also delete config, cache and saved data under ~/.config,
             ~/.cache, ~/.local/share (saved tokens, configs, etc).
EOF
            exit 0 ;;
    esac
done

if [ "$SYSTEM" -eq 1 ]; then
    APP_HOME="/opt/11tool"
    BIN_LINK="/usr/local/bin/11tool"
    ICON_ROOT="/usr/share/icons/hicolor"
    DESKTOP_FILE="/usr/share/applications/11tool.desktop"
    SUDO=""
    [ "$(id -u)" -ne 0 ] && SUDO="sudo"
else
    APP_HOME="$HOME/.local/share/11tool"
    BIN_LINK="$HOME/.local/bin/11tool"
    ICON_ROOT="$HOME/.local/share/icons/hicolor"
    DESKTOP_FILE="$HOME/.local/share/applications/11tool.desktop"
    SUDO=""
fi

echo "[11tool] removing launcher symlink:  $BIN_LINK"
$SUDO rm -f "$BIN_LINK"
echo "[11tool] removing .desktop entry:    $DESKTOP_FILE"
$SUDO rm -f "$DESKTOP_FILE"
echo "[11tool] removing icons from:        $ICON_ROOT/*/apps/11tool.png"
$SUDO find "$ICON_ROOT" -name '11tool.png' -delete 2>/dev/null || true
echo "[11tool] removing app dir:           $APP_HOME"
$SUDO rm -rf "$APP_HOME"

if [ "$PURGE" -eq 1 ]; then
    echo "[11tool] --purge: removing config / cache / data"
    rm -rf "$HOME/.config/11tool" "$HOME/.cache/11tool" "$HOME/.local/share/11tool"
fi

if command -v update-desktop-database >/dev/null 2>&1; then
    $SUDO update-desktop-database "$(dirname "$DESKTOP_FILE")" >/dev/null 2>&1 || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    $SUDO gtk-update-icon-cache -q -t "$ICON_ROOT" 2>/dev/null || true
fi

echo "[11tool] uninstalled."
if [ "$PURGE" -ne 1 ]; then
    echo "[11tool] your tokens / configs are preserved under ~/.config/11tool,"
    echo "          ~/.cache/11tool, ~/.local/share/11tool.  Pass --purge to wipe those too."
fi

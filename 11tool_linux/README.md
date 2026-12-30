# 11tool — Linux edition

Linux 전용으로 다듬어진 11tool. 윈도우 빌드와 달리:

- **진짜 데스크톱 앱**: `.desktop` 엔트리 + 아이콘 11개 사이즈가 hicolor 테마로 설치돼서 GNOME/KDE/XFCE의 앱 런처에 바로 뜸
- **터미널 독립**: `setsid`로 TTY 세션에서 완전 분리 — 띄운 터미널 닫아도 앱 유지
- **싱글 인스턴스**: 두 번째로 실행하면 기존 창이 올라옴 (중복 프로세스 방지)
- **시스템 트레이**: 창의 X 버튼은 **트레이로 최소화** (실수로 꺼짐 방지); 진짜 종료는 트레이 메뉴에서
- **XDG 디렉토리**: 설정은 `~/.config/11tool`, 캐시는 `~/.cache/11tool`, 데이터는 `~/.local/share/11tool`
- **Ctrl+C 처리**: 터미널에서 Ctrl+C로 깔끔하게 종료
- **배포판 자동 감지**: 실행 시 Arch/Gentoo/Debian/Fedora/openSUSE/Void 등을 감지하고 데스크톱(GNOME/KDE/XFCE/Cinnamon/Sway/Hyprland…) · 디스플레이 서버(X11/Wayland) · init(systemd/openrc) · 부트로더(GRUB/systemd-boot)까지 파악해서 거기 맞는 명령/패키지를 사용

## LINUX 상위탭 (Linux 전용 기능)

사이드바에 **LINUX** 섹션이 생기고 그 안에 5개 서브탭:

### Dock
Plank 기반 독. 드롭다운에서 6종 프리셋 중 선택(macOS 스타일, 좌측 레일, 미니멀, 게이밍 등) → 즉시 미리보기 → **Apply** 로 적용. Plank 미설치 시 **Install Plank** 한 번만 누르면 알아서 설치.

### Boot Screen
파일(이미지/GIF/영상) 선택 → **Apply** 로 부팅 화면 교체. Plymouth 있으면 Plymouth 커스텀 테마 자동 생성, 없으면 GRUB 배경 이미지로 대체. 원본 설정은 timestamped `.11toolbak`으로 자동 백업. **Restore Default** 로 복원.

### Korean Keyboard
한글 입력 중 글자 밀림/씹힘 문제를 **유저 설정 수준에서만** 최적화 (시스템 파일 안 건드려서 키보드가 망가지지 않음). IBus/fcitx5 설정 조정 + `~/.profile`에 `GTK_IM_MODULE`/`QT_IM_MODULE`/`XMODIFIERS` 고정. 이전 설정은 `~/.config/11tool-hangul-backup/`에 자동 백업. **Restore Backup** 으로 되돌림.

### Lock Screen Background
파일 선택 → **Apply** 로 잠금화면 배경 변경. GNOME/KDE/XFCE/Cinnamon/MATE 각각에 맞는 설정 명령을 자동 호출.

### Performance Boost
**오버클럭 없이** 되돌릴 수 있는 안전 최적화만: CPU governor를 performance로, `vm.swappiness=10`, `vfs_cache_pressure=50`, 캐시 플러시, I/O scheduler 최적화(NVMe→none, SATA→mq-deadline), zRAM 2G/zstd 활성화. 선택적으로 bluetooth/cups 등 안 쓰는 서비스 비활성화. **Revert** 로 되돌릴 수 있음.

`sudo`가 필요한 작업은 `pkexec` 또는 `sudo -A`를 통해 **그래픽 암호 프롬프트**로 뜸 (터미널 창 없어도 OK).

## 설치

```bash
chmod +x install.sh
./install.sh
```

기본은 **현재 사용자만 설치** (`~/.local/share/11tool`). sudo 불필요.

전체 시스템 설치를 원하면:

```bash
./install.sh --system
```

파이썬 의존성은 자동 설치됨. 직접 관리하고 싶으면 `--no-deps`.

설치 끝나면 **앱 메뉴에서 "11tool"** 찾아서 클릭하거나 터미널에서:

```bash
11tool
```

## 제거

```bash
./uninstall.sh
```

설정/토큰/저장된 콘픽은 유지됨. 완전히 다 지우려면:

```bash
./uninstall.sh --purge
```

## 요구사항

- Python 3.9 이상
- X11 또는 Wayland 데스크톱
- 아래 패키지 (`install.sh`가 pip로 자동 설치):
  - PySide6 (Qt 6)
  - cryptography, aiohttp, discord.py
  - geoip2, maxminddb, py7zr, PySocks
  - yt-dlp, imageio-ffmpeg

## 파일 구조

```
~/.local/share/11tool/      ← 앱 본체
├── 11tool                  ← launcher (bash)
├── 11tool_linux.py         ← Linux 진입점 (tray, XDG, single-instance)
├── 11tool_core.py          ← 공통 코어
├── 11tool.desktop
├── assets/
├── discord_ui/
├── ipdb/
└── krlang.py

~/.local/bin/11tool         ← 터미널용 심볼릭 링크
~/.local/share/applications/11tool.desktop
~/.local/share/icons/hicolor/<SIZE>/apps/11tool.png

~/.config/11tool/           ← 설정 (settings.json, banners/)
~/.cache/11tool/            ← 캐시 (단일인스턴스 락, 소켓)
~/.local/state/11tool/      ← 로그 (launcher.log)
```

## 문제 해결

**앱 메뉴에 안 뜸** → 로그아웃 후 다시 로그인하거나:
```bash
update-desktop-database ~/.local/share/applications
```

**`11tool` 명령이 안 먹음** → `~/.local/bin` 이 PATH에 없을 가능성:
```bash
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
source ~/.bashrc
```

**런처가 조용히 죽음** → `~/.local/state/11tool/launcher.log` 확인.

**트레이 아이콘이 안 보임** → GNOME은 기본적으로 트레이 지원 없음. `gnome-shell-extension-appindicator` 설치 후 재로그인.

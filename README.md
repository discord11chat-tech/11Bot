# 11Bot

[한국어](#한국어) | [English](#english)

---

## 한국어

### 소개

**11Bot**은 Discord 서버 관리와 커뮤니티 운영을 위해 제작한 다기능 Discord 봇입니다.

여러 서버 관리 기능과 커뮤니티 도구, 외부 서비스 연동 기능을 하나의 봇으로 제공하는 것을 목표로 개발했습니다.

### 주요 기능

- **서버 관리:** 서버 및 채널 관리, 역할 관련 기능
- **보안:** 사용자 인증, 안티스팸 및 서버 보호
- **커뮤니티:** 티켓 시스템, 투표, 추첨, 예약 메시지, 출퇴근 관리
- **알림:** YouTube 알림
- **정보 조회:** Minecraft 서버 상태, Roblox 관련 정보
- **외부 서비스:** AI API, NASA API 등 연동
- **유틸리티:** IP 정보 조회 및 기타 편의 기능

일부 기능은 외부 API 키 또는 별도의 설정이 필요합니다.

### 언어 지원

현재 봇 자체의 사용자 인터페이스와 응답은 **한국어만 지원합니다.**

다른 언어를 추가하고 싶다면 소스 코드를 직접 수정하고 빌드해야 합니다. 이 프로젝트는 소스 코드가 공개되어 있으므로 누구나 직접 기능과 언어를 변경할 수 있습니다.

### 11tool 다운로드 및 실행

11tool은 프로젝트와 함께 제공되는 데스크톱 도구입니다.

운영체제에 맞는 파일을 다운로드한 후 압축을 풀고 실행하면 됩니다.

| 운영체제 | 다운로드 파일 | 실행 방법 |
|---|---|---|
| Linux | `11tool_linux.tar.gz` | 다운로드 후 압축 해제 및 실행 |
| Windows | `11tool_windows.zip` | 다운로드 후 압축 해제 및 실행 |

다운로드 파일은 GitHub 저장소의 **Releases**에서 확인할 수 있습니다.

### 봇 설치 및 실행

**1. 저장소 복제**

```bash
git clone <REPOSITORY_URL>
cd <REPOSITORY_DIRECTORY>
```

**2. 필요한 라이브러리 설치**

```bash
python -m pip install -r requirements.txt
```

**3. 설정**

`config.json`에 Discord 봇 토큰과 필요한 설정을 입력합니다.

```json
{
  "token": "YOUR_DISCORD_BOT_TOKEN"
}
```

실제 설정 파일에는 추가 설정 항목이 포함되어 있습니다.

**4. 실행**

```bash
python app.py
```

Discord Developer Portal에서 봇을 생성하고 필요한 권한과 Intents를 활성화해야 합니다.

### 개발자 및 AI 도구 사용 고지

- **개발자:** 11
- **개발 인원:** 1명
- **AI 도구:** Claude AI

Linux 버전을 제작하는 과정과 버그를 탐색하고 수정하는 과정에서 Claude AI를 보조 도구로 사용했습니다.

프로젝트의 개발자는 11 한 명이며, Claude AI는 개발 보조 도구로 사용되었습니다.

### 자유로운 사용

이 프로젝트는 **MIT License**로 공개됩니다.

누구나 자유롭게 다음 활동을 할 수 있습니다.

- 개인적 및 상업적 이용
- 소스 코드 복사 및 수정
- 수정된 버전의 배포
- 프로젝트를 기반으로 한 새로운 프로그램 제작

자세한 라이선스 조건은 `LICENSE` 파일을 확인하세요.

---

## English

### Introduction

**11Bot** is a multi-purpose Discord bot developed for server administration and community management.

The project aims to bring server management tools, community features, and external service integrations together in one bot.

### Main Features

- **Server Management:** Server, channel, and role-related tools
- **Security:** User verification, anti-spam, and server protection
- **Community:** Ticket system, polls, giveaways, scheduled messages, and attendance management
- **Notifications:** YouTube notifications
- **Information:** Minecraft server status and Roblox-related information
- **External Services:** Integrations with AI APIs, NASA APIs, and other services
- **Utilities:** IP information lookup and additional tools

Some features require external API credentials or additional configuration.

### Language Support

The bot's user interface and responses currently support **Korean only**.

If you want to add another language, you will need to modify and build the source code yourself. Since this project is open source, anyone can modify its language support and features.

### Download and Run 11tool

11tool is a desktop utility provided alongside this project.

Download the package for your operating system, extract it, and run the application.

| Operating System | Download | Instructions |
|---|---|---|
| Linux | `11tool_linux.tar.gz` | Download, extract, and run |
| Windows | `11tool_windows.zip` | Download, extract, and run |

Download packages are available in the GitHub repository's **Releases** section.

### Installation and Usage

**1. Clone the repository**

```bash
git clone <REPOSITORY_URL>
cd <REPOSITORY_DIRECTORY>
```

**2. Install dependencies**

```bash
python -m pip install -r requirements.txt
```

**3. Configuration**

Enter your Discord bot token and required settings in `config.json`.

```json
{
  "token": "YOUR_DISCORD_BOT_TOKEN"
}
```

The actual configuration file contains additional settings.

**4. Run the bot**

```bash
python app.py
```

You must create a bot through the Discord Developer Portal and enable the required permissions and Intents.

### Developer and AI Tool Disclosure

- **Developer:** 11
- **Development Team:** One individual
- **AI Tool:** Claude AI

Claude AI was used as an assisting tool during the development of the Linux version and while investigating and fixing bugs.

The project has one developer, 11. Claude AI was used only as a development assistance tool.

### Free and Open Use

This project is released under the **MIT License**.

Everyone is free to:

- Use it for personal or commercial purposes
- Copy and modify the source code
- Redistribute modified versions
- Build new applications based on this project

Please refer to the `LICENSE` file for the complete license terms.

---

**Developer: 11**

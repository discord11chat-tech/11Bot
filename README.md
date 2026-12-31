[discord](https://discord.com/users/1571373719325253683)

Did you find an error? Send me a DM!
discord id:11.11.11.11.11.1

# 11Bot

Discord 서버 운영에 필요한 관리, 조회, 미디어, 웹훅, 커뮤니티, AI 기능을 한곳에 모은 종합 봇입니다. 명령어는 기본적으로 `!명령어` 형식으로 사용하며, 일부 기능은 Discord 슬래시 명령어도 지원합니다.
!ip조회 를 이용하기 위해서는 db파일을 별도로 준비해야 합니다.
To use the !ip 조회, you must prepare a separate database file.
> **언어 지원 안내**  
> 이 봇은 한국어만 지원합니다. 한국어 이외의 언어를 지원하려면 소스 코드를 직접 수정해야 합니다.

## 주요 기능

### 서버 관리

- 관리자 역할 생성 및 관리 권한 설정
- 버튼을 이용한 역할 인증과 인증 로그
- 서버 구조 복제
- 서버 복제 범위 설정
- 티켓 생성, 사유 설정, 자동 종료
- 사용자 타임아웃 및 타임아웃 해제
- 함정 채널을 이용한 안티스팸 기능
- 채널별 명령어 사용 제한
- 명령어 잠금 및 해제
- 임베드 메시지 생성
- 예외 서버 설정
- 멤버 입장 및 퇴장 알림
- 출퇴근 기록
- 웹훅 메시지 중복 처리
- 봇이 보낸 메시지 삭제
- 서버 역할 ID 및 사용자 ID 조회

### 외부 서비스 조회

- Discord 사용자 조회
- Roblox 사용자 조회
- Minecraft Java 및 Bedrock 서버 상태 조회
- IP 주소 정보 조회
- 코인 시세 조회
- 현재 한강 수온 조회
- NASA 우주 정보 조회
  - 오늘의 천문 사진(APOD)
  - 지구 접근 소행성
  - 태양 활동
  - 우주에서 촬영한 지구(EPIC)
  - 외계행성
  - 진행 중인 자연재해

### 웹훅 및 웹 기능

- 웹훅 생성 및 삭제
- 서버 웹훅 목록 조회
- 웹훅 메시지 전송
- 공개 URL의 HTML 파일 추출 후 DM 전송
- Discord OAuth 기반 인증 기능

### 미디어 및 파일

- YouTube 영상 다운로드 및 새 영상 알림
- Discord에 업로드된 영상 처리 및 전송
- Lua 스크립트 난독화
- Lua 스크립트 난독화 해제
- 메시지와 첨부파일 저장
- 저장한 메시지와 파일 불러오기
- 저장 데이터 삭제
- Git 저장소 다운로드

### 커뮤니티 기능

- 버튼 투표
- 버튼 추첨 및 당첨자 선택
- 예약 메시지
- 사용자 정의 메시지 버튼
- 명령어 결과 표시 방식 설정
  - 채널 공개
  - 본인에게만 표시
  - DM으로 전송

### AI 기능

- 서버별 AI 채팅방 설정
- AI 이름 및 응답 모드 설정
- AI에게 답변을 가르치는 기능
- OpenAI 호환 API 사용 가능
- 서버별 AI 설정 저장

### 소유자 및 운영 기능

- 서버장 또는 사용권 부여 및 회수
- 봇이 참가한 서버 목록 확인
- 봇 프로필 변경
- 봇이 보낸 DM 관리
- 사용자 또는 서버 블랙리스트
- 시스템 사용량 및 최근 로그 확인
- `/command`를 통한 사용 가능한 명령어 목록 확인
- `/info`를 통한 봇 상태, 서버 수, 사용자 수, 지연 시간 확인

## 다운로드

사용하려면 먼저 GitHub 저장소에서 **`bot.zip` 파일을 다운로드**하세요.

다운로드한 뒤 압축을 풀고, 압축 해제된 폴더에서 봇을 실행하면 됩니다.

압축 파일에는 다음 파일이 들어 있습니다.

```text
11Bot_public/
├── app.py
├── config.json
└── requirements.txt
```

## 설치 방법

Python 3.10 이상을 권장합니다.

### 1. `bot.zip` 압축 해제

Windows에서는 `bot.zip` 파일을 우클릭한 뒤 **압축 풀기**를 선택하세요.

Linux 또는 macOS에서는 다음 명령어를 사용할 수 있습니다.

```bash
unzip bot.zip
cd 11Bot_public
```

### 2. 필요한 패키지 설치

```bash
python -m pip install -r requirements.txt
```

Linux 또는 macOS에서 `python` 명령어가 동작하지 않으면 다음을 사용하세요.

```bash
python3 -m pip install -r requirements.txt
```

### 3. `config.json` 설정

`config.json`을 열고 최소한 Discord 봇 토큰을 입력하세요.

```json
{
  "token": "여기에_디스코드_봇_토큰_붙여넣기",
  "brand": "",
  "brand_icon": "",
  "accent": "#5865F2",
  "status": ""
}
```

토큰을 환경 변수로 설정해서 사용할 수도 있습니다.

```bash
export DISCORD_TOKEN="디스코드_봇_토큰"
```

Windows PowerShell에서는 다음과 같이 설정합니다.

```powershell
$env:DISCORD_TOKEN="디스코드_봇_토큰"
```

### 4. 봇 실행

```bash
python app.py
```

또는 Linux와 macOS에서는 다음과 같이 실행할 수 있습니다.

```bash
python3 app.py
```

## 선택 설정

`config.json`에는 추가 기능을 위한 설정이 포함되어 있습니다.

```json
{
  "nasa_api_key": "NASA_API_KEY",
  "seoul_api_key": "서울_OPEN_API_KEY",
  "ai_api": {
    "key": "OPENAI_COMPATIBLE_API_KEY",
    "model": "gpt-4o-mini",
    "base_url": "https://api.openai.com/v1",
    "max_tokens": 600
  },
  "oauth": {
    "client_id": "DISCORD_CLIENT_ID",
    "client_secret": "DISCORD_CLIENT_SECRET",
    "redirect_uri": "https://내도메인/oauth/callback",
    "port": 8080
  },
  "lua_deobf": {
    "python": "python3",
    "luraph_engine": "15",
    "timeout": 120
  }
}
```

필요하지 않은 기능의 API 키는 비워 두어도 됩니다. AI 기능을 사용하려면 `ai_api.key`를 설정해야 합니다. NASA API 키를 입력하지 않으면 기본 데모 키가 사용됩니다.

## Discord 봇 설정

Discord Developer Portal에서 다음 설정을 확인해야 합니다.

- **Message Content Intent** 활성화
- **Server Members Intent** 활성화
- 봇을 서버에 초대할 때 명령어 사용에 필요한 권한 허용
- 역할 인증, 티켓, 서버 복제 기능을 사용할 경우 역할 관리와 채널 관리 권한 허용
- 메시지 삭제 기능을 사용할 경우 메시지 관리 권한 허용
- 웹훅 기능을 사용할 경우 웹훅 관리 권한 허용

봇의 역할은 관리하려는 역할보다 위에 있어야 합니다. 그렇지 않으면 역할 지급이나 일부 관리 기능이 동작하지 않을 수 있습니다.

## 기본 사용법

봇이 온라인 상태가 되면 다음 명령어로 사용 가능한 명령어를 확인할 수 있습니다.

```text
/command
```

봇 정보와 상태는 다음 명령어로 확인할 수 있습니다.

```text
/info
```

텍스트 명령어는 다음과 같이 사용합니다.

```text
!정보
!디스코드
!로블록스
!마크
!nasa
!코인시세
```

명령어 앞에 붙는 `!`는 대부분의 텍스트 명령어에서 필요합니다. 자세한 명령어와 필요한 권한은 봇에서 `/command`를 입력해 확인하세요.

## 데이터 저장

봇의 설정과 서버별 데이터는 실행 폴더의 `data.db`에 SQLite 형식으로 저장됩니다.

다음 데이터가 저장될 수 있습니다.

- 서버별 권한 및 사용권
- 티켓 설정
- AI 설정
- YouTube 알림 설정
- 예약 메시지
- 투표와 추첨 정보
- 웹훅 및 인증 설정
- 명령어 잠금 설정
- 블랙리스트
- 저장한 메시지와 파일 정보

`data.db`를 삭제하면 저장된 설정과 데이터가 사라질 수 있으므로, 업데이트나 이동 전에 백업하는 것을 권장합니다.

## 지원 언어

현재 봇의 명령어, 기본 응답, 메뉴와 AI 관련 안내는 한국어를 기준으로 작성되어 있습니다. 영어 또는 다른 언어를 추가로 지원하려면 다음 부분을 직접 수정해야 합니다.

- 명령어 이름과 별칭
- 임베드 제목과 설명
- 버튼 및 선택 메뉴 이름
- 오류 메시지와 안내 문구
- AI 프롬프트 및 기본 응답
- 언어별 날짜와 형식 처리

다른 언어 지원은 기본 제공되지 않습니다. 필요한 경우 `app.py`를 직접 개조해서 사용하세요.

## 오픈소스 안내

이 봇의 코드는 오픈소스로 공개되어 있습니다. 개인 서버나 프로젝트에서 자유롭게 사용하고, 수정하고, 기능을 추가해도 됩니다.

다만 Discord API, YouTube, NASA, 서울 열린데이터광장, OpenAI 호환 API 등 외부 서비스의 이용 약관과 API 정책은 각 서비스의 규정을 따라야 합니다. API 키와 Discord 봇 토큰은 공개 저장소에 올리지 마세요.

## 버그 수정 및 개발 기록

이 프로젝트의 버그 수정 과정에서 **Claude AI**를 사용했습니다.

## 주의사항

- `config.json`에 실제 봇 토큰과 API 키를 입력한 뒤 파일을 공개 저장소에 그대로 올리지 마세요.
- 토큰이 유출되었다면 Discord Developer Portal에서 즉시 토큰을 재발급하세요.
- 서버 복제, 웹훅 전송, DM 전송, 파일 다운로드 기능은 봇 권한과 외부 서비스 상태에 따라 동작하지 않을 수 있습니다.
- YouTube 다운로드와 Lua 난독화 해제 기능은 사용 목적과 대상 파일에 대한 권한을 확인한 뒤 사용하세요.
- 이 프로젝트는 기본적으로 한국어 환경을 기준으로 제작되었습니다.

---

# 11Bot

11Bot is an all-in-one Discord bot for server management, lookups, media tools, webhooks, community features, and AI chat. Most commands use the `!command` format, and some features are also available through Discord slash commands.

> **Language support**  
> This bot supports Korean only. If you want to add support for English or any other language, you must modify the source code yourself.

## Features

- Server administration, role verification, authentication logs, and permission management
- Server cloning with configurable scope
- Ticket creation, ticket categories, and automatic ticket closing
- User timeouts and timeout removal
- Anti-spam honeypot channels
- Channel-specific and server-wide command locking
- Embed builder and custom message buttons
- Discord, Roblox, and Minecraft server lookups
- IP information lookup
- Webhook creation, deletion, listing, and message delivery
- YouTube downloads and new-video notifications
- Video processing and delivery
- Lua obfuscation and deobfuscation
- Message and attachment storage
- Git repository download as a ZIP file
- Polls, giveaways, scheduled messages, and attendance tracking
- Coin prices and Hangang water temperature
- NASA space information, including APOD, asteroids, solar activity, EPIC images, exoplanets, and natural disasters
- AI chat rooms, AI configuration, and teachable responses
- Discord OAuth authentication support
- Per-user response visibility settings: public, private, or DM
- Owner tools, server lists, bot profile management, DM management, blacklists, and console logs
- `/command` for the command list and `/info` for bot status

## Download

To use the bot, **download `bot.zip` from the GitHub repository** first.

Extract the archive and run the bot from the extracted directory.

```text
11Bot_public/
├── app.py
├── config.json
└── requirements.txt
```

## Installation

Python 3.10 or newer is recommended.

```bash
unzip bot.zip
cd 11Bot_public
python -m pip install -r requirements.txt
python app.py
```

On Linux or macOS, use `python3` if necessary:

```bash
python3 -m pip install -r requirements.txt
python3 app.py
```

## Configuration

Open `config.json` and set the Discord bot token:

```json
{
  "token": "PASTE_YOUR_DISCORD_BOT_TOKEN_HERE",
  "brand": "",
  "brand_icon": "",
  "accent": "#5865F2",
  "status": ""
}
```

You can also provide the token through an environment variable:

```bash
export DISCORD_TOKEN="YOUR_DISCORD_BOT_TOKEN"
```

Optional configuration is available for NASA, Seoul Open Data, OpenAI-compatible AI APIs, Discord OAuth, and Lua deobfuscation tools. Leave unused API keys empty.

## Discord setup

Enable the following intents in the Discord Developer Portal:

- Message Content Intent
- Server Members Intent

Depending on the features you use, the bot may also need permission to manage roles, channels, messages, and webhooks. Make sure the bot's role is above the roles it needs to assign or manage.

## Basic usage

Use the following commands after the bot is online:

```text
/command
/info
!정보
!디스코드
!로블록스
!마크
!nasa
!코인시세
```

Run `/command` in Discord to see the commands available to your account and server.

## Data storage

The bot stores server settings and persistent data in `data.db`, an SQLite database created in the bot directory. Back up this file before moving or updating the bot.

## Language support

The command names, menus, default responses, and AI-related guidance are written for Korean users. Other languages are not supported by default. If you want multilingual support, modify the command names, UI text, error messages, prompts, and localization logic in `app.py` yourself.

## Open source

This project is open source. You are free to use, modify, and extend the code for your own server or project.

You are responsible for following the terms and policies of Discord and any external services used by the bot, including YouTube, NASA, Seoul Open Data, and OpenAI-compatible APIs. Do not publish your Discord token or API keys in a public repository.

## Development note

**Claude AI was used to fix bugs during development.**

## Notes

- Do not commit real tokens or API keys in `config.json`.
- If a token is exposed, regenerate it immediately in the Discord Developer Portal.
- Features that depend on Discord permissions or external APIs may not work in every environment.
- Use YouTube downloading and Lua deobfuscation only with files and content you are authorized to process.

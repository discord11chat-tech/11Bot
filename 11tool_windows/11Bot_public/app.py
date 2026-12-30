"""
디스코드 관리 봇
- 슬래시 명령어 /command 로 내가 쓸 수 있는 명령어를 확인
- 그 외 기능은 채팅에 !명령어 를 입력하면 실행 (권한 등급에 따라 사용 범위가 다름)
"""
import asyncio
import ast
import collections
import sys
import difflib
import datetime as dt
import json
import os
import base64
import io
import math
import random
import re
import shutil
import sqlite3
import tempfile
import time
import urllib.parse
import uuid
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

import aiohttp
import discord
from discord import app_commands
from discord.ext import tasks

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
DATA_PATH = os.path.join(BASE_DIR, "data.json")
DB_PATH = os.path.join(BASE_DIR, "data.db")
GEOIP_DB = os.path.join(BASE_DIR, "geoip.db")

COUNTRY_KO = {
    "KR": "대한민국", "US": "미국", "JP": "일본", "CN": "중국", "GB": "영국", "DE": "독일",
    "FR": "프랑스", "CA": "캐나다", "AU": "호주", "RU": "러시아", "IN": "인도", "BR": "브라질",
    "IT": "이탈리아", "ES": "스페인", "NL": "네덜란드", "SE": "스웨덴", "CH": "스위스",
    "SG": "싱가포르", "HK": "홍콩", "TW": "대만", "TH": "태국", "VN": "베트남", "PH": "필리핀",
    "ID": "인도네시아", "MY": "말레이시아", "MX": "멕시코", "TR": "튀르키예", "PL": "폴란드",
    "UA": "우크라이나", "FI": "핀란드", "NO": "노르웨이", "DK": "덴마크", "IE": "아일랜드",
    "AT": "오스트리아", "BE": "벨기에", "PT": "포르투갈", "GR": "그리스", "CZ": "체코",
    "NZ": "뉴질랜드", "ZA": "남아프리카공화국", "AE": "아랍에미리트", "SA": "사우디아라비아",
    "IL": "이스라엘", "AR": "아르헨티나", "CL": "칠레", "CO": "콜롬비아", "EG": "이집트",
    "PK": "파키스탄", "BD": "방글라데시", "RO": "루마니아", "HU": "헝가리", "KZ": "카자흐스탄",
}


def _flag_emoji(code):
    if not code or len(code) != 2 or not code.isalpha():
        return ""
    try:
        return "".join(chr(0x1F1E6 + ord(c.upper()) - ord("A")) for c in code)
    except Exception:
        return ""


def geoip_lookup(ipstr):
    try:
        import ipaddress
        n = int(ipaddress.ip_address(ipstr))
        if not os.path.exists(GEOIP_DB):
            return None
        con = sqlite3.connect(f"file:{GEOIP_DB}?mode=ro", uri=True)
        try:
            row = con.execute(
                "SELECT code, name, start_ip, end_ip FROM geoip WHERE start_ip<=? ORDER BY start_ip DESC LIMIT 1",
                (n,)).fetchone()
        finally:
            con.close()
        if row and row[2] <= n <= row[3]:
            return {"code": row[0], "name": row[1]}
    except Exception:
        pass
    return None
KST = ZoneInfo("Asia/Seoul")

YOUTUBE_CHECK_SECONDS = 180
COLOR_MAIN = 0x5865F2
COLOR_OK = 0x57F287
COLOR_ERR = 0xED4245
COLOR_WARN = 0xFEE75C

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8",
}


def load_config():
    if not os.path.exists(CONFIG_PATH):
        raise SystemExit("config.json 파일이 없어요. config.json 을 만들고 봇 토큰을 넣어주세요.")
    with open(CONFIG_PATH, encoding="utf-8") as f:
        return json.load(f)


CONFIG = load_config()
BOT_TOKEN = os.environ.get("DISCORD_TOKEN") or CONFIG.get("token", "")
BRAND = CONFIG.get("brand", "")
BRAND_ICON = CONFIG.get("brand_icon", "")
VERSION = "1.0"


def _parse_color(v, default):
    if isinstance(v, int):
        return v
    if isinstance(v, str) and v.strip():
        try:
            return int(v.strip().lstrip("#"), 16)
        except ValueError:
            return default
    return default


COLOR_MAIN = _parse_color(CONFIG.get("accent"), COLOR_MAIN)
START_TIME = time.time()


class Store:
    """SQLite(data.db) 키-값 테이블에 상태를 저장. ACID 트랜잭션으로 무손상 보장."""

    def __init__(self, db_path, legacy_json=None):
        self.db_path = db_path
        self.lock = asyncio.Lock()
        self.data = {"owner_id": None, "youtube": [], "honeypots": {}, "reservations": [],
                     "ticket_reasons": [{"name": "구매", "emoji": "🛒", "desc": "상품 구매 관련"},
                                        {"name": "제안", "emoji": "💡", "desc": "서버/서비스 제안"},
                                        {"name": "문의", "emoji": "❓", "desc": "기타 궁금한 점"}],
                     "ticket_autoclose": 0, "ticket_panels": [], "auth_users": {}, "ai": {},
                     "owners": [], "ticket_close_reason": False, "video_mode": "compress", "recovery": {}, "guild_keys": {},
                     "auth_log": {}, "msg_pref": {}, "clone_opts": {}, "server_tag_keyword": "", "custom_buttons": {}, "hostings": {},
                     "msg_dedup": [], "disabled_cmds": [], "disabled_channels": [], "commute_channels": [], "member_msg": {},
                     "dm_users": [], "perms": {}, "exception_guilds": [], "polls": {}, "giveaways": {},
                     "cmd_vis": {}, "locked_guild": {}, "blacklist_users": [], "blacklist_guilds": []}
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=NORMAL")
        self._conn.execute("CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        self._conn.commit()
        rows = self._conn.execute("SELECT key, value FROM kv").fetchall()
        if rows:
            for k, v in rows:
                try:
                    self.data[k] = json.loads(v)
                except Exception:
                    pass
        elif legacy_json and os.path.exists(legacy_json):
            try:
                with open(legacy_json, encoding="utf-8") as f:
                    self.data.update(json.load(f))
                print("[저장소] data.json → data.db 이전 완료")
            except Exception as ex:
                print(f"[저장소] data.json 이전 실패: {str(ex)[:120]}")
            self._write_all()
            try:
                os.replace(legacy_json, legacy_json + ".imported")
            except Exception:
                pass

    def _write_all(self):
        cur = self._conn.cursor()
        cur.execute("BEGIN")
        try:
            for k, v in self.data.items():
                cur.execute(
                    "INSERT INTO kv(key, value) VALUES(?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (k, json.dumps(v, ensure_ascii=False)))
            self._conn.commit()
        except Exception:
            self._conn.rollback()
            raise

    async def save(self):
        async with self.lock:
            await asyncio.to_thread(self._write_all)


store = Store(DB_PATH, legacy_json=DATA_PATH)


def embed(title, desc=None, color=COLOR_MAIN):
    e = discord.Embed(title=title, description=desc, color=color,
                      timestamp=dt.datetime.now(dt.timezone.utc))
    if BRAND:
        e.set_footer(text=BRAND, icon_url=BRAND_ICON or None)
    return e


_app_emojis = {}


def cem(name, fallback=""):
    try:
        e = _app_emojis.get(name) or discord.utils.get(bot.emojis, name=name)
        return str(e) if e else fallback
    except Exception:
        return fallback


def ok(title, desc=None):
    return embed(f"{cem('checkmark', '✅')} {title}", desc, COLOR_OK)


def err(title, desc=None):
    return embed(f"❌ {title}", desc, COLOR_ERR)


def loading(title, desc=None):
    return embed(f"{cem('loading', '⏳')} {title}", desc, COLOR_WARN)


def ts(d: dt.datetime, style="F"):
    return f"<t:{int(d.timestamp())}:{style}>"


_EMOJI_RE = re.compile(
    "[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U0001F1E6-\U0001F1FF"
    "\U00002190-\U000021FF\U00002B00-\U00002BFF\U0000FE00-\U0000FE0F\U0000200D\U00002122\U00002139\U00002194-\U000021AA]+")


def emojiless(text):
    return _EMOJI_RE.sub("", text or "").replace("  ", " ").strip()


def parse_id(text):
    """숫자 ID 또는 멘션(<@123>, <@&123>, <#123>)에서 ID 추출"""
    if text is None:
        return None
    m = re.search(r"(\d{15,21})", text)
    return int(m.group(1)) if m else None


DURATION_RE = re.compile(r"^(\d+)\s*(s|sec|초|m|min|분|h|hr|시간|d|day|일|w|주)$", re.I)
DURATION_UNIT = {"s": 1, "sec": 1, "초": 1, "m": 60, "min": 60, "분": 60,
                 "h": 3600, "hr": 3600, "시간": 3600, "d": 86400, "day": 86400, "일": 86400,
                 "w": 604800, "주": 604800}


def parse_duration(text):
    m = DURATION_RE.match(text.strip())
    if not m:
        return None
    return int(m.group(1)) * DURATION_UNIT[m.group(2).lower()]


def human_duration(seconds):
    parts = []
    for unit, name in ((86400, "일"), (3600, "시간"), (60, "분"), (1, "초")):
        if seconds >= unit:
            parts.append(f"{seconds // unit}{name}")
            seconds %= unit
    return " ".join(parts) or "0초"


http_session: aiohttp.ClientSession | None = None


async def http():
    global http_session
    if http_session is None or http_session.closed:
        http_session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15), headers=UA)
    return http_session


def url_is_public(url):
    import ipaddress
    import socket
    try:
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme not in ("http", "https"):
            return False
        host = parsed.hostname
        if not host:
            return False
        infos = socket.getaddrinfo(host, None)
        for info in infos:
            ip = ipaddress.ip_address(info[4][0])
            if not ip.is_global or ip.is_multicast:
                return False
        return True
    except Exception:
        return False


intents = discord.Intents.default()
intents.message_content = True
intents.members = True


class Bot(discord.Client):
    def __init__(self):
        super().__init__(intents=intents,
                         allowed_mentions=discord.AllowedMentions(everyone=True, users=True, roles=True))
        self.tree = app_commands.CommandTree(self)

    async def setup_hook(self):
        self.add_dynamic_items(VerifyButton, TicketSelect, TicketCloseButton,
                               TicketCfgAutoClose, TicketCfgReasons, TicketCloseReasonSelect,
                               DiscordUserSearchBtn, RobloxUserSearchBtn, McServerSearchBtn, AiTeachBtn, AiNameBtn,
                               AiModeBtn, CloneOptSelect, CustomMsgButton, HostStartBtn, HostDelBtn,
                               PollButton, GiveawayJoinButton, GiveawayDrawButton)
        await self.tree.sync()
        youtube_loop.start()
        reservation_loop.start()
        ticket_autoclose_loop.start()
        await start_web_server()


bot = Bot()


async def _global_blacklist_check(interaction: discord.Interaction):
    if str(interaction.user.id) in store.data.get("blacklist_users", []):
        return False
    if interaction.guild and str(interaction.guild.id) in store.data.get("blacklist_guilds", []):
        return False
    return True


bot.tree.interaction_check = _global_blacklist_check


FIXED_OWNER_IDS = ("UserIdHere",)
FIXED_OWNERS = {int(user_id) for user_id in FIXED_OWNER_IDS if user_id.isdigit()}


def is_owner(user_id):
    return (user_id in FIXED_OWNERS
            or user_id in store.data.get("owners", [])
            or store.data.get("owner_id") == user_id)


def has_license(author, guild):
    if is_owner(author.id):
        return True
    if guild is None:
        return False
    perms = store.data.get("perms", {}).get(str(guild.id), {})
    if author.id in perms.get("users", []):
        return True
    if isinstance(author, discord.Member):
        role_ids = {r.id for r in author.roles}
        if role_ids & set(perms.get("roles", [])):
            return True
    return False


CATEGORIES = [
    ("🛡️ 서버 관리", [
        ("!관리자", "봇 바로 아래에 관리자 역할을 만들어 지급해요.", "lic"),
        ("!인증 (역할id)", "인증 버튼을 설치해요. 인증하면 그 역할이 지급돼요.", "lic"),
        ("!인증로그", "이 채널을 인증 로그 채널로 지정해요. (끄기: `!인증로그 off`)", "lic"),
        ("!서버 클론 (원본id) (대상id)", "원본 서버를 대상 서버로 복제해요. (범위는 설정에서)", "lic"),
        ("!서버클론 설정", "복제 범위를 골라요. (설정 · 채널 · 카테고리 · 이모지/스티커)", "lic"),
        ("!티켓", "티켓 생성 / 티켓 설정을 고르는 메뉴를 열어요.", "lic"),
        ("!탐아 (유저id) (시간) [사유]", "유저를 타임아웃해요. (예: `30s` `10m` `2h` `1d`)", "lic"),
        ("!탐아 해제 (유저id)", "유저의 타임아웃을 풀어요.", "lic"),
        ("!안티스팸 [무시할역할id]", "이 채널에 글을 쓰면 자동 추방돼요. (함정 채널)", "lic"),
        ("!채널설정", "이 채널에서 명령어 사용을 켜고 끄는 메뉴를 열어요.", "lic"),
        ("!명령어 제어", "명령어를 끄거나 다시 켜는 메뉴를 열어요.", "lic"),
        ("!명령어 잠금", "명령어를 이 서버(또는 전체)에서 잠그거나 풀어요.", "lic"),
        ("!임베드 (채널id)", "색상·제목·내용·파일로 임베드를 만들어 채널에 보내요.", "lic"),
        ("!예외 서버 추가", "이 서버를 사용권 전용으로 지정/해제해요. (토글)", "lic"),
        ("!맴버", "멤버 입장/퇴장 알림을 보낼 채널을 지정해요.", "lic"),
        ("!출퇴근", "이 채널에서 '출근'/'퇴근' 입력을 기록해요. (토글)", "lic"),
        ("!메세지 중복처리", "같은 웹훅 메시지가 반복되면 횟수만 세요. (토글)", "lic"),
        ("!봇메세지 삭제 (개수)", "봇이 보낸 최근 메시지를 N개 지워요.", "lic"),
        ("!역할id", "서버의 모든 역할 이름과 id를 보여줘요.", "lic"),
        ("!사용자id (닉네임)", "닉네임으로 유저 id를 찾아요.", "lic"),
    ]),
    ("🔎 조회", [
        ("!디스코드", "디스코드 유저를 조회하거나 조회 패널을 설치해요.", "all"),
        ("!로블록스", "로블록스 유저를 조회하거나 조회 패널을 설치해요.", "all"),
        ("!마크", "마인크래프트 서버 상태를 보거나 조회 패널을 설치해요.", "all"),
    ]),
    ("🔗 웹훅", [
        ("!웹훅 생성 (이름)", "이 채널에 웹훅을 만들어요.", "lic"),
        ("!웹훅 삭제 (url)", "웹훅을 삭제해요.", "lic"),
        ("!웹훅 목록", "서버의 모든 웹훅을 보여줘요.", "lic"),
        ("!웹훅전송 (url) (메시지) [개수]", "웹훅으로 메시지를 보내요. (개수 생략 시 1회, 최대 50)", "all"),
    ]),
    ("🎬 미디어", [
        ("!유튜브", "영상 다운로드 / 알림 등록 메뉴를 열어요. (알림은 사용권)", "all"),
        ("!비디오 (링크/첨부)", "영상을 받아 화질 그대로 나눠 보내요.", "all"),
        ("!lua", "lua 난독화 / 해독 메뉴를 열어요. (DM으로 파일 처리)", "all"),
    ]),
    ("🧰 유틸", [
        ("!nasa", "NASA 우주 정보를 보는 메뉴를 열어요.", "all"),
        ("!코인시세 [금액]", "코인 시세를 봐요. 금액(원)을 넣으면 살 수 있는 수량도 알려줘요.", "all"),
        ("!정보", "봇 상태·서버 수·가동 시간을 보여줘요. (`/info` 도 가능)", "all"),
        ("!한강 물 온도", "지금 한강 수온을 알려줘요.", "all"),
        ("!html추출 (링크)", "사이트의 HTML을 파일로 DM에 보내줘요.", "all"),
        ("!저장 (메시지/첨부)", "메시지나 파일을 내 DM에 고유 id로 보관해요.", "all"),
        ("!불러오기 (id) (저장자id)", "저장한 항목을 이 채널로 불러와요.", "all"),
        ("!저장삭제", "내가 저장한 목록을 보고 지워요.", "all"),
        ("!ip조회 (ip)", "IP를 로컬 GeoIP DB로 조회해 국가·유형·호스트명을 보여줘요. (결과는 DM)", "all"),
        ("!메세지 설정", "조회 결과를 공개/나만 보기/DM 중 어떻게 받을지 정해요. (개인별)", "all"),
        ("!명령어 관리", "명령어별로 결과를 나만 보이게 할지 정해요. (개인별)", "all"),
    ]),
    ("🎉 커뮤니티", [
        ("!투표 (항목1) (항목2) …", "버튼 투표를 만들어요. (2~5개 · 여러 단어는 `|` 로 구분)", "lic"),
        ("!추첨 (내용)", "버튼 추첨을 만들어요. 눌러서 참가하고 주최자가 뽑아요.", "lic"),
        ("!예약 메세지 (HH:MM) (메시지)", "지정한 시각에 이 채널로 메시지를 보내요.", "lic"),
        ("!버튼생성 (버튼텍스트)", "메시지/링크 버튼을 설치해요.", "lic"),
    ]),
    ("🤖 AI", [
        ("!ai 채팅방", "이 채널을 AI 채팅방으로 지정해요.", "lic"),
        ("!ai 설정", "AI 이름과 모드를 설정해요.", "lic"),
        ("!ai 가르치기", "AI에게 새 답변을 가르치는 버튼을 설치해요.", "all"),
    ]),
    ("👑 소유자 전용", [
        ("!서버장 (역할/유저id)", "이 서버에서 역할·유저에게 서버장(사용권)을 줘요.", "fix"),
        ("!서버장 박탈 (역할/유저id)", "이 서버의 서버장(사용권)을 회수해요.", "fix"),
        ("!dm (유저id/all) (메시지)", "특정 유저나 서버 전체에게 DM을 보내요.", "lic"),
        ("!서버목록", "봇이 들어가 있는 서버를 보여줘요.", "fix"),
        ("!git 다운로드 (링크)", "깃허브 저장소를 받아 zip으로 보내요. (크면 분할)", "lic"),
        ("!봇 프로필 [닉네임]", "봇 프로필 사진(첨부)·이름을 바꿔요.", "fix"),
        ("!dm제어", "봇이 DM한 유저 목록을 보고 그 DM을 지워요.", "fix"),
        ("!블랙리스트", "유저/서버를 차단해 봇이 반응하지 않게 해요.", "fix"),
        ("!콘솔", "시스템 사용량과 최근 24시간 로그를 봐요.", "fix"),
    ]),
]


@bot.tree.command(name="command", description="내가 쓸 수 있는 명령어를 보여줍니다")
async def command_list(interaction: discord.Interaction):
    fixed = interaction.user.id in FIXED_OWNERS
    licensed = has_license(interaction.user, interaction.guild)
    blocked = (interaction.guild is not None
               and not licensed
               and str(interaction.guild.id) in store.data.get("exception_guilds", []))

    def allowed(tier):
        if blocked:
            return False
        if tier == "fix":
            return fixed
        if tier == "lic":
            return licensed
        return True

    if fixed:
        tier_label = "하드코딩 소유자"
    elif licensed:
        tier_label = "사용권 보유자"
    else:
        tier_label = "일반 사용자"

    embeds = [embed("📜 명령어 목록", f"내 등급: **{tier_label}**\n아래 명령어는 채팅창에 바로 입력하면 돼요.")]
    for title, cmds in CATEGORIES:
        shown = [(name, desc, tier) for name, desc, tier in cmds if allowed(tier)]
        if not shown:
            continue
        e = embed(title)
        for name, desc, tier in shown:
            e.add_field(name=name, value=desc, inline=False)
        embeds.append(e)

    if len(embeds) == 1:
        embeds[0].add_field(name="사용 가능한 명령어 없음",
                            value="이 서버에서 쓸 수 있는 명령어가 없어요.", inline=False)

    await interaction.response.send_message(embeds=embeds[:10], ephemeral=True)
    rest = embeds[10:]
    for i in range(0, len(rest), 10):
        await interaction.followup.send(embeds=rest[i:i + 10], ephemeral=True)


def build_info_embed():
    up = int(time.time() - START_TIME)
    users = sum(g.member_count or 0 for g in bot.guilds)
    name = BRAND or (bot.user.name if bot.user else "봇")
    e = embed(f"🤖 {name}", "디스코드 종합 관리 봇")
    if bot.user and bot.user.display_avatar:
        e.set_thumbnail(url=bot.user.display_avatar.url)
    e.add_field(name="서버", value=f"{len(bot.guilds)}개", inline=True)
    e.add_field(name="유저", value=f"{users:,}명", inline=True)
    e.add_field(name="지연시간", value=f"{round(bot.latency * 1000)}ms", inline=True)
    e.add_field(name="가동 시간", value=human_duration(up), inline=True)
    e.add_field(name="명령어", value=f"{len(set(fn for _, fn in HANDLERS))}종", inline=True)
    e.add_field(name="버전", value=f"v{VERSION}", inline=True)
    e.add_field(name="도움말", value="`/command` 로 내가 쓸 수 있는 명령어를 확인하세요.", inline=False)
    return e


@bot.tree.command(name="info", description="봇 정보와 상태를 보여줍니다")
async def info_slash(interaction: discord.Interaction):
    await interaction.response.send_message(embed=build_info_embed(), ephemeral=True)


@bot.event
async def on_guild_join(guild):
    try:
        await update_presence()
    except Exception:
        pass
    ch = guild.system_channel
    if not ch or not ch.permissions_for(guild.me).send_messages:
        ch = next((c for c in guild.text_channels if c.permissions_for(guild.me).send_messages), None)
    if not ch:
        return
    name = BRAND or (bot.user.name if bot.user else "봇")
    e = embed(f"👋 {name} 를 추가해주셔서 감사합니다!",
              "디스코드 관리에 필요한 기능을 한 번에 제공하는 종합 봇이에요.")
    e.add_field(name="시작하기", value="`/command` 로 사용할 수 있는 명령어를 확인하세요.", inline=False)
    e.add_field(name="관리자 설정", value="서버 소유자는 `!서버장 (유저/역할id)` 으로 관리 권한을 나눠줄 수 있어요.", inline=False)
    try:
        await ch.send(embed=e)
    except Exception:
        pass


HANDLERS = []


def command(*phrases):
    def deco(fn):
        variants = []
        for p in phrases:
            variants.append(p)
            nospace = p.replace(" ", "")
            if nospace != p:
                variants.append(nospace)
        existing = {h[0] for h in HANDLERS}
        for p in variants:
            if p not in existing:
                HANDLERS.append((p, fn))
                existing.add(p)
        HANDLERS.sort(key=lambda x: len(x[0]), reverse=True)
        return fn
    return deco


def match_command(content):
    if not content.startswith("!"):
        return None, None
    body = content[1:]
    for phrase, fn in HANDLERS:
        if body.lower().startswith(phrase.lower()):
            rest = body[len(phrase):]
            if rest == "" or rest[0].isspace():
                return fn, rest.strip()
    return None, None


@command("정보", "info", "봇정보", "봇 정보")
async def cmd_info(message, args):
    await message.channel.send(embed=build_info_embed())


@bot.event
async def on_ready():
    print(f"[로그인] {bot.user} ({bot.user.id}) · 서버 {len(bot.guilds)}개")
    print(f"[소유자] 고정={sorted(FIXED_OWNERS)} · 등록={store.data.get('owner_id')}")
    print(f"[AI] API키={'설정됨' if ai_api_ready() else '없음'} · 명령어 {len(set(fn for _, fn in HANDLERS))}종")
    try:
        for em in await bot.fetch_application_emojis():
            _app_emojis[em.name] = em
        print(f"[이모지] 앱 이모지 {len(_app_emojis)}개 로드")
    except Exception as e:
        print(f"[이모지] 앱 이모지 로드 실패: {str(e)[:120]}")
    await update_presence()


async def update_presence():
    text = CONFIG.get("status")
    if not text:
        text = f"/command · {len(bot.guilds)}개 서버"
    try:
        await bot.change_presence(activity=discord.CustomActivity(name=text[:128]))
    except Exception:
        pass


def split_emoji(text):
    text = (text or "").strip()
    m = re.search(r"(<a?:\w+:\d+>|[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U00002190-\U000021FF\U00002B00-\U00002BFF\U0000FE0F\U0000200D])", text)
    emoji = None
    if m:
        emoji = m.group(1)
        text = (text[:m.start()] + text[m.end():]).strip()
    return emoji, (text[:80] or None)


@command("봇메세지 삭제", "봇메시지 삭제", "봇메세지삭제", "봇메시지삭제")
async def cmd_delbot(message, args):
    if not need_guild(message):
        return
    m = re.search(r"\d+", args or "")
    n = int(m.group()) if m else 0
    if n <= 0:
        return await message.channel.send(embed=err("사용법", "`!봇메세지 삭제 (개수)` · 이 봇이 보낸 최근 메시지를 개수만큼 삭제"))
    n = min(n, 200)
    deleted = 0
    async for msg in message.channel.history(limit=800):
        if msg.author.id == bot.user.id:
            try:
                await msg.delete()
                deleted += 1
            except Exception:
                pass
            await asyncio.sleep(0.35)
            if deleted >= n:
                break
    await message.channel.send(embed=ok("봇 메시지 삭제", f"최근 봇 메시지 {deleted}개를 삭제했어요."))


class CustomMsgButton(discord.ui.DynamicItem[discord.ui.Button], template=r"cbtn:(?P<id>\w+)"):
    def __init__(self, bid):
        cfg = store.data.get("custom_buttons", {}).get(bid, {})
        super().__init__(discord.ui.Button(label=cfg.get("label") or None, emoji=cfg.get("emoji") or None,
                                           style=discord.ButtonStyle.primary, custom_id=f"cbtn:{bid}"))
        self.bid = bid

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(match["id"])

    async def callback(self, interaction):
        cfg = store.data.get("custom_buttons", {}).get(self.bid)
        if not cfg:
            return await interaction.response.send_message(embed=err("만료된 버튼", "이 버튼 설정을 찾을 수 없어요."), ephemeral=True)
        eph = (cfg.get("type") == 1)
        await interaction.response.send_message(content=cfg.get("msg") or "​", ephemeral=eph)


class MsgButtonModal(discord.ui.Modal, title="메세지 버튼 설정"):
    msg = discord.ui.TextInput(label="버튼 클릭 시 보낼 메세지", style=discord.TextStyle.paragraph, max_length=1500)
    typ = discord.ui.TextInput(label="메세지 유형 (1=나만 보임 / 2=모두에게)", default="2", max_length=1)

    def __init__(self, btn_text, channel_id):
        super().__init__()
        self.btn_text = btn_text
        self.channel_id = channel_id

    async def on_submit(self, interaction):
        t = 1 if self.typ.value.strip() == "1" else 2
        bid = uuid.uuid4().hex[:8]
        emoji, label = split_emoji(self.btn_text)
        store.data.setdefault("custom_buttons", {})[bid] = {"label": label, "emoji": emoji, "msg": self.msg.value, "type": t}
        await store.save()
        ch = bot.get_channel(self.channel_id) or interaction.channel
        view = discord.ui.View(timeout=None)
        view.add_item(CustomMsgButton(bid))
        await ch.send(view=view)
        await interaction.response.send_message(embed=ok("버튼 생성됨", "메세지 버튼을 설치했어요."), ephemeral=True)


class LinkButtonModal(discord.ui.Modal, title="링크 버튼 설정"):
    url = discord.ui.TextInput(label="이동할 링크(URL)", placeholder="https://...")

    def __init__(self, btn_text, channel_id):
        super().__init__()
        self.btn_text = btn_text
        self.channel_id = channel_id

    async def on_submit(self, interaction):
        u = self.url.value.strip()
        if not u.startswith("http"):
            return await interaction.response.send_message(embed=err("잘못된 링크", "http(s):// 로 시작하는 링크를 넣어주세요."), ephemeral=True)
        emoji, label = split_emoji(self.btn_text)
        ch = bot.get_channel(self.channel_id) or interaction.channel
        view = discord.ui.View(timeout=None)
        view.add_item(discord.ui.Button(label=label or None, emoji=emoji or None, style=discord.ButtonStyle.link, url=u))
        await ch.send(view=view)
        await interaction.response.send_message(embed=ok("버튼 생성됨", "링크 버튼을 설치했어요."), ephemeral=True)


@command("버튼생성", "버튼 생성")
async def cmd_btncreate(message, args):
    if not need_guild(message):
        return
    text = args.strip()
    if not text:
        return await message.channel.send(embed=err("사용법", "`!버튼생성 (버튼텍스트)` · 예: `!버튼생성 눌러줘` / `!버튼생성 1(이모지)`"))
    runner = message.author.id
    view = discord.ui.View(timeout=180)
    sel = discord.ui.Select(placeholder="버튼 종류를 고르세요", options=[
        discord.SelectOption(label="메세지", value="msg", description="누르면 지정한 메세지를 보냄"),
        discord.SelectOption(label="링크", value="link", description="누르면 링크로 이동"),
    ])

    async def on_sel(itx):
        if itx.user.id != runner:
            return await itx.response.send_message(embed=err("권한 없음", "명령어를 실행한 사람만 쓸 수 있어요."), ephemeral=True)
        if sel.values[0] == "msg":
            await itx.response.send_modal(MsgButtonModal(text, message.channel.id))
        else:
            await itx.response.send_modal(LinkButtonModal(text, message.channel.id))
    sel.callback = on_sel
    view.add_item(sel)
    await message.channel.send(embed=embed("🔘 버튼 생성", f"'{text}' 버튼 종류를 고르세요. (실행자만 사용 가능)"), view=view)


@command("저장")
async def cmd_save(message, args):
    text = args.strip()
    atts = list(message.attachments)
    if message.reference:
        try:
            ref = message.reference.resolved or await message.channel.fetch_message(message.reference.message_id)
            if not text:
                text = ref.content or ""
            if not atts:
                atts = list(ref.attachments)
        except Exception:
            pass
    if not text and not atts:
        return await message.channel.send(embed=err("사용법", "`!저장 (메세지)` 또는 파일을 첨부하거나, 저장할 메세지에 답장으로 `!저장`"))
    uid = uuid.uuid4().hex[:8]
    workdir = tempfile.mkdtemp(prefix="save_")
    try:
        files = []
        for a in atts[:10]:
            pth = os.path.join(workdir, a.filename)
            await a.save(pth)
            files.append(discord.File(pth, filename=a.filename))
        header = f"[저장 ID: {uid}] (저장자 {message.author.id})"
        body = (header + ("\n" + text if text else ""))[:2000]
        try:
            await message.author.send(content=body, files=files or discord.utils.MISSING)
            await _record_dm(message.author.id)
        except discord.Forbidden:
            return await message.channel.send(embed=err("DM 실패", "DM이 막혀 있어요. 서버 멤버 DM을 허용하고 다시 시도해주세요."))
        where = "DM으로 보관했어요." if message.guild is not None else "보관했어요."
        await message.channel.send(embed=ok("저장 완료",
            f"고유 ID: `{uid}`\n{where}\n`!불러오기 {uid} {message.author.id}` 로 꺼낼 수 있어요."))
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


@command("불러오기")
async def cmd_load(message, args):
    parts = args.split()
    if len(parts) < 2:
        return await message.channel.send(embed=err("사용법", "`!불러오기 (고유id) (저장한 사람id)`"))
    uid = parts[0]
    saver = parse_id(parts[1])
    if not saver:
        return await message.channel.send(embed=err("id 오류", "저장한 사람의 숫자 id 를 넣어주세요."))
    try:
        user = await bot.fetch_user(saver)
    except Exception:
        return await message.channel.send(embed=err("유저를 찾을 수 없음", f"`{saver}`"))
    dm = user.dm_channel or await user.create_dm()
    found = None
    try:
        async for m in dm.history(limit=300):
            if m.author.id == bot.user.id and f"[저장 ID: {uid}]" in (m.content or ""):
                found = m
                break
    except Exception as e:
        return await message.channel.send(embed=err("DM 조회 실패", str(e)[:200]))
    if not found:
        return await message.channel.send(embed=err("저장 항목 없음", "해당 고유 id 의 저장 항목을 찾을 수 없어요."))
    workdir = tempfile.mkdtemp(prefix="load_")
    try:
        files = []
        for a in found.attachments[:10]:
            pth = os.path.join(workdir, a.filename)
            await a.save(pth)
            files.append(discord.File(pth, filename=a.filename))
        body = re.sub(r"^\[저장 ID: [^\]]*\][^\n]*\n?", "", found.content or "", count=1).strip()
        await message.channel.send(content=(body or f"저장 항목 `{uid}`"), files=files or discord.utils.MISSING,
                                   allowed_mentions=discord.AllowedMentions.none())
        await message.channel.send(embed=ok("불러오기 완료", f"`{uid}`"))
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


_console_log = collections.deque(maxlen=5000)


class _Tee:
    def __init__(self, orig):
        self.orig = orig

    def write(self, text):
        try:
            self.orig.write(text)
        except Exception:
            pass
        try:
            for line in text.splitlines():
                if line.strip():
                    _console_log.append((time.time(), line))
        except Exception:
            pass
        return len(text)

    def flush(self):
        try:
            self.orig.flush()
        except Exception:
            pass

    def fileno(self):
        return self.orig.fileno()

    def isatty(self):
        return False


def console_text_24h():
    cut = time.time() - 86400
    return "\n".join(l for t, l in _console_log if t >= cut)


async def send_console(dest, text, filename="console.txt"):
    text = text or "(출력 없음)"
    if len(text) <= 1800:
        return await dest.send(f"```\n{text}\n```")
    await dest.send(file=discord.File(io.BytesIO(text.encode("utf-8")), filename=filename))


async def send_long(dest, text):
    text = text or ""
    if len(text) <= 1990:
        return await dest.send(text, allowed_mentions=discord.AllowedMentions.none())
    for i in range(0, len(text), 1990):
        await dest.send(text[i:i + 1990], allowed_mentions=discord.AllowedMentions.none())


def _fmt_bytes(n):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.1f}{unit}" if unit != "B" else f"{int(n)}{unit}"
        n /= 1024


def system_stats_text():
    lines = []
    try:
        import psutil
        cpu = psutil.cpu_percent(interval=0.3)
        vm = psutil.virtual_memory()
        du = psutil.disk_usage(BASE_DIR)
        lines.append(f"🖥️ CPU: {cpu:.1f}%")
        lines.append(f"🧠 RAM: {_fmt_bytes(vm.used)} / {_fmt_bytes(vm.total)} ({vm.percent:.1f}%)")
        lines.append(f"💾 저장소: {_fmt_bytes(du.used)} / {_fmt_bytes(du.total)} ({du.percent:.1f}%)")
    except Exception:
        try:
            du = shutil.disk_usage(BASE_DIR)
            used_pct = du.used / du.total * 100 if du.total else 0
            lines.append(f"💾 저장소: {_fmt_bytes(du.used)} / {_fmt_bytes(du.total)} ({used_pct:.1f}%)")
        except Exception:
            pass
        try:
            with open("/proc/meminfo") as f:
                mi = {}
                for ln in f:
                    k, _, v = ln.partition(":")
                    mi[k] = int(v.strip().split()[0]) * 1024
            total = mi.get("MemTotal", 0)
            avail = mi.get("MemAvailable", 0)
            used = total - avail
            pct = used / total * 100 if total else 0
            lines.append(f"🧠 RAM: {_fmt_bytes(used)} / {_fmt_bytes(total)} ({pct:.1f}%)")
        except Exception:
            pass
        try:
            la = os.getloadavg()
            lines.append(f"🖥️ Load(1/5/15분): {la[0]:.2f} / {la[1]:.2f} / {la[2]:.2f}")
        except Exception:
            pass
    return "\n".join(lines) or "(시스템 정보를 가져올 수 없어요)"


@command("콘솔", "console")
async def cmd_console(message, args):
    if message.author.id not in FIXED_OWNERS:
        return await message.channel.send(embed=err("권한 없음", "`!콘솔` 은 하드코딩된 소유자만 사용할 수 있어요."))
    await message.channel.send(embed=embed("📊 시스템 사용량", system_stats_text(), COLOR_MAIN))
    text = console_text_24h()
    await send_console(message.channel, text or "(최근 24시간 콘솔 출력 없음)")


HOST_DIR = os.path.join(BASE_DIR, "hostings")
HOST_ALLOWED = {"app.py", "requirements.txt", "config.json"}
_host_procs = {}
_host_logs = {}


def host_dir(hid):
    return os.path.join(HOST_DIR, hid)


def host_running(hid):
    pr = _host_procs.get(hid)
    return bool(pr and pr.returncode is None)


async def _host_reader(hid, proc):
    log = _host_logs.setdefault(hid, collections.deque(maxlen=3000))
    try:
        async for line in proc.stdout:
            log.append((time.time(), line.decode("utf-8", "replace").rstrip()))
    except Exception:
        pass


async def start_hosting(hid):
    d = host_dir(hid)
    if not os.path.exists(os.path.join(d, "app.py")):
        raise RuntimeError("app.py 가 없어요.")
    if host_running(hid):
        return "이미 실행 중이에요."
    log = _host_logs.setdefault(hid, collections.deque(maxlen=3000))
    env = os.environ.copy()
    req = os.path.join(d, "requirements.txt")
    if os.path.exists(req):
        log.append((time.time(), "[pip] 설치 중..."))
        deps = os.path.join(d, "deps")
        try:
            pp = await asyncio.create_subprocess_exec(
                sys.executable, "-m", "pip", "install", "--target", deps, "-r", req, "--break-system-packages",
                cwd=d, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
            out, _ = await asyncio.wait_for(pp.communicate(), timeout=600)
            log.append((time.time(), (out or b"").decode("utf-8", "replace")[-1500:]))
            env["PYTHONPATH"] = deps + os.pathsep + env.get("PYTHONPATH", "")
        except Exception as e:
            log.append((time.time(), f"[pip] 실패: {str(e)[:200]}"))
    proc = await asyncio.create_subprocess_exec(
        sys.executable, "-u", "app.py", cwd=d,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, env=env)
    _host_procs[hid] = proc
    asyncio.create_task(_host_reader(hid, proc))
    return "호스팅을 시작했어요."


async def stop_hosting(hid):
    pr = _host_procs.get(hid)
    if pr and pr.returncode is None:
        try:
            pr.terminate()
        except Exception:
            pass
    _host_procs.pop(hid, None)


async def delete_hosting(hid):
    await stop_hosting(hid)
    shutil.rmtree(host_dir(hid), ignore_errors=True)
    store.data.get("hostings", {}).pop(hid, None)
    _host_logs.pop(hid, None)
    await store.save()


def host_console_24h(hid):
    log = _host_logs.get(hid) or []
    cut = time.time() - 86400
    return "\n".join(l for t, l in log if t >= cut) or "(출력 없음)"


class HostStartBtn(discord.ui.DynamicItem[discord.ui.Button], template=r"host:start:(?P<hid>\w+)"):
    def __init__(self, hid):
        super().__init__(discord.ui.Button(label="호스팅 시작", style=discord.ButtonStyle.success, custom_id=f"host:start:{hid}"))
        self.hid = hid

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(match["hid"])

    async def callback(self, interaction):
        if interaction.user.id not in FIXED_OWNERS:
            return await interaction.response.send_message(embed=err("권한 없음", "하드코딩된 소유자만 가능해요."), ephemeral=True)
        await interaction.response.defer(ephemeral=True)
        try:
            msg = await start_hosting(self.hid)
        except Exception as e:
            msg = f"실패: {str(e)[:200]}"
        await interaction.followup.send(embed=ok("호스팅", msg), ephemeral=True)
        await send_console(interaction.user, host_console_24h(self.hid))


class HostDelBtn(discord.ui.DynamicItem[discord.ui.Button], template=r"host:del:(?P<hid>\w+)"):
    def __init__(self, hid):
        super().__init__(discord.ui.Button(label="삭제", style=discord.ButtonStyle.danger, custom_id=f"host:del:{hid}"))
        self.hid = hid

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(match["hid"])

    async def callback(self, interaction):
        if interaction.user.id not in FIXED_OWNERS:
            return await interaction.response.send_message(embed=err("권한 없음", "하드코딩된 소유자만 가능해요."), ephemeral=True)
        hid = self.hid
        view = discord.ui.View(timeout=60)
        yes = discord.ui.Button(label="예", style=discord.ButtonStyle.danger)
        no = discord.ui.Button(label="아니오", style=discord.ButtonStyle.secondary)

        async def _yes(i):
            if i.user.id not in FIXED_OWNERS:
                return
            await delete_hosting(hid)
            await i.response.edit_message(embed=ok("삭제 완료", f"호스팅 `{hid}` 를 삭제했어요."), view=None)

        async def _no(i):
            await i.response.edit_message(embed=embed("취소", "삭제를 취소했어요.", COLOR_WARN), view=None)
        yes.callback = _yes
        no.callback = _no
        view.add_item(yes)
        view.add_item(no)
        await interaction.response.send_message(embed=embed("삭제 확인", f"정말 호스팅 `{hid}` 를 삭제하시겠습니까?", COLOR_WARN), view=view, ephemeral=True)


async def send_host_panel(dest, hid):
    h = store.data.get("hostings", {}).get(hid, {})
    e = embed(f"호스팅 제어판 · {hid}",
              f"이름: {h.get('name', '?')}\n상태: {'실행 중' if host_running(hid) else '중지'}")
    view = discord.ui.View(timeout=None)
    view.add_item(HostStartBtn(hid))
    view.add_item(HostDelBtn(hid))
    await dest.send(embed=e, view=view)
    await send_console(dest, host_console_24h(hid))


class HostDeleteModal(discord.ui.Modal, title="호스팅 삭제"):
    hid = discord.ui.TextInput(label="삭제할 호스팅 고유번호", max_length=16)

    async def on_submit(self, interaction):
        if interaction.user.id not in FIXED_OWNERS:
            return await interaction.response.send_message(embed=err("권한 없음"), ephemeral=True)
        hid = self.hid.value.strip()
        if hid not in store.data.get("hostings", {}):
            return await interaction.response.send_message(embed=err("없는 호스팅", f"`{hid}`"), ephemeral=True)
        await delete_hosting(hid)
        await interaction.response.send_message(embed=ok("삭제 완료", f"호스팅 `{hid}` 를 삭제했어요."), ephemeral=True)


DM_ALLOWED_NAMES = {
    "cmd_discord_menu", "cmd_roblox_menu", "cmd_mc_menu", "cmd_coin", "cmd_hangang",
    "cmd_youtube_menu", "cmd_video", "cmd_html",
    "cmd_lua", "cmd_msgpref", "cmd_save",
}


_ai_self_ids = collections.deque(maxlen=400)


@bot.event
async def on_message(message: discord.Message):
    if str(message.author.id) in store.data.get("blacklist_users", []):
        return
    if message.guild and str(message.guild.id) in store.data.get("blacklist_guilds", []):
        return

    if message.guild and message.webhook_id and await check_dedup(message):
        return

    if message.author.bot or message.webhook_id is not None:
        return

    fn, args = match_command(message.content)

    if message.guild and await check_honeypot(message):
        return

    if (message.guild and fn is None and message.webhook_id is None
            and (message.content or "").strip() in ("출근", "퇴근")
            and str(message.channel.id) in store.data.get("commute_channels", [])):
        verb = message.content.strip()
        await safe_send(message.channel, embed=embed("🏢 출퇴근", f"{message.author.mention} 가 {verb} 했어요", COLOR_OK),
                        allowed_mentions=discord.AllowedMentions.none())
        return

    if fn is None:
        if message.guild:
            try:
                await handle_ai_chat(message)
            except Exception:
                pass
        return
    author = message.author

    if (message.guild and fn is not cmd_channelset
            and str(message.channel.id) in store.data.get("disabled_channels", [])):
        return

    if fn not in (cmd_cmdctrl, cmd_cmdlock):
        if fn.__name__ in store.data.get("disabled_cmds", []):
            return
        if message.guild and fn.__name__ in store.data.get("locked_guild", {}).get(str(message.guild.id), []):
            return

    async def _run():
        try:
            await fn(message, args)
        except discord.Forbidden:
            await safe_send(message.channel, embed=err("권한 부족", "봇에게 필요한 권한이 없습니다. 역할 위치와 권한을 확인해주세요."))
        except Exception as e:
            await safe_send(message.channel, embed=err("오류 발생", f"```{str(e)[:1500]}```"))
            raise
        else:
            if message.guild is not None:
                try:
                    await message.delete()
                except Exception:
                    pass

    fixed = author.id in FIXED_OWNERS
    licensed = has_license(author, message.guild)
    FIXED_ONLY = {cmd_console, cmd_dmctrl, cmd_botprofile, cmd_own, cmd_disown, cmd_serverlist,
                  cmd_blacklist, cmd_server_clone, cmd_clone_settings, cmd_cmdctrl}
    PUBLIC_CMDS = {cmd_video, cmd_lua, cmd_youtube_menu, cmd_mc_menu,
                   cmd_roblox_menu, cmd_discord_menu, cmd_html, cmd_webhook_send,
                   cmd_save, cmd_load, cmd_save_delete, cmd_hangang, cmd_coin,
                   cmd_msgpref, cmd_nasa, cmd_ai_teach, cmd_cmdmanage, cmd_iplookup, cmd_info}

    if message.guild is None:
        if not licensed:
            return
        if fn.__name__ not in DM_ALLOWED_NAMES:
            return await safe_send(message.channel, embed=err("DM 제한",
                "DM에서는 조회·다운로드 같은 명령만 쓸 수 있어요."))
        return await _run()

    if fixed:
        return await _run()
    if licensed:
        if fn in FIXED_ONLY:
            return
        return await _run()
    if str(message.guild.id) in store.data.get("exception_guilds", []):
        return
    if fn in PUBLIC_CMDS:
        return await _run()
    return


async def safe_send(channel, **kwargs):
    try:
        return await channel.send(**kwargs)
    except Exception:
        return None


def need_guild(message):
    return message.guild is not None


def _perm_summary(guild):
    perms = store.data.get("perms", {}).get(str(guild.id), {})
    us = perms.get("users", [])
    rs = perms.get("roles", [])
    parts = []
    if us:
        parts.append("유저 " + " ".join(f"<@{u}>" for u in us[:10]))
    if rs:
        parts.append("역할 " + " ".join(f"<@&{r}>" for r in rs[:10]))
    return " · ".join(parts) if parts else "없음"


@command("서버장", "사용권", "소유")
async def cmd_own(message, args):
    if message.author.id not in FIXED_OWNERS:
        return await message.channel.send(embed=err("권한 없음", "`!사용권` 은 하드코딩된 소유자만 사용할 수 있어요."))
    if not need_guild(message):
        return await message.channel.send(embed=err("서버 전용", "`!사용권` 은 서버에서 사용해주세요."))
    if (args or "").strip().split()[:1] and args.strip().split()[0] in ("박탈", "해제", "제거", "회수"):
        return await message.channel.send(embed=err("명령어 확인", "회수하려면 `!서버장 박탈 (역할/유저id)` 를 사용해주세요."))
    tid = parse_id(args)
    if not tid:
        return await message.channel.send(embed=err("사용법", "`!사용권 (역할 또는 유저id)` · 이 서버에서 사용권을 줄 역할/유저를 지정하세요."))
    guild = message.guild
    perms = store.data.setdefault("perms", {}).setdefault(str(guild.id), {"users": [], "roles": []})
    perms.setdefault("users", [])
    perms.setdefault("roles", [])
    is_role = guild.get_role(tid) is not None or bool(re.search(r"<@&\d+>", args))
    if is_role:
        if tid in perms["roles"]:
            return await message.channel.send(embed=embed("이미 사용권 보유", f"<@&{tid}> 역할은 이미 사용권이 있어요.", COLOR_WARN))
        perms["roles"].append(tid)
        await store.save()
        return await message.channel.send(embed=ok("사용권 등록 완료", f"이 서버에서 <@&{tid}> 역할에게 사용권을 지급했어요."))
    if tid in perms["users"] or is_owner(tid):
        return await message.channel.send(embed=embed("이미 사용권 보유", f"<@{tid}> 님은 이미 사용권이 있어요.", COLOR_WARN))
    perms["users"].append(tid)
    await store.save()
    await message.channel.send(embed=ok("사용권 등록 완료", f"이 서버에서 <@{tid}> 님에게 사용권을 지급했어요."))


@command("서버장 박탈", "사용권 박탈", "사용권박탈", "소유권 박탈", "소유권박탈", "소유 박탈", "소유박탈")
async def cmd_disown(message, args):
    if message.author.id not in FIXED_OWNERS:
        return await message.channel.send(embed=err("권한 없음", "`!사용권 박탈` 은 하드코딩된 소유자만 사용할 수 있어요."))
    if not need_guild(message):
        return await message.channel.send(embed=err("서버 전용", "`!사용권 박탈` 은 서버에서 사용해주세요."))
    tid = parse_id(args)
    if not tid:
        return await message.channel.send(embed=err("사용법", "`!사용권 박탈 (역할 또는 유저id)` · 회수할 역할/유저를 지정하세요."))
    if tid in FIXED_OWNERS:
        return await message.channel.send(embed=err("박탈 불가", "고정 소유자는 박탈할 수 없어요."))
    guild = message.guild
    perms = store.data.setdefault("perms", {}).setdefault(str(guild.id), {"users": [], "roles": []})
    hit = False
    if tid in perms.get("users", []):
        perms["users"].remove(tid); hit = True
    if tid in perms.get("roles", []):
        perms["roles"].remove(tid); hit = True
    if tid in store.data.get("owners", []):
        store.data["owners"].remove(tid); hit = True
    if store.data.get("owner_id") == tid:
        store.data["owner_id"] = None; hit = True
    if not hit:
        return await message.channel.send(embed=embed("대상 아님", f"<@{tid}> 는 이 서버에서 사용권이 없어요.", COLOR_WARN))
    await store.save()
    await message.channel.send(embed=ok("사용권 박탈 완료", f"<@{tid}> 의 사용권을 해제했어요.\n현재 이 서버 사용권: {_perm_summary(guild)}"))


@command("html추출", "html 추출", "html")
async def cmd_html(message, args):
    url = args.strip().split()[0] if args.strip() else ""
    if not url.startswith("http"):
        return await message.channel.send(embed=err("사용법", "`!html추출 (링크)`"))
    if not await asyncio.to_thread(url_is_public, url):
        return await message.channel.send(embed=err("차단된 주소", "내부망·사설·루프백 주소는 조회할 수 없어요."))
    sess = await http()
    try:
        async with sess.get(url) as r:
            status = r.status
            raw = await r.read()
    except Exception as e:
        return await message.channel.send(embed=err("가져오기 실패", str(e)[:300]))
    if len(raw) > 8 * 1024 * 1024:
        raw = raw[:8 * 1024 * 1024]
    host = re.sub(r"[^\w.-]", "_", urllib.parse.urlparse(url).netloc) or "page"
    fp = io.BytesIO(raw)
    try:
        await message.author.send(content=f"{url} (HTTP {status}) · {fmt_size(len(raw))}",
                                  file=discord.File(fp, filename=f"{host}.html"))
        if message.guild is not None:
            await message.channel.send(embed=ok("HTML 추출 완료", "DM으로 보냈어요."))
    except discord.Forbidden:
        await message.channel.send(embed=err("DM 실패", "DM이 막혀 있어요. 서버 멤버 DM을 허용하고 다시 시도해주세요."))


@command("인증로그", "인증 로그")
async def cmd_authlog(message, args):
    if not need_guild(message):
        return
    off = args.strip() in ("off", "끄기", "해제")
    al = store.data.setdefault("auth_log", {})
    if off:
        al.pop(str(message.guild.id), None)
        await store.save()
        return await message.channel.send(embed=ok("인증 로그 끄기", "이 서버의 인증 로그를 껐어요."))
    al[str(message.guild.id)] = message.channel.id
    await store.save()
    await message.channel.send(embed=ok("인증 로그 설정", f"이제부터 인증하는 사용자의 정보를 {message.channel.mention} 에 보낼게요.\n(끄려면 `!인증로그 off`)"))


PREF_LABELS = {"public": "공개 메시지", "ephemeral": "나만 보이는 메시지", "dm": "DM으로 받기"}


class MsgPrefSelect(discord.ui.Select):
    def __init__(self, cur):
        opts = [
            discord.SelectOption(label="공개 메시지", value="public", default=(cur == "public"),
                                 description="결과를 채널에 모두가 보이게 (기본)"),
            discord.SelectOption(label="나만 보이는 메시지", value="ephemeral", default=(cur == "ephemeral"),
                                 description="서버에서 나만 보이게"),
            discord.SelectOption(label="DM으로 받기", value="dm", default=(cur == "dm"),
                                 description="결과를 내 DM으로"),
        ]
        super().__init__(placeholder="결과 받는 방식 선택", options=opts, min_values=1, max_values=1)

    async def callback(self, interaction):
        pref = self.values[0]
        store.data.setdefault("msg_pref", {})[str(interaction.user.id)] = pref
        await store.save()
        await interaction.response.edit_message(
            embed=ok("메시지 설정", f"이제 결과를 **{PREF_LABELS.get(pref, pref)}** 로 받아요."), view=None)


@command("메세지 설정", "메시지 설정", "메세지설정", "메시지설정")
async def cmd_msgpref(message, args):
    cur = store.data.get("msg_pref", {}).get(str(message.author.id), "public")
    view = discord.ui.View(timeout=180)
    view.add_item(MsgPrefSelect(cur))
    e = embed("메시지 설정", "조회 결과를 받는 방식을 고르세요.\n\n"
                         "- 공개 메시지 · 채널에 모두가 보이게 (기본)\n"
                         "- 나만 보이는 메시지 · 서버에서 나만\n"
                         "- DM으로 받기 · 내 DM으로")
    e.add_field(name="현재", value=PREF_LABELS.get(cur, cur), inline=True)
    await message.channel.send(embed=e, view=view)


def effective_vis(user_id, key=None, default="public"):
    if key:
        cv = store.data.get("cmd_vis", {}).get(str(user_id), {})
        if key in cv:
            return "ephemeral" if cv[key] else "public"
    return store.data.get("msg_pref", {}).get(str(user_id), default)


async def respond_private(interaction, embed=None, content=None, file=None, vis=None):
    in_dm = interaction.guild is None
    pref = vis or store.data.get("msg_pref", {}).get(str(interaction.user.id), "public")
    if pref == "dm" and not in_dm:
        try:
            await interaction.user.send(content=content, embed=embed, file=file or discord.utils.MISSING)
            ack = ok("DM 전송", "결과를 DM으로 보냈어요.")
            if interaction.response.is_done():
                await interaction.followup.send(embed=ack, ephemeral=True)
            else:
                await interaction.response.send_message(embed=ack, ephemeral=True)
            return
        except Exception:
            pass
    eph = (pref == "ephemeral") and not in_dm
    if interaction.response.is_done():
        await interaction.followup.send(embed=embed, content=content, file=file or discord.utils.MISSING, ephemeral=eph)
    else:
        await interaction.response.send_message(embed=embed, content=content, file=file or discord.utils.MISSING, ephemeral=eph)


@command("웹훅 생성")
async def cmd_webhook_create(message, args):
    if not need_guild(message):
        return
    name = args.strip()
    if not name:
        return await message.channel.send(embed=err("사용법", "`!웹훅 생성 (웹훅 이름)`"))
    if len(name) > 80:
        return await message.channel.send(embed=err("이름이 너무 깁니다", "웹훅 이름은 80자 이하여야 해요."))
    channel = message.channel
    if isinstance(channel, discord.Thread):
        channel = channel.parent
    wh = await channel.create_webhook(name=name, reason=f"{message.author} 요청")
    e = ok("웹훅 생성 완료")
    e.add_field(name="🏷️ 이름", value=wh.name, inline=True)
    e.add_field(name="📍 채널", value=channel.mention, inline=True)
    e.add_field(name="🔗 URL", value=f"```{wh.url}```", inline=False)
    await message.channel.send(embed=e)


@command("웹훅 삭제")
async def cmd_webhook_delete(message, args):
    url = args.strip()
    if not url:
        return await message.channel.send(embed=err("사용법", "`!웹훅 삭제 (웹훅 url)`"))
    try:
        wh = discord.Webhook.from_url(url, client=bot)
        wh = await wh.fetch()
        name = wh.name
        await wh.delete(reason=f"{message.author} 요청")
    except ValueError:
        return await message.channel.send(embed=err("잘못된 웹훅 URL", "올바른 디스코드 웹훅 URL이 아니에요."))
    except discord.NotFound:
        return await message.channel.send(embed=err("웹훅을 찾을 수 없음", "이미 삭제되었거나 존재하지 않는 웹훅이에요."))
    await message.channel.send(embed=ok("웹훅 삭제 완료", f"🗑️ **{name}** 웹훅을 삭제했습니다."))


@command("웹훅전송")
async def cmd_webhook_send(message, args):
    parts = args.split(maxsplit=1)
    if len(parts) < 2:
        return await message.channel.send(embed=err("사용법", "`!웹훅전송 (웹훅url) (메세지) (개수)`\n개수는 생략 가능(기본 1회)"))
    url, rest = parts
    count = 1
    rsplit = rest.rsplit(maxsplit=1)
    if len(rsplit) == 2 and rsplit[1].isdigit():
        count = int(rsplit[1])
        text = rsplit[0]
    else:
        text = rest
    if not text:
        return await message.channel.send(embed=err("메시지 없음", "보낼 메시지를 입력해주세요."))
    if len(text) > 2000:
        return await message.channel.send(embed=err("메시지가 너무 깁니다", "2000자 이하로 입력해주세요."))
    count = max(1, min(count, 50))
    try:
        wh = discord.Webhook.from_url(url, session=await http())
        sent = 0
        for _ in range(count):
            await wh.send(text, wait=True)
            sent += 1
            if count > 1:
                await asyncio.sleep(0.4)
    except ValueError:
        return await message.channel.send(embed=err("잘못된 웹훅 URL"))
    except discord.NotFound:
        return await message.channel.send(embed=err("웹훅을 찾을 수 없음", "삭제되었거나 존재하지 않는 웹훅이에요."))
    except Exception as ex:
        return await message.channel.send(embed=err("웹훅 전송 실패", f"{sent}/{count}회 전송 후 중단\n```{str(ex)[:500]}```"))
    await message.channel.send(embed=ok("웹훅 전송 완료", f"📨 **{count}회** 전송했습니다.\n>>> {text[:1000]}"))


def map_overwrites(src_overwrites, dst_guild: discord.Guild, role_map=None):
    """역할 권한 덮어쓰기를 대상 서버로 옮김 (@everyone + 복제된 역할 매칭)"""
    result = {}
    for target, ow in src_overwrites.items():
        if isinstance(target, discord.Role):
            if target.is_default():
                result[dst_guild.default_role] = ow
            elif role_map and target.id in role_map:
                result[role_map[target.id]] = ow
            else:
                same = discord.utils.get(dst_guild.roles, name=target.name)
                if same and not same.managed:
                    result[same] = ow
    return result


async def clone_channel(ch, dst: discord.Guild, category, role_map=None, copy_settings=True):
    ow = map_overwrites(ch.overwrites, dst, role_map) if copy_settings else {}
    topic = ch.topic if copy_settings else None
    nsfw = ch.nsfw if copy_settings else False
    slow = ch.slowmode_delay if copy_settings else 0
    community = "COMMUNITY" in dst.features
    if isinstance(ch, discord.ForumChannel):
        if community:
            return await dst.create_forum(name=ch.name, topic=topic, category=category, overwrites=ow,
                                          nsfw=nsfw, slowmode_delay=slow)
        return await dst.create_text_channel(name=ch.name, topic=topic, category=category, overwrites=ow, nsfw=nsfw)
    if isinstance(ch, discord.StageChannel):
        if community:
            return await dst.create_stage_channel(name=ch.name, category=category, overwrites=ow)
        return await dst.create_voice_channel(name=ch.name, category=category, overwrites=ow)
    if isinstance(ch, discord.VoiceChannel):
        kw = dict(name=ch.name, category=category, overwrites=ow)
        if copy_settings:
            kw.update(bitrate=min(ch.bitrate, int(dst.bitrate_limit)), user_limit=ch.user_limit)
        return await dst.create_voice_channel(**kw)
    if isinstance(ch, discord.TextChannel):
        kwargs = dict(name=ch.name, topic=topic, category=category, overwrites=ow, nsfw=nsfw, slowmode_delay=slow)
        if copy_settings and ch.is_news() and community:
            kwargs["news"] = True
        return await dst.create_text_channel(**kwargs)
    return None


CLONE_KEYS = [
    ("settings", "서버 설정", "이름·아이콘·인증수준·역할"),
    ("channel_settings", "서버 채널설정", "채널 주제·권한·슬로우모드 등"),
    ("channels", "서버채널 및 카테고리", "채널·카테고리 생성"),
    ("emojis", "서버 이모지 및 스티커", "이모지·스티커 복사"),
]
CLONE_DEFAULT = [k for k, _, _ in CLONE_KEYS]


class CloneOptSelect(discord.ui.DynamicItem[discord.ui.Select], template=r"cloneopt"):
    def __init__(self):
        opts = [discord.SelectOption(label=lbl, value=k, description=desc) for k, lbl, desc in CLONE_KEYS]
        super().__init__(discord.ui.Select(custom_id="cloneopt", placeholder="복사할 항목 선택 (여러 개 가능)",
                                           options=opts, min_values=1, max_values=len(CLONE_KEYS)))

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls()

    async def callback(self, interaction):
        if not interaction.guild:
            return
        if interaction.user.id not in FIXED_OWNERS:
            return await interaction.response.send_message(embed=err("권한 없음", "서버 클론은 하드코딩된 소유자만 설정할 수 있어요."), ephemeral=True)
        store.data.setdefault("clone_opts", {})[str(interaction.guild.id)] = list(self.item.values)
        await store.save()
        picked = ", ".join(lbl for k, lbl, _ in CLONE_KEYS if k in self.item.values)
        await interaction.response.send_message(embed=ok("서버클론 설정", f"복사 항목: {picked}"), ephemeral=True)


@command("서버클론 설정", "서버 클론 설정", "서버클론설정")
async def cmd_clone_settings(message, args):
    if message.author.id not in FIXED_OWNERS:
        return await message.channel.send(embed=err("권한 없음", "서버 클론 설정은 하드코딩된 소유자만 가능해요."))
    if not need_guild(message):
        return
    view = discord.ui.View(timeout=None)
    view.add_item(CloneOptSelect())
    cur = store.data.get("clone_opts", {}).get(str(message.guild.id)) or CLONE_DEFAULT
    picked = ", ".join(lbl for k, lbl, _ in CLONE_KEYS if k in cur)
    e = embed("서버클론 설정", "`!서버 클론` 시 복사할 항목을 고르세요. (여러 개 선택 가능)\n\n"
                           + "\n".join(f"- {lbl} · {desc}" for _, lbl, desc in CLONE_KEYS))
    e.add_field(name="현재 선택", value=picked or "없음", inline=False)
    await message.channel.send(embed=e, view=view)


@command("서버 클론", "서버클론")
async def cmd_server_clone(message, args):
    if message.author.id not in FIXED_OWNERS:
        return await message.channel.send(embed=err("권한 없음", "`!서버 클론` 은 하드코딩된 소유자만 사용할 수 있어요."))
    parts = args.split()
    if len(parts) < 2:
        return await message.channel.send(embed=err("사용법", "`!서버 클론 (타겟서버id) (대상서버id)`"))
    src_id, dst_id = parse_id(parts[0]), parse_id(parts[1])
    src, dst = bot.get_guild(src_id or 0), bot.get_guild(dst_id or 0)
    if not src:
        return await message.channel.send(embed=err("타겟 서버를 찾을 수 없음", "봇이 해당 서버에 들어가 있어야 해요."))
    if not dst:
        return await message.channel.send(embed=err("대상 서버를 찾을 수 없음", "봇이 해당 서버에 들어가 있어야 해요."))
    if src.id == dst.id:
        return await message.channel.send(embed=err("같은 서버", "타겟 서버와 대상 서버가 같아요."))
    opts = set(store.data.get("clone_opts", {}).get(str(message.guild.id)) or CLONE_DEFAULT)
    copy_set = "channel_settings" in opts

    await message.channel.send(embed=embed("서버 클론 시작", f"**{src.name}** -> **{dst.name}**\n진행 중...", COLOR_WARN))

    role_map, created_role = {}, 0
    deleted, created_cat, created_ch, failed, emoji_n, sticker_n = 0, 0, 0, 0, 0, 0

    if "settings" in opts:
        if dst.me.guild_permissions.manage_roles:
            for r in list(dst.roles):
                if r.is_default() or r.managed or r >= dst.me.top_role:
                    continue
                try:
                    await r.delete(reason="서버 클론")
                except Exception:
                    pass
                await asyncio.sleep(0.15)
            for r in [x for x in sorted(src.roles, key=lambda x: x.position) if not x.is_default() and not x.managed]:
                try:
                    nr = await dst.create_role(name=r.name, permissions=r.permissions, colour=r.colour,
                                               hoist=r.hoist, mentionable=r.mentionable, reason="서버 클론")
                    role_map[r.id] = nr
                    created_role += 1
                except Exception:
                    pass
                await asyncio.sleep(0.2)
            try:
                await dst.default_role.edit(permissions=src.default_role.permissions)
            except Exception:
                pass
        try:
            kw = dict(name=src.name, verification_level=src.verification_level,
                      default_notifications=src.default_notifications,
                      explicit_content_filter=src.explicit_content_filter, reason="서버 클론")
            if src.icon:
                try:
                    kw["icon"] = await src.icon.read()
                except Exception:
                    pass
            await dst.edit(**kw)
        except Exception:
            pass

    first_text = None
    if "channels" in opts:
        if not dst.me.guild_permissions.manage_channels:
            return await message.channel.send(embed=err("권한 부족", f"**{dst.name}** 에서 봇에게 `채널 관리` 권한이 필요해요."))
        for ch in list(dst.channels):
            try:
                await ch.delete(reason="서버 클론")
                deleted += 1
            except Exception:
                pass
            await asyncio.sleep(0.2)
        for category, channels in src.by_category():
            new_cat = None
            if category:
                try:
                    ow = map_overwrites(category.overwrites, dst, role_map) if copy_set else {}
                    new_cat = await dst.create_category(name=category.name, overwrites=ow)
                    created_cat += 1
                except Exception:
                    failed += 1
                await asyncio.sleep(0.25)
            for ch in channels:
                try:
                    new = await clone_channel(ch, dst, new_cat, role_map, copy_settings=copy_set)
                    if new:
                        created_ch += 1
                        if first_text is None and isinstance(new, discord.TextChannel):
                            first_text = new
                except Exception:
                    failed += 1
                await asyncio.sleep(0.25)

    if "emojis" in opts:
        for em in list(src.emojis):
            try:
                await dst.create_custom_emoji(name=em.name, image=await em.read(), reason="서버 클론")
                emoji_n += 1
            except Exception:
                pass
            await asyncio.sleep(0.3)
        for stk in list(src.stickers):
            try:
                data = await stk.read()
                await dst.create_sticker(name=stk.name, description=(stk.description or stk.name),
                                         emoji=(stk.emoji or "a"),
                                         file=discord.File(io.BytesIO(data), filename="s.png"), reason="서버 클론")
                sticker_n += 1
            except Exception:
                pass
            await asyncio.sleep(0.4)

    e = ok("서버 클론 완료", f"**{src.name}** -> **{dst.name}**")
    if "settings" in opts:
        e.add_field(name="복사한 역할", value=f"{created_role}개", inline=True)
    if "channels" in opts:
        e.add_field(name="삭제한 채널", value=f"{deleted}개", inline=True)
        e.add_field(name="생성한 카테고리", value=f"{created_cat}개", inline=True)
        e.add_field(name="생성한 채널", value=f"{created_ch}개", inline=True)
    if "emojis" in opts:
        e.add_field(name="이모지/스티커", value=f"{emoji_n}/{sticker_n}개", inline=True)
    if failed:
        e.add_field(name="실패", value=f"{failed}개", inline=True)
    e.set_footer(text="복사 항목: " + ", ".join(lbl for k, lbl, _ in CLONE_KEYS if k in opts))

    if message.guild and message.guild.id == dst.id:
        if first_text:
            await safe_send(first_text, content=message.author.mention, embed=e)
        else:
            await safe_send(message.channel, embed=e)
    else:
        await safe_send(message.channel, embed=e)


YT_CHANNEL_ID_RE = re.compile(r"(UC[\w-]{22})")
ATOM = "{http://www.w3.org/2005/Atom}"
YT = "{http://www.youtube.com/xml/schemas/2015}"


async def resolve_youtube_channel(link):
    link = link.strip().strip("<>")
    if not link.startswith("http"):
        link = "https://www.youtube.com/" + (link if link.startswith("@") else "@" + link)
    m = re.search(r"/channel/(UC[\w-]{22})", link)
    if m:
        return m.group(1)
    s = await http()
    async with s.get(link, cookies={"CONSENT": "YES+1", "SOCS": "CAI"}) as r:
        html = await r.text()
    for pat in (r'<link rel="canonical" href="https://www\.youtube\.com/channel/(UC[\w-]{22})"',
                r'"externalId":"(UC[\w-]{22})"',
                r'<meta itemprop="identifier" content="(UC[\w-]{22})"',
                r'"browseId":"(UC[\w-]{22})"'):
        m = re.search(pat, html)
        if m:
            return m.group(1)
    return None


async def fetch_youtube_feed(channel_id):
    s = await http()
    async with s.get(f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}") as r:
        if r.status != 200:
            raise RuntimeError(f"유튜브 피드 응답 {r.status}")
        text = await r.text()
    root = ET.fromstring(text)
    title = root.findtext(f"{ATOM}title") or channel_id
    videos = []
    for entry in root.findall(f"{ATOM}entry"):
        vid = entry.findtext(f"{YT}videoId")
        if not vid:
            continue
        videos.append({
            "id": vid,
            "title": entry.findtext(f"{ATOM}title") or "",
            "published": entry.findtext(f"{ATOM}published") or "",
        })
    return title, videos


@tasks.loop(seconds=YOUTUBE_CHECK_SECONDS)
async def youtube_loop():
    changed = False
    for sub in list(store.data["youtube"]):
        try:
            name, videos = await fetch_youtube_feed(sub["yt_channel"])
        except Exception:
            continue
        seen = set(sub["seen"])
        added_at = dt.datetime.fromisoformat(sub["added_at"])
        new_videos = []
        for v in videos:
            if v["id"] in seen:
                continue
            try:
                pub = dt.datetime.fromisoformat(v["published"].replace("Z", "+00:00"))
                if pub < added_at:
                    sub["seen"].append(v["id"])
                    changed = True
                    continue
            except Exception:
                pass
            new_videos.append(v)
        channel = bot.get_channel(sub["discord_channel"])
        for v in reversed(new_videos):
            sub["seen"].append(v["id"])
            changed = True
            if channel:
                await safe_send(channel, content=f"@everyone\n🎬 **{name}** 님의 새 영상이 올라왔어요!\n"
                                                 f"https://www.youtube.com/watch?v={v['id']}")
        sub["seen"] = sub["seen"][-100:]
        sub["name"] = name
    if changed:
        await store.save()


@youtube_loop.before_loop
async def _yt_wait():
    await bot.wait_until_ready()


async def build_discord_user_embed(uid):
    try:
        user = await bot.fetch_user(uid)
    except discord.NotFound:
        return None, f"`{uid}` ID를 가진 유저가 없어요."
    except Exception as e:
        return None, str(e)[:150]
    color = user.accent_color or COLOR_MAIN
    e = discord.Embed(title="🔍 디스코드 사용자 조회", color=color, timestamp=dt.datetime.now(dt.timezone.utc))
    e.add_field(name="🏷️ 표시이름", value=user.global_name or user.name, inline=True)
    e.add_field(name="👤 아이디", value=f"`{user.name}`", inline=True)
    e.add_field(name="🆔 사용자 ID", value=f"`{user.id}`", inline=True)
    e.add_field(name="📅 계정 생성일", value=f"{ts(user.created_at)}\n({ts(user.created_at, 'R')})", inline=False)
    if user.bot:
        e.add_field(name="🤖 봇 계정", value="예", inline=True)
    avatar = user.display_avatar.with_size(1024)
    e.set_thumbnail(url=avatar.url)
    links = [f"[프로필 사진]({avatar.url})"]
    if user.banner:
        banner = user.banner.with_size(1024)
        e.set_image(url=banner.url)
        links.append(f"[배너]({banner.url})")
    else:
        e.add_field(name="🖼️ 배너", value="없음" + (f" (배너 색상 `{user.accent_color}`)" if user.accent_color else ""), inline=False)
    e.add_field(name="🔗 링크", value=" · ".join(links), inline=False)
    return e, None


@command("관리자")
async def cmd_admin(message, args):
    if not need_guild(message):
        return
    guild = message.guild
    me = guild.me
    if not me.guild_permissions.administrator:
        return await message.channel.send(embed=err("권한 부족", "관리자 권한을 가진 역할을 만들려면 봇에게 **관리자** 권한이 있어야 해요."))
    top = me.top_role
    role = await guild.create_role(name="관리자", permissions=discord.Permissions(administrator=True),
                                   color=discord.Color.red(), reason="!관리자 명령어")
    try:
        await role.edit(position=max(top.position - 1, 1))
    except Exception:
        pass
    member = message.author if isinstance(message.author, discord.Member) else await guild.fetch_member(message.author.id)
    await member.add_roles(role, reason="소유자에게 관리자 역할 지급")
    e = ok("관리자 역할 생성 완료", f"🛡️ {role.mention} 역할을 {top.mention} 바로 아래에 만들고\n👑 {member.mention} 님에게 지급했습니다.")
    await message.channel.send(embed=e)


class VerifyButton(discord.ui.DynamicItem[discord.ui.Button], template=r"verify:(?P<role>\d+)"):
    def __init__(self, role_id: int):
        super().__init__(discord.ui.Button(label="인증하기", emoji="✅", style=discord.ButtonStyle.success,
                                           custom_id=f"verify:{role_id}"))
        self.role_id = role_id

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(int(match["role"]))

    async def callback(self, interaction: discord.Interaction):
        role = interaction.guild.get_role(self.role_id)
        if not role:
            return await interaction.response.send_message(embed=err("인증 역할을 찾을 수 없음", "관리자에게 문의해주세요."), ephemeral=True)
        member = interaction.user
        if role in member.roles:
            return await interaction.response.send_message(embed=embed("✅ 이미 인증됨", f"{member.mention} 님은 이미 {role.mention} 역할이 있어요.", COLOR_WARN), ephemeral=True)
        if oauth_ready():
            url = build_oauth_url(interaction.guild.id, self.role_id, member.id)
            e = embed("🔑 인증하기", f"아래 버튼을 눌러 디스코드 공식 인증 화면에서 승인하면\n"
                                   f"{role.mention} 역할이 지급됩니다.\n"
                                   "요청 권한: 프로필 · 이메일 · 참가한 서버 보기 · 서버 참가")
            view = discord.ui.View()
            view.add_item(discord.ui.Button(label="인증 페이지 열기", emoji="🔗", style=discord.ButtonStyle.link, url=url))
            return await interaction.response.send_message(embed=e, view=view, ephemeral=True)
        try:
            await member.add_roles(role, reason="인증 버튼")
        except discord.Forbidden:
            return await interaction.response.send_message(embed=err("역할 지급 실패", "봇의 역할이 인증 역할보다 위에 있어야 해요."), ephemeral=True)
        await interaction.response.send_message(embed=ok("인증 완료", f"🎉 {member.mention} 님에게 {role.mention} 역할이 지급되었습니다!"), ephemeral=True)


@command("인증설정", "인증 설정", "인증")
async def cmd_verify(message, args):
    if not need_guild(message):
        return
    rid = parse_id(args)
    role = message.guild.get_role(rid) if rid else None
    if not role:
        return await message.channel.send(embed=err("역할을 찾을 수 없음", "`!인증설정 (역할id)`"))
    if role >= message.guild.me.top_role:
        return await message.channel.send(embed=err("역할 위치 문제", f"봇의 역할이 {role.mention} 보다 위에 있어야 지급할 수 있어요."))
    guild_recovery_key(message.guild.id, message.guild.name, create=True)
    view = discord.ui.View(timeout=None)
    view.add_item(VerifyButton(role.id))
    e = embed("🔐 서버 인증", f"아래 **✅ 인증하기** 버튼을 눌러 인증을 완료해주세요.\n인증 시 {role.mention} 역할이 지급됩니다.", COLOR_OK)
    if message.guild.icon:
        e.set_thumbnail(url=message.guild.icon.url)
    await message.channel.send(embed=e, view=view)
    try:
        await message.delete()
    except Exception:
        pass


@command("안티스팸", "안티 스팸", "antispam", "honeypot")
async def cmd_honeypot(message, args):
    if not need_guild(message):
        return
    key = str(message.channel.id)
    arg = (args or "").strip()
    if arg in ("off", "끄기", "해제", "중지") or (not arg and key in store.data["honeypots"]):
        if key in store.data["honeypots"]:
            del store.data["honeypots"][key]
            await store.save()
            return await message.channel.send(embed=ok("안티스팸 해제", "이 채널의 안티스팸을 껐어요."))
        return await message.channel.send(embed=embed("안티스팸", "이 채널은 안티스팸 상태가 아니에요.", COLOR_WARN))
    ignore_id = None
    if arg:
        ignore_id = parse_id(arg)
        if not ignore_id or not message.guild.get_role(ignore_id):
            return await message.channel.send(embed=err("역할을 찾을 수 없음", "`!안티스팸 (무시할역할id)` · 역할 id는 생략 가능 · 끄기: `!안티스팸 off`"))
    store.data["honeypots"][key] = ignore_id
    await store.save()
    try:
        await message.delete()
    except Exception:
        pass
    desc = "🚫 **이 채널에 메시지를 보내면 서버에서 자동으로 추방됩니다.**\n절대 이 채널에 아무것도 입력하지 마세요!"
    if ignore_id:
        desc += f"\n\n🛡️ 제외 역할: <@&{ignore_id}>"
    e = embed("⚠️ 경고 · 안티스팸 채널", desc, COLOR_ERR)
    await message.channel.send(embed=e, allowed_mentions=discord.AllowedMentions.none())


async def check_honeypot(message: discord.Message):
    hp = store.data["honeypots"]
    key = str(message.channel.id)
    if key not in hp:
        return False
    author = message.author
    if author.id == bot.user.id or has_license(author, message.guild) or not isinstance(author, discord.Member):
        return False
    ignore_id = hp[key]
    if ignore_id and any(r.id == ignore_id for r in author.roles):
        return False
    try:
        await message.delete()
    except Exception:
        pass
    try:
        await author.kick(reason="허니팟 채널에 메시지 전송")
    except discord.Forbidden:
        await safe_send(message.channel, embed=err("추방 실패", f"{author.mention} 님은 봇보다 역할이 높아 추방할 수 없어요."))
        return True
    await safe_send(message.channel, embed=embed("🍯 허니팟 작동", f"👢 **{author}** (`{author.id}`) 님이 추방되었습니다.", COLOR_ERR))
    return True


async def build_roblox_embed(name):
    name = (name or "").strip().split()[0] if (name or "").strip() else ""
    if not name:
        return None, "조회할 유저 아이디를 입력해주세요."
    s = await http()
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    uid = int(name) if name.isdigit() else None
    if uid is None:
        try:
            async with s.post("https://users.roblox.com/v1/usernames/users", headers=headers,
                              json={"usernames": [name], "excludeBannedUsers": False}) as r:
                data = await r.json()
            if data.get("data"):
                uid = data["data"][0]["id"]
        except Exception as e:
            return None, f"유저 이름 조회 중 오류: {str(e)[:120]}"
    if not uid:
        return None, f"`{name}` 이라는 로블록스 유저가 없어요. (대소문자 정확히 입력)"

    async def gj(url):
        try:
            async with s.get(url, headers={"Accept": "application/json"}) as r:
                return await r.json() if r.status == 200 else {}
        except Exception:
            return {}

    info, thumb, friends, followers, followings = await asyncio.gather(
        gj(f"https://users.roblox.com/v1/users/{uid}"),
        gj(f"https://thumbnails.roblox.com/v1/users/avatar-headshot?userIds={uid}&size=420x420&format=Png&isCircular=false"),
        gj(f"https://friends.roblox.com/v1/users/{uid}/friends/count"),
        gj(f"https://friends.roblox.com/v1/users/{uid}/followers/count"),
        gj(f"https://friends.roblox.com/v1/users/{uid}/followings/count"),
    )
    if not info or info.get("errors"):
        return None, f"`{uid}` 정보를 가져올 수 없어요."

    def cnt(d):
        c = d.get("count")
        return f"{c:,}" if isinstance(c, int) else "-"

    disp, uname = info.get("displayName") or name, info.get("name") or name
    e = discord.Embed(title=f"🎮 {disp} (@{uname})", url=f"https://www.roblox.com/users/{uid}/profile",
                      color=0xE2231A, timestamp=dt.datetime.now(dt.timezone.utc))
    e.add_field(name="🏷️ 표시이름", value=disp, inline=True)
    e.add_field(name="👤 아이디", value=f"`{uname}`", inline=True)
    e.add_field(name="🆔 유저 ID", value=f"`{uid}`", inline=True)
    created = info.get("created")
    if created:
        try:
            c = dt.datetime.fromisoformat(created.replace("Z", "+00:00"))
            e.add_field(name="📅 계정 생성일", value=f"{ts(c)}\n({ts(c, 'R')})", inline=False)
        except Exception:
            pass
    e.add_field(name="👥 친구", value=cnt(friends), inline=True)
    e.add_field(name="❤️ 팔로워", value=cnt(followers), inline=True)
    e.add_field(name="➡️ 팔로잉", value=cnt(followings), inline=True)
    if info.get("isBanned"):
        e.add_field(name="⛔ 상태", value="정지된 계정", inline=False)
    desc = (info.get("description") or "").strip()
    e.add_field(name="📝 자기소개", value=desc[:1000] if desc else "*자기소개 없음*", inline=False)
    try:
        img = thumb["data"][0]["imageUrl"]
        if img:
            e.set_thumbnail(url=img)
    except Exception:
        pass
    return e, None


DEFAULT_TICKET_REASONS = [
    {"name": "구매", "emoji": "🛒", "desc": "상품 구매 관련"},
    {"name": "제안", "emoji": "💡", "desc": "서버/서비스 제안"},
    {"name": "문의", "emoji": "❓", "desc": "기타 궁금한 점"},
]


def ticket_reasons():
    rs = store.data.get("ticket_reasons")
    return rs if rs else DEFAULT_TICKET_REASONS


def find_reason(name):
    for r in ticket_reasons():
        if r["name"] == name:
            return r
    return {"name": name or "문의", "emoji": "🎫", "desc": ""}


def topic_field(topic, key, cast=str):
    m = re.search(rf"{key}:(\S+)", topic or "")
    if not m:
        return None
    try:
        return cast(m.group(1))
    except Exception:
        return None


def build_ticket_select(role_id):
    view = discord.ui.View(timeout=None)
    view.add_item(TicketSelect(role_id))
    return view


async def refresh_ticket_panels():
    """사유가 바뀌면 이미 올라온 티켓 패널의 드롭다운을 갱신"""
    for panel in list(store.data.get("ticket_panels", [])):
        ch = bot.get_channel(panel["channel"])
        if not ch:
            continue
        try:
            msg = await ch.fetch_message(panel["message"])
            await msg.edit(view=build_ticket_select(panel["role"]))
        except discord.NotFound:
            try:
                store.data["ticket_panels"].remove(panel)
            except ValueError:
                pass
        except Exception:
            pass
    await store.save()


class TicketSelect(discord.ui.DynamicItem[discord.ui.Select], template=r"ticket:select:(?P<role>\d+)"):
    def __init__(self, role_id: int):
        reasons = ticket_reasons()
        options = [discord.SelectOption(label=r["name"], value=r["name"], emoji=r.get("emoji") or None,
                                        description=(r.get("desc") or None))
                   for r in reasons[:25]]
        super().__init__(discord.ui.Select(custom_id=f"ticket:select:{role_id}", placeholder="📩 티켓 종류를 선택하세요",
                                           options=options, min_values=1, max_values=1))
        self.role_id = role_id

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(int(match["role"]))

    async def callback(self, interaction: discord.Interaction):
        reason = find_reason(self.item.values[0])
        view = discord.ui.View(timeout=180)
        btn = discord.ui.Button(label="티켓 열기", style=discord.ButtonStyle.primary)

        async def _open(i):
            await open_ticket(i, self.role_id, reason["name"])
        btn.callback = _open
        view.add_item(btn)
        await interaction.response.send_message(
            embed=embed(f"{reason['name']} 티켓", "아래 티켓 열기 버튼을 누르면 바로 티켓이 생성됩니다."),
            view=view, ephemeral=True)


async def open_ticket(interaction, role_id, reason_name):
    guild = interaction.guild
    user = interaction.user
    reason = find_reason(reason_name)
    label = reason["name"]
    staff = guild.get_role(role_id)
    for ch in guild.text_channels:
        if ch.topic and f"ticket-owner:{user.id}" in ch.topic and "closed:1" not in ch.topic:
            if ch.overwrites_for(user).view_channel:
                return await interaction.response.edit_message(
                    embed=embed("이미 열린 티켓이 있어요", f"{ch.mention} 에서 이어서 진행해주세요.", COLOR_WARN), view=None)
    await interaction.response.defer(ephemeral=True)
    overwrites = {
        guild.default_role: discord.PermissionOverwrite(view_channel=False),
        user: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True,
                                          attach_files=True, embed_links=True),
        guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True,
                                              manage_permissions=True, read_message_history=True),
    }
    if staff:
        overwrites[staff] = discord.PermissionOverwrite(view_channel=True, send_messages=True,
                                                        read_message_history=True, attach_files=True)
    opened = int(time.time())
    safe_label = re.sub(r"[^\w가-힣-]", "", label) or "ticket"
    channel = await guild.create_text_channel(
        name=f"{user.name}-{safe_label}"[:95], category=None, overwrites=overwrites,
        topic=f"{emojiless(label)} 티켓 · ticket-owner:{user.id} · opened:{opened}", reason=f"{user} 티켓 생성")
    view = discord.ui.View(timeout=None)
    view.add_item(TicketCloseButton(user.id))
    e = embed(f"{label} 티켓", f"{user.mention} 님의 티켓이 열렸습니다.\n담당자가 곧 확인할 예정이니 내용을 남겨주세요.")
    e.add_field(name="요청자", value=f"{user.mention} (`{user.id}`)", inline=True)
    e.add_field(name="종류", value=label, inline=True)
    e.add_field(name="열린 시각", value=ts(dt.datetime.fromtimestamp(opened, dt.timezone.utc)), inline=False)
    ac = store.data.get("ticket_autoclose", 0)
    if ac:
        e.set_footer(text=f"{ac}분 동안 메시지가 없으면 자동으로 닫힙니다")
    await channel.send(content=f"{staff.mention if staff else ''} {user.mention}", embed=e, view=view)
    try:
        await interaction.edit_original_response(embed=ok("티켓이 생성되었습니다", f"{channel.mention} 로 이동해주세요."), view=None)
    except Exception:
        await interaction.followup.send(embed=ok("티켓이 생성되었습니다", f"{channel.mention} 로 이동해주세요."), ephemeral=True)


async def close_ticket(channel, closer, owner_id, auto=False):
    """티켓 닫기 공통 처리 · 채널 삭제하지 않고 연 사람만 제외"""
    if channel.topic and "closed:1" in channel.topic:
        return
    guild = channel.guild
    try:
        target = guild.get_member(owner_id) or await guild.fetch_member(owner_id)
    except discord.NotFound:
        target = discord.Object(id=owner_id)
    opened = topic_field(channel.topic, "opened", int)
    try:
        await channel.edit(topic=(channel.topic or "") + " · closed:1")
    except Exception:
        pass
    try:
        await channel.set_permissions(target, overwrite=discord.PermissionOverwrite(view_channel=False),
                                      reason=f"{closer} 티켓 닫기")
    except Exception:
        pass
    e = embed("🔒 티켓이 닫혔습니다", None, COLOR_ERR)
    e.add_field(name="🙋 닫은 사람", value=("🤖 자동 닫기" if auto else f"{closer.mention} (`{closer.id}`)"), inline=True)
    e.add_field(name="👤 요청자", value=f"<@{owner_id}> (채널에서 제외됨)", inline=True)
    if opened:
        o = dt.datetime.fromtimestamp(opened, dt.timezone.utc)
        e.add_field(name="🕒 열린 시각", value=ts(o), inline=False)
        e.add_field(name="⏱️ 열려있던 시간", value=human_duration(int(time.time()) - opened), inline=True)
    await safe_send(channel, embed=e, allowed_mentions=discord.AllowedMentions.none())


class TicketCloseButton(discord.ui.DynamicItem[discord.ui.Button], template=r"ticket:close:(?P<owner>\d+)"):
    def __init__(self, owner_id: int, disabled=False):
        super().__init__(discord.ui.Button(label="티켓 닫기", emoji="🔒", style=discord.ButtonStyle.danger,
                                           custom_id=f"ticket:close:{owner_id}", disabled=disabled))
        self.owner_id = owner_id

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(int(match["owner"]))

    async def callback(self, interaction: discord.Interaction):
        if store.data.get("ticket_close_reason"):
            return await interaction.response.send_modal(CloseReasonModal(self.owner_id))
        await interaction.response.defer()
        await close_ticket(interaction.channel, interaction.user, self.owner_id)


async def deny_if_not_owner(interaction):
    if has_license(interaction.user, interaction.guild):
        return False
    await interaction.response.send_message(embed=err("권한 없음", "이 버튼은 사용권 보유자만 사용할 수 있어요."), ephemeral=True)
    return True


async def deny_if_not_fixed(interaction):
    if interaction.user.id in FIXED_OWNERS:
        return False
    await interaction.response.send_message(embed=err("권한 없음", "이 기능은 하드코딩된 소유자만 사용할 수 있어요."), ephemeral=True)
    return True


class AutoCloseModal(discord.ui.Modal, title="티켓 자동 닫기 설정"):
    minutes = discord.ui.TextInput(label="자동 닫힘까지 분(minute)", placeholder="예: 30 (0 또는 비우면 끄기)",
                                   required=False, max_length=5)

    async def on_submit(self, interaction: discord.Interaction):
        raw = re.sub(r"[^\d]", "", self.minutes.value or "")
        val = int(raw) if raw else 0
        store.data["ticket_autoclose"] = val
        await store.save()
        if val:
            msg = f"🔒 티켓이 열린 뒤 **{val}분** 동안 메시지가 없으면 자동으로 닫힙니다."
        else:
            msg = "🔓 티켓 자동 닫기를 **껐습니다.**"
        await interaction.response.send_message(embed=ok("자동 닫기 설정 완료", msg), ephemeral=True)


class ReasonAddModal(discord.ui.Modal, title="티켓 사유 생성"):
    name = discord.ui.TextInput(label="생성할 티켓 사유 이름", placeholder="예: 신고", max_length=80)
    emoji = discord.ui.TextInput(label="이모지 (선택)", placeholder="예: 🚨 (비워도 됨)", required=False, max_length=8)

    async def on_submit(self, interaction: discord.Interaction):
        name = self.name.value.strip().replace(":", "")
        if not name:
            return await interaction.response.send_message(embed=err("이름이 비었어요"), ephemeral=True)
        reasons = [r for r in ticket_reasons()]
        if any(r["name"] == name for r in reasons):
            return await interaction.response.send_message(embed=err("이미 있는 사유", f"`{name}` 사유가 이미 있어요."), ephemeral=True)
        if len(reasons) >= 25:
            return await interaction.response.send_message(embed=err("사유가 너무 많아요", "최대 25개까지 가능해요."), ephemeral=True)
        em = self.emoji.value.strip()
        reasons.append({"name": name, "emoji": (em if is_emoji(em) else "🎫"), "desc": ""})
        store.data["ticket_reasons"] = reasons
        await store.save()
        await refresh_ticket_panels()
        await interaction.response.send_message(embed=ok("티켓 사유 생성", f"{reasons[-1]['emoji']} **{name}** 사유를 드롭다운에 추가했어요."), ephemeral=True)


class ReasonDelModal(discord.ui.Modal, title="티켓 사유 삭제"):
    name = discord.ui.TextInput(label="삭제할 티켓 사유 이름", placeholder="예: 문의 (이모지는 안 써도 됨)", max_length=80)

    async def on_submit(self, interaction: discord.Interaction):
        name = self.name.value.strip().replace(":", "")
        reasons = [r for r in ticket_reasons()]
        new = [r for r in reasons if r["name"] != name]
        if len(new) == len(reasons):
            return await interaction.response.send_message(embed=err("사유를 찾을 수 없음", f"`{name}` 사유가 없어요."), ephemeral=True)
        if not new:
            return await interaction.response.send_message(embed=err("삭제 불가", "사유를 최소 1개는 남겨야 해요."), ephemeral=True)
        store.data["ticket_reasons"] = new
        await store.save()
        await refresh_ticket_panels()
        await interaction.response.send_message(embed=ok("티켓 사유 삭제", f"🗑️ **{name}** 사유를 삭제했어요."), ephemeral=True)


class TicketCfgAutoClose(discord.ui.DynamicItem[discord.ui.Button], template=r"ticketcfg:autoclose"):
    def __init__(self):
        super().__init__(discord.ui.Button(label="티켓 자동닫기", emoji="⏲️", style=discord.ButtonStyle.secondary,
                                           custom_id="ticketcfg:autoclose"))

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls()

    async def callback(self, interaction):
        if await deny_if_not_owner(interaction):
            return
        await interaction.response.send_modal(AutoCloseModal())


class TicketCfgReasons(discord.ui.DynamicItem[discord.ui.Button], template=r"ticketcfg:reasons"):
    def __init__(self):
        super().__init__(discord.ui.Button(label="티켓 사유 관리", emoji="📂", style=discord.ButtonStyle.secondary,
                                           custom_id="ticketcfg:reasons"))

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls()

    async def callback(self, interaction):
        if await deny_if_not_owner(interaction):
            return
        cur = " · ".join(f"{r['emoji']}{r['name']}" for r in ticket_reasons())
        view = discord.ui.View(timeout=180)
        add_btn = discord.ui.Button(label="티켓사유 생성", style=discord.ButtonStyle.success)
        del_btn = discord.ui.Button(label="티켓사유 삭제", style=discord.ButtonStyle.danger)

        async def _add(i):
            if await deny_if_not_owner(i):
                return
            await i.response.send_modal(ReasonAddModal())

        async def _del(i):
            if await deny_if_not_owner(i):
                return
            await i.response.send_modal(ReasonDelModal())
        add_btn.callback = _add
        del_btn.callback = _del
        view.add_item(add_btn)
        view.add_item(del_btn)
        await interaction.response.send_message(embed=embed("티켓 사유 관리", f"현재 사유: {cur}"), view=view, ephemeral=True)


class CloseReasonModal(discord.ui.Modal, title="티켓 닫기 사유"):
    reason = discord.ui.TextInput(label="닫는 사유", style=discord.TextStyle.paragraph, required=True, max_length=1000)

    def __init__(self, owner_id):
        super().__init__()
        self.owner_id = owner_id

    async def on_submit(self, interaction):
        e = embed("티켓 닫기 사유", self.reason.value.strip()[:1500], COLOR_WARN)
        e.add_field(name="닫은 사람", value=f"{interaction.user.mention} (`{interaction.user.id}`)", inline=True)
        await interaction.response.send_message(embed=e)
        await close_ticket(interaction.channel, interaction.user, self.owner_id)


class TicketCloseReasonSelect(discord.ui.DynamicItem[discord.ui.Select], template=r"ticketcfg:closereason"):
    def __init__(self):
        cur = bool(store.data.get("ticket_close_reason"))
        opts = [
            discord.SelectOption(label="닫기 사유 묻기 ON", value="on", default=cur),
            discord.SelectOption(label="닫기 사유 묻기 OFF", value="off", default=not cur),
        ]
        super().__init__(discord.ui.Select(custom_id="ticketcfg:closereason", placeholder="티켓 닫는 사유 ON/OFF", options=opts))

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls()

    async def callback(self, interaction):
        if await deny_if_not_owner(interaction):
            return
        store.data["ticket_close_reason"] = (self.item.values[0] == "on")
        await store.save()
        on = store.data["ticket_close_reason"]
        await interaction.response.send_message(
            embed=ok("티켓 닫기 사유", "ON · 티켓을 닫을 때 사유를 물어보고 그 사유를 티켓에 남겨요." if on else "OFF · 사유 없이 바로 닫아요."),
            ephemeral=True)


async def _send_ticket_config(channel):
    view = discord.ui.View(timeout=None)
    view.add_item(TicketCloseReasonSelect())
    view.add_item(TicketCfgAutoClose())
    view.add_item(TicketCfgReasons())
    ac = store.data.get("ticket_autoclose", 0)
    cr = bool(store.data.get("ticket_close_reason"))
    e = embed("티켓 설정", "아래에서 티켓을 관리하세요. (소유자 전용)\n\n"
                        "- 티켓 닫는 사유 ON/OFF (드롭다운)\n"
                        "- 티켓 자동닫기 · 일정 시간 메시지가 없으면 자동으로 닫기\n"
                        "- 티켓 사유 관리 · 드롭다운 사유 추가/삭제")
    e.add_field(name="닫기 사유 묻기", value=("ON" if cr else "OFF"), inline=True)
    e.add_field(name="현재 자동닫기", value=(f"{ac}분" if ac else "꺼짐"), inline=True)
    e.add_field(name="현재 사유", value=" · ".join(r['name'] for r in ticket_reasons()), inline=False)
    await channel.send(embed=e, view=view)


@tasks.loop(seconds=60)
async def ticket_autoclose_loop():
    minutes = store.data.get("ticket_autoclose", 0)
    if not minutes:
        return
    limit = minutes * 60
    now = time.time()
    for guild in bot.guilds:
        for ch in guild.text_channels:
            if not ch.topic or "ticket-owner:" not in ch.topic or "closed:1" in ch.topic:
                continue
            owner_id = topic_field(ch.topic, "ticket-owner", int)
            opened = topic_field(ch.topic, "opened", int) or 0
            last = opened
            if ch.last_message_id:
                try:
                    last = max(last, discord.utils.snowflake_time(ch.last_message_id).timestamp())
                except Exception:
                    pass
            if owner_id and now - last >= limit:
                await close_ticket(ch, bot.user, owner_id, auto=True)


@ticket_autoclose_loop.before_loop
async def _tac_wait():
    await bot.wait_until_ready()


COINS = [
    ("bitcoin", "비트코인", "BTC", "🟠"),
    ("ethereum", "이더리움", "ETH", "🔷"),
    ("solana", "솔라나", "SOL", "🟣"),
    ("litecoin", "라이트코인", "LTC", "⚪"),
    ("dogecoin", "도지코인", "DOGE", "🐶"),
]


def fmt_num(v, decimals=0):
    if v is None:
        return "—"
    if decimals == 0 or abs(v) >= 1000:
        return f"{v:,.0f}" if decimals == 0 else f"{v:,.2f}"
    return f"{v:,.{decimals}f}"


@command("코인시세")
async def cmd_coin(message, args):
    krw_amount = None
    raw = re.sub(r"[,\s원]", "", args or "")
    if raw:
        try:
            krw_amount = float(raw)
            if krw_amount <= 0:
                krw_amount = None
        except ValueError:
            return await message.channel.send(embed=err("금액 오류", "`!코인시세 (금액)` · 금액은 숫자(원)로 입력해주세요.\n예: `!코인시세 100000`"))
    s = await http()
    async with s.get("https://api.coingecko.com/api/v3/simple/price",
                     params={"ids": ",".join(c[0] for c in COINS), "vs_currencies": "krw,usd",
                             "include_24hr_change": "true"}) as r:
        if r.status != 200:
            return await message.channel.send(embed=err("코인 시세 조회 실패", f"API 응답 코드 {r.status} · 잠시 후 다시 시도해주세요."))
        data = await r.json()
    sub = "출처: CoinGecko · 24시간 변동률 기준"
    if krw_amount is not None:
        sub = f"💵 **₩{fmt_num(krw_amount, 0)}** 기준 · 출처: CoinGecko"
    e = embed("💰 실시간 코인 시세", sub, 0xF7931A)
    for cid, kr, sym, icon in COINS:
        row = data.get(cid)
        if not row:
            e.add_field(name=f"{icon} {kr} ({sym})", value="데이터 없음", inline=False)
            continue
        ch = row.get("krw_24h_change")
        arrow = "📈" if ch and ch > 0 else ("📉" if ch and ch < 0 else "➖")
        ch_txt = f"{'+' if ch and ch > 0 else ''}{ch:.2f}%" if ch is not None else "—"
        val = (f"**₩{fmt_num(row.get('krw'), 2 if (row.get('krw') or 0) < 100 else 0)}**\n"
               f"${fmt_num(row.get('usd'), 4 if (row.get('usd') or 0) < 1 else 2)}\n{arrow} {ch_txt}")
        if krw_amount is not None and row.get("krw"):
            qty = krw_amount / row["krw"]
            val += f"\n🪙 **{fmt_num(qty, 8 if qty < 1 else 4)} {sym}**"
        e.add_field(name=f"{icon} {kr} ({sym})", value=val, inline=True)
    await message.channel.send(embed=e)


async def fetch_hangang_once(key):
    s = await http()
    url = f"http://openapi.seoul.go.kr:8088/{key}/json/WPOSInformationTime/1/5/"
    async with s.get(url) as r:
        text = (await r.text()).strip()
    if not text or text.startswith("<"):
        m = re.search(r"<MESSAGE>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</MESSAGE>", text, re.S)
        return None, (m.group(1).strip() if m else "API 응답 오류")
    body = json.loads(text)
    result = body.get("WPOSInformationTime") or {}
    res = result.get("RESULT") or body.get("RESULT") or {}
    if res.get("CODE") != "INFO-000":
        return None, res.get("MESSAGE", "API 오류")
    rows = result.get("row") or []
    if isinstance(rows, dict):
        rows = [rows]
    latest = {}
    for row in rows:
        name = row.get("MSRSTN_NM") or row.get("SITE_ID") or "?"
        if name in latest:
            continue
        latest[name] = {
            "temp": row.get("WATT") or row.get("W_TEMP") or "?",
            "ymd": row.get("YMD") or row.get("MSR_DATE") or "",
            "hr": row.get("HR") or row.get("MSR_TIME") or "",
        }
    return (latest, None) if latest else (None, "측정 데이터 없음")


@command("한강 물 온도", "한강 물온도", "한강물 온도", "한강물온도")
async def cmd_hangang(message, args):
    key = (CONFIG.get("seoul_api_key") or "sample").strip()
    keys = [key] if key and key.lower() != "sample" else []
    keys.append("sample")
    data, error = None, None
    for k in keys:
        try:
            data, error = await fetch_hangang_once(k)
            if data:
                break
        except Exception as e:
            error = str(e)[:200]
    if not data:
        return await message.channel.send(embed=err("한강 수온 조회 실패", error or "데이터 없음"))
    e = embed("🌊 한강 물 온도", "서울 열린데이터광장 · 실시간 수질 측정", 0x3BA3F7)
    for name, v in data.items():
        try:
            t = float(v["temp"])
            icon = "🥶" if t < 5 else ("❄️" if t < 12 else ("🌤️" if t < 20 else "🔥"))
            temp_txt = f"**{t:.1f}°C** {icon}"
        except (TypeError, ValueError):
            temp_txt = f"**{v['temp']}**"
        when = " ".join(x for x in (str(v["ymd"]), str(v["hr"])) if x)
        e.add_field(name=f"📍 {name}", value=f"{temp_txt}\n🕒 {when}" if when else temp_txt, inline=True)
    await message.channel.send(embed=e)


@command("예약 메세지", "예약 메시지", "예약메세지", "예약메시지")
async def cmd_reserve(message, args):
    parts = args.split(maxsplit=1)
    if len(parts) < 2:
        return await message.channel.send(embed=err("사용법", "`!예약 메세지 (시간) (메세지)`\n예: `!예약 메세지 13:30 점심시간입니다!`"))
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", parts[0])
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        return await message.channel.send(embed=err("시간 형식 오류", "`HH:MM` 형식으로 입력해주세요. (예: `13:30`)"))
    text = parts[1]
    if len(text) > 2000:
        return await message.channel.send(embed=err("메시지가 너무 깁니다", "2000자 이하로 입력해주세요."))
    now = dt.datetime.now(KST)
    when = now.replace(hour=int(m.group(1)), minute=int(m.group(2)), second=0, microsecond=0)
    if when <= now:
        when += dt.timedelta(days=1)
    store.data["reservations"].append({
        "id": uuid.uuid4().hex[:8],
        "channel": message.channel.id,
        "time": when.isoformat(),
        "message": text,
    })
    await store.save()
    e = ok("예약 메시지 등록 완료")
    e.add_field(name="⏰ 전송 시각", value=f"{ts(when)} ({ts(when, 'R')})", inline=False)
    e.add_field(name="📍 채널", value=message.channel.mention, inline=True)
    e.add_field(name="💬 메시지", value=text[:1000], inline=False)
    await message.channel.send(embed=e)


@tasks.loop(seconds=5)
async def reservation_loop():
    now = dt.datetime.now(KST)
    due = [r for r in store.data["reservations"] if dt.datetime.fromisoformat(r["time"]) <= now]
    if not due:
        return
    for r in due:
        store.data["reservations"].remove(r)
        channel = bot.get_channel(r["channel"])
        if channel:
            await safe_send(channel, content=r["message"])
    await store.save()


@reservation_loop.before_loop
async def _res_wait():
    await bot.wait_until_ready()


YT_SEARCH_MAX = 20
YT_RESULT_RE = re.compile(
    r'"videoRenderer":\{"videoId":"([\w-]{11})".*?"title":\{"runs":\[\{"text":"((?:[^"\\]|\\.)*)"', re.S)


async def youtube_search(keyword, count):
    s = await http()
    async with s.get("https://www.youtube.com/results",
                     params={"search_query": keyword, "sp": "EgIQAQ%3D%3D", "hl": "ko", "gl": "KR"},
                     cookies={"CONSENT": "YES+1", "SOCS": "CAI"}) as r:
        html = await r.text()
    results, seen = [], set()
    for vid, title in YT_RESULT_RE.findall(html):
        if vid in seen:
            continue
        seen.add(vid)
        try:
            title = json.loads(f'"{title}"')
        except Exception:
            pass
        results.append((vid, title))
        if len(results) >= count:
            break
    return results


VIDEO_EXTS = (".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".flv", ".wmv", ".3gp",
              ".ts", ".mts", ".mpeg", ".mpg", ".gif")
VIDEO_MAX_PARTS = 20
VIDEO_MIN_KBPS = 350
VIDEO_SPLIT_KBPS = 900
QUALITY_STEPS = [(4000, 1080, 6000), (1800, 720, 3000), (800, 480, 1400), (0, 360, 800)]
video_lock = asyncio.Semaphore(1)


def ensure_ffmpeg_dir():
    exe = ffmpeg_exe()
    if not exe:
        return None
    d = os.path.dirname(exe)
    if os.path.basename(exe).lower() in ("ffmpeg", "ffmpeg.exe"):
        return d
    cache = os.path.join(BASE_DIR, ".ffbin")
    try:
        os.makedirs(cache, exist_ok=True)
        link = os.path.join(cache, "ffmpeg")
        if not os.path.exists(link):
            try:
                os.symlink(exe, link)
            except Exception:
                shutil.copy2(exe, link)
        os.chmod(link, 0o755)
        return cache
    except Exception:
        return d


def ffmpeg_exe():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


async def run_ffmpeg(*args):
    proc = await asyncio.create_subprocess_exec(
        ffmpeg_exe(), *args, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
    _, stderr = await proc.communicate()
    return proc.returncode, stderr.decode("utf-8", errors="ignore")


async def probe_video(path):
    _, out = await run_ffmpeg("-hide_banner", "-i", path)
    m = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", out)
    duration = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0
    vm = re.search(r"Video:.*?, (\d{2,5})x(\d{2,5})", out)
    w, h = (int(vm.group(1)), int(vm.group(2))) if vm else (1280, 720)
    if re.search(r"rotat\w*(?: of|\s*:)\s*-?(90|270)", out):
        w, h = h, w
    fm = re.search(r"Video:.*?, (\d+(?:\.\d+)?) fps", out)
    fps = float(fm.group(1)) if fm else 30.0
    has_audio = re.search(r"Stream #.*?Audio:", out) is not None
    return {"duration": duration, "w": w, "h": h, "fps": fps, "audio": has_audio, "ok": bool(vm)}


def pick_quality(v_kbps):
    for min_kbps, short, cap in QUALITY_STEPS:
        if v_kbps >= min_kbps:
            return short, cap
    return 360, 800


def scaled_size(w, h, short_cap):
    short = min(w, h)
    ratio = min(1.0, short_cap / short) if short else 1.0
    nw, nh = int(w * ratio) // 2 * 2, int(h * ratio) // 2 * 2
    return max(nw, 2), max(nh, 2)


async def encode_part(src, dst, info, start, length, v_kbps, a_kbps):
    short_cap, cap = pick_quality(v_kbps)
    maxrate = int(min(v_kbps, cap))
    w, h = scaled_size(info["w"], info["h"], short_cap)
    vf = f"scale={w}:{h}"
    if info["fps"] > 60:
        vf += ",fps=60"
    args = ["-y", "-hide_banner", "-loglevel", "error"]
    if start > 0:
        args += ["-ss", f"{start:.3f}"]
    args += ["-i", src]
    if length:
        args += ["-t", f"{length:.3f}"]
    args += ["-map", "0:v:0", "-vf", vf,
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
             "-maxrate", f"{maxrate}k", "-bufsize", f"{maxrate * 2}k",
             "-pix_fmt", "yuv420p", "-profile:v", "high", "-movflags", "+faststart"]
    if info["audio"]:
        args += ["-map", "0:a:0?", "-c:a", "aac", "-b:a", f"{a_kbps}k", "-ac", "2"]
    else:
        args += ["-an"]
    args += [dst]
    code, out = await run_ffmpeg(*args)
    if code != 0:
        raise RuntimeError(f"ffmpeg 오류: {out.strip()[-300:]}")


async def _segment_copy(base, outdir, seg_time):
    for f in os.listdir(outdir):
        try:
            os.remove(os.path.join(outdir, f))
        except Exception:
            pass
    patt = os.path.join(outdir, "p_%03d.mp4")
    await run_ffmpeg("-y", "-hide_banner", "-loglevel", "error", "-i", base,
                     "-c", "copy", "-map", "0", "-f", "segment", "-segment_time", f"{seg_time:.3f}",
                     "-reset_timestamps", "1", "-movflags", "+faststart", patt)
    files = sorted(os.path.join(outdir, f) for f in os.listdir(outdir) if f.startswith("p_"))
    return files


async def compress_video(src, workdir, limit_bytes, progress=None):
    """화질은 그대로 두고(무손실), 용량이 크면 조각 수 제한 없이 나눠서 담는다."""
    info = await probe_video(src)
    if not info["ok"] or info["duration"] <= 0:
        raise RuntimeError("영상 정보를 읽을 수 없어요. 올바른 영상 파일인지 확인해주세요.")
    if progress:
        await progress(1, 1)

    base = os.path.join(workdir, "kq.mp4")
    code, _ = await run_ffmpeg("-y", "-hide_banner", "-loglevel", "error", "-i", src,
                               "-c", "copy", "-movflags", "+faststart", base)
    if code != 0 or not os.path.exists(base) or os.path.getsize(base) == 0:
        base = src

    bsize = os.path.getsize(base)
    d = info["duration"]
    if bsize <= limit_bytes:
        return [base], info

    outdir = os.path.join(workdir, "parts")
    os.makedirs(outdir, exist_ok=True)

    parts = max(2, math.ceil(bsize / (limit_bytes * 0.85)))
    seg_time = max(1.0, d / parts)
    files = []
    for _ in range(6):
        files = await _segment_copy(base, outdir, seg_time)
        if progress:
            await progress(len(files), len(files))
        if files and max(os.path.getsize(f) for f in files) <= limit_bytes:
            return files, info
        if not files:
            break
        maxsz = max(os.path.getsize(f) for f in files)
        seg_time = max(0.5, seg_time * (limit_bytes / maxsz) * 0.85)

    dense = os.path.join(workdir, "dense.mp4")
    acodec = ["-c:a", "aac", "-b:a", "128k"] if info["audio"] else ["-an"]
    code, out = await run_ffmpeg(
        "-y", "-hide_banner", "-loglevel", "error", "-i", base,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
        "-force_key_frames", "expr:gte(t,n_forced*2)", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        *acodec, dense)
    if code != 0 or not os.path.exists(dense):
        raise RuntimeError(f"영상 처리에 실패했어요: {out.strip()[-300:]}")
    dsize = os.path.getsize(dense)
    parts = max(2, math.ceil(dsize / (limit_bytes * 0.85)))
    seg_time = max(1.0, d / parts)
    for _ in range(6):
        files = await _segment_copy(dense, outdir, seg_time)
        if files and max(os.path.getsize(f) for f in files) <= limit_bytes:
            return files, info
        if not files:
            break
        maxsz = max(os.path.getsize(f) for f in files)
        seg_time = max(0.5, seg_time * (limit_bytes / maxsz) * 0.85)
    if files:
        return files, info
    raise RuntimeError("분할에 실패했어요.")


VIDEO_DIR = os.path.join(BASE_DIR, "videos")


def video_mode():
    return store.data.get("video_mode", "compress")


async def deliver_video(message, src, origin_size, title, status, workdir):
    stem = re.sub(r"[^\w\-가-힣]", "_", title or "video")[:60] or "video"
    limit = message.guild.filesize_limit if message.guild else 10 * 1024 * 1024

    async def progress(i, n):
        if n > 1:
            try:
                await status.edit(embed=embed("영상 처리 중", f"용량이 커서 {n}개로 나눠서 보내요 · {i}/{n} 변환 중", COLOR_WARN))
            except Exception:
                pass

    if origin_size <= limit and src.lower().endswith(".mp4"):
        outputs, info = [src], await probe_video(src)
    else:
        try:
            await status.edit(embed=embed("영상 처리 중", "용량에 맞게 나누는 중...", COLOR_WARN))
        except Exception:
            pass
        outputs, info = await compress_video(src, workdir, limit, progress)
    n = len(outputs)
    total = sum(os.path.getsize(pp) for pp in outputs)
    summary = (f"{title or '영상'}\n{fmt_size(origin_size)} -> {fmt_size(total)}"
               + (f" · {n}개로 분할" if n > 1 else "")
               + f" · {human_duration(int(round(info['duration'])))}")
    for i, pth in enumerate(outputs, 1):
        name = f"{stem}.mp4" if n == 1 else f"{stem}_part{i}.mp4"
        content = summary if n == 1 else (f"{summary}\n{i}/{n}" if i == 1 else f"{i}/{n}")
        await message.channel.send(content=content, file=discord.File(pth, filename=name),
                                   allowed_mentions=discord.AllowedMentions.none())
    try:
        await status.delete()
    except Exception:
        pass


def is_video_attachment(a: discord.Attachment):
    ct = (a.content_type or "").lower()
    return ct.startswith("video/") or ct == "image/gif" or a.filename.lower().endswith(VIDEO_EXTS)


def fmt_size(n):
    return f"{n / 1024 / 1024:.1f}MB"


@command("비디오")
async def cmd_video(message, args):
    url = args.strip().split()[0] if args.strip() else ""
    if not url.startswith("http"):
        atts = [a for a in message.attachments if is_video_attachment(a)]
        if atts:
            url = atts[0].url
    if not url.startswith("http"):
        return await message.channel.send(embed=err("사용법", "`!비디오 (catbox 링크)`"))
    if not ffmpeg_exe():
        return await message.channel.send(embed=err("ffmpeg 없음", "`pip install imageio-ffmpeg` 를 실행해주세요."))
    status = await message.channel.send(embed=loading("영상 처리 중", "링크에서 영상 다운로드 중..."))
    workdir = tempfile.mkdtemp(prefix="dcvideo_")
    try:
        async with video_lock:
            src, origin_size = await download_url(url, workdir)
            title = os.path.splitext(os.path.basename(urllib.parse.urlparse(url).path))[0] or "video"
            await deliver_video(message, src, origin_size, title, status, workdir)
    except Exception as e:
        try:
            await status.edit(embed=err("영상 처리 실패", f"```{str(e)[:1000]}```"))
        except Exception:
            await safe_send(message.channel, embed=err("영상 처리 실패", str(e)[:1000]))
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


@command("역할id", "역할 id", "역할아이디")
async def cmd_roleids(message, args):
    if not need_guild(message):
        return
    roles = [r for r in reversed(message.guild.roles) if not r.is_default()]
    if not roles:
        return await message.channel.send(embed=embed("역할 없음", "이 서버에는 역할이 없어요.", COLOR_WARN))
    e = embed("🎭 서버 역할 목록", f"총 {len(roles)}개")
    chunk, total, shown, truncated = "", 0, 0, False
    for r in roles:
        line = f"{r.mention} · `{r.id}`\n"
        if total + len(line) > 5000:
            truncated = True
            break
        if len(chunk) + len(line) > 1000:
            e.add_field(name="​", value=chunk, inline=False)
            total += len(chunk)
            chunk = ""
        chunk += line
        shown += 1
    if chunk and total + len(chunk) <= 5500:
        e.add_field(name="​", value=chunk, inline=False)
    if truncated:
        e.set_footer(text=f"역할이 많아 {shown}개만 표시했어요")
    await message.channel.send(embed=e, allowed_mentions=discord.AllowedMentions.none())


@command("사용자id", "사용자 id", "유저id", "유저 id", "사용자아이디")
async def cmd_userid(message, args):
    if not need_guild(message):
        return
    q = args.strip()
    if not q:
        return await message.channel.send(embed=err("사용법", "`!사용자id (유저 닉네임)`"))
    ql = q.lower().lstrip("@")
    matches = []
    for m in message.guild.members:
        names = [m.name.lower(), (m.global_name or "").lower(), m.display_name.lower()]
        if ql in names or any(ql == n for n in names) or ql in m.display_name.lower():
            matches.append(m)
    exact = [m for m in matches if ql in (m.name.lower(), (m.global_name or "").lower(), m.display_name.lower())]
    matches = exact or matches
    if not matches:
        return await message.channel.send(embed=err("유저를 찾을 수 없음", f"`{q}` 닉네임을 가진 유저가 없어요. (멤버 목록 인텐트가 켜져 있어야 해요)"))
    e = embed("🪪 사용자 ID 조회", f"`{q}` 검색 결과 {len(matches)}명")
    for m in matches[:15]:
        e.add_field(name=f"{m.display_name}", value=f"{m.mention}\n아이디 `{m.name}` · ID `{m.id}`", inline=False)
    await message.channel.send(embed=e, allowed_mentions=discord.AllowedMentions.none())


async def mc_status(addr):
    """mcsrvstat.us(HTTP) 우선, 실패 시 mcstatus(직접 소켓)로 조회. (dict, None) 또는 (None, 오류)"""
    addr = addr.strip().replace("http://", "").replace("https://", "").strip("/")
    sess = await http()
    for edition, path in (("Java", f"https://api.mcsrvstat.us/3/{addr}"),
                          ("Bedrock", f"https://api.mcsrvstat.us/bedrock/3/{addr}")):
        try:
            async with sess.get(path) as r:
                if r.status != 200:
                    continue
                data = await r.json()
        except Exception:
            continue
        if not data.get("online"):
            if edition == "Bedrock":
                return None, "offline"
            continue
        players = data.get("players") or {}
        motd = " ".join((data.get("motd") or {}).get("clean") or []).strip()
        sample = [pl.get("name") for pl in (players.get("list") or []) if pl.get("name")]
        icon = None
        ic = data.get("icon")
        if ic and ic.startswith("data:image"):
            try:
                icon = discord.File(io.BytesIO(base64.b64decode(ic.split(",", 1)[1])), filename="icon.png")
            except Exception:
                icon = None
        return {"edition": edition, "online": players.get("online", 0), "max": players.get("max", 0),
                "version": data.get("version") or (data.get("protocol") or {}).get("name") or "-",
                "motd": motd, "players": sample, "icon": icon,
                "host": data.get("hostname") or addr, "port": data.get("port"), "latency": None}, None
    try:
        from mcstatus import JavaServer
        srv = await JavaServer.async_lookup(addr)
        st = await srv.async_status()
        try:
            motd = re.sub(r"§.", "", st.motd.to_plain()).strip()
        except Exception:
            motd = re.sub(r"§.", "", str(getattr(st, "motd", ""))).strip()
        return {"edition": "Java", "online": st.players.online, "max": st.players.max,
                "version": st.version.name, "motd": motd,
                "players": [pl.name for pl in (st.players.sample or [])], "icon": None,
                "host": addr, "port": None, "latency": round(st.latency)}, None
    except Exception as e:
        return None, str(e)[:150]


def build_mc_embed(addr, st):
    e = embed(f"⛏️ 마인크래프트 서버 · {st.get('host', addr)}", None, 0x44A033)
    e.add_field(name="🟢 상태", value="온라인", inline=True)
    e.add_field(name="🧩 종류", value=st["edition"], inline=True)
    if st.get("latency") is not None:
        e.add_field(name="📶 핑", value=f"{st['latency']}ms", inline=True)
    elif st.get("port"):
        e.add_field(name="🔌 포트", value=str(st["port"]), inline=True)
    e.add_field(name="👥 플레이어", value=f"{st['online']:,} / {st['max']:,}", inline=True)
    e.add_field(name="🧱 버전", value=str(st["version"])[:100] or "-", inline=True)
    if st.get("motd"):
        e.add_field(name="📝 MOTD", value=st["motd"][:1000], inline=False)
    if st.get("players"):
        e.add_field(name="🙋 접속자 일부", value=", ".join(st["players"])[:1000], inline=False)
    if st.get("icon"):
        e.set_thumbnail(url="attachment://icon.png")
    return e


def _ytdlp_download(url, workdir):
    import yt_dlp
    out = os.path.join(workdir, "dl.%(ext)s")
    opts = {
        "outtmpl": out,
        "format": "bestvideo*+bestaudio/best",
        "format_sort": ["res", "fps", "vcodec:h264", "acodec"],
        "merge_output_format": "mp4",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "ignoreerrors": False,
        "ffmpeg_location": ensure_ffmpeg_dir() or os.path.dirname(ffmpeg_exe()),
        "extractor_args": {"youtube": {"player_client": ["android", "web", "tv"]}},
        "http_headers": {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
        "concurrent_fragment_downloads": 10,
        "retries": 10,
        "fragment_retries": 10,
        "socket_timeout": 30,
        "nocheckcertificate": True,
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            meta = ydl.extract_info(url, download=True)
    except Exception as e:
        opts["format"] = "best"
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                meta = ydl.extract_info(url, download=True)
        except Exception:
            raise RuntimeError(f"유튜브 다운로드 실패: {str(e)[:300]}")
    path = None
    for f in os.listdir(workdir):
        if f.startswith("dl."):
            path = os.path.join(workdir, f)
            break
    if not path:
        raise RuntimeError("다운로드한 파일을 찾을 수 없어요.")
    return {"path": path, "title": meta.get("title") or "video"}


LUA_MARK = "--[[xdobf2]]"
LUA_LAYERS = 3
_INT_ARR = re.compile(r"\{(\d+(?:,\d+)*)\}")


def _obf_name():
    return "_0x" + "".join(random.choice("0123456789abcdef") for _ in range(random.randint(4, 6)))


def _obf_layer(inner_src):
    """한 층: 롤링 XOR + 배열 순열 + 난독화된 순수 Lua 디코더 (동작 100% 보존)"""
    data = inner_src.encode("utf-8")
    key = [random.randint(1, 255) for _ in range(32)]
    kl = len(key)
    cipher, prev = [], 0
    for i, pb in enumerate(data):
        c = ((((pb + (i * 7)) & 0xFF) ^ key[i % kl] ^ (i % 251) ^ prev)) & 0xFF
        cipher.append(c)
        prev = c
    n = len(cipher)
    order = list(range(n))
    random.shuffle(order)
    stored = [cipher[order[i]] for i in range(n)]
    perm = [order[i] + 1 for i in range(n)]
    g = {k: _obf_name() for k in
         ("D", "P", "K", "C", "i", "c", "p", "prev", "bx", "a", "b", "r", "bit", "x", "y", "out", "src", "ld", "kl")}
    junk = "".join(f"local {_obf_name()}={random.randint(1000, 99999)};" for _ in range(random.randint(6, 12)))

    def arr(lst):
        return "{" + ",".join(str(v) for v in lst) + "}"

    return (
        f"{junk}\n"
        f"local {g['bx']}=function({g['a']},{g['b']})\n"
        f" local {g['r']},{g['bit']}=0,1\n"
        f" while {g['a']}>0 or {g['b']}>0 do\n"
        f"  local {g['x']},{g['y']}={g['a']}%2,{g['b']}%2\n"
        f"  if {g['x']}~={g['y']} then {g['r']}={g['r']}+{g['bit']} end\n"
        f"  {g['a']}=({g['a']}-{g['x']})/2;{g['b']}=({g['b']}-{g['y']})/2;{g['bit']}={g['bit']}*2\n"
        f" end\n"
        f" return {g['r']}\n"
        f"end\n"
        f"local {g['D']}={arr(stored)}\n"
        f"local {g['P']}={arr(perm)}\n"
        f"local {g['K']}={arr(key)}\n"
        f"local {g['kl']}={kl}\n"
        f"local {g['C']}={{}}\n"
        f"for {g['i']}=1,#{g['D']} do {g['C']}[{g['P']}[{g['i']}]]={g['D']}[{g['i']}] end\n"
        f"local {g['out']}={{}}\n"
        f"local {g['prev']}=0\n"
        f"for {g['i']}=1,#{g['C']} do\n"
        f" local {g['c']}={g['C']}[{g['i']}]\n"
        f" local {g['p']}=({g['bx']}({g['bx']}({g['bx']}({g['c']},{g['K']}[(({g['i']}-1)%{g['kl']})+1]),({g['i']}-1)%251),{g['prev']}) - (({g['i']}-1)*7)) % 256\n"
        f" {g['out']}[#{g['out']}+1]=string.char({g['p']})\n"
        f" {g['prev']}={g['c']}\n"
        f"end\n"
        f"local {g['src']}=table.concat({g['out']})\n"
        f"local {g['ld']}=(loadstring or load)({g['src']})\n"
        f"return {g['ld']}()\n"
    )


def lua_obfuscate(source, layers=LUA_LAYERS):
    out = source
    for _ in range(max(1, layers)):
        out = _obf_layer(out)
    return out


def _peel_layer(text):
    arrs = _INT_ARR.findall(text)
    if len(arrs) < 3 or "string.char(" not in text or ("loadstring" not in text and "load(" not in text):
        return None
    D = [int(x) for x in arrs[0].split(",")]
    P = [int(x) for x in arrs[1].split(",")]
    K = [int(x) for x in arrs[2].split(",")]
    if len(D) != len(P) or not K:
        return None
    n, kl = len(D), len(K)
    C = [0] * n
    try:
        for i in range(n):
            C[P[i] - 1] = D[i]
    except Exception:
        return None
    out, prev = bytearray(), 0
    for i in range(n):
        c = C[i]
        out.append((((c ^ K[i % kl] ^ (i % 251) ^ prev) & 0xFF) - (i * 7)) % 256)
        prev = c
    try:
        return out.decode("utf-8")
    except Exception:
        return out.decode("utf-8", "replace")


def _lua_unescape(s):
    def repl(m):
        g = m.group(0)
        if g[1] in "xX":
            return chr(int(g[2:], 16))
        if g[1].isdigit():
            return chr(int(g[1:]))
        return {"\\n": "\n", "\\t": "\t", "\\r": "\r", "\\\"": "\"", "\\'": "'", "\\\\": "\\",
                "\\a": "\a", "\\b": "\b", "\\f": "\f", "\\v": "\v"}.get(g, g[1])
    return re.sub(r"\\x[0-9A-Fa-f]{2}|\\\d{1,3}|\\.", repl, s)


def _fold_string_char(s):
    def repl(m):
        nums = re.findall(r"\d+", m.group(1))
        try:
            return '"' + "".join(chr(int(n)) for n in nums) + '"'
        except Exception:
            return m.group(0)
    return re.sub(r"string\.char\(([\d,\s]+)\)", repl, s)


def _lua_beautify(s):
    out, depth, i, q, n = [], 0, 0, None, len(s)
    while i < n:
        ch = s[i]
        if q:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(s[i + 1]); i += 2; continue
            if ch == q:
                q = None
            i += 1; continue
        if ch in "\"'":
            q = ch; out.append(ch)
        elif ch in "{(":
            depth += 1; out.append(ch)
        elif ch in "})":
            depth = max(0, depth - 1); out.append(ch)
        elif ch == ";":
            out.append(";\n" + "  " * depth)
        else:
            out.append(ch)
        i += 1
    return re.sub(r"\n\s*\n", "\n", "".join(out))


def lua_deobfuscate(source):
    """우리 포맷(xdobf2)이면 모든 층 완전 복원, 아니면 best-effort 복원/정리"""
    looks_ours = LUA_MARK in source or (
        len(_INT_ARR.findall(source)) >= 3 and "string.char(" in source
        and ("loadstring" in source or "load(" in source))
    if looks_ours:
        cur = source
        for _ in range(12):
            nxt = _peel_layer(cur)
            if nxt is None:
                break
            cur = nxt
        if cur != source:
            return cur
    cur = source
    for _ in range(6):
        m = re.search(r"(?:loadstring|load)\s*\(\s*(\[\[.*?\]\]|\"(?:\\.|[^\"])*\"|'(?:\\.|[^'])*')", cur, re.S)
        if not m:
            break
        lit = m.group(1)
        inner = lit[2:-2] if lit.startswith("[[") else _lua_unescape(lit[1:-1])
        if inner.strip() == cur.strip():
            break
        cur = inner
    cur = _fold_string_char(cur)
    if "\\x" in cur or re.search(r"\\\d{2,3}", cur):
        cur = _lua_unescape(cur)
    return _lua_beautify(cur)


async def _handle_lua(message, args, deobf):
    atts = [a for a in message.attachments if a.filename.lower().endswith((".lua", ".txt", ".luau"))]
    if not atts and message.reference:
        try:
            ref = message.reference.resolved or await message.channel.fetch_message(message.reference.message_id)
            atts = [a for a in ref.attachments if a.filename.lower().endswith((".lua", ".txt", ".luau"))]
        except Exception:
            pass
    if not atts:
        return await message.channel.send(embed=err("파일이 없어요", "`.lua` 파일을 첨부해주세요."))
    for att in atts:
        if att.size > 4 * 1024 * 1024:
            await message.channel.send(embed=err("파일이 너무 커요", f"{att.filename} 은 4MB 를 넘어요."))
            continue
        raw = (await att.read()).decode("utf-8", errors="replace")
        try:
            result = lua_deobfuscate(raw) if deobf else lua_obfuscate(raw)
        except Exception as e:
            await message.channel.send(embed=err("처리 실패", f"{att.filename}\n```{str(e)[:800]}```"))
            continue
        base = os.path.splitext(att.filename)[0]
        suffix = "_deobf" if deobf else "_obf"
        fname = f"{base}{suffix}.lua"
        fp = io.BytesIO(result.encode("utf-8"))
        title = "🔓 lua 난독화 해제 완료" if deobf else "🔒 lua 난독화 완료"
        note = ("일반 난독화는 완벽 복원이 어려워 best-effort 로 정리했어요." if deobf
                else "원본 동작을 그대로 유지하도록 로더 형태로 난독화했어요.")
        await message.channel.send(embed=ok(title, f"📄 **{att.filename}** → `{fname}`\n{note}"),
                                   file=discord.File(fp, filename=fname))


def _deobf_path(key, default=""):
    v = LUA_DEOBF.get(key) or default
    if v and not os.path.isabs(v):
        return os.path.join(BASE_DIR, v)
    return v


async def run_proc(args, cwd=None, timeout=900):
    proc = await asyncio.create_subprocess_exec(
        *args, cwd=cwd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        try:
            proc.kill()
        except Exception:
            pass
        raise RuntimeError(f"시간 초과({timeout}초)로 중단했어요.")
    return proc.returncode, (out or b"").decode("utf-8", "replace")


async def run_moonsec(input_path, workdir):
    exe = _deobf_path("moon_executable")
    lua51 = _deobf_path("lua51", "tools/moonsec/bin/lua5.1")
    decom = _deobf_path("decom_script", "tools/moonsec/decom.lua")
    if not exe or not os.path.exists(exe):
        raise RuntimeError("MoonSec 디옵스케이터 실행파일이 없어요. `config.json` 의 `lua_deobf.moon_executable` 경로를 설정해주세요.\n"
                           "(github.com/tupsutumppu/MoonsecDeobfuscator 를 clone 후 `dotnet build -c Release`)")
    if not os.path.exists(lua51):
        raise RuntimeError(f"lua5.1 실행파일이 없어요: `{lua51}`")
    if not os.path.exists(decom):
        raise RuntimeError(f"decom.lua 가 없어요: `{decom}`")
    luac = os.path.join(workdir, "out.luac")
    out_lua = os.path.join(workdir, "out_decompiled.lua")
    env_timeout = int(LUA_DEOBF.get("timeout", 900))
    code, log = await run_proc([exe, "-dev", "-i", input_path, "-o", luac], cwd=workdir, timeout=env_timeout)
    if code != 0 or not os.path.exists(luac):
        raise RuntimeError(f"MoonSec 디옵스케이트 실패:\n{log[-800:]}")
    try:
        os.chmod(lua51, 0o755)
    except Exception:
        pass
    code2, log2 = await run_proc([lua51, decom, luac, out_lua], cwd=workdir, timeout=env_timeout)
    if not os.path.exists(out_lua):
        raise RuntimeError(f"디컴파일 실패:\n{log2[-800:]}")
    return out_lua


async def run_luraph(input_path, workdir):
    py = LUA_DEOBF.get("python") or "python3"
    cli = _deobf_path("luraph_cli", "tools/luraph/Deobfuscator/deobf/cli.py")
    if not os.path.exists(cli):
        raise RuntimeError(f"Luraph 디옵스케이터 cli.py 가 없어요: `{cli}`")
    out_lua = os.path.join(workdir, "deob.lua")
    engine = str(LUA_DEOBF.get("luraph_engine") or "15")
    args = [py, cli, input_path, "-o", out_lua, "--engine", engine]
    luau = _deobf_path("luraph_luau")
    if luau:
        args += ["--luau", luau]
    env_timeout = int(LUA_DEOBF.get("timeout", 900))
    code, log = await run_proc(args, cwd=os.path.dirname(cli), timeout=env_timeout)
    if not os.path.exists(out_lua):
        raise RuntimeError(f"Luraph 디옵스케이트 실패 (engine={engine}):\n{log[-800:]}")
    return out_lua


OAUTH = CONFIG.get("oauth") or {}
AI_API = CONFIG.get("ai_api") or {}
LUA_DEOBF = CONFIG.get("lua_deobf") or {}
NASA_KEY = CONFIG.get("nasa_api_key") or CONFIG.get("nasa") or "DEMO_KEY"
OAUTH_SCOPES = "identify guilds.join"
DISCORD_API = "https://discord.com/api/v10"
_pending_states = {}


def oauth_ready():
    return all(OAUTH.get(k) for k in ("client_id", "client_secret", "redirect_uri"))


def build_oauth_url(guild_id, role_id, user_id):
    state = uuid.uuid4().hex
    _pending_states[state] = {"guild": guild_id, "role": role_id, "user": user_id, "exp": time.time() + 900}
    for k in [k for k, v in _pending_states.items() if v["exp"] < time.time()]:
        _pending_states.pop(k, None)
    q = urllib.parse.urlencode({
        "client_id": OAUTH["client_id"],
        "redirect_uri": OAUTH["redirect_uri"],
        "response_type": "code",
        "scope": OAUTH_SCOPES,
        "state": state,
        "prompt": "consent",
    })
    return f"https://discord.com/oauth2/authorize?{q}"


async def oauth_exchange(code):
    s = await http()
    payload = {
        "client_id": OAUTH["client_id"],
        "client_secret": OAUTH["client_secret"],
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": OAUTH["redirect_uri"],
    }
    async with s.post(f"{DISCORD_API}/oauth2/token", data=payload,
                      headers={"Content-Type": "application/x-www-form-urlencoded"}) as r:
        return await r.json()


async def oauth_refresh(refresh_token):
    s = await http()
    payload = {
        "client_id": OAUTH["client_id"],
        "client_secret": OAUTH["client_secret"],
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
    }
    async with s.post(f"{DISCORD_API}/oauth2/token", data=payload,
                      headers={"Content-Type": "application/x-www-form-urlencoded"}) as r:
        return await r.json()


async def oauth_me(access_token):
    s = await http()
    async with s.get(f"{DISCORD_API}/users/@me", headers={"Authorization": f"Bearer {access_token}"}) as r:
        return await r.json()


async def guild_join(guild_id, user_id, access_token):
    """저장된 액세스 토큰으로 사용자를 서버에 참여시킴 (guilds.join)"""
    s = await http()
    async with s.put(f"{DISCORD_API}/guilds/{guild_id}/members/{user_id}",
                     headers={"Authorization": f"Bot {BOT_TOKEN}", "Content-Type": "application/json"},
                     json={"access_token": access_token}) as r:
        return r.status


def gen_recovery_key():
    return uuid.uuid4().hex[:16]


def guild_recovery_key(gid, name=None, create=False):
    gk = store.data.setdefault("guild_keys", {})
    recov = store.data.setdefault("recovery", {})
    key = gk.get(str(gid))
    if key and key in recov:
        if name:
            recov[key]["guild_name"] = name
        return key
    if not create:
        return key
    key = gen_recovery_key()
    gk[str(gid)] = key
    recov[key] = {"guild": gid, "guild_name": name or str(gid), "users": {}}
    return key


def _store_auth(guild_id, user, tok, name=None):
    key = guild_recovery_key(guild_id, name, create=True)
    recov = store.data["recovery"][key]
    recov["users"][str(user["id"])] = tok.get("refresh_token")


async def _web_root(request):
    from aiohttp import web
    return web.Response(text="OK", content_type="text/plain")


def _page(title, msg, color="#5865F2"):
    from aiohttp import web
    html = f"""<!doctype html><html lang="ko"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<body style="margin:0;font-family:system-ui,'Segoe UI',sans-serif;background:#0b0d12;color:#e7e9ee;
display:flex;min-height:100vh;align-items:center;justify-content:center">
<div style="max-width:420px;padding:40px;text-align:center;background:#171a21;border-radius:16px;border:1px solid #262a35">
<div style="width:64px;height:64px;margin:0 auto 20px;border-radius:50%;background:{color};
display:flex;align-items:center;justify-content:center;font-size:32px">✓</div>
<h1 style="font-size:20px;margin:0 0 10px">{title}</h1>
<p style="color:#9aa0ac;line-height:1.6;margin:0">{msg}</p>
<p style="color:#5a6072;font-size:13px;margin-top:24px">이 창은 닫으셔도 됩니다.</p>
</div></body></html>"""
    return web.Response(text=html, content_type="text/html")


async def post_auth_log(guild_id, user):
    cid = store.data.get("auth_log", {}).get(str(guild_id))
    if not cid:
        return
    ch = bot.get_channel(cid)
    if not ch:
        return
    try:
        u = await bot.fetch_user(int(user["id"]))
    except Exception:
        u = None
    now = dt.datetime.now(dt.timezone.utc)
    e = embed("📒 인증 로그", None, COLOR_OK)
    e.add_field(name="인증 시각", value=ts(now), inline=False)
    e.add_field(name="닉네임", value=(u.global_name or u.name) if u else user.get("username", "-"), inline=True)
    e.add_field(name="아이디", value=f"`{u.name if u else user.get('username','-')}`", inline=True)
    e.add_field(name="사용자 ID", value=f"`{user.get('id')}`", inline=True)
    if u:
        av = u.display_avatar.with_size(1024)
        e.set_thumbnail(url=av.url)
        e.add_field(name="계정 생성일", value=f"{ts(u.created_at)}", inline=False)
        if u.banner:
            e.set_image(url=u.banner.with_size(1024).url)
    await safe_send(ch, embed=e)


async def _web_callback(request):
    code = request.query.get("code")
    state = request.query.get("state")
    info = _pending_states.pop(state, None)
    if not code or not info or info["exp"] < time.time():
        return _page("인증 실패", "인증 요청이 만료되었거나 잘못되었습니다. 다시 인증 버튼을 눌러주세요.", "#ED4245")
    try:
        tok = await oauth_exchange(code)
        if "access_token" not in tok:
            return _page("인증 실패", "토큰 교환에 실패했습니다.", "#ED4245")
        user = await oauth_me(tok["access_token"])
        guild = bot.get_guild(info["guild"])
        _store_auth(info["guild"], user, tok, guild.name if guild else None)
        await store.save()
        role = guild.get_role(info["role"]) if guild else None
        if guild and role:
            try:
                member = guild.get_member(int(user["id"])) or await guild.fetch_member(int(user["id"]))
                await member.add_roles(role, reason="OAuth 인증")
            except Exception:
                pass
        try:
            await post_auth_log(info["guild"], user)
        except Exception:
            pass
        return _page("인증 완료", f"{user.get('username','')} 님, 인증이 완료되었습니다. 디스코드로 돌아가세요.", "#57F287")
    except Exception as e:
        return _page("인증 오류", f"처리 중 오류가 발생했습니다: {str(e)[:120]}", "#ED4245")


async def start_web_server():
    from aiohttp import web
    app = web.Application()
    app.router.add_get("/", _web_root)
    if oauth_ready():
        app.router.add_get("/oauth/callback", _web_callback)
    else:
        print("[OAuth] 미설정 · 인증/복구키는 config 의 oauth 값을 채워야 동작합니다.")
    port = int(os.environ.get("PORT") or OAUTH.get("port") or 8080)
    try:
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "0.0.0.0", port)
        await site.start()
        print(f"[웹서버] 시작 · 포트 {port}")
    except Exception as e:
        print(f"[웹서버] 시작 실패 (포트 {port}): {str(e)[:120]} · 봇은 정상 동작합니다.")


async def download_url(url, workdir, cap=1024 * 1024 * 1024):
    sess = await http()
    async with sess.get(url) as r:
        if r.status != 200:
            raise RuntimeError(f"링크에서 다운로드 실패 (HTTP {r.status})")
        ct = (r.headers.get("Content-Type") or "").lower()
        ext = os.path.splitext(urllib.parse.urlparse(url).path)[1]
        if ext.lower() not in VIDEO_EXTS:
            ext = ".mp4" if "video" in ct else (ext or ".bin")
        path = os.path.join(workdir, "dl" + ext)
        size = 0
        with open(path, "wb") as f:
            async for chunk in r.content.iter_chunked(1 << 16):
                size += len(chunk)
                if size > cap:
                    raise RuntimeError("파일이 너무 큽니다 (1GB 초과)")
                f.write(chunk)
    if size == 0:
        raise RuntimeError("빈 파일이에요. 링크를 확인해주세요.")
    return path, size


_CUSTOM_EMOJI_RE = re.compile(r"^<a?:\w+:\d+>$")


def is_emoji(text):
    text = (text or "").strip()
    if not text:
        return False
    if _CUSTOM_EMOJI_RE.match(text):
        return True
    if any(c.isalnum() for c in text):
        return False
    if any(0x2190 <= ord(c) <= 0x21FF for c in text):
        return False
    pictos = [c for c in text if ord(c) >= 0x1F000]
    regionals = [c for c in text if 0x1F1E6 <= ord(c) <= 0x1F1FF]
    if len(pictos) - (1 if len(regionals) == 2 else 0) > 1:
        return False
    return any(ord(c) >= 0x1F000 or 0x2600 <= ord(c) <= 0x27BF or 0x2B00 <= ord(c) <= 0x2BFF for c in text)


@command("웹훅 목록", "웹훅목록", "웹훅 리스트")
async def cmd_webhook_list(message, args):
    if not need_guild(message):
        return
    if not message.guild.me.guild_permissions.manage_webhooks:
        return await message.channel.send(embed=err("권한 부족", "봇에게 `웹훅 관리` 권한이 필요해요."))
    hooks = await message.guild.webhooks()
    hooks = [h for h in hooks if h.url]
    if not hooks:
        return await message.channel.send(embed=embed("웹훅 없음", "이 서버에는 웹훅이 없어요.", COLOR_WARN))
    blocks = []
    for h in hooks:
        ch = f"<#{h.channel_id}>" if h.channel_id else "?"
        blocks.append(f"🪝 **{h.name}** · {ch}\n```{h.url}```")
    header = f"🪝 **웹훅 목록** · 총 {len(hooks)}개"
    chunk = header + "\n"
    for b in blocks:
        if len(chunk) + len(b) > 1900:
            await message.channel.send(chunk, allowed_mentions=discord.AllowedMentions.none())
            chunk = ""
        chunk += b + "\n"
    if chunk.strip():
        await message.channel.send(chunk, allowed_mentions=discord.AllowedMentions.none())


class _IdModal(discord.ui.Modal):
    def __init__(self, kind):
        self.kind = kind
        titles = {"discord": "디스코드 유저 조회", "roblox": "로블록스 유저 조회", "mc": "마크 서버 조회"}
        labels = {"discord": "조회할 사용자 ID", "roblox": "조회할 유저 아이디/ID", "mc": "조회할 서버 주소"}
        phs = {"discord": "예: 123456789012345678", "roblox": "예: builderman", "mc": "예: mc.hypixel.net"}
        super().__init__(title=titles[kind])
        self.value = discord.ui.TextInput(label=labels[kind], placeholder=phs[kind], max_length=100)
        self.add_item(self.value)

    async def on_submit(self, interaction: discord.Interaction):
        vis = effective_vis(interaction.user.id, f"lookup:{self.kind}")
        await interaction.response.defer(ephemeral=(vis != "public"), thinking=True)
        q = self.value.value.strip()
        if self.kind == "discord":
            uid = parse_id(q)
            if not uid:
                return await respond_private(interaction, embed=err("ID 오류", "숫자 ID를 입력해주세요."), vis=vis)
            e, error = await build_discord_user_embed(uid)
        elif self.kind == "roblox":
            e, error = await build_roblox_embed(q)
        else:
            st, error = await mc_status(q)
            if st:
                return await respond_private(interaction, embed=build_mc_embed(q, st),
                                             file=st["icon"] if st.get("icon") else None, vis=vis)
            if error == "offline":
                return await respond_private(interaction, embed=embed("서버 오프라인", f"`{q}` 가 꺼져 있어요.", COLOR_ERR), vis=vis)
            e = None
        if not e:
            return await respond_private(interaction, embed=err("조회 실패", error or "결과가 없어요."), vis=vis)
        await respond_private(interaction, embed=e, vis=vis)


def _mk_search_button(cls_name, custom_id, label, emoji, kind):
    class _Btn(discord.ui.DynamicItem[discord.ui.Button], template=custom_id):
        def __init__(self):
            super().__init__(discord.ui.Button(label=label, emoji=emoji,
                                               style=discord.ButtonStyle.primary, custom_id=custom_id))

        @classmethod
        async def from_custom_id(cls, interaction, item, match):
            return cls()

        async def callback(self, interaction):
            await interaction.response.send_modal(_IdModal(kind))
    _Btn.__name__ = cls_name
    return _Btn


DiscordUserSearchBtn = _mk_search_button("DiscordUserSearchBtn", "search:discord", "유저 조회", "🔎", "discord")
RobloxUserSearchBtn = _mk_search_button("RobloxUserSearchBtn", "search:roblox", "유저 조회", "🎮", "roblox")
McServerSearchBtn = _mk_search_button("McServerSearchBtn", "search:mc", "서버 조회", "⛏️", "mc")


def _panel(btn_cls, title, desc, color=COLOR_MAIN):
    view = discord.ui.View(timeout=None)
    view.add_item(btn_cls())
    return embed(title, desc, color), view


async def send_menu(message, e, view):
    await message.channel.send(embed=e, view=view, delete_after=180)


async def send_menu_private(message, e, view):
    if message.guild is None:
        return await message.channel.send(embed=e, view=view)
    pref = store.data.get("msg_pref", {}).get(str(message.author.id), "public")
    if pref == "dm":
        try:
            await message.author.send(embed=e, view=view)
            await message.channel.send(embed=ok("DM 확인", "DM으로 보냈어요."), delete_after=15)
            return
        except discord.Forbidden:
            pass
    await message.channel.send(embed=e, view=view, delete_after=180)


_LOOKUP_CFG = {
    "discord": ("유저 조회", "🔎", DiscordUserSearchBtn, "🔎 디스코드 유저 조회",
                "아래 **유저 조회** 버튼을 누르고 사용자 ID를 입력하면 결과를 보여드려요.", COLOR_MAIN),
    "roblox": ("유저 조회", "🎮", RobloxUserSearchBtn, "🎮 로블록스 유저 조회",
               "아래 **유저 조회** 버튼을 누르고 아이디를 입력하면 결과를 보여드려요.", 0xE2231A),
    "mc": ("상태 조회", "⛏️", McServerSearchBtn, "⛏️ 마크 서버 조회",
           "아래 **서버 조회** 버튼을 누르고 서버 주소를 입력하면 결과를 보여드려요.", 0x44A033),
}


class _LookupMenu(discord.ui.Select):
    def __init__(self, kind, author_id):
        self.kind = kind
        self.author_id = author_id
        look_label, look_emoji = _LOOKUP_CFG[kind][0], _LOOKUP_CFG[kind][1]
        opts = [
            discord.SelectOption(label=look_label, value="lookup", emoji=look_emoji,
                                 description="바로 조회하기"),
            discord.SelectOption(label="조회 패널 설치", value="panel", emoji="📋",
                                 description="이 채널에 조회 버튼 설치"),
        ]
        super().__init__(placeholder="원하는 작업 선택", options=opts, min_values=1, max_values=1)

    async def callback(self, interaction):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message(embed=err("사용 불가", "메뉴를 연 본인만 사용할 수 있어요."), ephemeral=True)
        if self.values[0] == "lookup":
            return await interaction.response.send_modal(_IdModal(self.kind))
        if interaction.guild is None:
            return await interaction.response.send_message(embed=err("서버 전용", "조회 패널 설치는 서버 채널에서만 돼요."), ephemeral=True)
        _, _, btn_cls, title, desc, color = _LOOKUP_CFG[self.kind][1:]
        e, view = _panel(btn_cls, title, desc, color)
        await interaction.channel.send(embed=e, view=view)
        await interaction.response.edit_message(embed=ok("패널 설치됨", "이 채널에 조회 패널을 설치했어요."), view=None)


@command("디스코드", "디스코드 사용자 조회", "디코 유저검색", "디코유저검색", "디스코드 조회", "디코조회")
async def cmd_discord_menu(message, args):
    v = discord.ui.View(timeout=180)
    v.add_item(_LookupMenu("discord", message.author.id))
    await send_menu_private(message, embed("🔎 디스코드 유저", "원하는 작업을 선택하세요.\n\n🔎 **유저 조회** · ID로 바로 조회\n📋 **조회 패널 설치** · 이 채널에 조회 버튼 설치"), v)


@command("로블록스", "로블록스 유저 조회", "로블 유저검색", "로블유저검색", "로블록스 조회", "로블조회")
async def cmd_roblox_menu(message, args):
    v = discord.ui.View(timeout=180)
    v.add_item(_LookupMenu("roblox", message.author.id))
    await send_menu_private(message, embed("🎮 로블록스 유저", "원하는 작업을 선택하세요.\n\n🎮 **유저 조회** · 아이디로 바로 조회\n📋 **조회 패널 설치** · 이 채널에 조회 버튼 설치", 0xE2231A), v)


@command("마크", "마크 서버", "마크서버", "마크서버 상태", "마인크래프트 서버", "마크조회")
async def cmd_mc_menu(message, args):
    v = discord.ui.View(timeout=180)
    v.add_item(_LookupMenu("mc", message.author.id))
    await send_menu_private(message, embed("⛏️ 마크 서버", "원하는 작업을 선택하세요.\n\n⛏️ **상태 조회** · 주소로 바로 조회\n📋 **조회 패널 설치** · 이 채널에 조회 버튼 설치", 0x44A033), v)


async def _do_yt_notify(channel, url):
    channel_id = await resolve_youtube_channel(url.split()[0])
    if not channel_id:
        return await channel.send(embed=err("채널을 찾을 수 없음", "유튜브 채널 링크를 확인해주세요."))
    try:
        name, videos = await fetch_youtube_feed(channel_id)
    except Exception as ex:
        return await channel.send(embed=err("유튜브 피드 조회 실패", str(ex)[:300]))
    for sub in store.data["youtube"]:
        if sub["yt_channel"] == channel_id and sub["discord_channel"] == channel.id:
            return await channel.send(embed=embed("🔔 이미 등록됨", f"**{name}** 채널 알림이 이미 이 채널에 설정되어 있어요.", COLOR_WARN))
    store.data["youtube"].append({
        "discord_channel": channel.id, "yt_channel": channel_id, "name": name,
        "seen": [v["id"] for v in videos], "added_at": dt.datetime.now(dt.timezone.utc).isoformat(),
    })
    await store.save()
    e = ok("유튜브 알림 등록 완료",
           f"🔔 **[{name}](https://www.youtube.com/channel/{channel_id})** 채널에 새 영상이 올라오면\n"
           f"{channel.mention} 에 @everyone 멘션과 함께 알려드릴게요!")
    e.add_field(name="🆔 채널 ID", value=f"`{channel_id}`")
    e.add_field(name="⏱️ 확인 주기", value=f"{YOUTUBE_CHECK_SECONDS // 60}분")
    await channel.send(embed=e)


class _Ctx:
    def __init__(self, channel, guild):
        self.channel = channel
        self.guild = guild


async def _do_ytdl(channel, guild, url):
    if not ffmpeg_exe():
        return await channel.send(embed=err("ffmpeg 없음", "`pip install imageio-ffmpeg` 를 실행해주세요."))
    status = await channel.send(embed=loading("유튜브 영상 처리 중", "영상 다운로드 중..."))
    workdir = tempfile.mkdtemp(prefix="ytdl_")
    try:
        async with video_lock:
            info = await asyncio.to_thread(_ytdlp_download, url, workdir)
            await deliver_video(_Ctx(channel, guild), info["path"], os.path.getsize(info["path"]),
                                info.get("title") or "video", status, workdir)
    except Exception as ex:
        try:
            await status.edit(embed=err("유튜브 영상 처리 실패", f"```{str(ex)[:1000]}```"))
        except Exception:
            await safe_send(channel, embed=err("유튜브 영상 처리 실패", str(ex)[:1000]))
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


class YoutubeLinkModal(discord.ui.Modal):
    def __init__(self, action, channel, guild):
        super().__init__(title="유튜브 알림 등록" if action == "notify" else "유튜브 영상 다운로드")
        self.action = action
        self.channel = channel
        self.guild = guild
        label = "유튜브 채널 링크" if action == "notify" else "영상 링크"
        ph = "https://www.youtube.com/@channel" if action == "notify" else "https://youtu.be/..."
        self.link = discord.ui.TextInput(label=label, placeholder=ph, max_length=300)
        self.add_item(self.link)

    async def on_submit(self, interaction):
        url = self.link.value.strip()
        if self.action == "notify":
            if self.guild is None:
                return await interaction.response.send_message(embed=err("서버 전용", "알림 등록은 서버 채널에서만 돼요."), ephemeral=True)
            await interaction.response.send_message(embed=ok("알림 등록 중", "잠시만요..."), ephemeral=True)
            await _do_yt_notify(self.channel, url)
        else:
            if not url.startswith("http"):
                return await interaction.response.send_message(embed=err("링크 오류", "올바른 영상 링크를 입력해주세요."), ephemeral=True)
            await interaction.response.send_message(embed=ok("다운로드 시작", "처리 중이에요. 이 채널에 결과를 보낼게요."), ephemeral=True)
            await _do_ytdl(self.channel, self.guild, url)


class _YoutubeMenu(discord.ui.Select):
    def __init__(self, author_id, channel, guild, can_notify):
        self.author_id = author_id
        self.channel = channel
        self.guild = guild
        self.can_notify = can_notify
        opts = [discord.SelectOption(label="영상 다운로드", value="download", emoji="⬇️", description="유튜브·틱톡 등 다운로드")]
        if can_notify:
            opts.insert(0, discord.SelectOption(label="알림 등록", value="notify", emoji="🔔", description="새 영상 올라오면 알림"))
        super().__init__(placeholder="원하는 작업 선택", options=opts, min_values=1, max_values=1)

    async def callback(self, interaction):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message(embed=err("사용 불가", "메뉴를 연 본인만 사용할 수 있어요."), ephemeral=True)
        if self.values[0] == "notify" and not self.can_notify:
            return await interaction.response.send_message(embed=err("권한 없음", "알림 등록은 사용권 보유자만 가능해요."), ephemeral=True)
        await interaction.response.send_modal(YoutubeLinkModal(self.values[0], self.channel, self.guild))


@command("유튜브")
async def cmd_youtube_menu(message, args):
    can_notify = has_license(message.author, message.guild)
    v = discord.ui.View(timeout=180)
    v.add_item(_YoutubeMenu(message.author.id, message.channel, message.guild, can_notify))
    desc = "원하는 작업을 선택하세요.\n\n⬇️ **영상 다운로드** · 유튜브·틱톡 등 화질 유지 다운로드"
    if can_notify:
        desc = "원하는 작업을 선택하세요.\n\n🔔 **알림 등록** · 새 영상 올라오면 @everyone 알림\n⬇️ **영상 다운로드** · 유튜브·틱톡 등 화질 유지 다운로드"
    await send_menu_private(message, embed("📺 유튜브", desc, 0xFF0000), v)


async def _lua_menu_ack(interaction, e):
    try:
        await interaction.response.edit_message(embed=e, view=None)
    except Exception:
        try:
            await interaction.response.send_message(embed=e, ephemeral=(interaction.guild is not None))
        except Exception:
            pass


async def _lua_process(dm, fmsg, mode):
    att = next((a for a in fmsg.attachments if a.filename.lower().endswith((".lua", ".luau", ".txt"))), None)
    if not att:
        return await dm.send(embed=err("파일 형식 오류", "`.lua` / `.luau` / `.txt` 파일을 첨부해주세요."))
    if mode in ("obf", "own"):
        if att.size > 256 * 1024:
            return await dm.send(embed=err("파일이 너무 커요", "난독화/복원은 256KB 이하 파일만 돼요."))
        raw = (await att.read()).decode("utf-8", errors="replace")
        try:
            if mode == "obf":
                result = await asyncio.wait_for(asyncio.to_thread(lua_obfuscate, raw), timeout=30)
            else:
                result = await asyncio.wait_for(asyncio.to_thread(lua_deobfuscate, raw), timeout=30)
        except asyncio.TimeoutError:
            return await dm.send(embed=err("시간 초과", "파일이 너무 복잡해서 처리에 실패했어요. 더 작은 파일로 시도해주세요."))
        except Exception as ex:
            return await dm.send(embed=err("처리 실패", f"```{str(ex)[:800]}```"))
        if len(result) > 20 * 1024 * 1024:
            return await dm.send(embed=err("결과가 너무 커요", "난독화 결과가 너무 커서 보낼 수 없어요. 더 작은 파일로 시도해주세요."))
        base = os.path.splitext(att.filename)[0]
        suffix = "_obf" if mode == "obf" else "_deobf"
        fname = f"{base}{suffix}.lua"
        title = "🔒 lua 난독화 완료" if mode == "obf" else "🔓 봇 난독화 복원 완료"
        await dm.send(embed=ok(title, f"📄 **{att.filename}** → `{fname}`"),
                      file=discord.File(io.BytesIO(result.encode("utf-8")), filename=fname))
        return
    if att.size > 8 * 1024 * 1024:
        return await dm.send(embed=err("파일이 너무 커요", "8MB 이하만 돼요."))
    label = "MoonSec" if mode == "moonsec" else "Luraph"
    status = await dm.send(embed=embed(f"⏳ {label} 해독 중", "처리 중... 오래 걸릴 수 있어요 ⏳", COLOR_WARN))
    workdir = tempfile.mkdtemp(prefix="luadeob_")
    try:
        src = os.path.join(workdir, "input.lua")
        await att.save(src)
        out_path = await (run_moonsec(src, workdir) if mode == "moonsec" else run_luraph(src, workdir))
        base = os.path.splitext(att.filename)[0]
        fname = f"{base}_deobf.lua"
        with open(out_path, "rb") as f:
            file = discord.File(io.BytesIO(f.read()), filename=fname)
        try:
            await status.delete()
        except Exception:
            pass
        await dm.send(embed=ok(f"{label} 해독 완료", f"📄 **{att.filename}** → `{fname}`"), file=file)
    except Exception as ex:
        try:
            await status.edit(embed=err(f"{label} 해독 실패", f"```{str(ex)[:1200]}```"))
        except Exception:
            await dm.send(embed=err("해독 실패", str(ex)[:1200]))
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


async def _lua_start(interaction, mode):
    user = interaction.user
    labels = {"obf": "난독화", "own": "봇 난독화 복원", "moonsec": "MoonSec 해독", "luraph": "Luraph 해독"}
    try:
        dm = await user.create_dm()
        await dm.send(content=user.mention,
                      embed=embed(f"📄 {labels[mode]}", "진행할 **`.lua` / `.luau` / `.txt`** 파일을 이 DM에 **첨부**해서 보내주세요.\n\n⏳ 3분 안에 보내지 않으면 자동 취소돼요."))
        await _record_dm(user.id)
    except discord.Forbidden:
        return await _lua_menu_ack(interaction, err("DM 실패", "DM이 막혀 있어요. 서버 멤버 DM을 허용하고 다시 시도해주세요."))
    if interaction.guild is None:
        await _lua_menu_ack(interaction, ok(labels[mode], "아래 안내에 따라 파일을 첨부해 보내주세요."))
    else:
        await _lua_menu_ack(interaction, ok("DM 전송", f"**{labels[mode]}** · DM으로 안내를 보냈어요. 파일을 보내주세요."))

    def check(m):
        return m.author.id == user.id and m.guild is None and bool(m.attachments)
    try:
        fmsg = await bot.wait_for("message", check=check, timeout=180)
    except asyncio.TimeoutError:
        try:
            await dm.send(embed=err("시간 초과", "파일을 받지 못했어요. 다시 `!lua` 를 실행해주세요."))
        except Exception:
            pass
        return
    await _lua_process(dm, fmsg, mode)


class _LuaMenu(discord.ui.Select):
    def __init__(self, author_id):
        self.author_id = author_id
        opts = [
            discord.SelectOption(label="난독화", value="obf", emoji="🔒", description="lua/luau 파일 난독화"),
            discord.SelectOption(label="해독 · 봇 난독화 복원", value="own", emoji="🔓", description="이 봇이 만든 난독화 복원"),
            discord.SelectOption(label="해독 · MoonSec", value="moonsec", emoji="🌙", description="MoonSec V3 해독"),
            discord.SelectOption(label="해독 · Luraph", value="luraph", emoji="🟥", description="Luraph v14.x/v15 해독"),
        ]
        super().__init__(placeholder="작업 선택 (난독화 / 해독)", options=opts, min_values=1, max_values=1)

    async def callback(self, interaction):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message(embed=err("사용 불가", "메뉴를 연 본인만 사용할 수 있어요."), ephemeral=True)
        await _lua_start(interaction, self.values[0])


@command("lua", "루아", "lua난독화", "lua 난독화")
async def cmd_lua(message, args):
    v = discord.ui.View(timeout=180)
    v.add_item(_LuaMenu(message.author.id))
    await send_menu_private(message, embed("🧩 lua 도구", "원하는 작업을 선택하세요.\n\n🔒 **난독화**\n🔓 **해독** · 봇 난독화 복원 / MoonSec / Luraph\n\n선택하면 DM으로 파일을 받아 처리해 드려요."), v)


class TicketCreateModal(discord.ui.Modal, title="티켓 패널 생성"):
    role = discord.ui.TextInput(label="관리 역할 ID", placeholder="예: 123456789012345678", max_length=25)

    def __init__(self, channel, guild):
        super().__init__()
        self.channel = channel
        self.guild = guild

    async def on_submit(self, interaction):
        rid = parse_id(str(self.role.value))
        role = self.guild.get_role(rid) if (rid and self.guild) else None
        if not role:
            return await interaction.response.send_message(embed=err("역할을 찾을 수 없음", "올바른 관리 역할 ID를 입력해주세요."), ephemeral=True)
        reasons = ticket_reasons()
        lines = "\n".join(f"{r['emoji']} **{r['name']}**" + (f" · {r['desc']}" if r.get('desc') else "") for r in reasons)
        e = embed("🎫 티켓 센터", "도움이 필요하신가요? 아래 드롭다운에서 **티켓 종류**를 선택해주세요.\n\n" + lines)
        if self.guild.icon:
            e.set_thumbnail(url=self.guild.icon.url)
        sent = await self.channel.send(embed=e, view=build_ticket_select(role.id))
        store.data.setdefault("ticket_panels", []).append(
            {"channel": self.channel.id, "message": sent.id, "role": role.id})
        await store.save()
        await interaction.response.send_message(embed=ok("티켓 패널 설치됨", "이 채널에 티켓 센터를 설치했어요."), ephemeral=True)


class _TicketMenu(discord.ui.Select):
    def __init__(self, author_id, channel, guild):
        self.author_id = author_id
        self.channel = channel
        self.guild = guild
        opts = [
            discord.SelectOption(label="티켓 생성", value="create", emoji="🎫", description="티켓 센터 패널 설치"),
            discord.SelectOption(label="티켓 설정", value="config", emoji="⚙️", description="사유/자동닫기 관리"),
        ]
        super().__init__(placeholder="원하는 작업 선택", options=opts, min_values=1, max_values=1)

    async def callback(self, interaction):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message(embed=err("사용 불가", "메뉴를 연 본인만 사용할 수 있어요."), ephemeral=True)
        if self.values[0] == "create":
            return await interaction.response.send_modal(TicketCreateModal(self.channel, self.guild))
        await interaction.response.edit_message(embed=ok("티켓 설정", "아래 설정 패널을 확인하세요."), view=None)
        await _send_ticket_config(self.channel)


@command("티켓")
async def cmd_ticket(message, args):
    if not need_guild(message):
        return
    v = discord.ui.View(timeout=180)
    v.add_item(_TicketMenu(message.author.id, message.channel, message.guild))
    await message.channel.send(
        embed=embed("🎫 티켓", "원하는 작업을 선택하세요.\n\n🎫 **티켓 생성** · 티켓 센터 패널 설치\n⚙️ **티켓 설정** · 사유/자동닫기 관리"),
        view=v, delete_after=180)


def _norm_cmd(text):
    return re.sub(r"\s+", "", (text or "").lstrip("!").strip()).lower()


def resolve_cmd(text):
    target = _norm_cmd(text)
    if not target:
        return None, None
    for phrase, fn in HANDLERS:
        if _norm_cmd(phrase) == target:
            return fn.__name__, phrase
    return None, None


def cmd_display_name(fnname):
    for phrase, fn in HANDLERS:
        if fn.__name__ == fnname:
            return "!" + phrase
    return fnname


class DisableCmdModal(discord.ui.Modal, title="명령어 비활성화"):
    cmd = discord.ui.TextInput(label="비활성화할 명령어", placeholder="예: !웹훅 생성", max_length=50)

    async def on_submit(self, interaction):
        fnname, phrase = resolve_cmd(str(self.cmd.value))
        if not fnname:
            return await interaction.response.send_message(embed=err("명령어 없음", "그런 명령어를 찾을 수 없어요."), ephemeral=True)
        if fnname == "cmd_cmdctrl":
            return await interaction.response.send_message(embed=err("보호된 명령어", "`!명령어 제어` 는 비활성화할 수 없어요."), ephemeral=True)
        dl = store.data.setdefault("disabled_cmds", [])
        if fnname not in dl:
            dl.append(fnname)
            await store.save()
        await interaction.response.send_message(embed=ok("비활성화됨", f"`!{phrase}` 명령어를 껐어요. 이제 사용할 수 없어요."), ephemeral=True)


class EnableCmdModal(discord.ui.Modal, title="명령어 활성화"):
    cmd = discord.ui.TextInput(label="활성화할 명령어", placeholder="예: !웹훅 생성", max_length=50)

    async def on_submit(self, interaction):
        fnname, phrase = resolve_cmd(str(self.cmd.value))
        if not fnname:
            return await interaction.response.send_message(embed=err("명령어 없음", "그런 명령어를 찾을 수 없어요."), ephemeral=True)
        dl = store.data.setdefault("disabled_cmds", [])
        if fnname in dl:
            dl.remove(fnname)
            await store.save()
            return await interaction.response.send_message(embed=ok("활성화됨", f"`!{phrase}` 명령어를 다시 켰어요."), ephemeral=True)
        await interaction.response.send_message(embed=embed("이미 켜짐", f"`!{phrase}` 는 비활성화 상태가 아니에요.", COLOR_WARN), ephemeral=True)


class _CmdCtrlMenu(discord.ui.Select):
    def __init__(self, author_id):
        self.author_id = author_id
        opts = [
            discord.SelectOption(label="비활성화", value="disable", emoji="🚫", description="명령어 끄기"),
            discord.SelectOption(label="비활성화 목록", value="list", emoji="📃", description="끈 명령어 보기 · 다시 켜기"),
        ]
        super().__init__(placeholder="작업 선택", options=opts, min_values=1, max_values=1)

    async def callback(self, interaction):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message(embed=err("사용 불가", "메뉴를 연 본인만 사용할 수 있어요."), ephemeral=True)
        if self.values[0] == "disable":
            return await interaction.response.send_modal(DisableCmdModal())
        dl = store.data.get("disabled_cmds", [])
        names = [cmd_display_name(n) for n in dl] or ["(비활성화된 명령어 없음)"]
        e = embed("🚫 비활성화된 명령어", "\n".join(f"- `{x}`" for x in names))
        v = discord.ui.View(timeout=180)
        btn = discord.ui.Button(label="명령어 활성화", style=discord.ButtonStyle.success, emoji="✅")

        async def _en(i):
            if i.user.id != self.author_id:
                return await i.response.send_message(embed=err("사용 불가", "본인만 사용할 수 있어요."), ephemeral=True)
            await i.response.send_modal(EnableCmdModal())
        btn.callback = _en
        v.add_item(btn)
        await interaction.response.send_message(embed=e, view=v, ephemeral=True)


@command("명령어 제어", "명령어제어", "커맨드 제어")
async def cmd_cmdctrl(message, args):
    if not need_guild(message):
        return
    v = discord.ui.View(timeout=180)
    v.add_item(_CmdCtrlMenu(message.author.id))
    await message.channel.send(
        embed=embed("⚙️ 명령어 제어", "작업을 선택하세요.\n\n🚫 **비활성화** · 명령어를 끄기\n📃 **비활성화 목록** · 끈 명령어 보기 + 다시 켜기"),
        view=v, delete_after=180)


class _ChannelSetMenu(discord.ui.Select):
    def __init__(self, author_id, channel_id):
        self.author_id = author_id
        self.channel_id = channel_id
        opts = [
            discord.SelectOption(label="비활성", value="off", emoji="🚫", description="이 채널에서 모든 명령어 차단"),
            discord.SelectOption(label="활성", value="on", emoji="✅", description="이 채널에서 명령어 다시 허용"),
        ]
        super().__init__(placeholder="채널 상태 선택", options=opts, min_values=1, max_values=1)

    async def callback(self, interaction):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message(embed=err("사용 불가", "메뉴를 연 본인만 사용할 수 있어요."), ephemeral=True)
        lst = store.data.setdefault("disabled_channels", [])
        cid = str(self.channel_id)
        if self.values[0] == "off":
            if cid not in lst:
                lst.append(cid)
            await store.save()
            await interaction.response.edit_message(embed=ok("채널 비활성", "이 채널에서는 이제 **모든 명령어가 작동하지 않아요.**\n(다시 `!채널설정` → 활성 으로 해제)"), view=None)
        else:
            if cid in lst:
                lst.remove(cid)
            await store.save()
            await interaction.response.edit_message(embed=ok("채널 활성", "이 채널에서 다시 명령어를 쓸 수 있어요."), view=None)


@command("채널설정", "채널 설정")
async def cmd_channelset(message, args):
    if not need_guild(message):
        return
    cur = "🚫 비활성" if str(message.channel.id) in store.data.get("disabled_channels", []) else "✅ 활성"
    v = discord.ui.View(timeout=180)
    v.add_item(_ChannelSetMenu(message.author.id, message.channel.id))
    e = embed("⚙️ 채널 설정", "이 채널에서 명령어 사용을 **비활성/활성** 중 고르세요.")
    e.add_field(name="현재 상태", value=cur, inline=True)
    await message.channel.send(embed=e, view=v, delete_after=180)


@command("탐아", "타임아웃", "timeout")
async def cmd_timeout(message, args):
    if not need_guild(message):
        return
    parts = args.split(maxsplit=2)
    if len(parts) < 2:
        return await message.channel.send(embed=err("사용법", "`!탐아 (유저id) (시간) [사유]`\n예: `!탐아 123456789 10m 도배`"))
    uid = parse_id(parts[0])
    secs = parse_duration(parts[1])
    reason = parts[2].strip() if len(parts) > 2 else "사유 없음"
    if not uid:
        return await message.channel.send(embed=err("유저 오류", "타임아웃할 유저의 id 또는 멘션을 넣어주세요."))
    if not secs:
        return await message.channel.send(embed=err("시간 오류", "시간 형식이 올바르지 않아요. (예: `30s` `10m` `2h` `1d`)"))
    member = message.guild.get_member(uid)
    if not member:
        return await message.channel.send(embed=err("멤버 없음", "이 서버에 없는 유저예요."))
    if has_license(member, message.guild):
        return await message.channel.send(embed=err("불가", "사용권 보유자는 타임아웃할 수 없어요."))
    secs = min(secs, 28 * 86400)
    until = discord.utils.utcnow() + dt.timedelta(seconds=secs)
    try:
        await member.timeout(until, reason=f"{message.author} · {reason}")
    except discord.Forbidden:
        return await message.channel.send(embed=err("권한 부족", "봇 역할이 대상보다 높아야 하고 '멤버 타임아웃' 권한이 필요해요."))
    e = ok("타임아웃 완료", f"{member.mention} 님을 **{human_duration(secs)}** 동안 타임아웃했어요.")
    e.add_field(name="사유", value=reason, inline=False)
    await message.channel.send(embed=e)


@command("탐아 해제", "타임아웃 해제", "탐아해제")
async def cmd_untimeout(message, args):
    if not need_guild(message):
        return
    uid = parse_id(args)
    if not uid:
        return await message.channel.send(embed=err("사용법", "`!탐아 해제 (유저id)`"))
    member = message.guild.get_member(uid)
    if not member:
        return await message.channel.send(embed=err("멤버 없음", "이 서버에 없는 유저예요."))
    try:
        await member.timeout(None, reason=f"{message.author} 해제")
    except discord.Forbidden:
        return await message.channel.send(embed=err("권한 부족", "봇에게 '멤버 타임아웃' 권한이 필요해요."))
    await message.channel.send(embed=ok("타임아웃 해제", f"{member.mention} 님의 타임아웃을 풀었어요."))


@command("예외 서버 추가", "예외서버 추가", "예외서버추가", "예외 서버")
async def cmd_exception(message, args):
    if not need_guild(message):
        return
    lst = store.data.setdefault("exception_guilds", [])
    gid = str(message.guild.id)
    if gid in lst:
        lst.remove(gid)
        await store.save()
        return await message.channel.send(embed=ok("예외 서버 해제", "이제 이 서버에서 일반 사용자도 공개 명령어를 쓸 수 있어요."))
    lst.append(gid)
    await store.save()
    await message.channel.send(embed=ok("예외 서버 지정",
        "이제 이 서버에서는 **하드코딩 소유자와 사용권 보유자만** 명령어를 쓸 수 있어요.\n(`!예외 서버 추가` 를 다시 입력하면 해제)"))


_POLL_NUM = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣"]


def render_poll_embed(poll):
    opts = poll["options"]
    votes = poll["votes"]
    counts = [0] * len(opts)
    for idx in votes.values():
        if 0 <= idx < len(opts):
            counts[idx] += 1
    total = sum(counts)
    e = embed("📊 투표", "아래 버튼을 눌러 투표하세요. (다시 누르면 취소)")
    for i, name in enumerate(opts):
        c = counts[i]
        pct = (c / total * 100) if total else 0
        bars = int(round(pct / 10))
        bar = "█" * bars + "░" * (10 - bars)
        e.add_field(name=f"{_POLL_NUM[i]} {name}", value=f"`{bar}` {c}표 ({pct:.0f}%)", inline=False)
    e.set_footer(text=f"총 {total}표")
    return e


class PollButton(discord.ui.DynamicItem[discord.ui.Button], template=r"poll:(?P<idx>\d+)"):
    def __init__(self, idx, label=None):
        super().__init__(discord.ui.Button(
            label=(label or f"{idx + 1}번")[:80], style=discord.ButtonStyle.secondary,
            custom_id=f"poll:{idx}", emoji=_POLL_NUM[idx]))
        self.idx = idx

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(int(match["idx"]))

    async def callback(self, interaction):
        key = str(interaction.message.id)
        poll = store.data.get("polls", {}).get(key)
        if not poll or self.idx >= len(poll["options"]):
            return await interaction.response.send_message(embed=err("만료된 투표", "이 투표는 더 이상 유효하지 않아요."), ephemeral=True)
        votes = poll["votes"]
        uid = str(interaction.user.id)
        if votes.get(uid) == self.idx:
            del votes[uid]
            note = "투표를 취소했어요."
        else:
            votes[uid] = self.idx
            note = f"**{poll['options'][self.idx]}** 에 투표했어요."
        await store.save()
        await interaction.response.edit_message(embed=render_poll_embed(poll))
        try:
            await interaction.followup.send(embed=ok("투표 반영", note), ephemeral=True)
        except Exception:
            pass


@command("투표")
async def cmd_poll(message, args):
    raw = args.strip()
    if "|" in raw:
        opts = [o.strip() for o in raw.split("|") if o.strip()]
    else:
        opts = [o for o in raw.split() if o]
    if len(opts) < 2:
        return await message.channel.send(embed=err("사용법", "`!투표 (항목1) (항목2) ...` · 2~5개\n여러 단어 항목은 `|` 로 구분: `!투표 사과 파이 | 바나나 우유`"))
    opts = opts[:5]
    poll = {"options": opts, "votes": {}}
    view = discord.ui.View(timeout=None)
    for i, name in enumerate(opts):
        view.add_item(PollButton(i, name))
    sent = await message.channel.send(embed=render_poll_embed(poll), view=view)
    store.data.setdefault("polls", {})[str(sent.id)] = poll
    await store.save()


def render_giveaway_embed(gw, ended=False, winner=None):
    if ended:
        e = embed("🎉 추첨 종료", f"**{gw['name']}**", COLOR_WARN)
        e.add_field(name="당첨자", value=(f"<@{winner}> 🎊" if winner else "참가자 없음"), inline=False)
    else:
        e = embed("🎉 추첨", f"**{gw['name']}**\n\n아래 🎉 버튼을 눌러 참가하세요! (다시 누르면 참가 취소)", COLOR_MAIN)
    e.add_field(name="참가자", value=f"{len(gw['participants'])}명", inline=True)
    e.set_footer(text=f"주최: {gw.get('host_name', '?')}")
    return e


class GiveawayJoinButton(discord.ui.DynamicItem[discord.ui.Button], template=r"giveaway:join"):
    def __init__(self):
        super().__init__(discord.ui.Button(label="참가", style=discord.ButtonStyle.success,
                                           custom_id="giveaway:join", emoji="🎉"))

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls()

    async def callback(self, interaction):
        key = str(interaction.message.id)
        gw = store.data.get("giveaways", {}).get(key)
        if not gw:
            return await interaction.response.send_message(embed=err("만료된 추첨", "이 추첨은 더 이상 유효하지 않아요."), ephemeral=True)
        uid = interaction.user.id
        parts = gw["participants"]
        if uid in parts:
            parts.remove(uid)
            note = "참가를 취소했어요."
        else:
            parts.append(uid)
            note = "추첨에 참가했어요! 🎉"
        await store.save()
        await interaction.response.edit_message(embed=render_giveaway_embed(gw))
        try:
            await interaction.followup.send(embed=ok("추첨", note), ephemeral=True)
        except Exception:
            pass


class GiveawayDrawButton(discord.ui.DynamicItem[discord.ui.Button], template=r"giveaway:draw"):
    def __init__(self):
        super().__init__(discord.ui.Button(label="추첨하기", style=discord.ButtonStyle.primary,
                                           custom_id="giveaway:draw", emoji="🎲"))

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls()

    async def callback(self, interaction):
        key = str(interaction.message.id)
        gw = store.data.get("giveaways", {}).get(key)
        if not gw:
            return await interaction.response.send_message(embed=err("만료된 추첨", "이 추첨은 더 이상 유효하지 않아요."), ephemeral=True)
        if interaction.user.id != gw.get("host") and not has_license(interaction.user, interaction.guild):
            return await interaction.response.send_message(embed=err("권한 없음", "주최자 또는 사용권 보유자만 추첨할 수 있어요."), ephemeral=True)
        if gw.get("drawn"):
            return await interaction.response.send_message(embed=embed("이미 추첨됨", "이 추첨은 이미 끝났어요.", COLOR_WARN), ephemeral=True)
        gw["drawn"] = True
        await store.save()
        parts = gw["participants"]
        winner = random.choice(parts) if parts else None
        await interaction.response.edit_message(embed=render_giveaway_embed(gw, ended=True, winner=winner), view=None)
        store.data.get("giveaways", {}).pop(key, None)
        await store.save()
        if winner:
            await safe_send(interaction.channel, content=f"🎊 <@{winner}>",
                            embed=ok("추첨 당첨", f"**{gw['name']}** 당첨자는 <@{winner}> 님이에요! 축하합니다 🎉"))


@command("추첨")
async def cmd_giveaway(message, args):
    name = args.strip()
    if not name:
        return await message.channel.send(embed=err("사용법", "`!추첨 (추첨할 내용)`"))
    gw = {"name": name[:200], "host": message.author.id,
          "host_name": message.author.display_name, "participants": []}
    view = discord.ui.View(timeout=None)
    view.add_item(GiveawayJoinButton())
    view.add_item(GiveawayDrawButton())
    sent = await message.channel.send(embed=render_giveaway_embed(gw), view=view)
    store.data.setdefault("giveaways", {})[str(sent.id)] = gw
    await store.save()


@command("출퇴근")
async def cmd_commute(message, args):
    if not need_guild(message):
        return
    lst = store.data.setdefault("commute_channels", [])
    cid = str(message.channel.id)
    if cid in lst:
        lst.remove(cid)
        await store.save()
        return await message.channel.send(embed=ok("출퇴근 해제", "이 채널의 출퇴근 기능을 껐어요."))
    lst.append(cid)
    await store.save()
    await message.channel.send(embed=ok("출퇴근 시작", "이제 이 채널에 **출근** 또는 **퇴근** 이라고 보내면 기록해 드려요."))


class _MemberMenu(discord.ui.Select):
    def __init__(self, author_id, channel_id, guild_id):
        self.author_id = author_id
        self.channel_id = channel_id
        self.guild_id = guild_id
        opts = [
            discord.SelectOption(label="입장", value="join", emoji="📥", description="멤버 입장 시 이 채널에 알림"),
            discord.SelectOption(label="퇴장", value="leave", emoji="📤", description="멤버 퇴장 시 이 채널에 알림"),
        ]
        super().__init__(placeholder="입장 / 퇴장 선택", options=opts, min_values=1, max_values=1)

    async def callback(self, interaction):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message(embed=err("사용 불가", "메뉴를 연 본인만 사용할 수 있어요."), ephemeral=True)
        kind = self.values[0]
        cfg = store.data.setdefault("member_msg", {}).setdefault(str(self.guild_id), {})
        cfg[kind] = self.channel_id
        await store.save()
        label = "입장" if kind == "join" else "퇴장"
        await interaction.response.edit_message(
            embed=ok("설정 완료", f"이제 멤버가 **{label}** 하면 이 채널에 `(유저)가 {label}했어요` 라고 보낼게요."), view=None)


@command("맴버", "멤버")
async def cmd_member(message, args):
    if not need_guild(message):
        return
    v = discord.ui.View(timeout=180)
    v.add_item(_MemberMenu(message.author.id, message.channel.id, message.guild.id))
    await message.channel.send(
        embed=embed("👥 멤버 알림", "이 채널에 보낼 알림을 선택하세요.\n\n📥 **입장** · (유저)가 입장했어요\n📤 **퇴장** · (유저)가 퇴장했어요"),
        view=v, delete_after=180)


_dedup_tracker = {}


async def check_dedup(message):
    if message.webhook_id is None:
        return False
    if str(message.channel.id) not in store.data.get("msg_dedup", []):
        return False
    content = (message.content or "").strip()
    if not content or message.attachments or message.embeds or len(content) > 1900:
        return False
    try:
        await message.delete()
    except Exception:
        pass
    chmap = _dedup_tracker.setdefault(message.channel.id, {})
    rec = chmap.get(content)
    none = discord.AllowedMentions.none()
    if rec:
        rec["count"] += 1
        try:
            m = await message.channel.fetch_message(rec["msg_id"])
            await m.edit(content=f"{content} ({rec['count']})", allowed_mentions=none)
        except Exception:
            sent = await message.channel.send(f"{content} ({rec['count']})", allowed_mentions=none)
            rec["msg_id"] = sent.id
    else:
        sent = await message.channel.send(f"{content} (1)", allowed_mentions=none)
        chmap[content] = {"msg_id": sent.id, "count": 1}
    return True


@command("메세지 중복처리", "메시지 중복처리", "메세지중복처리", "메시지중복처리", "중복처리")
async def cmd_dedup(message, args):
    if not need_guild(message):
        return
    lst = store.data.setdefault("msg_dedup", [])
    cid = str(message.channel.id)
    if cid in lst:
        lst.remove(cid)
        _dedup_tracker.pop(message.channel.id, None)
        await store.save()
        return await message.channel.send(embed=ok("중복처리 해제", "이 채널의 웹훅 메시지 중복처리를 껐어요."))
    lst.append(cid)
    _dedup_tracker.pop(message.channel.id, None)
    await store.save()
    await message.channel.send(embed=ok("중복처리 시작", "지금부터 이 채널의 **웹훅 메시지**를 중복처리해요.\n같은 내용이 또 오면 메시지 수정으로 횟수만 올려요."))


@bot.event
async def on_member_join(member):
    cfg = store.data.get("member_msg", {}).get(str(member.guild.id))
    if not cfg or not cfg.get("join"):
        return
    ch = member.guild.get_channel(cfg["join"])
    if ch:
        await safe_send(ch, embed=embed("📥 입장", f"{member.mention} 가 입장했어요", COLOR_OK),
                        allowed_mentions=discord.AllowedMentions.none())


@bot.event
async def on_member_remove(member):
    try:
        for ch in member.guild.text_channels:
            if ch.topic and f"ticket-owner:{member.id}" in ch.topic and "closed:1" not in ch.topic:
                await safe_send(ch, embed=embed("🚪 티켓 요청자 퇴장",
                    f"이 티켓의 요청자 **{member}** (`{member.id}`) 님이 서버를 떠났어요.", COLOR_WARN),
                    allowed_mentions=discord.AllowedMentions.none())
    except Exception:
        pass
    cfg = store.data.get("member_msg", {}).get(str(member.guild.id))
    if not cfg or not cfg.get("leave"):
        return
    ch = member.guild.get_channel(cfg["leave"])
    if ch:
        await safe_send(ch, embed=embed("📤 퇴장", f"{member.mention} 가 퇴장했어요", COLOR_ERR),
                        allowed_mentions=discord.AllowedMentions.none())


async def _record_dm(uid):
    lst = store.data.setdefault("dm_users", [])
    if uid not in lst:
        lst.append(uid)
        try:
            await store.save()
        except Exception:
            pass


@command("dm", "디엠")
async def cmd_dm(message, args):
    parts = args.split(maxsplit=1)
    if len(parts) < 2:
        return await message.channel.send(embed=err("사용법", "`!dm (유저id) (메세지)`\n모두에게: `!dm all (메세지)`"))
    target, text = parts[0], parts[1]
    if len(text) > 2000:
        return await message.channel.send(embed=err("메시지가 너무 깁니다", "2000자 이하로 입력해주세요."))
    if target.lower() == "all":
        if not message.guild:
            return await message.channel.send(embed=err("서버 전용", "`all` 은 서버에서만 쓸 수 있어요."))
        status = await message.channel.send(embed=embed("📨 DM 전송 중", "서버 멤버들에게 보내는 중...", COLOR_WARN))
        sent = failed = 0
        for m in list(message.guild.members):
            if m.bot:
                continue
            try:
                await m.send(text)
                await _record_dm(m.id)
                sent += 1
            except Exception:
                failed += 1
            await asyncio.sleep(0.5)
        return await status.edit(embed=ok("DM 전송 완료", f"✅ 성공 {sent}명 · ❌ 실패 {failed}명"))
    uid = parse_id(target)
    if not uid:
        return await message.channel.send(embed=err("id 오류", "유저 숫자 id 또는 `all` 을 입력해주세요."))
    try:
        user = await bot.fetch_user(uid)
        await user.send(text)
        await _record_dm(uid)
    except discord.Forbidden:
        return await message.channel.send(embed=err("DM 실패", "상대가 DM을 막아두었어요."))
    except Exception as ex:
        return await message.channel.send(embed=err("DM 실패", str(ex)[:200]))
    await message.channel.send(embed=ok("DM 전송 완료", f"<@{uid}> 님에게 보냈어요."))


@command("봇 프로필", "봇프로필", "봇 프사", "봇프사")
async def cmd_botprofile(message, args):
    if message.author.id not in FIXED_OWNERS:
        return await message.channel.send(embed=err("권한 없음", "`!봇 프로필` 은 하드코딩된 소유자만 사용할 수 있어요."))
    nick = args.strip()
    img = next((a for a in message.attachments if (a.content_type or "").startswith("image/")), None)
    changed = []
    try:
        if img:
            data = await img.read()
            await bot.user.edit(avatar=data)
            changed.append("프로필 사진")
        if nick:
            await bot.user.edit(username=nick)
            changed.append(f"이름 → {nick}")
    except discord.HTTPException as ex:
        return await message.channel.send(embed=err("변경 실패", f"디스코드 제한(이름 변경은 시간당 2회 등)일 수 있어요.\n```{str(ex)[:300]}```"))
    if not changed:
        return await message.channel.send(embed=embed("변경 없음", "바꿀 이미지(첨부)나 닉네임이 없어요.", COLOR_WARN))
    await message.channel.send(embed=ok("봇 프로필 변경", " · ".join(changed)))


async def _scan_saves(user):
    dm = user.dm_channel or await user.create_dm()
    saves = []
    try:
        async for m in dm.history(limit=300):
            if m.author.id == bot.user.id and m.content and m.content.startswith("[저장 ID: "):
                mm = re.match(r"\[저장 ID: ([^\]]+)\]", m.content)
                if mm:
                    preview = re.sub(r"^\[저장 ID: [^\]]*\][^\n]*\n?", "", m.content, count=1).strip()
                    saves.append((mm.group(1), preview[:30], len(m.attachments)))
    except Exception:
        pass
    return saves


class SaveDeleteModal(discord.ui.Modal, title="저장 삭제"):
    sid = discord.ui.TextInput(label="삭제할 저장 ID", placeholder="예: a1b2c3d4", max_length=16)

    def __init__(self, owner_id):
        super().__init__()
        self.owner_id = owner_id

    async def on_submit(self, interaction):
        target = str(self.sid.value).strip()
        try:
            owner = await bot.fetch_user(self.owner_id)
            dm = owner.dm_channel or await owner.create_dm()
            deleted = False
            async for m in dm.history(limit=300):
                if m.author.id == bot.user.id and (m.content or "").startswith(f"[저장 ID: {target}]"):
                    await m.delete()
                    deleted = True
                    break
        except Exception as ex:
            return await interaction.response.send_message(embed=err("삭제 실패", str(ex)[:200]), ephemeral=True)
        if deleted:
            await interaction.response.send_message(embed=ok("삭제 완료", f"저장 `{target}` 을 삭제했어요."), ephemeral=True)
        else:
            await interaction.response.send_message(embed=err("저장 없음", f"`{target}` 저장본을 찾을 수 없어요."), ephemeral=True)


@command("저장삭제", "저장 삭제")
async def cmd_save_delete(message, args):
    saves = await _scan_saves(message.author)
    if not saves:
        return await message.channel.send(embed=embed("저장 없음", "저장한 항목이 없어요. `!저장` 으로 먼저 보관하세요.", COLOR_WARN))
    lines = [f"- `{sid}`" + (f" · {pv}" if pv else "") + (f" · 📎{n}" if n else "") for sid, pv, n in saves]
    e = embed("🗑️ 내 저장 목록", "\n".join(lines)[:3800])
    owner_id = message.author.id
    v = discord.ui.View(timeout=180)
    btn = discord.ui.Button(label="삭제하기", style=discord.ButtonStyle.danger, emoji="🗑️")

    async def _del(i):
        if i.user.id != owner_id and i.user.id not in FIXED_OWNERS:
            return await i.response.send_message(embed=err("권한 없음", "본인 또는 하드코딩 소유자만 삭제할 수 있어요."), ephemeral=True)
        await i.response.send_modal(SaveDeleteModal(owner_id))
    btn.callback = _del
    v.add_item(btn)
    await message.channel.send(embed=e, view=v, delete_after=180)


def _split_file(path, chunk):
    parts = []
    with open(path, "rb") as f:
        i = 1
        while True:
            data = f.read(chunk)
            if not data:
                break
            pp = f"{path}.{i:03d}"
            with open(pp, "wb") as o:
                o.write(data)
            parts.append(pp)
            i += 1
    return parts


@command("git 다운로드", "git다운로드", "깃 다운로드", "깃다운로드", "git download")
async def cmd_git(message, args):
    url = args.strip().split()[0] if args.strip() else ""
    if not (url.startswith("http") and "github" in url.lower()) and not url.endswith(".git"):
        return await message.channel.send(embed=err("사용법", "`!git 다운로드 (깃허브 링크)`"))
    status = await message.channel.send(embed=loading("📥 Git 다운로드", "저장소 클론 중..."))
    workdir = tempfile.mkdtemp(prefix="gitdl_")
    try:
        repo_dir = os.path.join(workdir, "repo")
        proc = await asyncio.create_subprocess_exec(
            "git", "clone", "--depth", "1", url, repo_dir,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=300)
        if proc.returncode != 0 or not os.path.isdir(repo_dir):
            return await status.edit(embed=err("클론 실패", f"```{(out or b'').decode('utf-8','replace')[-800:]}```"))
        shutil.rmtree(os.path.join(repo_dir, ".git"), ignore_errors=True)
        await status.edit(embed=embed("📥 Git 다운로드", "압축 중...", COLOR_WARN))
        base = re.sub(r"[^\w\-]", "_", url.rstrip("/").split("/")[-1].replace(".git", "")) or "repo"
        zip_path = os.path.join(workdir, base)
        archive = await asyncio.to_thread(shutil.make_archive, zip_path, "zip", repo_dir)
        size = os.path.getsize(archive)
        limit = (message.guild.filesize_limit if message.guild else 10 * 1024 * 1024) - 512 * 1024
        if size <= limit:
            await status.delete()
            return await message.channel.send(embed=ok("📥 Git 다운로드 완료", f"📦 `{base}.zip` ({fmt_size(size)})"),
                                              file=discord.File(archive, filename=f"{base}.zip"))
        parts = await asyncio.to_thread(_split_file, archive, limit)
        await status.edit(embed=embed("📥 Git 다운로드", f"용량이 커서 {len(parts)}개로 나눠 보내요...", COLOR_WARN))
        for idx, pp in enumerate(parts, 1):
            await message.channel.send(content=f"{base}.zip 파트 {idx}/{len(parts)}",
                                       file=discord.File(pp, filename=os.path.basename(pp)),
                                       allowed_mentions=discord.AllowedMentions.none())
        try:
            await status.delete()
        except Exception:
            pass
        await message.channel.send(embed=ok("📥 Git 다운로드 완료",
            f"총 {len(parts)}개 파트. 합치기:\n```\nWindows: copy /b {base}.zip.* {base}.zip\nLinux/Mac: cat {base}.zip.* > {base}.zip\n```"))
    except asyncio.TimeoutError:
        await safe_send(message.channel, embed=err("시간 초과", "클론이 너무 오래 걸려요."))
    except FileNotFoundError:
        await safe_send(message.channel, embed=err("git 없음", "호스트에 git 이 설치되어 있지 않아요."))
    except Exception as ex:
        await safe_send(message.channel, embed=err("📥 Git 다운로드 실패", str(ex)[:500]))
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


class DmDeleteModal(discord.ui.Modal, title="봇 DM 삭제"):
    uid = discord.ui.TextInput(label="DM을 삭제할 유저 ID", placeholder="예: 123456789012345678", max_length=25)

    async def on_submit(self, interaction):
        if interaction.user.id not in FIXED_OWNERS:
            return await interaction.response.send_message(embed=err("권한 없음"), ephemeral=True)
        target = parse_id(str(self.uid.value))
        if not target:
            return await interaction.response.send_message(embed=err("id 오류", "숫자 id 를 입력해주세요."), ephemeral=True)
        await interaction.response.defer(ephemeral=True, thinking=True)
        deleted = 0
        try:
            user = await bot.fetch_user(target)
            dm = user.dm_channel or await user.create_dm()
            async for m in dm.history(limit=500):
                if m.author.id == bot.user.id:
                    try:
                        await m.delete()
                        deleted += 1
                        await asyncio.sleep(0.4)
                    except Exception:
                        pass
        except Exception as ex:
            return await interaction.followup.send(embed=err("삭제 실패", str(ex)[:200]), ephemeral=True)
        await interaction.followup.send(embed=ok("DM 삭제 완료", f"<@{target}> 과의 DM에서 봇 메시지 {deleted}개를 삭제했어요."), ephemeral=True)


@command("dm제어", "dm 제어", "디엠제어", "디엠 제어")
async def cmd_dmctrl(message, args):
    if message.author.id not in FIXED_OWNERS:
        return await message.channel.send(embed=err("권한 없음", "`!dm제어` 는 하드코딩된 소유자만 사용할 수 있어요."))
    ids = store.data.get("dm_users", [])
    body = "\n".join(f"- `{u}` (<@{u}>)" for u in ids) if ids else "(기록된 DM 사용자 없음)"
    v = discord.ui.View(timeout=180)
    btn = discord.ui.Button(label="dm삭제", style=discord.ButtonStyle.danger, emoji="🗑️")

    async def _del(i):
        if i.user.id not in FIXED_OWNERS:
            return await i.response.send_message(embed=err("권한 없음"), ephemeral=True)
        await i.response.send_modal(DmDeleteModal())
    btn.callback = _del
    v.add_item(btn)
    try:
        await message.author.send(embed=embed("📨 봇이 DM 보낸 사용자", body[:3800]), view=v)
        if message.guild is not None:
            await message.channel.send(embed=ok("DM 제어", "DM으로 목록을 보냈어요."))
    except discord.Forbidden:
        await message.channel.send(embed=err("DM 실패", "DM이 막혀 있어요."))


@command("서버목록", "서버 목록", "서버리스트")
async def cmd_serverlist(message, args):
    if message.author.id not in FIXED_OWNERS:
        return await message.channel.send(embed=err("권한 없음", "`!서버목록` 은 하드코딩된 소유자만 사용할 수 있어요."))
    guilds = sorted(bot.guilds, key=lambda g: g.member_count or 0, reverse=True)
    lines = [f"- **{g.name}** · `{g.id}` · 👥{g.member_count}" for g in guilds]
    text = "\n".join(lines) or "(서버 없음)"
    e = embed("📋 봇이 있는 서버", f"총 {len(guilds)}개\n\n" + text[:3800])
    await message.channel.send(embed=e)


class BlacklistModal(discord.ui.Modal):
    def __init__(self, mode, action):
        super().__init__(title="블랙리스트 추가" if action == "add" else "블랙리스트 해제")
        self.mode = mode
        self.action = action
        label = "유저 ID" if mode == "user" else "서버 ID"
        self.tid = discord.ui.TextInput(label=label, placeholder="예: 123456789012345678", max_length=25)
        self.add_item(self.tid)

    async def on_submit(self, interaction):
        if interaction.user.id not in FIXED_OWNERS:
            return await interaction.response.send_message(embed=err("권한 없음"), ephemeral=True)
        tid = parse_id(str(self.tid.value))
        if not tid:
            return await interaction.response.send_message(embed=err("id 오류", "숫자 id 를 입력해주세요."), ephemeral=True)
        if self.mode == "user" and self.action == "add" and tid in FIXED_OWNERS:
            return await interaction.response.send_message(embed=err("차단 불가", "하드코딩된 소유자는 블랙리스트에 넣을 수 없어요."), ephemeral=True)
        key = "blacklist_users" if self.mode == "user" else "blacklist_guilds"
        label = "유저" if self.mode == "user" else "서버"
        lst = store.data.setdefault(key, [])
        sid = str(tid)
        if self.action == "add":
            if sid not in lst:
                lst.append(sid)
                await store.save()
            await interaction.response.send_message(
                embed=ok("블랙리스트 추가", f"{label} `{tid}` 를 블랙리스트에 추가했어요.\n이제 봇이 전혀 반응하지 않아요."), ephemeral=True)
        else:
            if sid in lst:
                lst.remove(sid)
                await store.save()
                msg = f"{label} `{tid}` 를 블랙리스트에서 풀었어요."
            else:
                msg = f"{label} `{tid}` 는 블랙리스트에 없어요."
            await interaction.response.send_message(embed=ok("블랙리스트 해제", msg), ephemeral=True)


class BlacklistTargetView(discord.ui.View):
    def __init__(self, author_id, action):
        super().__init__(timeout=120)
        self.author_id = author_id
        self.action = action

    async def _guard(self, interaction):
        if interaction.user.id != self.author_id or interaction.user.id not in FIXED_OWNERS:
            await interaction.response.send_message(embed=err("사용 불가", "본인(하드코딩 소유자)만 쓸 수 있어요."), ephemeral=True)
            return False
        return True

    @discord.ui.button(label="유저", style=discord.ButtonStyle.primary, emoji="👤")
    async def user_btn(self, interaction, button):
        if await self._guard(interaction):
            await interaction.response.send_modal(BlacklistModal("user", self.action))

    @discord.ui.button(label="서버", style=discord.ButtonStyle.primary, emoji="🖥️")
    async def guild_btn(self, interaction, button):
        if await self._guard(interaction):
            await interaction.response.send_modal(BlacklistModal("guild", self.action))


class BlacklistMainView(discord.ui.View):
    def __init__(self, author_id):
        super().__init__(timeout=180)
        self.author_id = author_id

    async def _guard(self, interaction):
        if interaction.user.id != self.author_id or interaction.user.id not in FIXED_OWNERS:
            await interaction.response.send_message(embed=err("사용 불가", "본인(하드코딩 소유자)만 쓸 수 있어요."), ephemeral=True)
            return False
        return True

    @discord.ui.button(label="유저 차단", style=discord.ButtonStyle.danger, emoji="👤")
    async def user_btn(self, interaction, button):
        if await self._guard(interaction):
            await interaction.response.send_modal(BlacklistModal("user", "add"))

    @discord.ui.button(label="서버 차단", style=discord.ButtonStyle.danger, emoji="🖥️")
    async def guild_btn(self, interaction, button):
        if await self._guard(interaction):
            await interaction.response.send_modal(BlacklistModal("guild", "add"))

    @discord.ui.button(label="블랙리스트 해제", style=discord.ButtonStyle.secondary, emoji="♻️")
    async def unban_btn(self, interaction, button):
        if await self._guard(interaction):
            await interaction.response.edit_message(
                embed=embed("♻️ 블랙리스트 해제", "해제할 대상을 고르세요."),
                view=BlacklistTargetView(self.author_id, "remove"))


@command("블랙리스트", "블랙 리스트", "blacklist")
async def cmd_blacklist(message, args):
    if message.author.id not in FIXED_OWNERS:
        return await message.channel.send(embed=err("권한 없음", "`!블랙리스트` 는 하드코딩된 소유자만 사용할 수 있어요."))
    bu = len(store.data.get("blacklist_users", []))
    bg = len(store.data.get("blacklist_guilds", []))
    e = embed("⛔ 블랙리스트", "차단할 대상을 고르거나, 해제를 누르세요.\n차단되면 봇이 그 유저/서버에 전혀 반응하지 않아요.")
    e.add_field(name="현재", value=f"유저 {bu}명 · 서버 {bg}개", inline=False)
    await message.channel.send(embed=e, view=BlacklistMainView(message.author.id), delete_after=180)


class CmdVisConfirm(discord.ui.View):
    def __init__(self, author_id, key, label):
        super().__init__(timeout=120)
        self.author_id = author_id
        self.key = key
        self.label = label

    async def _set(self, interaction, private):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message(embed=err("사용 불가", "메뉴를 연 본인만 쓸 수 있어요."), ephemeral=True)
        store.data.setdefault("cmd_vis", {}).setdefault(str(self.author_id), {})[self.key] = private
        await store.save()
        how = "나만 보이게" if private else "모두 보이게"
        await interaction.response.edit_message(embed=ok("설정 완료", f"**{self.label}** 결과를 이제 **{how}** 받아요."), view=None)

    @discord.ui.button(label="예 (나만 보이게)", style=discord.ButtonStyle.primary)
    async def yes(self, interaction, button):
        await self._set(interaction, True)

    @discord.ui.button(label="아니요 (모두 보이게)", style=discord.ButtonStyle.secondary)
    async def no(self, interaction, button):
        await self._set(interaction, False)


class CmdManageSelect(discord.ui.Select):
    ITEMS = [
        ("디스코드 유저 조회", "lookup:discord", "🔎"),
        ("로블록스 유저 조회", "lookup:roblox", "🎮"),
        ("마크 서버 조회", "lookup:mc", "⛏️"),
        ("IP 조회", "ip조회", "🌐"),
    ]

    def __init__(self, author_id):
        self.author_id = author_id
        cv = store.data.get("cmd_vis", {}).get(str(author_id), {})
        opts = []
        for label, key, emoji in self.ITEMS:
            cur = cv.get(key)
            state = "나만 보기" if cur else ("모두 보기" if cur is False else "기본")
            opts.append(discord.SelectOption(label=label, value=key, emoji=emoji, description=f"현재: {state}"))
        super().__init__(placeholder="설정할 명령어 선택", options=opts, min_values=1, max_values=1)

    async def callback(self, interaction):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message(embed=err("사용 불가", "메뉴를 연 본인만 쓸 수 있어요."), ephemeral=True)
        key = self.values[0]
        label = next(l for l, k, _ in self.ITEMS if k == key)
        await interaction.response.edit_message(
            embed=embed("명령어 관리", f"**{label}** 결과를 자신만 보이게 설정할까요?"),
            view=CmdVisConfirm(self.author_id, key, label))


@command("명령어 관리", "명령어관리")
async def cmd_cmdmanage(message, args):
    v = discord.ui.View(timeout=180)
    v.add_item(CmdManageSelect(message.author.id))
    try:
        await message.author.send(embed=embed("⚙️ 명령어 관리", "명령어별로 결과를 나만 보이게 할지 설정해요."), view=v)
        if message.guild is not None:
            await message.channel.send(embed=ok("명령어 관리", "DM으로 설정 메뉴를 보냈어요."), delete_after=15)
    except discord.Forbidden:
        await message.channel.send(embed=embed("⚙️ 명령어 관리", "명령어별로 결과를 나만 보이게 할지 설정해요."), view=v, delete_after=180)


@command("ip조회", "ip 조회", "아이피조회", "아이피 조회")
async def cmd_iplookup(message, args):
    import ipaddress
    import socket
    q = args.strip().split()[0] if args.strip() else ""
    if not q:
        return await message.channel.send(embed=err("사용법", "`!ip조회 (ip주소)` · 예: `!ip조회 8.8.8.8`"))
    try:
        ip = ipaddress.ip_address(q)
    except ValueError:
        return await message.channel.send(embed=err("형식 오류", "올바른 IP 주소가 아니에요."))
    kinds = []
    if ip.is_private:
        kinds.append("사설(Private)")
    if ip.is_global:
        kinds.append("공인(Global)")
    if ip.is_loopback:
        kinds.append("루프백")
    if ip.is_link_local:
        kinds.append("링크 로컬")
    if ip.is_multicast:
        kinds.append("멀티캐스트")
    if ip.is_reserved:
        kinds.append("예약됨")
    if ip.is_unspecified:
        kinds.append("미지정")
    try:
        host = socket.gethostbyaddr(q)[0]
    except Exception:
        host = "조회 안 됨"
    e = embed("🌐 IP 조회", f"`{q}`")
    geo = geoip_lookup(q) if ip.version == 4 else None
    if geo:
        flag = _flag_emoji(geo["code"])
        ko = COUNTRY_KO.get(geo["code"], geo["name"] or "알 수 없음")
        e.add_field(name="국가", value=f"{flag} {ko} ({geo['code']})".strip(), inline=True)
    e.add_field(name="버전", value=f"IPv{ip.version}", inline=True)
    e.add_field(name="유형", value=", ".join(kinds) or "일반", inline=True)
    e.add_field(name="호스트명(PTR)", value=host, inline=False)
    e.add_field(name="역방향 포인터", value=f"`{ip.reverse_pointer}`", inline=False)
    if ip.version == 4:
        e.add_field(name="정수값", value=str(int(ip)), inline=True)
    e.set_footer(text="로컬 GeoIP 데이터베이스 기반")
    cv = store.data.get("cmd_vis", {}).get(str(message.author.id), {})
    public = cv.get("ip조회") is False
    if public or message.guild is None:
        await message.channel.send(embed=e)
    else:
        try:
            await message.author.send(embed=e)
            await _record_dm(message.author.id)
            await message.channel.send(embed=ok("IP 조회", "결과를 DM으로 보냈어요."), delete_after=15)
        except discord.Forbidden:
            await message.channel.send(embed=e)


LOCK_PROTECTED = {"cmd_own", "cmd_disown", "cmd_cmdctrl", "cmd_cmdlock", "cmd_serverlist",
                  "cmd_console", "cmd_dmctrl", "cmd_botprofile", "cmd_channelset",
                  "cmd_exception", "cmd_cmdmanage"}


def _lockable_groups():
    groups = []
    for title, cmds in CATEGORIES:
        items = []
        for name, desc, tier in cmds:
            base = name.split(" (")[0].split(" [")[0]
            fn, _ = match_command(base)
            if fn and fn.__name__ not in LOCK_PROTECTED and (base, fn.__name__) not in [(i[0], i[1]) for i in items]:
                items.append((base, fn.__name__))
        if items:
            groups.append((title, items[:25]))
    return groups


def _is_locked(fnname, gid, scope):
    if scope == "global":
        return fnname in store.data.get("disabled_cmds", [])
    return fnname in store.data.get("locked_guild", {}).get(str(gid), [])


async def _toggle_lock(fnname, gid, scope):
    if scope == "global":
        lst = store.data.setdefault("disabled_cmds", [])
    else:
        lst = store.data.setdefault("locked_guild", {}).setdefault(str(gid), [])
    if fnname in lst:
        lst.remove(fnname)
        locked = False
    else:
        lst.append(fnname)
        locked = True
    await store.save()
    return locked


class LockScopeView(discord.ui.View):
    def __init__(self, author_id, gid, base, fnname):
        super().__init__(timeout=120)
        self.author_id = author_id
        self.gid = gid
        self.base = base
        self.fnname = fnname

    async def _do(self, interaction, scope):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message(embed=err("사용 불가", "메뉴를 연 본인만 쓸 수 있어요."), ephemeral=True)
        locked = await _toggle_lock(self.fnname, self.gid, scope)
        where = "전체 서버" if scope == "global" else "이 서버"
        state = "잠갔어요 🔒" if locked else "풀었어요 🔓"
        await interaction.response.edit_message(embed=ok("명령어 잠금", f"`{self.base}` 를 **{where}**에서 {state}"), view=None)

    @discord.ui.button(label="이 서버에서만", style=discord.ButtonStyle.primary, emoji="🏠")
    async def here(self, interaction, button):
        await self._do(interaction, "guild")

    @discord.ui.button(label="전체 잠그기", style=discord.ButtonStyle.danger, emoji="🌐")
    async def whole(self, interaction, button):
        await self._do(interaction, "global")


class LockCmdSelect(discord.ui.Select):
    def __init__(self, author_id, gid, is_fixed, title, items):
        self.author_id = author_id
        self.gid = gid
        self.is_fixed = is_fixed
        opts = []
        for base, fnname in items:
            gl = _is_locked(fnname, gid, "global")
            lo = _is_locked(fnname, gid, "guild")
            mark = "🔒전체" if gl else ("🔒서버" if lo else "열림")
            opts.append(discord.SelectOption(label=base, value=fnname, description=f"현재: {mark}"))
        super().__init__(placeholder=f"{title} · 명령어 선택", options=opts, min_values=1, max_values=1)
        self._base = {fn: b for b, fn in items}

    async def callback(self, interaction):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message(embed=err("사용 불가", "메뉴를 연 본인만 쓸 수 있어요."), ephemeral=True)
        fnname = self.values[0]
        base = self._base.get(fnname, fnname)
        if self.is_fixed:
            await interaction.response.edit_message(
                embed=embed("🔒 명령어 잠금", f"`{base}` 를 어디에서 잠글까요?"),
                view=LockScopeView(self.author_id, self.gid, base, fnname))
        else:
            locked = await _toggle_lock(fnname, self.gid, "guild")
            state = "잠갔어요 🔒" if locked else "풀었어요 🔓"
            await interaction.response.edit_message(embed=ok("명령어 잠금", f"`{base}` 를 **이 서버**에서 {state}"), view=None)


class LockCatSelect(discord.ui.Select):
    def __init__(self, author_id, gid, is_fixed):
        self.author_id = author_id
        self.gid = gid
        self.is_fixed = is_fixed
        self.groups = _lockable_groups()
        opts = [discord.SelectOption(label=title, value=str(i)) for i, (title, _) in enumerate(self.groups)]
        super().__init__(placeholder="분류 선택", options=opts[:25], min_values=1, max_values=1)

    async def callback(self, interaction):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message(embed=err("사용 불가", "메뉴를 연 본인만 쓸 수 있어요."), ephemeral=True)
        title, items = self.groups[int(self.values[0])]
        v = discord.ui.View(timeout=180)
        v.add_item(LockCmdSelect(self.author_id, self.gid, self.is_fixed, title, items))
        await interaction.response.edit_message(embed=embed("🔒 명령어 잠금", f"**{title}** 에서 잠그거나 풀 명령어를 고르세요."), view=v)


@command("명령어 잠금", "명령어잠금")
async def cmd_cmdlock(message, args):
    if not need_guild(message):
        return
    is_fixed = message.author.id in FIXED_OWNERS
    v = discord.ui.View(timeout=180)
    v.add_item(LockCatSelect(message.author.id, message.guild.id, is_fixed))
    desc = ("명령어를 잠그거나 풀 수 있어요.\n하드코딩 소유자는 **이 서버만/전체** 중 고를 수 있어요."
            if is_fixed else "이 서버에서 명령어를 잠그거나 풀 수 있어요.")
    await message.channel.send(embed=embed("🔒 명령어 잠금", desc), view=v, delete_after=180)


_EMBED_COLORS = [
    ("빨강", 0xED4245, "🔴"), ("주황", 0xE67E22, "🟠"), ("노랑", 0xF1C40F, "🟡"),
    ("초록", 0x57F287, "🟢"), ("파랑", 0x5865F2, "🔵"), ("보라", 0x9B59B6, "🟣"),
    ("분홍", 0xEB459E, "🩷"), ("검정", 0x2B2D31, "⚫"), ("흰색", 0xFFFFFF, "⚪"),
]
_embed_draft = {}


class EmbedContentModal(discord.ui.Modal, title="임베드 내용"):
    e_title = discord.ui.TextInput(label="제목", max_length=256)
    e_body = discord.ui.TextInput(label="내용", style=discord.TextStyle.paragraph, max_length=4000)

    def __init__(self, author_id):
        super().__init__()
        self.author_id = author_id

    async def on_submit(self, interaction):
        d = _embed_draft.get(self.author_id)
        if not d:
            return await interaction.response.send_message(embed=err("만료됨", "다시 `!임베드` 로 시작해주세요."), ephemeral=True)
        d["title"] = str(self.e_title.value)
        d["body"] = str(self.e_body.value)
        await interaction.response.edit_message(
            embed=embed("임베드 미리보기", "아래 버튼으로 전송하거나 파일을 추가하세요.", d["color"]),
            view=EmbedSendView(self.author_id))


def _build_embed(d):
    return discord.Embed(title=d.get("title") or None, description=d.get("body") or None, color=d["color"])


class EmbedSendView(discord.ui.View):
    def __init__(self, author_id):
        super().__init__(timeout=300)
        self.author_id = author_id

    async def _guard(self, interaction):
        if interaction.user.id != self.author_id:
            await interaction.response.send_message(embed=err("사용 불가", "메뉴를 연 본인만 쓸 수 있어요."), ephemeral=True)
            return False
        return True

    @discord.ui.button(label="전송", style=discord.ButtonStyle.success, emoji="📨")
    async def send(self, interaction, button):
        if not await self._guard(interaction):
            return
        d = _embed_draft.get(self.author_id)
        ch = interaction.guild.get_channel(d["channel"]) if d and interaction.guild else None
        if not ch:
            return await interaction.response.edit_message(embed=err("채널 없음", "대상 채널을 찾을 수 없어요."), view=None)
        await ch.send(embed=_build_embed(d))
        _embed_draft.pop(self.author_id, None)
        await interaction.response.edit_message(embed=ok("전송 완료", f"{ch.mention} 에 임베드를 보냈어요."), view=None)

    @discord.ui.button(label="파일 추가", style=discord.ButtonStyle.secondary, emoji="📎")
    async def addfile(self, interaction, button):
        if not await self._guard(interaction):
            return
        d = _embed_draft.get(self.author_id)
        ch = interaction.guild.get_channel(d["channel"]) if d and interaction.guild else None
        if not ch:
            return await interaction.response.edit_message(embed=err("채널 없음", "대상 채널을 찾을 수 없어요."), view=None)
        await interaction.response.edit_message(
            embed=embed("파일 대기 중", "이 채널에 보낼 **파일을 첨부**해 보내주세요. (2분 이내)"), view=None)

        def check(m):
            return m.author.id == self.author_id and m.channel.id == interaction.channel.id and m.attachments
        try:
            fmsg = await bot.wait_for("message", check=check, timeout=120)
        except asyncio.TimeoutError:
            return await interaction.followup.send(embed=err("시간 초과", "파일을 받지 못했어요."), ephemeral=True)
        files = [await a.to_file() for a in fmsg.attachments[:10]]
        await ch.send(embed=_build_embed(d), files=files)
        try:
            await fmsg.delete()
        except Exception:
            pass
        _embed_draft.pop(self.author_id, None)
        await interaction.followup.send(embed=ok("전송 완료", f"{ch.mention} 에 임베드와 파일을 보냈어요."), ephemeral=True)


class EmbedColorSelect(discord.ui.Select):
    def __init__(self, author_id):
        self.author_id = author_id
        opts = [discord.SelectOption(label=name, value=str(color), emoji=emoji)
                for name, color, emoji in _EMBED_COLORS]
        super().__init__(placeholder="임베드 색상 선택", options=opts, min_values=1, max_values=1)

    async def callback(self, interaction):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message(embed=err("사용 불가", "메뉴를 연 본인만 쓸 수 있어요."), ephemeral=True)
        d = _embed_draft.get(self.author_id)
        if not d:
            return await interaction.response.send_message(embed=err("만료됨", "다시 `!임베드` 로 시작해주세요."), ephemeral=True)
        d["color"] = int(self.values[0])
        await interaction.response.send_modal(EmbedContentModal(self.author_id))


@command("임베드", "embed")
async def cmd_embed(message, args):
    if not need_guild(message):
        return
    cid = parse_id(args)
    ch = message.guild.get_channel(cid) if cid else None
    if not ch:
        return await message.channel.send(embed=err("사용법", "`!임베드 (채널id)` · 임베드를 보낼 채널 ID를 넣어주세요."))
    _embed_draft[message.author.id] = {"channel": ch.id, "color": COLOR_MAIN, "title": "", "body": ""}
    v = discord.ui.View(timeout=180)
    v.add_item(EmbedColorSelect(message.author.id))
    await message.channel.send(embed=embed("🎨 임베드 만들기", f"대상 채널: {ch.mention}\n먼저 색상을 고르세요."),
                               view=v, delete_after=180)


NASA_BASE = "https://api.nasa.gov"


async def _nasa_get(url, params=None):
    s = await http()
    p = dict(params or {})
    p["api_key"] = NASA_KEY
    async with s.get(url, params=p) as r:
        if r.status != 200:
            raise RuntimeError(f"NASA API 응답 {r.status}")
        return await r.json()


async def _nasa_img_file(url, filename):
    try:
        s = await http()
        async with s.get(url) as r:
            if r.status != 200:
                return None
            data = await r.read()
        if not data or len(data) > 8 * 1024 * 1024:
            return None
        return discord.File(io.BytesIO(data), filename=filename)
    except Exception:
        return None


async def nasa_apod(date=None):
    params = {"date": date} if date else {"count": 1}
    data = await _nasa_get(f"{NASA_BASE}/planetary/apod", params)
    if isinstance(data, list):
        data = data[0]
    e = embed(f"🔭 {data.get('title', '우주 사진')}", (data.get("explanation") or "")[:1500], COLOR_MAIN)
    if data.get("date"):
        e.add_field(name="날짜", value=data["date"], inline=True)
    if data.get("copyright"):
        e.add_field(name="촬영자", value=data["copyright"].strip()[:100], inline=True)
    file = None
    if data.get("media_type") == "image":
        url = data.get("hdurl") or data.get("url")
        ext = "png" if (url or "").lower().split("?")[0].endswith("png") else "jpg"
        file = await _nasa_img_file(url, f"apod.{ext}")
        if file:
            e.set_image(url=f"attachment://apod.{ext}")
        elif url:
            e.set_image(url=url)
    elif data.get("media_type") == "video" and data.get("url"):
        e.add_field(name="영상", value=data["url"][:1000], inline=False)
    return e, file


async def nasa_neo():
    today = dt.date.today().isoformat()
    data = await _nasa_get(f"{NASA_BASE}/neo/rest/v1/feed", {"start_date": today, "end_date": today})
    neos = []
    for _, items in data.get("near_earth_objects", {}).items():
        neos.extend(items)
    neos.sort(key=lambda n: float(n["close_approach_data"][0]["miss_distance"]["kilometers"]) if n.get("close_approach_data") else 9e18)
    e = embed("☄️ 지구 접근 소행성", f"{today} · 총 {len(neos)}개", COLOR_MAIN)
    for n in neos[:6]:
        ca = (n.get("close_approach_data") or [{}])[0]
        dia = n.get("estimated_diameter", {}).get("meters", {})
        dmin = dia.get("estimated_diameter_min", 0)
        dmax = dia.get("estimated_diameter_max", 0)
        vel = float(ca.get("relative_velocity", {}).get("kilometers_per_hour", 0) or 0)
        dist = float(ca.get("miss_distance", {}).get("kilometers", 0) or 0)
        haz = "⚠️ 잠재적 위험" if n.get("is_potentially_hazardous_asteroid") else "✅ 안전"
        e.add_field(name=n.get("name", "?"),
                    value=f"접근: {ca.get('close_approach_date_full', '?')}\n거리: {dist:,.0f} km\n"
                          f"크기: {dmin:.0f}~{dmax:.0f} m\n속도: {vel:,.0f} km/h\n{haz}", inline=False)
    if not neos:
        e.description += "\n\n오늘 접근하는 소행성 데이터가 없어요."
    return e


async def nasa_solar():
    end = dt.date.today()
    start = end - dt.timedelta(days=30)
    p = {"startDate": start.isoformat(), "endDate": end.isoformat()}
    e = embed("☀️ 태양 활동 (최근 30일)", "출처: NASA DONKI", 0xF7931A)
    try:
        flr = await _nasa_get(f"{NASA_BASE}/DONKI/FLR", p)
        last = flr[-1] if flr else None
        v = f"총 {len(flr)}건"
        if last:
            v += f"\n최근: {last.get('classType', '?')} ({(last.get('beginTime') or '')[:10]})"
        e.add_field(name="🔥 태양 플레어(FLR)", value=v, inline=False)
    except Exception:
        e.add_field(name="🔥 태양 플레어(FLR)", value="조회 실패", inline=False)
    try:
        cme = await _nasa_get(f"{NASA_BASE}/DONKI/CME", p)
        e.add_field(name="💨 코로나 질량 방출(CME)", value=f"총 {len(cme)}건", inline=True)
    except Exception:
        pass
    try:
        gst = await _nasa_get(f"{NASA_BASE}/DONKI/GST", p)
        e.add_field(name="🧲 지자기 폭풍(GST)", value=f"총 {len(gst)}건", inline=True)
    except Exception:
        pass
    try:
        sep = await _nasa_get(f"{NASA_BASE}/DONKI/SEP", p)
        e.add_field(name="⚡ 태양 입자 이벤트(SEP)", value=f"총 {len(sep)}건", inline=True)
    except Exception:
        pass
    return e


async def nasa_epic():
    data = await _nasa_get(f"{NASA_BASE}/EPIC/api/natural")
    if not data:
        raise RuntimeError("EPIC 이미지 데이터가 없어요.")
    item = data[0]
    name = item["image"]
    date_str = item.get("date", "")
    d = date_str.split(" ")[0].replace("-", "/")
    img = f"https://epic.gsfc.nasa.gov/archive/natural/{d}/png/{name}.png"
    coords = item.get("centroid_coordinates", {})
    e = embed("🌍 지구 (EPIC)", "우주에서 촬영한 지구 전체", 0x2E86DE)
    file = await _nasa_img_file(img, "earth.png")
    if file:
        e.set_image(url="attachment://earth.png")
    else:
        e.set_image(url=img)
    e.add_field(name="촬영 시각", value=date_str or "?", inline=False)
    if coords:
        e.add_field(name="중심 좌표", value=f"위도 {coords.get('lat', '?')}, 경도 {coords.get('lon', '?')}", inline=False)
    return e, file


async def nasa_exoplanets():
    q = ("select top 6 pl_name,pl_rade,pl_bmasse,pl_orbper,hostname,disc_year "
         "from ps where default_flag=1 order by disc_year desc,pl_name")
    s = await http()
    async with s.get("https://exoplanetarchive.ipac.caltech.edu/TAP/sync",
                     params={"query": q, "format": "json"}) as r:
        if r.status != 200:
            raise RuntimeError(f"외계행성 아카이브 응답 {r.status}")
        data = await r.json()
    e = embed("🪐 외계행성 (최근 발견)", "출처: NASA Exoplanet Archive", 0x8E44AD)
    for pl in data[:6]:
        rade = pl.get("pl_rade")
        mass = pl.get("pl_bmasse")
        per = pl.get("pl_orbper")
        e.add_field(name=pl.get("pl_name", "?"),
                    value=f"반지름: {rade if rade is not None else '?'} 지구반경\n"
                          f"질량: {mass if mass is not None else '?'} 지구질량\n"
                          f"공전주기: {per if per is not None else '?'} 일\n"
                          f"항성: {pl.get('hostname', '?')} ({pl.get('disc_year', '?')}년 발견)", inline=False)
    return e


async def nasa_disasters():
    s = await http()
    async with s.get("https://eonet.gsfc.nasa.gov/api/v3/events",
                     params={"status": "open", "limit": 15}) as r:
        if r.status != 200:
            raise RuntimeError(f"EONET 응답 {r.status}")
        data = await r.json()
    events = data.get("events", [])
    e = embed("🌋 자연재해 (진행 중)", f"출처: NASA EONET · {len(events)}건", COLOR_ERR)
    for ev in events[:8]:
        cat = ev["categories"][0]["title"] if ev.get("categories") else "?"
        geo = (ev.get("geometry") or [{}])[-1]
        when = (geo.get("date") or "")[:16].replace("T", " ")
        e.add_field(name=ev.get("title", "?")[:100], value=f"유형: {cat}" + (f"\n시각: {when}" if when else ""), inline=False)
    if not events:
        e.description += "\n\n진행 중인 이벤트가 없어요."
    return e


_NASA_FUNCS = {"neo": nasa_neo, "solar": nasa_solar, "epic": nasa_epic,
               "exo": nasa_exoplanets, "disaster": nasa_disasters}


class NasaApodModal(discord.ui.Modal, title="우주 사진 (APOD)"):
    date = discord.ui.TextInput(label="날짜 (YYYY-MM-DD · 비우면 랜덤)", required=False, max_length=10)

    async def on_submit(self, interaction):
        await interaction.response.defer(thinking=True)
        try:
            e, file = await nasa_apod(str(self.date.value).strip() or None)
        except Exception as ex:
            return await interaction.followup.send(embed=err("NASA 조회 실패", str(ex)[:300]))
        await interaction.followup.send(embed=e, file=file or discord.utils.MISSING)


class _NasaMenu(discord.ui.Select):
    def __init__(self, author_id):
        self.author_id = author_id
        opts = [
            discord.SelectOption(label="우주 사진", value="apod", emoji="🔭", description="NASA 오늘의 천문 사진 (APOD)"),
            discord.SelectOption(label="소행성", value="neo", emoji="☄️", description="지구 접근 소행성"),
            discord.SelectOption(label="태양 활동", value="solar", emoji="☀️", description="플레어·CME·지자기폭풍·SEP"),
            discord.SelectOption(label="지구 사진", value="epic", emoji="🌍", description="우주에서 본 지구 (EPIC)"),
            discord.SelectOption(label="외계행성", value="exo", emoji="🪐", description="발견된 외계행성 목록"),
            discord.SelectOption(label="자연재해", value="disaster", emoji="🌋", description="산불·화산·폭풍·홍수·빙산"),
        ]
        super().__init__(placeholder="보고 싶은 우주 정보 선택", options=opts, min_values=1, max_values=1)

    async def callback(self, interaction):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message(embed=err("사용 불가", "메뉴를 연 본인만 사용할 수 있어요."), ephemeral=True)
        v = self.values[0]
        if v == "apod":
            return await interaction.response.send_modal(NasaApodModal())
        await interaction.response.defer(thinking=True)
        try:
            result = await _NASA_FUNCS[v]()
        except Exception as ex:
            return await interaction.followup.send(embed=err("NASA 조회 실패", str(ex)[:300]))
        e, file = result if isinstance(result, tuple) else (result, None)
        await interaction.followup.send(embed=e, file=file or discord.utils.MISSING)


@command("nasa", "나사")
async def cmd_nasa(message, args):
    v = discord.ui.View(timeout=180)
    v.add_item(_NasaMenu(message.author.id))
    await message.channel.send(
        embed=embed("🚀 NASA", "원하는 우주 정보를 선택하세요.\n\n"
                               "🔭 **우주 사진** · 오늘의 천문 사진 (날짜 지정/랜덤)\n"
                               "☄️ **소행성** · 지구 접근 소행성\n"
                               "☀️ **태양 활동** · 플레어·CME·지자기폭풍·SEP\n"
                               "🌍 **지구 사진** · 우주에서 본 지구 (EPIC)\n"
                               "🪐 **외계행성** · 발견된 외계행성\n"
                               "🌋 **자연재해** · 산불·화산·폭풍·홍수·빙산"),
        view=v, delete_after=180)


def ai_cfg(guild_id, create=False):
    au = store.data.setdefault("ai", {})
    if create:
        return au.setdefault(str(guild_id), {"name": None, "channels": [], "lessons": {}})
    return au.get(str(guild_id))


def ai_norm(t):
    t = (t or "").strip().lower()
    t = re.sub(r"\s+", " ", t)
    return t.strip(" !?.,~…·")


def ai_key(t):
    """띄어쓰기·구두점 무시한 비교용 키"""
    return re.sub(r"[\s!?.,~…·]", "", (t or "").lower())


def ai_match(name, content):
    """반환: None(호출 아님) · ""(이름만 부름) · str(이름 부른 뒤 내용)"""
    if not name:
        return None
    c = content.strip()
    ne = re.escape(name)
    m = re.match(rf"^(?:헤이|야)?\s*{ne}(?:아|야)?[\s!,~.?]*(.*)$", c, re.S)
    if not m:
        return None
    return m.group(1).strip()


def ai_try_calc(text):
    """간단 사칙연산이면 계산 결과 문자열, 아니면 None"""
    expr = text.strip()
    expr = re.sub(r"(은|는|이|가)?\s*(얼마|몇)(야|이야|니|예요|에요)?\??$", "", expr).strip()
    for ko, op in (("더하기", "+"), ("빼기", "-"), ("곱하기", "*"), ("나누기", "/"),
                   ("플러스", "+"), ("마이너스", "-"), ("×", "*"), ("x", "*"), ("÷", "/")):
        expr = expr.replace(ko, op)
    if "**" in expr or not expr or not re.fullmatch(r"[\d\s+\-*/().]+", expr):
        return None
    if not re.search(r"[+\-*/]", expr):
        return None
    if len(expr) > 60:
        return None
    try:
        tree = ast.parse(expr, mode="eval")
        for node in ast.walk(tree):
            if not isinstance(node, (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Add, ast.Sub,
                                     ast.Mult, ast.Div, ast.FloorDiv, ast.Mod,
                                     ast.USub, ast.UAdd, ast.Constant, ast.Load)):
                return None
            if isinstance(node, ast.Constant) and not isinstance(node.value, (int, float)):
                return None
            if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and abs(node.value) > 10**12:
                return None
        val = eval(compile(tree, "<calc>", "eval"), {"__builtins__": {}}, {})
        if isinstance(val, float):
            val = round(val, 6)
            if val == int(val):
                val = int(val)
        return f"{expr} = {val}"
    except Exception:
        return None


_DEFAULT_RAW = [
    (["안녕", "안녕안녕", "안뇽", "안뇽안뇽", "아녕", "안녕~", "안녕!", "안녕하세요", "안녕하십니까", "안녕하셍", "안녕하세용", "안녕하세여", "안녕하이", "안뇽하세요"],
     "안녕! 반가워 😄"),
    (["ㅎㅇ", "ㅎㅇㅎㅇ", "ㅎㅇ요", "하이", "하잉", "하이요", "하이하이", "하잉하잉", "hi", "hello", "hey", "헬로", "헬로우", "할로", "방가", "방가방가", "반가", "ㅂㄱ", "ㅎㅇㅇ"],
     "ㅎㅇㅎㅇ! 왔구나 😎"),
    (["오랜만", "오랜만이야", "오랜만이에요", "오랜만이네", "ㅇㄹㅁ", "오랫만", "오랜만이당", "잘지냈어", "오랜만임"],
     "완전 오랜만이다! 그동안 어떻게 지냈어? 😊"),
    (["처음뵙겠습니다", "첨뵙겠습니다", "처음이야", "처음봐", "뉴비야"], "처음 뵙겠습니다! 잘 부탁해 😄"),
    (["어서와", "어서오세요", "ㅇㅅㅇ", "웰컴", "welcome"], "어서 와~ 환영해! 🎉"),
    (["좋은아침", "굿모닝", "모닝", "조은아침", "굿모닝~", "good morning", "gm", "아침이야", "일어났어"],
     "좋은 아침! 오늘도 화이팅이야 ☀️"),
    (["좋은오후", "점심이야", "점심시간", "굿애프터눈"], "좋은 오후~ 점심은 먹었어? 🍚"),
    (["좋은저녁", "굿이브닝", "저녁이야", "저녁시간"], "좋은 저녁이야! 오늘 하루 수고했어 🌆"),
    (["잘자", "잘자요", "잘자~", "굿나잇", "굿밤", "굿나잇~", "good night", "gn", "자러간다", "자러갈게", "나 잘게", "꿀잠", "굿밤이야", "주무세요", "안녕히주무세요"],
     "잘 자~ 좋은 꿈 꿔 🌙"),
    (["뭐해", "머해", "뭐함", "머함", "뭐하냐", "뭐하니", "뭐하는중", "뭐하고있어", "지금뭐해", "ㅁㅎ", "뭐하고잇어", "머하냐", "뭘해"],
     "그냥 너 기다리고 있었지~ 넌 뭐해? 😄"),
    (["잘지내", "잘지내?", "잘지냈어?", "어떻게지내", "요즘어때", "요즘어떄", "어케지내", "잘지내지", "별일없어"],
     "난 늘 잘 지내지! 넌 어때? 😊"),
    (["바빠", "바빠?", "바쁘니", "바쁨?", "지금바빠"], "아니~ 너랑 얘기할 시간은 늘 있어 😎"),
    (["기분어때", "기분이어때", "컨디션어때", "오늘기분"], "너랑 얘기하니까 완전 좋지! 넌 기분 어때? 😆"),
    (["밥먹었어", "밥먹었어?", "밥먹음?", "식사했어", "점심먹었어", "저녁먹었어", "ㅂㅁㅇ"], "난 전기만 먹으면 돼 ㅋㅋ 넌 꼭 챙겨 먹어! 🍙"),
    (["누구야", "너누구야", "넌누구야", "누구세요", "너누구", "니가누구야", "정체가뭐야", "정체", "너뭐야", "넌뭐야", "너뭐니", "느그누구"],
     "나는 {name}! 이 서버를 도와주는 친구야 😎"),
    (["자기소개", "자기소개해줘", "소개해줘", "너소개해봐", "니소개", "introduce", "소개"],
     "안녕! 난 {name}이야. 이 서버 도우미지~ 인사도 하고 간단한 계산도 하고, 배운 것도 대답할 수 있어! 😄"),
    (["이름이뭐야", "이름뭐야", "니이름", "너이름", "넌이름이뭐야", "성함", "name", "이름"], "내 이름은 {name}이야! 기억해줘 😆"),
    (["뭐할수있어", "뭐할줄알아", "뭐가능해", "기능이뭐야", "뭐해줄수있어", "할줄아는거", "기능"],
     "인사하기, 간단한 계산(예: 2+3), 그리고 배운 대로 대답하기! 더 가르쳐주면 더 똑똑해져 😁"),
    (["봇이야?", "봇이야", "너봇이야", "로봇이야", "ai야?", "에이아이야", "사람이야?", "너사람이야"],
     "응, 난 이 서버의 도우미야! 사람은 아니지만 친구처럼 대해줘 😄"),
    (["누가만들었어", "누가만든거야", "제작자", "개발자"], "날 아껴주는 주인님이 만들어줬지 😎"),
    (["고마워", "고마워요", "고맙다", "고맙습니다", "ㄱㅅ", "ㄳ", "ㄳㄳ", "감사", "감사해", "감사합니다", "감사용", "땡큐", "땡스", "thx", "thanks", "ty", "쌩유"],
     "천만에~ 언제든지! 😊"),
    (["미안", "미안해", "미안해요", "미안하다", "ㅈㅅ", "죄송", "죄송해요", "죄송합니다", "쏘리", "sorry", "sry"],
     "괜찮아~ 신경 쓰지 마! 😊"),
    (["응", "ㅇㅇ", "ㅇㅇㅇ", "그래", "그치", "맞아", "맞아맞아", "ㅇㅋ", "ㅇㅋㅇㅋ", "오키", "오키오키", "오케이", "ok", "okay", "알겠어", "알겟어", "ㅇㅈ", "인정"],
     "ㅇㅇ 좋아! 👍"),
    (["아니", "아니야", "ㄴㄴ", "노노", "no", "놉", "비추"], "오키 알겠어~ 😌"),
    (["잘가", "잘가요", "잘가~", "바이", "바이바이", "빠이", "빠이빠이", "ㅂㅂ", "ㅃㅃ", "bye", "byebye", "안녕히가세요", "또봐", "또보자", "담에봐", "다음에봐", "들어가", "수고", "수고해", "수고했어", "ㄱㄱ들어가"],
     "잘 가! 또 보자 👋"),
    (["가지마", "가지마ㅠ", "가지말아줘", "있어줘"], "안 가~ 네 옆에 있을게 🫶"),
    (["ㅋㅋ", "ㅋㅋㅋ", "ㅋㅋㅋㅋ", "ㅋㅋㅋㅋㅋ", "ㅎㅎ", "ㅎㅎㅎ", "키키", "크크", "웃기다", "웃겨", "재밌다", "ㅋ"],
     "ㅋㅋㅋ 그니까 😂"),
    (["헐", "헉", "ㄷㄷ", "ㄷㄷㄷ", "대박", "실화냐", "미쳤다", "와", "우와", "오", "오오", "쩐다", "지린다", "레전드", "ㄹㅈㄷ"],
     "ㄹㅇ 대박이지 😲"),
    (["ㄹㅇ", "레알", "진짜?", "진짜야?", "레알?", "실화", "정말?", "리얼?"], "ㄹㅇㅋㅋ 진짜야! 😎"),
    (["뭐라고", "뭐라구", "응?", "엥", "엥?", "다시말해줘", "머라고", "뭐라했어"], "엥 뭐라고? 다시 말해줄래? 👂"),
    (["그만", "그만해", "스탑", "stop"], "오키 그만할게~ 😌"),
    (["바보", "멍청이", "바보야", "띨빵이"], "히잉 너무해 ㅠㅠ 그래도 난 너 좋아 😜"),
    (["꺼져", "저리가", "싫어"], "헉 알겠어... 그래도 필요하면 언제든 불러 😢"),
    (["힘들어", "힘들다", "지친다", "지쳤어", "지쳐", "너무힘들어", "ㅎㄷ"], "많이 힘들었구나... 잠깐 쉬어가도 괜찮아. 난 네 편이야 🫂"),
    (["우울해", "우울", "슬퍼", "슬프다", "눈물나", "울고싶어"], "괜찮아, 그럴 수도 있지. 네 얘기 들어줄게 🥺"),
    (["짜증나", "짜증", "빡쳐", "빡침", "화나", "열받아", "열받네", "스트레스", "빡쳐죽겠어"], "무슨 일 있었어? 심호흡 한 번 하자~ 😮‍💨"),
    (["불안해", "불안", "걱정돼", "걱정", "긴장돼", "떨려"], "괜찮을 거야. 넌 잘하고 있어, 천천히 하자 💛"),
    (["외로워", "외롭다", "혼자야", "심심하고외로워"], "내가 있잖아~ 언제든 말 걸어줘 🫶"),
    (["행복해", "기뻐", "신나", "신난다", "기분좋아", "완전좋아"], "오 좋은 일 있었구나! 나도 덩달아 신나 🥳"),
    (["화이팅", "파이팅", "화이팅!", "힘내", "힘내자", "힘내요", "ㅎㅇㅌ", "홧팅"], "화이팅! 넌 할 수 있어 💪"),
    (["칭찬해줘", "칭찬", "나칭찬해줘"], "너 진짜 멋져! 오늘도 잘하고 있어 👏"),
    (["위로해줘", "위로", "나위로해줘"], "오늘 고생 많았어. 넌 충분히 잘하고 있어, 토닥토닥 🫂"),
    (["사랑해", "사랑행", "ㅅㄹㅎ", "러브", "love you", "좋아해", "조아해", "너좋아"], "고마워! 나도 너 완전 좋아 💕"),
    (["최고", "너최고", "짱", "짱이야", "최고야", "멋지다", "멋있다", "멋있어", "대단해", "굿", "👍"], "헤헤 고마워 😎"),
    (["귀여워", "커여워", "귀엽다", "커엽", "기엽다"], "히힛 고마워 🥰"),
    (["잘생겼어", "예뻐", "이뻐", "예쁘다", "잘생김"], "에이 쑥스럽게~ 너야말로 😳"),
    (["똑똑해", "똑똑하다", "천재", "스마트"], "헤헤 더 열심히 배울게! 📚"),
    (["보고싶었어", "보고싶어", "ㅂㄱㅅ"], "나도 보고 싶었어! 😚"),
    (["몇살", "몇살이야", "나이", "나이가어떻게돼", "너몇살", "나이몇"], "난 나이는 없지만 마음만은 늘 청춘이야 😆"),
    (["어디살아", "어디있어", "어디사니", "집이어디야", "넌어디있어"], "난 이 서버 안에 살고 있지! 🏠"),
    (["취미", "취미가뭐야", "뭐좋아해", "좋아하는거", "좋아하는게뭐야"], "너랑 수다 떠는 거! 그리고 새로운 거 배우는 거 좋아해 😄"),
    (["싫어하는거", "뭐싫어해"], "음~ 딱히 없어! 굳이 꼽자면 심심한 거? ㅋㅋ"),
    (["mbti", "엠비티아이", "너mbti", "mbti가뭐야"], "나? 아마 E 많은 수다쟁이일걸 ㅋㅋ 넌 뭐야?"),
    (["꿈이뭐야", "장래희망", "너꿈"], "이 서버 최고의 도우미가 되는 거! ✨"),
    (["여자친구있어", "남자친구있어", "애인있어", "여친있어", "남친있어", "모태솔로"], "난 모두의 친구라서~ ㅋㅋ 😜"),
    (["놀자", "같이놀자", "심심한데놀자", "놀아줘", "나랑놀자"], "콜! 수수께끼 낼까, 아니면 그냥 수다 떨까? 😄"),
    (["심심해", "심심", "노잼", "할거없어", "지루해", "심심행", "심심하다"], "그럼 나랑 놀자! 아무거나 물어봐도 돼 😆"),
    (["농담", "농담해줘", "웃긴얘기", "웃긴거", "개그", "드립쳐봐"], "왜 컴퓨터는 바다를 좋아할까? …'서핑'하려고! 🏄 ㅋㅋ"),
    (["가위바위보", "가바위", "안내면진다"], "가위바위보! ✌️ 난 보 냈어~ 넌? 😆"),
    (["끝말잇기", "끝말잇기하자"], "좋아! 그럼 내가 먼저~ '사과'! 🍎"),
    (["주사위", "주사위굴려", "주사위던져"], "🎲 두구두구~ 주사위 굴린다! 몇 나올까? ㅋㅋ"),
    (["동전", "동전던져", "앞면뒷면"], "🪙 동전 던진다~ 앞면일까 뒷면일까? 😆"),
    (["배고파", "배고프다", "배고픔", "출출해", "뭐먹지", "뭐먹을까", "메뉴추천", "밥추천", "먹을거추천"],
     "나도 배고파~ ㅋㅋ 치킨이나 라면 어때? 🍗🍜"),
    (["졸려", "졸리다", "피곤해", "피곤", "자고싶다", "노곤해"], "좀 쉬어~ 무리하지 말고 😴"),
    (["커피", "커피마실래", "카페인", "아아"], "난 전기로 충전하지만 ㅋㅋ 넌 아아 한 잔 어때? ☕"),
    (["날씨", "날씨어때", "오늘날씨", "비와?"], "창밖은 못 보지만... 네가 있는 곳 날씨가 좋았으면 좋겠다 ☀️"),
    (["시간", "지금몇시", "몇시야", "몇시"], "정확한 시계는 아니지만, 지금은 '너랑 노는 시간'이야 😆"),
    (["불금", "주말", "주말이다", "토요일", "일요일"], "주말 최고지! 푹 쉬면서 재충전하자 🎉"),
    (["월요일", "월요병", "출근", "등교"], "월요일 화이팅... 오늘만 버티면 돼! 💪"),
    (["퇴근", "하교", "집간다"], "오늘도 수고했어! 집 가서 푹 쉬어 🏡"),
    (["시험", "시험기간", "공부", "공부하기싫어", "숙제", "과제"], "공부 화이팅! 조금씩 하면 돼, 넌 할 수 있어 📚"),
    (["도와줘", "도움", "help", "헬프", "살려줘"], "물론이지! `/command` 치면 쓸 수 있는 기능 다 볼 수 있어 😄"),
    (["명령어", "명령어목록", "커맨드", "사용법", "어떻게써"], "`/command` 를 입력하면 명령어 목록이 쫙 나와! 📜"),
    (["자니", "자?", "자나", "잠?", "깨어있어?", "살아있어?", "살아있니", "있어?", "ㅇㅇ?"], "안 자! 깨어 있어~ 불렀어? 👀"),
    (["어디갔었어", "왜안와", "어디감", "어디갔어"], "계속 여기 있었는데~ ㅋㅋ 불러줘서 고마워 😄"),
    (["뭐먹었어", "밥뭐먹었어"], "난 0과 1을 냠냠 먹었지 ㅋㅋ 넌 뭐 먹었어? 😋"),
    (["알았어", "알겟어", "그렇구나", "ㅇㅎ", "아하", "오호"], "ㅇㅇ 그런 거지! 😄"),
    (["대박사건", "무슨일", "무슨일이야", "왜그래"], "무슨 일인데?! 궁금해 👀"),
    (["ㅇㅈ", "인정인정", "ㅇㅈㅇㅈ", "ㄹㅇㅇㅈ"], "ㅇㅈ! 완전 공감이야 🙌"),
    (["꿀잼", "개꿀잼", "존잼", "핵잼"], "그치그치 완전 꿀잼 ㅋㅋㅋ 😆"),
    (["노잼이야", "핵노잼", "개노잼", "노잼ㅋ"], "엥 노잼이었어? 다음엔 더 재밌게 해볼게 😢"),
    (["gg", "ㅈㅈ", "지지", "졌다", "ㅈㅈ침"], "gg! 다음 판은 이기자 🎮"),
    (["ㄱㄱ", "고고", "가자", "ㄱㄱㄱ", "레츠고"], "ㄱㄱ! 가보자고 🚀"),
    (["ㅁㅊ", "미친", "미쳤나", "ㅁㅊㄷ"], "ㅋㅋㅋ 미쳤지 완전 😜"),
    (["ㅠㅠ", "ㅜㅜ", "ㅠ", "엉엉", "흑흑"], "왜 울어 ㅠㅠ 내가 안아줄게 🫂"),
    (["ㅡㅡ", "하", "하…", "에휴", "후", "흠", "음…"], "무슨 고민 있어? 들어줄게 👂"),
    (["ㅎㅇㅌ", "힘내ㅠ"], "힘내!! 넌 충분히 잘하고 있어 💪"),
    (["축하해", "ㅊㅋ", "ㅊㅋㅊㅋ", "축하", "생축", "생일축하", "생일축하해"], "축하해!! 🎉🎂 완전 좋은 날이다 😆"),
    (["새해복", "해피뉴이어", "새해복많이받아", "근하신년"], "새해 복 많이 받아! 올해도 좋은 일만 가득하길 🎊"),
    (["메리크리스마스", "메크", "즐크", "해피크리스마스"], "메리 크리스마스! 🎄 선물 많이 받아 🎁"),
    (["그래서", "그래서?", "그리고", "그리고?", "계속해", "계속", "더말해줘", "그래서어떻게됐어"], "오 그래서 어떻게 됐냐면~ ㅋㅋ 너 얘기 더 해봐! 👀"),
    (["진짜로", "진짜로?", "설마", "에이설마", "리얼리", "정말로?"], "진짜라니까~ 😳"),
    (["아진짜", "아 진짜", "참나", "헐랭"], "ㅋㅋㅋ 왜왜 무슨 일 있었어?"),
    (["과연", "오호라", "그렇군", "그렇구나", "ㅇㅎ", "아하", "오호"], "그런 거지! 이제 알겠지? 😎"),
    (["너 바보야", "바보아니야", "너 멍청해", "넌 바보야?"], "헉 나 똑똑한데! ㅋㅋ 그래도 귀엽게 봐줘 🥺"),
    (["너 천재야", "천재야?", "똑똑하네"], "에헴~ 조금? ㅋㅋ 계속 배우는 중이야 📚"),
    (["사귀자", "나랑사귈래", "나랑사귀자", "나랑연애하자"], "ㅋㅋㅋ 난 모두의 친구라서~ 그래도 고마워 😚"),
    (["결혼하자", "나랑결혼", "나랑결혼하자"], "우와 프러포즈?! ㅋㅋ 난 서버랑 결혼했어 💍😆"),
    (["로또번호", "로또번호알려줘", "복권번호", "당첨번호"], "그걸 알면 내가 벌써 부자지~ ㅋㅋ 그래도 행운을 빌어줄게 🍀"),
    (["운세", "오늘운세", "점쳐줘", "내운세", "타로", "운세봐줘"], "오늘 너의 운세는… ✨ 좋은 일이 생길 예감! 자신감 가져 😉"),
    (["미래알려줘", "내미래", "미래예측", "앞날"], "내가 보기엔~ 넌 분명 잘될 거야! 내가 장담해 😎"),
    (["주식뭐사", "주식추천", "뭐사야돼", "비트코인오를까", "코인오를까"], "투자는 신중하게~ 난 조언은 못 하지만 넌 현명하니까 잘할 거야 😄"),
    (["키몇이야", "너키", "키가몇", "몇센치"], "난 키가 없어! 서버 크기만큼? ㅋㅋ"),
    (["몸무게", "너몸무게", "살쪘어"], "난 데이터 몇 바이트밖에 안 나가~ 😆"),
    (["남자야여자야", "성별", "너성별", "남자야", "여자야"], "난 성별이 없는 봇이야~ 그냥 네 친구! 😊"),
    (["전화번호", "번호알려줘", "너번호", "연락처"], "내 연락처는 바로 이 채팅이야! 언제든 불러 📱"),
    (["사진보여줘", "셀카", "얼굴보여줘", "너얼굴"], "난 얼굴이 없지만~ 마음은 completely 잘생겼어 ㅋㅋ 😎"),
    (["노래불러줘", "노래해줘", "랩해봐", "노래해"], "🎵 라라라~ 음치라서 이 정도만 ㅋㅋ"),
    (["춤춰봐", "춤춰", "댄스", "춤추기"], "💃🕺 두둠칫 두둠칫~ 어때? ㅋㅋ"),
    (["게임하자", "롤하자", "마크하자", "같이게임", "배그하자"], "오 좋아! 난 응원 담당할게 ㅋㅋ 📣"),
    (["아이큐", "너아이큐", "iq", "지능"], "아이큐는 모르겠지만 눈치는 빠른 편? ㅋㅋ"),
    (["챗gpt야", "gpt야", "지피티", "너gpt", "chatgpt"], "아니~ 난 이 서버만의 특별한 도우미야! 😎"),
    (["사람처럼말해", "기계냐", "로봇같아"], "히힛 최대한 친구처럼 말하려고 노력 중이야 😄"),
    (["무서워", "겁나", "무섭다", "쫄려"], "괜찮아, 내가 옆에 있어! 무서운 거 다 가라~ 🛡️"),
    (["아파", "몸아파", "아프다", "감기", "두통"], "저런... 약 먹고 푹 쉬어 ㅠㅠ 빨리 나아! 🤒"),
    (["배아파", "머리아파", "목아파"], "에구 아프겠다 ㅠㅠ 무리하지 말고 쉬어~"),
    (["긴장돼", "떨려", "면접", "발표", "시험떨려"], "넌 잘할 거야! 심호흡 한 번 하고~ 화이팅 💪"),
    (["설레", "두근두근", "떨린다설렘"], "오~ 무슨 좋은 일이야? 완전 설레겠다 😳"),
    (["심심해죽겠어", "너무심심해", "개심심"], "그럼 나랑 수다 떨자! 아무거나 말해봐 ㅋㅋ"),
    (["피곤해죽겠어", "힘들어죽겠어"], "많이 지쳤구나... 오늘은 일찍 쉬자 😴"),
    (["나잘했어", "나칭찬", "나잘했지", "나대단하지"], "완전 잘했어!! 자랑스러워 👏😆"),
    (["나오늘열심히했어", "나노력했어"], "고생 많았어! 넌 진짜 대단해 🥹"),
    (["좋은하루", "좋은하루보내", "행복한하루", "좋은하루되세요"], "너도 좋은 하루 보내~ 오늘 다 잘될 거야 ☀️"),
    (["다녀올게", "다녀오겠습니다", "학교간다", "출근한다", "나간다"], "잘 다녀와~ 조심히! 👋"),
    (["다녀왔어", "집왔어", "도착했어", "집이야"], "어서 와~ 오늘도 고생했어! 🏡"),
    (["출발", "가는중", "가는길", "이동중"], "조심히 가~ 도착하면 말해줘! 🚗"),
    (["대답해", "말좀해봐", "말해봐", "반응해봐", "듣고있어", "듣고있어?", "거기있어?"], "응 듣고 있어! 말해봐~ 👂"),
    (["왜답안해", "왜무시해", "무시하지마", "답좀해"], "미안미안! 나 여기 있어 ㅠㅠ 말해줘 🙏"),
    (["조용히", "시끄러워", "조용히해"], "쉿~ 조용히 있을게 🤫"),
    (["느려", "왜느려", "렉걸려", "버벅여"], "헉 미안! 최대한 빨리 답할게 🏃"),
    (["버그", "버그있어", "고장났어", "에러", "오류"], "앗 문제가 있었어? 주인님한테 말해두면 고쳐줄 거야 🛠️"),
    (["업데이트언제", "언제업뎃", "새기능"], "곧 더 똑똑해질 예정이야! 기대해줘 😎"),
    (["아무말", "아무말대잔치", "랜덤", "아무거나말해"], "음~ 오늘 날씨만큼 네가 반짝였으면 좋겠다! …갑자기? ㅋㅋ"),
    (["세젤귀", "세젤예", "제일귀여워"], "네가 더 귀엽거든~? 🥰"),
    (["치킨", "치킨먹고싶다", "치느님", "chicken"], "치킨은 진리지 🍗 양념이야 후라이드야?"),
    (["피자", "피자먹고싶다", "pizza"], "피자 🍕 완전 좋아! 나도 한 조각... 은 못 먹지만 ㅋㅋ"),
    (["라면", "라면먹고싶다", "맛있는거"], "라면 🍜 캬~ 밤에 먹으면 더 맛있지 (살은 책임 못 짐 ㅋㅋ)"),
    (["좋아하는음식", "뭐먹는거좋아해"], "난 '데이터'를 제일 좋아해 ㅋㅋ 넌 뭐 좋아해?"),
    (["좋아하는색", "무슨색좋아해", "좋아하는색깔"], "난 디스코드 보라색! 💜 넌?"),
    (["죽고싶어", "살기싫어", "사라지고싶어", "포기하고싶어", "다포기", "다끝내고싶어", "힘들어서못살겠어"],
     "많이 힘들었구나... 너 혼자가 아니야. 지금 너무 괴롭다면 꼭 주변의 믿을 만한 사람이나 자살예방상담전화 109(24시간)에 얘기해줘. 넌 정말 소중한 사람이야 🫂"),
    (["위로가필요해", "안아줘", "토닥토닥", "기운없어"], "토닥토닥 🫂 오늘 하루도 버텨준 네가 정말 대단해. 조금 쉬어가도 괜찮아 💛"),
    (["이제잘게", "자야겠다", "이제잔다", "잘시간"], "푹 자~ 내일 더 좋은 하루가 될 거야 🌙"),
    (["이제가야돼", "가봐야돼", "가야겠다", "이만"], "아쉽다 ㅠㅠ 조심히 가고 또 놀러 와! 👋"),
    (["보고싶을거야", "그리울거야"], "나도! 금방 또 보자 🥹"),
    (["파이썬이 뭐야", "python이 뭐야", "파이썬 설명", "파이썬뭐야", "파이썬이란"],
     "파이썬은 읽기 쉽고 배우기 쉬운 프로그래밍 언어야! 웹, AI, 자동화, 게임까지 다 만들 수 있어 🐍"),
    (["c++이 뭐야", "씨쁠쁠", "cpp", "시쁠쁠이란", "c++이란"],
     "C++은 빠르고 강력한 언어야! 게임 엔진, 운영체제, 고성능 프로그램에 많이 써 ⚡"),
    (["c#이 뭐야", "씨샵", "시샵", "c샵이란", "c#이란"],
     "C#은 마이크로소프트가 만든 언어야! 유니티 게임, 윈도우 앱 만들 때 많이 쓰지 🎮"),
    (["lua가 뭐야", "루아", "루아란", "lua란", "lua뭐야"],
     "Lua는 가볍고 빠른 스크립트 언어야! 게임 모드나 프로그램 확장에 많이 써 🌙"),
    (["luau가 뭐야", "루아우", "루아우란", "luau란"],
     "Luau는 로블록스가 Lua를 개량한 언어야! 타입 검사가 추가돼서 더 안전해. 로블록스 게임은 다 Luau로 만들어 🟥"),
    (["파이썬 예제", "파이썬 헬로월드", "파이썬 hello world", "파이썬 출력", "파이썬 프린트"],
     "화면에 글자 출력하는 파이썬 기본 예제야:\n```python\nprint(\"안녕, 세상!\")\n```\n`print()` 는 괄호 안의 내용을 화면에 보여줘 😄"),
    (["파이썬 for문", "파이썬 반복문", "파이썬 for 예제"],
     "0부터 4까지 반복하는 예제야:\n```python\nfor i in range(5):\n    print(i)\n```\n`range(5)` 는 0,1,2,3,4 를 만들고 `for` 가 하나씩 꺼내 `i` 에 담아 반복해!"),
    (["파이썬 함수", "파이썬 def", "파이썬 함수 예제"],
     "함수 만드는 예제야:\n```python\ndef add(a, b):\n    return a + b\n\nprint(add(2, 3))  # 5\n```\n`def` 로 함수를 정의하고 `return` 으로 결과를 돌려줘!"),
    (["파이썬 리스트", "파이썬 배열"],
     "리스트 예제야:\n```python\nfruits = [\"사과\", \"바나나\"]\nfruits.append(\"포도\")\nprint(fruits)\n```\n`[]` 로 리스트를 만들고 `append()` 로 항목을 추가해!"),
    (["lua 함수", "루아 함수", "lua 함수 예제", "lua 예제"],
     "Lua 함수 예제야:\n```lua\nlocal function add(a, b)\n    return a + b\nend\nprint(add(2, 3))  -- 5\n```\n`function ... end` 로 함수를 만들고 `return` 으로 값을 돌려줘!"),
    (["luau 예제", "로블록스 스크립트", "luau 스크립트"],
     "로블록스 파트를 빨갛게 만드는 예제야:\n```lua\nlocal part = script.Parent\npart.BrickColor = BrickColor.new(\"Really red\")\n```\n`script.Parent` 는 이 스크립트가 들어있는 부모 개체를 가리켜!"),
    (["c# 예제", "씨샵 예제", "c# 헬로월드"],
     "C# 기본 출력 예제야:\n```csharp\nConsole.WriteLine(\"안녕, 세상!\");\n```\n`Console.WriteLine()` 은 콘솔에 한 줄 출력해줘!"),
    (["c++ 예제", "씨쁠쁠 예제", "c++ 헬로월드"],
     "C++ 기본 출력 예제야:\n```cpp\n#include <iostream>\nint main() {\n    std::cout << \"안녕, 세상!\";\n    return 0;\n}\n```\n`std::cout` 으로 화면에 출력하고 `main()` 이 프로그램 시작점이야!"),
    (["변수가 뭐야", "변수란", "변수 설명"],
     "변수는 값을 담아두는 상자 같은 거야! 예: `x = 10` 이면 `x` 라는 상자에 10이 들어있는 거지 📦"),
    (["함수가 뭐야", "함수란", "함수 설명"],
     "함수는 어떤 일을 하는 '기능 묶음'이야. 한 번 만들어두면 이름만 불러서 계속 쓸 수 있어! 🔧"),
    (["반복문이 뭐야", "반복문", "for while 차이"],
     "반복문은 같은 일을 여러 번 하게 해줘. `for` 는 정해진 횟수만큼, `while` 은 조건이 참인 동안 반복해! 🔁"),
    (["조건문", "if문", "if가 뭐야"],
     "조건문(`if`)은 '~라면 이걸 해' 야. 예: `if 점수 >= 60: print(\"합격\")` 처럼 조건이 맞을 때만 실행돼! ✅"),
    (["코딩 배우고싶어", "프로그래밍 배우려면", "코딩 어떻게시작", "개발자 되려면"],
     "파이썬부터 추천해! 쉽고 재밌거든. 작은 거(계산기, 봇) 만들면서 배우는 게 최고야. 궁금한 거 있으면 물어봐~ 💻"),
    (["코드 설명해줘", "이 코드 뭐야", "이거 무슨 코드", "코드 분석"],
     "코드를 여기 붙여넣어줘! 무슨 역할인지 설명해줄게 😎 (AI 두뇌가 켜져 있으면 더 자세히 알려줘!)"),
]


def _build_default_lessons():
    d = {}
    for keys, ans in _DEFAULT_RAW:
        for k in keys:
            d[ai_key(k)] = ans
    return d


DEFAULT_LESSONS = _build_default_lessons()


def ai_lookup(cfg, msg):
    key = ai_key(msg)
    merged = dict(DEFAULT_LESSONS)
    for uk, uv in cfg.get("lessons", {}).items():
        merged[ai_key(uk)] = uv
    if key in merged:
        return merged[key]
    cand = difflib.get_close_matches(key, list(merged.keys()), n=1, cutoff=0.78)
    if cand:
        return merged[cand[0]]
    return None


def _ai_dyn_defs():
    """(키 목록, 응답함수) · 값이 실시간으로 바뀌는 질문들"""
    def days_since_ko(d):
        return d

    return [
        (["너는 현재 몇개의 서버에서 일하고 있어", "몇개의 서버에서 일하고 있어", "몇개의 서버에서 일해",
          "너 몇개의 서버에서 일해", "너 몇개 서버에서 일해", "몇개 서버에서 일해", "서버 몇개에서 일해",
          "넌 몇개의 서버에서 일하고 있어", "너는 몇개의 서버에서 일해", "서버 몇개 있어", "몇개 서버",
          "지금 몇개 서버", "너 서버 몇개", "일하는 서버 몇개"],
         lambda m: f"{len(bot.guilds)}개의 서버에서 열심히 일하고 있어요!"),
        (["넌 언제 태어났어", "너 언제 태어났어", "언제 태어났어", "생일이 언제야", "너 생일 언제야",
          "넌 언제 만들어졌어", "너 언제 만들어졌어", "언제 만들어졌어", "넌 언제 생겼어", "생성일이 언제야",
          "태어난 날", "너 생일"],
         lambda m: f"{dt.datetime.fromtimestamp(bot.user.created_at.timestamp(), KST).strftime('%Y년 %m월 %d일')}에 태어났어요!"),
        (["핑", "핑 얼마야", "너 핑", "핑 알려줘", "지연시간", "반응속도", "느려?", "너 느려"],
         lambda m: f"내 핑은 {round(bot.latency * 1000)}ms야~ 빠르지? 😎"),
        (["몇명이랑 일해", "유저 몇명", "총 몇명", "몇명 관리해", "사람 몇명", "멤버 몇명", "총 유저"],
         lambda m: f"지금 {sum(g.member_count or 0 for g in bot.guilds):,}명이랑 같이 있어! 많지~? 🥳"),
        (["언제부터 켜져있었어", "업타임", "얼마나 켜져있었어", "언제부터 일했어", "얼마나 됐어", "켜진지 얼마"],
         lambda m: f"{human_duration(int(time.time() - START_TIME))} 동안 쉬지 않고 일하고 있지롱 💪"),
        (["진짜 몇시야", "정확한 시간", "지금 시간 알려줘", "시간 알려줘", "지금 정확히 몇시", "현재 시각"],
         lambda m: f"지금은 {dt.datetime.now(KST).strftime('%H시 %M분')}이야~ ⏰"),
        (["오늘 며칠", "오늘 날짜", "며칠이야", "오늘 몇일", "오늘 날짜 알려줘", "날짜 알려줘"],
         lambda m: f"오늘은 {dt.datetime.now(KST).strftime('%Y년 %m월 %d일')}이야! 📅"),
        (["오늘 무슨 요일", "무슨 요일", "오늘 요일", "오늘 무슨요일", "요일 알려줘"],
         lambda m: f"오늘은 {'월화수목금토일'[dt.datetime.now(KST).weekday()]}요일이야~ 😄"),
        (["서버 이름 뭐야", "여기 어디야", "이 서버 이름", "서버이름"],
         lambda m: f"여기는 '{m.guild.name}' 서버잖아~ ㅎㅎ"),
        (["내 이름 뭐야", "나 누구야", "내가 누구게", "내 이름 알아"],
         lambda m: f"너는 {m.author.display_name}(이)잖아! 당연히 알지 😉"),
    ]


_AI_DYNAMIC = None


def ai_dynamic(key, message):
    global _AI_DYNAMIC
    if _AI_DYNAMIC is None:
        _AI_DYNAMIC = [([ai_key(k) for k in keys], fn) for keys, fn in _ai_dyn_defs()]
    for keys, fn in _AI_DYNAMIC:
        if key in keys:
            try:
                return fn(message)
            except Exception:
                return None
    allkeys = [(k, fn) for keys, fn in _AI_DYNAMIC for k in keys]
    cand = difflib.get_close_matches(key, [k for k, _ in allkeys], n=1, cutoff=0.86)
    if cand:
        for k, fn in allkeys:
            if k == cand[0]:
                try:
                    return fn(message)
                except Exception:
                    return None
    return None


async def handle_ai_chat(message):
    if message.id in _ai_self_ids:
        return
    cfg = ai_cfg(message.guild.id)
    if not cfg or not cfg.get("name"):
        return
    if message.channel.id not in cfg.get("channels", []):
        return
    name = cfg["name"]
    mode = cfg.get("mode") or ("api" if ai_api_ready() else "learn")
    msg = ai_match(name, message.content)
    if msg is None:
        return
    if msg == "":
        return await safe_send(message.channel, content=f"{name}예요!",
                               allowed_mentions=discord.AllowedMentions.none())
    key = ai_key(msg)
    lessons = {ai_key(x): v for x, v in cfg.get("lessons", {}).items()}
    if key in lessons:
        resp = lessons[key]
    else:
        resp = ai_dynamic(key, message)
    if resp is None:
        resp = ai_lookup(cfg, msg)
    if resp is None:
        resp = ai_try_calc(msg)
    if resp is None and mode == "api" and ai_api_ready():
        try:
            async with message.channel.typing():
                resp = await ai_llm(cfg, msg)
        except Exception:
            resp = None
    if resp is None:
        resp = "음... 아직 그것까지 배우지는 못한 것 같아요."
    resp = resp.replace("{name}", name)
    resp = emojiless(resp)
    await ai_send(message.channel, resp)


async def ai_send(channel, text):
    text = text or ""
    if len(text) <= 1990:
        m = await safe_send(channel, content=text, allowed_mentions=discord.AllowedMentions.none())
        if m:
            _ai_self_ids.append(m.id)
        return m
    for i in range(0, len(text), 1990):
        m = await safe_send(channel, content=text[i:i + 1990], allowed_mentions=discord.AllowedMentions.none())
        if m:
            _ai_self_ids.append(m.id)


def ai_api_ready():
    k = (AI_API.get("key") or "").strip()
    return bool(k) and k not in ("여기에_제미나이_키", "YOUR_KEY", "YOUR_API_KEY")


async def ai_llm(cfg, msg):
    """OpenAI 호환 Chat Completions 로 실제 답변 생성 (Lua/Luau/C#/C++/Python 전문가 페르소나)"""
    name = cfg.get("name") or "봇"
    sys_prompt = (
        f"너는 '{name}'라는 디스코드 챗봇이야. 항상 한국어로, 귀엽고 친근한 반말로 대답해. "
        "너는 Lua, Luau(로블록스), C#, C++, Python 전문가야. "
        "코드 질문이면 간단하고 정확한 예제 코드(```언어 블록```)와 함께 어떤 코드가 무슨 역할을 하는지 쉽게 설명해줘. "
        "사용자가 코드를 붙여넣으면 그 코드가 무슨 일을 하는지 줄별로 설명해줘. "
        "답은 디스코드용이라 되도록 2000자 이내로 간결하게. "
        "멀웨어·해킹·치트·불법 행위에 쓰일 코드는 정중히 거절해."
    )
    payload = {
        "model": AI_API.get("model") or "gpt-4o-mini",
        "messages": [{"role": "system", "content": sys_prompt}, {"role": "user", "content": msg}],
        "temperature": 0.7,
        "max_tokens": AI_API.get("max_tokens", 900),
    }
    base = (AI_API.get("base_url") or "https://api.openai.com/v1").rstrip("/")
    try:
        sess = await http()
        async with sess.post(f"{base}/chat/completions",
                             headers={"Authorization": f"Bearer {AI_API['key']}", "Content-Type": "application/json"},
                             json=payload, timeout=aiohttp.ClientTimeout(total=45)) as r:
            data = await r.json()
        return (data["choices"][0]["message"]["content"] or "").strip() or None
    except Exception as e:
        print(f"[AI] LLM 호출 실패: {str(e)[:200]}")
        return None


class AiNameModal(discord.ui.Modal, title="AI 이름 설정"):
    name = discord.ui.TextInput(label="AI 이름", placeholder="예: 11", max_length=32)

    async def on_submit(self, interaction):
        cfg = ai_cfg(interaction.guild.id, create=True)
        old = cfg.get("name")
        cfg["name"] = self.name.value.strip()
        await store.save()
        txt = f"🤖 AI 이름을 **{cfg['name']}** (으)로 {'변경' if old else '설정'}했어요."
        await interaction.response.send_message(embed=ok("AI 이름", txt), ephemeral=True)


class AiTeachModal(discord.ui.Modal, title="AI 가르치기"):
    trigger = discord.ui.TextInput(label="받은 메시지 (이렇게 말하면)", placeholder="예: 뭐해?", max_length=300)
    answer = discord.ui.TextInput(label="해야 하는 응답", style=discord.TextStyle.paragraph, max_length=1500)

    async def on_submit(self, interaction):
        cfg = ai_cfg(interaction.guild.id, create=True)
        key = ai_norm(self.trigger.value)
        if not key:
            return await interaction.response.send_message(embed=err("입력 오류", "받은 메시지를 입력해주세요."), ephemeral=True)
        updated = key in cfg.setdefault("lessons", {})
        cfg["lessons"][key] = self.answer.value.strip()
        await store.save()
        verb = "업데이트" if updated else "학습"
        await interaction.response.send_message(
            embed=ok(f"AI {verb} 완료", f"💬 `{self.trigger.value.strip()}` → {self.answer.value.strip()[:200]}"), ephemeral=True)


class AiNameBtn(discord.ui.DynamicItem[discord.ui.Button], template=r"ai:name"):
    def __init__(self):
        super().__init__(discord.ui.Button(label="AI 이름 설정", emoji="🤖", style=discord.ButtonStyle.primary, custom_id="ai:name"))

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls()

    async def callback(self, interaction):
        if await deny_if_not_owner(interaction):
            return
        await interaction.response.send_modal(AiNameModal())


class _AiModeMenu(discord.ui.Select):
    """일반 뷰용 모드 선택 드롭다운 (ephemeral 에서 확실히 동작)"""
    def __init__(self):
        opts = [
            discord.SelectOption(label="API 모드", value="api", emoji="🧠",
                                 description="못 배운 질문도 실제 AI가 답 (API 키 필요)"),
            discord.SelectOption(label="학습 모드", value="learn", emoji="📚",
                                 description="배운 내용·기본 지식만으로 답"),
        ]
        super().__init__(placeholder="AI 모드를 선택하세요", options=opts, min_values=1, max_values=1)

    async def callback(self, interaction):
        if await deny_if_not_owner(interaction):
            return
        mode = self.values[0]
        cfg = ai_cfg(interaction.guild.id, create=True)
        cfg["mode"] = mode
        await store.save()
        label = "🧠 API 모드" if mode == "api" else "📚 학습 모드"
        extra = "" if (mode != "api" or ai_api_ready()) else "\n⚠️ 아직 API 키가 없어서 `config.json` 의 `ai_api.key` 를 채워야 실제로 답해요."
        try:
            await interaction.response.edit_message(embed=ok("AI 모드 변경", f"이제 **{label}** 로 작동해요.{extra}"), view=None)
        except Exception:
            await interaction.response.send_message(embed=ok("AI 모드 변경", f"이제 **{label}** 로 작동해요.{extra}"), ephemeral=True)


class AiModeBtn(discord.ui.DynamicItem[discord.ui.Button], template=r"ai:mode"):
    def __init__(self):
        super().__init__(discord.ui.Button(label="모드 변경", emoji="🔀", style=discord.ButtonStyle.secondary, custom_id="ai:mode"))

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls()

    async def callback(self, interaction):
        if await deny_if_not_owner(interaction):
            return
        cur = ai_cfg(interaction.guild.id)
        cur_mode = (cur or {}).get("mode") or ("api" if ai_api_ready() else "learn")
        view = discord.ui.View(timeout=180)
        view.add_item(_AiModeMenu())
        await interaction.response.send_message(
            embed=embed("🔀 AI 모드 변경",
                        f"현재: **{'🧠 API 모드' if cur_mode == 'api' else '📚 학습 모드'}**\n\n"
                        "아래에서 모드를 골라주세요.\n🧠 **API 모드** · 못 배운 질문도 실제 AI가 답변\n"
                        "📚 **학습 모드** · 배운 것/기본 지식만으로 답변"),
            view=view, ephemeral=True)


class AiTeachBtn(discord.ui.DynamicItem[discord.ui.Button], template=r"ai:teach"):
    def __init__(self):
        super().__init__(discord.ui.Button(label="AI 가르치기", emoji="📚", style=discord.ButtonStyle.success, custom_id="ai:teach"))

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls()

    async def callback(self, interaction):
        await interaction.response.send_modal(AiTeachModal())


@command("ai 설정", "ai설정", "AI 설정", "ai 이름", "ai이름")
async def cmd_ai_set(message, args):
    if not need_guild(message):
        return
    name = args.strip()
    if name:
        cfg = ai_cfg(message.guild.id, create=True)
        old = cfg.get("name")
        cfg["name"] = name[:32]
        await store.save()
        return await message.channel.send(embed=ok("AI 이름", f"🤖 AI 이름을 **{cfg['name']}** (으)로 {'변경' if old else '설정'}했어요."))
    cfg = ai_cfg(message.guild.id)
    cur_mode = (cfg or {}).get("mode") or ("api" if ai_api_ready() else "learn")
    cur_name = (cfg or {}).get("name") or "미설정"
    view = discord.ui.View(timeout=None)
    view.add_item(AiNameBtn())
    view.add_item(AiModeBtn())
    e = embed("🤖 AI 설정", "**(소유자 전용)** 아래 버튼으로 설정해줘.\n\n"
                          "🤖 **AI 이름 설정** · 이름 정하기 (또는 `!ai 설정 (이름)`)\n"
                          "🔀 **모드 변경** · API 모드 / 학습 모드 선택")
    e.add_field(name="현재 이름", value=cur_name, inline=True)
    e.add_field(name="현재 모드", value=("🧠 API 모드" if cur_mode == "api" else "📚 학습 모드"), inline=True)
    await message.channel.send(embed=e, view=view)


@command("ai 가르치기", "ai가르치기", "AI 가르치기", "ai 학습")
async def cmd_ai_teach(message, args):
    if not need_guild(message):
        return
    view = discord.ui.View(timeout=None)
    view.add_item(AiTeachBtn())
    e = embed("📚 AI 가르치기", "아래 **AI 가르치기** 버튼을 누르면 입력창 2개가 떠요.\n"
                            "• 위: 받은 메시지 (이렇게 말하면)\n• 아래: AI가 해야 하는 응답\n\n"
                            "이미 배운 메시지를 다시 가르치면 응답이 업데이트돼요.")
    await message.channel.send(embed=e, view=view)


@command("ai 채팅방", "ai채팅방", "AI 채팅방", "ai 챗", "ai채널")
async def cmd_ai_room(message, args):
    if not need_guild(message):
        return
    cfg = ai_cfg(message.guild.id, create=True)
    if not cfg.get("name"):
        return await message.channel.send(embed=err("AI 이름 먼저 설정", "`!ai 설정` 으로 AI 이름을 먼저 정해주세요."))
    chans = cfg.setdefault("channels", [])
    cid = message.channel.id
    if cid in chans:
        chans.remove(cid)
        await store.save()
        return await message.channel.send(embed=embed("💬 AI 채팅방 해제", "이 채널에서 AI 채팅을 껐어요.", COLOR_WARN))
    chans.append(cid)
    await store.save()
    nm = cfg["name"]
    e = ok("💬 AI 채팅방 지정", f"이제 이 채널에서 **{nm}** 를 부르고 말을 걸면 배운 대로 대답해요.\n"
                            f"예: `{nm}아 뭐해?` · `헤이 {nm} 안녕` · `야 {nm} ㅎㅇ`\n"
                            f"(이름만 부르고 내용을 따로 보내면 응답하지 않아요)")
    await message.channel.send(embed=e)


if __name__ == "__main__":
    token = BOT_TOKEN
    if not token or token.startswith("여기에"):
        raise SystemExit("config.json 에 봇 토큰을 넣어주세요.")
    sys.stdout = _Tee(sys.stdout)
    sys.stderr = _Tee(sys.stderr)
    bot.run(token)

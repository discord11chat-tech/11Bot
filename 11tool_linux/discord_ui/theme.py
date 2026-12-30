


BG_RAIL       = "rgba(7,9,15,0.94)"
BG_SIDEBAR    = "rgba(13,16,24,0.90)"
BG_CHAT       = "rgba(18,22,32,0.84)"
BG_HOVER      = "rgba(152,166,205,0.10)"
BG_SELECTED   = "rgba(112,128,255,0.18)"
BG_INPUT      = "rgba(7,10,17,0.78)"
BG_POPUP      = "rgba(15,19,29,0.98)"
BG_CHAT_SOLID = "#171d29"
BG_RAIL_SOLID = "#0b0e16"
BG_POPUP_SOLID = "#121824"
BG_SIDEBAR_SOLID = "#111722"


GLASS_BORDER  = "rgba(214,225,255,0.12)"
GLASS_RIM     = "rgba(235,241,255,0.20)"
GLASS_GLOW    = "rgba(120,139,255,0.10)"
DIV_SOFT      = "rgba(220,230,255,0.09)"
DIV_INPUT     = "rgba(218,229,255,0.18)"


TXT_PRIMARY   = "#f4f6fb"
TXT_NORMAL    = "#d9deea"
TXT_MUTED     = "#a6afc0"
TXT_FAINT     = "#7f899d"
TXT_LINK      = "#9bb5ff"


BRAND         = "#7787ff"
BRAND_HOVER   = "#8997ff"
BRAND_PRESS   = "#5f70e8"

STATUS_ONLINE  = "#35c985"
STATUS_IDLE    = "#f2c45c"
STATUS_DND     = "#f06b75"
STATUS_OFFLINE = "#778195"
STATUS_UNKNOWN = "#8791a5"

DANGER        = "#f06b75"
SUCCESS       = "#35c985"
WARN          = "#f2c45c"
BOT_BADGE     = "#7787ff"


R_PANEL       = 12
R_BUBBLE      = 10
R_AVATAR      = 999
R_BTN         = 8
R_ICON_IDLE   = 16
R_ICON_HOVER  = 13


RAIL_W        = 76
SIDEBAR_MIN   = 226
SIDEBAR_MAX   = 330
MEMBER_W      = 252
MEMBER_MIN    = 198
MEMBER_MAX    = 320

AVATAR_SM     = 24
AVATAR_MD     = 36
AVATAR_LG     = 48

ROW_H_CHAN    = 36
ROW_H_DM      = 50
ROW_H_MEMBER  = 40

FONT_STACK    = "'Inter','Pretendard','Noto Sans KR','Segoe UI','Helvetica'"
MONO_STACK    = "'JetBrains Mono','Fira Code','Cascadia Code','Consolas'"

FS_H1         = 16
FS_H2         = 12
FS_BODY       = 10
FS_SMALL      = 9
FS_TINY       = 8


def _hex_to_rgb(h, default=(23, 29, 41)):
    try:
        h = str(h).lstrip("#")
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        if len(h) != 6:
            return default
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    except Exception:
        return default


def _mix(c1, c2, t):
    return tuple(round(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))


def _rgba(c, a):
    return f"rgba({max(0,min(255,c[0]))},{max(0,min(255,c[1]))},{max(0,min(255,c[2]))},{a})"


def _hexs(c):
    return "#{:02x}{:02x}{:02x}".format(*[max(0, min(255, int(round(v)))) for v in c])


def set_app_theme(theme_dict=None, skin_dict=None):
    global BG_RAIL, BG_SIDEBAR, BG_CHAT, BG_HOVER, BG_SELECTED, BG_INPUT, BG_POPUP
    global BG_CHAT_SOLID, BG_RAIL_SOLID, BG_POPUP_SOLID, BG_SIDEBAR_SOLID
    global GLASS_BORDER, GLASS_RIM, GLASS_GLOW, DIV_SOFT, DIV_INPUT
    global TXT_PRIMARY, TXT_NORMAL, TXT_MUTED, TXT_FAINT, TXT_LINK
    global BRAND, BRAND_HOVER, BRAND_PRESS, BOT_BADGE
    global R_PANEL, R_BUBBLE, R_BTN

    theme_dict = dict(theme_dict or {})
    skin_dict = skin_dict or {}

    if skin_dict.get("panel_rgb"):
        theme_dict["color1"] = skin_dict["panel_rgb"]
    if skin_dict.get("outer_rgb"):
        theme_dict["color2"] = skin_dict["outer_rgb"]
        theme_dict["color2_used"] = True
    if skin_dict.get("accent"):
        theme_dict["point1"] = skin_dict["accent"]

    base = _hex_to_rgb(theme_dict.get("color1"), (23, 29, 41))
    base2 = _hex_to_rgb(theme_dict.get("color2"), (14, 17, 22)) if theme_dict.get("color2_used", True) else base
    accent = _hex_to_rgb(theme_dict.get("point1"), (119, 135, 255))
    text1 = _hex_to_rgb(theme_dict.get("text1"), (244, 246, 251))
    text2 = (_hex_to_rgb(theme_dict.get("text2"), (166, 175, 192))
             if theme_dict.get("text2_used", True) else _mix(text1, (120, 120, 120), 0.35))

    darkest = _mix(base2, (0, 0, 0), 0.35)
    rail    = _mix(base2, (0, 0, 0), 0.25)
    sidebar = _mix(base2, base, 0.35)
    chat    = _mix(base, base2, 0.25)
    popup   = _mix(base2, (0, 0, 0), 0.15)

    BG_RAIL = _rgba(rail, 0.94); BG_RAIL_SOLID = _hexs(rail)
    BG_SIDEBAR = _rgba(sidebar, 0.90); BG_SIDEBAR_SOLID = _hexs(sidebar)
    BG_CHAT = _rgba(chat, 0.84); BG_CHAT_SOLID = _hexs(chat)
    BG_POPUP = _rgba(popup, 0.98); BG_POPUP_SOLID = _hexs(popup)
    BG_HOVER = _rgba(text1, 0.10)
    BG_SELECTED = _rgba(accent, 0.18)
    BG_INPUT = _rgba(darkest, 0.78)

    GLASS_BORDER = _rgba(text1, 0.12)
    GLASS_RIM = _rgba(text1, 0.20)
    GLASS_GLOW = _rgba(accent, 0.10)
    DIV_SOFT = _rgba(text1, 0.09)
    DIV_INPUT = _rgba(text1, 0.18)

    TXT_PRIMARY = _hexs(text1)
    TXT_NORMAL = _hexs(_mix(text1, (0, 0, 0), 0.12))
    TXT_MUTED = _hexs(text2)
    TXT_FAINT = _hexs(_mix(text2, (0, 0, 0), 0.15))
    TXT_LINK = _hexs(_mix(accent, (255, 255, 255), 0.25))

    BRAND = _hexs(accent)
    BRAND_HOVER = _hexs(_mix(accent, (255, 255, 255), 0.12))
    BRAND_PRESS = _hexs(_mix(accent, (0, 0, 0), 0.18))
    BOT_BADGE = BRAND

    rad = skin_dict.get("radius")
    if isinstance(rad, (int, float)):
        R_PANEL = max(4, int(round(rad * 0.86)))
        R_BUBBLE = max(3, int(round(rad * 0.7)))
        R_BTN = max(3, int(round(rad * 0.55)))


def control_style() -> str:
    return f"""
    QPushButton {{ color:{TXT_NORMAL}; background:rgba(190,205,245,0.055);
      border:1px solid rgba(220,230,255,0.11); border-radius:{R_BTN}px;
      padding:5px 10px; }}
    QPushButton:hover {{ color:{TXT_PRIMARY}; background:rgba(150,165,220,0.13);
      border-color:rgba(220,230,255,0.20); }}
    QPushButton:pressed {{ background:rgba(112,128,255,0.20); }}
    QPushButton:disabled {{ color:{TXT_FAINT}; background:rgba(255,255,255,0.025);
      border-color:rgba(255,255,255,0.04); }}
    """


def apply_scrollbar(style: str, thin: bool = True) -> str:
    width = 6 if thin else 8
    return style + f"""
    QScrollBar:vertical{{background:transparent;width:{width}px;margin:4px;}}
    QScrollBar::handle:vertical{{background:rgba(163,177,210,0.28);border-radius:3px;min-height:28px;}}
    QScrollBar::handle:vertical:hover{{background:rgba(183,196,230,0.48);}}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical{{height:0px;}}
    QScrollBar:horizontal{{background:transparent;height:{width}px;margin:4px;}}
    QScrollBar::handle:horizontal{{background:rgba(163,177,210,0.28);border-radius:3px;min-width:28px;}}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal{{width:0px;}}
    """


def status_color(presence: str) -> str:
    colors = {
        "online": STATUS_ONLINE,
        "idle": STATUS_IDLE,
        "dnd": STATUS_DND,
        "offline": STATUS_OFFLINE,
        "unknown": STATUS_UNKNOWN,
    }
    
    if not isinstance(presence, str):
        presence = "unknown"
    return colors.get(presence.lower(), STATUS_UNKNOWN)

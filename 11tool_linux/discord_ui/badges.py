
from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import QPixmap, QPainter, QPainterPath, QColor, QBrush, QPen, QPolygonF, QFont



FLAGS = {
    "staff":            1 << 0,   
    "partner":          1 << 1,   
    "hypesquad_events": 1 << 2,   
    "bug_hunter_1":     1 << 3,   
    "hs_bravery":       1 << 6,   
    "hs_brilliance":    1 << 7,   
    "hs_balance":       1 << 8,   
    "early_supporter":  1 << 9,   
    "bug_hunter_2":     1 << 14,  
    "verified_bot":     1 << 16,  
    "verified_bot_dev": 1 << 17,  
    "certified_moderator": 1 << 18,  
    "bot_http_interactions": 1 << 19,  
    "active_developer": 1 << 22,  
}


_META = {
    "staff":            ("#5865f2", "Discord 스태프"),
    "partner":          ("#5865f2", "파트너"),
    "hypesquad_events": ("#9b84ec", "HypeSquad 이벤트"),
    "hs_bravery":       ("#9c84ef", "HypeSquad Bravery"),
    "hs_brilliance":    ("#f47b68", "HypeSquad Brilliance"),
    "hs_balance":       ("#45ddc0", "HypeSquad Balance"),
    "bug_hunter_1":     ("#3e9d6d", "버그 헌터"),
    "bug_hunter_2":     ("#f0b232", "골드 버그 헌터"),
    "verified_bot":     ("#5865f2", "인증된 봇"),
    "early_supporter":  ("#ff73fa", "얼리 서포터"),
    "nitro":            ("#b67cff", "Discord Nitro"),
    "verified_bot_dev": ("#3e70dd", "초기 검증된 봇 개발자"),
    "certified_moderator": ("#3ba55c", "공인 중재자 프로그램"),
    "bot_http_interactions": ("#5865f2", "HTTP 인터랙션 봇"),
    "active_developer": ("#23a55a", "액티브 개발자"),
    "server_booster": ("#f47fff", "서버 부스터"),
}

_ORDER = ["staff", "partner", "hypesquad_events", "hs_bravery", "hs_brilliance",
          "hs_balance", "bug_hunter_1", "bug_hunter_2", "early_supporter",
          "verified_bot_dev", "certified_moderator", "active_developer"]





_BADGE_ASSET_HASHES = {
    "staff": "5e74e9b61934fc1f67c65515d1f7e60d",
    "partner": "3f9748e53446a137a052f3454e2de41e",
    "hypesquad_events": "bf01d1073931f921909045f3a39fd264",
    "hs_bravery": "8a88d63823d8a71cd5e390baa45efa02",
    "hs_brilliance": "011940fd013da3f7fb926e4a1cd2e618",
    "hs_balance": "3aa41de486fa12454c3761e8e223442e",
    "bug_hunter_1": "2717692c7dca7289b35297368a940dd0",
    "bug_hunter_2": "848f79194d4be5ff5f81505cbd0ce1e6",
    "early_supporter": "7060786766c9c840eb3019e725d2b358",
    "verified_bot_dev": "6df5892e0f35b051f8b61eace34f4967",
    "certified_moderator": "fee1624003e2fee35cb398e125dc479b",
    "active_developer": "6bdc42827a38498929a4920da12695d9",
    "nitro": "2ba85e8026a8614b640c2837bcdfe21b",
}


def badge_asset_url(key: str) -> str:
    asset_hash = _BADGE_ASSET_HASHES.get(str(key or ""))
    return f"https://cdn.discordapp.com/badge-icons/{asset_hash}.png?size=64" if asset_hash else ""


def decode(public_flags: int) -> list:
    try:
        pf = int(public_flags or 0)
    except (TypeError, ValueError, OverflowError):
        pf = 0
    return [k for k in _ORDER if pf & FLAGS.get(k, 0)]


def label_for(key: str) -> str:
    return _META.get(key, ("#888", key))[1]


def _tile(size: int, color: str) -> tuple:
    pix = QPixmap(size, size); pix.fill(Qt.transparent)
    p = QPainter(pix); p.setRenderHint(QPainter.Antialiasing)
    path = QPainterPath(); path.addRoundedRect(QRectF(0, 0, size, size), size * 0.28, size * 0.28)
    p.fillPath(path, QColor(color))
    p.setClipPath(path)
    return pix, p


def badge_pixmap(key: str, size: int = 22) -> QPixmap:
    color = _META.get(key, ("#5865f2", ""))[0]
    pix, p = _tile(size, color)
    u = size / 22.0
    white = QColor("#ffffff")
    p.setPen(Qt.NoPen); p.setBrush(white)

    if key in ("hs_bravery", "hs_brilliance", "hs_balance", "hypesquad_events"):
        
        p.drawPolygon(QPolygonF([
            QPointF(11*u, 5*u), QPointF(16*u, 9*u), QPointF(14*u, 16*u),
            QPointF(8*u, 16*u), QPointF(6*u, 9*u),
        ]))
    elif key in ("bug_hunter_1", "bug_hunter_2"):
        
        p.drawEllipse(QPointF(11*u, 12*u), 4*u, 5*u)
        pen = QPen(white); pen.setWidthF(1.2*u); pen.setCapStyle(Qt.RoundCap); p.setPen(pen)
        for dy in (-2, 1, 4):
            p.drawLine(QPointF(5*u, (10+dy)*u), QPointF(8*u, (11+dy)*u))
            p.drawLine(QPointF(17*u, (10+dy)*u), QPointF(14*u, (11+dy)*u))
    elif key == "early_supporter":
        
        path = QPainterPath()
        path.moveTo(11*u, 16*u)
        path.cubicTo(3*u, 11*u, 6*u, 5*u, 11*u, 9*u)
        path.cubicTo(16*u, 5*u, 19*u, 11*u, 11*u, 16*u)
        p.fillPath(path, white)
    elif key == "nitro":
        
        p.drawPolygon(QPolygonF([
            QPointF(5*u, 8*u), QPointF(9*u, 4*u), QPointF(14*u, 4*u),
            QPointF(18*u, 8*u), QPointF(11*u, 18*u),
        ]))
    elif key == "active_developer":
        
        pen = QPen(white); pen.setWidthF(1.6*u); pen.setCapStyle(Qt.RoundCap); pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen); p.setBrush(Qt.NoBrush)
        p.drawPolyline(QPolygonF([QPointF(7*u, 8*u), QPointF(11*u, 11*u), QPointF(7*u, 14*u)]))
        p.drawLine(QPointF(12*u, 14*u), QPointF(16*u, 14*u))
    elif key == "server_booster":
        
        p.drawPolygon(QPolygonF([
            QPointF(11*u, 4*u), QPointF(16*u, 8*u), QPointF(14*u, 16*u),
            QPointF(8*u, 16*u), QPointF(6*u, 8*u),
        ]))
    elif key in ("staff", "verified_bot_dev", "verified_bot", "certified_moderator"):
        
        path = QPainterPath()
        path.moveTo(11*u, 4*u); path.lineTo(17*u, 7*u); path.lineTo(17*u, 12*u)
        path.cubicTo(17*u, 15*u, 14*u, 17*u, 11*u, 18*u)
        path.cubicTo(8*u, 17*u, 5*u, 15*u, 5*u, 12*u)
        path.lineTo(5*u, 7*u); path.closeSubpath()
        p.fillPath(path, white)
        pen = QPen(QColor(color)); pen.setWidthF(1.6*u); pen.setCapStyle(Qt.RoundCap); pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen); p.setBrush(Qt.NoBrush)
        p.drawPolyline(QPolygonF([QPointF(8.5*u, 11*u), QPointF(10.5*u, 13*u), QPointF(14*u, 8.5*u)]))
    elif key == "partner":
        
        pen = QPen(white); pen.setWidthF(2*u); pen.setCapStyle(Qt.RoundCap); pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen); p.setBrush(Qt.NoBrush)
        p.drawPolyline(QPolygonF([QPointF(7*u, 11*u), QPointF(10*u, 14*u), QPointF(15*u, 8*u)]))
    else:
        f = QFont(); f.setBold(True); f.setPointSizeF(9*u); p.setFont(f)
        p.setPen(white)
        p.drawText(QRectF(0, 0, size, size), Qt.AlignCenter, "★")
    p.end()
    return pix


def verified_bot_badge(size: int = 22) -> QPixmap:
    return badge_pixmap("partner", size)

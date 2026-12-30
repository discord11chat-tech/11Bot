
import asyncio
import threading
from concurrent.futures import TimeoutError as FutureTimeoutError

from PySide6.QtCore import QThread, Signal


class DMGateway(QThread):

    dm_seen = Signal(object)
    status = Signal(str)
    presence_snapshot = Signal(str, object)
    presence_update = Signal(str, object)
    guild_owner = Signal(str, str)
    presence_ready = Signal(bool, str)
    guild_members_changed = Signal(str)
    voice_snapshot = Signal(str, object)
    voice_update = Signal(str, object)

    def __init__(self, token: str, parent=None):
        super().__init__(parent)
        self.token = token
        self._loop = None
        self._client = None
        self._stop_requested = False
        self._startup_event = threading.Event()
        self._presence_enabled = False

    @staticmethod
    def _enum_value(value, default="offline"):
        raw = getattr(value, "value", value)
        text = str(raw or default).lower()
        if "." in text:
            text = text.rsplit(".", 1)[-1]
        return text

    @classmethod
    def _member_presence_payload(cls, member):
        user_obj = getattr(member, "_user", None) or getattr(member, "user", None)
        user_id = str(getattr(member, "id", "") or getattr(user_obj, "id", ""))
        avatar = getattr(user_obj, "avatar", None)
        try:
            avatar_hash = avatar.key if avatar else None
        except Exception:
            avatar_hash = None
        user = {
            "id": user_id,
            "username": getattr(user_obj, "name", "") or "Unknown",
            "global_name": getattr(user_obj, "global_name", None),
            "avatar": avatar_hash,
            "bot": bool(getattr(user_obj, "bot", False)),
            "discriminator": str(getattr(user_obj, "discriminator", "0")),
        }
        public_flags = getattr(user_obj, "public_flags", None)
        try:
            user["public_flags"] = int(public_flags.value) if public_flags is not None else 0
        except Exception:
            user["public_flags"] = 0
        decoration = getattr(user_obj, "avatar_decoration_data", None)
        if decoration is not None:
            asset = getattr(decoration, "sku_id", None) or getattr(decoration, "asset", None)
            if asset:
                user["avatar_decoration_data"] = {"asset": str(asset)}

        activities = []
        for activity in (getattr(member, "activities", None) or []):
            try:
                activities.append({
                    "name": str(getattr(activity, "name", "") or ""),
                    "type": int(getattr(activity, "type", 0).value
                                if hasattr(getattr(activity, "type", 0), "value")
                                else getattr(activity, "type", 0)),
                    "details": getattr(activity, "details", None),
                    "state": getattr(activity, "state", None),
                    "url": getattr(activity, "url", None),
                })
            except Exception:
                continue
        client_status_obj = getattr(member, "client_status", None)
        client_status = {}
        for platform in ("desktop", "mobile", "web"):
            try:
                value = getattr(client_status_obj, platform, None)
                if value is not None:
                    client_status[platform] = cls._enum_value(value)
            except Exception:
                pass
        return {
            "user": user,
            "status": cls._enum_value(getattr(member, "status", None)),
            "activities": activities,
            "client_status": client_status,
        }

    @classmethod
    def _voice_payload(cls, member, state, user_id=None):
        user_obj = getattr(member, "_user", None) or getattr(member, "user", None)
        uid = str(user_id or getattr(member, "id", "") or getattr(user_obj, "id", "") or getattr(state, "user_id", ""))
        avatar = getattr(user_obj, "avatar", None)
        try:
            avatar_hash = avatar.key if avatar else None
        except Exception:
            avatar_hash = None
        username = (getattr(user_obj, "name", None) or getattr(member, "name", None)
                    or (f"User {uid[-4:]}" if uid else "Unknown"))
        user = {
            "id": uid,
            "username": username,
            "global_name": getattr(user_obj, "global_name", None),
            "avatar": avatar_hash,
            "bot": bool(getattr(user_obj, "bot", False)),
        }
        channel = getattr(state, "channel", None)
        return {
            "user_id": uid, "user": user,
            "channel_id": str(getattr(channel, "id", None) or getattr(state, "channel_id", None) or "") or None,
            "channel_name": getattr(channel, "name", None),
            "self_stream": bool(getattr(state, "self_stream", False)),
            "self_video": bool(getattr(state, "self_video", False)),
            "self_mute": bool(getattr(state, "self_mute", False)),
            "self_deaf": bool(getattr(state, "self_deaf", False)),
            "mute": bool(getattr(state, "mute", False)),
            "deaf": bool(getattr(state, "deaf", False)),
            "suppress": bool(getattr(state, "suppress", False)),
        }

    @staticmethod
    def _is_privileged_intent_error(exc):
        name = type(exc).__name__.lower()
        text = str(exc).lower()
        return (
            "privilegedintentsrequired" in name
            or "privileged intent" in text
            or "code 4014" in text
            or "4014" in text
            or "disallowed intent" in text
        )

    def run(self):
        try:
            import discord
        except Exception as exc:
            self.status.emit(f"DM gateway unavailable: discord.py not installed ({exc})")
            return

        async def start_client(presence_enabled, message_content_enabled=True):
            intents = discord.Intents.none()
            intents.guilds = True
            intents.dm_messages = True
            intents.message_content = bool(message_content_enabled)
            intents.members = bool(presence_enabled)
            intents.presences = bool(presence_enabled)
            
            intents.voice_states = True

            client = discord.Client(intents=intents, chunk_guilds_at_startup=False)
            self._client = client
            self._presence_enabled = bool(presence_enabled)

            @client.event
            async def on_ready():
                if self._stop_requested:
                    return
                self.status.emit("DM gateway connected" if presence_enabled else "DM gateway connected (presence intents unavailable)")
                self.presence_ready.emit(
                    bool(presence_enabled),
                    "Live presence enabled" if presence_enabled else
                    "Live presence is unavailable. Enable Server Members Intent and Presence Intent in the Discord Developer Portal."
                )
                for guild in list(getattr(client, "guilds", []) or []):
                    try:
                        self.guild_owner.emit(str(guild.id), str(getattr(guild, "owner_id", "") or ""))
                    except Exception:
                        pass
                    try:
                        snapshot = []
                        for user_id, state in dict(getattr(guild, "voice_states", {}) or {}).items():
                            member = getattr(state, "member", None)
                            if member is None:
                                try:
                                    member = guild.get_member(int(user_id))
                                except (TypeError, ValueError):
                                    member = None
                            snapshot.append(self._voice_payload(member, state, user_id=user_id))
                        self.voice_snapshot.emit(str(guild.id), snapshot)
                    except Exception:
                        pass

            @client.event
            async def on_presence_update(before, after):
                if self._stop_requested:
                    return
                try:
                    self.presence_update.emit(str(after.guild.id), self._member_presence_payload(after))
                except Exception:
                    pass

            @client.event
            async def on_member_join(member):
                if not self._stop_requested:
                    try:
                        self.guild_members_changed.emit(str(member.guild.id))
                    except Exception:
                        pass

            @client.event
            async def on_member_remove(member):
                if not self._stop_requested:
                    try:
                        self.guild_members_changed.emit(str(member.guild.id))
                    except Exception:
                        pass

            @client.event
            async def on_voice_state_update(member, before, after):
                if self._stop_requested:
                    return
                try:
                    self.voice_update.emit(str(member.guild.id), self._voice_payload(member, after))
                except Exception:
                    pass

            @client.event
            async def on_message(message):
                if self._stop_requested or message.guild is not None:
                    return
                if client.user and message.author.id == client.user.id:
                    return
                self.dm_seen.emit(self._channel_payload(message))

            if self._stop_requested:
                await client.close()
                return
            self._startup_event.set()
            try:
                await client.start(self.token)
            finally:
                try:
                    if not client.is_closed():
                        await client.close()
                except Exception:
                    pass
                if self._client is client:
                    self._client = None

        try:
            self._loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self._loop)
            try:
                self._loop.run_until_complete(start_client(True, True))
            except Exception as exc:
                if self._stop_requested:
                    return
                if not self._is_privileged_intent_error(exc):
                    raise
                self.status.emit(
                    "Discord rejected presence/member intents; retrying with DM message previews only."
                )
                try:
                    self._loop.run_until_complete(start_client(False, True))
                except Exception as second_exc:
                    if self._stop_requested:
                        return
                    if not self._is_privileged_intent_error(second_exc):
                        raise
                    self.status.emit(
                        "Discord also rejected Message Content Intent; reconnecting with basic DM discovery. "
                        "Enable the privileged intents in the Developer Portal for full functionality."
                    )
                    self._loop.run_until_complete(start_client(False, False))
        except Exception as exc:
            if not self._stop_requested:
                self.status.emit(f"DM gateway unavailable: {exc}")
        finally:
            self._startup_event.set()
            client = self._client
            if client is not None:
                try:
                    if self._loop is not None and self._loop.is_running():
                        future = asyncio.run_coroutine_threadsafe(client.close(), self._loop)
                        future.result(timeout=2.0)
                except Exception:
                    pass
            self._client = None
            loop = self._loop
            if loop is not None:
                try:
                    if not loop.is_closed():
                        loop.stop() if loop.is_running() else None
                        loop.close()
                except Exception:
                    pass
            self._loop = None
            try:
                asyncio.set_event_loop(None)
            except Exception:
                pass

    @staticmethod
    def _channel_payload(message) -> dict:
        author = message.author
        avatar_key = None
        try:
            if getattr(author, "avatar", None):
                avatar_key = author.avatar.key
        except Exception:
            avatar_key = None
        user = {
            "id": str(author.id),
            "username": getattr(author, "name", "") or "Unknown",
            "global_name": getattr(author, "global_name", None),
            "avatar": avatar_key,
            "bot": bool(getattr(author, "bot", False)),
            "discriminator": str(getattr(author, "discriminator", "0")),
        }
        return {
            "id": str(message.channel.id),
            "type": 1,
            "recipients": [user],
            "last_message_id": str(message.id),
            "last_message": {
                "id": str(message.id),
                "content": message.content or "",
                "timestamp": message.created_at.isoformat(),
                "author": user,
            },
        }

    def request_guild_presences(self, guild_id: str) -> bool:
        loop, client = self._loop, self._client
        if not self._presence_enabled or loop is None or client is None or not loop.is_running():
            return False
        try:
            gid = int(str(guild_id))
        except (TypeError, ValueError):
            return False

        async def collect():
            guild = client.get_guild(gid)
            if guild is None or self._stop_requested:
                return
            try:
                await guild.chunk(cache=True)
            except TypeError:
                await guild.chunk()
            except Exception as exc:
                self.status.emit(f"Presence snapshot failed: {exc}")
            if self._stop_requested:
                return
            rows = []
            for member in list(getattr(guild, "members", []) or []):
                try:
                    rows.append(self._member_presence_payload(member))
                except Exception:
                    continue
            self.guild_owner.emit(str(gid), str(getattr(guild, "owner_id", "") or ""))
            self.presence_snapshot.emit(str(gid), rows)

        try:
            asyncio.run_coroutine_threadsafe(collect(), loop)
            return True
        except RuntimeError:
            return False

    def stop(self, timeout_ms: int = 10000) -> bool:
        self._stop_requested = True
        if not self.isRunning():
            return True
        timeout_ms = max(1000, int(timeout_ms))
        self._startup_event.wait(min(2.0, timeout_ms / 1000.0))
        loop = self._loop
        client = self._client
        if loop is not None and client is not None and loop.is_running():
            try:
                close_future = asyncio.run_coroutine_threadsafe(client.close(), loop)
                close_future.result(timeout=max(1.0, timeout_ms / 1000.0 * 0.6))
            except FutureTimeoutError:
                pass
            except Exception:
                pass
        if QThread.currentThread() == self:
            return False
        return bool(self.wait(timeout_ms))


def dm_display(channel: dict) -> dict:
    from .avatar import default_avatar_url
    recips = channel.get("recipients") or []
    user = recips[0] if recips else {}
    uid = user.get("id", "")
    name = user.get("global_name") or user.get("username") or "Direct message"
    avatar_hash = user.get("avatar")
    if avatar_hash:
        ext = "webp" if str(avatar_hash).startswith("a_") else "png"
        avatar_url = f"https://cdn.discordapp.com/avatars/{uid}/{avatar_hash}.{ext}?size=64"
    else:
        avatar_url = default_avatar_url(uid, user.get("discriminator", "0"))
    last = ""
    lm = channel.get("last_message") or {}
    if lm:
        last = lm.get("content") or ""
    return {
        "id": channel.get("id"),
        "display_name": name,
        "avatar_url": avatar_url,
        "last_message": last,
        "recipient_id": uid,
        "_raw": channel,
    }

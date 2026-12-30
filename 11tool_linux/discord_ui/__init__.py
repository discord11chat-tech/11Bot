
from .theme import *  
from .avatar import AvatarCache, AvatarLoader, default_avatar_url
from .server_rail import ServerRail
from .sidebar import Sidebar
from .chat_view import ChatView
from .member_panel import MemberPanel
from .profile import ProfilePopup
from .server_settings import ServerSettingsDialog
from .dm_gateway import DMGateway, dm_display
from .new_dm import NewDMDialog
from .self_profile import SelfProfileDialog
from .i18n import set_language, t
from .controller import DiscordPage


def build_rest_api(DiscordREST):
    class _Api:
        me                   = staticmethod(DiscordREST.me)
        request_count        = staticmethod(DiscordREST.api_calls_last_hour) if hasattr(DiscordREST, "api_calls_last_hour") else staticmethod(lambda token: 0)
        request_count_window = staticmethod(DiscordREST.api_calls_in_window) if hasattr(DiscordREST, "api_calls_in_window") else staticmethod(lambda token, secs: 0)
        edit_current_user    = staticmethod(DiscordREST.edit_current_user) if hasattr(DiscordREST, "edit_current_user") else None
        user                 = staticmethod(DiscordREST.user) if hasattr(DiscordREST, "user") else None
        guilds               = staticmethod(DiscordREST.guilds)
        guild_channels       = staticmethod(DiscordREST.guild_channels)
        guild_members        = staticmethod(DiscordREST.guild_members)
        guild_member         = staticmethod(DiscordREST.guild_member) if hasattr(DiscordREST, "guild_member") else None
        kick_member          = staticmethod(DiscordREST.kick_member) if hasattr(DiscordREST, "kick_member") else None
        ban_member           = staticmethod(DiscordREST.ban_member) if hasattr(DiscordREST, "ban_member") else None
        timeout_member       = staticmethod(DiscordREST.timeout_member) if hasattr(DiscordREST, "timeout_member") else None
        create_channel      = staticmethod(DiscordREST.create_channel) if hasattr(DiscordREST, "create_channel") else None
        edit_channel        = staticmethod(DiscordREST.edit_channel) if hasattr(DiscordREST, "edit_channel") else None
        delete_channel      = staticmethod(DiscordREST.delete_channel) if hasattr(DiscordREST, "delete_channel") else None
        create_role         = staticmethod(DiscordREST.create_role) if hasattr(DiscordREST, "create_role") else None
        edit_role           = staticmethod(DiscordREST.edit_role) if hasattr(DiscordREST, "edit_role") else None
        edit_role_positions = staticmethod(DiscordREST.edit_role_positions) if hasattr(DiscordREST, "edit_role_positions") else None
        delete_role         = staticmethod(DiscordREST.delete_role) if hasattr(DiscordREST, "delete_role") else None
        guild_emojis        = staticmethod(DiscordREST.guild_emojis) if hasattr(DiscordREST, "guild_emojis") else None
        create_emoji        = staticmethod(DiscordREST.create_emoji) if hasattr(DiscordREST, "create_emoji") else None
        delete_emoji        = staticmethod(DiscordREST.delete_emoji) if hasattr(DiscordREST, "delete_emoji") else None
        guild_stickers      = staticmethod(DiscordREST.guild_stickers) if hasattr(DiscordREST, "guild_stickers") else None
        create_sticker      = staticmethod(DiscordREST.create_sticker) if hasattr(DiscordREST, "create_sticker") else None
        delete_sticker      = staticmethod(DiscordREST.delete_sticker) if hasattr(DiscordREST, "delete_sticker") else None
        guild_bans          = staticmethod(DiscordREST.guild_bans) if hasattr(DiscordREST, "guild_bans") else None
        unban_member        = staticmethod(DiscordREST.unban_member) if hasattr(DiscordREST, "unban_member") else None
        guild_invites       = staticmethod(DiscordREST.guild_invites) if hasattr(DiscordREST, "guild_invites") else None
        create_invite       = staticmethod(DiscordREST.create_invite) if hasattr(DiscordREST, "create_invite") else None
        delete_invite       = staticmethod(DiscordREST.delete_invite) if hasattr(DiscordREST, "delete_invite") else None
        guild_webhooks      = staticmethod(DiscordREST.guild_webhooks) if hasattr(DiscordREST, "guild_webhooks") else None
        create_webhook      = staticmethod(DiscordREST.create_webhook) if hasattr(DiscordREST, "create_webhook") else None
        edit_webhook        = staticmethod(DiscordREST.edit_webhook) if hasattr(DiscordREST, "edit_webhook") else None
        delete_webhook      = staticmethod(DiscordREST.delete_webhook) if hasattr(DiscordREST, "delete_webhook") else None
        guild_audit_log     = staticmethod(DiscordREST.guild_audit_log) if hasattr(DiscordREST, "guild_audit_log") else None
        guild_automod_rules = staticmethod(DiscordREST.guild_automod_rules) if hasattr(DiscordREST, "guild_automod_rules") else None
        create_automod_rule = staticmethod(DiscordREST.create_automod_rule) if hasattr(DiscordREST, "create_automod_rule") else None
        edit_automod_rule   = staticmethod(DiscordREST.edit_automod_rule) if hasattr(DiscordREST, "edit_automod_rule") else None
        delete_automod_rule = staticmethod(DiscordREST.delete_automod_rule) if hasattr(DiscordREST, "delete_automod_rule") else None
        guild_welcome_screen = staticmethod(DiscordREST.guild_welcome_screen) if hasattr(DiscordREST, "guild_welcome_screen") else None
        edit_guild_welcome_screen = staticmethod(DiscordREST.edit_guild_welcome_screen) if hasattr(DiscordREST, "edit_guild_welcome_screen") else None
        guild_widget_settings = staticmethod(DiscordREST.guild_widget_settings) if hasattr(DiscordREST, "guild_widget_settings") else None
        edit_guild_widget_settings = staticmethod(DiscordREST.edit_guild_widget_settings) if hasattr(DiscordREST, "edit_guild_widget_settings") else None
        add_member_role      = staticmethod(DiscordREST.add_member_role) if hasattr(DiscordREST, "add_member_role") else None
        remove_member_role   = staticmethod(DiscordREST.remove_member_role) if hasattr(DiscordREST, "remove_member_role") else None
        guild_scheduled_events = staticmethod(DiscordREST.guild_scheduled_events) if hasattr(DiscordREST, "guild_scheduled_events") else None
        create_scheduled_event = staticmethod(DiscordREST.create_scheduled_event) if hasattr(DiscordREST, "create_scheduled_event") else None
        edit_scheduled_event = staticmethod(DiscordREST.edit_scheduled_event) if hasattr(DiscordREST, "edit_scheduled_event") else None
        delete_scheduled_event = staticmethod(DiscordREST.delete_scheduled_event) if hasattr(DiscordREST, "delete_scheduled_event") else None
        guild_integrations = staticmethod(DiscordREST.guild_integrations) if hasattr(DiscordREST, "guild_integrations") else None
        delete_guild_integration = staticmethod(DiscordREST.delete_guild_integration) if hasattr(DiscordREST, "delete_guild_integration") else None
        guild_onboarding = staticmethod(DiscordREST.guild_onboarding) if hasattr(DiscordREST, "guild_onboarding") else None
        edit_guild_onboarding = staticmethod(DiscordREST.edit_guild_onboarding) if hasattr(DiscordREST, "edit_guild_onboarding") else None
        guild_active_threads = staticmethod(DiscordREST.guild_active_threads) if hasattr(DiscordREST, "guild_active_threads") else None
        guild_vanity_url = staticmethod(DiscordREST.guild_vanity_url) if hasattr(DiscordREST, "guild_vanity_url") else None
        set_channel_permission_overwrite = staticmethod(DiscordREST.set_channel_permission_overwrite) if hasattr(DiscordREST, "set_channel_permission_overwrite") else None
        delete_channel_permission_overwrite = staticmethod(DiscordREST.delete_channel_permission_overwrite) if hasattr(DiscordREST, "delete_channel_permission_overwrite") else None
        edit_guild_member = staticmethod(DiscordREST.edit_guild_member) if hasattr(DiscordREST, "edit_guild_member") else None
        guild_soundboard_sounds = staticmethod(DiscordREST.guild_soundboard_sounds) if hasattr(DiscordREST, "guild_soundboard_sounds") else None
        create_guild_soundboard_sound = staticmethod(DiscordREST.create_guild_soundboard_sound) if hasattr(DiscordREST, "create_guild_soundboard_sound") else None
        edit_guild_soundboard_sound = staticmethod(DiscordREST.edit_guild_soundboard_sound) if hasattr(DiscordREST, "edit_guild_soundboard_sound") else None
        delete_guild_soundboard_sound = staticmethod(DiscordREST.delete_guild_soundboard_sound) if hasattr(DiscordREST, "delete_guild_soundboard_sound") else None
        guild_incident_actions = staticmethod(DiscordREST.guild_incident_actions) if hasattr(DiscordREST, "guild_incident_actions") else None
        edit_guild_incident_actions = staticmethod(DiscordREST.edit_guild_incident_actions) if hasattr(DiscordREST, "edit_guild_incident_actions") else None
        guild_member_verification = staticmethod(DiscordREST.guild_member_verification) if hasattr(DiscordREST, "guild_member_verification") else None
        edit_guild_member_verification = staticmethod(DiscordREST.edit_guild_member_verification) if hasattr(DiscordREST, "edit_guild_member_verification") else None
        channel_messages_all = staticmethod(DiscordREST.channel_messages_all)
        send_message         = staticmethod(DiscordREST.send_message)
        send_message_file    = staticmethod(DiscordREST.send_message_file) if hasattr(DiscordREST, "send_message_file") else None
        edit_message         = staticmethod(DiscordREST.edit_message) if hasattr(DiscordREST, "edit_message") else None
        delete_message       = staticmethod(DiscordREST.delete_message) if hasattr(DiscordREST, "delete_message") else None
        add_reaction         = staticmethod(DiscordREST.add_reaction) if hasattr(DiscordREST, "add_reaction") else None
        remove_reaction      = staticmethod(DiscordREST.remove_reaction) if hasattr(DiscordREST, "remove_reaction") else None
        pin_message          = staticmethod(DiscordREST.pin_message) if hasattr(DiscordREST, "pin_message") else None
        unpin_message        = staticmethod(DiscordREST.unpin_message) if hasattr(DiscordREST, "unpin_message") else None
        channel_pins         = staticmethod(DiscordREST.channel_pins) if hasattr(DiscordREST, "channel_pins") else None
        edit_guild           = staticmethod(DiscordREST.edit_guild)
        
        if hasattr(DiscordREST, "guild"):
            guild = staticmethod(DiscordREST.guild)
        else:
            @staticmethod
            def guild(token, gid, is_bot=False):
                return False, {"error": "guild fetch not available"}
        guild_preview = staticmethod(DiscordREST.guild_preview) if hasattr(DiscordREST, "guild_preview") else None
        
        if hasattr(DiscordREST, "create_dm"):
            create_dm = staticmethod(DiscordREST.create_dm)
        else:
            @staticmethod
            def create_dm(token, recipient_id, is_bot=False):
                return False, {"error": "create_dm not available"}
        
        if hasattr(DiscordREST, "guild_icon_url"):
            guild_icon_url = staticmethod(DiscordREST.guild_icon_url)
        else:
            @staticmethod
            def guild_icon_url(gid, icon_hash, size=128):
                if not icon_hash:
                    return ""
                ext = "webp" if str(icon_hash).startswith("a_") else "png"
                return f"https://cdn.discordapp.com/icons/{gid}/{icon_hash}.{ext}?size={size}"
        
        if hasattr(DiscordREST, "guild_roles"):
            guild_roles = staticmethod(DiscordREST.guild_roles)
        else:
            @staticmethod
            def guild_roles(token, gid, is_bot=False):
                return False, {"error": "guild_roles not available"}
        if hasattr(DiscordREST, "dm_channels"):
            dm_channels = staticmethod(DiscordREST.dm_channels)
        else:
            @staticmethod
            def dm_channels(token, is_bot=False):
                
                return True, []
    return _Api()


__all__ = [
    "AvatarCache", "AvatarLoader", "default_avatar_url",
    "ServerRail", "Sidebar", "ChatView", "MemberPanel",
    "ProfilePopup", "ServerSettingsDialog",
    "DMGateway", "dm_display", "NewDMDialog", "SelfProfileDialog",
    "set_language", "t",
    "DiscordPage", "build_rest_api",
]

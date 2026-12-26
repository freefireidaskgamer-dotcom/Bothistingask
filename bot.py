# -*- coding: utf-8 -*-
import telebot
from telebot import types
import time
import datetime
import requests
import threading
import html
import os
import random
import string
import io
import urllib.parse

try:
    import qrcode
    HAS_QRCODE = True
except ImportError:
    qrcode = None
    HAS_QRCODE = False

try:
    from PIL import Image, ImageDraw
    HAS_PIL = True
except ImportError:
    Image = None
    ImageDraw = None
    HAS_PIL = False

TOKEN = os.getenv('BOT_TOKEN', '8855463512:AAG_KhR-cjNd3M1JSbnFHULFC4p9zQv4iWk').strip()
if not TOKEN:
    raise RuntimeError(
        "Set BOT_TOKEN environment variable with a NEW BotFather token."
    )

telebot.apihelper.CONNECT_TIMEOUT = 20
telebot.apihelper.READ_TIMEOUT = 40

bot = telebot.TeleBot(TOKEN)

LIKE_API_URL = os.getenv('LIKE_API_URL', 'https://zx-v9-api.vercel.app/like').strip()
INFO_API_URL = os.getenv('INFO_API_URL', 'https://infoask8-bi3j.vercel.app/info').strip()
GUILD_INFO_API_URL = os.getenv('GUILD_INFO_API_URL', 'https://infoask8-bi3j.vercel.app/info').strip()

ADMIN_ID = 7161571409
ADMIN_USERNAME = "@xenonask9"

IST_TZ = datetime.timezone(datetime.timedelta(hours=5, minutes=30))

GIF_FILES = {
    'welcome': 'gifs/welcome_pulse.gif',
    'plan': 'gifs/plan_badge.gif',
    'guild': 'gifs/guild_glory.gif',
    'report': 'gifs/daily_report.gif',
}

BUTTON_KEYS = [
    ('btn_like20', '👍 𝟮𝟬 𝗟𝗜𝗞𝗘'),
    ('btn_free220', '❤️ 𝗙𝗿𝗲𝗲 𝟮𝟮𝟬 𝗟𝗶𝗸𝗲𝘀'),
    ('btn_buy_plans', '💖 𝗕𝘂𝘆 𝗟𝗶𝗸𝗲 / 𝗣𝗹𝗮𝗻𝘀'),
    ('btn_guild_glory', '🏰 𝗚𝘂𝗶𝗹𝗱 𝗚𝗹𝗼𝗿𝘆'),
    ('btn_id_info', '🔍 𝗜𝗗 𝗜𝗻𝗳𝗼'),
    ('btn_active_plan', '📦 𝗔𝗰𝘁𝗶𝘃𝗲 𝗣𝗹𝗮𝗻'),
    ('btn_daily_bonus', '🎁 𝗗𝗮𝗶𝗹𝘆 𝗕𝗼𝗻𝘂𝘀'),
    ('btn_add_money', '💳 𝗔𝗱𝗱 𝗠𝗼𝗻𝗲𝘆 (𝗨𝗣𝗜)'),
    ('btn_cc_store', '🛒 𝗖𝗖 𝗦𝘁𝗼𝗿𝗲'),
    ('btn_redeem', '🎁 𝗥𝗲𝗲𝗱𝗲𝗺 𝗖𝗼𝗱𝗲'),
    ('btn_refer', '🎁 𝗥𝗲𝗳𝗲𝗿 & 𝗘𝗮𝗿𝗻'),
    ('btn_user_data', '👤 𝗨𝘀𝗲𝗿 𝗗𝗮𝘁𝗮'),
    ('btn_contact', '📞 𝗖𝗼𝗻𝘁𝗮𝗰𝘁 𝗔𝗱𝗺𝗶𝗻'),
]

bot_settings = {
    'requiredChannels': ['@eraningwithask', '@eraningwithask9', '@askkkk2', '@botlikeproof'],
    'referralBonus': 5,
    'upiId': 'sima6241@ptaxis',
    'customAutoRunTime': None,  # Optional HH:MM (24-hr IST) set by Admin for extra AutoLikes run
    'demoPlanPrice': 6,
    'like20Plan5Price': 5,
    'like20RefTarget': 10,
    'like20RefLikes': 1000,
    'dailyLikeLimit': 20,
    'dailyLikeUsedDate': None,
    'dailyLikeUsedCount': 0,
    'disabledButtons': {},  # {button_key: {'disabled': True, 'reason': '...'}}
}

users = {}
pending_deposits = {}
pending_state = {}
pending_uid = {}
pending_guild_order = {}
guild_orders = {}
redeem_codes = {}
plan_progress = {}  # user_id -> list of plan dicts (supports multiple active/historical plans per user)
scheduler_lock = threading.Lock()

AUTO_REACTIONS = ["♥️", "😂", "👍", "🥳", "💋", "❤️", "😍"]


def get_user_plans(user_id):
    """Returns list of plan dicts for user_id, migrating legacy single-dict entries if present."""
    user_id = int(user_id)
    raw = plan_progress.get(user_id)
    if raw is None:
        return []
    if isinstance(raw, dict):
        migrated = [raw]
        plan_progress[user_id] = migrated
        return migrated
    return raw


def get_active_user_plans(user_id):
    return [p for p in get_user_plans(user_id) if p.get('status') == 'Active']


def sync_user_summary_from_plans(user_id):
    """Keeps users[user_id]['activePlan'] and ['planExpiry'] in sync with all active plans."""
    user_id = int(user_id)
    usr = get_user(user_id)
    plans = get_user_plans(user_id)
    active_plans = [p for p in plans if p.get('status') == 'Active']
    if active_plans:
        usr['activePlan'] = f"{len(active_plans)} Active Plan(s)"
        expiries = [p['expiry'] for p in active_plans if p.get('expiry')]
        if expiries:
            usr['planExpiry'] = max(expiries).strftime('%Y-%m-%d %H:%M:%S')
        else:
            usr['planExpiry'] = 'No Expiry (Jab tak pura like nahi milta)'
    elif plans:
        last_status = plans[-1].get('status', 'Completed')
        usr['activePlan'] = last_status
        usr['planExpiry'] = 'N/A'
    else:
        if usr.get('activePlan') not in ('None', 'Cancelled', 'Completed', 'Expired'):
            usr['activePlan'] = 'None'
            usr['planExpiry'] = 'N/A'


def is_button_disabled(button_key):
    disabled_map = bot_settings.get('disabledButtons') or {}
    cfg = disabled_map.get(button_key)
    if isinstance(cfg, dict) and cfg.get('disabled'):
        return True, (cfg.get('reason') or 'Yeh button abhi temporary band hai.')
    return False, None


def notify_button_disabled(user_id, button_label, reason):
    bot.send_message(
        user_id,
        f"🚫 *Button Temporary Band Hai!* ⏳\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
        f"🔘 *Button:* {button_label}\n"
        f"📝 *Reason:* {reason}\n"
        f"━━━━━━━━━━━━━━━━━━━",
        parse_mode='Markdown'
    )


def generate_upi_qr_image(upi_id, amount, payee_name="FX Likes"):
    """Generates a PNG QR code BytesIO for UPI payment; returns None if QR libs unavailable."""
    upi_uri = (
        f"upi://pay?pa={urllib.parse.quote(str(upi_id).strip())}"
        f"&pn={urllib.parse.quote(str(payee_name).strip())}"
        f"&am={amount}&cu=INR"
    )
    if HAS_QRCODE:
        qr = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=10,
            border=4,
        )
        qr.add_data(upi_uri)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        bio = io.BytesIO()
        img.save(bio, format='PNG')
        bio.seek(0)
        bio.name = 'upi_qr.png'
        return bio

    # Fallback: try quick QR image via public QR API only if needed, otherwise None
    try:
        resp = requests.get(
            "https://api.qrserver.com/v1/create-qr-code/",
            params={"size": "320x320", "data": upi_uri},
            timeout=10
        )
        if resp.status_code == 200 and resp.content:
            bio = io.BytesIO(resp.content)
            bio.name = 'upi_qr.png'
            return bio
    except Exception:
        pass
    return None

def now_ist():
    return datetime.datetime.now(IST_TZ).replace(tzinfo=None)


def get_daily_like_usage(now_dt=None):
    now = now_dt or now_ist()
    today_str = now.date().isoformat()
    if bot_settings.get('dailyLikeUsedDate') != today_str:
        bot_settings['dailyLikeUsedDate'] = today_str
        bot_settings['dailyLikeUsedCount'] = 0
    used = int(bot_settings.get('dailyLikeUsedCount', 0))
    limit = int(bot_settings.get('dailyLikeLimit', 20))
    return used, limit


def is_daily_like_limit_reached(now_dt=None):
    used, limit = get_daily_like_usage(now_dt)
    return used >= limit


def increment_daily_like_usage(now_dt=None):
    now = now_dt or now_ist()
    today_str = now.date().isoformat()
    if bot_settings.get('dailyLikeUsedDate') != today_str:
        bot_settings['dailyLikeUsedDate'] = today_str
        bot_settings['dailyLikeUsedCount'] = 0
    bot_settings['dailyLikeUsedCount'] = int(bot_settings.get('dailyLikeUsedCount', 0)) + 1


DAILY_LIMIT_EXHAUSTED_MSG = (
    "🚫 *𝗔𝗮𝗷 𝗸𝗶 𝗹𝗶𝗺𝗶𝘁 𝗸𝗵𝗮𝘁𝗺 𝗵𝗼 𝗴𝗮𝘆𝗶 𝗵𝗮𝗶, 𝗸𝗮𝗹 𝗮𝗮𝗻𝗮!* ⏳\n\n"
    "𝗔𝗮𝗷 𝗸𝗲 𝘀𝗮𝗮𝗿𝗲 𝗹𝗶𝗸𝗲 𝘀𝗹𝗼𝘁𝘀 𝗳𝘂𝗹𝗹 𝗵𝗼 𝗰𝗵𝘂𝗸𝗲 𝗵𝗮𝗶𝗻. 𝗞𝗿𝗶𝗽𝘆𝗮 𝗸𝗮𝗹 𝗱𝗼𝗯𝗮𝗿𝗮 𝘁𝗿𝘆 𝗸𝗮𝗿𝗲𝗶𝗻!"
)


def normalize_channel_handle(raw_val):
    if not raw_val:
        return ""
    s = raw_val.strip()
    if s.startswith("https://t.me/"):
        s = s[len("https://t.me/"):]
    elif s.startswith("http://t.me/"):
        s = s[len("http://t.me/"):]
    elif s.startswith("t.me/"):
        s = s[len("t.me/"):]
    s = s.split("?")[0].split("/")[0].strip()
    if not s:
        return ""
    if s.startswith("+"):
        return s
    if not s.startswith("@"):
        s = "@" + s
    return s


def is_admin(user_id):
    return int(user_id) == ADMIN_ID


def play_2s_button_animation(chat_id, text="⚡ 𝗟𝗼𝗮𝗱𝗶𝗻𝗴..."):
    """Plays a fast ~0.5-second animation message whenever a button is clicked."""
    try:
        msg = bot.send_message(chat_id, f"{text}\n`[■□□□□] 35%`", parse_mode='Markdown')
        time.sleep(0.25)
        try:
            bot.edit_message_text(f"{text}\n`[■■■■■] 100%`", chat_id, msg.message_id, parse_mode='Markdown')
        except Exception:
            pass
        time.sleep(0.25)
        try:
            bot.delete_message(chat_id, msg.message_id)
        except Exception:
            pass
    except Exception:
        time.sleep(0.5)


def send_gif_if_exists(chat_id, gif_key, caption=None, reply_markup=None):
    path = GIF_FILES.get(gif_key)
    if path and os.path.exists(path):
        try:
            with open(path, 'rb') as gf:
                bot.send_animation(
                    chat_id,
                    gf,
                    caption=caption,
                    parse_mode='Markdown' if caption else None,
                    reply_markup=reply_markup
                )
            return True
        except Exception:
            pass
    if caption:
        bot.send_message(chat_id, caption, parse_mode='Markdown', reply_markup=reply_markup)
    return False


def generate_unique_10_digit_alnum_id():
    while True:
        letters = random.choices(string.ascii_uppercase, k=4)
        digits = random.choices(string.digits, k=6)
        combined = letters + digits
        random.shuffle(combined)
        oid = "".join(combined)
        if oid not in guild_orders:
            return oid


def send_auto_reaction(message):
    if not message or not hasattr(message, "chat") or not hasattr(message, "message_id"):
        return
    candidates = ["❤️", "👍", "😂", "🥳", "😍", "🔥", "🎉", "💯"]
    random.shuffle(candidates)
    for emoji in candidates:
        try:
            bot.set_message_reaction(
                message.chat.id,
                message.message_id,
                [types.ReactionTypeEmoji(emoji)],
                is_big=False,
            )
            return
        except Exception:
            try:
                telebot.apihelper._get_req_session().post(
                    f"https://api.telegram.org/bot{TOKEN}/setMessageReaction",
                    json={
                        "chat_id": message.chat.id,
                        "message_id": message.message_id,
                        "reaction": [{"type": "emoji", "emoji": emoji}],
                        "is_big": False,
                    },
                    timeout=10,
                )
                return
            except Exception:
                continue


def _deep_find_value(obj, keys):
    if isinstance(obj, dict):
        lower_map = {str(k).lower(): v for k, v in obj.items()}
        for k in keys:
            kl = k.lower()
            if kl in lower_map and lower_map[kl] not in (None, "") and not isinstance(lower_map[kl], (dict, list)):
                return lower_map[kl]
        for v in obj.values():
            if isinstance(v, (dict, list)):
                found = _deep_find_value(v, keys)
                if found not in (None, ""):
                    return found
    elif isinstance(obj, list):
        for item in obj:
            found = _deep_find_value(item, keys)
            if found not in (None, ""):
                return found
    return None


def _deep_find_guild_dict(obj):
    if isinstance(obj, dict):
        keys_l = {str(k).lower(): v for k, v in obj.items()}
        if any(k in keys_l for k in ("guildname", "guild_name", "clanname", "clan_name", "guildid", "guild_id", "clanid", "clan_id")):
            return obj
        for sub_key in ("guild", "guildinfo", "guild_info", "guilddetails", "guild_details", "clan", "claninfo", "clan_info", "data", "result", "info", "basicinfo"):
            if sub_key in keys_l and isinstance(keys_l[sub_key], (dict, list)):
                found = _deep_find_guild_dict(keys_l[sub_key])
                if found:
                    return found
        for v in obj.values():
            if isinstance(v, (dict, list)):
                found = _deep_find_guild_dict(v)
                if found:
                    return found
    elif isinstance(obj, list):
        for item in obj:
            found = _deep_find_guild_dict(item)
            if found:
                return found
    return None


def get_active_info_api_url():
    return (INFO_API_URL or GUILD_INFO_API_URL or LIKE_API_URL).strip()


def call_info_api(uid, region="ind", timeout=25):
    url = get_active_info_api_url()
    if not url:
        raise ValueError("Info API URL set nahi hai.")
    try:
        response = requests.get(
            url,
            params={"uid": str(uid).strip(), "region": str(region).strip().lower() or "ind"},
            timeout=timeout
        )
        response.raise_for_status()
    except requests.RequestException:
        raise RuntimeError("UID galat hai ya Info API response nahi de rahi.")

    try:
        data = response.json()
    except ValueError:
        data = {"raw_response": response.text.strip()}

    if not isinstance(data, dict):
        return {"response": data}

    err_val = str(_find_value(data, ["error", "err", "message", "msg"]) or "").lower()
    if any(w in err_val for w in ["not found", "invalid", "error", "wrong", "failed", "ban"]):
        raise RuntimeError("UID galat hai ya player nahi mila.")

    return data


def fetch_guild_details_by_game_uid(game_uid, region="ind", timeout=25):
    api_url = (GUILD_INFO_API_URL or INFO_API_URL or LIKE_API_URL).strip()
    if not api_url:
        raise RuntimeError("Info / Guild API URL set nahi hai.")
    try:
        resp = requests.get(
            api_url,
            params={"uid": str(game_uid).strip(), "region": str(region).strip().lower() or "ind"},
            timeout=timeout,
        )
        resp.raise_for_status()
        data = resp.json()
    except Exception:
        raise RuntimeError("Game UID galat hai ya Info API response nahi de rahi.")

    g_dict = _deep_find_guild_dict(data) or (data if isinstance(data, dict) else {})
    guild_name = _deep_find_value(g_dict, ["GuildName", "guild_name", "guildName", "ClanName", "clan_name", "name"])
    guild_id = _deep_find_value(g_dict, ["GuildID", "guild_id", "guildId", "ClanID", "clan_id", "id"])
    guild_level = _deep_find_value(g_dict, ["GuildLevel", "guild_level", "guildLevel", "ClanLevel", "clan_level", "level"])
    guild_leader = _deep_find_value(g_dict, ["GuildLeader", "guild_leader", "leaderName", "leader_name", "Leader", "captain"])
    guild_capacity = _deep_find_value(g_dict, ["GuildCapacity", "guild_capacity", "capacity", "maxMembers", "max_members"])
    guild_members = _deep_find_value(g_dict, ["GuildMember", "guild_member", "GuildMembers", "guild_members", "members", "memberCount", "member_count"])
    guild_glory = _deep_find_value(g_dict, ["GuildGlory", "guild_glory", "glory", "points"])

    if not guild_name and not guild_id and isinstance(data, dict):
        guild_name = _deep_find_value(data, ["GuildName", "guild_name", "ClanName", "clan_name"])
        guild_id = _deep_find_value(data, ["GuildID", "guild_id", "ClanID", "clan_id"])

    if not guild_name and not guild_id:
        raise RuntimeError("Is Game UID ki guild details nahi mili (ya player kisi guild me nahi hai).")

    lines = []
    if guild_name is not None:
        lines.append(f"🏰 *𝗚𝘂𝗶𝗹𝗱 𝗡𝗮𝗺𝗲:* `{guild_name}`")
    if guild_id is not None:
        lines.append(f"🆔 *𝗚𝘂𝗶𝗹𝗱 𝗜𝗗:* `{guild_id}`")
    if guild_level is not None:
        lines.append(f"⭐ *𝗚𝘂𝗶𝗹𝗹 𝗟𝗲𝘃𝗲𝗹:* `{guild_level}`")
    if guild_leader is not None:
        lines.append(f"👑 *𝗚𝘂𝗶𝗹𝗹 𝗟𝗲𝗮𝗱𝗲𝗿:* `{guild_leader}`")
    if guild_members is not None or guild_capacity is not None:
        m_txt = f"{guild_members}/{guild_capacity}" if (guild_members is not None and guild_capacity is not None) else str(guild_members if guild_members is not None else guild_capacity)
        lines.append(f"👥 *𝗠𝗲𝗺𝗯𝗲𝗿𝘀:* `{m_txt}`")
    if guild_glory is not None:
        lines.append(f"✨ *𝗚𝘂𝗶𝗹𝗹 𝗚𝗹𝗼𝗿𝘆:* `{guild_glory}`")

    formatted_block = "\n".join(lines)
    return {
        "guild_name": str(guild_name) if guild_name is not None else "N/A",
        "guild_id": str(guild_id) if guild_id is not None else "N/A",
        "formatted_block": formatted_block,
    }


def get_user(user_id):
    user_id = int(user_id)
    if user_id not in users:
        users[user_id] = {
            'balance': 0,
            'referrals': 0,
            'activePlan': 'None',
            'planExpiry': 'N/A',
            'lastDemoClaim': 0,
            'lastLike20Plan5Date': None,
            'lastFree220Date': None,
            'lastDailyBonusDate': None,
            'refPlanClaimed': False,
            'like20RefPlanClaimed': False,
            'referred': False,
            'referredBy': None,
            'referralBonusAwarded': 0,
            'referralPenaltyApplied': False,
            'notifiedAdmin': False,
            'username': 'None',
            'history': []
        }
    else:
        users[user_id].setdefault('lastLike20Plan5Date', None)
        users[user_id].setdefault('lastFree220Date', None)
        users[user_id].setdefault('lastDailyBonusDate', None)
        users[user_id].setdefault('like20RefPlanClaimed', False)
        users[user_id].setdefault('referredBy', None)
        users[user_id].setdefault('referralBonusAwarded', 0)
        users[user_id].setdefault('referralPenaltyApplied', False)
        users[user_id].setdefault('username', 'None')
        users[user_id].setdefault('history', [])
    return users[user_id]


def call_like_api(uid, region="ind", timeout=25):
    url = LIKE_API_URL.strip()
    if not url:
        raise ValueError("API URL set nahi hai ya UID galat hai.")
    srv = str(region).strip().lower() or "ind"
    try:
        response = requests.get(
            url,
            params={"uid": str(uid).strip(), "server_name": srv},
            timeout=timeout
        )
        response.raise_for_status()
    except requests.RequestException:
        raise RuntimeError("UID galat hai ya API response nahi de rahi.")

    try:
        data = response.json()
    except ValueError:
        data = {"raw_response": response.text.strip()}

    if not isinstance(data, dict):
        return {"response": data}

    err_val = str(_find_value(data, ["error", "err", "message", "msg"]) or "").lower()
    if any(w in err_val for w in ["not found", "invalid", "error", "wrong", "failed", "ban"]):
        raise RuntimeError("UID galat hai ya player nahi mila.")

    return data


def _find_value(data, keys):
    if not isinstance(data, dict):
        return None
    lower_map = {str(k).lower(): v for k, v in data.items()}
    for k in keys:
        kl = k.lower()
        if kl in lower_map and lower_map[kl] not in (None, ""):
            return lower_map[kl]
    return None


def _to_int(val):
    if val is None:
        return None
    try:
        s = str(val).replace(",", "").strip()
        if s.lstrip("-").isdigit():
            return int(s)
        return int(float(s))
    except Exception:
        return None


def _format_last_login(val):
    if val in (None, ""):
        return "N/A"
    s = str(val).strip()
    if s.isdigit():
        ts = int(s)
        if ts > 10**12:
            ts = ts // 1000
        if ts > 10**8:
            try:
                dt = datetime.datetime.fromtimestamp(ts, IST_TZ)
                return dt.strftime('%d %b %Y, %I:%M %p IST')
            except Exception:
                pass
    return s


def parse_like_api_metrics(uid, region, data):
    nickname = _deep_find_value(data, ["PlayerNickname", "nickname", "name", "username"]) or "Unknown"
    level = _deep_find_value(data, ["Level", "level", "lvl"]) or "N/A"
    res_uid = _deep_find_value(data, ["UID", "uid", "accountId", "account_id"]) or str(uid)
    res_region = _deep_find_value(data, ["Region", "region"]) or str(region).upper()
    exp_val = _deep_find_value(data, ["Exp", "exp", "experience", "AccountExp", "account_exp", "xp"])
    last_login_raw = _deep_find_value(data, ["LastLogin", "last_login", "lastLogin", "lastLoginAt", "last_login_at", "LastLoginTime", "last_seen"])

    given_raw = _deep_find_value(data, ["LikesGivenByAPI", "likes_given", "likesGiven", "added", "likes_added"])
    before_raw = _deep_find_value(data, ["LikesbeforeCommand", "likes_before", "before_likes", "previous_likes", "likesBefore"])
    after_raw = _deep_find_value(data, ["LikesafterCommand", "likes_after", "after_likes", "final_likes", "likesAfter", "likes", "liked"])

    given_int = _to_int(given_raw)
    before_int = _to_int(before_raw)
    after_int = _to_int(after_raw)

    if given_int is None and before_int is not None and after_int is not None:
        given_int = max(0, after_int - before_int)
    if after_int is None and before_int is not None and given_int is not None:
        after_int = before_int + given_int
    if before_int is None and after_int is not None and given_int is not None:
        before_int = max(0, after_int - given_int)

    if given_int is None:
        given_int = 0

    exp_int = _to_int(exp_val)
    exp_str = f"{exp_int:,}" if exp_int is not None else (str(exp_val) if exp_val not in (None, "") else "N/A")

    return {
        "nickname": str(nickname),
        "level": str(level),
        "uid": str(res_uid),
        "region": str(res_region).upper(),
        "exp": exp_str,
        "last_login": _format_last_login(last_login_raw),
        "given": given_int,
        "before": before_int,
        "after": after_int,
        "raw": data
    }


def format_styled_id_info(uid, region, data):
    m = parse_like_api_metrics(uid, region, data)
    likes_disp = f"{m['after']:,}" if isinstance(m['after'], int) else (str(m['after']) if m['after'] is not None else "N/A")
    lines = [
        "╭━━━━━━━━━━━━━━━━━━━━╮",
        "   🎮 𝗙𝗥𝗘𝗘 𝗙𝗜𝗥𝗘 𝗜𝗗 𝗜𝗡𝗙𝗢",
        "╰━━━━━━━━━━━━━━━━━━━━╯",
        "✨ `『 ✦ ✦ ✦ 』` *𝗣𝗥𝗢𝗙𝗜𝗟𝗘 𝗟𝗢𝗖𝗞𝗘𝗗 & 𝗩𝗘𝗥𝗜𝗙𝗜𝗘𝗗*",
        "",
        f"👤 𝗡𝗮𝗺𝗲 : `{m['nickname']}`",
        f"❤️ 𝗟𝗶𝗸𝗲𝘀 : `{likes_disp}`",
        f"⭐ 𝗟𝗲𝘃𝗲𝗹 : `{m['level']}`",
        f"✨ 𝗘𝗫𝗣 : `{m['exp']}`",
        f"🕒 𝗟𝗮𝘀𝘁 𝗟𝗼𝗴𝗶𝗻 : `{m['last_login']}`",
        f"🆔 𝗨𝗜𝗗 : `{m['uid']}`",
        f"🌍 𝗥𝗲𝗴𝗶𝗼𝗻 : `{m['region']}`",
        "",
        "━━━━━━━━━━━━━━━━━━━",
        "⚡ *𝗥𝗲𝗮𝗱𝘆 𝗳𝗼𝗿 𝗟𝗶𝗸𝗲𝘀 / 𝗚𝘂𝗶𝗹𝗱 𝗦𝗲𝗿𝘃𝗶𝗰𝗲*"
    ]
    return "\n".join(lines)


def format_styled_sent_like(uid, region, data):
    m = parse_like_api_metrics(uid, region, data)
    before_str = f"{m['before']:,}" if m['before'] is not None else "N/A"
    after_str = f"{m['after']:,}" if m['after'] is not None else "N/A"
    given_str = f"+{m['given']:,}" if m['given'] > 0 else "0"
    status_line = "✅ 𝗟𝗜𝗞𝗘𝗦 𝗦𝗘𝗡𝗧 𝗦𝗨𝗖𝗖𝗘𝗦𝗦𝗙𝗨𝗟𝗟𝗬!" if m['given'] > 0 else "⚠️ 𝗡𝗢 𝗡𝗘𝗪 𝗟𝗜𝗞𝗘𝗦 𝗔𝗗𝗗𝗘𝗗 (𝗠𝗔𝗫 / 𝗖𝗢𝗢𝗟𝗗𝗢𝗪𝗡)"

    lines = [
        "╭━━━━━━━━━━━━━━━━━━━━╮",
        "   ❤️ 𝗦𝗘𝗡𝗧 𝗟𝗜𝗞𝗘 𝗥𝗘𝗣𝗢𝗥𝗧",
        "╰━━━━━━━━━━━━━━━━━━━━╯",
        "",
        f"👤 𝗡𝗮𝗺𝗲 : `{m['nickname']}`",
        f"🆔 𝗨𝗜𝗗 : `{m['uid']}`",
        f"🌍 𝗥𝗲𝗴𝗶𝗼𝗻 : `{m['region']}`",
        f"⭐ 𝗟𝗲𝘃𝗲𝗹 : `{m['level']}`",
        "",
        f"🎁 𝗕𝗲𝗳𝗼𝗿𝗲 𝗟𝗶𝗸𝗲𝘀 : `{before_str}`",
        f"➕ 𝗟𝗶𝗸𝗲𝘀 𝗚𝗶𝘃𝗲𝗻 : `{given_str}`",
        f"💭 𝗔𝗳𝘁𝗲𝗿 𝗟𝗶𝗸𝗲𝘀 : `{after_str}`",
        "",
        "━━━━━━━━━━━━━━━━━━━",
        status_line,
        "━━━━━━━━━━━━━━━━━━━"
    ]
    return "\n".join(lines)


def get_left_channels(user_id):
    left = []
    for channel in bot_settings['requiredChannels']:
        try:
            member = bot.get_chat_member(channel, user_id)
            if member.status not in ['member', 'administrator', 'creator']:
                left.append(channel)
        except Exception:
            left.append(channel)
    return left


def check_membership(user_id):
    return len(get_left_channels(user_id)) == 0


def check_and_apply_referral_leave_penalty(referred_user_id):
    referred_user_id = int(referred_user_id)
    ref_usr = get_user(referred_user_id)
    referrer_id = ref_usr.get('referredBy')
    if not referrer_id:
        return False
    if ref_usr.get('referralPenaltyApplied'):
        return False

    left_channels = get_left_channels(referred_user_id)
    if len(left_channels) >= 2:
        ref_usr['referralPenaltyApplied'] = True
        referrer = get_user(referrer_id)
        cut_amount = int(ref_usr.get('referralBonusAwarded') or bot_settings['referralBonus'])
        referrer['balance'] = max(0, int(referrer.get('balance', 0)) - cut_amount)
        referrer['referrals'] = max(0, int(referrer.get('referrals', 0)) - 1)

        ref_display = f"@{ref_usr['username']}" if ref_usr.get('username') and ref_usr['username'] != 'None' else f"`{referred_user_id}`"
        try:
            bot.send_message(
                referrer_id,
                f"⚠️ *𝗥𝗲𝗳𝗲𝗿𝗿𝗮𝗹 𝗕𝗼𝗻𝘂𝘀 𝗖𝘂𝘁 𝗛𝗼 𝗚𝗮𝘆𝗮!* ✂️\n"
                f"━━━━━━━━━━━━━━━━━━━\n"
                f"👤 *𝗥𝗲𝗳𝗲𝗿𝗿𝗲𝗱 𝗨𝘀𝗲𝗿:* {ref_display} (`{referred_user_id}`)\n"
                f"📢 *𝗟𝗲𝗳𝘁 𝗖𝗵𝗮𝗻𝗻𝗲𝗹𝘀:* `{len(left_channels)}` ({', '.join(left_channels)})\n"
                f"💸 *𝗖𝘂𝘁 𝗔𝗺𝗼𝘂𝗻𝘁:* `Rs. {cut_amount}`\n"
                f"💼 *𝗡𝗲𝘄 𝗕𝗮𝗹𝗮𝗻𝗰𝗲:* `Rs. {referrer['balance']}`\n"
                f"━━━━━━━━━━━━━━━━━━━",
                parse_mode='Markdown'
            )
        except Exception:
            pass
        return True
    return False


def main_menu_keyboard(user_id):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.row('👍 𝟮𝟬 𝗟𝗜𝗞𝗘', '❤️ 𝗙𝗿𝗲𝗲 𝟮𝟮𝟬 𝗟𝗶𝗸𝗲𝘀')
    markup.row('💖 𝗕𝘂𝘆 𝗟𝗶𝗸𝗲 / 𝗣𝗹𝗮𝗻𝘀', '🏰 𝗚𝘂𝗶𝗹𝗱 𝗚𝗹𝗼𝗿𝘆')
    markup.row('🔍 𝗜𝗗 𝗜𝗻𝗳𝗼', '📦 𝗔𝗰𝘁𝗶𝘃𝗲 𝗣𝗹𝗮𝗻')
    markup.row('🎁 𝗗𝗮𝗶𝗹𝘆 𝗕𝗼𝗻𝘂𝘀', '💳 𝗔𝗱𝗱 𝗠𝗼𝗻𝗲𝘆 (𝗨𝗣𝗜)')
    markup.row('🛒 𝗖𝗖 𝗦𝘁𝗼𝗿𝗲', '🎁 𝗥𝗲𝗲𝗱𝗲𝗺 𝗖𝗼𝗱𝗲')
    markup.row('🎁 𝗥𝗲𝗳𝗲𝗿 & 𝗘𝗮𝗿𝗻', '👤 𝗨𝘀𝗲𝗿 𝗗𝗮𝘁𝗮')
    markup.row('📞 𝗖𝗼𝗻𝘁𝗮𝗰𝘁 𝗔𝗱𝗺𝗶𝗻')
    if is_admin(user_id):
        markup.row('👑 𝗔𝗱𝗺𝗶𝗻 𝗣𝗮𝗻𝗲𝗹')
    return markup


def activate_user_plan(
    cust_id,
    target_uid,
    plan_name,
    total_likes_target,
    days=None,
    daily_cap=None,
    price_paid=0,
    username='None',
    region='ind',
    send_initial_like=True,
    now_dt=None,
    is_demo=False,
    fetch_uid_info_only=False
):
    cust_id = int(cust_id)
    total_likes_target = max(1, int(total_likes_target))
    now = now_dt or now_ist()

    if days is not None:
        expiry = now + datetime.timedelta(days=max(1, int(days)))
        expiry_str = expiry.strftime('%Y-%m-%d %H:%M:%S')
    else:
        expiry = None
        expiry_str = 'No Expiry (Jab tak pura like nahi milta)'

    usr = get_user(cust_id)

    delivered_real = 0
    player_name = "Unknown"
    player_level = "N/A"
    player_region = str(region).upper()
    likes_before_val = None
    likes_after_val = None
    api_status_text = "Pending"
    refunded_amount = 0

    try:
        if fetch_uid_info_only and not send_initial_like:
            try:
                api_data = call_info_api(target_uid, region=region, timeout=25)
            except Exception:
                api_data = call_like_api(target_uid, region=region, timeout=25)
        else:
            api_data = call_like_api(target_uid, region=region, timeout=25)

        m = parse_like_api_metrics(target_uid, region, api_data)
        player_name = m['nickname']
        player_level = m['level']
        player_region = m['region']
        likes_before_val = m['before']
        likes_after_val = m['after']

        if send_initial_like and not fetch_uid_info_only:
            real_given = max(0, int(m['given']))
            delivered_real = min(total_likes_target, real_given)
            api_status_text = f"+{real_given} Real Likes"

            # Demo plan refund when likes received < 10
            if is_demo and real_given < 10 and price_paid > 0:
                usr['balance'] += price_paid
                refunded_amount = price_paid
                api_status_text = f"+{real_given} Likes (<10) -> Rs. {refunded_amount} Refunded"
                sync_user_summary_from_plans(cust_id)
                return {
                    'expiry': expiry,
                    'total_likes': total_likes_target,
                    'delivered_real': delivered_real,
                    'remaining_likes': total_likes_target,
                    'api_status_text': api_status_text,
                    'player_name': player_name,
                    'player_level': player_level,
                    'player_region': player_region,
                    'likes_before': likes_before_val,
                    'likes_after': likes_after_val,
                    'completed': True,
                    'refunded_amount': refunded_amount
                }
        else:
            api_status_text = "UID Verified"
    except Exception:
        raise RuntimeError("UID galat hai ya API response nahi de rahi.")

    remaining_likes = max(0, total_likes_target - delivered_real)
    today_str = now.strftime('%Y-%m-%d')

    if delivered_real > 0:
        usr['history'].append({'date': today_str, 'delivered': delivered_real, 'uid': str(target_uid), 'plan': plan_name})
        if len(usr['history']) > 15:
            usr['history'].pop(0)

    is_completed = remaining_likes <= 0
    plan_entry = {
        'plan_id': f"PLN_{int(now.timestamp())}_{random.randint(100, 999)}",
        'uid': str(target_uid),
        'region': player_region,
        'plan': plan_name,
        'days': int(days) if days is not None else None,
        'daily_cap': int(daily_cap) if daily_cap is not None else None,
        'total_likes': total_likes_target,
        'delivered_total': delivered_real,
        'start_date': now,
        'expiry': expiry,
        'last_fixed_run_date': today_str if (send_initial_like and not fetch_uid_info_only) else None,
        'last_custom_run_key': None,
        'player_name': player_name,
        'player_level': player_level,
        'likes_before': likes_before_val,
        'likes_after': likes_after_val,
        'telegram_id': cust_id,
        'username': username or 'None',
        'price_paid': price_paid,
        'status': 'Completed' if is_completed else 'Active'
    }

    plans_list = get_user_plans(cust_id)
    plans_list.append(plan_entry)
    sync_user_summary_from_plans(cust_id)

    return {
        'expiry': expiry,
        'total_likes': total_likes_target,
        'delivered_real': delivered_real,
        'remaining_likes': remaining_likes,
        'api_status_text': api_status_text,
        'player_name': player_name,
        'player_level': player_level,
        'player_region': player_region,
        'likes_before': likes_before_val,
        'likes_after': likes_after_val,
        'completed': is_completed,
        'refunded_amount': refunded_amount
    }


def cancel_user_plan(target_user_id):
    target_user_id = int(target_user_id)
    plans_list = get_user_plans(target_user_id)
    removed_plans = [p for p in plans_list if p.get('status') == 'Active']
    for p in removed_plans:
        p['status'] = 'Cancelled'
    usr = get_user(target_user_id)
    prev_plan_name = removed_plans[0]['plan'] if removed_plans else usr.get('activePlan', 'None')
    uids = ", ".join(sorted({p.get('uid', 'N/A') for p in removed_plans})) if removed_plans else 'N/A'
    usr['activePlan'] = 'Cancelled'
    usr['planExpiry'] = 'Cancelled'
    return {
        'removed': len(removed_plans) > 0,
        'count': len(removed_plans),
        'plan_name': prev_plan_name,
        'uid': uids
    }


@bot.message_handler(commands=['start'])
def start_command(message):
    send_auto_reaction(message)
    user_id = message.from_user.id
    user = get_user(user_id)
    if message.from_user.username:
        user['username'] = message.from_user.username

    args = message.text.split()
    if len(args) > 1:
        payload = args[1]
        try:
            referrer_id = int(payload)
            if referrer_id in users and not user['referred'] and referrer_id != user_id:
                user['referred'] = True
                user['referredBy'] = referrer_id
                bonus_val = int(bot_settings['referralBonus'])
                user['referralBonusAwarded'] = bonus_val
                referrer = get_user(referrer_id)
                referrer['referrals'] += 1
                referrer['balance'] += bonus_val
                bot.send_message(
                    referrer_id,
                    f"🎉 *𝗡𝗮𝘆𝗮 𝗥𝗲𝗳𝗲𝗿𝗿𝗮𝗹 𝗠𝗶𝗹𝗮!* ✨\n\n💰 *Bonus Added:* Rs. {bonus_val}",
                    parse_mode='Markdown'
                )
        except ValueError:
            pass

    if not is_admin(user_id) and not check_membership(user_id):
        markup = types.InlineKeyboardMarkup()
        for ch in bot_settings['requiredChannels']:
            clean_ch = ch.lstrip('@')
            url = f"https://t.me/{clean_ch}"
            markup.add(types.InlineKeyboardButton(f"📢 𝗝𝗼𝗶𝗻 {ch}", url=url))
        markup.add(types.InlineKeyboardButton("🔄 𝗠𝗮𝗶𝗻 𝗖𝗵𝗲𝗰𝗸 𝗞𝗮𝗿 𝗟𝗶𝘆𝗮", callback_data='verify_join'))
        bot.send_message(
            user_id,
            "⚠️ *𝗣𝗲𝗵𝗹𝗲 𝗛𝗮𝗺𝗮𝗿𝗲 𝗦𝗮𝗯𝗵𝗶 𝗖𝗵𝗮𝗻𝗻𝗲𝗹𝘀 𝗝𝗼𝗶𝗻 𝗞𝗮𝗿𝗲𝗶𝗻!* 📢\n\n𝗕𝗼𝘁 𝘂𝘀𝗲 𝗸𝗮𝗿𝗻𝗲 𝗸𝗲 𝗹𝗶𝘆𝗲 𝘀𝗮𝗯𝗵𝗶 𝗰𝗵𝗮𝗻𝗻𝗲𝗹𝘀 𝗷𝗼𝗶𝗻 𝗸𝗮𝗿𝗻𝗮 𝘇𝗮𝗿𝗼𝗼𝗿𝗶 𝗵𝗮𝗶.",
            parse_mode='Markdown',
            reply_markup=markup
        )
        return

    send_dashboard(message, user_id)


@bot.callback_query_handler(func=lambda call: call.data == 'verify_join')
def verify_join_callback(call):
    user_id = call.from_user.id
    if call.from_user.username:
        get_user(user_id)['username'] = call.from_user.username

    if check_membership(user_id):
        try:
            bot.delete_message(call.message.chat.id, call.message.message_id)
        except Exception:
            pass
        send_dashboard(call.message, user_id)
    else:
        bot.answer_callback_query(call.id, "❌ 𝗔𝗮𝗽𝗻𝗲 𝗮𝗯𝗵𝗶 𝘁𝗮𝗸 𝘀𝗮𝗯𝗵𝗶 𝗰𝗵𝗮𝗻𝗻𝗲𝗹𝘀 𝗷𝗼𝗶𝗻 𝗡𝗮𝗵𝗶 𝗞𝗶𝘆𝗮!", show_alert=True)


def send_dashboard(message, user_id):
    user = get_user(user_id)
    sync_user_summary_from_plans(user_id)

    if not user.get('notifiedAdmin', False):
        user['notifiedAdmin'] = True
        try:
            first_name = message.from_user.first_name or 'User'
            username = f"@{message.from_user.username}" if message.from_user.username else 'None'
            bot.send_message(
                ADMIN_ID,
                f"🚨 *𝗡𝗮𝘆𝗮 𝗕𝗮𝗻𝗱𝗮 𝗕𝗼𝘁 𝗠𝗲 𝗔𝗮𝘆𝗮 𝗛𝗮𝗶!* 🔥\n\n"
                f"👤 *𝗡𝗮𝗺𝗲:* {first_name}\n"
                f"🆔 *𝗨𝘀𝗲𝗿 𝗜𝗗:* `{user_id}`\n"
                f"🔗 *𝗨𝘀𝗲𝗿𝗻𝗮𝗺𝗲:* {username}",
                parse_mode='Markdown'
            )
        except Exception:
            pass

    chat_id = message.chat.id if hasattr(message, 'chat') else message
    bal_disp = "♾️ 𝗨𝗻𝗹𝗶𝗺𝗶𝘁𝗲𝗱 (𝗔𝗱𝗺𝗶𝗻)" if is_admin(user_id) else f"Rs. {user['balance']}"
    active_cnt = len(get_active_user_plans(user_id))
    active_disp = f"{active_cnt} Active Plan(s)" if active_cnt > 0 else user['activePlan']
    text = (
        f"⚡ *𝗙𝗫 𝗟𝗜𝗞𝗘𝗦 & 𝗣𝗔𝗡𝗘𝗟 𝗕𝗢𝗧* ⚡🔥\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
        f"👤 *𝗨𝘀𝗲𝗿 𝗜𝗗:* `{user_id}`\n"
        f"💰 *𝗕𝗮𝗹𝗮𝗻𝗰𝗲:* `{bal_disp}`\n"
        f"📦 *𝗔𝗰𝘁𝗶𝘃𝗲 𝗣𝗹𝗮𝗻:* {active_disp}\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
        f"👇 𝗡𝗲𝗲𝗰𝗵𝗲 𝗱𝗶𝘆𝗲 𝗴𝗮𝘆𝗲 𝗯𝘂𝘁𝘁𝗼𝗻𝘀 𝘀𝗲 𝗼𝗽𝘁𝗶𝗼𝗻 𝗰𝗵𝘂𝗻𝗲𝗶𝗻: 🚀"
    )
    send_gif_if_exists(chat_id, 'welcome', caption=text, reply_markup=main_menu_keyboard(user_id))


def execute_api_like_run_for_plan(cust_id, plan_idx, now, trigger_mode="fixed", custom_hhmm=None):
    with scheduler_lock:
        plans_list = get_user_plans(cust_id)
        if plan_idx < 0 or plan_idx >= len(plans_list):
            return
        p = plans_list[plan_idx]
        if p.get('status') != 'Active':
            return

        remaining_before = max(0, int(p['total_likes']) - int(p.get('delivered_total', 0)))
        if remaining_before <= 0:
            p['status'] = 'Completed'
            sync_user_summary_from_plans(cust_id)
            return

        if p.get('days') is not None and p.get('expiry') and now >= p['expiry']:
            p['status'] = 'Expired'
            sync_user_summary_from_plans(cust_id)
            return

        today_str = now.date().isoformat()
        if trigger_mode == "fixed":
            if p.get('last_fixed_run_date') == today_str:
                return
            p['last_fixed_run_date'] = today_str
        else:
            run_key = f"{today_str}_{custom_hhmm}"
            if p.get('last_custom_run_key') == run_key:
                return
            p['last_custom_run_key'] = run_key

        uid = p['uid']
        region = p.get('region', 'ind').lower()
        real_given = 0
        before_val = p.get('likes_after') if p.get('likes_after') is not None else p.get('likes_before')
        after_val = before_val
        player_name = p.get('player_name', 'Unknown')

        try:
            api_data = call_like_api(uid, region=region, timeout=25)
            m = parse_like_api_metrics(uid, region, api_data)
            player_name = m['nickname'] or player_name
            if m['before'] is not None:
                before_val = m['before']
            if m['after'] is not None:
                after_val = m['after']
            real_given = max(0, int(m['given']))
        except Exception:
            real_given = 0

        counted_likes = min(remaining_before, real_given)
        p['player_name'] = player_name
        p['likes_before'] = before_val
        p['likes_after'] = after_val
        p['delivered_total'] = int(p.get('delivered_total', 0)) + counted_likes

        remaining_after = max(0, int(p['total_likes']) - int(p.get('delivered_total')))
        if remaining_after <= 0:
            p['status'] = 'Completed'
        sync_user_summary_from_plans(cust_id)

        usr = get_user(cust_id)
        usr['history'].append({'date': today_str, 'delivered': counted_likes, 'uid': str(uid), 'plan': p['plan']})
        if len(usr['history']) > 15:
            usr['history'].pop(0)

        next_run_dt = (now + datetime.timedelta(days=1)).replace(hour=5, minute=0, second=0, microsecond=0)
        next_run_str = next_run_dt.strftime('%d %b %Y, %I:%M %p IST')

        prev_str = f"{before_val:,}" if isinstance(before_val, int) else "N/A"
        final_str = f"{after_val:,}" if isinstance(after_val, int) else "N/A"
        status_footer = (
            "⚡ Yᴏᴜʀ AᴜᴛᴏLɪᴋᴇꜱ Sᴜʙsᴄʀɪᴘᴛɪᴏɴ Iꜱ Aᴄᴛɪᴠᴇ."
            if p['status'] == 'Active'
            else "✅ Yᴏᴜʀ AᴜᴛᴏLɪᴋᴇꜱ Pʟᴀɴ Iꜱ Cᴏᴍᴘʟᴇᴛᴇᴅ."
        )

        report_msg = (
            "♥️ AᴜᴛᴏLɪᴋᴇꜱ Dᴀɪʟʏ Rᴜɴ Cᴏᴍᴘʟᴇᴛᴇᴅ\n\n"
            f"📦 Pʟᴀɴ: {p['plan']}\n"
            f"💐 Nᴀᴍᴇ: {player_name}\n"
            f"👁 Uɪᴅ: {uid}\n"
            f"🆔 Rᴇɢɪᴏɴ: {region.upper()}\n\n"
            f"🎁 Pʀᴇᴠɪᴏᴜs Lɪᴋᴇs: {prev_str}\n"
            f"➕ Lɪᴋᴇs Aᴅᴅᴇᴅ: {counted_likes:,}\n"
            f"💭 Fɪɴᴀʟ Lɪᴋᴇs: {final_str}\n"
            f"❤️ Lɪᴋᴇs Rᴇᴍᴀɪɴɪɴɢ: {remaining_after:,}\n\n"
            f"⏰ Nᴇxᴛ Rᴜɴ: {next_run_str}\n\n"
            f"{status_footer}"
        )
        send_gif_if_exists(cust_id, 'report', caption=report_msg)

        try:
            u_handle = f"@{p['username']}" if p.get('username') and p.get('username') != 'None' else 'None'
            run_tag = "05:00 AM Daily Run" if trigger_mode == "fixed" else f"Custom Run ({custom_hhmm})"
            admin_report = (
                f"⏰ *𝗔𝘂𝘁𝗼𝗟𝗶𝗸𝗲𝘀 𝗥𝘂𝗻 𝗨𝗽𝗱𝗮𝘁𝗲 ({run_tag})* 📊\n"
                f"━━━━━━━━━━━━━━━━━━━\n"
                f"👤 *𝗨𝘀𝗲𝗿 𝗜𝗗:* `{cust_id}` ({u_handle})\n"
                f"🎮 *𝗙𝗙 𝗨𝗜𝗗:* `{uid}` (`{player_name}`)\n"
                f"📦 *𝗣𝗹𝗮𝗻:* *{p['plan']}*\n"
                f"➕ *𝗟𝗶𝗸𝗲𝘀 𝗚𝗶𝘃𝗲𝗻 (𝗔𝗣𝗜):* `+{real_given:,}`\n"
                f"❤️ *𝗖𝗼𝘂𝗻𝘁𝗲𝗱 / 𝗥𝗲𝗺𝗮𝗶𝗻𝗶𝗻𝗴:* `{counted_likes:,}` / `{remaining_after:,}`\n"
                f"📌 *𝗣𝗹𝗮𝗻 𝗦𝘁𝗮𝘁𝘂𝘀:* `{p['status']}`\n"
                f"━━━━━━━━━━━━━━━━━━━"
            )
            bot.send_message(ADMIN_ID, admin_report, parse_mode='Markdown')
        except Exception:
            pass


def referral_leave_monitor_loop():
    while True:
        try:
            for uid, udata in list(users.items()):
                if udata.get('referredBy') and not udata.get('referralPenaltyApplied'):
                    check_and_apply_referral_leave_penalty(uid)
        except Exception:
            pass
        time.sleep(60)


def auto_like_scheduler_loop():
    while True:
        now = now_ist()
        current_hhmm = now.strftime('%H:%M')
        custom_hhmm = bot_settings.get('customAutoRunTime')

        if current_hhmm == "05:00":
            for cust_id in list(plan_progress.keys()):
                plans_list = get_user_plans(cust_id)
                for idx, p in enumerate(plans_list):
                    if p.get('status') == 'Active':
                        execute_api_like_run_for_plan(cust_id, idx, now, trigger_mode="fixed")

        if custom_hhmm and current_hhmm == custom_hhmm:
            for cust_id in list(plan_progress.keys()):
                plans_list = get_user_plans(cust_id)
                for idx, p in enumerate(plans_list):
                    if p.get('status') == 'Active':
                        execute_api_like_run_for_plan(cust_id, idx, now, trigger_mode="custom", custom_hhmm=custom_hhmm)

        time.sleep(15)


def html_escape(value):
    return html.escape(str(value), quote=True)


def run_daily_bonus_animation(user_id):
    today_str = now_ist().date().isoformat()
    usr = get_user(user_id)

    if usr.get('lastDailyBonusDate') == today_str:
        bot.send_message(
            user_id,
            "⏳ *𝗗𝗮𝗶𝗹𝘆 𝗕𝗼𝗻𝘂𝘀 𝗔𝗮𝗷 𝗞𝗲 𝗟𝗶𝘆𝗲 𝗖𝗹𝗮𝗶𝗺 𝗛𝗼 𝗖𝗵𝘂𝗸𝗮 𝗛𝗮𝗶!* \n\n𝗔𝗮𝗽 𝗮𝗴𝗹𝗮 𝗯𝗼𝗻𝘂𝘀 *𝗞𝗮𝗹* 𝗹𝗲 𝘀𝗮𝗸𝘁𝗲 𝗵𝗮𝗶𝗻.",
            parse_mode='Markdown'
        )
        return

    anim_msg = bot.send_message(
        user_id,
        "✨ *𝗗𝗔𝗜𝗟𝗬 𝗕𝗢𝗡𝗨𝗦 𝗦𝗣𝗜𝗡 / 𝗨𝗡𝗟𝗢𝗖𝗞* ✨\n\n🎰 `『 ● ○ ○ 』` 𝗟𝘂𝗰𝗸 𝗰𝗵𝗲𝗰𝗸 𝗵𝗼 𝗿𝗮𝗵𝗮 𝗵𝗮𝗶...",
        parse_mode='Markdown'
    )
    frames = [
        "✨ *𝗗𝗔𝗜𝗟𝗬 𝗕𝗢𝗡𝗨𝗦 𝗦𝗣𝗜𝗡 / 𝗨𝗡𝗟𝗢𝗖𝗞* ✨\n\n🎰 `『 ✦ ● ○ 』` 𝗕𝗼𝗻𝘂𝘀 𝗱𝗵𝗼𝗼𝗻𝗱𝗮 𝗷𝗮 𝗿𝗮𝗵𝗮 𝗵𝗮𝗶...",
        "✨ *𝗗𝗔𝗜𝗟𝗬 𝗕𝗢𝗡𝗨𝗦 𝗦𝗣𝗜𝗡 / 𝗨𝗡𝗟𝗢𝗖𝗞* ✨\n\n🎰 `『 ✦ ✦ ✦ 』` 𝗕𝗼𝗻𝘂𝘀 𝗺𝗶𝗹 𝗴𝗮𝘆𝗮!"
    ]
    for fr in frames:
        time.sleep(0.25)
        try:
            bot.edit_message_text(fr, user_id, anim_msg.message_id, parse_mode='Markdown')
        except Exception:
            pass

    bonus_amt = random.choices([1, 2, 3], weights=[75, 17, 8], k=1)[0]
    usr['lastDailyBonusDate'] = today_str
    usr['balance'] += bonus_amt

    final_txt = (
        f"╭━━━━━━━━━━━━━━━━━━━━╮\n"
        f"   🎁 𝗗𝗔𝗜𝗟𝗬 𝗕𝗢𝗡𝗨𝗦 𝗖𝗟𝗔𝗜𝗠𝗘𝗗\n"
        f"╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
        f"🎉 𝗔𝗮𝗽𝗸𝗼 𝗠𝗶𝗹𝗮 : `Rs. {bonus_amt}`\n"
        f"💼 𝗡𝗲𝘄 𝗕𝗮𝗹𝗮𝗻𝗰𝗲 : `Rs. {usr['balance']}`\n"
        f"📅 𝗔𝗴𝗹𝗮 𝗕𝗼𝗻𝘂𝘀 : `𝗞𝗮𝗹 𝗺𝗶𝗹𝗲𝗴𝗮`\n"
        f"━━━━━━━━━━━━━━━━━━━"
    )
    try:
        bot.edit_message_text(final_txt, user_id, anim_msg.message_id, parse_mode='Markdown')
    except Exception:
        bot.send_message(user_id, final_txt, parse_mode='Markdown')


def is_free_220_window_open(now_dt=None):
    """Free 220 Likes window is strictly 03:00 AM to 04:00 AM IST."""
    now = now_dt or now_ist()
    return now.hour == 3


@bot.message_handler(content_types=['text', 'photo', 'video', 'document', 'audio', 'voice', 'sticker', 'animation'])
def handle_all_messages(message):
    global LIKE_API_URL, INFO_API_URL, GUILD_INFO_API_URL
    send_auto_reaction(message)

    if message.content_type != 'text':
        return

    user_id = message.from_user.id
    text = message.text or ""

    user = get_user(user_id)
    if message.from_user.username:
        user['username'] = message.from_user.username

    if not is_admin(user_id) and user.get('referredBy') and not user.get('referralPenaltyApplied'):
        check_and_apply_referral_leave_penalty(user_id)

    menu_button_map = {label: key for key, label in BUTTON_KEYS}
    menu_buttons = list(menu_button_map.keys()) + ['👑 𝗔𝗱𝗺𝗶𝗻 𝗣𝗮𝗻𝗲𝗹']

    if text in menu_buttons:
        pending_state.pop(user_id, None)
        pending_uid.pop(user_id, None)
        pending_guild_order.pop(user_id, None)
        btn_key = menu_button_map.get(text)
        if btn_key and not is_admin(user_id):
            disabled, reason = is_button_disabled(btn_key)
            if disabled:
                notify_button_disabled(user_id, text, reason)
                return
        play_2s_button_animation(user_id, "⚡ 𝗣𝗿𝗼𝗰𝗲𝘀𝘀𝗶𝗻𝗴...")

    state = pending_state.get(user_id)

    # ---------------- 20 LIKE MENU ----------------
    if text == '👍 𝟮𝟬 𝗟𝗜𝗞𝗘':
        if not is_admin(user_id) and is_daily_like_limit_reached():
            bot.send_message(user_id, DAILY_LIMIT_EXHAUSTED_MSG, parse_mode='Markdown')
            return
        plan5_price = int(bot_settings.get('like20Plan5Price', 5))
        req_refs = int(bot_settings.get('like20RefTarget', 10))
        ref_likes = int(bot_settings.get('like20RefLikes', 1000))
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton(f"⚡ 𝗥𝘀. {plan5_price} 𝗜𝗻𝘀𝘁𝗮𝗻𝘁 𝗟𝗶𝗸𝗲 𝗣𝗹𝗮𝗻 (𝟭/𝗗𝗮𝘆)", callback_data='like20_plan_5'))
        markup.add(types.InlineKeyboardButton(f"🔓 {req_refs} 𝗥𝗲𝗳𝗲𝗿 𝗨𝗻𝗹𝗼𝗰𝗸 ({ref_likes:,} 𝗟𝗶𝗸𝗲𝘀)", callback_data='like20_plan_ref'))
        bot.send_message(
            user_id,
            f"╭━━━━━━━━━━━━━━━━━━━━╮\n"
            f"   👍 𝟮𝟬 𝗟𝗜𝗞𝗘 𝗣𝗟𝗔𝗡𝗦\n"
            f"╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
            f"1️⃣ *𝗥𝘀. {plan5_price} 𝗣𝗹𝗮𝗻 (𝗜𝗻𝘀𝘁𝗮𝗻𝘁 𝗟𝗶𝗸𝗲)*\n"
            f"   • 𝗦𝗶𝗿𝗳 `Rs. {plan5_price}` 𝗺𝗲 𝗨𝗜𝗗 𝗱𝗮𝗮𝗹𝘁𝗲 𝗵𝗶 𝗱𝗶𝗿𝗲𝗰𝘁 𝗹𝗶𝗸𝗲 𝗷𝗮𝘆𝗲𝗴𝗮 ⚡\n"
            f"   • 𝟭 𝗱𝗶𝗻 𝗺𝗲𝗶𝗻 𝘀𝗶𝗿𝗳 `1` 𝗯𝗮𝗮𝗿 𝗹𝗲 𝘀𝗮𝗸𝘁𝗲 𝗵𝗮𝗶𝗻 📅\n\n"
            f"2️⃣ *{req_refs} 𝗥𝗲𝗳𝗲𝗿 𝗨𝗻𝗹𝗼𝗰𝗸 𝗣𝗹𝗮𝗻 ({ref_likes:,} 𝗟𝗶𝗸𝗲𝘀)*\n"
            f"   • `{req_refs}` 𝗿𝗲𝗳𝗲𝗿 𝗽𝘂𝗿𝗲 𝗵𝗼𝘁𝗲 𝗵𝗶 𝘂𝗻𝗹𝗼𝗰𝗸 𝗵𝗼𝗴𝗮 🔓\n"
            f"   • `{ref_likes:,}` 𝗹𝗶𝗸𝗲𝘀 𝗸𝗮 𝗿𝗲𝗺𝗮𝗶𝗻𝗶𝗻𝗴 𝗺𝗶𝗹𝗲𝗴𝗮 (𝗷𝗮𝗯 𝘁𝗮𝗸 𝗽𝘂𝗿𝗮 𝗻𝗮𝗵𝗶 𝗵𝗼𝘁𝗮 𝘁𝗮𝗯 𝘁𝗮𝗸 𝗹𝗶𝗸𝗲 𝗺𝗶𝗹𝗲𝗴𝗮) ❤️\n"
            f"   • 𝗔𝗮𝗽𝗸𝗲 𝗥𝗲𝗳𝗲𝗿𝗿𝗮𝗹𝘀: `{user['referrals']}/{req_refs}`\n\n"
            f"━━━━━━━━━━━━━━━━━━━\n"
            f"👇 𝗔𝗽𝗻𝗮 𝗽𝗹𝗮𝗻 𝘀𝗲𝗹𝗲𝗰𝘁 𝗸𝗮𝗿𝗲𝗶𝗻:",
            parse_mode='Markdown',
            reply_markup=markup
        )
        return

    if isinstance(state, dict) and state.get('step') == 'WAITING_FOR_LIKE20_5RS_UID':
        pending_state.pop(user_id, None)
        now = now_ist()
        today_str = now.date().isoformat()
        if not is_admin(user_id) and is_daily_like_limit_reached(now):
            bot.send_message(user_id, DAILY_LIMIT_EXHAUSTED_MSG, parse_mode='Markdown')
            return
        if not is_admin(user_id) and user.get('lastLike20Plan5Date') == today_str:
            bot.send_message(
                user_id,
                "⏳ *𝗔𝗮𝗽 𝗶𝘀 𝗽𝗹𝗮𝗻 𝗸𝗼 𝗮𝗮𝗷 𝟭 𝗯𝗮𝗮𝗿 𝗹𝗲 𝗰𝗵𝘂𝗸𝗲 𝗵𝗮𝗶𝗻!*\n\n𝗬𝗲 𝗽𝗹𝗮𝗻 𝟭 𝗱𝗶𝗻 𝗺𝗲𝗶𝗻 𝘀𝗶𝗿𝗳 `1` 𝗯𝗮𝗮𝗿 𝗵𝗶 𝗹𝗲 𝘀𝗮𝗸𝘁𝗲 𝗵𝗮𝗶𝗻. 𝗔𝗯 *𝗞𝗮𝗹* 𝗱𝗼𝗯𝗮𝗿𝗮 𝗹𝗲 𝘀𝗮𝗸𝘁𝗲 𝗵𝗮𝗶𝗻!",
                parse_mode='Markdown'
            )
            return

        parts = text.strip().split()
        if not parts or not parts[0].isdigit():
            bot.send_message(user_id, "❌ *𝗨𝗜𝗗 𝗴𝗮𝗹𝗮𝘁 𝗵𝗮𝗶!* 𝗨𝗜𝗗 𝘀𝗶𝗿𝗳 𝗻𝘂𝗺𝗯𝗲𝗿𝘀 𝗺𝗲𝗶𝗻 𝗵𝗼𝗻𝗮 𝗰𝗵𝗮𝗵𝗶𝘆𝗲.", parse_mode='Markdown')
            return

        plan5_price = int(bot_settings.get('like20Plan5Price', 5))
        if not is_admin(user_id) and user['balance'] < plan5_price:
            bot.send_message(user_id, f"❌ *𝗟𝗼𝘄 𝗕𝗮𝗹𝗮𝗻𝗰𝗲!* 𝗜𝘀 𝗽𝗹𝗮𝗻 𝗸𝗲 𝗹𝗶𝘆𝗲 `Rs. {plan5_price}` 𝗰𝗵𝗮𝗵𝗶𝘆𝗲.", parse_mode='Markdown')
            return

        target_uid = parts[0]
        region = parts[1].lower() if len(parts) > 1 else "ind"
        paid_amt = 0 if is_admin(user_id) else plan5_price
        if paid_amt > 0:
            user['balance'] -= paid_amt

        load_msg = bot.send_message(user_id, f"⏳ *𝗥𝘀. {plan5_price} 𝗣𝗹𝗮𝗻: 𝗨𝗜𝗗 𝗽𝗮𝗿 𝗹𝗶𝗸𝗲 𝗯𝗵𝗲𝗷𝗮 𝗷𝗮 𝗿𝗮𝗵𝗮 𝗵𝗮𝗶...*", parse_mode='Markdown')
        try:
            api_res = call_like_api(target_uid, region=region, timeout=25)
            user['lastLike20Plan5Date'] = today_str
            if not is_admin(user_id):
                increment_daily_like_usage(now)
            formatted_res = format_styled_sent_like(target_uid, region, api_res)
            bal_disp = "♾️ Unlimited (Admin)" if is_admin(user_id) else f"Rs. {user['balance']}"
            final_msg = f"{formatted_res}\n💰 𝗣𝗮𝗶𝗱 : `Rs. {paid_amt}`\n💼 𝗥𝗲𝗺𝗮𝗶𝗻𝗶𝗻𝗴 𝗕𝗮𝗹𝗮𝗻𝗰𝗲 : `{bal_disp}`"
            bot.edit_message_text(final_msg, user_id, load_msg.message_id, parse_mode='Markdown')
        except Exception:
            if paid_amt > 0:
                user['balance'] += paid_amt
            bot.edit_message_text(
                f"❌ *𝗨𝗜𝗗 𝗴𝗮𝗹𝗮𝘁 𝗵𝗮𝗶 𝘆𝗮 𝗔𝗣𝗜 𝗿𝗲𝘀𝗽𝗼𝗻𝘀𝗲 𝗻𝗮𝗵𝗶 𝗱𝗲 𝗿𝗮𝗵𝗶!* 𝗔𝗮𝗽𝗸𝗲 `Rs. {plan5_price}` 𝘄𝗮𝗽𝗮𝘀 𝘄𝗮𝗹𝗹𝗲𝘁 𝗺𝗲 𝗮𝗱𝗱 𝗸𝗮𝗿 𝗱𝗶𝘆𝗲 𝗴𝗮𝘆𝗲 𝗵𝗮𝗶𝗻.",
                user_id, load_msg.message_id, parse_mode='Markdown'
            )
        return

    # ---------------- FREE 220 LIKES (03:00 AM - 04:00 AM IST) ----------------
    if text == '❤️ 𝗙𝗿𝗲𝗲 𝟮𝟮𝟬 𝗟𝗶𝗸𝗲𝘀':
        now = now_ist()
        if not is_admin(user_id) and is_daily_like_limit_reached(now):
            bot.send_message(user_id, DAILY_LIMIT_EXHAUSTED_MSG, parse_mode='Markdown')
            return
        if not is_free_220_window_open(now):
            bot.send_message(
                user_id,
                "❤️ 220 Lɪᴋᴇꜱ\n\n"
                "⏰ Nᴏʀᴍᴀʟ Lɪᴋᴇꜱ Aʀᴇ Nᴏᴛ Aᴠᴀɪʟᴀʙʟᴇ Yᴇᴛ.\n\n"
                "⏰ Nᴏʀᴍᴀʟ Lɪᴋᴇꜱ Sᴛᴀʀᴛ Aᴛ 03:00 AM IST (03:00 AM - 04:00 AM)."
            )
            return

        today_str = now.date().isoformat()
        if not is_admin(user_id) and user.get('lastFree220Date') == today_str:
            bot.send_message(
                user_id,
                "⏳ *𝗔𝗮𝗷 𝗸𝗮 𝗙𝗿𝗲𝗲 𝟮𝟮𝟬 𝗟𝗶𝗸𝗲𝘀 𝗰𝗹𝗮𝗶𝗺 𝗵𝗼 𝗰𝗵𝘂𝗸𝗮 𝗵𝗮𝗶!*\n\n𝗔𝗮𝗽 𝟭 𝗱𝗶𝗻 𝗺𝗲𝗶𝗻 𝘀𝗶𝗿𝗳 `1` 𝗯𝗮𝗮𝗿 𝗹𝗲 𝘀𝗮𝗸𝘁𝗲 𝗵𝗮𝗶𝗻, 𝗮𝗯 *𝗞𝗮𝗹* 𝘀𝘂𝗯𝗮𝗵 `03:00 AM - 04:00 AM IST` 𝗺𝗲𝗶𝗻 𝗱𝗼𝗯𝗮𝗿𝗮 𝗹𝗲 𝘀𝗮𝗸𝘁𝗲 𝗵𝗮𝗶𝗻.",
                parse_mode='Markdown'
            )
            return

        pending_state[user_id] = {'step': 'WAITING_FOR_FREE_220_UID'}
        bot.send_message(
            user_id,
            "❤️ *𝗙𝗥𝗘𝗘 𝟮𝟮𝟬 𝗟𝗜𝗞𝗘𝗦* ⚡\n\n🎮 𝗔𝗽𝗻𝗮 **𝗙𝗿𝗲𝗲 𝗙𝗶𝗿𝗲 𝗨𝗜𝗗** 𝗯𝗵𝗲𝗷𝗲𝗶𝗻 (𝗷𝗮𝗶𝘀𝗲 `4232090116`):",
            parse_mode='Markdown'
        )
        return

    if isinstance(state, dict) and state.get('step') == 'WAITING_FOR_FREE_220_UID':
        pending_state.pop(user_id, None)
        now = now_ist()
        if not is_admin(user_id) and is_daily_like_limit_reached(now):
            bot.send_message(user_id, DAILY_LIMIT_EXHAUSTED_MSG, parse_mode='Markdown')
            return
        if not is_free_220_window_open(now) or (not is_admin(user_id) and user.get('lastFree220Date') == now.date().isoformat()):
            bot.send_message(
                user_id,
                "⏳ *𝗔𝗮𝗷 𝗸𝗮 𝗙𝗿𝗲𝗲 𝟮𝟮𝟬 𝗟𝗶𝗸𝗲𝘀 𝘄𝗶𝗻𝗱𝗼𝘄 𝗯𝗮𝗻𝗱 𝗵𝗮𝗶 𝘆𝗮 𝗮𝗮𝗽 𝗮𝗮𝗷 𝟭 𝗯𝗮𝗮𝗿 𝗰𝗹𝗮𝗶𝗺 𝗸𝗮𝗿 𝗰𝗵𝘂𝗸𝗲 𝗵𝗮𝗶𝗻!*\n\n𝗞𝗮𝗹 𝘀𝘂𝗯𝗮𝗵 `03:00 AM - 04:00 AM IST` 𝗺𝗲𝗶𝗻 𝗱𝗼𝗯𝗮𝗿𝗮 𝘁𝗿𝘆 𝗸𝗮𝗿𝗲𝗶𝗻.",
                parse_mode='Markdown'
            )
            return

        parts = text.strip().split()
        if not parts or not parts[0].isdigit():
            bot.send_message(user_id, "❌ *𝗨𝗜𝗗 𝗴𝗮𝗹𝗮𝘁 𝗵𝗮𝗶!* 𝗨𝗜𝗗 𝘀𝗶𝗿𝗳 𝗻𝘂𝗺𝗯𝗲𝗿𝘀 𝗺𝗲𝗶𝗻 𝗵𝗼𝗻𝗮 𝗰𝗵𝗮𝗵𝗶𝘆𝗲.", parse_mode='Markdown')
            return

        target_uid = parts[0]
        region = parts[1].lower() if len(parts) > 1 else "ind"
        load_msg = bot.send_message(user_id, "⏳ *𝗙𝗿𝗲𝗲 𝟮𝟮𝟬 𝗟𝗶𝗸𝗲𝘀 𝗯𝗵𝗲𝗷𝗲 𝗷𝗮 𝗿𝗮𝗵𝗲 𝗵𝗮𝗶𝗻, 𝗸𝗿𝗶𝗽𝘆𝗮 𝗶𝗻𝘁𝗲𝘇𝗮𝗿 𝗸𝗮𝗿𝗲𝗶𝗻...*", parse_mode='Markdown')

        try:
            api_res = call_like_api(target_uid, region=region, timeout=25)
            m = parse_like_api_metrics(target_uid, region, api_res)
        except Exception:
            try:
                bot.edit_message_text(
                    "❌ *𝗨𝗜𝗗 𝗴𝗮𝗹𝗮𝘁 𝗵𝗮𝗶 𝘆𝗮 𝗔𝗣𝗜 𝗿𝗲𝘀𝗽𝗼𝗻𝘀𝗲 𝗻𝗮𝗵𝗶 𝗱𝗲 𝗿𝗮𝗵𝗶!* 𝗞𝗿𝗶𝗽𝘆𝗮 𝘀𝗮𝗵𝗶 𝗙𝗿𝗲𝗲 𝗙𝗶𝗿𝗲 𝗨𝗜𝗗 𝗯𝗵𝗲𝗷𝗲𝗶𝗻.",
                    user_id, load_msg.message_id, parse_mode='Markdown'
                )
            except Exception:
                bot.send_message(user_id, "❌ *𝗨𝗜𝗗 𝗴𝗮𝗹𝗮𝘁 𝗵𝗮𝗶 𝘆𝗮 𝗔𝗣𝗜 𝗿𝗲𝘀𝗽𝗼𝗻𝘀𝗲 𝗻𝗮𝗵𝗶 𝗱𝗲 𝗿𝗮𝗵𝗶!*", parse_mode='Markdown')
            return

        user['lastFree220Date'] = now.date().isoformat()
        if not is_admin(user_id):
            increment_daily_like_usage(now)
        given_likes = max(0, int(m['given']))
        before_txt = f"{m['before']:,}" if isinstance(m['before'], int) else "N/A"
        after_txt = f"{m['after']:,}" if isinstance(m['after'], int) else "N/A"

        zero_like_note = ""
        if given_likes == 0:
            user['balance'] += 2
            zero_like_note = (
                "\n💸 *𝗔𝗣𝗜 𝘀𝗲 𝟬 𝗟𝗶𝗸𝗲𝘀 𝗺𝗶𝗹𝗻𝗲 𝗸𝗲 𝗸𝗮𝗿𝗮𝗻 𝗮𝗮𝗽𝗸𝗲 𝘄𝗮𝗹𝗹𝗲𝘁 𝗺𝗲𝗶𝗻 `Rs. 2` 𝗮𝗱𝗱 𝗸𝗮𝗿 𝗱𝗶𝘆𝗲 𝗴𝗮𝘆𝗲 𝗵𝗮𝗶𝗻!* 🎉\n"
                f"💼 *𝗡𝗲𝘄 𝗕𝗮𝗹𝗮𝗻𝗰𝗲:* `Rs. {user['balance']}`\n"
            )

        report_txt = (
            "╭━━━━━━━━━━━━━━━━━━━━╮\n"
            "   ✅ 𝗣𝗟𝗔𝗡 𝗢𝗥𝗗𝗘𝗥 𝗥𝗘𝗣𝗢𝗥𝗧\n"
            "╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
            f"👤 𝗡𝗮𝗺𝗲 : `{m['nickname']}`\n"
            f"⭐ 𝗟𝗲𝘃𝗲𝗹 : `{m['level']}`\n"
            f"🆔 𝗨𝗜𝗗 : `{m['uid']}`\n\n"
            f"🎁 𝗕𝗲𝗳𝗼𝗿𝗲 𝗟𝗶𝗸𝗲𝘀 : `{before_txt}`\n"
            f"💭 𝗔𝗳𝘁𝗲𝗿 𝗟𝗶𝗸𝗲𝘀 : `{after_txt}`\n"
            f"📡 𝗔𝗣𝗜 𝗥𝗲𝘀𝘂𝗹𝘁 : `+{given_likes} Likes`\n"
            f"{zero_like_note}"
            "━━━━━━━━━━━━━━━━━━━"
        )
        try:
            bot.edit_message_text(report_txt, user_id, load_msg.message_id, parse_mode='Markdown')
        except Exception:
            bot.send_message(user_id, report_txt, parse_mode='Markdown')
        return

    # ---------------- GUILD GLORY ----------------
    if text == '🏰 𝗚𝘂𝗶𝗹𝗱 𝗚𝗹𝗼𝗿𝘆':
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("🏰 𝗥𝘀. 𝟵𝟵 𝗚𝘂𝗶𝗹𝗱 𝗚𝗹𝗼𝗿𝘆 (𝟰 𝗕𝗼𝘁𝘀 | 𝟮,𝟱𝟯,𝟱𝟬𝟬)", callback_data='guild_plan_99'))
        markup.add(types.InlineKeyboardButton("👑 𝗥𝘀. 𝟭𝟰𝟵 𝗚𝘂𝗶𝗹𝗱 𝗚𝗹𝗼𝗿𝘆 (𝟳,𝟮𝟭,𝟵𝟬𝟬)", callback_data='guild_plan_149'))
        guild_txt = (
            "╭━━━━━━━━━━━━━━━━━━━━╮\n"
            "   🏰 𝗚𝗨𝗜𝗟𝗗 𝗚𝗟𝗢𝗥𝗬 𝗦𝗧𝗢𝗥𝗘\n"
            "╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
            "1️⃣ *𝗥𝘀. 𝟵𝟵 𝗚𝘂𝗶𝗹𝗱 𝗚𝗹𝗼𝗿𝘆 𝗣𝗹𝗮𝗻*\n"
            "   • 🤖 𝗕𝗼𝘁𝘀: `4 Bots`\n"
            "   • 🏆 𝗧𝗼𝘁𝗮𝗹 𝗚𝗹𝗼𝗿𝘆: `2,53,500`\n\n"
            "2️⃣ *𝗥𝘀. 𝟭𝟰𝟵 𝗚𝘂𝗶𝗹𝗱 𝗚𝗹𝗼𝗿𝘆 𝗣𝗹𝗮𝗻*\n"
            "   • 🏆 𝗧𝗼𝘁𝗮𝗹 𝗚𝗹𝗼𝗿𝘆: `7,21,900`\n\n"
            "━━━━━━━━━━━━━━━━━━━\n"
            "👇 𝗔𝗽𝗻𝗮 𝗽𝗹𝗮𝗻 𝘀𝗲𝗹𝗲𝗰𝘁 𝗸𝗮𝗿𝗲𝗶𝗻:"
        )
        send_gif_if_exists(user_id, 'guild', caption=guild_txt, reply_markup=markup)
        return

    if user_id in pending_guild_order:
        g_order = pending_guild_order[user_id]
        g_step = g_order.get('step', 'WAITING_GAME_UID')
        inp = text.strip()

        if g_step == 'WAITING_GAME_UID':
            if not inp.isdigit():
                bot.send_message(user_id, "❌ *Game UID galat hai!* Kripya sirf numbers mein apna **Game UID** bhejein:", parse_mode='Markdown')
                return
            wait_g = bot.send_message(user_id, "⏳ *Info API se Guild details fetch ho rahi hain...*", parse_mode='Markdown')
            try:
                g_info = fetch_guild_details_by_game_uid(inp, region='ind', timeout=25)
            except Exception as exc:
                try:
                    bot.edit_message_text(
                        f"❌ *{html_escape(str(exc))}* Sahi **Game UID** bhejein:",
                        user_id, wait_g.message_id, parse_mode='Markdown'
                    )
                except Exception:
                    bot.send_message(user_id, "❌ *Game UID galat hai ya guild details nahi mili!* Sahi **Game UID** bhejein:", parse_mode='Markdown')
                return

            g_order['game_uid'] = inp
            g_order['guild_details_block'] = g_info['formatted_block']
            g_order['step'] = 'WAITING_GUILD_UID'

            prompt_guild_uid = (
                f"{g_info['formatted_block']}\n\n"
                f"🏰 *Ab apna **Guild UID** bhejein:*"
            )
            try:
                bot.edit_message_text(prompt_guild_uid, user_id, wait_g.message_id, parse_mode='Markdown')
            except Exception:
                bot.send_message(user_id, prompt_guild_uid, parse_mode='Markdown')
            return

        if g_step == 'WAITING_GUILD_UID':
            pending_guild_order.pop(user_id, None)
            guild_uid = inp
            if not guild_uid.isdigit():
                bot.send_message(user_id, "❌ *𝗚𝘂𝗶𝗹𝗱 𝗨𝗜𝗗 𝗴𝗮𝗹𝗮𝘁 𝗵𝗮𝗶!* 𝗞𝗿𝗶𝗽𝘆𝗮 𝘀𝗶𝗿𝗳 𝗻𝘂𝗺𝗯𝗲𝗿𝘀 𝗺𝗲𝗶𝗻 𝗚𝘂𝗶𝗹𝗱 𝗨𝗜𝗗 𝗯𝗵𝗲𝗷𝗲𝗶𝗻.", parse_mode='Markdown')
                return

            if not is_admin(user_id) and user['balance'] < g_order['price']:
                bot.send_message(
                    user_id,
                    f"❌ *𝗟𝗼𝘄 𝗕𝗮𝗹𝗮𝗻𝗰𝗲!* 𝗜𝘀 𝗽𝗹𝗮𝗻 𝗸𝗲 𝗹𝗶𝘆𝗲 `Rs. {g_order['price']}` 𝗰𝗵𝗮𝗵𝗶𝘆𝗲. 𝗔𝗽𝗸𝗮 𝗯𝗮𝗹𝗮𝗻𝗰𝗲 `Rs. {user['balance']}` 𝗵𝗮𝗶.",
                    parse_mode='Markdown'
                )
                return

            paid_amt = 0 if is_admin(user_id) else g_order['price']
            if paid_amt > 0:
                user['balance'] -= paid_amt

            order_id_10 = generate_unique_10_digit_alnum_id()
            u_tag = f"@{message.from_user.username}" if message.from_user.username else (message.from_user.first_name or "User")
            guild_details_block = g_order.get('guild_details_block', '')

            guild_orders[order_id_10] = {
                'order_id': order_id_10,
                'user_id': user_id,
                'username': u_tag,
                'game_uid': g_order.get('game_uid'),
                'guild_uid': guild_uid,
                'guild_details_block': guild_details_block,
                'plan': g_order['plan'],
                'bots': g_order['bots'],
                'glory': g_order['glory'],
                'price': paid_amt,
                'status': 'Pending',
                'created_at': now_ist().strftime('%Y-%m-%d %H:%M:%S')
            }

            bots_line = f"🤖 *𝗕𝗼𝘁𝘀:* `{g_order['bots']}`\n" if g_order.get('bots') else ""
            g_det_section = f"\n{guild_details_block}\n" if guild_details_block else "\n"
            bal_txt = "♾️ Unlimited (Admin)" if is_admin(user_id) else f"Rs. {user['balance']}"
            pending_msg = (
                f"╭━━━━━━━━━━━━━━━━━━━━╮\n"
                f"   ⏳ 𝗚𝗨𝗜𝗟𝗗 𝗢𝗥𝗗𝗘𝗥 𝗣𝗘𝗡𝗗𝗜𝗡𝗚\n"
                f"╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
                f"📌 *𝗧𝘂𝗺𝗵𝗮𝗿𝗮 𝗼𝗿𝗱𝗲𝗿 𝗽𝗲𝗻𝗱𝗶𝗻𝗴 𝗺𝗲 𝗵𝗮𝗶, 𝗮𝗱𝗺𝗶𝗻 𝘀𝗲 𝗯𝗼𝗹 𝗸𝗮𝗿 𝗯𝗼𝘁 𝗮𝗱𝗱 𝗸𝗮𝗿𝘄𝗮 𝗹𝗼!*\n\n"
                f"🆔 *𝗨𝘀𝗲𝗿 / 𝗢𝗿𝗱𝗲𝗿 𝗜𝗗:* `{order_id_10}`\n"
                f"🏰 *𝗚𝘂𝗶𝗹𝗱 𝗨𝗜𝗗:* `{guild_uid}`"
                f"{g_det_section}"
                f"📦 *𝗣𝗹𝗮𝗻:* *{g_order['plan']}*\n"
                f"{bots_line}"
                f"🏆 *𝗚𝗹𝗼𝗿𝘆:* `{g_order['glory']}`\n"
                f"💰 *𝗣𝗮𝗶𝗱:* `Rs. {paid_amt}`\n"
                f"💼 *𝗥𝗲𝗺𝗮𝗶𝗻𝗶𝗻𝗴 𝗕𝗮𝗹𝗮𝗻𝗰𝗲:* `{bal_txt}`\n"
                f"👑 *𝗔𝗱𝗺𝗶𝗻:* {ADMIN_USERNAME}\n\n"
                f"📋 *𝗨𝗽𝗮𝗿 𝗱𝗶 𝗴𝗮𝘆𝗶 10-𝗰𝗵𝗮𝗿𝗮𝗰𝘁𝗲𝗿 𝗜𝗗 (`{order_id_10}`) 𝗰𝗼𝗽𝘆 𝗸𝗮𝗿𝗸𝗲 𝗮𝗱𝗺𝗶𝗻 𝗸𝗼 𝗯𝗵𝗲𝗷 𝗱𝗲𝗶𝗻.*\n"
                f"━━━━━━━━━━━━━━━━━━━"
            )
            bot.send_message(user_id, pending_msg, parse_mode='Markdown')

            try:
                bot.send_message(
                    ADMIN_ID,
                    f"╭━━━━━━━━━━━━━━━━━━━━╮\n"
                    f"   🏰 𝗡𝗔𝗬𝗔 𝗚𝗨𝗜𝗟𝗗 𝗚𝗟𝗢𝗥𝗬 𝗢𝗥𝗗𝗘𝗥\n"
                    f"╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
                    f"🆔 *10-𝗖𝗵𝗮𝗿 𝗜𝗗:* `{order_id_10}`\n"
                    f"👤 *𝗨𝘀𝗲𝗿 𝗜𝗗:* `{user_id}`\n"
                    f"🔗 *𝗨𝘀𝗲𝗿𝗻𝗮𝗺𝗲:* {u_tag}\n"
                    f"🏰 *𝗚𝘂𝗶𝗹𝗱 𝗨𝗜𝗗:* `{guild_uid}`"
                    f"{g_det_section}"
                    f"📦 *𝗣𝗹𝗮𝗻:* *{g_order['plan']}*\n"
                    f"{bots_line}"
                    f"🏆 *𝗚𝗹𝗼𝗿𝘆:* `{g_order['glory']}`\n"
                    f"💰 *𝗔𝗺𝗼𝘂𝗻𝘁:* `Rs. {paid_amt}`\n"
                    f"━━━━━━━━━━━━━━━━━━━",
                    parse_mode='Markdown'
                )
            except Exception:
                pass
            return

    if text == '🎁 𝗗𝗮𝗶𝗹𝘆 𝗕𝗼𝗻𝘂𝘀':
        run_daily_bonus_animation(user_id)
        return

    if text == '📦 𝗔𝗰𝘁𝗶𝘃𝗲 𝗣𝗹𝗮𝗻':
        sync_user_summary_from_plans(user_id)
        plans_list = get_user_plans(user_id)
        active_plans = [p for p in plans_list if p.get('status') == 'Active']
        if not active_plans and user['activePlan'] in ('None', 'Cancelled', 'Completed', 'Expired'):
            bot.send_message(
                user_id,
                "📦 *𝗔𝗰𝘁𝗶𝘃𝗲 𝗣𝗹𝗮𝗻:* 𝗔𝗮𝗽𝗸𝗮 𝗸𝗼𝗶 𝗯𝗵𝗶 𝗮𝗰𝘁𝗶𝘃𝗲 𝗽𝗹𝗮𝗻 𝗻𝗮𝗵𝗶 𝗵𝗮𝗶. 𝗣𝗲𝗵𝗹𝗲 💖 *𝗕𝘂𝘆 𝗟𝗶𝗸𝗲 / 𝗣𝗹𝗮𝗻𝘀* 𝘀𝗲 𝗽𝗹𝗮𝗻 𝗹𝗲𝗶𝗻.",
                parse_mode='Markdown'
            )
            return

        now = now_ist()
        blocks = []
        if active_plans:
            for idx, p in enumerate(active_plans, start=1):
                delivered_val = int(p.get('delivered_total', 0))
                total_val = int(p.get('total_likes', 0))
                remaining_val = max(0, total_val - delivered_val)
                if p.get('expiry'):
                    days_left = max(0, (p['expiry'] - now).days)
                    expiry_line = f"• 𝗘𝘅𝗽𝗶𝗿𝘆: *{p['expiry'].strftime('%Y-%m-%d %H:%M:%S')}* ({days_left}d left)"
                else:
                    expiry_line = "• 𝗘𝘅𝗽𝗶𝗿𝘆: *Jab tak pura like nahi milta*"
                blocks.append(
                    f"*{idx}. {p['plan']}*\n"
                    f"   • 𝗨𝗜𝗗: `{p['uid']}` ({p.get('player_name', 'Unknown')})\n"
                    f"   • 𝗠𝗶𝗹𝗲 𝗟𝗶𝗸𝗲𝘀: *{delivered_val:,}* / *{total_val:,}* (𝗕𝗮𝗰𝗵𝗲: *{remaining_val:,}*)\n"
                    f"   {expiry_line}"
                )
        else:
            blocks.append(
                f"• 𝗣𝗹𝗮𝗻 𝗡𝗮𝗺𝗲: *{user['activePlan']}*\n"
                f"• 𝗘𝘅𝗽𝗶𝗿𝘆 𝗗𝗮𝘁𝗲: *{user['planExpiry']}*"
            )

        history_text = ""
        if user['history']:
            history_text = "\n\n📊 *𝗟𝗮𝘀𝘁 𝟱 𝗗𝗮𝘆𝘀 𝗥𝗲𝗮𝗹 𝗗𝗲𝗹𝗶𝘃𝗲𝗿𝘆:*\n"
            for h in user['history'][-5:]:
                uid_tag = f" [`{h['uid']}`]" if h.get('uid') else ""
                history_text += f"• `{h['date']}`{uid_tag}: *{h['delivered']:,}* 𝗹𝗶𝗸𝗲𝘀\n"

        bot.send_message(
            user_id,
            f"╭━━━━━━━━━━━━━━━━━━━━╮\n"
            f"   📦 𝗬𝗢𝗨𝗥 𝗔𝗖𝗧𝗜𝗩𝗘 𝗣𝗟𝗔𝗡𝗦 ({len(active_plans)})\n"
            f"╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
            + "\n\n".join(blocks)
            + f"{history_text}\n"
            f"━━━━━━━━━━━━━━━━━━━",
            parse_mode='Markdown'
        )
        return

    if text == '🎁 𝗥𝗲𝗲𝗱𝗲𝗺 𝗖𝗼𝗱𝗲':
        pending_state[user_id] = {'step': 'WAITING_FOR_REDEEM_CODE'}
        bot.send_message(
            user_id,
            "🎁 *𝗥𝗘𝗘𝗗𝗘𝗠 𝗖𝗢𝗗𝗘 𝗦𝗬𝗦𝗧𝗘𝗠* ⚡\n\n✍️ 𝗔𝗽𝗻𝗮 𝗥𝗲𝗲𝗱𝗲𝗺 𝗖𝗼𝗱𝗲 𝘆𝗮𝗵𝗮𝗻 𝘁𝘆𝗽𝗲 𝗸𝗮𝗿𝗸𝗲 𝗯𝗵𝗲𝗷𝗲𝗶𝗻:",
            parse_mode='Markdown'
        )
        return

    if isinstance(state, dict) and state.get('step') == 'WAITING_FOR_REDEEM_CODE':
        code_input = text.strip()
        pending_state.pop(user_id, None)

        if code_input not in redeem_codes:
            bot.send_message(user_id, "❌ *𝗜𝗻𝘃𝗮𝗹𝗶𝗱 𝗥𝗲𝗱𝗲𝗲𝗺 𝗖𝗼𝗱𝗲!* 𝗬𝗲𝗵 𝗰𝗼𝗱𝗲 𝗴𝗮𝗹𝗮𝘁 𝘆𝗮 𝗲𝘅𝗶𝘀𝘁 𝗻𝗮𝗵𝗶 𝗸𝗮𝗿𝘁𝗮.", parse_mode='Markdown')
            return

        r_data = redeem_codes[code_input]
        if time.time() > r_data['expiry_time']:
            bot.send_message(user_id, "❌ *𝗥𝗲𝗱𝗲𝗲𝗺 𝗖𝗼𝗱𝗲 𝗘𝘅𝗽𝗶𝗿𝗲𝗱!* 𝗜𝘀 𝗰𝗼𝗱𝗲 𝗸𝗶 𝘁𝗶𝗺𝗲 𝗹𝗶𝗺𝗶𝘁 𝗸𝗵𝗮𝘁𝗮𝗺 𝗵𝗼 𝗰𝗵𝘂𝗸𝗶 𝗵𝗮𝗶.", parse_mode='Markdown')
            return

        if len(r_data['used_by']) >= r_data['max_uses']:
            bot.send_message(user_id, "❌ *𝗖𝗼𝗱𝗲 𝗟𝗶𝗺𝗶𝘁 𝗥𝗲𝗮𝗰𝗵𝗲𝗱!* 𝗜𝘀 𝗰𝗼𝗱𝗲 𝗸𝗲 𝘀𝗮𝗮𝗿𝗲 𝘂𝘀𝗲𝘀 𝗽𝗼𝗼𝗿𝗲 𝗵𝗼 𝗰𝗵𝘂𝗸𝗲 𝗵𝗮𝗶𝗻.", parse_mode='Markdown')
            return

        if user_id in r_data['used_by']:
            bot.send_message(user_id, "❌ *𝗔𝗮𝗽 𝘆𝗲𝗵 𝗰𝗼𝗱𝗲 𝗽𝗲𝗵𝗹𝗲 𝗵𝗶 𝗿𝗲𝗱𝗲𝗲𝗺 𝗸𝗮𝗿 𝗰𝗵𝘂𝗸𝗲 𝗵𝗮𝗶𝗻!*", parse_mode='Markdown')
            return

        r_data['used_by'].add(user_id)
        amount = r_data['amount']
        user['balance'] += amount

        bot.send_message(
            user_id,
            f"✅ *𝗥𝗘𝗗𝗘𝗘𝗠 𝗦𝗨𝗖𝗖𝗘𝗦𝗦𝗙𝗨𝗟!* 🎉\n"
            f"━━━━━━━━━━━━━━━━━━━\n"
            f"🎁 𝗖𝗼𝗱𝗲: `{code_input}`\n"
            f"💰 𝗔𝗱𝗱𝗲𝗱: `Rs. {amount}`\n"
            f"💼 𝗡𝗲𝘄 𝗕𝗮𝗹𝗮𝗻𝗰𝗲: `Rs. {user['balance']}`\n"
            f"━━━━━━━━━━━━━━━━━━━",
            parse_mode='Markdown'
        )

        try:
            u_name = f"@{message.from_user.username}" if message.from_user.username else (message.from_user.first_name or "User")
            bot.send_message(
                ADMIN_ID,
                f"╭━━━━━━━━━━━━━━━━━━━━╮\n"
                f"   🎁 𝗥𝗘𝗗𝗘𝗘𝗠 𝗖𝗢𝗗𝗘 𝗥𝗘𝗗𝗘𝗘𝗠𝗘𝗗\n"
                f"╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
                f"👤 𝗨𝘀𝗲𝗿 𝗜𝗗 : `{user_id}`\n"
                f"🔗 𝗨𝘀𝗲𝗿 : {u_name}\n"
                f"🎟 𝗖𝗼𝗱𝗲 : `{code_input}`\n"
                f"💰 𝗔𝗺𝗼𝘂𝗻𝘁 : `Rs. {amount}`\n"
                f"💼 𝗨𝘀𝗲𝗿 𝗕𝗮𝗹𝗮𝗻𝗰𝗲 : `Rs. {user['balance']}`\n"
                f"━━━━━━━━━━━━━━━━━━━",
                parse_mode='Markdown'
            )
        except Exception:
            pass
        return

    # ---------------- ID INFO (WITH EXP & LAST LOGIN) ----------------
    if text == '🔍 𝗜𝗗 𝗜𝗻𝗳𝗼' or (isinstance(state, dict) and state.get('step') == 'WAITING_FOR_UID'):
        if not isinstance(state, dict) or state.get('step') != 'WAITING_FOR_UID':
            pending_state[user_id] = {'step': 'WAITING_FOR_UID'}
            bot.send_message(
                user_id,
                "🔍 *𝗙𝗥𝗘𝗘 𝗙𝗜𝗥𝗘 𝗜𝗗 𝗜𝗡𝗙𝗢*\n\n𝗔𝗽𝗻𝗮 𝗻𝘂𝗺𝗲𝗿𝗶𝗰 𝗨𝗜𝗗 𝗯𝗵𝗲𝗷𝗲𝗶𝗻 (𝗷𝗮𝗶𝘀𝗲 `4232090116`):",
                parse_mode='Markdown'
            )
            return
        parts = text.strip().split()
        pending_state.pop(user_id, None)
        if not parts or not parts[0].isdigit():
            bot.send_message(user_id, "❌ *𝗨𝗜𝗗 𝗴𝗮𝗹𝗮𝘁 𝗵𝗮𝗶!* 𝗨𝗜𝗗 𝘀𝗶𝗿𝗳 𝗻𝘂𝗺𝗯𝗲𝗿𝘀 𝗺𝗲𝗶𝗻 𝗵𝗼𝗻𝗮 𝗰𝗵𝗮𝗵𝗶𝘆𝗲.", parse_mode='Markdown')
            return
        uid = parts[0]
        region = parts[1].lower() if len(parts) > 1 else "ind"
        loading = bot.send_message(user_id, "🔍 *𝗜𝗗 𝗜𝗡𝗙𝗢 𝗦𝗖𝗔𝗡𝗡𝗜𝗡𝗚...*\n`[■□□□□] 50%`", parse_mode='Markdown')
        try:
            api_data = call_info_api(uid, region=region, timeout=25)
            try:
                time.sleep(0.25)
                bot.edit_message_text("🔍 *𝗜𝗗 𝗜𝗡𝗙𝗢 𝗦𝗖𝗔𝗡𝗡𝗜𝗡𝗚...*\n`[■■■■■] 100%`", user_id, loading.message_id, parse_mode='Markdown')
                time.sleep(0.25)
            except Exception:
                pass
            formatted = format_styled_id_info(uid, region, api_data)
            bot.edit_message_text(formatted, user_id, loading.message_id, parse_mode='Markdown')
        except Exception:
            bot.edit_message_text(
                "❌ *𝗨𝗜𝗗 𝗴𝗮𝗹𝗮𝘁 𝗵𝗮𝗶!* 𝗞𝗿𝗶𝗽𝘆𝗮 𝘀𝗮𝗵𝗶 𝗙𝗿𝗲𝗲 𝗙𝗶𝗿𝗲 𝗨𝗜𝗗 𝗯𝗵𝗲𝗷𝗲𝗶𝗻.",
                user_id, loading.message_id, parse_mode='Markdown'
            )
        return

    # ---------------- ADMIN PANEL ----------------
    if text == '👑 𝗔𝗱𝗺𝗶𝗻 𝗣𝗮𝗻𝗲𝗹' and is_admin(user_id):
        markup = types.InlineKeyboardMarkup()
        markup.row(
            types.InlineKeyboardButton("❤️ 𝗦𝗲𝗻𝘁 𝗟𝗶𝗸𝗲", callback_data='admin_sent_like'),
            types.InlineKeyboardButton("📦 𝗔𝗰𝘁𝗶𝘃𝗲 𝗣𝗹𝗮𝗻", callback_data='admin_set_active_plan')
        )
        markup.row(
            types.InlineKeyboardButton("🚫 𝗣𝗹𝗮𝗻 𝗖𝗮𝗻𝗰𝗲𝗹", callback_data='admin_cancel_plan'),
            types.InlineKeyboardButton("🕒 𝗦𝗲𝘁 𝗧𝗶𝗺𝗲", callback_data='admin_set_time')
        )
        markup.row(
            types.InlineKeyboardButton("🔘 𝗕𝘂𝘁𝘁𝗼𝗻 𝗖𝗼𝗻𝘁𝗿𝗼𝗹", callback_data='admin_button_control')
        )
        markup.row(
            types.InlineKeyboardButton("🔗 𝗖𝗵𝗮𝗻𝗴𝗲 𝗟𝗶𝗸𝗲 𝗔𝗣𝗜", callback_data='admin_set_api'),
            types.InlineKeyboardButton("🔍 𝗖𝗵𝗮𝗻𝗴𝗲 𝗜𝗻𝗳𝗼/𝗚𝘂𝗶𝗹𝗱 𝗔𝗣𝗜", callback_data='admin_set_info_api')
        )
        markup.row(
            types.InlineKeyboardButton("👍 𝟮𝟬𝗟𝗶𝗸𝗲 𝗥𝗲𝗳 𝗖𝗼𝘂𝗻𝘁", callback_data='admin_set_20like_ref'),
            types.InlineKeyboardButton("❤️ 𝟮𝟬𝗟𝗶𝗸𝗲 𝗥𝗲𝗳 𝗟𝗶𝗸𝗲𝘀", callback_data='admin_set_20like_likes')
        )
        markup.row(
            types.InlineKeyboardButton("🏷️ 𝗗𝗲𝗺𝗼 𝗣𝗹𝗮𝗻 𝗣𝗿𝗶𝗰𝗲", callback_data='admin_set_demo_price'),
            types.InlineKeyboardButton("💲 𝟮𝟬𝗟𝗶𝗸𝗲 𝟱𝗥𝘀 𝗣𝗹𝗮𝗻 𝗣𝗿𝗶𝗰𝗲", callback_data='admin_set_20like_5_price')
        )
        markup.row(
            types.InlineKeyboardButton("🚦 𝗦𝗲𝘁 𝗗𝗮𝗶𝗹𝘆 𝗟𝗶𝗸𝗲 𝗟𝗶𝗺𝗶𝘁", callback_data='admin_set_daily_limit'),
            types.InlineKeyboardButton("📊 𝗔𝗰𝘁𝗶𝘃𝗲 𝗣𝗹𝗮𝗻𝘀 & 𝗨𝗜𝗗𝘀", callback_data='admin_view_plans')
        )
        markup.row(
            types.InlineKeyboardButton("💰 𝗔𝗱𝗱 𝗕𝗮𝗹𝗮𝗻𝗰𝗲", callback_data='admin_add_balance'),
            types.InlineKeyboardButton("📢 𝗔𝗱𝗱 𝗖𝗵𝗮𝗻𝗻𝗲𝗹", callback_data='admin_add_channel')
        )
        markup.row(
            types.InlineKeyboardButton("❌ 𝗥𝗲𝗺𝗼𝘃𝗲 𝗖𝗵𝗮𝗻𝗻𝗲𝗹", callback_data='admin_remove_channel'),
            types.InlineKeyboardButton("💳 𝗖𝗵𝗮𝗻𝗴𝗲 𝗨𝗣𝗜", callback_data='admin_change_upi')
        )
        markup.row(
            types.InlineKeyboardButton("🎁 𝗦𝗲𝘁 𝗥𝗲𝗳𝗲𝗿 𝗕𝗼𝗻𝘂𝘀", callback_data='admin_set_refer')
        )
        markup.row(
            types.InlineKeyboardButton("🎁 𝗖𝗿𝗲𝗮𝘁𝗲 𝗥𝗲𝗱𝗲𝗲𝗺", callback_data='admin_create_redeem'),
            types.InlineKeyboardButton("✉️ 𝗣𝗲𝗿𝘀𝗼𝗻𝗮𝗹 𝗠𝗲𝘀𝘀𝗮𝗴𝗲", callback_data='admin_personal_msg')
        )
        markup.row(
            types.InlineKeyboardButton("📢 𝗕𝗿𝗼𝗮𝗱𝗰𝗮𝘀𝘁", callback_data='admin_broadcast')
        )
        active_cnt = sum(1 for plans in plan_progress.values() for p in get_user_plans(plans[0]['telegram_id'] if isinstance(plans, list) and plans else 0) if p.get('status') == 'Active') if False else sum(
            1 for uid_k in list(plan_progress.keys()) for p in get_user_plans(uid_k) if p.get('status') == 'Active'
        )
        disabled_cnt = sum(1 for v in (bot_settings.get('disabledButtons') or {}).values() if isinstance(v, dict) and v.get('disabled'))
        custom_t_disp = bot_settings.get('customAutoRunTime') or 'Not Set'
        demo_p_disp = bot_settings.get('demoPlanPrice', 6)
        like20_p_disp = bot_settings.get('like20Plan5Price', 5)
        used_today, daily_lim = get_daily_like_usage()
        rem_today = max(0, daily_lim - used_today)
        info_api_disp = get_active_info_api_url() or 'Not Set'
        bot.send_message(
            user_id,
            f"╭━━━━━━━━━━━━━━━━━━━━╮\n"
            f"   👑 𝗔𝗗𝗠𝗜𝗡 𝗣𝗔𝗡𝗘𝗟\n"
            f"╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
            f"• 🚦 𝗧𝗼𝗱𝗮𝘆 𝗗𝗮𝗶𝗹𝘆 𝗟𝗶𝗸𝗲 𝗟𝗶𝗺𝗶𝘁: `{used_today} / {daily_lim}` 𝗨𝘀𝗲𝗱 (𝗕𝗮𝗰𝗵𝗮: `{rem_today}`)\n"
            f"• 𝗔𝗰𝘁𝗶𝘃𝗲 𝗣𝗹𝗮𝗻𝘀: `{active_cnt}`\n"
            f"• 𝗗𝗶𝘀𝗮𝗯𝗹𝗲𝗱 𝗕𝘂𝘁𝘁𝗼𝗻𝘀: `{disabled_cnt}`\n"
            f"• 𝗙𝗿𝗲𝗲 𝟮𝟮𝟬 𝗟𝗶𝗸𝗲𝘀 𝗧𝗶𝗺𝗲: `03:00 AM - 04:00 AM IST`\n"
            f"• 𝗙𝗶𝘅𝗲𝗱 𝗔𝘂𝘁𝗼𝗟𝗶𝗸𝗲 𝗧𝗶𝗺𝗲: `05:00 AM IST`\n"
            f"• 𝗖𝘂𝘀𝘁𝗼𝗺 𝗔𝘂𝘁𝗼𝗟𝗶𝗸𝗲 𝗧𝗶𝗺𝗲: `{custom_t_disp} IST`\n"
            f"• 𝟮𝟬 𝗟𝗜𝗞𝗘 𝟱𝗥𝘀 𝗣𝗹𝗮𝗻 𝗣𝗿𝗶𝗰𝗲: `Rs. {like20_p_disp}`\n"
            f"• 𝟮𝟬 𝗟𝗜𝗞𝗘 𝗥𝗲𝗳 𝗨𝗻𝗹𝗼𝗰𝗸: `{bot_settings.get('like20RefTarget', 10)} Refs` -> `{int(bot_settings.get('like20RefLikes', 1000)):,} Likes`\n"
            f"• 𝗗𝗲𝗺𝗼 𝗣𝗹𝗮𝗻 𝗣𝗿𝗶𝗰𝗲: `Rs. {demo_p_disp}`\n"
            f"• 𝗚𝘂𝗶𝗹𝗱 𝗢𝗿𝗱𝗲𝗿𝘀: `{len(guild_orders)}`\n"
            f"• 𝗟𝗶𝗸𝗲 𝗔𝗣𝗜: `{LIKE_API_URL or 'Not Set'}`\n"
            f"• 𝗜𝗻𝗳𝗼 / 𝗚𝘂𝗶𝗹𝗱 𝗔𝗣𝗜: `{info_api_disp}`\n"
            f"• 𝗥𝗲𝗳𝗲𝗿 𝗕𝗼𝗻𝘂𝘀: `Rs. {bot_settings['referralBonus']}`\n"
            f"• 𝗥𝗲𝗱𝗲𝗲𝗺 𝗖𝗼𝗱𝗲𝘀: `{len(redeem_codes)}`\n"
            f"• 𝗨𝗣𝗜 𝗜𝗗: `{bot_settings['upiId']}`\n"
            f"━━━━━━━━━━━━━━━━━━━",
            parse_mode='Markdown',
            reply_markup=markup
        )
        return

    if text == '💳 𝗔𝗱𝗱 𝗠𝗼𝗻𝗲𝘆 (𝗨𝗣𝗜)':
        pending_state[user_id] = {'step': 'WAITING_FOR_AMOUNT'}
        bot.send_message(user_id, "💳 *𝗔𝗗𝗗 𝗠𝗢𝗡𝗘𝗬 (𝗨𝗣𝗜)* 💰\n\n✍️ 𝗞𝗶𝘁𝗻𝗮 𝗮𝗺𝗼𝘂𝗻𝘁 𝗮𝗱𝗱 𝗸𝗮𝗿𝗻𝗮 𝗵𝗮𝗶? 𝗡𝘂𝗺𝗯𝗲𝗿 𝘁𝘆𝗽𝗲 𝗸𝗮𝗿𝗸𝗲 𝗯𝗵𝗲𝗷𝗲𝗶𝗻:", parse_mode='Markdown')
        return

    if text == '💖 𝗕𝘂𝘆 𝗟𝗶𝗸𝗲 / 𝗣𝗹𝗮𝗻𝘀':
        if not is_admin(user_id) and is_daily_like_limit_reached():
            bot.send_message(user_id, DAILY_LIMIT_EXHAUSTED_MSG, parse_mode='Markdown')
            return
        demo_price = int(bot_settings.get('demoPlanPrice', 6))
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton(f"🎁 𝗕𝘂𝘆 𝗥𝘀. {demo_price} 𝗗𝗲𝗺𝗼 𝗣𝗹𝗮𝗻 (𝟮𝟮𝟬 𝗟𝗶𝗸𝗲𝘀)", callback_data='buy_demo'))
        markup.add(types.InlineKeyboardButton("🔥 𝗕𝘂𝘆 𝗥𝘀. 𝟱𝟵 𝗣𝗹𝗮𝗻 (𝟯,𝟯𝟬𝟬 𝗟𝗶𝗸𝗲𝘀)", callback_data='buy_59'))
        markup.add(types.InlineKeyboardButton("🔥 𝗕𝘂𝘆 𝗥𝘀. 𝟭𝟭𝟬 𝗣𝗹𝗮𝗻 (𝟲,𝟲𝟬𝟬 𝗟𝗶𝗸𝗲𝘀)", callback_data='buy_110'))
        plans_txt = (
            "╭━━━━━━━━━━━━━━━━━━━━╮\n"
            "   💖 𝗦𝗘𝗟𝗘𝗖𝗧 𝗟𝗜𝗞𝗘 𝗣𝗟𝗔𝗡𝗦\n"
            "╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
            f"0️⃣ *𝗥𝘀. {demo_price} 𝗗𝗲𝗺𝗼 𝗣𝗹𝗮𝗻*\n   • 𝗗𝗮𝗶𝗹𝘆 `220` 𝗥𝗲𝗮𝗹 𝗔𝗣𝗜 𝗟𝗶𝗸𝗲𝘀 ⚡\n   • `< 10` 𝗹𝗶𝗸𝗲𝘀 𝗺𝗶𝗹𝗻𝗲 𝗽𝗮𝗿 𝗿𝗲𝗳𝘂𝗻𝗱 (𝗿𝗲𝗳𝘂𝗻𝗱 𝗵𝗼𝗻𝗲 𝗽𝗮𝗿 𝗽𝗹𝗮𝗻 𝗮𝗰𝘁𝗶𝘃𝗲 𝗻𝗮𝗵𝗶 𝗵𝗼𝗴𝗮)\n\n"
            "1️⃣ *𝗥𝘀. 𝟱𝟵 𝗣𝗹𝗮𝗻*\n   • `3,300` 𝗧𝗼𝘁𝗮𝗹 𝗟𝗶𝗸𝗲𝘀 ✨\n\n"
            "2️⃣ *𝗥𝘀. 𝟭𝟭𝟬 𝗣𝗹𝗮𝗻*\n   • `6,600` 𝗧𝗼𝘁𝗮𝗹 𝗟𝗶𝗸𝗲𝘀 🌟\n\n"
            "━━━━━━━━━━━━━━━━━━━"
        )
        send_gif_if_exists(user_id, 'plan', caption=plans_txt, reply_markup=markup)
        return

    if text == '🛒 𝗖𝗖 𝗦𝘁𝗼𝗿𝗲':
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("🛒 𝗕𝘂𝘆 𝗥𝘀. 𝟭𝟬𝟬 𝗖𝗖 𝗣𝗹𝗮𝗻 (𝟮𝗸)", callback_data='buy_cc_100'))
        markup.add(types.InlineKeyboardButton("🛒 𝗕𝘂𝘆 𝗥𝘀. 𝟭𝟵𝟵 𝗖𝗖 𝗣𝗹𝗮𝗻 (𝟱𝗸)", callback_data='buy_cc_199'))
        bot.send_message(
            user_id,
            "🛒 *𝗪𝗘𝗟𝗖𝗢𝗠𝗘 𝗧𝗢 𝗖𝗖 𝗦𝗧𝗢𝗥𝗘* 🛍️\n"
            "━━━━━━━━━━━━━━━━━━━\n"
            "1️⃣ *𝗥𝘀. 𝟭𝟬𝟬 𝗖𝗖 𝗣𝗹𝗮𝗻*\n   • 𝗖𝗖 𝗖𝗮𝗿𝗱 / 𝗗𝗲𝘁𝗮𝗶𝗹𝘀 (𝟮𝗸) 💳\n\n"
            "2️⃣ *𝗥𝘀. 𝟭𝟵𝟵 𝗖𝗖 𝗣𝗹𝗮𝗻*\n   • 𝗖𝗖 𝗖𝗮𝗿𝗱 / 𝗗𝗲𝘁𝗮𝗶𝗹𝘀 (𝟱𝗸) 💎\n\n"
            "━━━━━━━━━━━━━━━━━━━\n"
            "👇 𝗣𝗹𝗮𝗻 𝘀𝗲𝗹𝗲𝗰𝘁 𝗸𝗮𝗿𝗻𝗲 𝗸𝗲 𝗹𝗶𝘆𝗲 𝗻𝗲𝗲𝗰𝗵𝗲 𝘁𝗮𝗽 𝗸𝗮𝗿𝗲𝗶𝗻:",
            parse_mode='Markdown',
            reply_markup=markup
        )
        return

    if text == '👤 𝗨𝘀𝗲𝗿 𝗗𝗮𝘁𝗮':
        user = get_user(user_id)
        sync_user_summary_from_plans(user_id)
        first_name = message.from_user.first_name or 'User'
        username = f"@{message.from_user.username}" if message.from_user.username else 'None'
        bal_disp = "♾️ 𝗨𝗻𝗹𝗶𝗺𝗶𝘁𝗲𝗱 (𝗔𝗱𝗺𝗶𝗻)" if is_admin(user_id) else f"Rs. {user['balance']}"
        bot.send_message(
            user_id,
            f"💼 *𝗬𝗢𝗨𝗥 𝗣𝗥𝗢𝗙𝗜𝗟𝗘* 👤\n"
            f"━━━━━━━━━━━━━━━━━━━\n"
            f"📛 *𝗡𝗮𝗺𝗲:* {first_name}\n"
            f"🆔 *𝗨𝘀𝗲𝗿 𝗜𝗗:* `{user_id}`\n"
            f"🔗 *𝗨𝘀𝗲𝗿𝗻𝗮𝗺𝗲:* {username}\n"
            f"💰 *𝗕𝗮𝗹𝗮𝗻𝗰𝗲:* `{bal_disp}`\n"
            f"📦 *𝗔𝗰𝘁𝗶𝘃𝗲 𝗣𝗹𝗮𝗻:* {user['activePlan']}\n"
            f"⏰ *𝗘𝘅𝗽𝗶𝗿𝘆:* `{user['planExpiry']}`\n"
            f"👥 *𝗥𝗲𝗳𝗲𝗿𝗿𝗮𝗹𝘀:* `{user['referrals']}/10`\n"
            f"━━━━━━━━━━━━━━━━━━━",
            parse_mode='Markdown'
        )
        return

    if text == '🎁 𝗥𝗲𝗳𝗲𝗿 & 𝗘𝗮𝗿𝗻':
        username = bot.get_me().username
        link = f"https://t.me/{username}?start={user_id}"
        user = get_user(user_id)
        bot.send_message(
            user_id,
            f"🎁 *𝗥𝗘𝗙𝗘𝗥 & 𝗘𝗔𝗥𝗡* 🌟\n\n"
            f"𝗛𝗮𝗿 𝗷𝗼𝗶𝗻 𝗽𝗮𝗿 𝗺𝗶𝗹𝗲𝗻𝗴𝗲 *𝗥𝘀. {bot_settings['referralBonus']}*! ✨\n"
            f"👥 𝗔𝗮𝗽𝗸𝗲 𝗧𝗼𝘁𝗮𝗹 𝗥𝗲𝗳𝗲𝗿𝗿𝗮𝗹𝘀: `{user['referrals']}/10`\n\n"
            f"🔗 *𝗟𝗶𝗻𝗸:*\n`{link}`",
            parse_mode='Markdown'
        )
        return

    if text == '📞 𝗖𝗼𝗻𝘁𝗮𝗰𝘁 𝗔𝗱𝗺𝗶𝗻':
        username = f"@{message.from_user.username}" if message.from_user.username else 'None'
        bot.send_message(
            user_id,
            f"📞 *𝗖𝗢𝗡𝗧𝗔𝗖𝗧 𝗔𝗗𝗠𝗜𝗡* 🛠️\n"
            f"━━━━━━━━━━━━━━━━━━━\n"
            f"👤 *𝗔𝗮𝗽𝗸𝗶 𝗨𝘀𝗲𝗿 𝗜𝗗:* `{user_id}`\n"
            f"🔗 *𝗨𝘀𝗲𝗿𝗻𝗮𝗺𝗲:* {username}\n"
            f"⚠️ *𝗣𝗿𝗼𝗯𝗹𝗲𝗺 𝗗𝗲𝘁𝗮𝗶𝗹𝘀:* 𝗞𝗼𝗶 𝗯𝗵𝗶 𝗽𝗿𝗼𝗯𝗹𝗲𝗺 𝗵𝗼 𝘁𝗼𝗵 𝘀𝗲𝗲𝗱𝗵𝗲 𝗔𝗱𝗺𝗶𝗻 𝗸𝗼 𝗺𝗲𝘀𝘀𝗮𝗴𝗲 𝗸𝗮𝗿𝗲𝗶𝗻!\n"
            f"👉 *𝗔𝗱𝗺𝗶𝗻 𝗦𝘂𝗽𝗽𝗼𝗿𝘁 𝗜𝗗:* {ADMIN_USERNAME}\n"
            f"━━━━━━━━━━━━━━━━━━━",
            parse_mode='Markdown'
        )
        return


    # ---------------- WAITING FOR UPI AMOUNT + QR + TIMER ----------------
    if isinstance(state, dict) and state.get('step') == 'WAITING_FOR_AMOUNT':
        raw_amt = text.strip().replace('₹', '').replace(',', '')
        if not raw_amt.isdigit() or int(raw_amt) <= 0:
            bot.send_message(user_id, "❌ *Amount galat hai!* Kripya sirf number mein amount bhejein (jaise `20` ya `59`).", parse_mode='Markdown')
            return
        amount = int(raw_amt)
        pending_state.pop(user_id, None)

        wait_msg = bot.send_message(
            user_id,
            f"⏳ *QR Code generate ho raha hai...*\n`[■□□□□] 40%`\n💰 *Amount:* `Rs. {amount}`",
            parse_mode='Markdown'
        )
        time.sleep(0.3)
        try:
            bot.edit_message_text(
                f"⏳ *UPI QR Code taiyar ho raha hai...*\n`[■■■□□] 75%`\n💰 *Amount:* `Rs. {amount}`",
                user_id, wait_msg.message_id, parse_mode='Markdown'
            )
        except Exception:
            pass
        time.sleep(0.3)

        upi_id = bot_settings.get('upiId', 'sima6241@ptaxis')
        order_ref = f"UPI_{int(time.time())}_{random.randint(1000, 9999)}"
        expires_at = time.time() + 300  # 5 minutes timer
        expiry_dt = now_ist() + datetime.timedelta(seconds=300)

        pending_deposits[user_id] = {
            'order_ref': order_ref,
            'amount': amount,
            'upi_id': upi_id,
            'created_at': time.time(),
            'expires_at': expires_at,
            'status': 'PENDING'
        }

        qr_bio = generate_upi_qr_image(upi_id, amount, payee_name="FX Likes")
        caption = (
            f"╭━━━━━━━━━━━━━━━━━━━━╮\n"
            f"   💳 𝗨𝗣𝗜 𝗣𝗔𝗬𝗠𝗘𝗡𝗧 𝗤𝗥 𝗖𝗢𝗗𝗘\n"
            f"╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
            f"🆔 *Order ID:* `{order_ref}`\n"
            f"💰 *Amount:* `Rs. {amount}`\n"
            f"🏦 *UPI ID:* `{upi_id}`\n"
            f"⏳ *Timer:* `05:00` (Valid till `{expiry_dt.strftime('%I:%M %p IST')}`)\n\n"
            f"📸 *Payment karne ke baad screenshot yahin bhejein!*\n"
            f"━━━━━━━━━━━━━━━━━━━"
        )
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("✅ Paid / Screenshot Bhejna Hai", callback_data=f'upi_paid_{user_id}'))
        markup.add(types.InlineKeyboardButton("❌ Cancel Payment", callback_data=f'upi_cancel_{user_id}'))

        try:
            bot.delete_message(user_id, wait_msg.message_id)
        except Exception:
            pass

        if qr_bio:
            bot.send_photo(user_id, qr_bio, caption=caption, parse_mode='Markdown', reply_markup=markup)
        else:
            bot.send_message(user_id, caption, parse_mode='Markdown', reply_markup=markup)
        return

    # ---------------- PLAN UID PURCHASE HANDLER ----------------
    if isinstance(state, dict) and state.get('step') == 'WAITING_FOR_PLAN_UID':
        pending_state.pop(user_id, None)
        parts = text.strip().split()
        if not parts or not parts[0].isdigit():
            bot.send_message(user_id, "❌ *UID galat hai!* Kripya sirf numbers mein Free Fire UID bhejein.", parse_mode='Markdown')
            return
        target_uid = parts[0]
        region = parts[1].lower() if len(parts) > 1 else 'ind'
        plan_key = state.get('plan_key', 'buy_demo')
        demo_price = int(bot_settings.get('demoPlanPrice', 6))

        plan_cfg = {
            'buy_demo': ('Demo Plan (220 Likes)', 220, 1, 220, demo_price, True),
            'buy_59': ('Rs. 59 Plan (3,300 Likes)', 3300, 15, 220, 59, False),
            'buy_110': ('Rs. 110 Plan (6,600 Likes)', 6600, 30, 220, 110, False),
        }.get(plan_key, ('Demo Plan (220 Likes)', 220, 1, 220, demo_price, True))

        plan_name, total_likes, days, daily_cap, price, is_demo = plan_cfg
        if not is_admin(user_id) and user['balance'] < price:
            bot.send_message(
                user_id,
                f"❌ *Low Balance!* Is plan ke liye `Rs. {price}` chahiye. Aapka balance `Rs. {user['balance']}` hai.",
                parse_mode='Markdown'
            )
            return

        paid_amt = 0 if is_admin(user_id) else price
        if paid_amt > 0:
            user['balance'] -= paid_amt

        wait_p = bot.send_message(user_id, f"⏳ *{plan_name} activate ho raha hai...*", parse_mode='Markdown')
        try:
            res = activate_user_plan(
                cust_id=user_id,
                target_uid=target_uid,
                plan_name=plan_name,
                total_likes_target=total_likes,
                days=days,
                daily_cap=daily_cap,
                price_paid=paid_amt,
                username=message.from_user.username or 'None',
                region=region,
                send_initial_like=True,
                is_demo=is_demo
            )
            summary = (
                f"✅ *Plan Activated!*\n"
                f"━━━━━━━━━━━━━━━━━━━\n"
                f"📦 *Plan:* *{plan_name}*\n"
                f"👤 *Name:* `{res['player_name']}` (`{target_uid}`)\n"
                f"❤️ *Delivered:* `{res['delivered_real']}` / `{res['total_likes']}`\n"
                f"📡 *Status:* `{res['api_status_text']}`\n"
                f"💼 *Balance:* `Rs. {user['balance']}`\n"
                f"━━━━━━━━━━━━━━━━━━━"
            )
            bot.edit_message_text(summary, user_id, wait_p.message_id, parse_mode='Markdown')
        except Exception as exc:
            if paid_amt > 0:
                user['balance'] += paid_amt
            bot.edit_message_text(
                f"❌ *{html_escape(str(exc))}* Balance `Rs. {paid_amt}` wapas refund kar diya gaya hai.",
                user_id, wait_p.message_id, parse_mode='Markdown'
            )
        return

    # ---------------- ADMIN TEXT STATES ----------------
    if is_admin(user_id) and isinstance(state, dict):
        step = state.get('step')
        if step == 'ADMIN_SET_UPI':
            pending_state.pop(user_id, None)
            bot_settings['upiId'] = text.strip()
            bot.send_message(user_id, f"✅ UPI ID updated to `{bot_settings['upiId']}`", parse_mode='Markdown')
            return
        if step == 'ADMIN_SET_DEMO_PRICE' and text.strip().isdigit():
            pending_state.pop(user_id, None)
            bot_settings['demoPlanPrice'] = int(text.strip())
            bot.send_message(user_id, f"✅ Demo plan price updated to `Rs. {bot_settings['demoPlanPrice']}`", parse_mode='Markdown')
            return
        if step == 'ADMIN_SET_20LIKE_5_PRICE' and text.strip().isdigit():
            pending_state.pop(user_id, None)
            bot_settings['like20Plan5Price'] = int(text.strip())
            bot.send_message(user_id, f"✅ 20LIKE 5Rs plan price updated to `Rs. {bot_settings['like20Plan5Price']}`", parse_mode='Markdown')
            return
        if step == 'ADMIN_SET_DAILY_LIMIT' and text.strip().isdigit():
            pending_state.pop(user_id, None)
            bot_settings['dailyLikeLimit'] = int(text.strip())
            bot.send_message(user_id, f"✅ Daily like limit updated to `{bot_settings['dailyLikeLimit']}`", parse_mode='Markdown')
            return
        if step == 'ADMIN_SET_REFER' and text.strip().isdigit():
            pending_state.pop(user_id, None)
            bot_settings['referralBonus'] = int(text.strip())
            bot.send_message(user_id, f"✅ Referral bonus updated to `Rs. {bot_settings['referralBonus']}`", parse_mode='Markdown')
            return
        if step == 'ADMIN_ADD_CHANNEL':
            pending_state.pop(user_id, None)
            ch = normalize_channel_handle(text)
            if ch and ch not in bot_settings['requiredChannels']:
                bot_settings['requiredChannels'].append(ch)
            bot.send_message(user_id, f"✅ Channels: `{', '.join(bot_settings['requiredChannels'])}`", parse_mode='Markdown')
            return
        if step == 'ADMIN_REMOVE_CHANNEL':
            pending_state.pop(user_id, None)
            ch = normalize_channel_handle(text)
            bot_settings['requiredChannels'] = [c for c in bot_settings['requiredChannels'] if c != ch]
            bot.send_message(user_id, f"✅ Channels: `{', '.join(bot_settings['requiredChannels'])}`", parse_mode='Markdown')
            return
        if step == 'ADMIN_ADD_BALANCE':
            pending_state.pop(user_id, None)
            parts = text.strip().split()
            if len(parts) == 2 and parts[0].isdigit() and parts[1].lstrip('-').isdigit():
                tid, amt = int(parts[0]), int(parts[1])
                get_user(tid)['balance'] += amt
                bot.send_message(user_id, f"✅ Added `Rs. {amt}` to `{tid}`. New balance: `Rs. {get_user(tid)['balance']}`", parse_mode='Markdown')
            else:
                bot.send_message(user_id, "❌ Format: `<user_id> <amount>`", parse_mode='Markdown')
            return
        if step == 'ADMIN_SET_TIME':
            pending_state.pop(user_id, None)
            t_val = text.strip()
            bot_settings['customAutoRunTime'] = None if t_val.lower() in ('none', 'off', 'clear') else t_val
            bot.send_message(user_id, f"✅ Custom AutoRun time: `{bot_settings['customAutoRunTime']}`", parse_mode='Markdown')
            return
        if step == 'ADMIN_SET_API':
            pending_state.pop(user_id, None)
            LIKE_API_URL = text.strip()
            bot.send_message(user_id, f"✅ Like API updated to `{LIKE_API_URL}`", parse_mode='Markdown')
            return
        if step == 'ADMIN_SET_INFO_API':
            pending_state.pop(user_id, None)
            INFO_API_URL = text.strip()
            GUILD_INFO_API_URL = text.strip()
            bot.send_message(user_id, f"✅ Info/Guild API updated to `{INFO_API_URL}`", parse_mode='Markdown')
            return
        if step == 'ADMIN_CREATE_REDEEM':
            pending_state.pop(user_id, None)
            parts = text.strip().split()
            if len(parts) >= 3 and parts[1].isdigit() and parts[2].isdigit():
                code_str, amt, max_u = parts[0], int(parts[1]), int(parts[2])
                mins = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 1440
                redeem_codes[code_str] = {
                    'amount': amt,
                    'max_uses': max_u,
                    'expiry_time': time.time() + mins * 60,
                    'used_by': set()
                }
                bot.send_message(user_id, f"✅ Redeem code `{code_str}` created (`Rs. {amt}`, `{max_u}` uses).", parse_mode='Markdown')
            else:
                bot.send_message(user_id, "❌ Format: `CODE AMOUNT MAX_USES [MINUTES]`", parse_mode='Markdown')
            return
        if step == 'ADMIN_PERSONAL_MSG':
            pending_state.pop(user_id, None)
            parts = text.strip().split(maxsplit=1)
            if len(parts) == 2 and parts[0].isdigit():
                tid, msg_txt = int(parts[0]), parts[1]
                try:
                    bot.send_message(tid, f"✉️ *Admin Message:*\n\n{msg_txt}", parse_mode='Markdown')
                    bot.send_message(user_id, f"✅ Sent to `{tid}`.", parse_mode='Markdown')
                except Exception as e:
                    bot.send_message(user_id, f"❌ Failed: {e}")
            else:
                bot.send_message(user_id, "❌ Format: `<user_id> <message>`", parse_mode='Markdown')
            return
        if step == 'ADMIN_BROADCAST':
            pending_state.pop(user_id, None)
            sent_c = 0
            for uid_k in list(users.keys()):
                try:
                    bot.send_message(uid_k, f"📢 *Broadcast:*\n\n{text}", parse_mode='Markdown')
                    sent_c += 1
                except Exception:
                    pass
            bot.send_message(user_id, f"✅ Broadcast sent to `{sent_c}` users.", parse_mode='Markdown')
            return
        if step == 'ADMIN_CANCEL_PLAN' and text.strip().isdigit():
            pending_state.pop(user_id, None)
            res = cancel_user_plan(int(text.strip()))
            bot.send_message(user_id, f"✅ Cancelled `{res['count']}` plan(s) for `{text.strip()}`.", parse_mode='Markdown')
            return
        if step == 'ADMIN_SENT_LIKE':
            pending_state.pop(user_id, None)
            parts = text.strip().split()
            if parts and parts[0].isdigit():
                uid_t = parts[0]
                reg_t = parts[1].lower() if len(parts) > 1 else 'ind'
                try:
                    api_r = call_like_api(uid_t, region=reg_t, timeout=25)
                    bot.send_message(user_id, format_styled_sent_like(uid_t, reg_t, api_r), parse_mode='Markdown')
                except Exception as e:
                    bot.send_message(user_id, f"❌ {e}")
            return
        if step == 'ADMIN_SET_ACTIVE_PLAN':
            pending_state.pop(user_id, None)
            parts = text.strip().split()
            if len(parts) >= 3 and parts[0].isdigit() and parts[1].isdigit() and parts[2].isdigit():
                tid, fuid, tot_l = int(parts[0]), parts[1], int(parts[2])
                days_v = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else None
                res = activate_user_plan(tid, fuid, f"Admin Plan ({tot_l} Likes)", tot_l, days=days_v, send_initial_like=False)
                bot.send_message(user_id, f"✅ Plan set for `{tid}` (`{fuid}`): `{res['total_likes']}` likes.", parse_mode='Markdown')
            else:
                bot.send_message(user_id, "❌ Format: `<user_id> <ff_uid> <total_likes> [days]`", parse_mode='Markdown')
            return

def run_bot_forever():
    threading.Thread(target=auto_like_scheduler_loop, daemon=True).start()
    threading.Thread(target=referral_leave_monitor_loop, daemon=True).start()
    while True:
        try:
            bot.infinity_polling(none_stop=True, interval=0, timeout=30)
        except Exception as e:
            print("Polling error:", e)
            time.sleep(5)


if __name__ == '__main__':
    run_bot_forever()


@bot.message_handler(content_types=['photo'])
def handle_payment_screenshot(message):
    user_id = message.from_user.id
    dep = pending_deposits.get(user_id)
    if not dep or dep.get('status') != 'PENDING':
        return
    if time.time() > dep.get('expires_at', 0):
        dep['status'] = 'EXPIRED'
        bot.send_message(user_id, "⏰ *Is QR code ka timer expire ho gaya hai!* Naya deposit shuru karein.", parse_mode='Markdown')
        return
    dep['status'] = 'PROOF_SUBMITTED'
    photo_id = message.photo[-1].file_id
    bot.send_message(
        user_id,
        f"✅ *Screenshot receive ho gaya!*\n🆔 Order: `{dep['order_ref']}`\n💰 Amount: `Rs. {dep['amount']}`\nAdmin verification ke baad balance add ho jayega.",
        parse_mode='Markdown'
    )
    markup = types.InlineKeyboardMarkup()
    markup.row(
        types.InlineKeyboardButton("✅ Approve", callback_data=f"dep_approve_{user_id}"),
        types.InlineKeyboardButton("❌ Reject", callback_data=f"dep_reject_{user_id}")
    )
    try:
        bot.send_photo(
            ADMIN_ID,
            photo_id,
            caption=(
                f"💳 *Payment Proof*\n"
                f"👤 User: `{user_id}`\n"
                f"🆔 Order: `{dep['order_ref']}`\n"
                f"💰 Amount: `Rs. {dep['amount']}`"
            ),
            parse_mode='Markdown',
            reply_markup=markup
        )
    except Exception:
        pass


def build_button_control_markup():
    markup = types.InlineKeyboardMarkup()
    disabled_map = bot_settings.get('disabledButtons') or {}
    for key, label in BUTTON_KEYS:
        is_off = isinstance(disabled_map.get(key), dict) and disabled_map[key].get('disabled')
        status_icon = "🔴 OFF" if is_off else "🟢 ON"
        markup.add(types.InlineKeyboardButton(f"{status_icon} | {label}", callback_data=f"toggle_btn_{key}"))
    markup.add(types.InlineKeyboardButton("🔙 Back to Admin Panel", callback_data="admin_back_panel"))
    return markup


@bot.callback_query_handler(func=lambda call: call.data != 'verify_join')
def handle_all_callbacks(call):
    user_id = call.from_user.id
    data = call.data or ""

    if data.startswith('upi_cancel_'):
        pending_deposits.pop(user_id, None)
        bot.answer_callback_query(call.id, "Payment cancelled.")
        try:
            bot.edit_message_caption("❌ *Payment Cancelled*", call.message.chat.id, call.message.message_id, parse_mode='Markdown')
        except Exception:
            pass
        return

    if data.startswith('upi_paid_'):
        bot.answer_callback_query(call.id, "Ab apna payment screenshot yahin bhejein.")
        bot.send_message(user_id, "📸 Kripya apna **UPI payment screenshot** abhi bhejein.", parse_mode='Markdown')
        return

    if data in ('buy_demo', 'buy_59', 'buy_110'):
        bot.answer_callback_query(call.id)
        pending_state[user_id] = {'step': 'WAITING_FOR_PLAN_UID', 'plan_key': data}
        bot.send_message(user_id, "🎮 Apna **Free Fire UID** bhejein (jaise `4232090116`):", parse_mode='Markdown')
        return

    if data == 'like20_plan_5':
        bot.answer_callback_query(call.id)
        pending_state[user_id] = {'step': 'WAITING_FOR_LIKE20_5RS_UID'}
        bot.send_message(user_id, "🎮 Apna **Free Fire UID** bhejein:", parse_mode='Markdown')
        return

    if data == 'like20_plan_ref':
        usr = get_user(user_id)
        req_refs = int(bot_settings.get('like20RefTarget', 10))
        ref_likes = int(bot_settings.get('like20RefLikes', 1000))
        if usr['referrals'] < req_refs and not is_admin(user_id):
            bot.answer_callback_query(call.id, f"Abhi {usr['referrals']}/{req_refs} referrals hain.", show_alert=True)
            return
        if usr.get('like20RefPlanClaimed') and not is_admin(user_id):
            bot.answer_callback_query(call.id, "Yeh unlock plan pehle hi claim ho chuka hai.", show_alert=True)
            return
        bot.answer_callback_query(call.id)
        usr['like20RefPlanClaimed'] = True
        activate_user_plan(user_id, str(user_id), f"Referral Unlock ({ref_likes:,} Likes)", ref_likes, send_initial_like=False)
        bot.send_message(user_id, f"🎉 *{ref_likes:,} Likes Referral Plan Unlocked!* Active Plan check karein.", parse_mode='Markdown')
        return

    if data in ('guild_plan_99', 'guild_plan_149'):
        bot.answer_callback_query(call.id)
        if data == 'guild_plan_99':
            pending_guild_order[user_id] = {'step': 'WAITING_GAME_UID', 'plan': 'Guild Glory 99', 'bots': '4 Bots', 'glory': '2,53,500', 'price': 99}
        else:
            pending_guild_order[user_id] = {'step': 'WAITING_GAME_UID', 'plan': 'Guild Glory 149', 'bots': '', 'glory': '7,21,900', 'price': 149}
        bot.send_message(user_id, "🎮 Apna **Game UID** bhejein:", parse_mode='Markdown')
        return

    if data in ('buy_cc_100', 'buy_cc_199'):
        price = 100 if data == 'buy_cc_100' else 199
        usr = get_user(user_id)
        if not is_admin(user_id) and usr['balance'] < price:
            bot.answer_callback_query(call.id, f"Low balance! Rs. {price} chahiye.", show_alert=True)
            return
        if not is_admin(user_id):
            usr['balance'] -= price
        bot.answer_callback_query(call.id, "Order placed!")
        bot.send_message(user_id, f"✅ CC Plan (`Rs. {price}`) order received! Admin {ADMIN_USERNAME} se contact karein.", parse_mode='Markdown')
        return

    # Admin callbacks
    if not is_admin(user_id):
        bot.answer_callback_query(call.id, "Admin only!", show_alert=True)
        return

    if data.startswith('dep_approve_'):
        tid = int(data.split('_')[-1])
        dep = pending_deposits.pop(tid, None)
        if dep:
            get_user(tid)['balance'] += int(dep['amount'])
            bot.send_message(tid, f"✅ *Payment Approved!* `Rs. {dep['amount']}` added to wallet.", parse_mode='Markdown')
        bot.answer_callback_query(call.id, "Approved!")
        try:
            bot.edit_message_caption((call.message.caption or '') + "\n✅ APPROVED", call.message.chat.id, call.message.message_id)
        except Exception:
            pass
        return

    if data.startswith('dep_reject_'):
        tid = int(data.split('_')[-1])
        pending_deposits.pop(tid, None)
        bot.send_message(tid, "❌ *Payment Rejected!* Admin se contact karein.", parse_mode='Markdown')
        bot.answer_callback_query(call.id, "Rejected!")
        try:
            bot.edit_message_caption((call.message.caption or '') + "\n❌ REJECTED", call.message.chat.id, call.message.message_id)
        except Exception:
            pass
        return

    if data == 'admin_button_control':
        bot.answer_callback_query(call.id)
        try:
            bot.edit_message_text(
                "🔘 *Button Control Panel*\nTap karke kisi bhi button ko ON/OFF karein:",
                call.message.chat.id,
                call.message.message_id,
                parse_mode='Markdown',
                reply_markup=build_button_control_markup()
            )
        except Exception:
            bot.send_message(user_id, "🔘 *Button Control Panel*", parse_mode='Markdown', reply_markup=build_button_control_markup())
        return

    if data.startswith('toggle_btn_'):
        btn_key = data[len('toggle_btn_'):]
        disabled_map = bot_settings.setdefault('disabledButtons', {})
        cur = disabled_map.get(btn_key, {})
        now_disabled = not bool(cur.get('disabled'))
        disabled_map[btn_key] = {
            'disabled': now_disabled,
            'reason': 'Admin ne yeh button temporary band kar diya hai.'
        }
        bot.answer_callback_query(call.id, f"{'OFF' if now_disabled else 'ON'}: {btn_key}")
        try:
            bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=build_button_control_markup())
        except Exception:
            pass
        return

    if data == 'admin_back_panel':
        bot.answer_callback_query(call.id)
        fake_msg = call.message
        fake_msg.text = '👑 𝗔𝗱𝗺𝗶𝗻 𝗣𝗮𝗻𝗲𝗹'
        fake_msg.from_user = call.from_user
        handle_all_messages(fake_msg)
        return

    admin_step_map = {
        'admin_sent_like': ('ADMIN_SENT_LIKE', '🎮 UID bhejein (e.g. `4232090116 ind`):'),
        'admin_set_active_plan': ('ADMIN_SET_ACTIVE_PLAN', '📦 Format: `<user_id> <ff_uid> <total_likes> [days]`'),
        'admin_cancel_plan': ('ADMIN_CANCEL_PLAN', '🚫 User ID bhejein jiska plan cancel karna hai:'),
        'admin_set_time': ('ADMIN_SET_TIME', '🕒 Custom AutoRun time `HH:MM` (ya `off`) bhejein:'),
        'admin_set_api': ('ADMIN_SET_API', '🔗 Naya Like API URL bhejein:'),
        'admin_set_info_api': ('ADMIN_SET_INFO_API', '🔍 Naya Info/Guild API URL bhejein:'),
        'admin_set_demo_price': ('ADMIN_SET_DEMO_PRICE', '🏷️ Demo plan price (number) bhejein:'),
        'admin_set_20like_5_price': ('ADMIN_SET_20LIKE_5_PRICE', '💲 20LIKE 5Rs plan price bhejein:'),
        'admin_set_daily_limit': ('ADMIN_SET_DAILY_LIMIT', '🚦 Daily like limit (number) bhejein:'),
        'admin_add_balance': ('ADMIN_ADD_BALANCE', '💰 Format: `<user_id> <amount>`'),
        'admin_add_channel': ('ADMIN_ADD_CHANNEL', '📢 Channel `@handle` bhejein:'),
        'admin_remove_channel': ('ADMIN_REMOVE_CHANNEL', '❌ Channel `@handle` bhejein:'),
        'admin_change_upi': ('ADMIN_SET_UPI', '💳 Naya UPI ID bhejein:'),
        'admin_set_refer': ('ADMIN_SET_REFER', '🎁 Referral bonus amount bhejein:'),
        'admin_create_redeem': ('ADMIN_CREATE_REDEEM', '🎁 Format: `CODE AMOUNT MAX_USES [MINUTES]`'),
        'admin_personal_msg': ('ADMIN_PERSONAL_MSG', '✉️ Format: `<user_id> <message>`'),
        'admin_broadcast': ('ADMIN_BROADCAST', '📢 Broadcast message bhejein:'),
    }

    if data == 'admin_view_plans':
        bot.answer_callback_query(call.id)
        lines = []
        for uid_k, plist in plan_progress.items():
            for p in get_user_plans(uid_k):
                if p.get('status') == 'Active':
                    lines.append(f"• `{uid_k}` | UID `{p['uid']}` | {p['plan']} | {p.get('delivered_total',0)}/{p['total_likes']}")
        txt = "\n".join(lines) if lines else "Koi active plan nahi hai."
        bot.send_message(user_id, f"📊 *Active Plans:*\n{txt}", parse_mode='Markdown')
        return

    if data in admin_step_map:
        step_name, prompt_txt = admin_step_map[data]
        pending_state[user_id] = {'step': step_name}
        bot.answer_callback_query(call.id)
        bot.send_message(user_id, prompt_txt, parse_mode='Markdown')
        return

    bot.answer_callback_query(call.id, "Action handled.")

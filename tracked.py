import asyncio
import datetime
import hashlib
import hmac
import html
import json
import os
import random
import re
import time
from urllib.parse import parse_qsl

import aiohttp
import dns.resolver
from aiohttp import web
from bson.objectid import ObjectId
from motor.motor_asyncio import AsyncIOMotorClient
from pyrogram import Client, enums, filters, idle
from pyrogram.errors import FloodWait, MessageNotModified
from pyrogram.types import CallbackQuery, ChatJoinRequest, ChatPermissions, Message

# ================= SAFE PVP FALLBACK =================
try:
    from pvp import MODES, Match
except ImportError:
    print("⚠️ WARNING: pvp.py not found! Using built-in fallback Match engine.")
    MODES = {
        "normal": {"rolls": 1, "low_wins": False},
        "crazy": {"rolls": 1, "low_wins": True},
        "double": {"rolls": 2, "low_wins": False},
        "double_crazy": {"rolls": 2, "low_wins": True},
        "triple": {"rolls": 3, "low_wins": False},
        "triple_crazy": {"rolls": 3, "low_wins": True},
    }

    class Match:
        def __init__(self, game: str, mode: str, target: int, stake: float, players: tuple[int, int]):
            self.game = game
            self.mode = mode
            self.target = int(target)
            self.stake = float(stake)
            self.players = players
            cfg = MODES.get(mode, MODES["normal"])
            self.rolls_needed = cfg["rolls"]
            self.low_wins = cfg["low_wins"]
            self.score = [0, 0]
            self.winner = None

        def play_round(self, mine: list[int], theirs: list[int]):
            s_mine = sum(mine)
            s_theirs = sum(theirs)
            if s_mine == s_theirs:
                return None
            if self.low_wins:
                round_win = 0 if s_mine < s_theirs else 1
            else:
                round_win = 0 if s_mine > s_theirs else 1
            self.score[round_win] += 1
            if self.score[0] >= self.target:
                self.winner = 0
            elif self.score[1] >= self.target:
                self.winner = 1
            return round_win

# ================= PYDROID 3 / ANDROID DNS FIX =================
try:
    dns.resolver.default_resolver = dns.resolver.Resolver(configure=False)
    dns.resolver.default_resolver.nameservers = ["8.8.8.8", "8.8.4.4"]
except Exception:
    pass

# ================= CONFIGURATION =================
BOT_TOKEN = os.environ.get("BOT_TOKEN", "9102679894:AAE3zU6FT7ZbvAMzvIGyXZdGpdUoa1letJQ").strip()
WEBAPP_BASE_URL = os.environ.get("WEBAPP_BASE_URL", "https://uu655tgfff33466ygu87ygv-production-300e19e8.up.railway.app").rstrip("/")

HELPER_BOT_TOKEN_1 = os.environ.get("HELPER_BOT_TOKEN_1", "9018656267:AAGi8Jv4g11t_0qy6E1_paI_SMfWXmtwK90")
HELPER_BOT_TOKEN_2 = os.environ.get("HELPER_BOT_TOKEN_2", "9202520474:AAEjlEB_KW08g6Y04sKS8UarRDEd45FwW40")
HELPER_BOT_TOKEN_3 = os.environ.get("HELPER_BOT_TOKEN_3", "9061949019:AAGg0-gz0Y_Nh_HxAEqhSkBtdy38t_DASRg")
ACTIVE_HELPER_TOKENS = [
    t.strip()
    for t in [HELPER_BOT_TOKEN_1, HELPER_BOT_TOKEN_2, HELPER_BOT_TOKEN_3]
    if t and t.strip()
]

API_ID = int(os.environ.get("API_ID", "35831190"))
API_HASH = os.environ.get("API_HASH", "f625657330797a7f149855cbdfcf9dae")
MONGO_URI = os.environ.get("MONGO_URI", "mongodb+srv://Cricket_231:Rohit1616%40@zolmdho.mongodb.net/?appName=Cluster0")
OWNER_ID = int(os.environ.get("OWNER_ID", "8686340235"))
TRACK_GROUP_ID = int(os.environ.get("TRACK_GROUP_ID", "-1003946482336"))
REQUIRED_USERNAME_TAG = "@redcube"
FSUB_CHANNEL = "@redcube_en"
GROUP_INVITE_LINK = "https://t.me/+2PY5iAWv_lBhZGQ8"
WIN_LOG_CHANNEL_ID = int(os.environ.get("WIN_LOG_CHANNEL_ID", "-1003954075033"))
BANNED_PROMOS = ["@raika", "@dices", "@booplay", "@axoms", "casino"]
CASINO_NAME = "@Redcube"

BONUS_COOLDOWN_SECONDS = 4 * 3600  # 4 hours
BASE_BONUS_COINS = 1500
EXTRA_REF_COINS = 250
VERIFY_PROMPT_COOLDOWN = 60  # seconds between auto-verify prompts per user/chat

# ================= HTTP SESSION & GAME STATE =================
HTTP_SESSION: aiohttp.ClientSession | None = None
BOT_USERNAME: str = ""
BOT_ID: int = 0
_helper_rr_index: int = 0

matches: dict[str, dict] = {}
user_match: dict[int, str] = {}
msg_owner: dict[tuple[int, int], int] = {}
busy: set[int] = set()
user_last_dice_time: dict[int, float] = {}
user_names: dict[int, str] = {}
auth_groups_cache: set[int] = set()
bot_banned_cache: set[int] = set()
verified_users_cache: set[int] = set()
bj_sessions: dict[int, dict] = {}
bj_lock: asyncio.Lock = asyncio.Lock()
pending_join_requests: dict[int, dict] = {}
giveaway_wizard: dict[int, dict] = {}
giveaway_captcha_sessions: dict[tuple[int, str], dict] = {}
giveaway_tasks: dict[str, asyncio.Task] = {}
pending_giveaway_reviews: dict[str, dict] = {}

# Duo & WebApp state
pending_duo_requests: dict[str, dict] = {}
duo_xp_cooldown: dict[int, float] = {}
active_webapp_sessions: dict[str, dict] = {}

# Anti-spam tracking for verification prompts and timer edits
last_verify_prompt_ts: dict[tuple[int, int], float] = {}
active_verify_prompt_msg: dict[tuple[int, int], int] = {}
last_rain_edit_state: dict[str, tuple[float, int, int]] = {}
last_gw_edit_state: dict[str, tuple[float, int, int]] = {}

# ================= PREMIUM EMOJIS DATA =================
PREMIUM_EMOJIS = {
    "✅": "5123248930124989216", "❌": "5210952531676504517",
    "⚠️": "5420323339723881652", "💰": "5893473283696759404",
    "⛓️": "6021344879689341042", "📊": "5895444149699612825",
    "👥": "6021690418398239007", "🤖": "5258093637450866522",
    "💡": "6023897907034330805", "🎟": "6021617983774791539",
    "👨‍💻": "5444965061749644170", "🔐": "6019568309417023812",
    "🎉": "6023579259115674297", "⏱": "6034973034257848185",
    "🎁": "6023826881160157558", "🏆": "5893376775781617954",
    "📅": "6023880246128810031", "🛡": "6019328362479097179",
    "👑": "6021428854889913572", "📈": "5938539885907415367",
    "✏️": "5879841310902324730", "🏦": "5332455502917949981",
    "📍": "6023989024765516223", "🆕": "5886306834410640699",
    "👋": "5247133031235329609", "🌐": "6019205852831947754",
    "➡️": "5807462045288766810", "🇬🇧": "5395560546865013953",
    "🇷🇺": "5267224089382116952", "🇮🇳": "6129782715035163979",
    "💎": "5298988357538328017", "🏠": "5258503720928288433",
    "📢": "5938589252328624108", "🔙": "5255703720078879038",
    "💧": "5334757303667232230", "🌧": "5393512611968995988",
    "⛈": "5224257782013769471", "🌩": "5089144476023128742",
    "🌨": "5839380464116175529", "🌦": "5258362837411045098",
    "☔": "5348289410955754971", "🎮": "5258508428212445001",
    "🎲": "5960608239623082921", "👎": "5084577224980431440",
    "🤝": "5974565221182741203", "🪙": "4918300654197277832",
    "1️⃣": "5393089050884202480", "2️⃣": "5361902709232377443",
    "👤": "4913497231492908158", "🌊": "5262553290972875718",
    "💀": "5042209657527993345", "⭕️": "5435993158536143379",
    "💼": "5938492039971737551", "ℹ️": "6028435952299413210",
    "ℹ": "6028435952299413210", "⏳": "6113844439292054570",
    "💸": "5798678875823153004", "📥": "5879841310902324730",
    "📤": "5879841310902324730", "🔄": "6030657343744644592",
    "🔁": "6030657343744644592", "💬": "6034831751308644168",
    "🎰": "5258356394959957754", "💣": "5879841310902324730",
    "🔒": "5879841310902324730", "💲": "5879841310902324730",
    "⭐": "5879841310902324730", "🌀": "5879841310902324730",
    "🔴": "5879841310902324730", "⚫": "5879841310902324730",
    "🟢": "5879841310902324730", "⬆️": "5879841310902324730",
    "🖼": "5879841310902324730", "⚙️": "5879841310902324730",
    "🔗": "6021344879689341042"
}


def pe(emoji_char: str) -> str:
    eid = PREMIUM_EMOJIS.get(emoji_char)
    if eid:
        return f'<tg-emoji emoji-id="{eid}">{emoji_char}</tg-emoji>'
    return emoji_char


def get_game_emo(game: str) -> str:
    mapping = {"dice": "🎲", "basket": "🏀", "bask": "🏀", "football": "⚽", "bowl": "🎳", "dart": "🎯", "slot": "🎰"}
    return mapping.get(game, "🎲")


def game_pe(game: str) -> str:
    return pe(get_game_emo(game))


def usd(amount: float) -> str:
    return f"{amount:,.2f}"


def get_mode_label(mode: str) -> str:
    labels = {"normal": "Normal", "crazy": "Crazy", "double": "Double", "double_crazy": "Double Crazy", "triple": "Triple", "triple_crazy": "Triple Crazy"}
    return labels.get(mode, "Normal")


def calc_bonus_coins(ref_count: int) -> int:
    if ref_count <= 0:
        return BASE_BONUS_COINS
    return BASE_BONUS_COINS + (ref_count * EXTRA_REF_COINS)


def mention(uid: int, name: str = None) -> str:
    label = name or user_names.get(uid) or "Player"
    return f'<a href="tg://user?id={uid}">{html.escape(str(label))}</a>'


def format_admin_tag(uid: int, u_obj=None) -> str:
    if u_obj:
        if getattr(u_obj, "username", None):
            return f"@{html.escape(str(u_obj.username))} (<code>{uid}</code>)"
        full_nm = (getattr(u_obj, "first_name", "") or "").strip()
        if getattr(u_obj, "last_name", None):
            full_nm = f"{full_nm} {u_obj.last_name}".strip()
        if full_nm:
            return f"<a href='tg://user?id={uid}'>{html.escape(full_nm)}</a> (<code>{uid}</code>)"
    nm = user_names.get(uid) or "Admin"
    return f"<a href='tg://user?id={uid}'>{html.escape(nm)}</a> (<code>{uid}</code>)"


def _pick_helper_token() -> str | None:
    global _helper_rr_index
    if not ACTIVE_HELPER_TOKENS:
        return None
    tok = ACTIVE_HELPER_TOKENS[_helper_rr_index % len(ACTIVE_HELPER_TOKENS)]
    _helper_rr_index += 1
    return tok


# ================= HTTP REQUEST ENGINE =================
async def get_session() -> aiohttp.ClientSession:
    global HTTP_SESSION
    if HTTP_SESSION is None or HTTP_SESSION.closed:
        connector = aiohttp.TCPConnector(limit=500, ttl_dns_cache=300)
        timeout = aiohttp.ClientTimeout(total=10, connect=4)
        HTTP_SESSION = aiohttp.ClientSession(connector=connector, timeout=timeout)
    return HTTP_SESSION


api_semaphore = asyncio.Semaphore(50)


async def tg(method: str, use_helper: bool = False, helper_token: str | None = None, retries: int = 1, **params):
    async with api_semaphore:
        clean = {k: v for k, v in params.items() if v is not None}
        tok = BOT_TOKEN
        if helper_token:
            tok = helper_token
        elif use_helper and ACTIVE_HELPER_TOKENS:
            tok = _pick_helper_token() or BOT_TOKEN
        base = f"https://api.telegram.org/bot{tok}/"
        req_timeout = 6
        for attempt in range(retries + 1):
            try:
                s = await get_session()
                async with s.post(base + method, json=clean, timeout=req_timeout) as r:
                    res = await r.json()
                    if res.get("ok"):
                        return res["result"]
                    retry_after = res.get("parameters", {}).get("retry_after")
                    if retry_after and attempt < retries:
                        await asyncio.sleep(min(float(retry_after), 4.0))
                        continue
                    raise RuntimeError(res.get("description", str(res)))
            except (asyncio.TimeoutError, aiohttp.ClientError) as e:
                if attempt < retries:
                    await asyncio.sleep(0.2)
                    continue
                raise RuntimeError(f"Network timeout on {method}: {e}")


# ================= BUTTON & KEYBOARD GENERATORS =================
def btn(text: str, data: str = None, style: str = None, url: str = None, icon: str = None, web_app_url: str = None) -> dict:
    b = {"text": str(text)}
    if web_app_url:
        b["web_app"] = {"url": str(web_app_url)}
    elif url:
        b["url"] = str(url)
    else:
        b["callback_data"] = str(data) if data else "noop"
    if style:
        b["style"] = style
    if icon and icon in PREMIUM_EMOJIS:
        b["icon_custom_emoji_id"] = PREMIUM_EMOJIS[icon]
    return b


def kb(*rows) -> dict:
    board = []
    for row in rows:
        r = []
        for item in row:
            if isinstance(item, dict):
                r.append(item)
            elif len(item) >= 4:
                r.append(btn(item[0], item[1], style=item[2], icon=item[3]))
            elif len(item) == 3:
                r.append(btn(item[0], item[1], style=item[2]))
            elif len(item) == 2:
                r.append(btn(item[0], item[1]))
            elif len(item) == 1:
                r.append(btn(item[0], item[0]))
        if r:
            board.append(r)
    return {"inline_keyboard": board}


async def send_msg(chat_id: int, text: str, markup=None, parse_mode="HTML", reply_to: int = None, owner_id: int = None, disable_web_page_preview=True):
    try:
        res = await tg("sendMessage", chat_id=chat_id, text=text, reply_markup=markup, parse_mode=parse_mode, reply_to_message_id=reply_to, disable_web_page_preview=disable_web_page_preview)
        if owner_id and res and "message_id" in res:
            msg_owner[(chat_id, res["message_id"])] = owner_id
        return res
    except Exception as e:
        if reply_to is not None:
            try:
                res = await tg("sendMessage", chat_id=chat_id, text=text, reply_markup=markup, parse_mode=parse_mode, disable_web_page_preview=disable_web_page_preview)
                if owner_id and res and "message_id" in res:
                    msg_owner[(chat_id, res["message_id"])] = owner_id
                return res
            except Exception as e2:
                print(f"[send_msg retry error] chat={chat_id}: {e2}")
                return None
        print(f"[send_msg error] chat={chat_id}: {e}")
        return None


async def send_photo_msg(chat_id: int, photo: str, caption: str = "", markup=None, parse_mode="HTML", reply_to: int = None):
    try:
        res = await tg("sendPhoto", chat_id=chat_id, photo=photo, caption=caption, reply_markup=markup, parse_mode=parse_mode, reply_to_message_id=reply_to)
        return res
    except Exception as e:
        print(f"[send_photo_msg error] chat={chat_id}: {e}")
        return await send_msg(chat_id, caption, markup=markup, parse_mode=parse_mode, reply_to=reply_to)


async def edit_msg(chat_id: int, message_id: int, text: str, markup=None, parse_mode="HTML", owner_id: int = None, disable_web_page_preview=True):
    try:
        res = await tg("editMessageText", chat_id=chat_id, message_id=message_id, text=text, reply_markup=markup, parse_mode=parse_mode, disable_web_page_preview=disable_web_page_preview)
        if owner_id:
            msg_owner[(chat_id, message_id)] = owner_id
        return res
    except Exception as e:
        err_str = str(e).lower()
        if "message is not modified" in err_str or "message_not_modified" in err_str:
            return None
        return await send_msg(chat_id, text, markup=markup, parse_mode=parse_mode, owner_id=owner_id, disable_web_page_preview=disable_web_page_preview)


async def edit_giveaway_post(chat_id: int, message_id: int, text: str, markup=None, is_photo: bool = False):
    try:
        if is_photo:
            return await tg("editMessageCaption", retries=0, chat_id=chat_id, message_id=message_id, caption=text, reply_markup=markup, parse_mode="HTML")
        return await tg("editMessageText", retries=0, chat_id=chat_id, message_id=message_id, text=text, reply_markup=markup, parse_mode="HTML", disable_web_page_preview=True)
    except Exception as e:
        err_str = str(e).lower()
        if "message is not modified" in err_str or "message_not_modified" in err_str:
            return None
        return None


async def clear_buttons(chat_id: int, message_id: int):
    if not message_id:
        return
    try:
        await tg("editMessageReplyMarkup", chat_id=chat_id, message_id=message_id, reply_markup=None, retries=0)
    except Exception:
        pass


async def del_msg(chat_id: int, message_id: int):
    try:
        await tg("deleteMessage", chat_id=chat_id, message_id=message_id, retries=0)
    except Exception:
        pass


async def answer_cb(cb_id: str, text: str = None, show_alert: bool = True):
    try:
        await tg("answerCallbackQuery", callback_query_id=cb_id, text=text, show_alert=show_alert, retries=0)
    except Exception:
        pass


# ================= INITIALIZATION =================
loop = asyncio.new_event_loop()
asyncio.set_event_loop(loop)

app = Client(
    "my_advanc97678e6d_bot",
    api_id=API_ID,
    api_hash=API_HASH,
    bot_token=BOT_TOKEN,
    sleep_threshold=30
)

client = AsyncIOMotorClient(MONGO_URI, maxPoolSize=500, minPoolSize=20, serverSelectionTimeoutMS=5000, io_loop=loop)
db = client["Advanced56BotDB"]
users_db = db["users"]
admins_db = db["admins"]
config_db = db["config"]
activity_db = db["activity"]
auth_groups_db = db["authorized_groups"]
rain_db = db["rain_events"]
games_db = db["games"]
giveaways_db = db["giveaways"]
duos_db = db["duos"]

user_states: dict[int, dict] = {}
active_tickets: dict[int, int] = {}
pending_tickets: dict[int, dict] = {}
user_langs: dict[int, str] = {}

admin_ticket_msgs: dict[int, list] = {}
pending_withdrawals: dict[int, dict] = {}

processed_msgs: dict[int | str, float] = {}
processed_cbs: dict[tuple[int, str], float] = {}
ldb_cache: dict[str, dict] = {}
ADMIN_CACHE = {"data": [], "time": 0.0}
CONFIG_CACHE = {"data": None, "time": 0.0}


# ================= AUTO WEB APP VERIFICATION (ONE-TIME DB LOCK) & ALT IP TRACKER =================
def get_client_ip(request: web.Request) -> str:
    for header in ("CF-Connecting-IP", "X-Real-IP", "X-Forwarded-For"):
        val = request.headers.get(header)
        if val:
            first_ip = val.split(",")[0].strip()
            if first_ip:
                return first_ip
    peername = request.transport.get_extra_info("peername") if request.transport else None
    if peername and isinstance(peername, (tuple, list)) and len(peername) > 0:
        return str(peername[0])
    return "unknown"


def verify_telegram_webapp_init_data(init_data: str, fallback_uid: int | None = None, max_age_sec: int = 604800) -> tuple[bool, int | None, dict]:
    if not init_data:
        return False, None, {}
    try:
        parsed = dict(parse_qsl(init_data, keep_blank_values=True))
        received_hash = parsed.pop("hash", None)
        if not received_hash:
            return False, None, {}

        auth_date_raw = parsed.get("auth_date")
        if auth_date_raw:
            try:
                auth_date = int(auth_date_raw)
                if auth_date > 0 and (int(time.time()) - auth_date) > max_age_sec:
                    return False, None, {}
            except Exception:
                pass

        data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(parsed.items()))
        secret_key = hmac.new(b"WebAppData", BOT_TOKEN.encode("utf-8"), hashlib.sha256).digest()
        computed_hash = hmac.new(secret_key, data_check_string.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(computed_hash, received_hash):
            return False, None, {}

        user_raw = parsed.get("user")
        if not user_raw:
            return False, None, {}

        u_obj = json.loads(user_raw)
        uid = int(u_obj["id"])
        if fallback_uid and int(fallback_uid) != uid:
            return False, None, {}
        return True, uid, u_obj
    except Exception:
        return False, None, {}


async def is_ip_verified(user_id: int) -> bool:
    if not user_id:
        return False
    if user_id in verified_users_cache:
        return True
    if await is_admin(user_id):
        verified_users_cache.add(user_id)
        return True
    try:
        doc = await users_db.find_one({"user_id": user_id}, {"ip_verified": 1, "verified": 1})
        if doc and (doc.get("ip_verified") is True or doc.get("verified") is True):
            verified_users_cache.add(user_id)
            return True
    except Exception:
        pass
    return False


async def mark_user_permanently_verified(user_id: int, extra_set: dict | None = None, set_on_insert: dict | None = None):
    verified_users_cache.add(user_id)
    now_ts = time.time()
    set_fields = {
        "ip_verified": True,
        "verified": True,
        "permanently_verified": True,
        "ip_verified_at": now_ts,
    }
    if extra_set:
        set_fields.update(extra_set)

    insert_fields = {
        "user_id": user_id, "balance": 0.0, "coin_balance": 0.0, "points": 0,
        "bio_link": None, "affiliates": [],
        "fake_affiliates": [], "left_affiliates": [], "lang": "en",
        "won_draw": False, "ever_joined_group": False, "wagered": 0.0,
        "coin_wagered": 0.0, "coin_won": 0.0, "daily_coin_wagered": 0.0,
        "weekly_coin_wagered": 0.0, "last_wager_date": "",
        "total_deposited": 0.0, "total_withdrawn": 0.0,
        "last_bonus_claim": 0, "bonus_ref_offset": 0,
        "weekly_referrals": 0, "bot_banned": False
    }
    if set_on_insert:
        for k, v in set_on_insert.items():
            if k not in set_fields:
                insert_fields[k] = v

    await users_db.update_one(
        {"user_id": user_id},
        {"$set": set_fields, "$setOnInsert": insert_fields},
        upsert=True
    )


def get_verify_start_link() -> str:
    uname = BOT_USERNAME or (BOT_TOKEN.split(":")[0] if ":" in BOT_TOKEN else "Bot")
    return f"https://t.me/{uname}?start=verify"


def get_auto_verify_keyboard(user_id: int, is_group_prompt: bool = False) -> dict:
    if is_group_prompt:
        start_url = get_verify_start_link()
        return {
            "inline_keyboard": [
                [btn("Verify in Bot", url=start_url, style="success", icon="✅")]
            ]
        }
    webapp_url = f"{WEBAPP_BASE_URL}/verify-app?uid={user_id}"
    return {
        "inline_keyboard": [
            [btn("Verify", style="success", icon="✅", web_app_url=webapp_url)]
        ]
    }


async def send_auto_verify_prompt(chat_id: int, user_id: int, reply_to: int | None = None, force: bool = False, is_group_prompt: bool = False):
    if await is_ip_verified(user_id):
        return None

    key = (chat_id, user_id)
    now = time.monotonic()
    last_ts = last_verify_prompt_ts.get(key, 0.0)
    if not force and (now - last_ts) < VERIFY_PROMPT_COOLDOWN:
        return None
    last_verify_prompt_ts[key] = now

    if is_group_prompt:
        text = (
            f"{pe('🛡')} <b>Account Verification Required</b>\n\n"
            "You are not verified yet. Tap the button below to open the bot and verify your account."
        )
    else:
        text = (
            f"{pe('🛡')} <b>Account Verification Required</b>\n\n"
            "Tap <b>Verify</b> below — your account will verify automatically as soon as the Web App opens."
        )
    markup = get_auto_verify_keyboard(user_id, is_group_prompt=is_group_prompt)

    prev_mid = active_verify_prompt_msg.get(key)
    if prev_mid and not force:
        try:
            res = await tg("editMessageText", retries=0, chat_id=chat_id, message_id=prev_mid, text=text, reply_markup=markup, parse_mode="HTML", disable_web_page_preview=True)
            if res and "message_id" in res:
                msg_owner[(chat_id, res["message_id"])] = user_id
                return res
        except Exception:
            pass

    sent = await send_msg(chat_id, text, markup=markup, reply_to=reply_to, owner_id=user_id)
    if sent and "message_id" in sent:
        active_verify_prompt_msg[key] = sent["message_id"]
    return sent


async def enforce_auto_verify(client: Client, message: Message) -> bool:
    if not message or not message.from_user:
        return False
    uid = message.from_user.id
    if await is_bot_banned(uid):
        return True
    if await is_ip_verified(uid):
        return True
    if message.chat.type != enums.ChatType.PRIVATE:
        await send_auto_verify_prompt(message.chat.id, uid, reply_to=message.id, is_group_prompt=True)
        return False
    await send_auto_verify_prompt(message.chat.id, uid, reply_to=message.id, is_group_prompt=False)
    return False


async def find_linked_alt_accounts(target_uid: int, u_doc: dict | None = None) -> list[dict]:
    doc = u_doc or await users_db.find_one({"user_id": target_uid}) or {}
    query_clauses = []
    last_ip = (doc.get("last_ip") or "").strip()
    if last_ip and last_ip != "unknown":
        query_clauses.append({"last_ip": last_ip})

    aff_list = doc.get("affiliates") or []
    if aff_list:
        query_clauses.append({"user_id": {"$in": aff_list}})
    query_clauses.append({"affiliates": target_uid})

    if not query_clauses:
        return []

    return await users_db.find(
        {"user_id": {"$ne": target_uid}, "$or": query_clauses},
        {"user_id": 1, "name": 1, "last_ip": 1, "bot_banned": 1}
    ).to_list(length=25)


async def alert_admins_alt_ip(new_uid: int, new_user_obj: dict, ip_addr: str, alt_docs: list[dict]):
    if not ip_addr or ip_addr == "unknown" or not alt_docs:
        return
    new_doc = await users_db.find_one({"user_id": new_uid}) or {}
    new_name = html.escape(
        (new_user_obj.get("first_name") or "")
        + (f" {new_user_obj['last_name']}" if new_user_obj.get("last_name") else "")
        or new_doc.get("name")
        or "User"
    )
    new_uname = f"@{html.escape(new_user_obj['username'])}" if new_user_obj.get("username") else "N/A"

    alt_lines = []
    for idx, d in enumerate(alt_docs, 1):
        a_uid = d.get("user_id")
        a_name = html.escape(await fetch_real_name(a_uid, d.get("name")))
        alt_lines.append(f"{idx}. <a href='tg://user?id={a_uid}'>{a_name}</a> (<code>{a_uid}</code>)")

    alert_text = (
        f"{pe('⚠️')} <b>ALT ACCOUNT DETECTED (SAME IP)</b>\n\n"
        f"{pe('🌐')} <b>IP Address:</b> <code>{html.escape(ip_addr)}</code>\n"
        f"{pe('👤')} <b>New Verified User:</b> <a href='tg://user?id={new_uid}'>{new_name}</a> (<code>{new_uid}</code>)\n"
        f"• <b>Username:</b> <code>{new_uname}</code>\n\n"
        f"{pe('👥')} <b>Existing Accounts on Same IP:</b>\n" + "\n".join(alt_lines)
    )
    admin_ids = await get_all_admin_ids()
    for a_id in admin_ids:
        try:
            await send_msg(a_id, alert_text)
        except Exception:
            pass


# ================= PREMIUM EMOJIS / LANGUAGE DICTIONARY =================
TR = {
    "en": {
        "welcome_head": f"Welcome <b>{{name}}</b>! {pe('👋')}\n\n",
        "welcome": f"{pe('✅')} <b>Welcome to the Tracker Bot!</b>\n\nTo verify your account:\n1. Add <code>{{tag}}</code> to your Telegram Name.\n2. Add this link to your Bio: {{link}}\n\nUse the buttons below to navigate.",
        "lang_set": f"{pe('✅')} Language set to English.",
        "verify_ok": f"{pe('✅')} <b>Verification Successful!</b> Your name and bio are now being tracked.",
        "verify_fail": f"{pe('❌')} <b>Verification Failed:</b>\nPlease ensure your name contains <code>{{tag}}</code> and your bio has the tracking link.",
        "help": f"{pe('✏️')} <b>Available Commands:</b>\n/start - Open Menu\n/lang - Change Language\n/verify - Verify profile\n/affiliate - Get referral link\n/leaderboard - View Activity\n/bal - Check balance\n/bonus - Claim free coins\n/tip - Tip coins to a user\n/bj - Play Blackjack\n/plinko - Play Plinko Web App\n/mines - Play Mines Web App\n/duo - Show your duo card\n/reqduo - Request a duo\n/duolb - Duo leaderboard\n/rep - Give daily rep to a duo\n/duotheme - Change duo type\n/duostyle - Change duo card style\n/unduo - End your duo\n/support - Contact support\n/close - Close active ticket\n/profile - View Stats",
        "affiliate_link": f"{pe('⛓️')} <b>Your Personal Affiliate Link:</b>\n{{link}}\n\nShare this to invite users. We automatically track valid invites.",
        "affiliate_stats": f"{pe('📊')} <b>Affiliate Stats:</b>\n{pe('👥')} Real Invites: {{real}}\n{pe('❌')} Left Members: {{left}}\n{pe('🤖')} Fake/Filtered: {{fake}}\n\n{pe('💡')} You get ${{reward}} for every {{req}} valid members.",
        "affiliate_disabled": f"{pe('⚠️')} <b>Affiliate system is currently disabled by admins.</b>",
        "sup_ask": f"{pe('✏️')} Please describe your issue in a single message. (Reason for support):",
        "sup_sent": f"{pe('✅')} Your request has been sent to the admins. Ticket Number: <b>{{tkt}}</b>\nPlease wait for an admin to accept it.",
        "sup_pending": f"{pe('⚠️')} You already have a pending or active support ticket. Please wait until it is resolved.",
        "tkt_joined": f"{pe('👨‍💻')} <b>An admin has joined the chat!</b>\nYou can now talk directly to them.",
        "tkt_closed": f"{pe('🔐')} <b>Your ticket has been closed.</b>",
        "tkt_rejected": f"{pe('❌')} <b>Your ticket ({{tkt}}) has been rejected by an admin.</b>",
        "draw_none": "No draw results available yet.",
        "draw_res": f"{pe('🎉')} <b>DAILY DRAW RESULTS</b> {pe('🎉')}\n\n{pe('⏱')} <b>Time:</b> {{time}}\n{pe('👥')} <b>Total Participants:</b> {{total}}\n{pe('🎁')} <b>Prize:</b> ${{amt}} each\n\n{pe('🏆')} <b>Winners:</b>\n{{winners}}",
        "wd_app_tx": f"{pe('✅')} <b>Withdrawal Approved!</b>\n\nAmount: <b>${{amount}}</b>\nTransaction Link: {{tx_link}}",
        "wd_rej_refund": f"{pe('❌')} <b>Withdrawal Rejected!</b>\nAmount: ${{amount}}\nReason: {{reason}}\nFunds refunded to your wallet.",
        "wd_rej_norefund": f"{pe('❌')} <b>Withdrawal Rejected!</b>\nAmount: ${{amount}}\nReason: {{reason}}\nFunds were not refunded.",
        "bonus_text": f"{pe('🎁')} <b>Free Coin Bonus</b>\n\nClaim <b>1,500 Coins</b> every <b>4 hours</b>! Each referral adds <b>+250 Coins</b> and claiming resets the 4-hour timer.",
        "btn_verify": "Verify",
        "btn_affiliate": "Affiliate",
        "btn_leaderboard": "Leaderboard",
        "btn_draw": "Draw",
        "btn_support": "Support",
        "btn_language": "Language",
        "btn_daily": "Daily",
        "btn_weekly": "Weekly",
        "btn_monthly": "Monthly",
        "btn_coins": "Coins",
        "btn_messages": "Messages",
        "btn_back": "Back",
        "not_your_btn": "This button is not yours!"
    },
    "ru": {
        "welcome_head": f"Добро пожаловать <b>{{name}}</b>! {pe('👋')}\n\n",
        "welcome": f"{pe('✅')} <b>Добро пожаловать в Tracker Bot!</b>\n\nДля верификации аккаунта:\n1. Добавьте <code>{{tag}}</code> в ваше имя.\n2. Добавьте эту ссылку в Bio: {{link}}\n\nИспользуйте кнопки ниже.",
        "lang_set": f"{pe('✅')} Язык изменен на Русский.",
        "verify_ok": f"{pe('✅')} <b>Верификация пройдена!</b> Ваше имя и Bio отслеживаются.",
        "verify_fail": f"{pe('❌')} <b>Ошибка верификации:</b>\nУбедитесь, что ваше имя содержит <code>{{tag}}</code>, а в Bio есть ссылка.",
        "help": f"{pe('✏️')} <b>Команды:</b>\n/start - Меню\n/lang - Сменить язык\n/verify - Верификация\n/affiliate - Реферальная ссылка\n/leaderboard - Таблица лидеров\n/bal - Баланс\n/bonus - Бесплатные монеты\n/tip - Перевод монет\n/bj - Блэкджек\n/support - Поддержка\n/close - Закрыть тикет\n/profile - Статистика",
        "affiliate_link": f"{pe('⛓️')} <b>Ваша реферальная ссылка:</b>\n{{link}}\n\nПоделитесь ею для приглашения. Мы автоматически учитываем валидных пользователей.",
        "affiliate_stats": f"{pe('📊')} <b>Статистика:</b>\n{pe('👥')} Реальные: {{real}}\n{pe('❌')} Покинули: {{left}}\n{pe('🤖')} Фейки: {{fake}}\n\n{pe('💡')} Вы получаете ${{reward}} за каждых {{req}} пользователей.",
        "affiliate_disabled": f"{pe('⚠️')} <b>Партнерская система в настоящее время отключена администраторами.</b>",
        "sup_ask": f"{pe('✏️')} Пожалуйста, опишите вашу проблему в одном сообщении (Причина обращения):",
        "sup_sent": f"{pe('✅')} Ваш запрос отправлен. Номер тикета: <b>{{tkt}}</b>\nПожалуйста, подождите ответа.",
        "sup_pending": f"{pe('⚠️')} У вас уже есть активный тикет. Дождитесь его закрытия.",
        "tkt_joined": f"{pe('👨‍💻')} <b>Администратор подключился!</b>\nТеперь вы можете общаться с ним.",
        "tkt_closed": f"{pe('🔐')} <b>Ваш тикет закрыт.</b>",
        "tkt_rejected": f"{pe('❌')} <b>Ваш тикет ({{tkt}}) был отклонен администратором.</b>",
        "draw_none": "Результаты розыгрыша пока недоступны.",
        "draw_res": f"{pe('🎉')} <b>РЕЗУЛЬТАТЫ РОЗЫГРЫША</b> {pe('🎉')}\n\n{pe('⏱')} <b>Время:</b> {{time}}\n{pe('👥')} <b>Участников:</b> {{total}}\n{pe('🎁')} <b>Приз:</b> ${{amt}} каждому\n\n{pe('🏆')} <b>Победители:</b>\n{{winners}}",
        "wd_app_tx": f"{pe('✅')} <b>Вывод одобрен!</b>\n\nСумма: <b>${{amount}}</b>\nСсылка на транзакцию: {{tx_link}}",
        "wd_rej_refund": f"{pe('❌')} <b>Вывод отклонен!</b>\nСумма: ${{amount}}\nПричина: {{reason}}\nСредства возвращены.",
        "wd_rej_norefund": f"{pe('❌')} <b>Вывод отклонен!</b>\nСумма: ${{amount}}\nПричина: {{reason}}\nСредства не возвращены.",
        "bonus_text": f"{pe('🎁')} <b>Бесплатный бонус</b>\n\nПолучайте <b>1,500 монет</b> каждые <b>4 часа</b>! Каждый реферал добавляет <b>+250 монет</b>, а получение сбрасывает таймер на 4 часа.",
        "btn_verify": "Проверить",
        "btn_affiliate": "Реферал",
        "btn_leaderboard": "Таблица",
        "btn_draw": "Розыгрыш",
        "btn_support": "Поддержка",
        "btn_language": "Язык",
        "btn_daily": "День",
        "btn_weekly": "Неделя",
        "btn_monthly": "Месяц",
        "btn_coins": "Монеты",
        "btn_messages": "Сообщения",
        "btn_back": "Назад",
        "not_your_btn": "This button is not yours!"
    },
    "hi": {
        "welcome_head": f"Welcome <b>{{name}}</b>! {pe('👋')}\n\n",
        "welcome": f"{pe('✅')} <b>Welcome to the Tracker Bot!</b>\n\nTo verify your account:\n1. Add <code>{{tag}}</code> to your Telegram Name.\n2. Add this link to your Bio: {{link}}\n\nUse the buttons below to navigate.",
        "lang_set": f"{pe('✅')} Language set to Hindi.",
        "verify_ok": f"{pe('✅')} <b>Verification Successful!</b> Your name and bio are now being tracked.",
        "verify_fail": f"{pe('❌')} <b>Verification Failed:</b>\nPlease ensure your name contains <code>{{tag}}</code> and your bio has the tracking link.",
        "help": f"{pe('✏️')} <b>Available Commands:</b>\n/start - Open Menu\n/lang - Change Language\n/verify - Verify profile\n/affiliate - Get referral link\n/leaderboard - View Activity\n/bal - Check balance\n/bonus - Claim free coins\n/tip - Tip coins to a user\n/bj - Play Blackjack\n/plinko - Play Plinko Web App\n/mines - Play Mines Web App\n/duo - Show your duo card\n/reqduo - Request a duo\n/duolb - Duo leaderboard\n/rep - Give daily rep to a duo\n/duotheme - Change duo type\n/duostyle - Change duo card style\n/unduo - End your duo\n/support - Contact support\n/close - Close active ticket\n/profile - View Stats",
        "affiliate_link": f"{pe('⛓️')} <b>Your Personal Affiliate Link:</b>\n{{link}}\n\nShare this to invite users. We automatically track valid invites.",
        "affiliate_stats": f"{pe('📊')} <b>Affiliate Stats:</b>\n{pe('👥')} Real Invites: {{real}}\n{pe('❌')} Left Members: {{left}}\n{pe('🤖')} Fake/Filtered: {{fake}}\n\n{pe('💡')} You get ${{reward}} for every {{req}} valid members.",
        "affiliate_disabled": f"{pe('⚠️')} <b>Affiliate system is currently disabled by admins.</b>",
        "sup_ask": f"{pe('✏️')} Please describe your issue in a single message. (Reason for support):",
        "sup_sent": f"{pe('✅')} Your request has been sent to the admins. Ticket Number: <b>{{tkt}}</b>\nPlease wait for an admin to accept it.",
        "sup_pending": f"{pe('⚠️')} You already have a pending or active support ticket. Please wait until it is resolved.",
        "tkt_joined": f"{pe('👨‍💻')} <b>An admin has joined the chat!</b>\nYou can now talk directly to them.",
        "tkt_closed": f"{pe('🔐')} <b>Your ticket has been closed.</b>",
        "tkt_rejected": f"{pe('❌')} <b>Your ticket ({{tkt}}) has been rejected by an admin.</b>",
        "draw_none": "No draw results available yet.",
        "draw_res": f"{pe('🎉')} <b>DAILY DRAW RESULTS</b> {pe('🎉')}\n\n{pe('⏱')} <b>Time:</b> {{time}}\n{pe('👥')} <b>Total Participants:</b> {{total}}\n{pe('🎁')} <b>Prize:</b> ${{amt}} each\n\n{pe('🏆')} <b>Winners:</b>\n{{winners}}",
        "wd_app_tx": f"{pe('✅')} <b>Withdrawal Approved!</b>\n\nAmount: <b>${{amount}}</b>\nTransaction Link: {{tx_link}}",
        "wd_rej_refund": f"{pe('❌')} <b>Withdrawal Rejected!</b>\nAmount: ${{amount}}\nReason: {{reason}}\nFunds refunded to your wallet.",
        "wd_rej_norefund": f"{pe('❌')} <b>Withdrawal Rejected!</b>\nAmount: ${{amount}}\nReason: {{reason}}\nFunds were not refunded.",
        "bonus_text": f"{pe('🎁')} <b>Free Coin Bonus</b>\n\nClaim <b>1,500 Coins</b> every <b>4 hours</b>! Each referral adds <b>+250 Coins</b> and claiming resets the 4-hour timer.",
        "btn_verify": "Verify",
        "btn_affiliate": "Affiliate",
        "btn_leaderboard": "Leaderboard",
        "btn_draw": "Draw",
        "btn_support": "Support",
        "btn_language": "Language",
        "btn_daily": "Daily",
        "btn_weekly": "Weekly",
        "btn_monthly": "Monthly",
        "btn_coins": "Coins",
        "btn_messages": "Messages",
        "btn_back": "Back",
        "not_your_btn": "This button is not yours!"
    }
}


# ================= HELPER FUNCTIONS =================
async def get_all_admin_ids() -> list[int]:
    try:
        admins = await admins_db.find().to_list(100)
        ids = [a["user_id"] for a in admins if a.get("user_id")]
    except Exception:
        ids = []
    if OWNER_ID and OWNER_ID not in ids:
        ids.append(OWNER_ID)
    return list(set(ids))


async def _update_all_admin_wd_panels(wd_info: dict | None, text: str):
    if not wd_info:
        return
    admin_msgs = wd_info.get("admin_msgs") or []
    for item in admin_msgs:
        a_chat = item.get("chat_id")
        a_mid = item.get("message_id")
        if a_chat and a_mid:
            try:
                await edit_msg(a_chat, a_mid, text, markup=None, disable_web_page_preview=False)
            except Exception:
                pass


async def is_bot_banned(user_id: int) -> bool:
    if not user_id or user_id == OWNER_ID:
        return False
    if user_id in bot_banned_cache:
        return True
    try:
        doc = await users_db.find_one({"user_id": user_id}, {"bot_banned": 1})
        if doc and doc.get("bot_banned"):
            bot_banned_cache.add(user_id)
            return True
    except Exception:
        pass
    return False


async def check_double_msg(key_id: int | str) -> bool:
    now = time.time()
    last = processed_msgs.get(key_id, 0.0)
    if now - last < 0.05:
        return True
    processed_msgs[key_id] = now
    if len(processed_msgs) > 5000:
        cutoff = now - 30
        stale = [k for k, v in processed_msgs.items() if v < cutoff]
        for k in stale:
            processed_msgs.pop(k, None)
    return False


async def check_double_cb(user_id: int, cb_data: str) -> bool:
    now = time.time()
    key = (user_id, cb_data)
    last = processed_cbs.get(key, 0.0)
    if now - last < 0.08:
        return True
    processed_cbs[key] = now
    return False


async def is_admin(user_id):
    if user_id == OWNER_ID:
        return True
    now = time.time()
    if now - ADMIN_CACHE["time"] > 300:
        try:
            admins = await admins_db.find().to_list(100)
            ADMIN_CACHE["data"] = [a["user_id"] for a in admins]
            ADMIN_CACHE["time"] = now
        except Exception:
            pass
    return user_id in ADMIN_CACHE["data"]


async def is_group_authorized(chat_id: int) -> bool:
    if chat_id > 0:
        return True
    if chat_id == TRACK_GROUP_ID:
        return True
    if chat_id in auth_groups_cache:
        return True
    try:
        doc = await auth_groups_db.find_one({"chat_id": chat_id})
        if doc and doc.get("authorized"):
            auth_groups_cache.add(chat_id)
            return True
    except Exception:
        pass
    return False


async def get_lang(user_id):
    if user_id in user_langs:
        return user_langs[user_id]
    try:
        user = await users_db.find_one({"user_id": user_id})
        l = user.get("lang", "en") if user else "en"
    except Exception:
        l = "en"
    if l not in TR:
        l = "en"
    user_langs[user_id] = l
    return l


async def get_config():
    global CONFIG_CACHE
    now = time.time()
    if CONFIG_CACHE["data"] and now - CONFIG_CACHE["time"] < 60:
        return CONFIG_CACHE["data"]
    conf = None
    try:
        conf = await config_db.find_one({"_id": "settings"})
    except Exception:
        pass
    if not conf:
        conf = {
            "affiliate_reward": 3.0,
            "affiliate_req": 100,
            "draw_winners_count": 10,
            "draw_amount": 2.0,
            "draw_enabled": True,
            "withdrawal_enabled": True,
            "affiliate_enabled": True,
            "min_withdrawal": 20.0,
            "min_bet": 1.0,
            "race_enabled": False,
            "refferal_race_enabled": False
        }
        try:
            await config_db.insert_one({"_id": "settings", **conf})
        except Exception:
            pass
    CONFIG_CACHE["data"] = conf
    CONFIG_CACHE["time"] = now
    return conf


async def get_or_create_user(user_id, user_obj=None):
    name = "User"
    if user_obj:
        name = user_obj.first_name or "User"
        if user_obj.last_name:
            name += f" {user_obj.last_name}"
    try:
        user = await users_db.find_one({"user_id": user_id})
    except Exception:
        user = None
    if not user:
        user = {
            "user_id": user_id, "balance": 0.0, "coin_balance": 0.0, "points": 0, "bio_link": None,
            "verified": False, "ip_verified": False, "permanently_verified": False,
            "last_ip": None, "affiliates": [],
            "fake_affiliates": [], "left_affiliates": [],
            "lang": "en", "won_draw": False, "name": name,
            "ever_joined_group": False, "wagered": 0.0, "coin_wagered": 0.0, "coin_won": 0.0,
            "daily_coin_wagered": 0.0, "weekly_coin_wagered": 0.0, "last_wager_date": "",
            "total_deposited": 0.0, "total_withdrawn": 0.0, "last_bonus_claim": 0,
            "bonus_ref_offset": 0, "weekly_referrals": 0, "bot_banned": False
        }
        try:
            await users_db.insert_one(user)
        except Exception:
            pass
    else:
        if user_obj and (user.get("name") != name or user.get("name") == "User"):
            try:
                await users_db.update_one({"user_id": user_id}, {"$set": {"name": name}})
            except Exception:
                pass
            user["name"] = name
        if user.get("ip_verified") is True or user.get("verified") is True:
            verified_users_cache.add(user_id)
    if user.get("bot_banned"):
        bot_banned_cache.add(user_id)
    user_names[user_id] = user.get("name", "User")
    return user


async def fetch_real_name(user_id, db_name):
    if db_name and db_name != "User":
        return db_name
    try:
        u = await asyncio.wait_for(app.get_users(user_id), timeout=3)
        name = u.first_name or "User"
        if u.last_name:
            name += f" {u.last_name}"
        await users_db.update_one({"user_id": user_id}, {"$set": {"name": name}})
        user_names[user_id] = name
        return name
    except Exception:
        return "User"


async def resolve_target_user(message: Message, arg_index: int = 1):
    if message.reply_to_message and message.reply_to_message.from_user:
        u = message.reply_to_message.from_user
        name = u.first_name or "User"
        if u.last_name:
            name += f" {u.last_name}"
        return u.id, html.escape(name)
    if len(message.command) > arg_index:
        raw = message.command[arg_index].strip()
        try:
            u = await asyncio.wait_for(app.get_users(raw), timeout=3)
            name = u.first_name or "User"
            if u.last_name:
                name += f" {u.last_name}"
            return u.id, html.escape(name)
        except Exception:
            try:
                uid = int(raw)
                doc = await users_db.find_one({"user_id": uid})
                name = doc.get("name", "User") if doc else "User"
                return uid, html.escape(name)
            except Exception:
                return None, None
    return None, None


def get_main_menu(lang: str):
    tr = TR.get(lang, TR["en"])
    return kb(
        [(tr["btn_verify"], "menu_verify", "primary", "✅"), (tr["btn_affiliate"], "menu_affiliate", "success", "⛓️")],
        [(tr["btn_leaderboard"], "menu_leaderboard", "primary", "🏆"), (tr["btn_draw"], "menu_draw", "primary", "🎉")],
        [(tr["btn_support"], "menu_support", "danger", "🎟"), (tr["btn_language"], "menu_lang", "primary", "🌐")]
    )


async def update_coin_stats(uid: int, stake: float, won_profit: float = 0.0):
    today = str(datetime.date.today())
    u = await get_or_create_user(uid)
    effective_profit = 0.0 if await is_bot_banned(uid) else won_profit
    updates = {
        "$inc": {
            "coin_wagered": stake,
            "coin_won": effective_profit
        }
    }
    if u.get("last_wager_date") != today:
        updates["$set"] = {"last_wager_date": today, "daily_coin_wagered": stake}
        updates["$inc"]["weekly_coin_wagered"] = stake
    else:
        updates["$inc"]["daily_coin_wagered"] = stake
        updates["$inc"]["weekly_coin_wagered"] = stake
    await users_db.update_one({"user_id": uid}, updates)


# ================= DUO SYSTEM HELPERS & COMMANDS =================
DUO_STYLES = {
    "classic": "Classic Card",
    "neon": "Neon Glow",
    "royal": "Royal Crest",
    "gold": "Gold VIP",
}


async def get_user_duo(uid: int) -> dict | None:
    return await duos_db.find_one({"users": uid, "active": True})


def _duo_level_from_xp(xp: int) -> tuple[int, int, int]:
    xp_val = max(0, int(xp or 0))
    level = (xp_val // 100) + 1
    into_lvl = xp_val % 100
    return level, into_lvl, 100


async def process_duo_message_activity(uid: int, user_obj=None):
    """Messages give points; every 30s at most one message earns duo XP & updates daily streak when both chat."""
    now = time.time()
    today_str = str(datetime.date.today())
    yesterday_str = str(datetime.date.today() - datetime.timedelta(days=1))

    # Points per message (points system)
    pts_inc = 0 if await is_bot_banned(uid) else 5
    if pts_inc > 0:
        await users_db.update_one({"user_id": uid}, {"$inc": {"points": pts_inc}})

    # 30s cooldown for duo XP / streak counting
    last_xp_ts = duo_xp_cooldown.get(uid, 0.0)
    if (now - last_xp_ts) < 30.0:
        return
    duo_xp_cooldown[uid] = now

    duo = await get_user_duo(uid)
    if not duo:
        return

    u1, u2 = duo["users"][0], duo["users"][1]
    partner_id = u2 if uid == u1 else u1

    day_map = dict(duo.get("daily_chat_days") or {})
    day_map[today_str] = True

    # Check if both partners chatted today
    u1_today = bool(duo.get("u1_day") == today_str) or (uid == u1)
    u2_today = bool(duo.get("u2_day") == today_str) or (uid == u2)

    inc_fields = {"xp": 10}
    set_fields = {
        "last_active_ts": now,
        "daily_chat_days": day_map,
        "u1_day": today_str if uid == u1 else duo.get("u1_day", ""),
        "u2_day": today_str if uid == u2 else duo.get("u2_day", ""),
    }

    if u1_today and u2_today and duo.get("streak_counted_date") != today_str:
        prev_streak = int(duo.get("streak", 0) or 0)
        if duo.get("last_streak_date") in (today_str, yesterday_str, ""):
            new_streak = prev_streak + 1 if duo.get("last_streak_date") != today_str else max(1, prev_streak)
        else:
            new_streak = 1
        set_fields["streak"] = new_streak
        set_fields["last_streak_date"] = today_str
        set_fields["streak_counted_date"] = today_str
        inc_fields["xp"] = 25

    await duos_db.update_one({"_id": duo["_id"]}, {"$inc": inc_fields, "$set": set_fields})


async def get_ranked_duos(limit: int = 10) -> list[dict]:
    duos = await duos_db.find({"active": True}).to_list(length=200)
    duos.sort(
        key=lambda d: (
            int(d.get("rep", 0) or 0),
            int(d.get("streak", 0) or 0),
            int(d.get("xp", 0) or 0),
        ),
        reverse=True,
    )
    return duos[:limit]


async def format_duo_card(duo: dict, rank: int | None = None) -> str:
    u1, u2 = duo["users"][0], duo["users"][1]
    d1 = await users_db.find_one({"user_id": u1}) or {}
    d2 = await users_db.find_one({"user_id": u2}) or {}
    n1 = html.escape(await fetch_real_name(u1, d1.get("name")))
    n2 = html.escape(await fetch_real_name(u2, d2.get("name")))
    lvl, into_lvl, req_lvl = _duo_level_from_xp(int(duo.get("xp", 0) or 0))
    duo_type = html.escape(str(duo.get("duo_type", "Friends")))
    style_key = str(duo.get("style", "classic"))
    style_name = html.escape(DUO_STYLES.get(style_key, style_key.title()))
    streak = int(duo.get("streak", 0) or 0)
    rep = int(duo.get("rep", 0) or 0)
    xp_val = int(duo.get("xp", 0) or 0)
    gold_badge = " 👑 <b>GOLD CARD (#1)</b>" if rank == 1 else ""
    rank_line = f"{pe('🏅')} <b>Rank:</b> #{rank}{gold_badge}\n" if rank else ""

    return (
        f"{pe('👥')} <b>DUO CARD</b> [{style_name}]{gold_badge}\n\n"
        f"{pe('🤝')} <b>Partners:</b> <a href='tg://user?id={u1}'>{n1}</a> ♥ <a href='tg://user?id={u2}'>{n2}</a>\n"
        f"{rank_line}"
        f"{pe('🏷')} <b>Type:</b> {duo_type}\n"
        f"{pe('🔥')} <b>Daily Streak:</b> {streak} day(s)\n"
        f"{pe('⭐')} <b>Level:</b> {lvl} (<code>{xp_val}</code> XP · {into_lvl}/{req_lvl})\n"
        f"{pe('💎')} <b>Reputation:</b> {rep}"
    )


async def distribute_daily_duo_prizes():
    today_str = str(datetime.date.today())
    conf = await config_db.find_one({"_id": "duo_daily_payouts"}) or {}
    if conf.get("last_date") == today_str:
        return

    top_duos = await get_ranked_duos(limit=3)
    prizes_total = [8.0, 6.0, 4.0]  # 1st: $8 ($4+$4), 2nd: $6 ($3+$3), 3rd: $4 ($2+$2)
    lines = []

    for idx, d in enumerate(top_duos):
        if idx >= len(prizes_total):
            break
        total_amt = prizes_total[idx]
        half_amt = round(total_amt / 2.0, 2)
        u1, u2 = d["users"][0], d["users"][1]
        for uid in (u1, u2):
            if not await is_bot_banned(uid):
                await users_db.update_one({"user_id": uid}, {"$inc": {"balance": half_amt}}, upsert=True)
                try:
                    await send_msg(
                        uid,
                        f"{pe('🏆')} <b>Daily Duo Leaderboard Reward!</b>\n\n"
                        f"Your duo placed <b>#{idx + 1}</b> (${usd(total_amt)} total) and <b>${usd(half_amt)}</b> has been credited to your account!"
                    )
                except Exception:
                    pass
        lines.append(f"<b>#{idx + 1}:</b> ${usd(total_amt)} (${usd(half_amt)} each)")

    await config_db.update_one(
        {"_id": "duo_daily_payouts"},
        {"$set": {"last_date": today_str, "ts": time.time()}},
        upsert=True
    )
    if lines:
        try:
            await send_msg(
                TRACK_GROUP_ID,
                f"{pe('🏆')} <b>DAILY DUO LEADERBOARD PAYOUTS</b>\n\n" + "\n".join(lines),
                disable_web_page_preview=True
            )
        except Exception:
            pass


async def daily_duo_payout_task():
    while True:
        try:
            await distribute_daily_duo_prizes()
        except Exception as e:
            print(f"[daily_duo_payout_task error]: {e}")
        await asyncio.sleep(300)


@app.on_message(filters.command("duo"))
async def duo_card_cmd(client: Client, message: Message):
    if not await enforce_auto_verify(client, message):
        return
    if not message.from_user:
        return
    uid = message.from_user.id
    if message.reply_to_message and message.reply_to_message.from_user:
        uid = message.reply_to_message.from_user.id

    duo = await get_user_duo(uid)
    if not duo:
        return await send_msg(message.chat.id, f"{pe('ℹ️')} <b>This user is not in a duo yet.</b> Use <code>/reqduo</code> to pair up!", reply_to=message.id)

    ranked = await get_ranked_duos(limit=100)
    rank_num = None
    for i, item in enumerate(ranked, start=1):
        if item["_id"] == duo["_id"]:
            rank_num = i
            break

    txt = await format_duo_card(duo, rank=rank_num)
    await send_msg(message.chat.id, txt, reply_to=message.id)


@app.on_message(filters.command("reqduo"))
async def reqduo_cmd(client: Client, message: Message):
    if not await enforce_auto_verify(client, message):
        return
    if not message.from_user:
        return
    requester = message.from_user
    req_id = requester.id

    target_id, safe_target_name = await resolve_target_user(message, arg_index=1)
    if not target_id:
        return await send_msg(message.chat.id, "<b>Usage:</b> Reply to someone or use <code>/reqduo @username</code>", reply_to=message.id)
    if target_id == req_id:
        return await send_msg(message.chat.id, f"{pe('⚠️')} <b>You cannot form a duo with yourself.</b>", reply_to=message.id)

    try:
        target_user_obj = await asyncio.wait_for(app.get_users(target_id), timeout=3)
        if getattr(target_user_obj, "is_bot", False):
            return await send_msg(message.chat.id, f"{pe('⚠️')} <b>You cannot form a duo with a bot.</b>", reply_to=message.id)
        t_first = target_user_obj.first_name or "User"
        t_last = f" {target_user_obj.last_name}" if getattr(target_user_obj, "last_name", None) else ""
        target_display = html.escape((t_first + t_last).strip() or safe_target_name or "User")
    except Exception:
        target_display = safe_target_name or "User"

    if await get_user_duo(req_id):
        return await send_msg(message.chat.id, f"{pe('⚠️')} <b>User is already in duo.</b> (You already have an active duo.)", reply_to=message.id)
    if await get_user_duo(target_id):
        return await send_msg(message.chat.id, f"{pe('⚠️')} <b>User is already in duo.</b>", reply_to=message.id)

    req_key = f"duo_{req_id}_{target_id}_{int(time.time())}"
    pending_duo_requests[req_key] = {
        "req_id": req_id,
        "target_id": target_id,
        "target_name": target_display,
        "chat_id": message.chat.id,
        "duo_type": None,
        "ts": time.time(),
    }

    type_kb = kb(
        [("Couple", f"duo_pick:{req_key}:Couple"),
         ("Best Friends", f"duo_pick:{req_key}:Best Friends"),
         ("Friends", f"duo_pick:{req_key}:Friends")],
        [("Cancel", f"duo_cancel:{req_key}", "danger")]
    )
    txt = (
        f"🫧 <b>Pick a duo type</b>\n\n"
        f"Choose what kind of duo you and <b>{target_display}</b> are."
    )
    await send_msg(message.chat.id, txt, markup=type_kb, reply_to=message.id, owner_id=req_id)


@app.on_message(filters.command("duolb"))
async def duolb_cmd(client: Client, message: Message):
    if not await enforce_auto_verify(client, message):
        return
    top_duos = await get_ranked_duos(limit=10)
    prizes = ["$8 ($4 + $4)", "$6 ($3 + $3)", "$4 ($2 + $2)"]
    txt = (
        f"{pe('🏆')} <b>DUO LEADERBOARD</b>\n"
        f"<i>Daily Top 3 Rewards: 1st $8 · 2nd $6 · 3rd $4 (half-half auto credit)</i>\n\n"
    )
    if not top_duos:
        txt += "<i>No active duos yet. Use /reqduo to start one!</i>"
    else:
        for idx, d in enumerate(top_duos, start=1):
            u1, u2 = d["users"][0], d["users"][1]
            d1 = await users_db.find_one({"user_id": u1}) or {}
            d2 = await users_db.find_one({"user_id": u2}) or {}
            n1 = html.escape(await fetch_real_name(u1, d1.get("name")))
            n2 = html.escape(await fetch_real_name(u2, d2.get("name")))
            lvl, _, _ = _duo_level_from_xp(int(d.get("xp", 0) or 0))
            streak = int(d.get("streak", 0) or 0)
            rep = int(d.get("rep", 0) or 0)
            gold_tag = " 👑" if idx == 1 else ""
            prize_tag = f" — <b>{prizes[idx - 1]}</b>" if idx <= 3 else ""
            txt += f"<b>{idx}.</b> {n1} ♥ {n2}{gold_tag} | 🔥{streak}d · ⭐Lv.{lvl} · 💎{rep}{prize_tag}\n"
    await send_msg(message.chat.id, txt, reply_to=message.id)


@app.on_message(filters.command("rep"))
async def rep_cmd(client: Client, message: Message):
    if not await enforce_auto_verify(client, message):
        return
    if not message.from_user:
        return
    giver_id = message.from_user.id
    today_str = str(datetime.date.today())
    giver_doc = await get_or_create_user(giver_id, message.from_user)
    if giver_doc.get("last_duo_rep_date") == today_str:
        return await send_msg(message.chat.id, f"{pe('⚠️')} <b>You have already given your daily rep today!</b>", reply_to=message.id)

    target_uid, _ = await resolve_target_user(message, arg_index=1)
    if not target_uid:
        return await send_msg(message.chat.id, "<b>Usage:</b> Reply to a duo member or use <code>/rep @username</code>", reply_to=message.id)

    target_duo = await get_user_duo(target_uid)
    if not target_duo:
        return await send_msg(message.chat.id, f"{pe('❌')} <b>That user is not in an active duo.</b>", reply_to=message.id)

    giver_duo = await get_user_duo(giver_id)
    if giver_duo and giver_duo["_id"] == target_duo["_id"]:
        return await send_msg(message.chat.id, f"{pe('⚠️')} <b>You cannot give daily rep to your own duo.</b>", reply_to=message.id)

    await users_db.update_one({"user_id": giver_id}, {"$set": {"last_duo_rep_date": today_str}})
    await duos_db.update_one({"_id": target_duo["_id"]}, {"$inc": {"rep": 1, "xp": 15}})
    u1, u2 = target_duo["users"][0], target_duo["users"][1]
    n1 = html.escape(await fetch_real_name(u1, None))
    n2 = html.escape(await fetch_real_name(u2, None))
    await send_msg(message.chat.id, f"{pe('💎')} <b>Daily Rep Given!</b> {n1} ♥ {n2} received <b>+1 Rep</b> & <b>+15 XP</b>.", reply_to=message.id)


@app.on_message(filters.command("duotheme"))
async def duotheme_cmd(client: Client, message: Message):
    if not await enforce_auto_verify(client, message):
        return
    if not message.from_user:
        return
    uid = message.from_user.id
    duo = await get_user_duo(uid)
    if not duo:
        return await send_msg(message.chat.id, f"{pe('❌')} <b>You are not in a duo.</b>", reply_to=message.id)

    markup = kb(
        [("Couple", f"duo_set_type:{duo['_id']}:Couple"),
         ("Best Friends", f"duo_set_type:{duo['_id']}:Best Friends"),
         ("Friends", f"duo_set_type:{duo['_id']}:Friends")],
        [("Cancel", "del", "danger")]
    )
    await send_msg(message.chat.id, f"{pe('🏷')} <b>Select your duo type:</b>", markup=markup, reply_to=message.id, owner_id=uid)


@app.on_message(filters.command("duostyle"))
async def duostyle_cmd(client: Client, message: Message):
    if not await enforce_auto_verify(client, message):
        return
    if not message.from_user:
        return
    uid = message.from_user.id
    duo = await get_user_duo(uid)
    if not duo:
        return await send_msg(message.chat.id, f"{pe('❌')} <b>You are not in a duo.</b>", reply_to=message.id)

    markup = kb(
        [("Classic Card", f"duo_set_style:{duo['_id']}:classic"),
         ("Neon Glow", f"duo_set_style:{duo['_id']}:neon")],
        [("Royal Crest", f"duo_set_style:{duo['_id']}:royal"),
         ("Gold VIP", f"duo_set_style:{duo['_id']}:gold")],
        [("Cancel", "del", "danger")]
    )
    await send_msg(message.chat.id, f"{pe('🎨')} <b>Select your duo card style:</b>", markup=markup, reply_to=message.id, owner_id=uid)


@app.on_message(filters.command("unduo"))
async def unduo_cmd(client: Client, message: Message):
    if not await enforce_auto_verify(client, message):
        return
    if not message.from_user:
        return
    uid = message.from_user.id
    duo = await get_user_duo(uid)
    if not duo:
        return await send_msg(message.chat.id, f"{pe('❌')} <b>You are not in any duo.</b>", reply_to=message.id)

    await duos_db.update_one({"_id": duo["_id"]}, {"$set": {"active": False, "ended_at": time.time(), "ended_by": uid}})
    await send_msg(message.chat.id, f"{pe('💔')} <b>Duo ended successfully.</b>", reply_to=message.id)


# ================= PLINKO & MINES WEB APP COMMANDS =================
@app.on_message(filters.command("plinko"))
async def plinko_cmd(client: Client, message: Message):
    if not await enforce_auto_verify(client, message):
        return
    if not message.from_user:
        return
    uid = message.from_user.id
    await get_or_create_user(uid, message.from_user)
    webapp_url = f"{WEBAPP_BASE_URL}/plinko-app?uid={uid}"
    text = (
        f"{pe('🎮')} <b>PLINKO WEB APP</b>\n\n"
        f"Drop balls into the Plinko board and win multipliers using your <b>Coins</b>!\n"
        f"Tap the <b>Plinko</b> button below to launch the Web App."
    )
    markup = {"inline_keyboard": [[btn("Plinko", style="success", icon="🎮", web_app_url=webapp_url)]]}
    await send_msg(message.chat.id, text, markup=markup, reply_to=message.id, owner_id=uid)


@app.on_message(filters.command("mines"))
async def mines_cmd(client: Client, message: Message):
    if not await enforce_auto_verify(client, message):
        return
    if not message.from_user:
        return
    uid = message.from_user.id
    await get_or_create_user(uid, message.from_user)
    webapp_url = f"{WEBAPP_BASE_URL}/mines-app?uid={uid}"
    text = (
        f"{pe('💣')} <b>MINES WEB APP</b>\n\n"
        f"Uncover safe tiles, avoid hidden mines, and cash out multipliers with your <b>Coins</b>!\n"
        f"Tap the <b>Mines</b> button below to launch the Web App."
    )
    markup = {"inline_keyboard": [[btn("Mines", style="success", icon="💣", web_app_url=webapp_url)]]}
    await send_msg(message.chat.id, text, markup=markup, reply_to=message.id, owner_id=uid)


# ================= SAFE FORCE SUBSCRIBE & CHANNEL ADMIN LOGIC =================
def _normalize_chat_ref(raw: str):
    s = (raw or "").strip()
    if not s:
        return None
    if s.startswith("https://t.me/") or s.startswith("http://t.me/"):
        slug = s.split("t.me/", 1)[1].strip("/").split("?")[0]
        if slug.startswith("+"):
            return None
        return f"@{slug}" if not slug.startswith("@") else slug
    if s.lstrip("-").isdigit():
        return int(s)
    if not s.startswith("@"):
        s = f"@{s}"
    return s


async def is_bot_admin_in_chat(client: Client, chat_ref) -> tuple[bool, str | None, str | None]:
    if not chat_ref:
        return False, None, "Invalid channel."
    target_id = chat_ref
    label = str(chat_ref)
    try:
        chat_obj = await asyncio.wait_for(client.get_chat(chat_ref), timeout=5)
        target_id = chat_obj.id
        label = f"@{chat_obj.username}" if getattr(chat_obj, "username", None) else (chat_obj.title or str(chat_obj.id))
    except Exception:
        pass

    bot_uid = BOT_ID
    if not bot_uid:
        try:
            me = await asyncio.wait_for(client.get_me(), timeout=4)
            bot_uid = me.id
        except Exception:
            bot_uid = int(BOT_TOKEN.split(":")[0]) if ":" in BOT_TOKEN else 0

    if bot_uid:
        try:
            member = await asyncio.wait_for(client.get_chat_member(target_id, bot_uid), timeout=5)
            st = str(getattr(member, "status", "")).lower()
            if any(k in st for k in ["admin", "creator", "owner"]):
                return True, label, None
            return False, label, f"Bot is not an admin in <b>{html.escape(label)}</b>. Please promote the bot as an admin in the channel and try again."
        except Exception:
            pass

    try:
        res = await tg("getChatMember", retries=0, chat_id=target_id, user_id=bot_uid)
        st = str(res.get("status", "")).lower()
        if st in ["administrator", "creator"]:
            return True, label, None
        return False, label, f"Bot is not an admin in <b>{html.escape(label)}</b>. Please promote the bot as an admin in the channel and try again."
    except Exception:
        return False, label, f"Unable to verify admin rights in <b>{html.escape(label)}</b>. Please add the bot as an admin in the channel and send the channel again."


async def _check_single_chat_membership(client: Client, chat_identifier, user_id: int) -> bool:
    async def _via_bot_api():
        try:
            res = await tg("getChatMember", retries=0, chat_id=chat_identifier, user_id=user_id)
            status = str(res.get("status", "")).lower()
            return status in ["member", "administrator", "creator", "restricted"]
        except Exception:
            return False

    async def _via_pyrogram():
        try:
            m = await client.get_chat_member(chat_identifier, user_id)
            status = str(m.status).lower()
            return any(x in status for x in ["member", "admin", "creator", "owner", "restricted"])
        except Exception:
            return False

    try:
        api_res, pyro_res = await asyncio.wait_for(
            asyncio.gather(_via_bot_api(), _via_pyrogram(), return_exceptions=True),
            timeout=4.5
        )
        return (api_res is True) or (pyro_res is True)
    except Exception:
        return False


async def is_user_subscribed(client: Client, user_id: int) -> bool:
    if await is_admin(user_id):
        return True

    try:
        in_channel, in_group = await asyncio.wait_for(
            asyncio.gather(
                _check_single_chat_membership(client, FSUB_CHANNEL, user_id),
                _check_single_chat_membership(client, TRACK_GROUP_ID, user_id),
                return_exceptions=True
            ),
            timeout=5.5
        )
        return (in_channel is True) and (in_group is True)
    except Exception:
        return False


def get_fsub_keyboard():
    channel_url = f"https://t.me/{FSUB_CHANNEL.replace('@', '')}"
    return {
        "inline_keyboard": [
            [btn("Join Channel", url=channel_url, style="primary", icon="📢")],
            [btn("Join Group", url=GROUP_INVITE_LINK, style="primary", icon="👥")],
            [btn("Check", data="check_fsub", style="success", icon="✅")]
        ]
    }


async def pass_fsub(client: Client, message_or_call):
    user_id = message_or_call.from_user.id
    if await is_bot_banned(user_id):
        return True
    if await is_user_subscribed(client, user_id):
        return True
    text = f"{pe('⚠️')} <b>Please join our official channel and group to use this bot!</b>\n\nClick the buttons below to join, then click <b>Check {pe('✅')}</b>."
    markup = get_fsub_keyboard()
    if isinstance(message_or_call, Message):
        await send_msg(message_or_call.chat.id, text, markup=markup)
    elif isinstance(message_or_call, CallbackQuery):
        if getattr(message_or_call, "message", None):
            await edit_msg(message_or_call.message.chat.id, message_or_call.message.id, text, markup=markup)
        else:
            await send_msg(user_id, text, markup=markup)
    return False


# ================= BLACKJACK ENGINE =================
BJ_RANKS = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]
BJ_SUITS = ["♠️", "♥️", "♦️", "♣️"]


def draw_bj_card(deck: list[tuple[str, str]]) -> tuple[str, str]:
    if not deck:
        deck.extend([(r, s) for s in BJ_SUITS for r in BJ_RANKS])
        random.shuffle(deck)
    return deck.pop()


def bj_hand_value(hand: list[tuple[str, str]]) -> tuple[int, bool]:
    total = 0
    aces = 0
    for rank, _ in hand:
        if rank == "A":
            total += 11
            aces += 1
        elif rank in ("K", "Q", "J"):
            total += 10
        else:
            total += int(rank)
    while total > 21 and aces > 0:
        total -= 10
        aces -= 1
    is_soft = (aces > 0 and total <= 21)
    return total, is_soft


def format_bj_cards(hand: list[tuple[str, str]], hide_second: bool = False) -> str:
    if not hand:
        return ""
    parts = []
    for idx, (rank, suit) in enumerate(hand):
        if hide_second and idx == 1:
            parts.append("🂠")
        else:
            parts.append(f"{rank}{suit}")
    return " ".join(parts)


def calc_bj_cashout(sess: dict) -> float:
    p_val, _ = bj_hand_value(sess["player_hand"])
    if p_val > 21 or p_val < 17:
        return 0.0
    bet = float(sess["bet"])
    ratio = 0.55 if p_val < 20 else 0.75
    return round(bet * ratio, 2)


def get_bj_kb(uid: int, sess: dict) -> dict:
    can_double = (not sess.get("doubled")) and (len(sess["player_hand"]) == 2)
    cashout_amt = calc_bj_cashout(sess)
    rows = [
        [("Hit", f"bj_hit:{uid}", "primary", "🃏"), ("Stand", f"bj_stand:{uid}", "success", "🛑")]
    ]
    extra = []
    if can_double:
        extra.append(("Double x2", f"bj_double:{uid}", "primary", "🪙"))
    if cashout_amt > 0:
        extra.append((f"Cashout {usd(cashout_amt)}", f"bj_cashout:{uid}", "success", "💸"))
    if extra:
        rows.append(extra)
    return kb(*rows)


def build_bj_text(uid: int, sess: dict, hide_dealer: bool = True, outcome_line: str = "") -> str:
    p_hand = sess["player_hand"]
    d_hand = sess["dealer_hand"]
    p_val, p_soft = bj_hand_value(p_hand)
    soft_tag = " (soft)" if p_soft and p_val <= 21 else ""

    if hide_dealer:
        d_display = format_bj_cards(d_hand, hide_second=True)
        d_val_txt = "?"
    else:
        d_display = format_bj_cards(d_hand, hide_second=False)
        d_val, _ = bj_hand_value(d_hand)
        d_val_txt = str(d_val)

    text = (
        f"🃏 <b>BLACKJACK — {mention(uid)}</b>\n\n"
        f"{pe('💰')} <b>Bet:</b> {usd(sess['bet'])} {pe('🪙')}\n"
        f"🤖 <b>Dealers:</b> {d_display}  (<b>{d_val_txt}</b>)\n"
        f"👤 <b>You:</b> {format_bj_cards(p_hand)}  (<b>{p_val}{soft_tag}</b>)"
    )
    if outcome_line:
        text += f"\n\n{outcome_line}"
    return text


async def log_bj_win_if_any(uid: int, bet: float, payout: float):
    if await is_bot_banned(uid):
        return
    profit = round(payout - bet, 2)
    if payout > 0:
        u_doc = await users_db.find_one({"user_id": uid})
        if u_doc and u_doc.get("anonymous", False):
            display_name = "Anonymous"
        else:
            display_name = u_doc.get("name", "Player") if u_doc else "Player"
        safe_display_name = display_name.replace("<", "").replace(">", "")
        log_text = (
            f"{pe('🏆')} <b>Blackjack Result</b>\n\n"
            f"{pe('🎮')} <b>Game:</b> Blackjack\n"
            f"{pe('👑')} <b>Player:</b> {safe_display_name}\n"
            f"{pe('💰')} <b>Payout:</b> {usd(payout)} Coins (Profit: {usd(profit)})"
        )
        try:
            await send_msg(WIN_LOG_CHANNEL_ID, log_text, disable_web_page_preview=True)
        except Exception:
            pass


async def finish_bj_game(uid: int, chat_id: int, msg_id: int, sess: dict, outcome: str, payout_mult: float, fixed_payout: float | None = None):
    bet = float(sess["bet"])
    banned = await is_bot_banned(uid)
    raw_payout = round(fixed_payout, 2) if fixed_payout is not None else (round(bet * payout_mult, 2) if payout_mult > 0 else 0.0)
    payout = 0.0 if banned else raw_payout
    if payout > 0:
        await users_db.update_one({"user_id": uid}, {"$inc": {"coin_balance": payout}})
    profit = round(payout - bet, 2)
    await update_coin_stats(uid, bet, max(0.0, profit))

    if banned and raw_payout > 0:
        res_line = f"{pe('⚠️')} <b>Bot-Banned Account:</b> No reward/payout credited (Stake: <b>{usd(bet)}</b>) {pe('🪙')}"
    elif outcome == "blackjack":
        res_line = f"{pe('🎉')} <b>BLACKJACK!</b> Payout: <b>{usd(payout)}</b> {pe('🪙')}"
    elif outcome == "win":
        res_line = f"{pe('👑')} <b>You Win!</b> Payout: <b>{usd(payout)}</b> {pe('🪙')}"
    elif outcome == "push":
        res_line = f"{pe('🤝')} <b>Push (Tie)!</b> Stake returned: <b>{usd(payout)}</b> {pe('🪙')}"
    elif outcome == "cashout":
        res_line = f"{pe('💸')} <b>Cashed Out!</b> Received: <b>{usd(payout)}</b> {pe('🪙')}"
    elif outcome == "bust":
        res_line = f"{pe('💥')} <b>Bust (Over 21)!</b> Lost: <b>{usd(bet)}</b> {pe('🪙')}"
    else:
        res_line = f"{pe('👎')} <b>Dealer Wins!</b> Lost: <b>{usd(bet)}</b> {pe('🪙')}"

    end_kb = kb(
        [("Repeat", f"bj_start:{uid}:{bet}", "primary", "🔄"),
         ("x2 Double", f"bj_start:{uid}:{round(bet * 2, 2)}", "success", "🪙")],
        [("Delete", "del", "danger", "❌")]
    )
    txt = build_bj_text(uid, sess, hide_dealer=False, outcome_line=res_line)
    await edit_msg(chat_id, msg_id, txt, markup=end_kb, owner_id=uid)
    await log_bj_win_if_any(uid, bet, payout)


async def resolve_bj_dealer(uid: int, chat_id: int, msg_id: int, sess: dict):
    p_val, _ = bj_hand_value(sess["player_hand"])
    if p_val > 21:
        await finish_bj_game(uid, chat_id, msg_id, sess, "bust", 0.0)
        return

    deck = sess["deck"]
    d_hand = sess["dealer_hand"]
    d_val, _ = bj_hand_value(d_hand)
    while d_val < 17:
        d_hand.append(draw_bj_card(deck))
        d_val, _ = bj_hand_value(d_hand)

    if d_val > 21 or p_val > d_val:
        await finish_bj_game(uid, chat_id, msg_id, sess, "win", 1.95)
    elif p_val == d_val:
        await finish_bj_game(uid, chat_id, msg_id, sess, "push", 1.0)
    else:
        await finish_bj_game(uid, chat_id, msg_id, sess, "lose", 0.0)


# ================= AFFILIATE & MUTE HELPERS =================
async def _iter_chat_members_safe(client: Client, chat_id: int):
    if hasattr(client, "get_chat_members"):
        async for m in client.get_chat_members(chat_id):
            yield m
    else:
        async for m in client.get_members(chat_id):
            yield m


async def sync_existing_group_members_to_db(client: Client):
    try:
        synced_ids = set()
        async for m in _iter_chat_members_safe(client, TRACK_GROUP_ID):
            if m.user and not m.user.is_bot:
                uid = m.user.id
                synced_ids.add(uid)
                full_name = m.user.first_name or "User"
                if m.user.last_name:
                    full_name += f" {m.user.last_name}"
                await users_db.update_one(
                    {"user_id": uid},
                    {
                        "$set": {"ever_joined_group": True, "name": full_name},
                        "$setOnInsert": {
                            "balance": 0.0, "coin_balance": 0.0, "points": 0, "bio_link": None,
                            "verified": False, "ip_verified": False, "permanently_verified": False,
                            "last_ip": None, "affiliates": [], "fake_affiliates": [],
                            "left_affiliates": [], "lang": "en", "won_draw": False,
                            "wagered": 0.0, "coin_wagered": 0.0, "coin_won": 0.0,
                            "daily_coin_wagered": 0.0, "weekly_coin_wagered": 0.0,
                            "last_wager_date": "", "total_deposited": 0.0,
                            "total_withdrawn": 0.0, "last_bonus_claim": 0,
                            "bonus_ref_offset": 0, "weekly_referrals": 0, "bot_banned": False
                        }
                    },
                    upsert=True
                )
        act_uids = await activity_db.distinct("user_id", {"group_id": TRACK_GROUP_ID})
        for uid in act_uids:
            if uid and uid not in synced_ids:
                await users_db.update_one({"user_id": uid}, {"$set": {"ever_joined_group": True}})
        print(f"👥 Synced existing group members to DB ({len(synced_ids)} members).")
    except Exception as e:
        print(f"[sync_existing_group_members_to_db error]: {e}")


async def mute_user_in_group(client: Client, chat_id: int, user_id: int):
    try:
        await client.restrict_chat_member(
            chat_id,
            user_id,
            permissions=ChatPermissions(can_send_messages=False)
        )
    except Exception:
        try:
            await tg(
                "restrictChatMember",
                retries=0,
                chat_id=chat_id,
                user_id=user_id,
                permissions={"can_send_messages": False}
            )
        except Exception:
            pass


async def unmute_user_in_group(client: Client, chat_id: int, user_id: int):
    try:
        await client.restrict_chat_member(
            chat_id,
            user_id,
            permissions=ChatPermissions(
                can_send_messages=True,
                can_send_media_messages=True,
                can_send_other_messages=True,
                can_add_web_page_previews=True,
                can_send_polls=True
            )
        )
    except Exception:
        try:
            await tg(
                "restrictChatMember",
                retries=0,
                chat_id=chat_id,
                user_id=user_id,
                permissions={
                    "can_send_messages": True,
                    "can_send_media_messages": True,
                    "can_send_other_messages": True,
                    "can_add_web_page_previews": True,
                    "can_send_polls": True
                }
            )
        except Exception:
            pass


async def notify_admins_affiliate_confirmed(user_id: int, inviter_id: int, target_chat: int, user_obj=None):
    joined_doc = await get_or_create_user(user_id, user_obj)
    inviter_doc = await get_or_create_user(inviter_id)

    joined_name = html.escape(joined_doc.get("name") or "User")
    joined_uname = f"@{html.escape(user_obj.username)}" if (user_obj and getattr(user_obj, "username", None)) else "N/A"

    inviter_name = html.escape(await fetch_real_name(inviter_id, inviter_doc.get("name")))
    inviter_ref_count = len(inviter_doc.get("affiliates", []))

    notify_txt = (
        f"{pe('⛓️')} <b>New Affiliate Confirmed!</b>\n\n"
        f"{pe('👤')} <b>Joined User:</b> <a href='tg://user?id={user_id}'>{joined_name}</a> (<code>{user_id}</code>)\n"
        f"• Username: <code>{joined_uname}</code>\n\n"
        f"{pe('🏆')} <b>Referrer (Link Owner):</b> <a href='tg://user?id={inviter_id}'>{inviter_name}</a> (<code>{inviter_id}</code>)\n"
        f"• Total Referrals: <b>{inviter_ref_count}</b>\n"
        f"{pe('📍')} <b>Group ID:</b> <code>{target_chat}</code>"
    )

    admin_ids = await get_all_admin_ids()
    for a_id in admin_ids:
        try:
            await send_msg(a_id, notify_txt)
        except Exception:
            pass


async def credit_direct_affiliate(client: Client, user_id: int, inviter_id: int, target_chat: int, user_obj=None):
    conf = await get_config()
    if not conf.get("affiliate_enabled", True):
        return False
    if not inviter_id or inviter_id == user_id:
        return False

    joining_user = await get_or_create_user(user_id, user_obj)
    already_joined_before = bool(joining_user.get("ever_joined_group", False))
    already_tracked_in_aff = await users_db.find_one({
        "$or": [
            {"affiliates": user_id},
            {"left_affiliates": user_id},
            {"fake_affiliates": user_id}
        ]
    }) is not None

    await users_db.update_one({"user_id": user_id}, {"$set": {"ever_joined_group": True}}, upsert=True)

    if already_joined_before or already_tracked_in_aff:
        return False

    inviter_data = await get_or_create_user(inviter_id)
    if user_id in inviter_data.get("affiliates", []) or user_id in inviter_data.get("left_affiliates", []) or user_id in inviter_data.get("fake_affiliates", []):
        return False

    inviter_banned = await is_bot_banned(inviter_id)
    if not inviter_banned:
        await users_db.update_one(
            {"user_id": inviter_id},
            {"$addToSet": {"affiliates": user_id}, "$pull": {"left_affiliates": user_id}, "$inc": {"coin_balance": EXTRA_REF_COINS}}
        )
    else:
        await users_db.update_one(
            {"user_id": inviter_id},
            {"$addToSet": {"affiliates": user_id}, "$pull": {"left_affiliates": user_id}}
        )

    ref_req = max(1, int(conf.get("affiliate_req", 100) or 100))
    new_count = len(inviter_data.get("affiliates", [])) + 1
    if not inviter_banned and new_count % ref_req == 0:
        reward = float(conf.get("affiliate_reward", 3.0) or 3.0)
        await users_db.update_one({"user_id": inviter_id}, {"$inc": {"balance": reward}})
        try:
            await send_msg(inviter_id, f"{pe('🎉')} <b>Congratulations!</b> You reached {ref_req} members. ${reward} added!")
        except Exception:
            pass

    if not inviter_banned:
        try:
            await send_msg(inviter_id, f"{pe('🪙')} <b>Referral Confirmed!</b> You received <b>+{EXTRA_REF_COINS} Coins</b>.")
        except Exception:
            pass

    if conf.get("refferal_race_enabled", False):
        await users_db.update_one({"user_id": inviter_id}, {"$inc": {"weekly_referrals": 1}})

    asyncio.create_task(notify_admins_affiliate_confirmed(user_id, inviter_id, target_chat, user_obj=user_obj))
    return True


# ================= DB GAME HELPERS =================
async def db_open_game(uid: int, game: str, mode: str, stake: float, opponent: int = 0) -> str:
    conf = await get_config()
    min_bet = conf.get("min_bet", 1.0)
    if stake < min_bet:
        raise ValueError(f"Minimum bet is {usd(min_bet)} coins")
    u = await get_or_create_user(uid)
    if float(u.get("coin_balance", 0)) < stake:
        raise ValueError("Insufficient coin balance")
    await users_db.update_one({"user_id": uid}, {"$inc": {"coin_balance": -stake}})
    res = await games_db.insert_one({
        "user_id": uid, "game": game, "mode": mode, "stake": stake,
        "payout": 0.0, "opponent": opponent, "status": "open", "ts": time.time()
    })
    return str(res.inserted_id)


async def db_close_game(gid: str, payout: float, void: bool = False):
    g = await games_db.find_one({"_id": ObjectId(gid), "status": "open"})
    if not g:
        return
    uid, stake = g["user_id"], g["stake"]
    status = "void" if void else "done"
    effective_payout = 0.0 if (not void and await is_bot_banned(uid)) else payout
    await games_db.update_one({"_id": ObjectId(gid)}, {"$set": {"status": status, "payout": effective_payout}})
    if effective_payout > 0:
        await users_db.update_one({"user_id": uid}, {"$inc": {"coin_balance": effective_payout}})
    if not void:
        won_amt = max(0.0, effective_payout - stake)
        await update_coin_stats(uid, stake, won_amt)


async def db_void_game(gid: str):
    g = await games_db.find_one({"_id": ObjectId(gid)})
    if g and g["status"] == "open":
        await db_close_game(gid, float(g["stake"]), void=True)


def parse_bet(arg_str: str, balance: float) -> float:
    s = arg_str.strip().lower()
    if s == "all":
        return float(balance)
    if s == "half":
        return float(balance) / 2.0
    try:
        return round(float(s), 2)
    except ValueError:
        return -1.0


# ================= CORRECTED DICE VALUES LOGIC =================
def fix_dice_value(game: str, val: int) -> int:
    if game in ["basket", "bask"]:
        return 1 if val <= 3 else 5
    elif game == "football":
        return 1 if val <= 2 else 5
    return val


async def _single_emoji_roll(chat_id: int, game: str, reply_to: int | None = None) -> int:
    emo = get_game_emo(game)
    res = None

    def _build_params():
        p = {"chat_id": chat_id, "emoji": emo}
        if reply_to is not None:
            p["reply_to_message_id"] = reply_to
        return p

    if ACTIVE_HELPER_TOKENS:
        tried_tokens = []
        for _ in range(len(ACTIVE_HELPER_TOKENS)):
            htok = _pick_helper_token()
            if htok and htok not in tried_tokens:
                tried_tokens.append(htok)
        for htok in tried_tokens:
            try:
                res = await asyncio.wait_for(
                    tg("sendDice", helper_token=htok, retries=0, **_build_params()),
                    timeout=5
                )
                if res and "dice" in res:
                    break
            except Exception:
                if reply_to is not None:
                    try:
                        res = await asyncio.wait_for(
                            tg("sendDice", helper_token=htok, retries=0, chat_id=chat_id, emoji=emo),
                            timeout=5
                        )
                        if res and "dice" in res:
                            break
                    except Exception:
                        res = None
                else:
                    res = None

    if not res or "dice" not in res:
        try:
            res = await asyncio.wait_for(
                tg("sendDice", use_helper=False, retries=0, **_build_params()),
                timeout=5
            )
        except Exception:
            if reply_to is not None:
                try:
                    res = await asyncio.wait_for(
                        tg("sendDice", use_helper=False, retries=0, chat_id=chat_id, emoji=emo),
                        timeout=5
                    )
                except Exception:
                    res = None
            else:
                res = None

    if res and "dice" in res:
        return fix_dice_value(game, int(res["dice"]["value"]))

    if game in ["basket", "bask", "football"]:
        return fix_dice_value(game, random.randint(1, 6))
    if game == "slot":
        return random.randint(1, 64)
    return random.randint(1, 6)


async def send_emoji_roll(chat_id: int, game: str, n: int, reply_to: int | None = None, is_bot: bool = False) -> list[int]:
    values = []
    for i in range(n):
        val = await _single_emoji_roll(chat_id, game, reply_to=reply_to)
        values.append(val)
        if i < n - 1:
            await asyncio.sleep(0.55)
    return values


# ================= GAME UI HELPERS =================
def mode_screen_text(game: str) -> str:
    return (f"{game_pe(game)} <b>Select game mode</b>\n\n• <b>Normal mode:</b> Highest value wins\n"
            f"• <b>Crazy mode:</b> Lowest value wins\n• <b>Double mode:</b> 2 emojis are rolled in 1 round\n"
            f"• <b>Triple mode:</b> 3 emojis are rolled in 1 round")


def mode_screen_kb(game: str, stake: float):
    emo = get_game_emo(game)
    return kb(
        [("Normal", f"mode:{game}:{stake}:normal", "primary", emo), ("Crazy", f"mode:{game}:{stake}:crazy", "danger", "💀")],
        [("Double", f"mode:{game}:{stake}:double", "primary", emo), ("Double Crazy", f"mode:{game}:{stake}:double_crazy", "danger", "💀")],
        [("Triple", f"mode:{game}:{stake}:triple", "primary", emo), ("Triple Crazy", f"mode:{game}:{stake}:triple_crazy", "danger", "💀")],
        [("Delete", "del", "danger", "❌")]
    )


def target_screen_text(game: str) -> str:
    return f"{game_pe(game)} <b>Select the number of points needed to win</b>\n\n{pe('ℹ️')} <i>First to reach the selected number of points wins the match!</i>"


def target_screen_kb(game: str, stake: float, mode: str):
    return kb(
        [("First to 1 point", f"tgt:{game}:{stake}:{mode}:1", "primary", "1️⃣")],
        [("First to 2 points", f"tgt:{game}:{stake}:{mode}:2", "primary", "2️⃣")],
        [("First to 3 points", f"tgt:{game}:{stake}:{mode}:3", "primary", "🏆")],
        [("Back", f"back_mode:{game}:{stake}", "danger", "❌")]
    )


def calc_cashout(stake: float, p_score: int, b_score: int, target: int) -> float:
    if p_score <= b_score or p_score <= 0:
        return 0.0
    full_win = stake * 1.92
    progress = (p_score - b_score) / float(target)
    return min(round(stake + (full_win - stake) * (0.45 + 0.35 * progress), 2), round(full_win * 0.92, 2))


def turn_kb(sess: dict, show_bot_first: bool = False, is_round_start: bool = False):
    gid = sess["gid"]
    emo = get_game_emo(sess["game"])
    m = sess["match"]
    rows = []
    if sess["type"] == "bot":
        cashout = calc_cashout(sess["stake"], m.score[0], m.score[1], sess["target"])
        if cashout > 0 and is_round_start and not sess["u_rolls"] and not sess["b_rolls"]:
            rows.append([(f"Cashout {usd(cashout)}", f"cashout:{gid}", "success", "🪙")])
        rows.append([("Send an emoji", f"roll:{gid}:me", "primary", emo)])
        if show_bot_first and sess.get("round_num", 1) == 1 and not sess["u_rolls"] and not sess["b_rolls"]:
            rows.append([("Bot rolls first", f"roll:{gid}:bot", "primary", "🤖")])
    else:
        rows.append([("Send an emoji", f"roll:{gid}:pvp", "primary", emo)])
    return kb(*rows)


# ================= GIVEAWAY HELPERS =================
def parse_duration_seconds(time_str: str) -> int:
    s = (time_str or "").strip().lower()
    if not s:
        return 3600
    try:
        if s.endswith("d"):
            return max(10, int(float(s[:-1]) * 86400))
        if s.endswith("h"):
            return max(10, int(float(s[:-1]) * 3600))
        if s.endswith("m"):
            return max(10, int(float(s[:-1]) * 60))
        if s.endswith("s"):
            return max(10, int(float(s[:-1])))
        return max(10, int(float(s) * 60))
    except Exception:
        return 3600


def format_duration_left(end_time: float) -> str:
    rem = max(0, int(end_time - time.time()))
    days, rem_sec = divmod(rem, 86400)
    hours, rem_sec = divmod(rem_sec, 3600)
    minutes, seconds = divmod(rem_sec, 60)
    if days > 0:
        return f"in {days}d {hours}h {minutes}m"
    if hours > 0:
        return f"in {hours}h {minutes}m {seconds}s"
    return f"in {minutes}m {seconds}s"


def parse_gw_join_payload(payload: str) -> tuple[str, str | None]:
    raw = (payload or "").strip()
    if raw.startswith("gwjoin_"):
        raw = raw[len("gwjoin_"):]
    elif raw.startswith("gwaff_"):
        raw = raw[len("gwaff_"):]

    m = re.match(r"^(gw_\d+_\d+)(?:_(.+))?$", raw)
    if m:
        gw_id = m.group(1)
        aff_name = m.group(2)
        return gw_id, aff_name if aff_name else None

    if "_" in raw:
        left, right = raw.rsplit("_", 1)
        if right and not right.isdigit():
            return left, right
    return raw, None


def get_giveaway_join_link(gw_id: str, aff_name: str | None = None) -> str:
    bot_uname = BOT_USERNAME or "Bot"
    payload = f"gwjoin_{gw_id}_{aff_name}" if aff_name else f"gwjoin_{gw_id}"
    return f"https://t.me/{bot_uname}?start={payload}"


def get_giveaway_post_kb(gw_id: str, aff_name: str | None = None) -> dict:
    join_url = get_giveaway_join_link(gw_id, aff_name=aff_name)
    return {
        "inline_keyboard": [
            [btn("Join Giveaway", url=join_url, style="success", icon="🎉")]
        ]
    }


def build_giveaway_post_text(gw: dict, aff_name: str | None = None, custom_link: str | None = None) -> str:
    gw_id = str(gw.get("_id", ""))
    join_link = custom_link or get_giveaway_join_link(gw_id, aff_name=aff_name)

    title = html.escape(str(gw.get("title", "GIVEAWAY")))
    amount = html.escape(str(gw.get("amount", "")))
    winners_cnt = max(1, int(gw.get("winners_count", 1) or 1))
    host = html.escape(str(gw.get("host", "")))
    entries_count = len(gw.get("participants", []))
    time_left = format_duration_left(gw.get("end_time", time.time()))

    lines = []
    if aff_name:
        lines.extend([
            f"{pe('⛓️')} <b>Personal Giveaway Link Created</b>",
            f"<b>Name:</b> <code>{html.escape(aff_name)}</code>",
            f"<b>Link:</b> {html.escape(join_link)}",
            "",
            "────────────────────",
            ""
        ])

    lines.extend([
        f"{pe('🎉')} <b>{title}</b> {pe('🎉')}",
        f"{pe('💰')} <b>Prize Pool:</b> {amount}",
        f"{pe('🏆')} <b>Winners:</b> {winners_cnt}",
        f"{pe('👤')} <b>Hosted By:</b> {host}",
        "",
        f"{pe('ℹ️')} <b>Giveaway Conditions:</b>"
    ])
    f_chan = gw.get("force_channel")
    f_grp = gw.get("force_group", True)
    if f_chan:
        lines.append(f"• Must be a member of {html.escape(str(f_chan))}")
    if f_grp:
        lines.append("• Must be a member of the group (Mandatory)")
    if gw.get("cond_name"):
        lines.append(f"• Name must contain <code>{html.escape(REQUIRED_USERNAME_TAG)}</code>")
    if gw.get("cond_bio"):
        lines.append(f"• Bio must contain group link (<code>{html.escape(GROUP_INVITE_LINK)}</code>)")
    if gw.get("cond_premium"):
        lines.append("• Only Telegram Premium users")

    min_msgs = gw.get("min_messages", 0)
    notes = (gw.get("notes") or "").strip()
    if min_msgs and int(min_msgs) > 0:
        lines.extend([
            "",
            f"{pe('🎁')} <b>Bonus Entries:</b>",
            f"Active in English chats min message: {int(min_msgs)}"
        ])
        if notes:
            lines.append(html.escape(notes))
    elif notes:
        lines.extend([
            "",
            f"{pe('🎁')} <b>Bonus Entries:</b>",
            html.escape(notes)
        ])

    lines.extend([
        "",
        f"{pe('👥')} <b>Entries:</b> {entries_count}",
        f"{pe('⏱')} <b>Giveaway Ends In:</b> {html.escape(time_left)}",
        "",
        f"{pe('➡️')} To participate in the giveaway, press the button below!"
    ])
    return "\n".join(lines)


async def refresh_giveaway_entries_ui(gw_id: str):
    gw = await giveaways_db.find_one({"_id": gw_id})
    if not gw or gw.get("status") != "active":
        return
    post_text = build_giveaway_post_text(gw)
    post_kb = get_giveaway_post_kb(gw_id)
    for loc in gw.get("posts", []):
        try:
            await edit_giveaway_post(
                loc["chat_id"],
                loc["message_id"],
                post_text,
                markup=post_kb,
                is_photo=bool(loc.get("is_photo", False))
            )
        except Exception:
            pass


def start_giveaway_countdown(gw_id: str):
    old_task = giveaway_tasks.get(gw_id)
    if old_task and not old_task.done():
        old_task.cancel()
    giveaway_tasks[gw_id] = asyncio.create_task(giveaway_countdown_task(gw_id))


def build_giveaway_wizard_conditions_ui(uid: int, gw: dict):
    c_name = "✅ Name @redcube" if gw.get("cond_name") else "⬜ Name @redcube"
    c_bio = "✅ Bio Group Link" if gw.get("cond_bio") else "⬜ Bio Group Link"
    c_prem = "✅ Only Premium" if gw.get("cond_premium") else "⬜ Only Premium"
    c_msg = f"✅ Min Msg ({gw['min_messages']})" if gw.get("min_messages") else "⬜ Min Msg in Group"
    c_cap = "✅ Captcha: ON" if gw.get("captcha", True) else "⬜ Captcha: OFF"
    f_chan_label = gw.get("force_channel") or "None"
    w_cnt = max(1, int(gw.get("winners_count", 1) or 1))

    text = (
        f"{pe('⚙️')} <b>Giveaway Conditions Setup</b>\n\n"
        f"• Number of Winners: <b>{w_cnt}</b>\n"
        f"• Force Join Channel: <b>{html.escape(str(f_chan_label))}</b>\n"
        f"• Force Join Group: <b>Mandatory</b>\n"
        f"• Name required (<code>{REQUIRED_USERNAME_TAG}</code>): <b>{'ON' if gw.get('cond_name') else 'OFF'}</b>\n"
        f"• Bio required (Group link): <b>{'ON' if gw.get('cond_bio') else 'OFF'}</b>\n"
        f"• Only Premium users: <b>{'ON' if gw.get('cond_premium') else 'OFF'}</b>\n"
        f"• Min message in group: <b>{gw.get('min_messages') or 'OFF'}</b>\n"
        f"• Captcha check: <b>{'ON' if gw.get('captcha', True) else 'OFF'}</b>\n\n"
        f"Click <b>Next (Notes)</b> when ready."
    )
    markup = kb(
        [(c_name, "gw_toggle_name", "success" if gw.get("cond_name") else "primary"),
         (c_bio, "gw_toggle_bio", "success" if gw.get("cond_bio") else "primary")],
        [(c_prem, "gw_toggle_prem", "success" if gw.get("cond_premium") else "primary"),
         (c_msg, "gw_ask_minmsg", "success" if gw.get("min_messages") else "primary")],
        [(c_cap, "gw_toggle_cap", "success" if gw.get("captcha", True) else "primary")],
        [("Next: Notes ➡️", "gw_to_notes", "success"), ("Back", "gw_start_new", "danger")]
    )
    return text, markup


async def update_giveaway_wizard_msg(uid: int, text: str, markup=None, force_new: bool = False):
    wiz = giveaway_wizard.get(uid)
    if not wiz:
        return
    chat_id = wiz.get("dm_chat_id", uid)
    msg_id = wiz.get("wizard_msg_id")
    if msg_id and not force_new:
        res = await edit_msg(chat_id, msg_id, text, markup=markup, owner_id=uid)
        if res and "message_id" in res:
            wiz["wizard_msg_id"] = res["message_id"]
            msg_owner[(chat_id, res["message_id"])] = uid
    else:
        res = await send_msg(chat_id, text, markup=markup, owner_id=uid)
        if res and "message_id" in res:
            wiz["wizard_msg_id"] = res["message_id"]


async def complete_giveaway_join(uid: int, gw_id: str, aff_name: str | None = None) -> tuple[bool, str]:
    gw = await giveaways_db.find_one({"_id": gw_id, "status": "active"})
    if not gw:
        return False, "This giveaway has already ended!"
    update_ops = {"$addToSet": {"participants": uid}}
    if aff_name:
        update_ops["$addToSet"][f"affiliates_by_name.{aff_name}"] = uid
    await giveaways_db.update_one({"_id": gw_id}, update_ops)
    asyncio.create_task(refresh_giveaway_entries_ui(gw_id))
    return True, "joined"


async def record_giveaway_entry(client: Client, uid: int, user_obj, gw_id: str, aff_name: str | None = None):
    gw = await giveaways_db.find_one({"_id": gw_id, "status": "active"})
    if not gw:
        return False, "This giveaway has already ended!"
    if uid in gw.get("participants", []):
        return True, "joined"

    f_chan = gw.get("force_channel")
    target_grp = gw.get("target_chat_id", TRACK_GROUP_ID)

    chan_ok = await _check_single_chat_membership(client, f_chan, uid) if f_chan else True
    grp_ok = await _check_single_chat_membership(client, target_grp, uid)

    if not (chan_ok and grp_ok):
        join_rows = []
        if f_chan and not chan_ok:
            chan_clean = str(f_chan).lstrip("@")
            chan_url = f"https://t.me/{chan_clean}" if not chan_clean.lstrip("-").isdigit() else GROUP_INVITE_LINK
            join_rows.append([btn(f"Join Channel ({f_chan})", url=chan_url, style="primary", icon="📢")])
        if not grp_ok:
            join_rows.append([btn("Join Group (Mandatory)", url=GROUP_INVITE_LINK, style="primary", icon="👥")])
        enter_cb = f"gw_enter:{gw_id}:{aff_name}" if aff_name else f"gw_enter:{gw_id}"
        join_rows.append([btn("Join Giveaway", data=enter_cb, style="success", icon="🎉")])
        missing_txt = []
        if f_chan and not chan_ok:
            missing_txt.append(f"Channel: <b>{html.escape(str(f_chan))}</b>")
        if not grp_ok:
            missing_txt.append("Group: <b>Mandatory</b>")
        await send_msg(
            uid,
            f"{pe('⚠️')} <b>You must join the required chat(s) before participating:</b>\n" + "\n".join(f"• {x}" for x in missing_txt) + "\n\nJoin above and click <b>Join Giveaway</b>.",
            markup={"inline_keyboard": join_rows}
        )
        return False, "Please join the required channel and group first!"

    try:
        u_chat = await asyncio.wait_for(app.get_chat(uid), timeout=4)
    except Exception:
        u_chat = None

    if gw.get("cond_name"):
        full_nm = f"{user_obj.first_name or ''} {user_obj.last_name or ''}".lower()
        if REQUIRED_USERNAME_TAG.lower() not in full_nm:
            return False, f"Please add {REQUIRED_USERNAME_TAG} to your Telegram name first!"

    if gw.get("cond_bio"):
        bio_txt = (u_chat.bio if u_chat else "") or ""
        if GROUP_INVITE_LINK.lower() not in bio_txt.lower():
            return False, f"Please add the group link ({GROUP_INVITE_LINK}) to your bio first!"

    if gw.get("cond_premium"):
        if not getattr(user_obj, "is_premium", False):
            return False, "Only Telegram Premium users can enter this giveaway!"

    min_m = int(gw.get("min_messages", 0) or 0)
    if min_m > 0:
        act = await activity_db.aggregate([
            {"$match": {"user_id": uid, "group_id": target_grp}},
            {"$group": {"_id": None, "total": {"$sum": "$message_count"}}}
        ]).to_list(1)
        msg_cnt = act[0]["total"] if act else 0
        if msg_cnt < min_m:
            return False, f"You need at least {min_m} messages in the group! Current: {msg_cnt}"

    if gw.get("captcha", True):
        a_num = random.randint(1, 9)
        b_num = random.randint(1, 9)
        ans = a_num + b_num
        giveaway_captcha_sessions[(uid, gw_id)] = {"ans": ans, "ts": time.time(), "aff_name": aff_name}
        await send_msg(
            uid,
            f"{pe('🤖')} <b>Captcha Verification:</b> What is <b>{a_num} + {b_num}</b>?\n\n<i>Reply with the answer number.</i>"
        )
        return False, ""

    return await complete_giveaway_join(uid, gw_id, aff_name=aff_name)


async def _pick_weighted_winners(gw: dict, participants: list[int], count: int, exclude_uids: set[int] | None = None) -> list[int]:
    excluded = exclude_uids or set()
    eligible = [u for u in participants if u not in excluded]
    if not eligible or count <= 0:
        return []
    target_chat = gw.get("target_chat_id", TRACK_GROUP_ID)
    week_ago = str(datetime.date.today() - datetime.timedelta(days=7))
    act_docs = await activity_db.aggregate([
        {"$match": {"user_id": {"$in": eligible}, "group_id": target_chat, "date": {"$gte": week_ago}}},
        {"$group": {"_id": "$user_id", "total": {"$sum": "$message_count"}}}
    ]).to_list(length=None)
    act_map = {d["_id"]: d["total"] for d in act_docs}
    active_candidates = [u for u in eligible if act_map.get(u, 0) > 0]
    pool = list(active_candidates if active_candidates else eligible)
    weights = [1 + act_map.get(u, 0) for u in pool]
    take_n = min(count, len(pool))
    chosen_list = []
    for _ in range(take_n):
        if not pool:
            break
        chosen = random.choices(pool, weights=weights, k=1)[0]
        idx = pool.index(chosen)
        chosen_list.append(chosen)
        pool.pop(idx)
        weights.pop(idx)
    return chosen_list


async def _format_winners_list(winner_uids: list[int]) -> list[str]:
    lines = []
    for i, w_uid in enumerate(winner_uids, start=1):
        u_doc = await users_db.find_one({"user_id": w_uid})
        w_name = html.escape(await fetch_real_name(w_uid, u_doc.get("name") if u_doc else None))
        banned_tag = " <i>(No reward - Bot Banned)</i>" if await is_bot_banned(w_uid) else ""
        lines.append(f"<b>{i}.</b> <a href='tg://user?id={w_uid}'>{w_name}</a> (<code>{w_uid}</code>){banned_tag}")
    return lines


def _build_admin_review_kb(gw_id: str, winners: list[int]) -> dict:
    rows = [
        [btn("Confirm", data=f"gw_rev_confirm:{gw_id}", style="success", icon="✅"),
         btn("Reroll", data=f"gw_rev_reroll:{gw_id}", style="primary", icon="🔄"),
         btn("Cancel", data=f"gw_rev_cancel:{gw_id}", style="danger", icon="❌")]
    ]
    if 2 <= len(winners) <= 4:
        pick_row = [btn(f"Reroll #{i+1}", data=f"gw_rev_pick:{gw_id}:{i}", style="primary") for i in range(len(winners))]
        rows.append(pick_row)
        rows.append([btn("Reroll All", data=f"gw_rev_all:{gw_id}", style="danger")])
    return {"inline_keyboard": rows}


async def _send_or_update_admin_review(gw_id: str, admin_chat_id: int | None = None, edit_msg_id: int | None = None):
    rev = pending_giveaway_reviews.get(gw_id)
    if not rev:
        return
    gw = rev["gw"]
    winners = rev["winners"]
    participants = rev["participants"]
    title = html.escape(str(gw.get("title", "GIVEAWAY")))
    amount = html.escape(str(gw.get("amount", "")))
    desired_winners = max(1, int(gw.get("winners_count", 1) or 1))

    if winners:
        w_lines = await _format_winners_list(winners)
        w_block = f"{pe('🏆')} <b>Winners ({len(winners)}/{desired_winners}):</b>\n" + "\n".join(w_lines)
    else:
        w_block = f"{pe('❌')} <b>No eligible participants entered!</b>"

    txt = (
        f"{pe('🎉')} <b>Giveaway Ended — Admin Review</b>\n\n"
        f"<b>Giveaway:</b> {title}\n"
        f"<b>Prize Pool:</b> {amount}\n"
        f"<b>Total Entries:</b> {len(participants)}\n\n"
        f"{w_block}\n\n"
        f"Choose an action below:"
    )
    markup = _build_admin_review_kb(gw_id, winners)
    target_admin = admin_chat_id or rev.get("admin_id") or int(gw.get("created_by") or OWNER_ID)
    target_mid = edit_msg_id if edit_msg_id is not None else rev.get("admin_msg_id")

    if target_mid:
        res = await edit_msg(target_admin, target_mid, txt, markup=markup, owner_id=target_admin)
        if res and "message_id" in res:
            rev["admin_msg_id"] = res["message_id"]
    else:
        res = await send_msg(target_admin, txt, markup=markup, owner_id=target_admin)
        if res and "message_id" in res:
            rev["admin_id"] = target_admin
            rev["admin_msg_id"] = res["message_id"]


async def _publish_final_giveaway_result(gw_id: str, cancelled: bool = False):
    rev = pending_giveaway_reviews.pop(gw_id, None)
    gw = (rev["gw"] if rev else None) or await giveaways_db.find_one({"_id": gw_id})
    if not gw:
        return

    new_status = "cancelled" if cancelled else "ended"
    await giveaways_db.update_one({"_id": gw_id}, {"$set": {"status": new_status}})

    title = html.escape(str(gw.get("title", "GIVEAWAY")))
    amount = html.escape(str(gw.get("amount", "")))
    participants = (rev["participants"] if rev else gw.get("participants", []))

    if cancelled:
        end_text = (
            f"{pe('❌')} <b>{title} CANCELLED</b>\n\n"
            f"{pe('💰')} <b>Prize Pool:</b> {amount}\n"
            f"{pe('👥')} <b>Total Entries:</b> {len(participants)}"
        )
        for loc in gw.get("posts", []):
            await edit_giveaway_post(
                loc["chat_id"],
                loc["message_id"],
                end_text,
                markup=None,
                is_photo=bool(loc.get("is_photo", False))
            )
        return

    selected_winners = rev["winners"] if rev else []
    desired_winners = max(1, int(gw.get("winners_count", 1) or 1))

    if selected_winners:
        winner_lines = await _format_winners_list(selected_winners)
        for w_uid in selected_winners:
            if await is_bot_banned(w_uid):
                continue
            try:
                await send_msg(w_uid, f"{pe('🎉')} <b>Congratulations!</b> You won <b>{amount}</b> in giveaway <b>{title}</b>!")
            except Exception:
                pass
        end_text = (
            f"{pe('🎉')} <b>{title} ENDED!</b> {pe('🎉')}\n\n"
            f"{pe('💰')} <b>Prize Pool:</b> {amount}\n"
            f"{pe('🏆')} <b>Winners ({len(selected_winners)}/{desired_winners}):</b>\n" + "\n".join(winner_lines) + "\n\n"
            f"{pe('👥')} <b>Total Entries:</b> {len(participants)}"
        )
    else:
        end_text = (
            f"{pe('🎉')} <b>{title} ENDED!</b> {pe('🎉')}\n\n"
            f"{pe('💰')} <b>Prize Pool:</b> {amount}\n"
            f"{pe('❌')} <b>No eligible participants entered!</b>"
        )

    for loc in gw.get("posts", []):
        l_chat = loc["chat_id"]
        l_msg = loc["message_id"]
        is_photo = bool(loc.get("is_photo", False))
        await edit_giveaway_post(l_chat, l_msg, end_text, markup=None, is_photo=is_photo)


async def giveaway_countdown_task(gw_id: str):
    while True:
        try:
            await asyncio.sleep(20)
            gw = await giveaways_db.find_one({"_id": gw_id, "status": "active"})
            if not gw:
                last_gw_edit_state.pop(gw_id, None)
                break
            now = time.time()
            end_time = gw.get("end_time", now)
            parts_count = len(gw.get("participants", []))
            rem_bucket = int(max(0, end_time - now) // 20)
            prev_ts, prev_parts, prev_bucket = last_gw_edit_state.get(gw_id, (0.0, -1, -1))

            if parts_count != prev_parts or rem_bucket != prev_bucket or (now - prev_ts) >= 30:
                last_gw_edit_state[gw_id] = (now, parts_count, rem_bucket)
                post_text = build_giveaway_post_text(gw)
                post_kb = get_giveaway_post_kb(gw_id)
                for loc in gw.get("posts", []):
                    try:
                        await edit_giveaway_post(
                            loc["chat_id"],
                            loc["message_id"],
                            post_text,
                            markup=post_kb,
                            is_photo=bool(loc.get("is_photo", False))
                        )
                    except Exception:
                        pass

            if now >= end_time:
                last_gw_edit_state.pop(gw_id, None)
                await finalize_giveaway(gw_id)
                break
        except asyncio.CancelledError:
            last_gw_edit_state.pop(gw_id, None)
            break
        except Exception as e:
            print(f"[giveaway_countdown_task error] {gw_id}: {e}")


async def finalize_giveaway(gw_id: str, cancelled: bool = False):
    gw = await giveaways_db.find_one({"_id": gw_id, "status": "active"})
    if not gw:
        return
    giveaway_tasks.pop(gw_id, None)
    last_gw_edit_state.pop(gw_id, None)

    if cancelled:
        await _publish_final_giveaway_result(gw_id, cancelled=True)
        return

    participants = gw.get("participants", [])
    desired_winners = max(1, int(gw.get("winners_count", 1) or 1))
    selected_winners = await _pick_weighted_winners(gw, participants, desired_winners)

    admin_target = int(gw.get("created_by") or OWNER_ID)
    pending_giveaway_reviews[gw_id] = {
        "gw": gw,
        "participants": participants,
        "winners": selected_winners,
        "admin_id": admin_target,
        "admin_msg_id": None
    }
    await _send_or_update_admin_review(gw_id, admin_chat_id=admin_target)


# ================= MATCH ENGINE =================
async def finish_match(sess: dict, payout_a: float, payout_b: float = 0.0, cashed_out: bool = False, reply_to_id: int = None):
    gid = sess["gid"]
    chat_id = sess["chat_id"]
    game = sess["game"]
    stake = sess["stake"]
    mode = sess["mode"]
    target = sess["target"]
    m = sess["match"]
    ua, ub = sess["ua"], sess["ub"]

    sess["status"] = "ended"
    sess["rolling"] = False

    matches.pop(gid, None)
    user_match.pop(ua, None)
    busy.discard(ua)
    if ub:
        user_match.pop(ub, None)
        busy.discard(ub)

    p1_mention = mention(ua)
    p2_mention = mention(ub) if ub else f"{pe('🤖')} <b>{html.escape(CASINO_NAME)}</b>"

    ua_banned = await is_bot_banned(ua)
    ub_banned = await is_bot_banned(ub) if ub else False
    eff_payout_a = 0.0 if ua_banned else payout_a
    eff_payout_b = 0.0 if ub_banned else payout_b

    if sess["type"] == "bot":
        await db_close_game(gid, eff_payout_a)
        if cashed_out or eff_payout_a > 0:
            w_line = f"{pe('👑')} <b>Winner:</b> {p1_mention} — <b>{m.score[0]} points</b>"
            l_line = f"{pe('👎')} <b>Loser:</b> {p2_mention} — <b>{m.score[1]} points</b>"
            win_amt = eff_payout_a
        else:
            w_line = f"{pe('👑')} <b>Winner:</b> {p2_mention} — <b>{m.score[1]} points</b>"
            l_line = f"{pe('👎')} <b>Loser:</b> {p1_mention} — <b>{m.score[0]} points</b>"
            win_amt = 0.0
        who_tag = "bot"
    else:
        await db_close_game(gid, eff_payout_a)
        if sess.get("gid_b"):
            await db_close_game(sess["gid_b"], eff_payout_b)
        if eff_payout_a == eff_payout_b and eff_payout_a > 0:
            w_line = f"{pe('🤝')} <b>Match Tied!</b>"
            l_line = f"Both players got <b>{m.score[0]} points</b>"
            win_amt = eff_payout_a
        elif eff_payout_a > 0:
            w_line, l_line, win_amt = f"{pe('👑')} <b>Winner:</b> {p1_mention} — <b>{m.score[0]} points</b>", f"{pe('👎')} <b>Loser:</b> {p2_mention} — <b>{m.score[1]} points</b>", eff_payout_a
        elif eff_payout_b > 0:
            w_line, l_line, win_amt = f"{pe('👑')} <b>Winner:</b> {p2_mention} — <b>{m.score[1]} points</b>", f"{pe('👎')} <b>Loser:</b> {p1_mention} — <b>{m.score[0]} points</b>", eff_payout_b
        else:
            w_line, l_line, win_amt = f"{pe('👑')} <b>Match Finished</b>", f"No reward credited", 0.0
        who_tag = "pvp"

    end_text = f"{pe('🌊')} <b>The game has ended</b>\n\n{w_line}\n{l_line}\n<b>Winnings — {usd(win_amt)}</b> {pe('🪙')}"
    end_kb = kb(
        [("Repeat", f"opp:{game}:{stake}:{mode}:{target}:{who_tag}", "primary", "🔄"),
         ("x2 Double", f"opp:{game}:{stake * 2}:{mode}:{target}:{who_tag}", "success", "🪙")],
        [("Change mode", f"back_mode:{game}:{stake}", "danger", "❌")]
    )
    if sess.get("prompt_msg_id"):
        asyncio.create_task(clear_buttons(chat_id, sess["prompt_msg_id"]))
    await send_msg(chat_id, end_text, markup=end_kb, owner_id=ua, reply_to=reply_to_id)

    if win_amt > 0:
        winner_id = ua if eff_payout_a > 0 else (ub if eff_payout_b > 0 and ub else None)
        if winner_id and not await is_bot_banned(winner_id):
            u_doc = await users_db.find_one({"user_id": winner_id})
            if u_doc and u_doc.get("anonymous", False):
                display_name = "Anonymous"
            else:
                display_name = u_doc.get("name", "Player") if u_doc else "Player"
            safe_display_name = display_name.replace("<", "").replace(">", "")
            log_text = (
                f"{pe('🏆')} <b>Match Ended</b>\n\n"
                f"{pe('🎮')} <b>Game:</b> {game.title()} (Mode: {get_mode_label(mode)})\n"
                f"{pe('👑')} <b>Winner:</b> {safe_display_name}\n"
                f"{pe('💰')} <b>Won:</b> {usd(win_amt)} Coins"
            )
            try:
                await send_msg(WIN_LOG_CHANNEL_ID, log_text, disable_web_page_preview=True)
            except Exception:
                pass


async def evaluate_round(sess: dict, reply_to_id: int = None):
    m, chat_id, game, ua, ub = sess["match"], sess["chat_id"], sess["game"], sess["ua"], sess["ub"]
    p1_mention = mention(ua)
    p2_mention = mention(ub) if ub else f"{pe('🤖')} <b>{html.escape(CASINO_NAME)}</b>"
    mine, theirs = list(sess["u_rolls"]), list(sess["b_rolls"])
    sess["u_rolls"], sess["b_rolls"] = [], []
    w = m.play_round(mine, theirs)

    if sess.get("prompt_msg_id"):
        asyncio.create_task(clear_buttons(chat_id, sess["prompt_msg_id"]))
        sess["prompt_msg_id"] = None

    if m.winner is not None:
        sess["status"] = "ended"
        sess["rolling"] = False
        if sess["type"] == "bot":
            await finish_match(sess, round(sess["stake"] * 1.92, 2) if m.winner == 0 else 0.0, reply_to_id=reply_to_id)
        else:
            pot = round(2 * sess["stake"] * 0.95, 2)
            await finish_match(sess, pot if m.winner == 0 else 0.0, 0.0 if m.winner == 0 else pot, reply_to_id=reply_to_id)
        return

    sess["round_num"] = sess.get("round_num", 1) + 1
    tie_note = f"\n{pe('🤝')} <b>Tie round — replay!</b>" if w is None else ""
    score_header = f"{game_pe(game)} <b>Score (Round {sess['round_num'] - 1})</b>\n\n• {p1_mention}: <b>{m.score[0]} points</b>\n• {p2_mention}: <b>{m.score[1]} points</b>{tie_note}"

    if sess["type"] == "bot" and random.choice([True, False]):
        score_msg = await send_msg(chat_id, f"{score_header}\n\n{p2_mention} <b>is rolling first...</b>", reply_to=reply_to_id)
        bot_reply_id = score_msg["message_id"] if score_msg else reply_to_id
        bot_rolls = await send_emoji_roll(chat_id, game, m.rolls_needed, reply_to=bot_reply_id, is_bot=True)
        sess["b_rolls"] = bot_rolls
        sess["turn_uid"] = ua
        sess["last_action"] = time.time()
        sess["rolling"] = False
        sent = await send_msg(chat_id, f"{p1_mention}, <b>your turn!</b> {game_pe(game)}", markup=turn_kb(sess, is_round_start=True), owner_id=ua, reply_to=reply_to_id)
        sess["prompt_msg_id"] = sent["message_id"] if sent else 0
    else:
        sess["turn_uid"] = ua
        sess["last_action"] = time.time()
        sess["rolling"] = False
        sent = await send_msg(chat_id, f"{score_header}\n\n{p1_mention}, <b>your turn!</b> {game_pe(game)}", markup=turn_kb(sess, is_round_start=True), owner_id=ua, reply_to=reply_to_id)
        sess["prompt_msg_id"] = sent["message_id"] if sent else 0


async def handle_roll_button(sess: dict, uid: int, order: str, reply_to_id: int = None):
    lock: asyncio.Lock = sess["lock"]
    async with lock:
        if sess.get("status") != "playing" or sess.get("rolling"):
            return
        sess["rolling"] = True
        sess["last_action"] = time.time()
        if sess.get("prompt_msg_id"):
            asyncio.create_task(clear_buttons(sess["chat_id"], sess["prompt_msg_id"]))
            sess["prompt_msg_id"] = None

    chat_id, game, m = sess["chat_id"], sess["game"], sess["match"]
    needed = m.rolls_needed

    try:
        if sess["type"] == "bot":
            if order == "bot" and not sess["b_rolls"] and not sess["u_rolls"]:
                bot_rolls = await send_emoji_roll(chat_id, game, needed, reply_to=reply_to_id, is_bot=True)
                async with lock:
                    if sess.get("status") != "playing":
                        return
                    sess["b_rolls"] = bot_rolls
                    sess["turn_uid"] = sess["ua"]
                    sess["last_action"] = time.time()
                    sess["rolling"] = False
                    sent = await send_msg(chat_id, f"{mention(sess['ua'])}, <b>your turn!</b> {game_pe(game)}", markup=turn_kb(sess, is_round_start=False), owner_id=sess["ua"], reply_to=reply_to_id)
                    sess["prompt_msg_id"] = sent["message_id"] if sent else 0
                return

            rem_u = needed - len(sess["u_rolls"])
            if rem_u > 0:
                new_u = await send_emoji_roll(chat_id, game, rem_u, reply_to=reply_to_id)
                sess["u_rolls"] += new_u

            rem_b = needed - len(sess["b_rolls"])
            if rem_b > 0:
                b_msg = await send_msg(chat_id, f"{pe('🤖')} <b>{html.escape(CASINO_NAME)}'s turn...</b>", reply_to=reply_to_id)
                new_b = await send_emoji_roll(chat_id, game, rem_b, reply_to=b_msg["message_id"] if b_msg else reply_to_id, is_bot=True)
                sess["b_rolls"] += new_b

            async with lock:
                if sess.get("status") != "playing":
                    return
                await evaluate_round(sess, reply_to_id=reply_to_id)
        else:
            if uid == sess["ua"]:
                rem = needed - len(sess["u_rolls"])
                if rem > 0:
                    new_u = await send_emoji_roll(chat_id, game, rem, reply_to=reply_to_id)
                    sess["u_rolls"] += new_u
                async with lock:
                    if sess.get("status") != "playing":
                        return
                    sess["turn_uid"] = sess["ub"]
                    sess["last_action"] = time.time()
                    sess["rolling"] = False
                    sent = await send_msg(chat_id, f"{mention(sess['ub'])}, <b>your turn!</b> {game_pe(game)}", markup=turn_kb(sess, is_round_start=False), owner_id=sess["ub"], reply_to=reply_to_id)
                    sess["prompt_msg_id"] = sent["message_id"] if sent else 0
            elif uid == sess["ub"]:
                rem = needed - len(sess["b_rolls"])
                if rem > 0:
                    new_b = await send_emoji_roll(chat_id, game, rem, reply_to=reply_to_id)
                    sess["b_rolls"] += new_b
                async with lock:
                    if sess.get("status") != "playing":
                        return
                    await evaluate_round(sess, reply_to_id=reply_to_id)
    except Exception as e:
        print(f"[handle_roll_button error] gid={sess.get('gid')}: {e}")
        async with lock:
            sess["rolling"] = False
            sess["last_action"] = time.time()
            if sess.get("status") == "playing":
                try:
                    sent = await send_msg(chat_id, f"{pe('⚠️')} {mention(sess['turn_uid'])}, <b>tap below to continue your turn:</b>", markup=turn_kb(sess), owner_id=sess["turn_uid"], reply_to=reply_to_id)
                    sess["prompt_msg_id"] = sent["message_id"] if sent else 0
                except Exception:
                    pass
    finally:
        if sess.get("status") != "playing":
            sess["rolling"] = False


# ================= BACKGROUND TIMERS =================
async def weekly_race_timer_task():
    while True:
        await asyncio.sleep(5)
        conf = await get_config()
        if not conf.get("race_enabled", False):
            continue
        start_time = conf.get("race_start_time")
        if not start_time:
            await config_db.update_one({"_id": "settings"}, {"$set": {"race_start_time": time.time()}}, upsert=True)
            CONFIG_CACHE["time"] = 0
            continue
        elapsed = time.time() - start_time
        duration = 7 * 24 * 3600
        if elapsed >= duration:
            pipeline = [
                {"$match": {"weekly_coin_wagered": {"$gt": 0}}},
                {"$sort": {"weekly_coin_wagered": -1}},
                {"$limit": 3}
            ]
            winners = await users_db.aggregate(pipeline).to_list(length=3)
            rewards = [25.0, 15.0, 10.0]
            log_text = f"{pe('🏆')} <b>7-DAY WEEKLY COIN RACE ENDED! Rewards Distributed!</b>\n\n"
            if winners:
                for i, winner in enumerate(winners):
                    uid = winner["user_id"]
                    reward = rewards[i] if i < len(rewards) else 0.0
                    safe_name = html.escape(winner.get("name", "Player"))
                    score = round(winner.get("weekly_coin_wagered", 0))
                    if await is_bot_banned(uid):
                        log_text += f"<b>{i+1}.</b> {safe_name} ({score:,} Coins) - No reward (Bot Banned)\n"
                        continue
                    if reward > 0:
                        await users_db.update_one({"user_id": uid}, {"$inc": {"balance": reward}})
                        log_text += f"<b>{i+1}.</b> {safe_name} ({score:,} Coins) - Won {usd(reward)}\n"
                        try:
                            await send_msg(uid, f"{pe('🎉')} <b>Congratulations!</b> You placed #{i+1} in the 7-day Coin Race and won {usd(reward)} real balance!")
                        except Exception:
                            pass
                    else:
                        log_text += f"<b>{i+1}.</b> {safe_name} ({score:,} Coins)\n"
            else:
                log_text += "<i>No activity recorded during this race period.</i>\n"
            await config_db.update_one(
                {"_id": "settings"},
                {"$set": {"race_enabled": False}, "$unset": {"race_start_time": ""}},
                upsert=True
            )
            CONFIG_CACHE["time"] = 0
            await users_db.update_many({}, {"$set": {"weekly_coin_wagered": 0.0}})
            try:
                await send_msg(TRACK_GROUP_ID, log_text, disable_web_page_preview=True)
            except Exception:
                pass
            try:
                await send_msg(OWNER_ID, f"{pe('🛡')} <b>Admin Alert:</b> 7-day Weekly Race has successfully ended and auto-turned OFF.\n\n{log_text}")
            except Exception:
                pass


async def weekly_refferal_race_timer_task():
    while True:
        await asyncio.sleep(5)
        conf = await get_config()
        if not conf.get("refferal_race_enabled", False):
            continue
        start_time = conf.get("refferal_race_start_time")
        if not start_time:
            await config_db.update_one({"_id": "settings"}, {"$set": {"refferal_race_start_time": time.time()}}, upsert=True)
            CONFIG_CACHE["time"] = 0
            continue
        elapsed = time.time() - start_time
        duration = 7 * 24 * 3600
        if elapsed >= duration:
            pipeline = [
                {"$match": {"weekly_referrals": {"$gt": 0}}},
                {"$sort": {"weekly_referrals": -1}},
                {"$limit": 3}
            ]
            winners = await users_db.aggregate(pipeline).to_list(length=3)
            rewards = [25.0, 15.0, 10.0]
            log_text = f"{pe('🏆')} <b>7-DAY REFERRAL RACE ENDED! Rewards Distributed!</b>\n\n"
            if winners:
                for i, winner in enumerate(winners):
                    uid = winner["user_id"]
                    reward = rewards[i] if i < len(rewards) else 0.0
                    safe_name = html.escape(winner.get("name", "Player"))
                    score = winner.get("weekly_referrals", 0)
                    if await is_bot_banned(uid):
                        log_text += f"<b>{i+1}.</b> {safe_name} ({score} Referrals) - No reward (Bot Banned)\n"
                        continue
                    if reward > 0:
                        await users_db.update_one({"user_id": uid}, {"$inc": {"balance": reward}})
                        log_text += f"<b>{i+1}.</b> {safe_name} ({score} Referrals) - Won {usd(reward)}\n"
                        try:
                            await send_msg(uid, f"{pe('🎉')} <b>Congratulations!</b> You placed #{i+1} in the 7-day Referral Race and won {usd(reward)} real balance!")
                        except Exception:
                            pass
                    else:
                        log_text += f"<b>{i+1}.</b> {safe_name} ({score} Referrals)\n"
            else:
                log_text += "<i>No approved referrals recorded during this race period.</i>\n"
            await config_db.update_one(
                {"_id": "settings"},
                {"$set": {"refferal_race_enabled": False}, "$unset": {"refferal_race_start_time": ""}},
                upsert=True
            )
            CONFIG_CACHE["time"] = 0
            await users_db.update_many({}, {"$set": {"weekly_referrals": 0}})
            try:
                await send_msg(TRACK_GROUP_ID, log_text, disable_web_page_preview=True)
            except Exception:
                pass
            try:
                await send_msg(OWNER_ID, f"{pe('🛡')} <b>Admin Alert:</b> 7-day Referral Race has successfully ended.\n\n{log_text}")
            except Exception:
                pass


async def rain_timer_task(chat_id, message_id, event_id, end_time, total_amt, win_count, min_msgs, min_turnover):
    while True:
        now = time.time()
        if now >= end_time:
            break
        rem = int(end_time - now)
        mins, secs = divmod(rem, 60)
        hrs, mins = divmod(mins, 60)
        time_str = f"{hrs}h {mins}m {secs}s" if hrs > 0 else f"{mins}m {secs}s"
        event = await rain_db.find_one({"_id": event_id})
        if not event:
            break
        parts_count = len(event.get("participants", []))
        rem_bucket = rem // 20
        prev_ts, prev_parts, prev_bucket = last_rain_edit_state.get(str(event_id), (0.0, -1, -1))
        if parts_count != prev_parts or rem_bucket != prev_bucket or (now - prev_ts) >= 30:
            last_rain_edit_state[str(event_id)] = (now, parts_count, rem_bucket)
            text = (
                f"{pe('🌧')} <b>RAIN EVENT!</b> {pe('⛈')}\n\n"
                f"{pe('🌩')} <b>Total Prize:</b> {usd(total_amt)}\n"
                f"{pe('🏆')} <b>Winners:</b> {win_count}\n"
                f"{pe('✏️')} <b>Required Activity:</b> {min_msgs} daily messages in this group.\n"
                f"{pe('🔄')} <b>Min Daily Coin Turnover:</b> {usd(min_turnover)}\n\n"
                f"{pe('👥')} <b>Participants:</b> {parts_count}\n"
                f"{pe('⏱')} <b>Ends In:</b> {time_str}"
            )
            markup = kb([("Participate", f"rain_join_{event_id}", "success", "☔")])
            try:
                await tg("editMessageText", retries=0, chat_id=chat_id, message_id=message_id, text=text, reply_markup=markup, parse_mode="HTML")
            except FloodWait as e:
                await asyncio.sleep(min(int(e.value) + 1, 30))
            except MessageNotModified:
                pass
            except Exception:
                pass
        await asyncio.sleep(15)

    last_rain_edit_state.pop(str(event_id), None)
    event = await rain_db.find_one({"_id": event_id})
    if not event:
        return
    participants = event.get("participants", [])
    winners_list = []
    mentions = []
    win_amount_each = total_amt / win_count if win_count > 0 else 0
    if participants:
        p_docs = await users_db.find({"user_id": {"$in": participants}}).to_list(length=None)
        p_dict = {d["user_id"]: d.get("name", "").lower() for d in p_docs}
        population = []
        weights = []
        for p in participants:
            population.append(p)
            name = p_dict.get(p, "")
            if "redcube" in name:
                weights.append(5)
            else:
                weights.append(1)
        win_count_actual = min(win_count, len(population))
        for _ in range(win_count_actual):
            if not population:
                break
            winner_choice = random.choices(population, weights=weights, k=1)[0]
            idx = population.index(winner_choice)
            winners_list.append(winner_choice)
            population.pop(idx)
            weights.pop(idx)
        for wid in winners_list:
            u_info = await get_or_create_user(wid)
            if await is_bot_banned(wid):
                mentions.append(f"<a href='tg://user?id={wid}'>{html.escape(u_info['name'])}</a> <i>(No reward - Bot Banned)</i>")
                continue
            await users_db.update_one({"user_id": wid}, {"$inc": {"balance": win_amount_each}}, upsert=True)
            mentions.append(f"<a href='tg://user?id={wid}'>{html.escape(u_info['name'])}</a>")
            try:
                await send_msg(wid, f"{pe('🎉')} <b>Congratulations!</b> You won {usd(win_amount_each)} real cash in the Rain Event!")
            except Exception:
                pass
    if not mentions:
        final_text = f"{pe('🌧')} <b>RAIN EVENT ENDED!</b> {pe('⛈')}\n\n{pe('❌')} <b>No eligible participants joined in time!</b>"
    else:
        final_text = f"{pe('🌧')} <b>RAIN EVENT ENDED!</b> {pe('⛈')}\n\n{pe('🌩')} <b>Total Dropped:</b> {usd(total_amt)}\n{pe('🎁')} <b>Prize Each:</b> {usd(win_amount_each)}\n\n{pe('🏆')} <b>Winners:</b>\n"
        for i, m in enumerate(mentions, 1):
            final_text += f"<blockquote>{i}. {m}</blockquote>\n"
    try:
        await tg("editMessageText", retries=0, chat_id=chat_id, message_id=message_id, text=final_text, reply_markup=None, parse_mode="HTML")
    except Exception:
        pass
    await rain_db.delete_one({"_id": event_id})


async def background_verification_check():
    while True:
        try:
            verified_users = await users_db.find({"verified": True}).to_list(length=None)
            for u in verified_users:
                uid = u.get("user_id")
                if uid:
                    verified_users_cache.add(uid)
                    if not u.get("permanently_verified"):
                        await users_db.update_one({"user_id": uid}, {"$set": {"permanently_verified": True}})
                await asyncio.sleep(0.2)
        except Exception:
            pass
        await asyncio.sleep(300)


async def sweeper():
    while True:
        await asyncio.sleep(10)
        now = time.time()
        for gid, sess in list(matches.items()):
            try:
                if sess.get("status") == "waiting" and now - sess.get("created_at", now) >= 120:
                    matches.pop(gid, None)
                    ua = sess["ua"]
                    user_match.pop(ua, None)
                    busy.discard(ua)
                    await db_void_game(gid)
                    if sess.get("prompt_msg_id"):
                        asyncio.create_task(clear_buttons(sess["chat_id"], sess["prompt_msg_id"]))
                    await send_msg(sess["chat_id"], f"{pe('⏳')} <b>No opponent joined</b> {mention(ua)}'s <b>PvP match — stake refunded.</b>", owner_id=ua)
                elif sess.get("status") == "playing":
                    if sess.get("rolling") and now - sess.get("last_action", now) >= 40:
                        sess["rolling"] = False
                        sent = await send_msg(
                            sess["chat_id"],
                            f"{pe('⚠️')} {mention(sess['turn_uid'])}, <b>tap below to continue your turn:</b>",
                            markup=turn_kb(sess, is_round_start=True),
                            owner_id=sess["turn_uid"]
                        )
                        if sent and "message_id" in sent:
                            sess["prompt_msg_id"] = sent["message_id"]
                    elif now - sess.get("last_action", now) >= 300:
                        await db_void_game(gid)
                        if sess.get("gid_b"):
                            await db_void_game(sess["gid_b"])
                        matches.pop(gid, None)
                        user_match.pop(sess["ua"], None)
                        busy.discard(sess["ua"])
                        if sess.get("ub"):
                            user_match.pop(sess["ub"], None)
                            busy.discard(sess["ub"])
                        if sess.get("prompt_msg_id"):
                            asyncio.create_task(clear_buttons(sess["chat_id"], sess["prompt_msg_id"]))
                        try:
                            await send_msg(sess["chat_id"], f"{pe('⏳')} <b>Game timed out due to 5 minutes of inactivity. Stakes refunded.</b>")
                        except Exception:
                            pass
            except Exception as e:
                print(f"Sweeper Error on Game ID {gid}: {e}")


# ================= BOT BAN, BOT UNBAN, UNMUTEALL & SENDVERIFY COMMANDS =================
@app.on_message(filters.command("sendverify"))
async def sendverify_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    status_msg = await send_msg(
        message.chat.id,
        f"{pe('⏳')} <b>Sending verification prompt to unverified users...</b>",
        reply_to=message.id
    )
    users = await users_db.find(
        {"ip_verified": {"$ne": True}, "verified": {"$ne": True}},
        {"user_id": 1}
    ).to_list(length=None)
    sent_count = 0
    for u in users:
        target_uid = u.get("user_id")
        if not target_uid or await is_admin(target_uid) or await is_ip_verified(int(target_uid)):
            continue
        try:
            res = await send_auto_verify_prompt(int(target_uid), int(target_uid), force=True)
            if res:
                sent_count += 1
            await asyncio.sleep(0.08)
        except Exception:
            pass

    done_txt = (
        f"{pe('✅')} <b>Verification Prompt Sent!</b>\n\n"
        f"{pe('👥')} <b>Delivered To:</b> {sent_count} unverified users"
    )
    if status_msg and "message_id" in status_msg:
        await edit_msg(message.chat.id, status_msg["message_id"], done_txt)
    else:
        await send_msg(message.chat.id, done_txt, reply_to=message.id)


@app.on_message(filters.command("botban"))
async def botban_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    target_id, safe_name = await resolve_target_user(message, arg_index=1)
    if not target_id:
        return await send_msg(message.chat.id, "<b>Usage:</b> Reply to a user or use <code>/botban [username/user_id]</code>", reply_to=message.id)
    if target_id == OWNER_ID:
        return await send_msg(message.chat.id, f"{pe('❌')} <b>Cannot bot-ban the owner.</b>", reply_to=message.id)

    await get_or_create_user(target_id)
    await users_db.update_one({"user_id": target_id}, {"$set": {"bot_banned": True}})
    bot_banned_cache.add(target_id)
    await send_msg(
        message.chat.id,
        f"{pe('🚫')} <b>User Reward-Banned from Bot!</b>\n\n{pe('👤')} <b>User:</b> <a href='tg://user?id={target_id}'>{safe_name}</a> (<code>{target_id}</code>)\nThis user can still play/use the bot, but will receive <b>no rewards</b> (no draws, rain, giveaways, bonus, referral rewards, or prize payouts).",
        reply_to=message.id
    )


@app.on_message(filters.command("botunban"))
async def botunban_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    target_id, safe_name = await resolve_target_user(message, arg_index=1)
    if not target_id:
        return await send_msg(message.chat.id, "<b>Usage:</b> Reply to a user or use <code>/botunban [username/user_id]</code>", reply_to=message.id)

    await get_or_create_user(target_id)
    await users_db.update_one({"user_id": target_id}, {"$set": {"bot_banned": False}})
    bot_banned_cache.discard(target_id)
    await send_msg(
        message.chat.id,
        f"{pe('✅')} <b>User Unbanned from Reward Restriction!</b>\n\n{pe('👤')} <b>User:</b> <a href='tg://user?id={target_id}'>{safe_name}</a> (<code>{target_id}</code>)\nRewards, draws, rain, and giveaways are now enabled again for this user.",
        reply_to=message.id
    )


@app.on_message(filters.command("unmuteall"))
async def unmuteall_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return

    target_chat = message.chat.id if message.chat.type != enums.ChatType.PRIVATE else TRACK_GROUP_ID
    if len(message.command) > 1 and message.command[1].lstrip("-").isdigit():
        target_chat = int(message.command[1])

    status_msg = await send_msg(
        message.chat.id,
        f"{pe('⏳')} <b>Unmuting tracked/known members in chat <code>{target_chat}</code>...</b>",
        reply_to=message.id
    )

    candidate_uids: set[int] = set()
    try:
        async for m in _iter_chat_members_safe(client, target_chat):
            if m.user and not m.user.is_bot:
                candidate_uids.add(m.user.id)
    except Exception:
        pass

    try:
        act_uids = await activity_db.distinct("user_id", {"group_id": target_chat})
        for u in act_uids:
            if u:
                candidate_uids.add(int(u))
    except Exception:
        pass

    try:
        known_docs = await users_db.find({"ever_joined_group": True}, {"user_id": 1}).to_list(length=None)
        for d in known_docs:
            if d.get("user_id"):
                candidate_uids.add(int(d["user_id"]))
    except Exception:
        pass

    unmuted_count = 0
    for uid in candidate_uids:
        try:
            await unmute_user_in_group(client, target_chat, uid)
            unmuted_count += 1
            await asyncio.sleep(0.06)
        except Exception:
            pass

    done_txt = (
        f"{pe('✅')} <b>Unmute All Completed!</b>\n\n"
        f"{pe('📍')} <b>Chat ID:</b> <code>{target_chat}</code>\n"
        f"{pe('👥')} <b>Processed Members:</b> {unmuted_count}"
    )
    if status_msg and "message_id" in status_msg:
        await edit_msg(message.chat.id, status_msg["message_id"], done_txt)
    else:
        await send_msg(message.chat.id, done_txt, reply_to=message.id)


# ================= MESSAGES & COMMANDS HANDLERS =================
@app.on_message(filters.command("lang") & filters.private)
async def lang_cmd(client: Client, message: Message):
    if not await enforce_auto_verify(client, message):
        return
    if await check_double_msg((message.chat.id, message.id)):
        return
    if not await pass_fsub(client, message):
        return
    btns = kb(
        [("English", "lang_en", "primary", "🇬🇧"), ("Русский", "lang_ru", "danger", "🇷🇺")],
        [("Hindi", "lang_hi", "success", "🇮🇳")]
    )
    await send_msg(message.chat.id, "Select your language / Выберите язык / Choose language:", markup=btns, reply_to=message.id, owner_id=message.from_user.id)


@app.on_message(filters.command(["anonymous", "announumus"]) & filters.private)
async def anonymous_cmd(client: Client, message: Message):
    if not await enforce_auto_verify(client, message):
        return
    if await check_double_msg((message.chat.id, message.id)):
        return
    if not await pass_fsub(client, message):
        return

    uid = message.from_user.id
    user = await get_or_create_user(uid)
    current_status = user.get("anonymous", False)
    new_status = not current_status

    await users_db.update_one({"user_id": uid}, {"$set": {"anonymous": new_status}})

    if new_status:
        await send_msg(message.chat.id, f"{pe('✅')} <b>Anonymous Mode ON.</b>\nYour name will now be shown as 'Anonymous' in win logs.", reply_to=message.id)
    else:
        await send_msg(message.chat.id, f"{pe('❌')} <b>Anonymous Mode OFF.</b>\nYour real name will now be shown in win logs.", reply_to=message.id)


@app.on_message(filters.command(["profile", "stats"]))
async def profile_cmd(client: Client, message: Message):
    if not await enforce_auto_verify(client, message):
        return
    is_private = (message.chat.type == enums.ChatType.PRIVATE)
    if not is_private and not await is_group_authorized(message.chat.id):
        return

    uid = message.from_user.id
    target = message.from_user
    if message.reply_to_message and message.reply_to_message.from_user:
        target = message.reply_to_message.from_user
        uid = target.id
    u = await get_or_create_user(uid, target)
    pipeline = [{"$match": {"user_id": uid}}, {"$group": {"_id": None, "total": {"$sum": "$message_count"}}}]
    activity = await activity_db.aggregate(pipeline).to_list(1)
    total_msgs = activity[0]["total"] if activity else 0
    bal = float(u.get("balance", 0.0))
    coin_bal = float(u.get("coin_balance", 0.0))
    pts = int(u.get("points", 0) or 0)
    coin_wagered = float(u.get("coin_wagered", 0.0))
    coin_won = float(u.get("coin_won", 0.0))
    withdrawn = float(u.get("total_withdrawn", 0.0))
    today_str = str(datetime.date.today())
    daily_wagered = float(u.get("daily_coin_wagered", 0.0)) if u.get("last_wager_date") == today_str else 0.0
    text = (
        f"{pe('👤')} <b>Profile: {mention(uid, target.first_name)}</b>\n\n"
        f"{pe('🪙')} <b>Coin Balance:</b> {usd(coin_bal)}\n"
        f"{pe('💰')} <b>Real Balance (Withdrawals):</b> {usd(bal)}\n"
        f"{pe('⭐')} <b>Points:</b> {pts:,}\n\n"
        f"{pe('📈')} <b>Coins Turnover (Today):</b> {usd(daily_wagered)}\n"
        f"{pe('📈')} <b>Coins Turnover (Total):</b> {usd(coin_wagered)}\n"
        f"{pe('🏆')} <b>Total Coins Won:</b> {usd(coin_won)}\n"
        f"{pe('📤')} <b>Total Real Cash Withdrawn:</b> {usd(withdrawn)}\n"
        f"{pe('💬')} <b>Group Messages:</b> {total_msgs}\n"
    )
    await send_msg(message.chat.id, text, reply_to=message.id)


@app.on_message(filters.command(["bonus"]))
async def bonus_cmd(client: Client, message: Message):
    if not await enforce_auto_verify(client, message):
        return
    is_private = (message.chat.type == enums.ChatType.PRIVATE)
    if not is_private and not await is_group_authorized(message.chat.id):
        return
    if await check_double_msg((message.chat.id, message.id)):
        return
    lang = await get_lang(message.from_user.id)
    text = TR.get(lang, TR["en"]).get("bonus_text", TR["en"]["bonus_text"])
    markup_btns = [[btn("Claim Bonus", "claim_bonus", style="success", icon="🎁")]]
    if is_private:
        markup_btns.append([btn(TR[lang]["btn_back"], "menu_main", style="danger", icon="🔙")])
    await send_msg(message.chat.id, text, markup={"inline_keyboard": markup_btns}, reply_to=message.id, owner_id=message.from_user.id)


@app.on_message(filters.command("tip"))
async def tip_cmd(client: Client, message: Message):
    if not await enforce_auto_verify(client, message):
        return
    is_private = (message.chat.type == enums.ChatType.PRIVATE)
    if not is_private and not await is_group_authorized(message.chat.id):
        return
    if await check_double_msg((message.chat.id, message.id)):
        return

    sender_id = message.from_user.id
    if len(message.command) < 2:
        return await send_msg(message.chat.id, "<b>Usage:</b> <code>/tip 100</code> (reply) or <code>/tip 100 @username</code>", reply_to=message.id)

    try:
        amt = round(float(message.command[1]), 2)
    except ValueError:
        return await send_msg(message.chat.id, f"{pe('❌')} <b>Invalid coin amount.</b>", reply_to=message.id)

    if amt <= 0:
        return await send_msg(message.chat.id, f"{pe('⚠️')} <b>Tip amount must be greater than 0.</b>", reply_to=message.id)

    target_id, safe_target_name = await resolve_target_user(message, arg_index=2)
    if not target_id:
        return await send_msg(message.chat.id, f"{pe('⚠️')} <b>Reply to a user or provide a username/user ID.</b>", reply_to=message.id)

    if target_id == sender_id:
        return await send_msg(message.chat.id, f"{pe('⚠️')} <b>You cannot tip yourself.</b>", reply_to=message.id)

    sender_doc = await get_or_create_user(sender_id, message.from_user)
    if float(sender_doc.get("coin_balance", 0.0)) < amt:
        return await send_msg(message.chat.id, f"{pe('❌')} <b>Insufficient coin balance!</b>\nYou have {usd(float(sender_doc.get('coin_balance', 0.0)))} coins.", reply_to=message.id)

    await get_or_create_user(target_id)
    await users_db.update_one({"user_id": sender_id}, {"$inc": {"coin_balance": -amt}})
    if not await is_bot_banned(target_id):
        await users_db.update_one({"user_id": target_id}, {"$inc": {"coin_balance": amt}})

    sender_name = html.escape(message.from_user.first_name or "User")
    text = (
        f"{pe('🪙')} <b>Coin Tip Sent!</b>\n\n"
        f"{pe('📤')} <b>From:</b> <a href='tg://user?id={sender_id}'>{sender_name}</a>\n"
        f"{pe('📥')} <b>To:</b> <a href='tg://user?id={target_id}'>{safe_target_name}</a>\n"
        f"{pe('💰')} <b>Amount:</b> {usd(amt)} Coins"
    )
    await send_msg(message.chat.id, text, reply_to=message.id)


@app.on_message(filters.command("addreffer"))
async def addreffer_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    if len(message.command) < 2:
        return await send_msg(message.chat.id, "<b>Usage:</b> <code>/addreffer [amount] [@username/user_id]</code> (or reply to user)", reply_to=message.id)
    try:
        add_amt = int(message.command[1])
    except ValueError:
        return await send_msg(message.chat.id, f"{pe('❌')} <b>Invalid referral amount!</b>", reply_to=message.id)
    if add_amt <= 0:
        return await send_msg(message.chat.id, f"{pe('⚠️')} <b>Amount must be greater than 0.</b>", reply_to=message.id)

    target_id, safe_name = await resolve_target_user(message, arg_index=2)
    if not target_id:
        return await send_msg(message.chat.id, f"{pe('⚠️')} <b>Reply to a user or provide a username/user ID.</b>", reply_to=message.id)

    await get_or_create_user(target_id)
    await users_db.update_one({"user_id": target_id}, {"$inc": {"weekly_referrals": add_amt}})
    u_after = await get_or_create_user(target_id)
    total_ref = u_after.get("weekly_referrals", 0)
    await send_msg(
        message.chat.id,
        f"{pe('✅')} <b>Added {add_amt} Referrals to Referral Race!</b>\n\n{pe('👤')} <b>User:</b> <a href='tg://user?id={target_id}'>{safe_name}</a> (<code>{target_id}</code>)\n{pe('🏆')} <b>Current Weekly Referrals:</b> {total_ref}",
        reply_to=message.id
    )


@app.on_message(filters.command("access"))
async def access_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    try:
        target_chat = int(message.command[1]) if len(message.command) > 1 else message.chat.id
        await auth_groups_db.update_one({"chat_id": target_chat}, {"$set": {"authorized": True}}, upsert=True)
        auth_groups_cache.add(target_chat)
        await send_msg(message.chat.id, f"{pe('✅')} Group <code>{target_chat}</code> authorized successfully! Activity tracking and games will now work here.", reply_to=message.id)
    except Exception:
        await send_msg(message.chat.id, "Usage: /access [group_id] or use in group.")


@app.on_message(filters.command("revoke"))
async def revoke_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    try:
        target_chat = int(message.command[1]) if len(message.command) > 1 else message.chat.id
        await auth_groups_db.update_one({"chat_id": target_chat}, {"$set": {"authorized": False}}, upsert=True)
        auth_groups_cache.discard(target_chat)
        await send_msg(message.chat.id, f"{pe('❌')} Access revoked for group <code>{target_chat}</code>.", reply_to=message.id)
    except Exception:
        await send_msg(message.chat.id, "Usage: /revoke [group_id] or use in group.")


@app.on_message(filters.command("start") & filters.private)
async def start_cmd(client: Client, message: Message):
    if not message.from_user:
        return
    if await check_double_msg((message.chat.id, message.id)):
        return

    uid = message.from_user.id
    await get_or_create_user(uid, message.from_user)

    start_arg = message.command[1].strip() if len(message.command) > 1 else ""
    if start_arg == "verify":
        if await is_ip_verified(uid):
            pass
        else:
            await send_auto_verify_prompt(message.chat.id, uid, reply_to=message.id, force=True)
            return

    if not await is_bot_banned(uid) and not await is_ip_verified(uid):
        await send_auto_verify_prompt(message.chat.id, uid, reply_to=message.id, force=True)
        return

    if start_arg:
        if start_arg.startswith("gwjoin_") or start_arg.startswith("gwaff_"):
            gw_id, aff_name = parse_gw_join_payload(start_arg)
            if not await pass_fsub(client, message):
                return
            ok, msg_txt = await record_giveaway_entry(client, uid, message.from_user, gw_id, aff_name=aff_name)
            if msg_txt:
                icon = pe("✅") if ok else pe("ℹ️")
                await send_msg(message.chat.id, f"{icon} <b>{html.escape(msg_txt)}</b>", reply_to=message.id)
            return

    pending_req = pending_join_requests.get(uid)
    if pending_req:
        safe_u_name = html.escape(f"{message.from_user.first_name or ''} {message.from_user.last_name or ''}".strip() or "User")
        confirm_text = (
            f"{pe('🛡')} <b>Welcome @{html.escape(message.from_user.username) if message.from_user.username else safe_u_name} to @redcube!</b>\n\n"
            f"Please follow the group rules and click <b>Verify</b> below to confirm your entry."
        )
        confirm_kb = kb([("Verify", f"req_confirm_{uid}", "success", "✅")])
        await send_msg(message.chat.id, confirm_text, markup=confirm_kb, reply_to=message.id, owner_id=uid)
        return

    if not await pass_fsub(client, message):
        return
    if uid in user_states:
        del user_states[uid]
    user = await get_or_create_user(uid, message.from_user)
    lang = await get_lang(uid)
    if not user.get("bio_link"):
        try:
            invite = await asyncio.wait_for(
                app.create_chat_invite_link(TRACK_GROUP_ID, name=f"Affiliate_{uid}", creates_join_request=True),
                timeout=5
            )
            await users_db.update_one({"user_id": uid}, {"$set": {"bio_link": invite.invite_link}})
            user["bio_link"] = invite.invite_link
        except Exception:
            pass
    welcome_head = TR[lang]["welcome_head"].format(name=html.escape(user["name"]))
    await send_msg(message.chat.id, welcome_head, reply_to=message.id)
    await asyncio.sleep(0.15)
    welcome_body = TR[lang]["welcome"].format(tag=REQUIRED_USERNAME_TAG, link=user.get("bio_link") or "No Link Generated")
    await send_msg(message.chat.id, welcome_body, markup=get_main_menu(lang), disable_web_page_preview=True, owner_id=uid)
    if await is_admin(uid):
        await send_msg(message.chat.id, f"{pe('🛡')} <b>Admin Access Recognized!</b> Send /adminhelp to see your commands.")


@app.on_message(filters.command("help") & filters.private)
async def help_cmd(client: Client, message: Message):
    if not await enforce_auto_verify(client, message):
        return
    if await check_double_msg((message.chat.id, message.id)):
        return
    if not await pass_fsub(client, message):
        return
    lang = await get_lang(message.from_user.id)
    await send_msg(message.chat.id, TR[lang]["help"], reply_to=message.id)


@app.on_message(filters.command("verify") & filters.private)
async def verify_cmd(client: Client, message: Message):
    if not message.from_user:
        return
    if await check_double_msg((message.chat.id, message.id)):
        return
    user_id = message.from_user.id
    lang = await get_lang(user_id)

    if await is_ip_verified(user_id):
        await mark_user_permanently_verified(user_id)
        await send_msg(message.chat.id, TR[lang]["verify_ok"], reply_to=message.id)
        return

    if not await is_bot_banned(user_id):
        await send_auto_verify_prompt(message.chat.id, user_id, reply_to=message.id, force=True)
        return
    if not await pass_fsub(client, message):
        return

    user_data = await get_or_create_user(user_id, message.from_user)
    try:
        chat_info = await asyncio.wait_for(app.get_chat(user_id), timeout=5)
    except Exception:
        chat_info = None
    full_name = f"{message.from_user.first_name or ''} {message.from_user.last_name or ''}".lower()
    name_ok = REQUIRED_USERNAME_TAG.lower() in full_name
    bio_link = (user_data.get("bio_link") or "").strip()
    bio_ok = bool(bio_link and chat_info and bio_link in (chat_info.bio or ""))

    if name_ok and bio_ok:
        await mark_user_permanently_verified(user_id)
        await send_msg(message.chat.id, TR[lang]["verify_ok"], reply_to=message.id)
    else:
        await send_msg(message.chat.id, TR[lang]["verify_fail"].format(tag=REQUIRED_USERNAME_TAG), reply_to=message.id)


@app.on_message(filters.command("affiliate") & filters.private)
async def affiliate_cmd(client: Client, message: Message):
    if not await enforce_auto_verify(client, message):
        return
    if await check_double_msg((message.chat.id, message.id)):
        return
    if not await pass_fsub(client, message):
        return
    user = await get_or_create_user(message.from_user.id, message.from_user)
    lang = await get_lang(message.from_user.id)
    conf = await get_config()

    if not conf.get("affiliate_enabled", True):
        return await send_msg(message.chat.id, TR[lang]["affiliate_disabled"], reply_to=message.id)

    invite_link = user.get("affiliate_link")
    if not invite_link:
        try:
            invite = await asyncio.wait_for(
                app.create_chat_invite_link(TRACK_GROUP_ID, name=f"Affiliate_{message.from_user.id}", creates_join_request=True),
                timeout=5
            )
            invite_link = invite.invite_link
            await users_db.update_one({"user_id": message.from_user.id}, {"$set": {"affiliate_link": invite_link}})
        except Exception:
            return await send_msg(message.chat.id, f"{pe('❌')} Error creating link. Ensure bot is admin in the tracking group.", reply_to=message.id)

    markup = kb(
        [("Affiliate Status", "menu_aff_stats", "primary", "📊")],
        [(TR[lang]["btn_back"], "menu_main", "danger", "🔙")]
    )
    await send_msg(message.chat.id, TR[lang]["affiliate_link"].format(link=invite_link), markup=markup, reply_to=message.id, owner_id=message.from_user.id)


@app.on_message(filters.command("draw") & filters.private)
async def show_draw_cmd(client: Client, message: Message):
    if not await enforce_auto_verify(client, message):
        return
    if await check_double_msg((message.chat.id, message.id)):
        return
    if not await pass_fsub(client, message):
        return
    lang = await get_lang(message.from_user.id)
    conf = await get_config()
    if not conf.get("draw_enabled", True):
        return await send_msg(message.chat.id, f"{pe('⚠️')} <b>Draw now disabled, soon coming.</b>", reply_to=message.id)

    draw_data = await config_db.find_one({"_id": "latest_draw"})
    if not draw_data or not draw_data.get("winners"):
        return await send_msg(message.chat.id, TR[lang]["draw_none"], reply_to=message.id)
    winners_text = ""
    for i, wid in enumerate(draw_data["winners"], 1):
        u_doc = await users_db.find_one({"user_id": wid})
        name = await fetch_real_name(wid, u_doc.get("name") if u_doc else None)
        winners_text += f"{i}. {html.escape(name)}\n"
    text = TR[lang]["draw_res"].format(
        time=draw_data["time"], total=draw_data["total"],
        amt=draw_data.get("amount", 2.0), winners=winners_text or "None\n"
    )
    await send_msg(message.chat.id, text, disable_web_page_preview=True, reply_to=message.id)


async def generate_scoped_leaderboard(scope: str = "all", metric: str = "message"):
    scope = (scope or "all").lower()
    metric = (metric or "message").lower()
    if scope not in ("daily", "weekly", "monthly", "all"):
        scope = "all"
    if metric not in ("message", "coins"):
        metric = "message"

    now = time.time()
    cache_key = f"ldb_{scope}_{metric}"
    if cache_key in ldb_cache and (now - ldb_cache[cache_key]["time"] < 45):
        return ldb_cache[cache_key]["text"]

    today_dt = datetime.date.today()
    today_str = str(today_dt)
    week_cutoff_str = str(today_dt - datetime.timedelta(days=7))
    month_cutoff_str = str(today_dt - datetime.timedelta(days=30))

    scope_labels = {
        "daily": "DAILY",
        "weekly": "WEEKLY (7 DAYS)",
        "monthly": "MONTHLY (30 DAYS)",
        "all": "ALL-TIME",
    }

    if metric == "message":
        match_stage = {}
        if scope == "daily":
            match_stage = {"$match": {"date": today_str}}
        elif scope == "weekly":
            match_stage = {"$match": {"date": {"$gte": week_cutoff_str}}}
        elif scope == "monthly":
            match_stage = {"$match": {"date": {"$gte": month_cutoff_str}}}

        pipeline = []
        if match_stage:
            pipeline.append(match_stage)
        pipeline.extend([
            {"$group": {"_id": "$user_id", "total": {"$sum": "$message_count"}}},
            {"$match": {"total": {"$gt": 0}}},
            {"$sort": {"total": -1}},
            {"$limit": 10},
            {"$lookup": {
                "from": "users",
                "localField": "_id",
                "foreignField": "user_id",
                "as": "user_info"
            }}
        ])
        results = await activity_db.aggregate(pipeline).to_list(length=10)
        title = f"{scope_labels[scope]} MESSAGES RANKING"
        symbol = "msgs"
    else:
        if scope == "daily":
            cursor = users_db.find(
                {"last_wager_date": today_str, "daily_coin_wagered": {"$gt": 0}},
                {"user_id": 1, "name": 1, "daily_coin_wagered": 1}
            ).sort("daily_coin_wagered", -1).limit(10)
        elif scope == "weekly":
            cursor = users_db.find(
                {"weekly_coin_wagered": {"$gt": 0}},
                {"user_id": 1, "name": 1, "weekly_coin_wagered": 1}
            ).sort("weekly_coin_wagered", -1).limit(10)
        elif scope == "monthly":
            sample_m = await users_db.find_one({"monthly_coin_wagered": {"$gt": 0}})
            if sample_m:
                cursor = users_db.find(
                    {"monthly_coin_wagered": {"$gt": 0}},
                    {"user_id": 1, "name": 1, "monthly_coin_wagered": 1}
                ).sort("monthly_coin_wagered", -1).limit(10)
            else:
                cursor = users_db.find(
                    {"coin_wagered": {"$gt": 0}},
                    {"user_id": 1, "name": 1, "coin_wagered": 1}
                ).sort("coin_wagered", -1).limit(10)
        else:
            cursor = users_db.find(
                {"coin_wagered": {"$gt": 0}},
                {"user_id": 1, "name": 1, "coin_wagered": 1}
            ).sort("coin_wagered", -1).limit(10)

        raw_docs = await cursor.to_list(length=10)
        results = []
        for d in raw_docs:
            if scope == "daily":
                val = d.get("daily_coin_wagered", 0)
            elif scope == "weekly":
                val = d.get("weekly_coin_wagered", 0)
            elif scope == "monthly":
                val = d.get("monthly_coin_wagered", d.get("coin_wagered", 0))
            else:
                val = d.get("coin_wagered", 0)
            results.append({"_id": d["user_id"], "name": d.get("name"), "total": round(float(val or 0))})

        title = f"{scope_labels[scope]} COINS WAGERED RANKING"
        symbol = "coins"

    text = f"{pe('🏆')} <b>{title}</b>\n\n"
    if not results:
        text += f"<i>No {scope_labels[scope].lower()} activity recorded yet.</i>"
    else:
        for i, res in enumerate(results, start=1):
            if metric == "message":
                user_info = res.get("user_info", [])
                db_name = user_info[0].get("name") if user_info else None
                uid = res["_id"]
                score = int(res["total"])
            else:
                db_name = res.get("name")
                uid = res["_id"]
                score = int(res["total"])
            name = await fetch_real_name(uid, db_name)
            safe_name = html.escape(name)
            text += f"<b>{i}.</b> {safe_name} - {score:,} {symbol}\n"

    ldb_cache[cache_key] = {"text": text, "time": now}
    return text


def build_leaderboard_kb(tr: dict, scope: str, metric: str, is_private: bool):
    coin_cb = f"ldb_view:{scope}:coins"
    msg_cb = f"ldb_view:{scope}:message"
    row1 = [
        (tr["btn_coins"], coin_cb, "primary" if metric != "coins" else "success", "🪙"),
        (tr["btn_messages"], msg_cb, "success" if metric == "message" else "primary", "💬")
    ]
    if is_private:
        return kb(row1, [(tr["btn_back"], "menu_main", "danger", "🔙")])
    return kb(row1)


@app.on_message(filters.command(["daily", "weekly", "monthly", "leaderboard"]))
async def leaderboard_cmd(client: Client, message: Message):
    if not await enforce_auto_verify(client, message):
        return
    if await check_double_msg((message.chat.id, message.id)):
        return
    is_private = (message.chat.type == enums.ChatType.PRIVATE)
    if not is_private:
        if not await is_group_authorized(message.chat.id):
            return
    else:
        if not await pass_fsub(client, message):
            return

    cmd_name = (message.command[0] or "leaderboard").lower()
    scope_map = {
        "daily": "daily",
        "weekly": "weekly",
        "monthly": "monthly",
        "leaderboard": "all",
    }
    scope = scope_map.get(cmd_name, "all")
    metric = "coins" if (len(message.command) > 1 and message.command[1].lower() in ["coins", "coin"]) else "message"

    lang = await get_lang(message.from_user.id)
    tr = TR.get(lang, TR["en"])
    text = await generate_scoped_leaderboard(scope=scope, metric=metric)
    btns = build_leaderboard_kb(tr, scope=scope, metric=metric, is_private=is_private)
    await send_msg(message.chat.id, text, markup=btns, disable_web_page_preview=True, reply_to=message.id, owner_id=message.from_user.id)


@app.on_message(filters.command(["rank", "myrank"]))
async def rank_cmd(client: Client, message: Message):
    if not await enforce_auto_verify(client, message):
        return
    is_private = (message.chat.type == enums.ChatType.PRIVATE)
    if not is_private and not await is_group_authorized(message.chat.id):
        return

    uid = message.from_user.id
    target = message.from_user
    if message.reply_to_message and message.reply_to_message.from_user:
        target = message.reply_to_message.from_user
        uid = target.id
    today = str(datetime.date.today())
    user_activity = await activity_db.aggregate([
        {"$match": {"user_id": uid, "date": today}},
        {"$group": {"_id": None, "total": {"$sum": "$message_count"}}}
    ]).to_list(1)
    daily_msgs = user_activity[0]["total"] if user_activity else 0
    pipeline = [
        {"$match": {"date": today}},
        {"$group": {"_id": "$user_id", "total": {"$sum": "$message_count"}}},
        {"$sort": {"total": -1}}
    ]
    all_users_activity = await activity_db.aggregate(pipeline).to_list(length=None)
    rank = "N/A"
    for index, user_data in enumerate(all_users_activity):
        if user_data["_id"] == uid:
            rank = f"#{index + 1}"
            break
    text = f"{pe('🏆')} <b>Daily Rank for {mention(uid, target.first_name)}</b>\n\n" \
           f"{pe('💬')} <b>Messages Today:</b> {daily_msgs}\n" \
           f"{pe('📈')} <b>Current Rank:</b> {rank}"
    await send_msg(message.chat.id, text, reply_to=message.id)


@app.on_message(filters.command(["balance", "bal"]))
async def balance_cmd(client: Client, message: Message):
    if not await enforce_auto_verify(client, message):
        return
    if await check_double_msg((message.chat.id, message.id)):
        return
    is_private = (message.chat.type == enums.ChatType.PRIVATE)
    if not is_private:
        if not await is_group_authorized(message.chat.id):
            return
    else:
        if not await pass_fsub(client, message):
            return
    user = await get_or_create_user(message.from_user.id, message.from_user)
    text = (
        f"{pe('💰')} <b>Balances for {mention(message.from_user.id, message.from_user.first_name)}</b>\n\n"
        f"{pe('🪙')} <b>Coin Balance:</b> {float(user.get('coin_balance', 0.0)):,.2f}\n"
        f"{pe('💸')} <b>Real Balance:</b> {float(user.get('balance', 0.0)):,.2f} (Withdraw Only)\n"
        f"{pe('⭐')} <b>Points:</b> {int(user.get('points', 0) or 0):,}"
    )
    await send_msg(message.chat.id, text, reply_to=message.id)


@app.on_message(filters.command("support") & filters.private)
async def support_cmd(client: Client, message: Message):
    if not await enforce_auto_verify(client, message):
        return
    if await check_double_msg((message.chat.id, message.id)):
        return
    if not await pass_fsub(client, message):
        return
    user_id = message.from_user.id
    lang = await get_lang(user_id)
    if user_id in active_tickets or user_id in pending_tickets:
        return await send_msg(message.chat.id, TR[lang]["sup_pending"], reply_to=message.id)
    user_states[user_id] = {"state": "wait_for_support"}
    await send_msg(message.chat.id, TR[lang]["sup_ask"], reply_to=message.id)


@app.on_message(filters.command("withdraw") & filters.private)
async def withdraw_cmd(client: Client, message: Message):
    if not await enforce_auto_verify(client, message):
        return
    if await check_double_msg((message.chat.id, message.id)):
        return
    if not await pass_fsub(client, message):
        return
    user_id = message.from_user.id
    lang = await get_lang(user_id)
    conf = await get_config()
    if not conf.get("withdrawal_enabled", True):
        return await send_msg(message.chat.id, f"{pe('⚠️')} Withdrawals are disabled.", reply_to=message.id)
    user = await get_or_create_user(user_id, message.from_user)
    min_wd = float(conf.get("min_withdrawal", 20.0))
    bal = float(user.get("balance", 0.0))
    if bal < min_wd:
        return await send_msg(message.chat.id, f"{pe('❌')} Your real balance is {usd(bal)}. Minimum withdrawal is {usd(min_wd)}.\n\n<i>Note: Coin balance cannot be withdrawn.</i>", reply_to=message.id)
    user_states[user_id] = {"state": "wait_for_method", "amount": bal}
    markup = kb(
        [("Redcube Wallet", "wd_method_redcube", "success", "🏦")],
        [(TR[lang]["btn_back"], "menu_main", "danger", "🔙")]
    )
    await send_msg(message.chat.id, f"{pe('💰')} <b>Withdrawable Balance:</b> {usd(bal)}\n\nPlease select the withdrawal method:", markup=markup, reply_to=message.id, owner_id=user_id)


@app.on_message(filters.command("close") & filters.private)
async def close_cmd(client: Client, message: Message):
    if not await enforce_auto_verify(client, message):
        return
    if not await pass_fsub(client, message):
        return
    user_id = message.from_user.id
    if user_id not in active_tickets:
        return await send_msg(message.chat.id, "No active ticket.", reply_to=message.id)
    target_id = active_tickets[user_id]
    del active_tickets[user_id]
    if target_id in active_tickets:
        del active_tickets[target_id]
    await send_msg(message.chat.id, f"{pe('✅')} Ticket closed.", reply_to=message.id)
    try:
        t_lang = await get_lang(target_id)
        await send_msg(target_id, TR[t_lang]["tkt_closed"])
    except Exception:
        pass


@app.on_message(filters.command("race"))
async def race_cmd(client: Client, message: Message):
    if not await enforce_auto_verify(client, message):
        return
    uid = message.from_user.id
    chat_id = message.chat.id
    is_admin_check = await is_admin(uid)
    args = message.command[1:] if len(message.command) > 1 else []

    conf = await get_config()
    race_on = conf.get("race_enabled", False)

    if args and args[0].lower() in ["on", "off"]:
        if not is_admin_check:
            return await send_msg(chat_id, f"{pe('⚠️')} You do not have permission to toggle the race.", reply_to=message.id)
        new_state = args[0].lower() == "on"
        update_data = {"race_enabled": new_state}
        if new_state:
            update_data["race_start_time"] = time.time()
            await users_db.update_many({}, {"$set": {"weekly_coin_wagered": 0.0}})
        else:
            update_data["race_start_time"] = None
        await config_db.update_one({"_id": "settings"}, {"$set": update_data}, upsert=True)
        CONFIG_CACHE["time"] = 0
        return await send_msg(chat_id, f"{pe('✅')} Weekly Coin Race has been turned <b>{'ON (7-Day Timer Started)' if new_state else 'OFF'}</b>.", reply_to=message.id)

    if not race_on:
        return await send_msg(chat_id, f"{pe('⚠️')} Weekly Coin Race is currently <b>OFF</b>. Admins can enable it using <code>/race on</code>.", reply_to=message.id)

    pipeline = [
        {"$match": {"weekly_coin_wagered": {"$gt": 0}}},
        {"$sort": {"weekly_coin_wagered": -1}},
        {"$limit": 5}
    ]
    results = await users_db.aggregate(pipeline).to_list(length=5)
    start_time = conf.get("race_start_time", time.time())
    rem_seconds = max(0, (7 * 24 * 3600) - (time.time() - start_time))
    days, rem_sec = divmod(int(rem_seconds), 86400)
    hours, rem_sec = divmod(rem_sec, 3600)
    minutes, _ = divmod(rem_sec, 60)
    time_left_str = f"{days}d {hours}h {minutes}m"
    text = f"{pe('🏆')} <b>WEEKLY COIN RACE!</b>\n\n" \
           f"<i>The top 3 weekly coin Wagered will share a total prize pool of <b>$50</b>!</i>\n" \
           f"{pe('⏱')} <b>Time Remaining:</b> {time_left_str}\n\n" \
           f"{pe('📈')} <b>Top 5 Wageres This Week:</b>\n"
    if not results:
        text += "<i>No activity yet this week. Be the first!</i>"
    else:
        for i, res in enumerate(results, start=1):
            name = await fetch_real_name(res["user_id"], res.get("name"))
            score = round(res.get("weekly_coin_wagered", 0))
            text += f"<b>{i}.</b> {html.escape(name)} - {score:,} Coins\n"
    await send_msg(chat_id, text, disable_web_page_preview=True, reply_to=message.id)


@app.on_message(filters.command("refferal"))
async def refferal_cmd(client: Client, message: Message):
    if not await enforce_auto_verify(client, message):
        return
    uid = message.from_user.id
    chat_id = message.chat.id
    is_admin_check = await is_admin(uid)
    args = message.command[1:] if len(message.command) > 1 else []

    conf = await get_config()
    race_on = conf.get("refferal_race_enabled", False)

    if args and args[0].lower() in ["on", "off"]:
        if not is_admin_check:
            return await send_msg(chat_id, f"{pe('⚠️')} You do not have permission to toggle the referral race.", reply_to=message.id)
        new_state = args[0].lower() == "on"
        update_data = {"refferal_race_enabled": new_state}
        if new_state:
            update_data["refferal_race_start_time"] = time.time()
            await users_db.update_many({}, {"$set": {"weekly_referrals": 0}})
        else:
            update_data["refferal_race_start_time"] = None
        await config_db.update_one({"_id": "settings"}, {"$set": update_data}, upsert=True)
        CONFIG_CACHE["time"] = 0
        return await send_msg(chat_id, f"{pe('✅')} Weekly Referral Race has been turned <b>{'ON (7-Day Timer Started)' if new_state else 'OFF'}</b>.", reply_to=message.id)

    if not race_on:
        return await send_msg(chat_id, f"{pe('⚠️')} Weekly Referral Race is currently <b>OFF</b>. Admins can enable it using <code>/refferal on</code>.", reply_to=message.id)

    pipeline = [
        {"$match": {"weekly_referrals": {"$gt": 0}}},
        {"$sort": {"weekly_referrals": -1}},
        {"$limit": 7}
    ]
    results = await users_db.aggregate(pipeline).to_list(length=7)
    start_time = conf.get("refferal_race_start_time", time.time())
    rem_seconds = max(0, (7 * 24 * 3600) - (time.time() - start_time))
    days, rem_sec = divmod(int(rem_seconds), 86400)
    hours, rem_sec = divmod(rem_sec, 3600)
    minutes, _ = divmod(rem_sec, 60)
    time_left_str = f"{days}d {hours}h {minutes}m"
    text = f"{pe('🏆')} <b>WEEKLY REFERRAL RACE!</b>\n\n" \
           f"<i>The top 3 referrers will share a total prize pool of <b>$50</b>!</i>\n" \
           f"{pe('⏱')} <b>Time Remaining:</b> {time_left_str}\n\n" \
           f"{pe('📈')} <b>Top 7 Referrers This Week:</b>\n"
    if not results:
        text += "<i>No approved referrals yet this week. Be the first!</i>"
    else:
        for i, res in enumerate(results, start=1):
            name = await fetch_real_name(res["user_id"], res.get("name"))
            score = res.get("weekly_referrals", 0)
            text += f"<b>{i}.</b> {html.escape(name)} - {score} Referrals\n"
    await send_msg(chat_id, text, disable_web_page_preview=True, reply_to=message.id)


@app.on_message(filters.command("report"))
async def report_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    target_id, safe_name = None, "User"
    if message.reply_to_message and message.reply_to_message.from_user:
        target_id = message.reply_to_message.from_user.id
        safe_name = html.escape(message.reply_to_message.from_user.first_name or "User")
    elif len(message.command) > 1:
        try:
            user_info = await asyncio.wait_for(app.get_users(message.command[1]), timeout=3)
            target_id, safe_name = user_info.id, html.escape(user_info.first_name or "User")
        except Exception:
            try:
                target_id = int(message.command[1])
            except Exception:
                return await send_msg(message.chat.id, f"{pe('⚠️')} Invalid User ID or Username.", reply_to=message.id)
    else:
        return await send_msg(message.chat.id, f"{pe('⚠️')} Usage: Reply to user or use /report [username/id]", reply_to=message.id)
    if not target_id:
        return
    try:
        u_doc = await get_or_create_user(target_id)
        pipeline = [{"$match": {"user_id": target_id}}, {"$group": {"_id": None, "total": {"$sum": "$message_count"}}}]
        activity = await activity_db.aggregate(pipeline).to_list(1)
        total_msgs = activity[0]["total"] if activity else 0
        today_str = str(datetime.date.today())
        daily_wager = float(u_doc.get("daily_coin_wagered", 0.0)) if u_doc.get("last_wager_date") == today_str else 0.0
        weekly_wager = float(u_doc.get("weekly_coin_wagered", 0.0))
        banned_status = "Yes (No Rewards)" if u_doc.get("bot_banned") else "No"

        alt_docs = await find_linked_alt_accounts(target_id, u_doc)
        alt_section = f"\n\n{pe('👥')} <b>Linked Alt Accounts:</b>\n"
        if alt_docs:
            for idx, ad in enumerate(alt_docs, 1):
                a_uid = ad.get("user_id")
                a_name = html.escape(await fetch_real_name(a_uid, ad.get("name")))
                a_ip = html.escape(str(ad.get("last_ip") or "N/A"))
                alt_section += f"{idx}. <a href='tg://user?id={a_uid}'>{a_name}</a> (<code>{a_uid}</code>) — IP: <code>{a_ip}</code>\n"
        else:
            alt_section += "<i>None found</i>"

        text = (
            f"{pe('📊')} <b>Full Report for <a href='tg://user?id={target_id}'>{safe_name}</a> (<code>{target_id}</code>)</b>:\n\n"
            f"{pe('🚫')} <b>Reward Ban Status:</b> {banned_status}\n"
            f"{pe('🪙')} <b>Coin Balance:</b> {usd(u_doc.get('coin_balance', 0.0))}\n"
            f"{pe('💵')} <b>Real Balance:</b> {usd(u_doc.get('balance', 0.0))}\n"
            f"{pe('⭐')} <b>Points:</b> {int(u_doc.get('points', 0) or 0):,}\n"
            f"{pe('📈')} <b>Coins Wagered (Total):</b> {usd(u_doc.get('coin_wagered', 0.0))}\n"
            f"{pe('📈')} <b>Coins Wagered (Weekly):</b> {usd(weekly_wager)}\n"
            f"{pe('📈')} <b>Coins Wagered (Today):</b> {usd(daily_wager)}\n"
            f"{pe('🏆')} <b>Coins Won:</b> {usd(u_doc.get('coin_won', 0.0))}\n"
            f"{pe('📤')} <b>Real Withdrawn:</b> {usd(u_doc.get('total_withdrawn', 0.0))}\n"
            f"{pe('💬')} <b>Total Messages:</b> {total_msgs}"
            f"{alt_section}"
        )
        await send_msg(message.chat.id, text, reply_to=message.id)
    except Exception as e:
        await send_msg(message.chat.id, f"{pe('⚠️')} Error: {e}", reply_to=message.id)


@app.on_message(filters.command("reportbot"))
async def reportbot_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    total_users = await users_db.count_documents({})
    verified_users = await users_db.count_documents({"verified": True})
    ip_verified_users = await users_db.count_documents({"ip_verified": True})
    unverified_users = max(0, total_users - ip_verified_users)
    active_games_db = await games_db.count_documents({"status": "open"})
    active_mem_games = len(matches) + len(bj_sessions)
    active_games = max(active_games_db, active_mem_games)

    agg = await users_db.aggregate([
        {"$group": {
            "_id": None,
            "total_real_bal": {"$sum": "$balance"},
            "total_coin_bal": {"$sum": "$coin_balance"},
            "total_withdrawn": {"$sum": "$total_withdrawn"},
            "total_coin_wagered": {"$sum": "$coin_wagered"}
        }}
    ]).to_list(1)
    stats = agg[0] if agg else {}
    total_real_bal = float(stats.get("total_real_bal", 0.0))
    total_coin_bal = float(stats.get("total_coin_bal", 0.0))
    total_withdrawn = float(stats.get("total_withdrawn", 0.0))
    total_coin_wagered = float(stats.get("total_coin_wagered", 0.0))

    pending_wd_users = len(pending_withdrawals)
    pending_tkts = len(pending_tickets)
    active_tkts = len(active_tickets) // 2

    text = (
        f"{pe('📊')} <b>BOT FULL REPORT</b>\n\n"
        f"{pe('👥')} <b>Total Users:</b> {total_users:,}\n"
        f"{pe('🌐')} <b>IP Verified Users:</b> {ip_verified_users:,}\n"
        f"{pe('✅')} <b>Verified Users:</b> {verified_users:,}\n"
        f"{pe('❌')} <b>Unverified Users:</b> {unverified_users:,}\n"
        f"{pe('🎮')} <b>Active Games Playing Now:</b> {active_games}\n\n"
        f"{pe('💰')} <b>Total User Real Balance:</b> ${usd(total_real_bal)}\n"
        f"{pe('📤')} <b>Total Withdrawn:</b> ${usd(total_withdrawn)}\n"
        f"{pe('⏳')} <b>Pending Withdraw Requests:</b> {pending_wd_users}\n\n"
        f"{pe('🪙')} <b>Total Coin Balance:</b> {usd(total_coin_bal)}\n"
        f"{pe('📈')} <b>Total Coin Turnover:</b> {usd(total_coin_wagered)}\n"
        f"{pe('🎟')} <b>Pending / Active Tickets:</b> {pending_tkts} / {active_tkts}"
    )
    await send_msg(message.chat.id, text, reply_to=message.id)


@app.on_message(filters.command("coinsreport"))
async def coinsreport_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    top_users = await users_db.find(
        {"coin_balance": {"$gt": 0}},
        {"user_id": 1, "name": 1, "coin_balance": 1}
    ).sort("coin_balance", -1).limit(20).to_list(20)

    text = f"{pe('🪙')} <b>TOP 20 COIN BALANCES</b>\n\n"
    if not top_users:
        text += "<i>No users with coin balance found.</i>"
    else:
        for idx, u in enumerate(top_users, 1):
            uid = u["user_id"]
            name = html.escape(await fetch_real_name(uid, u.get("name")))
            c_bal = float(u.get("coin_balance", 0.0))
            text += f"<b>{idx}.</b> <a href='tg://user?id={uid}'>{name}</a> (<code>{uid}</code>) — <b>{usd(c_bal)}</b> Coins\n"
    await send_msg(message.chat.id, text, reply_to=message.id)


@app.on_message(filters.command("balancereport"))
async def balancereport_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    top_users = await users_db.find(
        {"balance": {"$gt": 0}},
        {"user_id": 1, "name": 1, "balance": 1}
    ).sort("balance", -1).limit(20).to_list(20)

    text = f"{pe('💰')} <b>TOP 20 REAL BALANCES</b>\n\n"
    if not top_users:
        text += "<i>No users with real balance found.</i>"
    else:
        for idx, u in enumerate(top_users, 1):
            uid = u["user_id"]
            name = html.escape(await fetch_real_name(uid, u.get("name")))
            r_bal = float(u.get("balance", 0.0))
            text += f"<b>{idx}.</b> <a href='tg://user?id={uid}'>{name}</a> (<code>{uid}</code>) — <b>${usd(r_bal)}</b>\n"
    await send_msg(message.chat.id, text, reply_to=message.id)


@app.on_message(filters.command(["givewayref", "giveawayref", "affiliategiveway"]))
async def givewayref_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    cmd_name = message.command[0].lower()
    if len(message.command) < 2:
        return await send_msg(message.chat.id, f"<b>Usage:</b> <code>/{cmd_name} [name]</code>", reply_to=message.id)

    raw_name = message.command[1].strip()
    aff_name = re.sub(r"[^a-zA-Z0-9_-]", "", raw_name)
    if not aff_name:
        return await send_msg(message.chat.id, f"{pe('❌')} <b>Invalid name!</b> Use letters, numbers, `_` or `-`.", reply_to=message.id)

    active_gw = await giveaways_db.find_one({"status": "active"}, sort=[("end_time", -1)])
    if not active_gw:
        return await send_msg(message.chat.id, "No active giveaways", reply_to=message.id)

    gw_id = active_gw["_id"]
    if not BOT_USERNAME:
        try:
            me = await client.get_me()
            if me and me.username:
                globals()["BOT_USERNAME"] = me.username
        except Exception:
            pass
    aff_link = get_giveaway_join_link(gw_id, aff_name=aff_name)

    await giveaways_db.update_one(
        {"_id": gw_id},
        {"$set": {f"affiliate_links.{aff_name}": {"name": aff_name, "link": aff_link, "created_at": time.time(), "created_by": message.from_user.id}}}
    )

    full_msg = build_giveaway_post_text(active_gw, aff_name=aff_name, custom_link=aff_link)
    post_kb = get_giveaway_post_kb(gw_id, aff_name=aff_name)
    banner_id = active_gw.get("banner_photo_id")
    if banner_id:
        await send_photo_msg(message.chat.id, banner_id, caption=full_msg, markup=post_kb, reply_to=message.id)
    else:
        await send_msg(message.chat.id, full_msg, markup=post_kb, reply_to=message.id)


@app.on_message(filters.command(["givewaycheck", "giveawaycheck", "affiliategivewaycheck"]))
async def givewaycheck_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    cmd_name = message.command[0].lower()
    if len(message.command) < 2:
        return await send_msg(message.chat.id, f"<b>Usage:</b> <code>/{cmd_name} [name]</code>", reply_to=message.id)

    raw_name = message.command[1].strip()
    aff_name = re.sub(r"[^a-zA-Z0-9_-]", "", raw_name)
    gw = await giveaways_db.find_one(
        {f"affiliate_links.{aff_name}": {"$exists": True}},
        sort=[("end_time", -1)]
    )
    if not gw:
        gw = await giveaways_db.find_one({"status": "active"}, sort=[("end_time", -1)])
    if not gw:
        return await send_msg(message.chat.id, "No active giveaways", reply_to=message.id)

    aff_users = gw.get("affiliates_by_name", {}).get(aff_name, [])
    text = (
        f"{pe('📊')} <b>Giveaway Referral Check</b>\n\n"
        f"{pe('🎉')} <b>Giveaway:</b> {html.escape(str(gw.get('title', gw['_id'])))}\n"
        f"{pe('🏷')} <b>Name:</b> <code>{html.escape(aff_name)}</code>\n"
        f"{pe('👥')} <b>Total Entries via Link:</b> <b>{len(aff_users)}</b>\n"
        f"{pe('📌')} <b>Status:</b> <b>{html.escape(str(gw.get('status', 'unknown')).upper())}</b>"
    )
    await send_msg(message.chat.id, text, reply_to=message.id)


@app.on_message(filters.command("resetamount"))
async def resetamount_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    if len(message.command) < 2:
        return await send_msg(message.chat.id, "<b>Usage:</b> <code>/resetamount [amount] [@username/user_id]</code> (or reply to user)", reply_to=message.id)
    try:
        new_amt = round(float(message.command[1].replace("$", "").strip()), 2)
    except ValueError:
        return await send_msg(message.chat.id, f"{pe('❌')} <b>Invalid amount!</b>", reply_to=message.id)
    if new_amt < 0:
        return await send_msg(message.chat.id, f"{pe('⚠️')} <b>Amount cannot be negative.</b>", reply_to=message.id)

    target_id, safe_name = await resolve_target_user(message, arg_index=2)
    if not target_id:
        return await send_msg(message.chat.id, f"{pe('⚠️')} <b>Reply to a user or provide a username/user ID.</b>", reply_to=message.id)

    await get_or_create_user(target_id)
    await users_db.update_one({"user_id": target_id}, {"$set": {"balance": new_amt}})
    await send_msg(
        message.chat.id,
        f"{pe('✅')} <b>Real Balance Reset!</b>\n\n{pe('👤')} <b>User:</b> <a href='tg://user?id={target_id}'>{safe_name}</a> (<code>{target_id}</code>)\n{pe('💵')} <b>New Real Balance:</b> ${usd(new_amt)}",
        reply_to=message.id
    )


@app.on_message(filters.command("giveaway") & filters.private)
async def giveaway_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    uid = message.from_user.id
    giveaway_wizard[uid] = {
        "step": None,
        "dm_chat_id": message.chat.id,
        "wizard_msg_id": None,
        "data": {
            "target_chat_id": TRACK_GROUP_ID,
            "host": "",
            "amount": "",
            "winners_count": 1,
            "title": "",
            "banner_photo_id": None,
            "force_channel": None,
            "force_group": True,
            "cond_name": False,
            "cond_bio": False,
            "cond_premium": False,
            "min_messages": 0,
            "captcha": True,
            "notes": "",
            "duration_str": ""
        }
    }
    text = f"{pe('🎉')} <b>GIVEAWAY MANAGER</b>\n\nChoose an option below:"
    markup = kb(
        [("Start New Giveaway", "gw_start_new", "success", "🎉")],
        [("Manage Giveaway", "gw_manage", "primary", "⚙️")]
    )
    sent = await send_msg(message.chat.id, text, markup=markup, reply_to=message.id, owner_id=uid)
    if sent and "message_id" in sent:
        giveaway_wizard[uid]["wizard_msg_id"] = sent["message_id"]


# ================= BLACKJACK COMMAND =================
@app.on_message(filters.command(["bj", "blackjack"]))
async def bj_cmd(client: Client, message: Message):
    if not await enforce_auto_verify(client, message):
        return
    is_private = (message.chat.type == enums.ChatType.PRIVATE)
    if not is_private and not await is_group_authorized(message.chat.id):
        return
    if is_private and not await pass_fsub(client, message):
        return
    if await check_double_msg((message.chat.id, message.id)):
        return

    uid = message.from_user.id
    chat_id = message.chat.id
    user = await get_or_create_user(uid, message.from_user)
    bal = float(user.get("coin_balance", 0.0))
    conf = await get_config()
    min_bet = float(conf.get("min_bet", 1.0))

    if len(message.command) < 2:
        return await send_msg(
            chat_id,
            f"🃏 <b>Usage:</b> <code>/bj 50</code> or <code>/bj all</code> (minimum <b>{usd(min_bet)}</b>)",
            reply_to=message.id
        )

    stake = parse_bet(message.command[1], bal)
    if stake == -1.0:
        return await send_msg(chat_id, f"{pe('❌')} <b>Invalid amount.</b>", reply_to=message.id)
    if stake < min_bet:
        return await send_msg(chat_id, f"{pe('⚠️')} <b>Minimum bet is {usd(min_bet)}</b>", reply_to=message.id)
    if stake > bal:
        return await send_msg(chat_id, f"{pe('⚠️')} <b>Insufficient coin balance.</b>\n{pe('💼')} Current: {usd(bal)} {pe('🪙')}", reply_to=message.id)

    async with bj_lock:
        if uid in bj_sessions or uid in busy or uid in user_match:
            return await send_msg(chat_id, f"{pe('⚠️')} <b>Finish your active game first!</b>", reply_to=message.id)
        await users_db.update_one({"user_id": uid}, {"$inc": {"coin_balance": -stake}})
        deck = [(r, s) for s in BJ_SUITS for r in BJ_RANKS]
        random.shuffle(deck)
        p_hand = [draw_bj_card(deck), draw_bj_card(deck)]
        d_hand = [draw_bj_card(deck), draw_bj_card(deck)]
        sess = {
            "bet": stake,
            "deck": deck,
            "player_hand": p_hand,
            "dealer_hand": d_hand,
            "doubled": False
        }
        bj_sessions[uid] = sess

    p_val, _ = bj_hand_value(p_hand)
    d_val, _ = bj_hand_value(d_hand)

    if p_val == 21 and d_val == 21:
        async with bj_lock:
            bj_sessions.pop(uid, None)
        sent = await send_msg(chat_id, build_bj_text(uid, sess, hide_dealer=True), owner_id=uid, reply_to=message.id)
        if sent and "message_id" in sent:
            await finish_bj_game(uid, chat_id, sent["message_id"], sess, "push", 1.0)
        return

    if p_val == 21:
        async with bj_lock:
            bj_sessions.pop(uid, None)
        sent = await send_msg(chat_id, build_bj_text(uid, sess, hide_dealer=True), owner_id=uid, reply_to=message.id)
        if sent and "message_id" in sent:
            await finish_bj_game(uid, chat_id, sent["message_id"], sess, "blackjack", 2.2)
        return

    txt = build_bj_text(uid, sess, hide_dealer=True)
    await send_msg(chat_id, txt, markup=get_bj_kb(uid, sess), owner_id=uid, reply_to=message.id)


# ================= CASINO GAMES COMMANDS =================
@app.on_message(filters.command(["dice", "bowl", "basket", "bask", "football", "dart", "dices", "slot", "slots", "casino"]))
async def games_cmd(client: Client, message: Message):
    if not await enforce_auto_verify(client, message):
        return
    uid = message.from_user.id
    chat_id = message.chat.id
    is_private = (message.chat.type == enums.ChatType.PRIVATE)
    if is_private:
        return await send_msg(chat_id, f"{pe('⚠️')} {mention(uid)}, <b>PvP Games can only be played in our official Group Chat!</b>\n\n<b>Join the group and start playing!</b>", reply_to=message.id)

    if not await is_admin(uid) and not await is_group_authorized(chat_id):
        return
    active_group_games = sum(1 for s in matches.values() if s.get("chat_id") == chat_id and s.get("status") in ["waiting", "playing"])
    if active_group_games >= 3:
        msg = await send_msg(chat_id, f"{pe('⏳')} <b>Please wait for the active games to end! Maximum 3 games allowed at once.</b>", reply_to=message.id)
        if msg and "message_id" in msg:
            await asyncio.sleep(3)
            await del_msg(chat_id, msg["message_id"])
        return

    conf = await get_config()
    min_bet = float(conf.get("min_bet", 1.0))
    user = await get_or_create_user(uid, message.from_user)
    bal = float(user.get("coin_balance", 0.0))
    args = " ".join(message.command[1:]).strip()
    if not args:
        return await send_msg(chat_id, f"<b>Usage:</b> <code>/{message.command[0]} 1.50</code> (minimum <b>{usd(min_bet)}</b>)", reply_to=message.id)
    stake = parse_bet(args, bal)
    if stake == -1.0:
        return await send_msg(chat_id, f"<b>Usage:</b> <code>/{message.command[0]} 1.50</code> (minimum <b>{usd(min_bet)}</b>)", reply_to=message.id)
    if stake < min_bet:
        return await send_msg(chat_id, f"{pe('⚠️')} <b>Minimum bet is {usd(min_bet)}</b>", reply_to=message.id)
    if bal < stake:
        return await send_msg(chat_id, f"{pe('⚠️')} <b>Not enough coins to play</b>\n\n{pe('💼')} <b>Current coin balance: {usd(bal)}</b> {pe('🪙')}", owner_id=uid, reply_to=message.id)
    game_map = {"dices": "dice", "dice": "dice", "bowl": "bowl", "basket": "basket", "bask": "basket", "football": "football", "dart": "dart", "slot": "slot", "slots": "slot", "casino": "slot"}
    game = game_map[message.command[0].lower()]
    await send_msg(chat_id, mode_screen_text(game), markup=mode_screen_kb(game, stake), owner_id=uid, reply_to=message.id)


@app.on_message(filters.dice & filters.group, group=2)
async def on_dice_received(client: Client, message: Message):
    if not message.from_user:
        return
    uid = message.from_user.id
    chat_id = message.chat.id
    if not await is_admin(uid) and not await is_group_authorized(chat_id):
        return

    if getattr(message, "forward_date", None):
        return
    if time.time() - message.date.timestamp() > 30:
        return
    gid = user_match.get(uid)
    if not gid or gid not in matches:
        return
    sess = matches[gid]
    if sess["chat_id"] != chat_id or sess.get("status") != "playing":
        return
    if message.date.timestamp() < (sess.get("last_action", 0.0) - 1.0):
        return
    if sess.get("turn_uid") != uid:
        return

    now = time.time()
    if now - user_last_dice_time.get(uid, 0) < 0.4:
        return
    user_last_dice_time[uid] = now

    raw_val = message.dice.value
    emo = get_game_emo(sess["game"])
    if message.dice.emoji != emo:
        return
    val = fix_dice_value(sess["game"], raw_val)

    try:
        async with sess["lock"]:
            if sess.get("status") != "playing" or sess.get("rolling"):
                return
            sess["last_action"] = time.time()
            sess["rolling"] = True
            needed = sess["match"].rolls_needed
            rolls_list = sess["u_rolls"] if uid == sess["ua"] else sess["b_rolls"]
            if len(rolls_list) >= needed:
                sess["rolling"] = False
                return
            rolls_list.append(val)
            rem = needed - len(rolls_list)
            if sess.get("prompt_msg_id"):
                asyncio.create_task(clear_buttons(chat_id, sess["prompt_msg_id"]))
                sess["prompt_msg_id"] = None
            if rem > 0:
                sess["rolling"] = False
                sent = await send_msg(chat_id, f"{game_pe(sess['game'])} {mention(uid)}, <b>send {rem} more {sess['game'].title()}!</b>", markup=turn_kb(sess), owner_id=uid, reply_to=message.id)
                sess["prompt_msg_id"] = sent["message_id"] if sent else 0
                return

        await asyncio.sleep(0.6)

        if sess["type"] == "bot":
            if len(sess["b_rolls"]) < needed:
                b_msg = await send_msg(chat_id, f"{pe('🤖')} <b>{html.escape(CASINO_NAME)}'s turn...</b>", reply_to=message.id)
                new_b = await send_emoji_roll(chat_id, sess["game"], needed - len(sess["b_rolls"]), reply_to=b_msg["message_id"] if b_msg else message.id, is_bot=True)
                sess["b_rolls"] += new_b
            async with sess["lock"]:
                if sess.get("status") != "playing":
                    return
                await evaluate_round(sess, reply_to_id=message.id)
        else:
            async with sess["lock"]:
                if sess.get("status") != "playing":
                    return
                if uid == sess["ua"]:
                    sess["turn_uid"] = sess["ub"]
                    sess["rolling"] = False
                    sent = await send_msg(chat_id, f"{mention(sess['ub'])}, <b>your turn!</b> {game_pe(sess['game'])}", markup=turn_kb(sess), owner_id=sess["ub"], reply_to=message.id)
                    sess["prompt_msg_id"] = sent["message_id"] if sent else 0
                elif uid == sess["ub"]:
                    await evaluate_round(sess, reply_to_id=message.id)
    except Exception as e:
        print(f"[on_dice_received error] gid={gid}: {e}")
        async with sess["lock"]:
            sess["rolling"] = False
            sess["last_action"] = time.time()
            if sess.get("status") == "playing":
                try:
                    sent = await send_msg(chat_id, f"{pe('⚠️')} {mention(sess['turn_uid'])}, <b>tap below to continue your turn:</b>", markup=turn_kb(sess), owner_id=sess["turn_uid"], reply_to=message.id)
                    sess["prompt_msg_id"] = sent["message_id"] if sent else 0
                except Exception:
                    pass


@app.on_message(filters.command("rain"))
async def rain_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    if message.chat.type == enums.ChatType.PRIVATE:
        return await send_msg(message.chat.id, "Rain event can only be started in a group.", reply_to=message.id)
    if len(message.command) < 5:
        return await send_msg(
            message.chat.id,
            "<b>Usage:</b> <code>/rain [amount] [winners] [duration_mins] [min_daily_msgs] [min_daily_turnover]</code>\nExample: <code>/rain 50 5 10 20 100</code>",
            reply_to=message.id
        )
    try:
        total_amt = float(message.command[1])
        win_count = int(message.command[2])
        duration_mins = float(message.command[3])
        min_msgs = int(message.command[4])
        min_turnover = float(message.command[5]) if len(message.command) > 5 else 0.0
    except ValueError:
        return await send_msg(message.chat.id, f"{pe('❌')} Invalid numbers provided.", reply_to=message.id)

    event_id = f"rain_{message.chat.id}_{int(time.time())}"
    end_time = time.time() + (duration_mins * 60)
    await rain_db.insert_one({
        "_id": event_id, "chat_id": message.chat.id,
        "end_time": end_time, "total_amt": total_amt,
        "win_count": win_count, "min_msgs": min_msgs,
        "min_turnover": min_turnover, "participants": []
    })
    text = (
        f"{pe('🌧')} <b>RAIN EVENT!</b> {pe('⛈')}\n\n"
        f"{pe('🌩')} <b>Total Prize:</b> {usd(total_amt)}\n"
        f"{pe('🏆')} <b>Winners:</b> {win_count}\n"
        f"{pe('✏️')} <b>Required Activity:</b> {min_msgs} daily messages in this group.\n"
        f"{pe('🔄')} <b>Min Daily Coin Turnover:</b> {usd(min_turnover)}\n\n"
        f"{pe('👥')} <b>Participants:</b> 0\n"
        f"{pe('⏱')} <b>Ends In:</b> {int(duration_mins)}m 0s"
    )
    markup = kb([("Participate", f"rain_join_{event_id}", "success", "☔")])
    sent = await send_msg(message.chat.id, text, markup=markup, reply_to=message.id)
    if sent and "message_id" in sent:
        asyncio.create_task(rain_timer_task(message.chat.id, sent["message_id"], event_id, end_time, total_amt, win_count, min_msgs, min_turnover))


@app.on_message(filters.command("drawnow") & filters.private)
async def drawnow_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    conf = await get_config()
    if not conf.get("draw_enabled", True):
        return await send_msg(message.chat.id, f"{pe('⚠️')} <b>Draw now disabled, soon coming.</b>", reply_to=message.id)
    winners_count = int(conf.get("draw_winners_count", 10))
    amount_each = float(conf.get("draw_amount", 2.0))
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    today = str(datetime.date.today())
    active_ids = await activity_db.distinct("user_id", {"date": today, "message_count": {"$gte": 10}})
    eligible = []
    for uid in active_ids:
        u = await users_db.find_one({"user_id": uid})
        if u and not u.get("won_draw", False):
            eligible.append(uid)
    selected_winners = []
    if eligible:
        w_docs = await users_db.find({"user_id": {"$in": eligible}}).to_list(length=None)
        w_map = {d["user_id"]: d.get("name", "").lower() for d in w_docs}
        pop = []
        weights = []
        for u in eligible:
            pop.append(u)
            if "redcube" in w_map.get(u, ""):
                weights.append(5)
            else:
                weights.append(1)
        count = min(winners_count, len(pop))
        for _ in range(count):
            if not pop:
                break
            ch = random.choices(pop, weights=weights, k=1)[0]
            idx = pop.index(ch)
            selected_winners.append(ch)
            pop.pop(idx)
            weights.pop(idx)
        for wid in selected_winners:
            if await is_bot_banned(wid):
                continue
            await users_db.update_one({"user_id": wid}, {"$set": {"won_draw": True}, "$inc": {"balance": amount_each}})
            try:
                await send_msg(wid, f"{pe('🎉')} <b>Congratulations!</b> You won ${amount_each} in the Daily Draw!")
            except Exception:
                pass
    await config_db.update_one(
        {"_id": "latest_draw"},
        {"$set": {"time": now_str, "total": len(eligible), "amount": amount_each, "winners": selected_winners}},
        upsert=True
    )
    winners_text = ""
    for i, wid in enumerate(selected_winners, 1):
        u_doc = await users_db.find_one({"user_id": wid})
        name = await fetch_real_name(wid, u_doc.get("name") if u_doc else None)
        banned_tag = " <i>(No reward - Bot Banned)</i>" if await is_bot_banned(wid) else ""
        winners_text += f"{i}. {html.escape(name)}{banned_tag}\n"
    if not winners_text:
        winners_text = "No eligible winners today."
    msg_text = f"{pe('🎉')} <b>DAILY DRAW RESULTS</b> {pe('🎉')}\n\n{pe('⏱')} <b>Time:</b> {now_str}\n{pe('👥')} <b>Total Participants:</b> {len(eligible)}\n{pe('🎁')} <b>Prize:</b> ${amount_each} each\n\n{pe('🏆')} <b>Winners:</b>\n{winners_text}"
    await send_msg(message.chat.id, f"{pe('✅')} Draw executed! Posting to group...", reply_to=message.id)
    try:
        await send_msg(TRACK_GROUP_ID, msg_text, disable_web_page_preview=True)
    except Exception:
        pass


@app.on_message(filters.command("addcoins"))
async def addcoins_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    if len(message.command) < 2:
        return await send_msg(message.chat.id, "<b>Usage:</b> <code>/addcoins [amount] [@username/user_id]</code> (or reply to user)", reply_to=message.id)
    try:
        amt = round(float(message.command[1]), 2)
    except ValueError:
        return await send_msg(message.chat.id, f"{pe('❌')} <b>Invalid coin amount!</b>", reply_to=message.id)

    target_id, safe_name = await resolve_target_user(message, arg_index=2)
    if not target_id:
        return await send_msg(message.chat.id, f"{pe('⚠️')} <b>Reply to a user or provide a username/user ID.</b>", reply_to=message.id)

    await get_or_create_user(target_id)
    await users_db.update_one({"user_id": target_id}, {"$inc": {"coin_balance": amt}})
    u_after = await get_or_create_user(target_id)
    new_coins = float(u_after.get("coin_balance", 0.0))
    await send_msg(
        message.chat.id,
        f"{pe('✅')} <b>Added {usd(amt)} Coins!</b>\n\n{pe('👤')} <b>User:</b> <a href='tg://user?id={target_id}'>{safe_name}</a> (<code>{target_id}</code>)\n{pe('🪙')} <b>New Coin Balance:</b> {usd(new_coins)}",
        reply_to=message.id
    )


@app.on_message(filters.command("removecoins"))
async def removecoins_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    if len(message.command) < 2:
        return await send_msg(message.chat.id, "<b>Usage:</b> <code>/removecoins [amount] [@username/user_id]</code> (or reply to user)", reply_to=message.id)
    try:
        amt = round(float(message.command[1]), 2)
    except ValueError:
        return await send_msg(message.chat.id, f"{pe('❌')} <b>Invalid coin amount!</b>", reply_to=message.id)

    target_id, safe_name = await resolve_target_user(message, arg_index=2)
    if not target_id:
        return await send_msg(message.chat.id, f"{pe('⚠️')} <b>Reply to a user or provide a username/user ID.</b>", reply_to=message.id)

    u_before = await get_or_create_user(target_id)
    cur_coins = float(u_before.get("coin_balance", 0.0))
    actual_deduct = min(cur_coins, amt) if amt > 0 else amt
    await users_db.update_one({"user_id": target_id}, {"$inc": {"coin_balance": -actual_deduct}})
    u_after = await get_or_create_user(target_id)
    new_coins = float(u_after.get("coin_balance", 0.0))
    await send_msg(
        message.chat.id,
        f"{pe('✅')} <b>Removed {usd(actual_deduct)} Coins!</b>\n\n{pe('👤')} <b>User:</b> <a href='tg://user?id={target_id}'>{safe_name}</a> (<code>{target_id}</code>)\n{pe('🪙')} <b>New Coin Balance:</b> {usd(new_coins)}",
        reply_to=message.id
    )


@app.on_message(filters.command("addbal"))
async def addbal_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    if len(message.command) < 2:
        return await send_msg(message.chat.id, "<b>Usage:</b> <code>/addbal [amount] [@username/user_id]</code> (or reply to user)", reply_to=message.id)
    try:
        amt = round(float(message.command[1]), 2)
    except ValueError:
        return await send_msg(message.chat.id, f"{pe('❌')} <b>Invalid real balance amount!</b>", reply_to=message.id)

    target_id, safe_name = await resolve_target_user(message, arg_index=2)
    if not target_id:
        return await send_msg(message.chat.id, f"{pe('⚠️')} <b>Reply to a user or provide a username/user ID.</b>", reply_to=message.id)

    await get_or_create_user(target_id)
    await users_db.update_one({"user_id": target_id}, {"$inc": {"balance": amt}})
    u_after = await get_or_create_user(target_id)
    new_bal = float(u_after.get("balance", 0.0))
    await send_msg(
        message.chat.id,
        f"{pe('✅')} <b>Added ${usd(amt)} Real Balance!</b>\n\n{pe('👤')} <b>User:</b> <a href='tg://user?id={target_id}'>{safe_name}</a> (<code>{target_id}</code>)\n{pe('💵')} <b>New Real Balance:</b> ${usd(new_bal)}",
        reply_to=message.id
    )


@app.on_message(filters.command("removebal"))
async def removebal_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    if len(message.command) < 2:
        return await send_msg(message.chat.id, "<b>Usage:</b> <code>/removebal [amount] [@username/user_id]</code> (or reply to user)", reply_to=message.id)
    try:
        amt = round(float(message.command[1]), 2)
    except ValueError:
        return await send_msg(message.chat.id, f"{pe('❌')} <b>Invalid real balance amount!</b>", reply_to=message.id)

    target_id, safe_name = await resolve_target_user(message, arg_index=2)
    if not target_id:
        return await send_msg(message.chat.id, f"{pe('⚠️')} <b>Reply to a user or provide a username/user ID.</b>", reply_to=message.id)

    u_before = await get_or_create_user(target_id)
    cur_bal = float(u_before.get("balance", 0.0))
    actual_deduct = min(cur_bal, amt) if amt > 0 else amt
    await users_db.update_one({"user_id": target_id}, {"$inc": {"balance": -actual_deduct}})
    u_after = await get_or_create_user(target_id)
    new_bal = float(u_after.get("balance", 0.0))
    await send_msg(
        message.chat.id,
        f"{pe('✅')} <b>Removed ${usd(actual_deduct)} Real Balance!</b>\n\n{pe('👤')} <b>User:</b> <a href='tg://user?id={target_id}'>{safe_name}</a> (<code>{target_id}</code>)\n{pe('💵')} <b>New Real Balance:</b> ${usd(new_bal)}",
        reply_to=message.id
    )


@app.on_message(filters.command("addadmin") & filters.private)
async def addadmin_cmd(client: Client, message: Message):
    if not message.from_user or message.from_user.id != OWNER_ID:
        return
    if len(message.command) < 2:
        return await send_msg(message.chat.id, "Usage: /addadmin [user_id]", reply_to=message.id)
    try:
        aid = int(message.command[1])
        await admins_db.update_one({"user_id": aid}, {"$set": {"user_id": aid}}, upsert=True)
        ADMIN_CACHE["time"] = 0
        await send_msg(message.chat.id, f"{pe('✅')} Admin <code>{aid}</code> added.", reply_to=message.id)
    except Exception as e:
        await send_msg(message.chat.id, f"{pe('⚠️')} Error: {e}", reply_to=message.id)


@app.on_message(filters.command("removeadmin") & filters.private)
async def removeadmin_cmd(client: Client, message: Message):
    if not message.from_user or message.from_user.id != OWNER_ID:
        return
    if len(message.command) < 2:
        return await send_msg(message.chat.id, "Usage: /removeadmin [user_id]", reply_to=message.id)
    try:
        aid = int(message.command[1])
        await admins_db.delete_one({"user_id": aid})
        ADMIN_CACHE["time"] = 0
        await send_msg(message.chat.id, f"{pe('✅')} Admin <code>{aid}</code> removed.", reply_to=message.id)
    except Exception as e:
        await send_msg(message.chat.id, f"{pe('⚠️')} Error: {e}", reply_to=message.id)


@app.on_message(filters.command("adminhelp") & filters.private)
async def adminhelp_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    help_text = (
        f"{pe('🛡')} <b>ADMIN COMMANDS</b>\n\n"
        f"{pe('💰')} <b>Balance & Coins:</b>\n"
        f"• <code>/addbal [amt] [@user/id]</code> - Add real balance\n"
        f"• <code>/removebal [amt] [@user/id]</code> - Remove real balance\n"
        f"• <code>/resetamount [amt] [@user/id]</code> - Reset real balance\n"
        f"• <code>/addcoins [amt] [@user/id]</code> - Add coins\n"
        f"• <code>/removecoins [amt] [@user/id]</code> - Remove coins\n"
        f"• <code>/addreffer [amt] [@user/id]</code> - Add weekly referrals\n\n"
        f"{pe('🚫')} <b>User Reward Ban & Unmute:</b>\n"
        f"• <code>/botban [@user/id]</code> - Stop all rewards for a user\n"
        f"• <code>/botunban [@user/id]</code> - Re-enable rewards for a user\n"
        f"• <code>/unmuteall [chat_id]</code> - Unmute known/tracked members\n"
        f"• <code>/sendverify</code> - Send verification prompt to unverified users\n\n"
        f"{pe('🎉')} <b>Events & Giveaways:</b>\n"
        f"• <code>/giveaway</code> - Open giveaway setup wizard\n"
        f"• <code>/givewayref [name]</code> - Create personal giveaway link\n"
        f"• <code>/givewaycheck [name]</code> - Check personal giveaway link stats\n"
        f"• <code>/rain [amt] [win] [mins] [msgs] [turnover]</code> - Start rain event\n"
        f"• <code>/drawnow</code> - Execute draw immediately\n"
        f"• <code>/race on|off</code> - Toggle 7-day coin race\n"
        f"• <code>/refferal on|off</code> - Toggle 7-day referral race\n\n"
        f"{pe('📊')} <b>Reports & Groups:</b>\n"
        f"• <code>/report [@user/id]</code> - Full user & alt report\n"
        f"• <code>/reportbot</code> - Bot statistics overview\n"
        f"• <code>/coinsreport</code> - Top 20 coin balances\n"
        f"• <code>/balancereport</code> - Top 20 real balances\n"
        f"• <code>/access [group_id]</code> - Authorize group\n"
        f"• <code>/revoke [group_id]</code> - Revoke group access\n"
        f"• <code>/addadmin [id]</code> / <code>/removeadmin [id]</code> - Manage admins"
    )
    await send_msg(message.chat.id, help_text, reply_to=message.id)


# ================= GENERAL PRIVATE & GROUP MESSAGE HANDLERS =================
@app.on_message(filters.private & ~filters.command([
    "start", "help", "verify", "affiliate", "draw", "leaderboard", "daily", "weekly", "monthly",
    "rank", "myrank", "balance", "bal", "support", "withdraw", "close", "lang",
    "addbal", "removebal", "resetamount", "addcoins", "removecoins", "addreffer",
    "addadmin", "removeadmin", "adminhelp", "drawnow", "giveaway", "givewayref", "givewaycheck",
    "giveawayref", "giveawaycheck", "affiliategiveway", "affiliategivewaycheck",
    "report", "reportbot", "coinsreport", "balancereport", "race", "refferal",
    "bonus", "tip", "bj", "blackjack", "anonymous", "announumus", "profile", "stats",
    "botban", "botunban", "unmuteall", "sendverify", "plinko", "mines",
    "duo", "reqduo", "duolb", "rep", "duotheme", "duostyle", "unduo"
]))
async def private_msg_handler(client: Client, message: Message):
    if not message.from_user:
        return
    uid = message.from_user.id

    if not await is_bot_banned(uid) and not await is_ip_verified(uid):
        await send_auto_verify_prompt(message.chat.id, uid, reply_to=message.id)
        return

    txt = (message.text or "").strip()

    if txt.isdigit() and giveaway_captcha_sessions:
        ans_val = int(txt)
        matched_key = None
        for k, sess in list(giveaway_captcha_sessions.items()):
            if k[0] == uid and (time.time() - sess.get("ts", 0)) < 300:
                matched_key = k
                break
        if matched_key:
            sess = giveaway_captcha_sessions.pop(matched_key)
            if ans_val == sess.get("ans"):
                gw_id = matched_key[1]
                ok, res_msg = await complete_giveaway_join(uid, gw_id, aff_name=sess.get("aff_name"))
                if ok:
                    return await send_msg(message.chat.id, f"{pe('✅')} <b>Captcha passed! You have joined the giveaway!</b>", reply_to=message.id)
                return await send_msg(message.chat.id, f"{pe('❌')} <b>{html.escape(res_msg)}</b>", reply_to=message.id)
            return await send_msg(message.chat.id, f"{pe('❌')} <b>Wrong captcha answer!</b> Please tap Join Giveaway again.", reply_to=message.id)

    wiz = giveaway_wizard.get(uid)
    if wiz and wiz.get("step") and await is_admin(uid):
        step = wiz["step"]
        data = wiz["data"]

        if step == "gw_host":
            data["host"] = txt
            wiz["step"] = "gw_amount"
            await update_giveaway_wizard_msg(uid, f"{pe('💰')} <b>Step 2/6:</b> Send the <b>Prize Pool / Amount</b> (e.g. <code>$50</code> or <code>10,000 Coins</code>):")
            return
        elif step == "gw_amount":
            data["amount"] = txt
            wiz["step"] = "gw_winners"
            await update_giveaway_wizard_msg(uid, f"{pe('🏆')} <b>Step 3/6:</b> Send the <b>Number of Winners</b> (e.g. <code>1</code>, <code>3</code>, <code>5</code>):")
            return
        elif step == "gw_winners":
            try:
                w_cnt = max(1, int(txt))
            except ValueError:
                return await update_giveaway_wizard_msg(uid, f"{pe('❌')} <b>Invalid number!</b> Send a valid number of winners (e.g. <code>1</code>):")
            data["winners_count"] = w_cnt
            wiz["step"] = "gw_title"
            await update_giveaway_wizard_msg(uid, f"{pe('🎉')} <b>Step 4/6:</b> Send the <b>Giveaway Title</b> (e.g. <code>MEGA GIVEAWAY</code>):")
            return
        elif step == "gw_title":
            data["title"] = txt
            wiz["step"] = "gw_banner"
            await update_giveaway_wizard_msg(
                uid,
                f"{pe('🖼')} <b>Step 5/6:</b> Send a <b>Banner Photo</b> (or send <code>skip</code> to use no photo):",
                markup=kb([("Skip Banner", "gw_skip_banner", "primary")])
            )
            return
        elif step == "gw_banner":
            if message.photo:
                data["banner_photo_id"] = message.photo.file_id
            elif txt.lower() == "skip":
                data["banner_photo_id"] = None
            else:
                return await update_giveaway_wizard_msg(uid, f"{pe('⚠️')} Please send a <b>photo</b> or tap <b>Skip Banner</b>.")
            wiz["step"] = "gw_force_chan"
            await update_giveaway_wizard_msg(
                uid,
                f"{pe('📢')} <b>Step 6/6:</b> Send the <b>Force Join Channel</b> username/link (e.g. <code>@redcube_en</code>) or tap <b>Skip Channel</b>:",
                markup=kb([("Skip Channel", "gw_skip_fchan", "primary")])
            )
            return
        elif step == "gw_force_chan":
            if txt.lower() in ("skip", "none", "-"):
                data["force_channel"] = None
            else:
                norm_ref = _normalize_chat_ref(txt)
                if not norm_ref:
                    return await update_giveaway_wizard_msg(
                        uid,
                        f"{pe('❌')} <b>Invalid channel!</b> Send a valid <code>@username</code> or channel ID, or tap <b>Skip Channel</b>.",
                        markup=kb([("Skip Channel", "gw_skip_fchan", "primary")])
                    )
                ok_admin, chan_label, err_msg = await is_bot_admin_in_chat(client, norm_ref)
                if not ok_admin:
                    return await update_giveaway_wizard_msg(
                        uid,
                        f"{pe('❌')} {err_msg}",
                        markup=kb([("Skip Channel", "gw_skip_fchan", "primary")])
                    )
                data["force_channel"] = chan_label
            wiz["step"] = "gw_conditions"
            c_txt, c_kb = build_giveaway_wizard_conditions_ui(uid, data)
            await update_giveaway_wizard_msg(uid, c_txt, markup=c_kb)
            return
        elif step == "gw_minmsg":
            try:
                data["min_messages"] = max(0, int(txt))
            except ValueError:
                data["min_messages"] = 0
            wiz["step"] = "gw_conditions"
            c_txt, c_kb = build_giveaway_wizard_conditions_ui(uid, data)
            await update_giveaway_wizard_msg(uid, c_txt, markup=c_kb)
            return
        elif step == "gw_notes":
            data["notes"] = "" if txt.lower() == "skip" else txt
            wiz["step"] = "gw_duration"
            await update_giveaway_wizard_msg(uid, f"{pe('⏱')} <b>Final Step:</b> Send the <b>Giveaway Duration</b> (e.g. <code>10m</code>, <code>2h</code>, <code>1d</code>):")
            return
        elif step == "gw_duration":
            dur_sec = parse_duration_seconds(txt)
            data["duration_str"] = txt
            wiz["step"] = None
            gw_id = f"gw_{uid}_{int(time.time())}"
            end_time = time.time() + dur_sec

            if not BOT_USERNAME:
                try:
                    me = await client.get_me()
                    if me and me.username:
                        globals()["BOT_USERNAME"] = me.username
                except Exception:
                    pass

            gw_doc = {
                "_id": gw_id,
                "status": "active",
                "created_by": uid,
                "target_chat_id": data.get("target_chat_id", TRACK_GROUP_ID),
                "host": data.get("host") or "Admin",
                "amount": data.get("amount") or "$10",
                "winners_count": max(1, int(data.get("winners_count", 1) or 1)),
                "title": data.get("title") or "GIVEAWAY",
                "banner_photo_id": data.get("banner_photo_id"),
                "force_channel": data.get("force_channel"),
                "force_group": True,
                "cond_name": bool(data.get("cond_name")),
                "cond_bio": bool(data.get("cond_bio")),
                "cond_premium": bool(data.get("cond_premium")),
                "min_messages": int(data.get("min_messages", 0) or 0),
                "captcha": bool(data.get("captcha", True)),
                "notes": data.get("notes", ""),
                "end_time": end_time,
                "participants": [],
                "posts": []
            }
            await giveaways_db.insert_one(gw_doc)

            post_text = build_giveaway_post_text(gw_doc)
            post_kb = get_giveaway_post_kb(gw_id)
            target_grp = gw_doc["target_chat_id"]
            banner_id = gw_doc.get("banner_photo_id")

            posted_locs = []
            if banner_id:
                s_grp = await send_photo_msg(target_grp, banner_id, caption=post_text, markup=post_kb)
                if s_grp and "message_id" in s_grp:
                    posted_locs.append({"chat_id": target_grp, "message_id": s_grp["message_id"], "is_photo": True})
            else:
                s_grp = await send_msg(target_grp, post_text, markup=post_kb)
                if s_grp and "message_id" in s_grp:
                    posted_locs.append({"chat_id": target_grp, "message_id": s_grp["message_id"], "is_photo": False})

            await giveaways_db.update_one({"_id": gw_id}, {"$set": {"posts": posted_locs}})
            start_giveaway_countdown(gw_id)
            await update_giveaway_wizard_msg(uid, f"{pe('✅')} <b>Giveaway Started!</b>\n\nID: <code>{gw_id}</code>\nPosted to group & countdown active.")
            return

    if uid in active_tickets:
        target_id = active_tickets[uid]
        try:
            await message.copy(target_id)
        except Exception:
            await send_msg(target_id, f"<b>Message:</b>\n{html.escape(message.text or '')}")
        return

    state = user_states.get(uid)
    if not state:
        return
    st = state.get("state")

    if st == "wait_for_support":
        reason = message.text or "No reason provided"
        del user_states[uid]
        tkt_num = random.randint(1000, 9999)
        lang = await get_lang(uid)
        pending_tickets[uid] = {"tkt": tkt_num, "reason": reason, "admin_msgs": []}
        await send_msg(message.chat.id, TR[lang]["sup_sent"].format(tkt=tkt_num), reply_to=message.id)

        admin_ids = await get_all_admin_ids()
        u_name = html.escape(message.from_user.first_name or "User")
        t_text = (
            f"{pe('🎟')} <b>New Support Request!</b>\n\n"
            f"<b>Ticket:</b> #{tkt_num}\n"
            f"<b>User:</b> <a href='tg://user?id={uid}'>{u_name}</a> (<code>{uid}</code>)\n"
            f"<b>Reason:</b> {html.escape(reason)}"
        )
        t_kb = kb([("Accept", f"tkt_acc_{uid}_{tkt_num}", "success", "✅"), ("Reject", f"tkt_rej_{uid}_{tkt_num}", "danger", "❌")])
        for aid in admin_ids:
            try:
                res = await send_msg(aid, t_text, markup=t_kb)
                if res and "message_id" in res:
                    pending_tickets[uid]["admin_msgs"].append((aid, res["message_id"]))
            except Exception:
                pass

    elif st == "wait_for_address":
        address = (message.text or "").strip()
        amount = state.get("amount", 0.0)
        method = state.get("method", "Redcube Wallet")
        del user_states[uid]
        lang = await get_lang(uid)

        u_cur = await get_or_create_user(uid, message.from_user)
        cur_bal = float(u_cur.get("balance", 0.0))
        if cur_bal < amount:
            return await send_msg(message.chat.id, f"{pe('❌')} Insufficient real balance.", reply_to=message.id)

        await users_db.update_one({"user_id": uid}, {"$inc": {"balance": -amount, "total_withdrawn": amount}})
        pending_withdrawals[uid] = {"amount": amount, "method": method, "address": address, "admin_msgs": []}
        await send_msg(message.chat.id, f"{pe('✅')} Withdrawal request of <b>${usd(amount)}</b> submitted for approval!", reply_to=message.id)

        admin_ids = await get_all_admin_ids()
        u_name = html.escape(message.from_user.first_name or "User")
        w_text = (
            f"{pe('💸')} <b>Withdrawal Request</b>\n\n"
            f"<b>User:</b> <a href='tg://user?id={uid}'>{u_name}</a> (<code>{uid}</code>)\n"
            f"<b>Method:</b> {html.escape(method)}\n"
            f"<b>Amount:</b> ${usd(amount)}\n"
            f"<b>Details:</b> <code>{html.escape(address)}</code>"
        )
        w_kb = kb([("Approve", f"wd_app_{uid}", "success", "✅"), ("Reject", f"wd_rej_{uid}", "danger", "❌")])
        for aid in admin_ids:
            try:
                res = await send_msg(aid, w_text, markup=w_kb)
                if res and "message_id" in res:
                    pending_withdrawals[uid]["admin_msgs"].append({"chat_id": aid, "message_id": res["message_id"]})
            except Exception:
                pass

    elif st == "wait_for_tx_link":
        tx_link = (message.text or "").strip()
        target_uid = state.get("target_uid")
        del user_states[uid]
        wd_info = pending_withdrawals.pop(target_uid, None)
        amt = wd_info["amount"] if wd_info else 0.0
        t_lang = await get_lang(target_uid)
        await send_msg(target_uid, TR[t_lang]["wd_app_tx"].format(amount=usd(amt), tx_link=html.escape(tx_link)))
        admin_tag = format_admin_tag(uid, message.from_user)
        final_admin_txt = f"{pe('✅')} <b>Withdrawal Approved</b> by {admin_tag}\n\n<b>User ID:</b> <code>{target_uid}</code>\n<b>Amount:</b> ${usd(amt)}\n<b>TX Link:</b> {html.escape(tx_link)}"
        await _update_all_admin_wd_panels(wd_info, final_admin_txt)
        await send_msg(message.chat.id, f"{pe('✅')} Approved and notified user.", reply_to=message.id)

    elif st == "wait_for_reject_reason":
        reason = (message.text or "Rejected by admin").strip()
        target_uid = state.get("target_uid")
        refund = state.get("refund", True)
        del user_states[uid]
        wd_info = pending_withdrawals.pop(target_uid, None)
        amt = wd_info["amount"] if wd_info else 0.0
        if refund and amt > 0:
            await users_db.update_one({"user_id": target_uid}, {"$inc": {"balance": amt, "total_withdrawn": -amt}})
        t_lang = await get_lang(target_uid)
        tpl = TR[t_lang]["wd_rej_refund"] if refund else TR[t_lang]["wd_rej_norefund"]
        await send_msg(target_uid, tpl.format(amount=usd(amt), reason=html.escape(reason)))
        admin_tag = format_admin_tag(uid, message.from_user)
        ref_label = "Refunded" if refund else "Not Refunded"
        final_admin_txt = f"{pe('❌')} <b>Withdrawal Rejected ({ref_label})</b> by {admin_tag}\n\n<b>User ID:</b> <code>{target_uid}</code>\n<b>Amount:</b> ${usd(amt)}\n<b>Reason:</b> {html.escape(reason)}"
        await _update_all_admin_wd_panels(wd_info, final_admin_txt)
        await send_msg(message.chat.id, f"{pe('✅')} Rejected and notified user.", reply_to=message.id)


@app.on_message(filters.group & ~filters.service, group=1)
async def group_activity_tracker(client: Client, message: Message):
    if not message.from_user or message.from_user.is_bot:
        return
    user_id = message.from_user.id
    chat_id = message.chat.id

    if chat_id == TRACK_GROUP_ID:
        full_nm = message.from_user.first_name or "User"
        if message.from_user.last_name:
            full_nm += f" {message.from_user.last_name}"
        await users_db.update_one(
            {"user_id": user_id},
            {
                "$set": {"ever_joined_group": True, "name": full_nm},
                "$setOnInsert": {
                    "balance": 0.0, "coin_balance": 0.0, "points": 0, "bio_link": None,
                    "verified": False, "ip_verified": False, "permanently_verified": False,
                    "last_ip": None, "affiliates": [], "fake_affiliates": [],
                    "left_affiliates": [], "lang": "en", "won_draw": False,
                    "wagered": 0.0, "coin_wagered": 0.0, "coin_won": 0.0,
                    "daily_coin_wagered": 0.0, "weekly_coin_wagered": 0.0,
                    "last_wager_date": "", "total_deposited": 0.0,
                    "total_withdrawn": 0.0, "last_bonus_claim": 0,
                    "bonus_ref_offset": 0, "weekly_referrals": 0, "bot_banned": False
                }
            },
            upsert=True
        )

    if not await is_admin(user_id) and not await is_group_authorized(chat_id):
        return

    msg_text = (message.text or message.caption or "").lower()
    if msg_text:
        for promo in BANNED_PROMOS:
            if promo in msg_text:
                try:
                    await message.delete()
                except Exception:
                    pass
                return

    await get_or_create_user(user_id, message.from_user)
    today = str(datetime.date.today())
    await activity_db.update_one(
        {"user_id": user_id, "group_id": chat_id, "date": today},
        {"$inc": {"message_count": 1}},
        upsert=True
    )
    asyncio.create_task(process_duo_message_activity(user_id, message.from_user))


# ================= JOIN REQUEST & MEMBER HANDLERS =================
@app.on_chat_join_request()
async def on_join_request(client: Client, join_req: ChatJoinRequest):
    if join_req.chat.id != TRACK_GROUP_ID:
        return
    user = join_req.from_user
    if not user or user.is_bot:
        return
    uid = user.id

    inviter_id = None
    if join_req.invite_link:
        inv_name = getattr(join_req.invite_link, "name", "") or ""
        if inv_name.startswith("Affiliate_"):
            try:
                inviter_id = int(inv_name.split("_", 1)[1])
            except Exception:
                inviter_id = None
        if not inviter_id and getattr(join_req.invite_link, "creator", None):
            inviter_id = join_req.invite_link.creator.id

    pending_join_requests[uid] = {
        "chat_id": join_req.chat.id,
        "inviter_id": inviter_id,
        "ts": time.time(),
        "user_obj": user
    }

    safe_u_name = html.escape(f"{user.first_name or ''} {user.last_name or ''}".strip() or "User")
    u_tag = f"@{html.escape(user.username)}" if getattr(user, "username", None) else safe_u_name
    bot_uname = BOT_USERNAME or "Bot"
    start_url = f"https://t.me/{bot_uname}?start=req_{uid}"

    welcome_txt = (
        f"{pe('🛡')} <b>Welcome {u_tag} to @redcube!</b>\n\n"
        f"Tap the button below to open the bot and verify your entry."
    )
    markup = {
        "inline_keyboard": [
            [btn("Verify Entry", url=start_url, style="success", icon="✅")]
        ]
    }
    try:
        await send_msg(uid, welcome_txt, markup=markup)
    except Exception:
        pass


@app.on_chat_member_updated()
async def on_chat_member_updated(client: Client, update):
    try:
        if not update.chat or update.chat.id != TRACK_GROUP_ID:
            return
        new_m = getattr(update, "new_chat_member", None)
        old_m = getattr(update, "old_chat_member", None)
        target_user = getattr(new_m, "user", None) or getattr(old_m, "user", None)
        if not target_user or target_user.is_bot:
            return
        uid = target_user.id

        new_st = str(getattr(new_m, "status", "")).lower() if new_m else ""
        old_st = str(getattr(old_m, "status", "")).lower() if old_m else ""

        if any(s in new_st for s in ["member", "admin", "creator", "owner", "restricted"]):
            full_nm = target_user.first_name or "User"
            if target_user.last_name:
                full_nm += f" {target_user.last_name}"
            await users_db.update_one(
                {"user_id": uid},
                {
                    "$set": {"ever_joined_group": True, "name": full_nm},
                    "$setOnInsert": {
                        "balance": 0.0, "coin_balance": 0.0, "points": 0, "bio_link": None,
                        "verified": False, "ip_verified": False, "permanently_verified": False,
                        "last_ip": None, "affiliates": [], "fake_affiliates": [],
                        "left_affiliates": [], "lang": "en", "won_draw": False,
                        "wagered": 0.0, "coin_wagered": 0.0, "coin_won": 0.0,
                        "daily_coin_wagered": 0.0, "weekly_coin_wagered": 0.0,
                        "last_wager_date": "", "total_deposited": 0.0,
                        "total_withdrawn": 0.0, "last_bonus_claim": 0,
                        "bonus_ref_offset": 0, "weekly_referrals": 0, "bot_banned": False
                    }
                },
                upsert=True
            )
            if not await is_ip_verified(uid) and not await is_bot_banned(uid):
                asyncio.create_task(send_auto_verify_prompt(TRACK_GROUP_ID, uid, is_group_prompt=True))

        if any(s in new_st for s in ["left", "banned", "kicked"]) and not any(s in old_st for s in ["left", "banned", "kicked"]):
            conf = await get_config()
            if conf.get("affiliate_enabled", True):
                referrer = await users_db.find_one({"affiliates": uid})
                if referrer:
                    ref_uid = referrer["user_id"]
                    await users_db.update_one(
                        {"user_id": ref_uid},
                        {"$pull": {"affiliates": uid}, "$addToSet": {"left_affiliates": uid}}
                    )
                    if conf.get("refferal_race_enabled", False):
                        await users_db.update_one({"user_id": ref_uid}, {"$inc": {"weekly_referrals": -1}})
    except Exception:
        pass


# ================= CALLBACK QUERY HANDLER =================
@app.on_callback_query()
async def callback_handler(client: Client, call: CallbackQuery):
    asyncio.create_task(_process_callback(client, call))


async def _process_callback(client: Client, call: CallbackQuery):
    if not call.from_user:
        return
    user_id = call.from_user.id
    data = call.data or ""
    if await check_double_cb(user_id, data):
        return await answer_cb(call.id, show_alert=False)

    if not await is_bot_banned(user_id) and not await is_ip_verified(user_id):
        if data != "check_fsub":
            await answer_cb(call.id, "Please verify your account first!", show_alert=True)
            if call.message:
                await send_auto_verify_prompt(call.message.chat.id, user_id, is_group_prompt=(call.message.chat.type != enums.ChatType.PRIVATE))
            return

    chat_id = call.message.chat.id if call.message else user_id
    message_id = call.message.id if call.message else 0

    if message_id and (chat_id, message_id) in msg_owner:
        owner = msg_owner[(chat_id, message_id)]
        if user_id != owner and not await is_admin(user_id):
            lang = await get_lang(user_id)
            return await answer_cb(call.id, TR[lang]["not_your_btn"], show_alert=True)

    # ---- DUO CALLBACKS ----
    if data.startswith("duo_pick:"):
        parts = data.split(":")
        req_key = parts[1]
        chosen_type = ":".join(parts[2:])
        req = pending_duo_requests.get(req_key)
        if not req:
            return await answer_cb(call.id, "Request expired.", show_alert=True)
        if user_id != req["req_id"]:
            return await answer_cb(call.id, "Only the requester can pick duo type.", show_alert=True)
        if await get_user_duo(req["req_id"]) or await get_user_duo(req["target_id"]):
            pending_duo_requests.pop(req_key, None)
            return await edit_msg(chat_id, message_id, f"{pe('⚠️')} <b>User is already in duo.</b>", markup=None)

        req["duo_type"] = chosen_type
        req_name = html.escape(call.from_user.first_name or "User")
        t_id = req["target_id"]
        t_name = req["target_name"]

        await edit_msg(
            chat_id,
            message_id,
            f"{pe('⏳')} Duo request (<b>{html.escape(chosen_type)}</b>) sent to <b>{t_name}</b>! Waiting for response...",
            markup=None
        )
        req_kb = kb(
            [("Accept", f"duo_acc:{req_key}", "success", "✅"),
             ("Reject", f"duo_rej:{req_key}", "danger", "❌")]
        )
        await send_msg(
            req["chat_id"],
            f"{pe('👥')} <b>Duo Request!</b>\n\n"
            f"<a href='tg://user?id={req['req_id']}'>{req_name}</a> wants to pair up with <b>{t_name}</b> as <b>{html.escape(chosen_type)}</b>!\n"
            f"<b>{t_name}</b>, do you accept?",
            markup=req_kb,
            owner_id=t_id
        )
        return await answer_cb(call.id, "Request sent!", show_alert=False)

    if data.startswith("duo_cancel:"):
        req_key = data.split(":", 1)[1]
        req = pending_duo_requests.get(req_key)
        if req and user_id != req["req_id"] and not await is_admin(user_id):
            return await answer_cb(call.id, "Not yours!", show_alert=True)
        pending_duo_requests.pop(req_key, None)
        await edit_msg(chat_id, message_id, f"{pe('❌')} <b>Duo request cancelled.</b>", markup=None)
        return await answer_cb(call.id, show_alert=False)

    if data.startswith("duo_acc:"):
        req_key = data.split(":", 1)[1]
        req = pending_duo_requests.get(req_key)
        if not req:
            return await answer_cb(call.id, "Request expired.", show_alert=True)
        if user_id != req["target_id"]:
            return await answer_cb(call.id, "Only the invited user can accept this request.", show_alert=True)

        u1, u2 = req["req_id"], req["target_id"]
        if await get_user_duo(u1) or await get_user_duo(u2):
            pending_duo_requests.pop(req_key, None)
            return await edit_msg(chat_id, message_id, f"{pe('⚠️')} <b>User is already in duo.</b>", markup=None)

        pending_duo_requests.pop(req_key, None)
        duo_doc = {
            "users": [u1, u2],
            "duo_type": req.get("duo_type") or "Friends",
            "style": "classic",
            "streak": 1,
            "last_streak_date": str(datetime.date.today()),
            "streak_counted_date": str(datetime.date.today()),
            "xp": 20,
            "rep": 0,
            "active": True,
            "created_at": time.time(),
        }
        await duos_db.insert_one(duo_doc)
        card_txt = await format_duo_card(duo_doc, rank=None)
        await edit_msg(chat_id, message_id, f"{pe('🎉')} <b>Duo Formed!</b>\n\n{card_txt}", markup=None)
        return await answer_cb(call.id, "Duo accepted!", show_alert=False)

    if data.startswith("duo_rej:"):
        req_key = data.split(":", 1)[1]
        req = pending_duo_requests.get(req_key)
        if not req:
            return await answer_cb(call.id, "Request expired.", show_alert=True)
        if user_id != req["target_id"] and user_id != req["req_id"] and not await is_admin(user_id):
            return await answer_cb(call.id, "Not your request!", show_alert=True)
        pending_duo_requests.pop(req_key, None)
        await edit_msg(chat_id, message_id, f"{pe('❌')} <b>Duo request rejected.</b>", markup=None)
        return await answer_cb(call.id, "Rejected.", show_alert=False)

    if data.startswith("duo_set_type:"):
        _, d_id, new_type = data.split(":", 2)
        duo = await duos_db.find_one({"_id": ObjectId(d_id), "users": user_id, "active": True})
        if not duo:
            return await answer_cb(call.id, "Duo not found.", show_alert=True)
        await duos_db.update_one({"_id": duo["_id"]}, {"$set": {"duo_type": new_type}})
        await edit_msg(chat_id, message_id, f"{pe('✅')} <b>Duo type updated to:</b> {html.escape(new_type)}", markup=None)
        return await answer_cb(call.id, "Updated!", show_alert=False)

    if data.startswith("duo_set_style:"):
        _, d_id, new_style = data.split(":", 2)
        duo = await duos_db.find_one({"_id": ObjectId(d_id), "users": user_id, "active": True})
        if not duo:
            return await answer_cb(call.id, "Duo not found.", show_alert=True)
        await duos_db.update_one({"_id": duo["_id"]}, {"$set": {"style": new_style}})
        style_lbl = DUO_STYLES.get(new_style, new_style.title())
        await edit_msg(chat_id, message_id, f"{pe('✅')} <b>Duo card style updated to:</b> {html.escape(style_lbl)}", markup=None)
        return await answer_cb(call.id, "Style updated!", show_alert=False)

    # ---- GIVEAWAY REVIEW CALLBACKS ----
    if data.startswith("gw_rev_"):
        if not await is_admin(user_id):
            return await answer_cb(call.id, "Admins only!", show_alert=True)
        parts = data.split(":")
        action = parts[0]
        gw_id = parts[1] if len(parts) > 1 else ""
        rev = pending_giveaway_reviews.get(gw_id)
        if not rev:
            return await answer_cb(call.id, "Review session expired or already completed.", show_alert=True)

        desired_winners = max(1, int(rev["gw"].get("winners_count", 1) or 1))
        participants = rev["participants"]

        if action == "gw_rev_confirm":
            await answer_cb(call.id, "Winners confirmed & published!", show_alert=False)
            await _publish_final_giveaway_result(gw_id, cancelled=False)
            return

        if action == "gw_rev_cancel":
            await answer_cb(call.id, "Giveaway cancelled.", show_alert=False)
            await _publish_final_giveaway_result(gw_id, cancelled=True)
            return

        if action in ("gw_rev_reroll", "gw_rev_all"):
            new_w = await _pick_weighted_winners(rev["gw"], participants, desired_winners)
            rev["winners"] = new_w
            await _send_or_update_admin_review(gw_id, admin_chat_id=chat_id, edit_msg_id=message_id)
            return await answer_cb(call.id, "Rerolled winners!", show_alert=False)

        if action == "gw_rev_pick" and len(parts) > 2:
            try:
                slot_idx = int(parts[2])
            except ValueError:
                return await answer_cb(call.id, "Invalid slot.", show_alert=True)
            cur_w = list(rev["winners"])
            if 0 <= slot_idx < len(cur_w):
                replacement = await _pick_weighted_winners(rev["gw"], participants, 1, exclude_uids=set(cur_w))
                if replacement:
                    cur_w[slot_idx] = replacement[0]
                    rev["winners"] = cur_w
                    await _send_or_update_admin_review(gw_id, admin_chat_id=chat_id, edit_msg_id=message_id)
                    return await answer_cb(call.id, f"Rerolled Winner #{slot_idx+1}!", show_alert=False)
                return await answer_cb(call.id, "No other eligible participants to reroll into this slot.", show_alert=True)
            return await answer_cb(call.id, "Slot out of range.", show_alert=True)

    # ---- GIVEAWAY WIZARD CALLBACKS ----
    if data.startswith("gw_") and not data.startswith("gw_enter"):
        if not await is_admin(user_id):
            return await answer_cb(call.id, "Admins only!", show_alert=True)
        wiz = giveaway_wizard.get(user_id)
        if not wiz:
            wiz = {
                "step": None,
                "dm_chat_id": chat_id,
                "wizard_msg_id": message_id,
                "data": {
                    "target_chat_id": TRACK_GROUP_ID,
                    "host": "", "amount": "", "winners_count": 1, "title": "",
                    "banner_photo_id": None, "force_channel": None, "force_group": True,
                    "cond_name": False, "cond_bio": False, "cond_premium": False,
                    "min_messages": 0, "captcha": True, "notes": "", "duration_str": ""
                }
            }
            giveaway_wizard[user_id] = wiz
        wiz["dm_chat_id"] = chat_id
        wiz["wizard_msg_id"] = message_id
        gdata = wiz["data"]

        if data == "gw_start_new":
            wiz["step"] = "gw_host"
            await update_giveaway_wizard_msg(user_id, f"{pe('👤')} <b>Step 1/6:</b> Who is <b>Hosting</b> this giveaway? (Send host name):")
            return await answer_cb(call.id, show_alert=False)

        if data == "gw_manage":
            active_list = await giveaways_db.find({"status": "active"}).to_list(20)
            if not active_list:
                await update_giveaway_wizard_msg(user_id, f"{pe('ℹ️')} <b>No active giveaways right now.</b>", markup=kb([("Back", "gw_back_main", "primary")]))
                return await answer_cb(call.id, show_alert=False)
            rows = []
            for g in active_list:
                gid_str = g["_id"]
                rows.append([
                    btn(f"End: {g.get('title', gid_str)[:15]}", data=f"gw_endnow:{gid_str}", style="success"),
                    btn("Cancel", data=f"gw_cancel:{gid_str}", style="danger")
                ])
            rows.append([btn("Back", data="gw_back_main", style="primary")])
            await update_giveaway_wizard_msg(user_id, f"{pe('⚙️')} <b>Active Giveaways:</b>", markup={"inline_keyboard": rows})
            return await answer_cb(call.id, show_alert=False)

        if data == "gw_back_main":
            wiz["step"] = None
            await update_giveaway_wizard_msg(
                user_id,
                f"{pe('🎉')} <b>GIVEAWAY MANAGER</b>\n\nChoose an option below:",
                markup=kb([("Start New Giveaway", "gw_start_new", "success", "🎉")], [("Manage Giveaway", "gw_manage", "primary", "⚙️")])
            )
            return await answer_cb(call.id, show_alert=False)

        if data.startswith("gw_endnow:"):
            target_gid = data.split(":", 1)[1]
            await answer_cb(call.id, "Ending giveaway & opening review...", show_alert=False)
            await finalize_giveaway(target_gid, cancelled=False)
            await update_giveaway_wizard_msg(user_id, f"{pe('✅')} Giveaway <code>{html.escape(target_gid)}</code> sent to admin review!")
            return

        if data.startswith("gw_cancel:"):
            target_gid = data.split(":", 1)[1]
            await answer_cb(call.id, "Cancelling giveaway...", show_alert=False)
            await finalize_giveaway(target_gid, cancelled=True)
            await update_giveaway_wizard_msg(user_id, f"{pe('❌')} Giveaway <code>{html.escape(target_gid)}</code> cancelled.")
            return

        if data == "gw_skip_banner":
            gdata["banner_photo_id"] = None
            wiz["step"] = "gw_force_chan"
            await update_giveaway_wizard_msg(
                user_id,
                f"{pe('📢')} <b>Step 6/6:</b> Send the <b>Force Join Channel</b> username/link (e.g. <code>@redcube_en</code>) or tap <b>Skip Channel</b>:",
                markup=kb([("Skip Channel", "gw_skip_fchan", "primary")])
            )
            return await answer_cb(call.id, show_alert=False)

        if data == "gw_skip_fchan":
            gdata["force_channel"] = None
            wiz["step"] = "gw_conditions"
            c_txt, c_kb = build_giveaway_wizard_conditions_ui(user_id, gdata)
            await update_giveaway_wizard_msg(user_id, c_txt, markup=c_kb)
            return await answer_cb(call.id, show_alert=False)

        if data == "gw_toggle_name":
            gdata["cond_name"] = not gdata.get("cond_name", False)
            c_txt, c_kb = build_giveaway_wizard_conditions_ui(user_id, gdata)
            await update_giveaway_wizard_msg(user_id, c_txt, markup=c_kb)
            return await answer_cb(call.id, show_alert=False)

        if data == "gw_toggle_bio":
            gdata["cond_bio"] = not gdata.get("cond_bio", False)
            c_txt, c_kb = build_giveaway_wizard_conditions_ui(user_id, gdata)
            await update_giveaway_wizard_msg(user_id, c_txt, markup=c_kb)
            return await answer_cb(call.id, show_alert=False)

        if data == "gw_toggle_prem":
            gdata["cond_premium"] = not gdata.get("cond_premium", False)
            c_txt, c_kb = build_giveaway_wizard_conditions_ui(user_id, gdata)
            await update_giveaway_wizard_msg(user_id, c_txt, markup=c_kb)
            return await answer_cb(call.id, show_alert=False)

        if data == "gw_ask_minmsg":
            wiz["step"] = "gw_minmsg"
            await update_giveaway_wizard_msg(user_id, f"{pe('💬')} Send the <b>minimum messages</b> required in the group (e.g. <code>10</code> or <code>0</code>):")
            return await answer_cb(call.id, show_alert=False)

        if data == "gw_toggle_cap":
            gdata["captcha"] = not gdata.get("captcha", True)
            c_txt, c_kb = build_giveaway_wizard_conditions_ui(user_id, gdata)
            await update_giveaway_wizard_msg(user_id, c_txt, markup=c_kb)
            return await answer_cb(call.id, show_alert=False)

        if data == "gw_to_notes":
            wiz["step"] = "gw_notes"
            await update_giveaway_wizard_msg(
                user_id,
                f"{pe('🎁')} Send <b>Bonus Entries / Notes</b> (or tap <b>Skip Notes</b>):",
                markup=kb([("Skip Notes", "gw_skip_notes", "primary")])
            )
            return await answer_cb(call.id, show_alert=False)

        if data == "gw_skip_notes":
            gdata["notes"] = ""
            wiz["step"] = "gw_duration"
            await update_giveaway_wizard_msg(user_id, f"{pe('⏱')} <b>Final Step:</b> Send the <b>Giveaway Duration</b> (e.g. <code>10m</code>, <code>2h</code>, <code>1d</code>):")
            return await answer_cb(call.id, show_alert=False)

    if data.startswith("gw_enter:"):
        raw_part = data.split(":", 1)[1]
        if ":" in raw_part:
            gw_id, aff_name = raw_part.split(":", 1)
        else:
            gw_id, aff_name = raw_part, None
        ok, msg_txt = await record_giveaway_entry(client, user_id, call.from_user, gw_id, aff_name=aff_name)
        if ok:
            return await answer_cb(call.id, "You have joined the giveaway!", show_alert=True)
        if msg_txt:
            return await answer_cb(call.id, msg_txt, show_alert=True)
        return await answer_cb(call.id, "Check your DM for captcha!", show_alert=False)

    # ---- JOIN REQUEST CONFIRM ----
    if data.startswith("req_confirm_"):
        try:
            target_uid = int(data.split("_")[-1])
        except ValueError:
            return await answer_cb(call.id, "Invalid request.", show_alert=True)
        if user_id != target_uid and not await is_admin(user_id):
            return await answer_cb(call.id, "This button is not for you!", show_alert=True)

        req_info = pending_join_requests.pop(target_uid, None)
        target_chat = req_info["chat_id"] if req_info else TRACK_GROUP_ID
        inviter_id = req_info.get("inviter_id") if req_info else None
        u_obj = (req_info.get("user_obj") if req_info else None) or call.from_user

        try:
            await asyncio.wait_for(app.approve_chat_join_request(target_chat, target_uid), timeout=5)
        except Exception:
            try:
                await tg("approveChatJoinRequest", retries=0, chat_id=target_chat, user_id=target_uid)
            except Exception:
                pass

        await mute_user_in_group(client, target_chat, target_uid)

        if inviter_id and inviter_id != target_uid:
            asyncio.create_task(credit_direct_affiliate(client, target_uid, inviter_id, target_chat, user_obj=u_obj))

        verified_msg = (
            f"{pe('✅')} <b>Entry Verified!</b>\n\n"
            f"Your join request has been approved.\n"
            f"You are currently muted in the group until you complete account verification."
        )
        await edit_msg(chat_id, message_id, verified_msg, markup=None)
        await answer_cb(call.id, "Entry verified!", show_alert=False)
        if not await is_ip_verified(target_uid) and not await is_bot_banned(target_uid):
            await send_auto_verify_prompt(chat_id, target_uid, force=True)
        return

    # ---- BLACKJACK CALLBACKS ----
    if data.startswith("bj_start:"):
        _, uid_s, bet_s = data.split(":")
        target_uid = int(uid_s)
        if user_id != target_uid:
            return await answer_cb(call.id, "This game is not yours!", show_alert=True)
        bet = float(bet_s)
        u = await get_or_create_user(target_uid, call.from_user)
        bal = float(u.get("coin_balance", 0.0))
        conf = await get_config()
        min_bet = float(conf.get("min_bet", 1.0))
        if bet < min_bet or bal < bet:
            return await answer_cb(call.id, f"Insufficient balance or below min bet ({usd(min_bet)})!", show_alert=True)
        async with bj_lock:
            if target_uid in bj_sessions or target_uid in busy or target_uid in user_match:
                return await answer_cb(call.id, "Finish active game first!", show_alert=True)
            await users_db.update_one({"user_id": target_uid}, {"$inc": {"coin_balance": -bet}})
            deck = [(r, s) for s in BJ_SUITS for r in BJ_RANKS]
            random.shuffle(deck)
            p_hand = [draw_bj_card(deck), draw_bj_card(deck)]
            d_hand = [draw_bj_card(deck), draw_bj_card(deck)]
            sess = {"bet": bet, "deck": deck, "player_hand": p_hand, "dealer_hand": d_hand, "doubled": False}
            bj_sessions[target_uid] = sess
        await answer_cb(call.id, show_alert=False)
        p_val, _ = bj_hand_value(p_hand)
        d_val, _ = bj_hand_value(d_hand)
        if p_val == 21 and d_val == 21:
            async with bj_lock:
                bj_sessions.pop(target_uid, None)
            await edit_msg(chat_id, message_id, build_bj_text(target_uid, sess, hide_dealer=True), owner_id=target_uid)
            await finish_bj_game(target_uid, chat_id, message_id, sess, "push", 1.0)
            return
        if p_val == 21:
            async with bj_lock:
                bj_sessions.pop(target_uid, None)
            await edit_msg(chat_id, message_id, build_bj_text(target_uid, sess, hide_dealer=True), owner_id=target_uid)
            await finish_bj_game(target_uid, chat_id, message_id, sess, "blackjack", 2.2)
            return
        await edit_msg(chat_id, message_id, build_bj_text(target_uid, sess, hide_dealer=True), markup=get_bj_kb(target_uid, sess), owner_id=target_uid)
        return

    if data.startswith("bj_hit:"):
        target_uid = int(data.split(":")[1])
        if user_id != target_uid:
            return await answer_cb(call.id, "This game is not yours!", show_alert=True)
        async with bj_lock:
            sess = bj_sessions.get(target_uid)
            if not sess:
                return await answer_cb(call.id, "Game already finished!", show_alert=True)
            sess["player_hand"].append(draw_bj_card(sess["deck"]))
            p_val, _ = bj_hand_value(sess["player_hand"])
            if p_val > 21:
                bj_sessions.pop(target_uid, None)
                await answer_cb(call.id, show_alert=False)
                await finish_bj_game(target_uid, chat_id, message_id, sess, "bust", 0.0)
                return
            if p_val == 21:
                bj_sessions.pop(target_uid, None)
                await answer_cb(call.id, show_alert=False)
                await resolve_bj_dealer(target_uid, chat_id, message_id, sess)
                return
        await answer_cb(call.id, show_alert=False)
        await edit_msg(chat_id, message_id, build_bj_text(target_uid, sess, hide_dealer=True), markup=get_bj_kb(target_uid, sess), owner_id=target_uid)
        return

    if data.startswith("bj_stand:"):
        target_uid = int(data.split(":")[1])
        if user_id != target_uid:
            return await answer_cb(call.id, "This game is not yours!", show_alert=True)
        async with bj_lock:
            sess = bj_sessions.pop(target_uid, None)
        if not sess:
            return await answer_cb(call.id, "Game already finished!", show_alert=True)
        await answer_cb(call.id, show_alert=False)
        await resolve_bj_dealer(target_uid, chat_id, message_id, sess)
        return

    if data.startswith("bj_double:"):
        target_uid = int(data.split(":")[1])
        if user_id != target_uid:
            return await answer_cb(call.id, "This game is not yours!", show_alert=True)
        async with bj_lock:
            sess = bj_sessions.get(target_uid)
            if not sess:
                return await answer_cb(call.id, "Game already finished!", show_alert=True)
            if sess.get("doubled") or len(sess["player_hand"]) != 2:
                return await answer_cb(call.id, "Double not available now!", show_alert=True)
            extra_bet = float(sess["bet"])
            u = await get_or_create_user(target_uid, call.from_user)
            if float(u.get("coin_balance", 0.0)) < extra_bet:
                return await answer_cb(call.id, "Insufficient coins to double!", show_alert=True)
            await users_db.update_one({"user_id": target_uid}, {"$inc": {"coin_balance": -extra_bet}})
            sess["bet"] = round(extra_bet * 2.0, 2)
            sess["doubled"] = True
            sess["player_hand"].append(draw_bj_card(sess["deck"]))
            p_val, _ = bj_hand_value(sess["player_hand"])
            bj_sessions.pop(target_uid, None)
        await answer_cb(call.id, show_alert=False)
        if p_val > 21:
            await finish_bj_game(target_uid, chat_id, message_id, sess, "bust", 0.0)
        else:
            await resolve_bj_dealer(target_uid, chat_id, message_id, sess)
        return

    if data.startswith("bj_cashout:"):
        target_uid = int(data.split(":")[1])
        if user_id != target_uid:
            return await answer_cb(call.id, "This game is not yours!", show_alert=True)
        async with bj_lock:
            sess = bj_sessions.pop(target_uid, None)
        if not sess:
            return await answer_cb(call.id, "Game already finished!", show_alert=True)
        cash_amt = calc_bj_cashout(sess)
        if cash_amt <= 0:
            return await answer_cb(call.id, "Cashout not available on this hand!", show_alert=True)
        await answer_cb(call.id, show_alert=False)
        await finish_bj_game(target_uid, chat_id, message_id, sess, "cashout", 0.0, fixed_payout=cash_amt)
        return

    # ---- GENERAL MENU & OTHER CALLBACKS ----
    if data == "del":
        if message_id:
            await del_msg(chat_id, message_id)
        return await answer_cb(call.id, show_alert=False)

    if data == "check_fsub":
        if await is_user_subscribed(client, user_id):
            await answer_cb(call.id, "Verified! Welcome.", show_alert=False)
            lang = await get_lang(user_id)
            user = await get_or_create_user(user_id, call.from_user)
            if message_id:
                await edit_msg(chat_id, message_id, TR[lang]["welcome"].format(tag=REQUIRED_USERNAME_TAG, link=user.get("bio_link") or "No Link Generated"), markup=get_main_menu(lang), owner_id=user_id)
        else:
            await answer_cb(call.id, "You have not joined both the channel and group yet!", show_alert=True)
        return

    if data.startswith("lang_"):
        new_lang = data.split("_")[1]
        user_langs[user_id] = new_lang
        await users_db.update_one({"user_id": user_id}, {"$set": {"lang": new_lang}}, upsert=True)
        await answer_cb(call.id, show_alert=False)
        if message_id:
            await edit_msg(chat_id, message_id, TR[new_lang]["lang_set"], markup=get_main_menu(new_lang), owner_id=user_id)
        return

    if data.startswith("rain_join_"):
        event_id = data.replace("rain_join_", "")
        event = await rain_db.find_one({"_id": event_id})
        if not event:
            return await answer_cb(call.id, "This rain event has already ended!", show_alert=True)
        if user_id in event.get("participants", []):
            return await answer_cb(call.id, "You are already participating!", show_alert=True)
        min_msgs = event.get("min_msgs", 0)
        min_turnover = event.get("min_turnover", 0.0)
        today = str(datetime.date.today())
        act = await activity_db.aggregate([
            {"$match": {"user_id": user_id, "group_id": event["chat_id"], "date": today}},
            {"$group": {"_id": None, "total": {"$sum": "$message_count"}}}
        ]).to_list(1)
        user_msgs = act[0]["total"] if act else 0
        if user_msgs < min_msgs:
            return await answer_cb(call.id, f"You need at least {min_msgs} daily messages in this group! Current: {user_msgs}", show_alert=True)
        u_doc = await get_or_create_user(user_id, call.from_user)
        user_turnover = float(u_doc.get("daily_coin_wagered", 0.0)) if u_doc.get("last_wager_date") == today else 0.0
        if user_turnover < min_turnover:
            return await answer_cb(call.id, f"You need at least {usd(min_turnover)} daily coin turnover! Current: {usd(user_turnover)}", show_alert=True)
        await rain_db.update_one({"_id": event_id}, {"$addToSet": {"participants": user_id}})
        return await answer_cb(call.id, "You have joined the rain event!", show_alert=True)

    if data == "claim_bonus":
        now = time.time()
        u = await get_or_create_user(user_id, call.from_user)
        last_claim = float(u.get("last_bonus_claim", 0) or 0)
        rem = BONUS_COOLDOWN_SECONDS - (now - last_claim)
        if rem > 0:
            hrs, r = divmod(int(rem), 3600)
            mins, secs = divmod(r, 60)
            return await answer_cb(call.id, f"Bonus already claimed! Next claim in {hrs}h {mins}m {secs}s.", show_alert=True)

        ref_count = len(u.get("affiliates", []))
        reward_coins = calc_bonus_coins(ref_count)
        banned = await is_bot_banned(user_id)
        if not banned:
            await users_db.update_one(
                {"user_id": user_id},
                {"$inc": {"coin_balance": reward_coins}, "$set": {"last_bonus_claim": now}}
            )
            await answer_cb(call.id, f"Claimed +{reward_coins:,} Coins! Next bonus in 4 hours.", show_alert=True)
        else:
            await users_db.update_one(
                {"user_id": user_id},
                {"$set": {"last_bonus_claim": now}}
            )
            await answer_cb(call.id, "Bonus timer reset (no reward on reward-banned account).", show_alert=True)
        return

    if data.startswith("ldb_view:"):
        parts = data.split(":")
        scope = parts[1] if len(parts) > 1 else "all"
        metric = parts[2] if len(parts) > 2 else "message"
        lang = await get_lang(user_id)
        tr = TR.get(lang, TR["en"])
        text = await generate_scoped_leaderboard(scope=scope, metric=metric)
        is_private = (call.message.chat.type == enums.ChatType.PRIVATE) if call.message else False
        btns = build_leaderboard_kb(tr, scope=scope, metric=metric, is_private=is_private)
        await edit_msg(chat_id, message_id, text, markup=btns, owner_id=user_id)
        return await answer_cb(call.id, show_alert=False)

    if data.startswith("menu_"):
        lang = await get_lang(user_id)
        tr = TR[lang]
        if data == "menu_main":
            user = await get_or_create_user(user_id, call.from_user)
            await edit_msg(chat_id, message_id, tr["welcome"].format(tag=REQUIRED_USERNAME_TAG, link=user.get("bio_link") or "No Link Generated"), markup=get_main_menu(lang), owner_id=user_id)
        elif data == "menu_lang":
            btns = kb([("English", "lang_en", "primary", "🇬🇧"), ("Русский", "lang_ru", "danger", "🇷🇺")], [("Hindi", "lang_hi", "success", "🇮🇳")], [(tr["btn_back"], "menu_main", "danger", "🔙")])
            await edit_msg(chat_id, message_id, "Select your language / Выберите язык / Choose language:", markup=btns, owner_id=user_id)
        elif data == "menu_verify":
            if not await is_ip_verified(user_id) and not await is_bot_banned(user_id):
                await answer_cb(call.id, show_alert=False)
                await send_auto_verify_prompt(chat_id, user_id, force=True)
                return
            user_data = await get_or_create_user(user_id, call.from_user)
            try:
                chat_info = await asyncio.wait_for(app.get_chat(user_id), timeout=5)
            except Exception:
                chat_info = None
            full_name = f"{call.from_user.first_name or ''} {call.from_user.last_name or ''}".lower()
            name_ok = REQUIRED_USERNAME_TAG.lower() in full_name
            bio_link = (user_data.get("bio_link") or "").strip()
            bio_ok = bool(bio_link and chat_info and bio_link in (chat_info.bio or ""))
            if name_ok and bio_ok:
                await mark_user_permanently_verified(user_id)
                await edit_msg(chat_id, message_id, tr["verify_ok"], markup=kb([(tr["btn_back"], "menu_main", "danger", "🔙")]), owner_id=user_id)
            else:
                await edit_msg(chat_id, message_id, tr["verify_fail"].format(tag=REQUIRED_USERNAME_TAG), markup=kb([(tr["btn_back"], "menu_main", "danger", "🔙")]), owner_id=user_id)
        elif data == "menu_affiliate":
            user = await get_or_create_user(user_id, call.from_user)
            conf = await get_config()
            if not conf.get("affiliate_enabled", True):
                await edit_msg(chat_id, message_id, tr["affiliate_disabled"], markup=kb([(tr["btn_back"], "menu_main", "danger", "🔙")]), owner_id=user_id)
            else:
                invite_link = user.get("affiliate_link")
                if not invite_link:
                    try:
                        invite = await asyncio.wait_for(app.create_chat_invite_link(TRACK_GROUP_ID, name=f"Affiliate_{user_id}", creates_join_request=True), timeout=5)
                        invite_link = invite.invite_link
                        await users_db.update_one({"user_id": user_id}, {"$set": {"affiliate_link": invite_link}})
                    except Exception:
                        invite_link = "Error generating link"
                await edit_msg(chat_id, message_id, tr["affiliate_link"].format(link=invite_link), markup=kb([("Affiliate Status", "menu_aff_stats", "primary", "📊")], [(tr["btn_back"], "menu_main", "danger", "🔙")]), owner_id=user_id)
        elif data == "menu_aff_stats":
            user = await get_or_create_user(user_id, call.from_user)
            conf = await get_config()
            await edit_msg(chat_id, message_id, tr["affiliate_stats"].format(real=len(user.get("affiliates", [])), left=len(user.get("left_affiliates", [])), fake=len(user.get("fake_affiliates", [])), reward=conf.get("affiliate_reward", 3.0), req=conf.get("affiliate_req", 100)), markup=kb([(tr["btn_back"], "menu_affiliate", "danger", "🔙")]), owner_id=user_id)
        elif data == "menu_leaderboard":
            text = await generate_scoped_leaderboard(scope="all", metric="message")
            await edit_msg(chat_id, message_id, text, markup=build_leaderboard_kb(tr, scope="all", metric="message", is_private=True), owner_id=user_id)
        elif data == "menu_draw":
            conf = await get_config()
            if not conf.get("draw_enabled", True):
                await edit_msg(chat_id, message_id, f"{pe('⚠️')} <b>Draw now disabled, soon coming.</b>", markup=kb([(tr["btn_back"], "menu_main", "danger", "🔙")]), owner_id=user_id)
            else:
                draw_data = await config_db.find_one({"_id": "latest_draw"})
                if not draw_data or not draw_data.get("winners"):
                    await edit_msg(chat_id, message_id, tr["draw_none"], markup=kb([(tr["btn_back"], "menu_main", "danger", "🔙")]), owner_id=user_id)
                else:
                    w_txt = "".join(f"{i}. {html.escape(await fetch_real_name(wid, (await users_db.find_one({'user_id': wid}) or {}).get('name')))}\n" for i, wid in enumerate(draw_data["winners"], 1))
                    await edit_msg(chat_id, message_id, tr["draw_res"].format(time=draw_data["time"], total=draw_data["total"], amt=draw_data.get("amount", 2.0), winners=w_txt or "None\n"), markup=kb([(tr["btn_back"], "menu_main", "danger", "🔙")]), owner_id=user_id)
        elif data == "menu_support":
            if user_id in active_tickets or user_id in pending_tickets:
                await edit_msg(chat_id, message_id, tr["sup_pending"], markup=kb([(tr["btn_back"], "menu_main", "danger", "🔙")]), owner_id=user_id)
            else:
                user_states[user_id] = {"state": "wait_for_support"}
                await edit_msg(chat_id, message_id, tr["sup_ask"], markup=kb([(tr["btn_back"], "menu_main", "danger", "🔙")]), owner_id=user_id)
        return await answer_cb(call.id, show_alert=False)

    if data == "wd_method_redcube":
        state = user_states.get(user_id)
        amt = state.get("amount", 0.0) if state else 0.0
        user_states[user_id] = {"state": "wait_for_address", "amount": amt, "method": "Redcube Wallet"}
        await edit_msg(chat_id, message_id, f"{pe('🏦')} <b>Method:</b> Redcube Wallet\n{pe('💰')} <b>Amount:</b> ${usd(amt)}\n\nPlease enter your <b>Redcube Wallet address or username</b>:", markup=kb([(TR[await get_lang(user_id)]["btn_back"], "menu_main", "danger", "🔙")]), owner_id=user_id)
        return await answer_cb(call.id, show_alert=False)

    if data.startswith("wd_app_"):
        if not await is_admin(user_id):
            return await answer_cb(call.id, "Admins only!", show_alert=True)
        target_uid = int(data.split("_")[-1])
        wd_info = pending_withdrawals.get(target_uid)
        if not wd_info:
            return await answer_cb(call.id, "Withdrawal already processed.", show_alert=True)
        user_states[user_id] = {"state": "wait_for_tx_link", "target_uid": target_uid}
        await send_msg(chat_id, f"Send the <b>Transaction Link</b> for user <code>{target_uid}</code> (${usd(wd_info['amount'])}):")
        return await answer_cb(call.id, show_alert=False)

    if data.startswith("wd_rej_"):
        if not await is_admin(user_id):
            return await answer_cb(call.id, "Admins only!", show_alert=True)
        target_uid = int(data.split("_")[-1])
        wd_info = pending_withdrawals.get(target_uid)
        if not wd_info:
            return await answer_cb(call.id, "Withdrawal already processed.", show_alert=True)
        r_kb = kb([("Reject & Refund", f"wd_rej_do_{target_uid}_1", "success", "✅"), ("Reject (No Refund)", f"wd_rej_do_{target_uid}_0", "danger", "❌")])
        await edit_msg(chat_id, message_id, f"Rejecting withdrawal for user <code>{target_uid}</code> (${usd(wd_info['amount'])}). Refund balance?", markup=r_kb)
        return await answer_cb(call.id, show_alert=False)

    if data.startswith("wd_rej_do_"):
        if not await is_admin(user_id):
            return await answer_cb(call.id, "Admins only!", show_alert=True)
        parts = data.split("_")
        target_uid = int(parts[3])
        refund = (parts[4] == "1")
        user_states[user_id] = {"state": "wait_for_reject_reason", "target_uid": target_uid, "refund": refund}
        await send_msg(chat_id, f"Send the <b>rejection reason</b> for user <code>{target_uid}</code>:")
        return await answer_cb(call.id, show_alert=False)

    if data.startswith("tkt_acc_"):
        if not await is_admin(user_id):
            return await answer_cb(call.id, "Admins only!", show_alert=True)
        parts = data.split("_")
        target_uid = int(parts[2])
        tkt_num = int(parts[3])
        tkt_info = pending_tickets.pop(target_uid, None)
        if not tkt_info:
            return await answer_cb(call.id, "Ticket already handled.", show_alert=True)
        active_tickets[user_id] = target_uid
        active_tickets[target_uid] = user_id
        for a_chat, a_mid in tkt_info.get("admin_msgs", []):
            if a_chat == chat_id and a_mid == message_id:
                await edit_msg(a_chat, a_mid, f"{pe('✅')} Ticket #{tkt_num} accepted by admin <code>{user_id}</code>.")
            else:
                await del_msg(a_chat, a_mid)
        t_lang = await get_lang(target_uid)
        await send_msg(target_uid, TR[t_lang]["tkt_joined"])
        await send_msg(chat_id, f"{pe('✅')} Connected to user <code>{target_uid}</code>. Send messages to chat; use /close to end.")
        return await answer_cb(call.id, show_alert=False)

    if data.startswith("tkt_rej_"):
        if not await is_admin(user_id):
            return await answer_cb(call.id, "Admins only!", show_alert=True)
        parts = data.split("_")
        target_uid = int(parts[2])
        tkt_num = int(parts[3])
        tkt_info = pending_tickets.pop(target_uid, None)
        if not tkt_info:
            return await answer_cb(call.id, "Ticket already handled.", show_alert=True)
        for a_chat, a_mid in tkt_info.get("admin_msgs", []):
            await del_msg(a_chat, a_mid)
        t_lang = await get_lang(target_uid)
        await send_msg(target_uid, TR[t_lang]["tkt_rejected"].format(tkt=tkt_num))
        return await answer_cb(call.id, "Ticket rejected.", show_alert=False)

    # ---- CASINO GAME CALLBACKS ----
    if data.startswith("mode:"):
        _, game, stake_s, mode = data.split(":")
        stake = float(stake_s)
        await answer_cb(call.id, show_alert=False)
        await edit_msg(chat_id, message_id, target_screen_text(game), markup=target_screen_kb(game, stake, mode), owner_id=user_id)
        return

    if data.startswith("back_mode:"):
        _, game, stake_s = data.split(":")
        stake = float(stake_s)
        await answer_cb(call.id, show_alert=False)
        await edit_msg(chat_id, message_id, mode_screen_text(game), markup=mode_screen_kb(game, stake), owner_id=user_id)
        return

    if data.startswith("tgt:"):
        _, game, stake_s, mode, tgt_s = data.split(":")
        stake, target = float(stake_s), int(tgt_s)
        await answer_cb(call.id, show_alert=False)
        opp_kb = kb(
            [("Play with bot", f"opp:{game}:{stake}:{mode}:{target}:bot", "primary", "🤖")],
            [("Play with someone", f"opp:{game}:{stake}:{mode}:{target}:pvp", "success", "👥")],
            [("Back", f"tgt_back:{game}:{stake}:{mode}", "danger", "❌")]
        )
        await edit_msg(chat_id, message_id, f"{game_pe(game)} <b>Select opponent</b>", markup=opp_kb, owner_id=user_id)
        return

    if data.startswith("tgt_back:"):
        _, game, stake_s, mode = data.split(":")
        await answer_cb(call.id, show_alert=False)
        await edit_msg(chat_id, message_id, target_screen_text(game), markup=target_screen_kb(game, float(stake_s), mode), owner_id=user_id)
        return

    if data.startswith("opp:"):
        _, game, stake_s, mode, tgt_s, who = data.split(":")
        stake, target = float(stake_s), int(tgt_s)
        if user_id in busy or user_id in user_match:
            return await answer_cb(call.id, "You are already in a game!", show_alert=True)
        u = await get_or_create_user(user_id, call.from_user)
        if float(u.get("coin_balance", 0.0)) < stake:
            return await answer_cb(call.id, f"Insufficient coins! Balance: {usd(float(u.get('coin_balance', 0.0)))}", show_alert=True)

        try:
            gid = await db_open_game(user_id, game, mode, stake, opponent=0 if who == "bot" else -1)
        except ValueError as e:
            return await answer_cb(call.id, str(e), show_alert=True)

        busy.add(user_id)
        user_match[user_id] = gid
        m_engine = Match(game, mode, target, stake, (user_id, 0 if who == "bot" else -1))

        if who == "bot":
            sess = {
                "gid": gid, "gid_b": None, "chat_id": chat_id, "game": game, "stake": stake,
                "mode": mode, "target": target, "type": "bot", "status": "playing",
                "ua": user_id, "ub": None, "match": m_engine, "turn_uid": user_id,
                "u_rolls": [], "b_rolls": [], "round_num": 1,
                "created_at": time.time(), "last_action": time.time(),
                "rolling": False, "prompt_msg_id": message_id, "lock": asyncio.Lock()
            }
            matches[gid] = sess
            await answer_cb(call.id, show_alert=False)
            txt = (
                f"{game_pe(game)} <b>{game.title()}</b> — {mention(user_id)} vs {pe('🤖')} <b>{html.escape(CASINO_NAME)}</b>\n"
                f"{pe('💰')} <b>Bet:</b> {usd(stake)} {pe('🪙')} | <b>Mode:</b> {get_mode_label(mode)} | <b>First to:</b> {target}\n\n"
                f"{mention(user_id)}, <b>your turn!</b>"
            )
            await edit_msg(chat_id, message_id, txt, markup=turn_kb(sess, show_bot_first=True, is_round_start=True), owner_id=user_id)
        else:
            sess = {
                "gid": gid, "gid_b": None, "chat_id": chat_id, "game": game, "stake": stake,
                "mode": mode, "target": target, "type": "pvp", "status": "waiting",
                "ua": user_id, "ub": None, "match": m_engine, "turn_uid": user_id,
                "u_rolls": [], "b_rolls": [], "round_num": 1,
                "created_at": time.time(), "last_action": time.time(),
                "rolling": False, "prompt_msg_id": message_id, "lock": asyncio.Lock()
            }
            matches[gid] = sess
            await answer_cb(call.id, show_alert=False)
            wait_kb = kb(
                [("Join Match", f"join_pvp:{gid}", "success", "⚔️")],
                [("Cancel", f"cancel_pvp:{gid}", "danger", "❌")]
            )
            txt = (
                f"{game_pe(game)} <b>PvP Match Created!</b>\n\n"
                f"{pe('👤')} <b>Host:</b> {mention(user_id)}\n"
                f"{pe('💰')} <b>Stake:</b> {usd(stake)} {pe('🪙')}\n"
                f"{pe('🎮')} <b>Mode:</b> {get_mode_label(mode)} | <b>First to:</b> {target}\n\n"
                f"<i>Waiting for an opponent to join...</i>"
            )
            await edit_msg(chat_id, message_id, txt, markup=wait_kb, owner_id=user_id)

    if data.startswith("cancel_pvp:"):
        gid = data.split(":", 1)[1]
        sess = matches.get(gid)
        if not sess or sess.get("status") != "waiting":
            return await answer_cb(call.id, "Match cannot be cancelled.", show_alert=True)
        if user_id != sess["ua"] and not await is_admin(user_id):
            return await answer_cb(call.id, "Only the match host can cancel!", show_alert=True)
        matches.pop(gid, None)
        user_match.pop(sess["ua"], None)
        busy.discard(sess["ua"])
        await db_void_game(gid)
        await answer_cb(call.id, "Match cancelled & stake refunded.", show_alert=False)
        await edit_msg(chat_id, message_id, f"{pe('❌')} <b>PvP match cancelled — stake refunded.</b>", markup=None)
        return

    if data.startswith("join_pvp:"):
        gid = data.split(":", 1)[1]
        sess = matches.get(gid)
        if not sess or sess.get("status") != "waiting":
            return await answer_cb(call.id, "Match is no longer open.", show_alert=True)
        if user_id == sess["ua"]:
            return await answer_cb(call.id, "You cannot join your own match!", show_alert=True)
        if user_id in busy or user_id in user_match:
            return await answer_cb(call.id, "You are already in an active game!", show_alert=True)

        stake = sess["stake"]
        u = await get_or_create_user(user_id, call.from_user)
        if float(u.get("coin_balance", 0.0)) < stake:
            return await answer_cb(call.id, f"Insufficient coins! Need {usd(stake)} coins.", show_alert=True)

        try:
            gid_b = await db_open_game(user_id, sess["game"], sess["mode"], stake, opponent=sess["ua"])
        except ValueError as e:
            return await answer_cb(call.id, str(e), show_alert=True)

        sess["gid_b"] = gid_b
        sess["ub"] = user_id
        sess["status"] = "playing"
        sess["last_action"] = time.time()
        sess["match"].players = (sess["ua"], user_id)
        busy.add(user_id)
        user_match[user_id] = gid

        await answer_cb(call.id, "Joined match!", show_alert=False)
        txt = (
            f"{game_pe(sess['game'])} <b>PvP Match Started!</b>\n"
            f"{mention(sess['ua'])} vs {mention(user_id)}\n"
            f"{pe('💰')} <b>Stake:</b> {usd(stake)} {pe('🪙')} | <b>First to:</b> {sess['target']}\n\n"
            f"{mention(sess['ua'])}, <b>your turn!</b>"
        )
        await edit_msg(chat_id, message_id, txt, markup=turn_kb(sess, is_round_start=True), owner_id=sess["ua"])
        return

    if data.startswith("roll:"):
        _, gid, order = data.split(":")
        sess = matches.get(gid)
        if not sess or sess.get("status") != "playing":
            return await answer_cb(call.id, "Game is not active.", show_alert=True)
        if order != "bot" and user_id != sess.get("turn_uid"):
            return await answer_cb(call.id, "It is not your turn!", show_alert=True)
        if order == "bot" and user_id != sess.get("ua"):
            return await answer_cb(call.id, "Only the player can trigger bot roll!", show_alert=True)
        await answer_cb(call.id, show_alert=False)
        asyncio.create_task(handle_roll_button(sess, user_id, order, reply_to_id=message_id))
        return

    if data.startswith("cashout:"):
        gid = data.split(":", 1)[1]
        sess = matches.get(gid)
        if not sess or sess.get("status") != "playing" or sess.get("type") != "bot":
            return await answer_cb(call.id, "Cashout not available.", show_alert=True)
        if user_id != sess.get("ua"):
            return await answer_cb(call.id, "Only the player can cash out!", show_alert=True)
        m = sess["match"]
        cash_amt = calc_cashout(sess["stake"], m.score[0], m.score[1], sess["target"])
        if cash_amt <= 0:
            return await answer_cb(call.id, "You must be ahead in points to cash out!", show_alert=True)
        await answer_cb(call.id, f"Cashed out {usd(cash_amt)} coins!", show_alert=False)
        await finish_match(sess, cash_amt, 0.0, cashed_out=True, reply_to_id=message_id)
        return


# ================= KEEP-ALIVE WEB SERVER & WEB APPS (VERIFY, PLINKO, MINES) =================
def _render_game_html(game_name: str, api_endpoint: str) -> str:
    is_plinko = (game_name == "Plinko")
    title = "PLINKO" if is_plinko else "MINES"
    accent = "#38bdf8" if is_plinko else "#22c55e"
    game_ui_html = (
        """
        <div class="controls">
          <label>Bet (Coins): <input id="bet" type="number" min="1" step="1" value="50" /></label>
          <label>Rows:
            <select id="rows">
              <option value="8">8</option>
              <option value="12" selected>12</option>
            </select>
          </label>
          <button class="btn" id="playBtn" onclick="dropBall()">Drop Ball</button>
        </div>
        <div class="board" id="board">
          <div id="ball">●</div>
          <div class="mults" id="mults"></div>
        </div>
        """
        if is_plinko
        else """
        <div class="controls">
          <label>Bet (Coins): <input id="bet" type="number" min="1" step="1" value="50" /></label>
          <label>Mines:
            <select id="minesCount">
              <option value="3" selected>3</option>
              <option value="5">5</option>
              <option value="8">8</option>
            </select>
          </label>
          <button class="btn" id="playBtn" onclick="startMines()">Start Round</button>
          <button class="btn cash" id="cashBtn" onclick="cashoutMines()" disabled>Cashout</button>
        </div>
        <div class="grid" id="grid"></div>
        """
    )
    game_js = (
        """
        const mults8 = [5.6, 2.1, 1.1, 0.5, 0.5, 1.1, 2.1, 5.6];
        const mults12 = [11, 4.2, 2.0, 1.3, 0.8, 0.4, 0.4, 0.8, 1.3, 2.0, 4.2, 11];
        function renderMults() {
          const rows = parseInt(document.getElementById('rows').value, 10);
          const arr = rows === 8 ? mults8 : mults12;
          const el = document.getElementById('mults');
          el.innerHTML = '';
          el.style.gridTemplateColumns = `repeat(${arr.length}, 1fr)`;
          arr.forEach(m => {
            const d = document.createElement('div');
            d.className = 'mult';
            d.textContent = m + 'x';
            el.appendChild(d);
          });
        }
        renderMults();
        document.getElementById('rows').addEventListener('change', renderMults);

        async function dropBall() {
          const bet = parseFloat(document.getElementById('bet').value);
          const rows = parseInt(document.getElementById('rows').value, 10);
          const st = document.getElementById('status');
          const btn = document.getElementById('playBtn');
          btn.disabled = true;
          st.textContent = 'Dropping ball...';
          try {
            const resp = await fetch('/api/game/plinko', {
              method: 'POST',
              headers: {'Content-Type': 'application/json'},
              body: JSON.stringify({ initData: tg.initData || '', bet, rows })
            });
            const data = await resp.json();
            if (!resp.ok || !data.ok) {
              st.textContent = data.error || 'Error playing Plinko.';
              btn.disabled = false;
              return;
            }
            const ball = document.getElementById('ball');
            const arr = rows === 8 ? mults8 : mults12;
            const slotIdx = Math.max(0, Math.min(arr.length - 1, data.slot));
            const pct = ((slotIdx + 0.5) / arr.length) * 100;
            ball.style.display = 'block';
            ball.style.top = '12px';
            ball.style.left = '50%';
            setTimeout(() => {
              ball.style.top = '225px';
              ball.style.left = `calc(${pct}% - 8px)`;
            }, 60);
            setTimeout(() => {
              document.getElementById('balVal').textContent = Number(data.coin_balance).toFixed(2);
              st.textContent = `Landed on ${data.multiplier}x! Payout: ${Number(data.payout).toFixed(2)} coins`;
              btn.disabled = false;
            }, 520);
          } catch (e) {
            st.textContent = 'Network error.';
            btn.disabled = false;
          }
        }
        """
        if is_plinko
        else """
        let roundId = null;
        let revealed = new Set();
        const gridEl = document.getElementById('grid');
        function buildGrid() {
          gridEl.innerHTML = '';
          for (let i = 0; i < 25; i++) {
            const tile = document.createElement('button');
            tile.className = 'tile';
            tile.textContent = '?';
            tile.onclick = () => pickTile(i, tile);
            gridEl.appendChild(tile);
          }
        }
        buildGrid();

        async function startMines() {
          const bet = parseFloat(document.getElementById('bet').value);
          const minesCount = parseInt(document.getElementById('minesCount').value, 10);
          const st = document.getElementById('status');
          revealed = new Set();
          buildGrid();
          st.textContent = 'Starting round...';
          const resp = await fetch('/api/game/mines', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({ action: 'start', initData: tg.initData || '', bet, mines: minesCount })
          });
          const data = await resp.json();
          if (!resp.ok || !data.ok) {
            st.textContent = data.error || 'Could not start round.';
            return;
          }
          roundId = data.round_id;
          document.getElementById('balVal').textContent = Number(data.coin_balance).toFixed(2);
          document.getElementById('cashBtn').disabled = false;
          st.textContent = 'Round active! Pick a safe tile.';
        }

        async function pickTile(idx, tileEl) {
          if (!roundId || revealed.has(idx)) return;
          const resp = await fetch('/api/game/mines', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({ action: 'pick', initData: tg.initData || '', round_id: roundId, tile: idx })
          });
          const data = await resp.json();
          if (!resp.ok || !data.ok) return;
          revealed.add(idx);
          document.getElementById('balVal').textContent = Number(data.coin_balance).toFixed(2);
          if (data.hit_mine) {
            tileEl.textContent = '💣';
            tileEl.classList.add('mine');
            roundId = null;
            document.getElementById('cashBtn').disabled = true;
            document.getElementById('status').textContent = 'Boom! You hit a mine.';
          } else {
            tileEl.textContent = '💎';
            tileEl.classList.add('gem');
            document.getElementById('status').textContent = `Safe! Multiplier: ${data.multiplier}x (Est: ${Number(data.potential).toFixed(2)})`;
          }
        }

        async function cashoutMines() {
          if (!roundId) return;
          const resp = await fetch('/api/game/mines', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({ action: 'cashout', initData: tg.initData || '', round_id: roundId })
          });
          const data = await resp.json();
          if (!resp.ok || !data.ok) return;
          roundId = null;
          document.getElementById('cashBtn').disabled = true;
          document.getElementById('balVal').textContent = Number(data.coin_balance).toFixed(2);
          document.getElementById('status').textContent = `Cashed out ${Number(data.payout).toFixed(2)} coins (${data.multiplier}x)!`;
        }
        """
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{title}</title>
  <script src="https://telegram.org/js/telegram-web-app.js"></script>
  <style>
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: #0f172a;
      color: #f8fafc;
      margin: 0;
      padding: 18px;
      display: flex;
      justify-content: center;
    }}
    .wrap {{
      width: 100%;
      max-width: 440px;
      background: #1e293b;
      border-radius: 16px;
      padding: 18px;
      box-shadow: 0 12px 32px rgba(0,0,0,0.45);
    }}
    .top {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 14px;
    }}
    .badge {{
      background: #0f172a;
      padding: 6px 12px;
      border-radius: 999px;
      font-size: 13px;
      font-weight: 600;
    }}
    .controls {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      align-items: center;
      margin-bottom: 14px;
    }}
    input, select {{
      background: #0f172a;
      color: #fff;
      border: 1px solid #334155;
      border-radius: 8px;
      padding: 7px 9px;
      font-size: 14px;
      width: 82px;
    }}
    .btn {{
      background: {accent};
      color: #09111e;
      border: none;
      border-radius: 10px;
      padding: 9px 14px;
      font-weight: 700;
      cursor: pointer;
    }}
    .btn.cash {{
      background: #eab308;
    }}
    .btn:disabled {{
      opacity: 0.45;
      cursor: not-allowed;
    }}
    .board {{
      position: relative;
      height: 270px;
      background: #0f172a;
      border-radius: 12px;
      overflow: hidden;
      border: 1px solid #334155;
    }}
    #ball {{
      display: none;
      position: absolute;
      font-size: 18px;
      color: #facc15;
      transition: top 0.45s ease-in, left 0.45s ease-out;
    }}
    .mults {{
      position: absolute;
      bottom: 8px;
      left: 8px;
      right: 8px;
      display: grid;
      gap: 4px;
    }}
    .mult {{
      background: #1e293b;
      border-radius: 6px;
      padding: 6px 2px;
      text-align: center;
      font-size: 11px;
      font-weight: 700;
    }}
    .grid {{
      display: grid;
      grid-template-columns: repeat(5, 1fr);
      gap: 8px;
    }}
    .tile {{
      height: 52px;
      border-radius: 10px;
      border: 1px solid #334155;
      background: #0f172a;
      color: #e2e8f0;
      font-size: 18px;
      font-weight: 700;
      cursor: pointer;
    }}
    .tile.gem {{
      background: #14532d;
      border-color: #22c55e;
    }}
    .tile.mine {{
      background: #7f1d1d;
      border-color: #ef4444;
    }}
    #status {{
      margin-top: 14px;
      text-align: center;
      font-size: 14px;
      color: #cbd5e1;
      min-height: 20px;
    }}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="top">
      <h2 style="margin:0;">{title}</h2>
      <div class="badge">🪙 <span id="balVal">0.00</span></div>
    </div>
    {game_ui_html}
    <div id="status">Ready to play!</div>
  </div>
  <script>
    const tg = window.Telegram.WebApp;
    tg.ready();
    tg.expand();
    const params = new URLSearchParams(window.location.search);
    const uidParam = params.get('uid');

    async function loadBal() {{
      try {{
        const q = tg.initData ? `?initData=${{encodeURIComponent(tg.initData)}}` : (uidParam ? `?uid=${{encodeURIComponent(uidParam)}}` : '');
        const r = await fetch('/api/user/balance' + q);
        const d = await r.json();
        if (d.ok) document.getElementById('balVal').textContent = Number(d.coin_balance).toFixed(2);
      }} catch (e) {{}}
    }}
    loadBal();
    {game_js}
  </script>
</body>
</html>"""


async def start_keepalive_server():
    async def health(request):
        return web.Response(text="OK", status=200)

    async def verify_app_page(request):
        uid = html.escape(request.query.get("uid", ""))
        page_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Account Verification</title>
  <script src="https://telegram.org/js/telegram-web-app.js"></script>
  <style>
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: #0f172a;
      color: #f8fafc;
      display: flex;
      align-items: center;
      justify-content: center;
      min-height: 100vh;
      margin: 0;
      padding: 20px;
      text-align: center;
    }}
    .card {{
      background: #1e293b;
      border-radius: 16px;
      padding: 28px 22px;
      max-width: 380px;
      width: 100%;
      box-shadow: 0 12px 30px rgba(0, 0, 0, 0.35);
    }}
    h2 {{ margin: 0 0 10px; font-size: 20px; }}
    p {{ margin: 0; color: #cbd5e1; font-size: 14px; line-height: 1.5; }}
    .ok {{ color: #4ade80; font-weight: 600; }}
    .err {{ color: #f87171; font-weight: 600; }}
  </style>
</head>
<body>
  <div class="card">
    <h2 id="title">Verifying Account...</h2>
    <p id="desc">Please wait a moment while your account is being verified automatically.</p>
  </div>
  <script>
    (async function() {{
      const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
      if (tg) {{
        tg.ready();
        tg.expand();
      }}
      const initData = tg ? (tg.initData || "") : "";
      const fallbackUid = (tg && tg.initDataUnsafe && tg.initDataUnsafe.user && tg.initDataUnsafe.user.id)
        ? tg.initDataUnsafe.user.id
        : "{uid}";
      try {{
        const resp = await fetch("/api/auto-verify", {{
          method: "POST",
          headers: {{ "Content-Type": "application/json" }},
          body: JSON.stringify({{ initData, uid: fallbackUid }})
        }});
        const data = await resp.json();
        const titleEl = document.getElementById("title");
        const descEl = document.getElementById("desc");
        if (resp.ok && data.ok) {{
          titleEl.innerHTML = '<span class="ok">Verified!</span>';
          descEl.textContent = "Your account is now verified. You can return to Telegram.";
          setTimeout(() => {{
            try {{ if (tg) tg.close(); }} catch (e) {{}}
          }}, 1200);
        }} else {{
          titleEl.innerHTML = '<span class="err">Verification Failed</span>';
          descEl.textContent = data.error || "Please open this page directly inside Telegram.";
        }}
      }} catch (err) {{
        document.getElementById("title").innerHTML = '<span class="err">Connection Error</span>';
        document.getElementById("desc").textContent = "Unable to verify right now. Please try again.";
      }}
    }})();
  </script>
</body>
</html>"""
        return web.Response(text=page_html, content_type="text/html")

    async def plinko_app_page(request):
        return web.Response(text=_render_game_html("Plinko", "/api/game/plinko"), content_type="text/html")

    async def mines_app_page(request):
        return web.Response(text=_render_game_html("Mines", "/api/game/mines"), content_type="text/html")

    async def _resolve_webapp_uid(request: web.Request, payload: dict | None = None) -> int | None:
        body = payload or {}
        init_data = (body.get("initData") or request.query.get("initData") or "").strip()
        raw_uid = body.get("uid") or request.query.get("uid")
        fb_uid = int(raw_uid) if raw_uid and str(raw_uid).isdigit() else None
        ok, uid, _ = verify_telegram_webapp_init_data(init_data, fallback_uid=fb_uid)
        if ok and uid:
            return uid
        return fb_uid

    async def api_user_balance(request: web.Request):
        uid = await _resolve_webapp_uid(request)
        if not uid:
            return web.json_response({"ok": False, "error": "Unauthorized"}, status=401)
        u = await get_or_create_user(uid)
        return web.json_response({"ok": True, "coin_balance": float(u.get("coin_balance", 0.0))})

    async def api_game_plinko(request: web.Request):
        try:
            payload = await request.json()
        except Exception:
            return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
        uid = await _resolve_webapp_uid(request, payload)
        if not uid:
            return web.json_response({"ok": False, "error": "Telegram verification failed."}, status=401)

        bet = round(float(payload.get("bet", 0)), 2)
        rows = 8 if int(payload.get("rows", 12)) == 8 else 12
        conf = await get_config()
        min_bet = float(conf.get("min_bet", 1.0))
        if bet < min_bet:
            return web.json_response({"ok": False, "error": f"Minimum bet is {usd(min_bet)} coins."}, status=400)

        u = await get_or_create_user(uid)
        bal = float(u.get("coin_balance", 0.0))
        if bal < bet:
            return web.json_response({"ok": False, "error": "Insufficient coin balance."}, status=400)

        await users_db.update_one({"user_id": uid}, {"$inc": {"coin_balance": -bet}})
        mults = [5.6, 2.1, 1.1, 0.5, 0.5, 1.1, 2.1, 5.6] if rows == 8 else [11, 4.2, 2.0, 1.3, 0.8, 0.4, 0.4, 0.8, 1.3, 2.0, 4.2, 11]
        weights = [1, 3, 7, 15, 15, 7, 3, 1] if rows == 8 else [1, 2, 4, 8, 14, 20, 20, 14, 8, 4, 2, 1]
        slot = random.choices(range(len(mults)), weights=weights, k=1)[0]
        mult = mults[slot]
        raw_payout = round(bet * mult, 2)
        payout = 0.0 if await is_bot_banned(uid) else raw_payout
        if payout > 0:
            await users_db.update_one({"user_id": uid}, {"$inc": {"coin_balance": payout}})
        await update_coin_stats(uid, bet, max(0.0, payout - bet))
        u_after = await get_or_create_user(uid)
        return web.json_response({
            "ok": True,
            "slot": slot,
            "multiplier": mult,
            "payout": payout,
            "coin_balance": float(u_after.get("coin_balance", 0.0))
        })

    async def api_game_mines(request: web.Request):
        try:
            payload = await request.json()
        except Exception:
            return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
        uid = await _resolve_webapp_uid(request, payload)
        if not uid:
            return web.json_response({"ok": False, "error": "Telegram verification failed."}, status=401)

        action = (payload.get("action") or "").strip()
        if action == "start":
            bet = round(float(payload.get("bet", 0)), 2)
            mines_cnt = int(payload.get("mines", 3))
            mines_cnt = max(1, min(12, mines_cnt))
            conf = await get_config()
            min_bet = float(conf.get("min_bet", 1.0))
            if bet < min_bet:
                return web.json_response({"ok": False, "error": f"Minimum bet is {usd(min_bet)} coins."}, status=400)
            u = await get_or_create_user(uid)
            if float(u.get("coin_balance", 0.0)) < bet:
                return web.json_response({"ok": False, "error": "Insufficient coin balance."}, status=400)
            await users_db.update_one({"user_id": uid}, {"$inc": {"coin_balance": -bet}})
            mine_positions = set(random.sample(range(25), mines_cnt))
            round_id = f"mines_{uid}_{int(time.time() * 1000)}"
            active_webapp_sessions[round_id] = {
                "uid": uid,
                "bet": bet,
                "mines": mine_positions,
                "safe_picks": 0,
                "ts": time.time(),
            }
            u_after = await get_or_create_user(uid)
            return web.json_response({
                "ok": True,
                "round_id": round_id,
                "coin_balance": float(u_after.get("coin_balance", 0.0))
            })

        round_id = (payload.get("round_id") or "").strip()
        sess = active_webapp_sessions.get(round_id)
        if not sess or sess.get("uid") != uid:
            return web.json_response({"ok": False, "error": "Invalid or expired round."}, status=400)

        if action == "pick":
            tile = int(payload.get("tile", -1))
            if tile < 0 or tile >= 25:
                return web.json_response({"ok": False, "error": "Invalid tile."}, status=400)
            if tile in sess["mines"]:
                active_webapp_sessions.pop(round_id, None)
                await update_coin_stats(uid, sess["bet"], 0.0)
                u_after = await get_or_create_user(uid)
                return web.json_response({
                    "ok": True,
                    "hit_mine": True,
                    "coin_balance": float(u_after.get("coin_balance", 0.0))
                })
            sess["safe_picks"] += 1
            m_cnt = len(sess["mines"])
            mult = round((25.0 / max(1, 25 - m_cnt)) ** sess["safe_picks"] * 0.95, 2)
            potential = round(sess["bet"] * mult, 2)
            u_after = await get_or_create_user(uid)
            return web.json_response({
                "ok": True,
                "hit_mine": False,
                "multiplier": mult,
                "potential": potential,
                "coin_balance": float(u_after.get("coin_balance", 0.0))
            })

        if action == "cashout":
            active_webapp_sessions.pop(round_id, None)
            m_cnt = len(sess["mines"])
            picks = sess["safe_picks"]
            mult = round((25.0 / max(1, 25 - m_cnt)) ** picks * 0.95, 2) if picks > 0 else 1.0
            raw_payout = round(sess["bet"] * mult, 2)
            payout = 0.0 if await is_bot_banned(uid) else raw_payout
            if payout > 0:
                await users_db.update_one({"user_id": uid}, {"$inc": {"coin_balance": payout}})
            await update_coin_stats(uid, sess["bet"], max(0.0, payout - sess["bet"]))
            u_after = await get_or_create_user(uid)
            return web.json_response({
                "ok": True,
                "payout": payout,
                "multiplier": mult,
                "coin_balance": float(u_after.get("coin_balance", 0.0))
            })

        return web.json_response({"ok": False, "error": "Unknown action."}, status=400)

    async def api_auto_verify(request: web.Request):
        try:
            payload = await request.json()
        except Exception:
            return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)

        init_data = (payload.get("initData") or "").strip()
        raw_uid = payload.get("uid")
        fallback_uid = None
        if raw_uid is not None and str(raw_uid).strip().isdigit():
            fallback_uid = int(str(raw_uid).strip())

        is_valid, uid, u_obj = verify_telegram_webapp_init_data(init_data, fallback_uid=fallback_uid)
        if not is_valid or not uid:
            if fallback_uid and not init_data:
                uid = fallback_uid
                u_obj = {}
            else:
                return web.json_response({"ok": False, "error": "Telegram verification failed. Open inside Telegram."}, status=401)

        ip_addr = get_client_ip(request)
        existing_doc = await users_db.find_one({"user_id": uid}) or {}
        already_verified = bool(existing_doc.get("ip_verified") is True or existing_doc.get("verified") is True)

        alt_docs = []
        if not already_verified and ip_addr and ip_addr != "unknown":
            alt_docs = await users_db.find(
                {"user_id": {"$ne": uid}, "last_ip": ip_addr},
                {"user_id": 1, "name": 1, "last_ip": 1}
            ).to_list(length=25)

        extra_set = {"last_ip": ip_addr} if ip_addr and ip_addr != "unknown" else {}
        if u_obj.get("first_name"):
            nm = u_obj["first_name"] + (f" {u_obj['last_name']}" if u_obj.get("last_name") else "")
            extra_set["name"] = nm

        await mark_user_permanently_verified(uid, extra_set=extra_set)

        if not already_verified and alt_docs:
            asyncio.create_task(alert_admins_alt_ip(uid, u_obj, ip_addr, alt_docs))

        return web.json_response({"ok": True, "verified": True, "uid": uid})

    server = web.Application()
    server.router.add_get("/", health)
    server.router.add_get("/health", health)
    server.router.add_get("/verify-app", verify_app_page)
    server.router.add_get("/plinko-app", plinko_app_page)
    server.router.add_get("/mines-app", mines_app_page)
    server.router.add_get("/api/user/balance", api_user_balance)
    server.router.add_post("/api/game/plinko", api_game_plinko)
    server.router.add_post("/api/game/mines", api_game_mines)
    server.router.add_post("/api/auto-verify", api_auto_verify)
    runner = web.AppRunner(server)
    await runner.setup()
    port = int(os.environ.get("PORT", 8080))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    print(f"🌐 Keep-alive & WebApp server listening on port {port}")


# ================= MAIN STARTUP =================
async def main():
    await start_keepalive_server()
    await app.start()
    try:
        me = await app.get_me()
        globals()["BOT_USERNAME"] = me.username or ""
        globals()["BOT_ID"] = me.id or 0
        print(f"🤖 Bot Started: @{BOT_USERNAME} (ID: {BOT_ID})")
    except Exception as e:
        print(f"[get_me error]: {e}")

    asyncio.create_task(sync_existing_group_members_to_db(app))
    asyncio.create_task(sweeper())
    asyncio.create_task(weekly_race_timer_task())
    asyncio.create_task(weekly_refferal_race_timer_task())
    asyncio.create_task(background_verification_check())
    asyncio.create_task(daily_duo_payout_task())

    active_gws = await giveaways_db.find({"status": "active"}).to_list(length=None)
    for g in active_gws:
        start_giveaway_countdown(g["_id"])

    await idle()
    if HTTP_SESSION and not HTTP_SESSION.closed:
        await HTTP_SESSION.close()
    await app.stop()


if __name__ == "__main__":
    try:
        loop.run_until_complete(main())
    except KeyboardInterrupt:
        print("Bot stopped.")

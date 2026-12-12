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
    """Once verified in DB (ip_verified=True or verified=True), never prompt again."""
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
        "user_id": user_id, "balance": 0.0, "coin_balance": 0.0,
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
    # Strictly one-time: if already verified in DB, never send verification prompt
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
        "help": f"{pe('✏️')} <b>Available Commands:</b>\n/start - Open Menu\n/lang - Change Language\n/verify - Verify profile\n/affiliate - Get referral link\n/leaderboard - View Activity\n/bal - Check balance\n/bonus - Claim free coins\n/tip - Tip coins to a user\n/bj - Play Blackjack\n/support - Contact support\n/close - Close active ticket\n/profile - View Stats",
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
        "help": f"{pe('✏️')} <b>Available Commands:</b>\n/start - Open Menu\n/lang - Change Language\n/verify - Verify profile\n/affiliate - Get referral link\n/leaderboard - View Activity\n/bal - Check balance\n/bonus - Claim free coins\n/tip - Tip coins to a user\n/bj - Play Blackjack\n/support - Contact support\n/close - Close active ticket\n/profile - View Stats",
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
            "user_id": user_id, "balance": 0.0, "coin_balance": 0.0, "bio_link": None,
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
            # Monthly turnover fallback: if monthly field exists use it, else coin_wagered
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


async def generate_new_leaderboard(metric="message"):
    return await generate_scoped_leaderboard("all", metric)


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
                            "balance": 0.0, "coin_balance": 0.0, "bio_link": None,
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


async def _fetch_banner_file_id(client: Client, peer_id) -> str | None:
    try:
        async for photo in client.get_chat_photos(peer_id, limit=1):
            if getattr(photo, "file_id", None):
                return photo.file_id
    except Exception:
        pass
    return None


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
    """Keep verified users marked as verified in DB once verified."""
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
    coin_wagered = float(u.get("coin_wagered", 0.0))
    coin_won = float(u.get("coin_won", 0.0))
    withdrawn = float(u.get("total_withdrawn", 0.0))
    today_str = str(datetime.date.today())
    daily_wagered = float(u.get("daily_coin_wagered", 0.0)) if u.get("last_wager_date") == today_str else 0.0
    text = (
        f"{pe('👤')} <b>Profile: {mention(uid, target.first_name)}</b>\n\n"
        f"{pe('🪙')} <b>Coin Balance:</b> {usd(coin_bal)}\n"
        f"{pe('💰')} <b>Real Balance (Withdrawals):</b> {usd(bal)}\n\n"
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
        f"{pe('💸')} <b>Real Balance:</b> {float(user.get('balance', 0.0)):,.2f} (Withdraw Only)"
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
                if sess.get("status") == "playing":
                    await evaluate_round(sess, reply_to_id=message.id)
                sess["rolling"] = False
        else:
            if uid == sess["ua"]:
                async with sess["lock"]:
                    if sess.get("status") != "playing":
                        return
                    sess["turn_uid"] = sess["ub"]
                    sess["last_action"] = time.time()
                    sess["rolling"] = False
                    sent = await send_msg(chat_id, f"{mention(sess['ub'])}, <b>your turn!</b> {game_pe(sess['game'])}", markup=turn_kb(sess), owner_id=sess["ub"], reply_to=message.id)
                    sess["prompt_msg_id"] = sent["message_id"] if sent else 0
            else:
                async with sess["lock"]:
                    if sess.get("status") == "playing":
                        await evaluate_round(sess, reply_to_id=message.id)
                    sess["rolling"] = False
    except Exception as e:
        print(f"[on_dice_received error] uid={uid}: {e}")
        sess["rolling"] = False


# ================= BACKGROUND TRACKERS =================
@app.on_chat_join_request()
async def handle_join_request(client: Client, request: ChatJoinRequest):
    user_id = request.from_user.id
    chat_id = request.chat.id
    user = request.from_user
    if user.is_bot or getattr(user, "is_fake", False) or getattr(user, "is_scam", False) or getattr(user, "is_restricted", False):
        try:
            await client.decline_chat_join_request(chat_id, user_id)
        except Exception:
            pass
        return

    existing_user = await get_or_create_user(user_id, user)
    already_tracked_in_aff = await users_db.find_one({
        "$or": [
            {"affiliates": user_id},
            {"left_affiliates": user_id},
            {"fake_affiliates": user_id}
        ]
    }) is not None
    currently_in_chat = await _check_single_chat_membership(client, chat_id, user_id)

    if currently_in_chat or bool(existing_user.get("ever_joined_group", False)) or already_tracked_in_aff:
        await users_db.update_one({"user_id": user_id}, {"$set": {"ever_joined_group": True}}, upsert=True)
        try:
            await client.approve_chat_join_request(chat_id, user_id)
        except Exception:
            pass
        return

    inviter_id = None
    if request.invite_link and request.invite_link.name and request.invite_link.name.startswith("Affiliate_"):
        try:
            inviter_id = int(request.invite_link.name.split("_")[1])
        except Exception:
            inviter_id = None

    try:
        await client.approve_chat_join_request(chat_id, user_id)
    except Exception:
        return

    await mute_user_in_group(client, chat_id, user_id)

    pending_join_requests[user_id] = {
        "chat_id": chat_id,
        "inviter_id": inviter_id,
        "ts": time.time()
    }

    u_mention = mention(user_id, user.first_name)
    group_prompt_text = (
        f"{pe('🛡')} {u_mention}, Your join request has been accepted.\n"
        f"You cannot send messages to the group right now. Click the button below to send a message."
    )
    group_prompt_kb = kb([("Confirm & Unmute", f"req_confirm_{user_id}", "success", "✅")])
    await send_msg(chat_id, group_prompt_text, markup=group_prompt_kb, owner_id=user_id)

    safe_u_name = html.escape(f"{user.first_name or ''} {user.last_name or ''}".strip() or "User")
    dm_text = (
        f"{pe('🛡')} <b>Welcome @{html.escape(user.username) if user.username else safe_u_name} to @redcube!</b>\n\n"
        f"Please click <b>Confirm & Unmute</b> below to enable messaging in the group."
    )
    dm_kb = kb([("Confirm & Unmute", f"req_confirm_{user_id}", "success", "✅")])
    try:
        await send_msg(user_id, dm_text, markup=dm_kb, owner_id=user_id)
    except Exception:
        pass


@app.on_message(filters.left_chat_member & filters.chat(TRACK_GROUP_ID))
async def handle_member_leave(client: Client, message: Message):
    if not message.left_chat_member:
        return
    left_user_id = message.left_chat_member.id
    await users_db.update_one({"user_id": left_user_id}, {"$set": {"ever_joined_group": True}}, upsert=True)
    inviter = await users_db.find_one({"affiliates": left_user_id})
    if inviter:
        inviter_id = inviter["user_id"]
        inc_update = {"$pull": {"affiliates": left_user_id}, "$addToSet": {"left_affiliates": left_user_id}}
        if not await is_bot_banned(inviter_id):
            inc_update["$inc"] = {"balance": -0.03}
        await users_db.update_one({"user_id": inviter_id}, inc_update)


def contains_russian(text: str) -> bool:
    if not text:
        return False
    return bool(re.search(r"[А-яЁё]", text))


@app.on_message(filters.group & ~filters.service, group=1)
async def group_activity_tracker(client: Client, message: Message):
    if not message.from_user or message.from_user.is_bot:
        return
    if not await is_group_authorized(message.chat.id):
        return

    user_id = message.from_user.id
    full_name = message.from_user.first_name or "User"
    if message.from_user.last_name:
        full_name += f" {message.from_user.last_name}"

    txt = message.text or message.caption or ""
    if txt.startswith("/"):
        return

    if contains_russian(txt):
        try:
            await message.delete()
            await client.ban_chat_member(message.chat.id, user_id)
        except Exception:
            pass
        return
    name_lower = full_name.lower()
    check_name = name_lower.replace(REQUIRED_USERNAME_TAG.lower(), "")
    has_promo = "@" in check_name or any(promo.lower() in check_name for promo in BANNED_PROMOS)
    if has_promo:
        try:
            await message.delete()
            warning = await message.reply_text(f"{pe('⚠️')} <a href='tg://user?id={user_id}'>{html.escape(full_name)}</a>, please remove the <b>@ username</b> or promo from your profile name to send messages here. {pe('🛡')}")
            await asyncio.sleep(5)
            await warning.delete()
        except Exception:
            pass
        return

    today = str(datetime.date.today())
    try:
        await users_db.update_one({"user_id": user_id}, {"$set": {"name": full_name, "ever_joined_group": True}}, upsert=True)
        await activity_db.update_one(
            {"user_id": user_id, "group_id": message.chat.id, "date": today},
            {"$inc": {"message_count": 1}}, upsert=True
        )
    except Exception:
        pass


# ================= RAIN & ADMIN COMMANDS =================
@app.on_message(filters.command("rain") & filters.group)
async def rain_cmd(client: Client, message: Message):
    if not await enforce_auto_verify(client, message):
        return
    if not await is_group_authorized(message.chat.id):
        return
    try:
        parts = message.text.split()
        if len(parts) != 6:
            raise ValueError("Invalid argument count")
        winners_count = int(parts[1])
        total_amount = float(parts[2])
        min_msgs = int(parts[3])
        min_turnover = float(parts[4])
        time_str = parts[5].lower()
        if winners_count <= 0 or total_amount < 5.0:
            return await message.reply_text(f"{pe('❌')} <b>Minimum rain amount is $5.00 and winners must be at least 1.</b>")

        duration_secs = 0.0
        if "h" in time_str:
            duration_secs = float(time_str.replace("h", "")) * 3600
        elif "m" in time_str:
            duration_secs = float(time_str.replace("m", "")) * 60
        else:
            duration_secs = float(time_str) * 60

        uid = message.from_user.id
        u_doc = await get_or_create_user(uid, message.from_user)
        bal = float(u_doc.get("balance", 0.0))
        if bal < total_amount:
            return await send_msg(message.chat.id, f"{pe('❌')} <b>Insufficient balance</b> to start rain of {usd(total_amount)}. Real balance {usd(bal)}.", reply_to=message.id)

        await users_db.update_one({"user_id": uid}, {"$inc": {"balance": -total_amount}})

        end_time = time.time() + duration_secs
        event_id = str(random.randint(100000, 999999))
        await rain_db.insert_one({
            "_id": event_id, "chat_id": message.chat.id, "winners_count": winners_count,
            "total_amount": total_amount, "min_msgs": min_msgs, "min_turnover": min_turnover,
            "end_time": end_time, "participants": [], "host_id": uid
        })
        host_mention = mention(uid, message.from_user.first_name)
        text = f"{pe('🌧')} <b>RAIN EVENT!</b> {pe('⛈')}\n{pe('👤')} <b>Host:</b> {host_mention}\n\n{pe('🌩')} <b>Total Prize:</b> {usd(total_amount)}\n{pe('🏆')} <b>Winners:</b> {winners_count}\n{pe('✏️')} <b>Required Activity:</b> {min_msgs} daily messages in this group.\n{pe('🔄')} <b>Min Daily Coin Turnover:</b> {usd(min_turnover)}\n\n{pe('👥')} <b>Participants:</b> 0\n{pe('⏱')} <b>Ends In:</b> {time_str}"
        markup = kb([("Participate", f"rain_join_{event_id}", "success", "☔")])
        sent = await send_msg(message.chat.id, text, markup=markup, reply_to=message.id)
        if not sent:
            await users_db.update_one({"user_id": uid}, {"$inc": {"balance": total_amount}})
            return
        try:
            await tg("pinChatMessage", retries=0, chat_id=message.chat.id, message_id=sent["message_id"], disable_notification=True)
        except Exception:
            pass
        asyncio.create_task(rain_timer_task(message.chat.id, sent["message_id"], event_id, end_time, total_amount, winners_count, min_msgs, min_turnover))
    except Exception:
        await message.reply_text("Usage: /rain [winners] [total_amount] [min_daily_msgs] [min_daily_coin_wager] [time(h/m)]\nMinimum amount: $5.00\nExample: `/rain 1 100 100 200 2h`")


@app.on_message(filters.command("resetbal"))
async def resetbal_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    target_id, safe_name = await resolve_target_user(message, arg_index=1)
    if not target_id:
        return await send_msg(message.chat.id, f"{pe('⚠️')} Usage: Reply to user or <code>/resetbal [username/id]</code>", reply_to=message.id)
    await get_or_create_user(target_id)
    await users_db.update_one({"user_id": target_id}, {"$set": {"coin_balance": 0.0}})
    await send_msg(message.chat.id, f"{pe('✅')} <a href='tg://user?id={target_id}'>{safe_name}</a> (<code>{target_id}</code>) Coin balance reset, <b>0.00</b> new balance.", reply_to=message.id)


@app.on_message(filters.command("depo"))
async def depo_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    if len(message.command) < 2:
        return await send_msg(message.chat.id, "Usage: <code>/depo 5$ @user</code> or <code>/depo 500 coins @user</code> (use by reply)", reply_to=message.id)

    raw_first = message.command[1].strip().lower()
    is_real_usd = False
    amt_str = raw_first
    target_arg_idx = 2

    if "$" in raw_first:
        is_real_usd = True
        amt_str = raw_first.replace("$", "").strip()
    elif len(message.command) > 2 and message.command[2].strip().lower() in ["$", "usd", "coins", "coin"]:
        unit = message.command[2].strip().lower()
        if unit in ["$", "usd"]:
            is_real_usd = True
        target_arg_idx = 3

    try:
        amount = round(float(amt_str), 2)
    except ValueError:
        return await send_msg(message.chat.id, f"{pe('❌')} <b>Invalid amount!</b> Example: <code>/depo 5$ @user</code> or <code>/depo 500 coins @user</code>", reply_to=message.id)

    if amount <= 0:
        return await send_msg(message.chat.id, f"{pe('⚠️')} <b>Amount must be greater than 0.</b>", reply_to=message.id)

    target_id, safe_name = await resolve_target_user(message, arg_index=target_arg_idx)
    if not target_id:
        return await send_msg(message.chat.id, f"{pe('⚠️')} <b>Reply to user or provide username/user ID.</b>", reply_to=message.id)

    await get_or_create_user(target_id)
    if await is_bot_banned(target_id):
        return await send_msg(
            message.chat.id,
            f"{pe('⚠️')} <b>No reward credited:</b> <a href='tg://user?id={target_id}'>{safe_name}</a> (<code>{target_id}</code>) is bot-banned (cannot receive rewards).",
            reply_to=message.id
        )

    if is_real_usd:
        await users_db.update_one({"user_id": target_id}, {"$inc": {"balance": amount, "total_deposited": amount}})
        await send_msg(
            message.chat.id,
            f"{pe('✅')} <b>Real Balance Deposited!</b>\n\n{pe('👤')} <b>User:</b> <a href='tg://user?id={target_id}'>{safe_name}</a> (<code>{target_id}</code>)\n{pe('💵')} <b>Added:</b> ${usd(amount)}",
            reply_to=message.id
        )
    else:
        await users_db.update_one({"user_id": target_id}, {"$inc": {"coin_balance": amount}})
        await send_msg(
            message.chat.id,
            f"{pe('✅')} <b>Coins Deposited!</b>\n\n{pe('👤')} <b>User:</b> <a href='tg://user?id={target_id}'>{safe_name}</a> (<code>{target_id}</code>)\n{pe('🪙')} <b>Added:</b> {usd(amount)} Coins",
            reply_to=message.id
        )


@app.on_message(filters.command("adminhelp") & filters.private)
async def adminhelp_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    text = (
        f"{pe('🛡')} <b>ADMIN COMMANDS MENU</b>\n\n"
        "🔸 `/sendverify` - Send verification prompt with Web App button to unverified users\n"
        "🔸 `/botban [username/id]` - Restrict user from receiving rewards (can still play)\n"
        "🔸 `/botunban [username/id]` - Remove reward restriction from user\n"
        "🔸 `/unmuteall [chat_id]` - Unmute tracked/known group members\n"
        "🔸 `/giveawayref [name]` - Create personal referral link for active giveaway\n"
        "🔸 `/giveawaycheck [name]` - Check entries via giveaway referral link\n"
        "🔸 `/redraw` - Draw daily winners (Activity weighted)\n"
        "🔸 `/toggledraw` - Enable/Disable Draw feature\n"
        "🔸 `/drawsettings [count] [amount]` - Set daily winners and prize amount\n"
        "🔸 `/addadmin [user_id]` - Add new admin\n"
        "🔸 `/removeadmin [user_id]` - Remove admin\n"
        "🔸 `/adminlist` - View all admins\n"
        "🔸 `/setprice [members] [amount]` - Update affiliate referral price\n"
        "🔸 `/togglewithdraw` - Turn withdrawals ON/OFF\n"
        "🔸 `/toggleaffiliate` - Turn affiliate system ON/OFF\n"
        "🔸 `/revokeall` - Clear existing affiliate links for all users\n"
        "🔸 `/withdrawupdate [amount]` - Set minimum withdrawal limit\n"
        "🔸 `/broadcast` - Reply to any msg to send to all users\n"
        "🔸 `/check [username/id]` - Check specific user's activity\n"
        "🔸 `/report [username/id]` - Full user report + linked alts\n"
        "🔸 `/reportbot` - Full bot statistics report\n"
        "🔸 `/coinsreport` - Top 20 coin balances\n"
        "🔸 `/balancereport` - Top 20 real balances\n"
        "🔸 `/resetamount [amount] [username/id]` - Reset user real balance\n"
        "🔸 `/giveaway` - Open giveaway manager in DM\n"
        "🔸 `/affiliatecheck [username/id]` - Check user affiliate details\n"
        "🔸 `/depo [amount] [username/id]` - Deposit real ($) or coins\n"
        "🔸 `/resetbal [username/id]` - Reset user coin balance to 0\n"
        "🔸 `/addreffer [amount] [username/id]` - Add referrals to referral race\n"
        "🔸 `/race on` / `/race off` - Turn weekly coin race on/off\n"
        "🔸 `/refferal on` / `/refferal off` - Turn weekly referral race on/off\n"
        "🔸 `/rain [wins] [amt] [daily_msgs] [min_daily_coin_wager] [time]` - Start group rain (min $5)\n"
        "🔸 `/access` (in a group) - Authorize group for Leaderboard & Games\n"
        "🔸 `/revoke` (in a group) - Remove group authorization\n"
    )
    await send_msg(message.chat.id, text, reply_to=message.id)


@app.on_message(filters.command("revokeall"))
async def revokeall_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    result = await users_db.update_many(
        {"affiliate_link": {"$exists": True}},
        {"$unset": {"affiliate_link": ""}}
    )
    await send_msg(message.chat.id, f"{pe('✅')} <b>All affiliate links revoked!</b>\n{result.modified_count} users will get a fresh link next time they use /affiliate.", reply_to=message.id)


@app.on_message(filters.command("toggleaffiliate"))
async def toggleaffiliate_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    conf = await get_config()
    new_state = not conf.get("affiliate_enabled", True)
    await config_db.update_one({"_id": "settings"}, {"$set": {"affiliate_enabled": new_state}}, upsert=True)
    CONFIG_CACHE["time"] = 0
    await send_msg(message.chat.id, f"{pe('✏️')} Affiliate System is now <b>{'ENABLED' if new_state else 'DISABLED'}</b>.", reply_to=message.id)


@app.on_message(filters.command("withdrawupdate"))
async def withdrawupdate_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    try:
        parts = message.text.split()
        new_min = float(parts[1])
        await config_db.update_one({"_id": "settings"}, {"$set": {"min_withdrawal": new_min}}, upsert=True)
        CONFIG_CACHE["time"] = 0
        await send_msg(message.chat.id, f"{pe('✅')} Minimum withdrawal limit successfully updated to <b>${new_min}</b>.", reply_to=message.id)
    except Exception:
        await send_msg(message.chat.id, "Usage: /withdrawupdate [amount]\nExample: `/withdrawupdate 10`", reply_to=message.id)


@app.on_message(filters.command("toggledraw"))
async def toggledraw_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    conf = await get_config()
    new_state = not conf.get("draw_enabled", True)
    await config_db.update_one({"_id": "settings"}, {"$set": {"draw_enabled": new_state}}, upsert=True)
    CONFIG_CACHE["time"] = 0
    await send_msg(message.chat.id, f"{pe('✅')} Draw is now <b>{'ENABLED' if new_state else 'DISABLED'}</b>.", reply_to=message.id)


@app.on_message(filters.command("drawsettings"))
async def drawsettings_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    try:
        parts = message.text.split()
        count = int(parts[1])
        amount = float(parts[2])
        await config_db.update_one({"_id": "settings"}, {"$set": {"draw_winners_count": count, "draw_amount": amount}}, upsert=True)
        await send_msg(message.chat.id, f"{pe('✅')} <b>Draw Settings Updated!</b>\nWinners per draw: {count}\nAmount per winner: ${amount}", reply_to=message.id)
    except Exception:
        await send_msg(message.chat.id, "Usage: /drawsettings [number_of_winners] [amount_per_winner]\nExample: `/drawsettings 10 2.5`", reply_to=message.id)


@app.on_message(filters.command("redraw"))
async def redraw_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    conf = await get_config()
    win_count = conf.get("draw_winners_count", 10)
    win_amt = conf.get("draw_amount", 2.0)
    users = await users_db.find({"verified": True, "won_draw": {"$ne": True}}).to_list(length=None)
    if len(users) < win_count:
        await users_db.update_many({"verified": True}, {"$set": {"won_draw": False}})
        users = await users_db.find({"verified": True, "won_draw": {"$ne": True}}).to_list(length=None)
    if not users:
        return await send_msg(message.chat.id, f"{pe('❌')} No verified users available to draw.", reply_to=message.id)

    today = str(datetime.date.today() - datetime.timedelta(days=7))
    activity = await activity_db.aggregate([
        {"$match": {"date": {"$gte": today}}},
        {"$group": {"_id": "$user_id", "total": {"$sum": "$message_count"}}}
    ]).to_list(length=None)
    act_dict = {a["_id"]: a["total"] for a in activity}
    population, weights = [], []
    for u in users:
        population.append(u)
        weights.append(1 + act_dict.get(u["user_id"], 0))
    valid_winners = []
    while len(valid_winners) < win_count and population:
        winner = random.choices(population, weights=weights, k=1)[0]
        idx = population.index(winner)
        population.pop(idx)
        weights.pop(idx)
        try:
            chat_info = await asyncio.wait_for(app.get_chat(winner["user_id"]), timeout=4)
            full_name = f"{chat_info.first_name or ''} {chat_info.last_name or ''}".lower()
            name_ok = REQUIRED_USERNAME_TAG.lower() in full_name
            bio_link = (winner.get("bio_link") or "").strip()
            bio_ok = bool(bio_link and bio_link in (chat_info.bio or ""))
            if name_ok and bio_ok:
                valid_winners.append(winner)
                await users_db.update_one({"user_id": winner["user_id"]}, {"$set": {"won_draw": True}})
                if not await is_bot_banned(winner["user_id"]):
                    await users_db.update_one({"user_id": winner["user_id"]}, {"$inc": {"balance": win_amt}})
            else:
                await users_db.update_one({"user_id": winner["user_id"]}, {"$set": {"verified": False}})
        except Exception:
            pass
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    winner_ids = [w["user_id"] for w in valid_winners]
    await config_db.update_one({"_id": "latest_draw"}, {"$set": {
        "time": now_str, "total": len(users), "winners": winner_ids, "amount": win_amt
    }}, upsert=True)
    w_names_txt = ""
    for idx, w in enumerate(valid_winners, 1):
        real_n = await fetch_real_name(w["user_id"], w.get("name"))
        banned_note = " <i>(No reward - Bot Banned)</i>" if await is_bot_banned(w["user_id"]) else ""
        w_names_txt += f"{idx}. {html.escape(real_n)}{banned_note}\n"
    await send_msg(message.chat.id, f"{pe('🎉')} <b>Draw Complete!</b>\n{len(valid_winners)} winners selected (Activity-weighted).\n\n<b>Winners:</b>\n{w_names_txt or 'None'}", disable_web_page_preview=True, reply_to=message.id)


@app.on_message(filters.command("addadmin"))
async def addadmin_cmd(client: Client, message: Message):
    if not message.from_user or message.from_user.id != OWNER_ID:
        return
    try:
        new_id = int(message.command[1])
        await admins_db.update_one({"user_id": new_id}, {"$set": {"user_id": new_id}}, upsert=True)
        ADMIN_CACHE["time"] = 0
        await send_msg(message.chat.id, f"{pe('✅')} User <code>{new_id}</code> added as Admin.", reply_to=message.id)
    except Exception:
        await send_msg(message.chat.id, "Usage: /addadmin [user_id]", reply_to=message.id)


@app.on_message(filters.command("removeadmin"))
async def removeadmin_cmd(client: Client, message: Message):
    if not message.from_user or message.from_user.id != OWNER_ID:
        return
    try:
        rem_id = int(message.command[1])
        if rem_id == OWNER_ID:
            return await send_msg(message.chat.id, f"{pe('❌')} Cannot remove owner.", reply_to=message.id)
        await admins_db.delete_one({"user_id": rem_id})
        ADMIN_CACHE["time"] = 0
        await send_msg(message.chat.id, f"{pe('✅')} User <code>{rem_id}</code> removed from Admin.", reply_to=message.id)
    except Exception:
        await send_msg(message.chat.id, "Usage: /removeadmin [user_id]", reply_to=message.id)


@app.on_message(filters.command("adminlist"))
async def adminlist_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    admins = await admins_db.find().to_list(100)
    text = f"{pe('🛡')} <b>Bot Admins:</b>\n• Owner: <code>{OWNER_ID}</code>\n"
    for a in admins:
        if a["user_id"] != OWNER_ID:
            text += f"• Admin: <code>{a['user_id']}</code>\n"
    await send_msg(message.chat.id, text, reply_to=message.id)


@app.on_message(filters.command("setprice"))
async def setprice_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    try:
        parts = message.text.split()
        req = int(parts[1])
        reward = float(parts[2])
        await config_db.update_one({"_id": "settings"}, {"$set": {"affiliate_req": req, "affiliate_reward": reward}}, upsert=True)
        await send_msg(message.chat.id, f"{pe('✅')} Affiliate reward updated: <b>${reward}</b> for every <b>{req}</b> valid members.", reply_to=message.id)
    except Exception:
        await send_msg(message.chat.id, "Usage: /setprice [members_req] [reward_amount]", reply_to=message.id)


@app.on_message(filters.command("togglewithdraw"))
async def togglewithdraw_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    conf = await get_config()
    new_state = not conf.get("withdrawal_enabled", True)
    await config_db.update_one({"_id": "settings"}, {"$set": {"withdrawal_enabled": new_state}}, upsert=True)
    CONFIG_CACHE["time"] = 0
    await send_msg(message.chat.id, f"{pe('✅')} Withdrawals are now <b>{'ENABLED' if new_state else 'DISABLED'}</b>.", reply_to=message.id)


@app.on_message(filters.command("broadcast") & filters.private)
async def broadcast_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    if not message.reply_to_message:
        return await send_msg(message.chat.id, f"{pe('⚠️')} Reply to a message to broadcast.", reply_to=message.id)
    users = await users_db.find().to_list(length=None)
    count = 0
    for u in users:
        try:
            await message.reply_to_message.copy(u["user_id"])
            count += 1
            await asyncio.sleep(0.05)
        except Exception:
            pass
    await send_msg(message.chat.id, f"{pe('✅')} Broadcast sent to {count} users.", reply_to=message.id)


@app.on_message(filters.command("check"))
async def check_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    if len(message.command) < 2:
        return await send_msg(message.chat.id, "Usage: /check [username/user_id]", reply_to=message.id)
    target = message.command[1]
    try:
        user_info = await asyncio.wait_for(app.get_users(target), timeout=3)
        user_id = user_info.id
        safe_name = html.escape(user_info.first_name or "User")
    except Exception:
        try:
            user_id = int(target)
            doc = await users_db.find_one({"user_id": user_id})
            safe_name = html.escape(doc.get("name", "User")) if doc else "User"
        except Exception:
            return await send_msg(message.chat.id, f"{pe('❌')} User not found.", reply_to=message.id)
    today = str(datetime.date.today())
    week = str(datetime.date.today() - datetime.timedelta(days=7))
    month = str(datetime.date.today() - datetime.timedelta(days=30))
    daily_act = await activity_db.aggregate([{"$match": {"user_id": user_id, "date": today}}, {"$group": {"_id": None, "total": {"$sum": "$message_count"}}}]).to_list(1)
    weekly_act = await activity_db.aggregate([{"$match": {"user_id": user_id, "date": {"$gte": week}}}, {"$group": {"_id": None, "total": {"$sum": "$message_count"}}}]).to_list(1)
    monthly_act = await activity_db.aggregate([{"$match": {"user_id": user_id, "date": {"$gte": month}}}, {"$group": {"_id": None, "total": {"$sum": "$message_count"}}}]).to_list(1)
    u_doc = await users_db.find_one({"user_id": user_id}) or {}
    bal = float(u_doc.get("balance", 0.0))
    c_bal = float(u_doc.get("coin_balance", 0.0))
    banned_txt = "Yes" if u_doc.get("bot_banned") else "No"
    text = f"{pe('📊')} <b>Activity for <a href='tg://user?id={user_id}'>{safe_name}</a> (<code>{user_id}</code>)</b>:\n" \
           f"• <b>Bot Reward-Banned:</b> {banned_txt}\n" \
           f"• <b>Coin Balance:</b> {usd(c_bal)}\n" \
           f"• <b>Real Balance:</b> {usd(bal)}\n" \
           f"• <b>Today:</b> {daily_act[0]['total'] if daily_act else 0} msgs\n" \
           f"• <b>This Week:</b> {weekly_act[0]['total'] if weekly_act else 0} msgs\n" \
           f"• <b>This Month:</b> {monthly_act[0]['total'] if monthly_act else 0} msgs"
    await send_msg(message.chat.id, text, reply_to=message.id)


@app.on_message(filters.command("affiliatecheck"))
async def affiliatecheck_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    if len(message.command) < 2:
        return await send_msg(message.chat.id, "Usage: /affiliatecheck [username/user_id]", reply_to=message.id)
    target = message.command[1]
    try:
        user_info = await asyncio.wait_for(app.get_users(target), timeout=3)
        user_id = user_info.id
        safe_name = html.escape(user_info.first_name or "User")
    except Exception:
        try:
            user_id = int(target)
            doc = await users_db.find_one({"user_id": user_id})
            safe_name = html.escape(doc.get("name", "User")) if doc else "User"
        except Exception:
            return await send_msg(message.chat.id, f"{pe('❌')} User not found.", reply_to=message.id)
    user = await users_db.find_one({"user_id": user_id})
    if not user:
        return await send_msg(message.chat.id, f"{pe('❌')} User not found in DB.", reply_to=message.id)
    real_aff = len(user.get("affiliates", []))
    left_aff = len(user.get("left_affiliates", []))
    fake_aff = len(user.get("fake_affiliates", []))
    bal = float(user.get("balance", 0.0))
    c_bal = float(user.get("coin_balance", 0.0))
    text = f"{pe('📊')} <b>Affiliate Details for <a href='tg://user?id={user_id}'>{safe_name}</a> (<code>{user_id}</code>)</b>:\n" \
           f"• <b>Coin Balance:</b> {usd(c_bal)}\n" \
           f"• <b>Real Balance:</b> {usd(bal)}\n" \
           f"• <b>Real Invites:</b> {real_aff}\n" \
           f"• <b>Left Members:</b> {left_aff}\n" \
           f"• <b>Fake/Filtered:</b> {fake_aff}\n" \
           f"• <b>Affiliate Link:</b> {user.get('affiliate_link') or 'Not Generated'}"
    await send_msg(message.chat.id, text, reply_to=message.id)


# ================= TEXT HANDLER (FOR WIZARDS & TICKETS) =================
@app.on_message(filters.private & filters.text, group=3)
async def private_text_handler(client: Client, message: Message):
    if not message.from_user:
        return
    if message.text and message.text.startswith("/"):
        return
    user_id = message.from_user.id

    cap_key = None
    for k, sess in list(giveaway_captcha_sessions.items()):
        if k[0] == user_id and (time.time() - sess.get("ts", 0)) < 300:
            cap_key = k
            break
    if cap_key:
        sess = giveaway_captcha_sessions[cap_key]
        raw_ans = (message.text or "").strip()
        if raw_ans.lstrip("-").isdigit() and int(raw_ans) == int(sess["ans"]):
            giveaway_captcha_sessions.pop(cap_key, None)
            _, gw_id = cap_key
            ok, _ = await complete_giveaway_join(user_id, gw_id, aff_name=sess.get("aff_name"))
            if ok:
                await send_msg(message.chat.id, f"{pe('✅')} <b>Captcha Verified! You have joined the giveaway!</b>", reply_to=message.id)
            else:
                await send_msg(message.chat.id, f"{pe('❌')} <b>This giveaway has already ended!</b>", reply_to=message.id)
        else:
            await send_msg(message.chat.id, f"{pe('❌')} <b>Incorrect answer. Please try again.</b>", reply_to=message.id)
        return

    if user_id in giveaway_wizard and await is_admin(user_id):
        wiz = giveaway_wizard[user_id]
        step = wiz.get("step")
        data = wiz["data"]
        txt = (message.text or "").strip()

        if step == "gw_host":
            data["host"] = txt
            wiz["step"] = "gw_amount"
            await update_giveaway_wizard_msg(
                user_id,
                f"{pe('💰')} <b>Step 2/6:</b> Enter the <b>Giveaway Amount</b> (e.g., <code>$50</code> or <code>1000 Coins</code>):",
                markup=kb([("Cancel", "gw_cancel", "danger")])
            )
            return

        if step == "gw_amount":
            data["amount"] = txt
            wiz["step"] = "gw_winners"
            await update_giveaway_wizard_msg(
                user_id,
                f"{pe('🏆')} <b>Step 3/6:</b> Enter the <b>Number of Winners</b> (e.g., <code>1</code>, <code>3</code>, <code>5</code>):",
                markup=kb([("Cancel", "gw_cancel", "danger")])
            )
            return

        if step == "gw_winners":
            if not txt.isdigit() or int(txt) <= 0:
                await update_giveaway_wizard_msg(
                    user_id,
                    f"{pe('❌')} <b>Invalid number!</b> Enter a positive integer for number of winners (e.g., <code>1</code> or <code>3</code>):",
                    markup=kb([("Cancel", "gw_cancel", "danger")])
                )
                return
            data["winners_count"] = int(txt)
            wiz["step"] = "gw_title"
            await update_giveaway_wizard_msg(
                user_id,
                f"{pe('🎉')} <b>Step 4/6:</b> Enter the <b>Giveaway Title</b> (e.g., <code>MEGA GIVEAWAY</code>):",
                markup=kb([("Cancel", "gw_cancel", "danger")])
            )
            return

        if step == "gw_title":
            data["title"] = txt
            wiz["step"] = "gw_banner"
            await update_giveaway_wizard_msg(
                user_id,
                f"{pe('🖼')} <b>Step 5/6:</b> Send a <b>Banner Photo</b>, or type / click <b>Skip Banner</b>:",
                markup=kb([("Skip Banner", "gw_skip_banner", "primary"), ("Cancel", "gw_cancel", "danger")])
            )
            return

        if step == "gw_banner":
            if txt.lower() == "skip":
                wiz["step"] = "gw_force_chan"
                await update_giveaway_wizard_msg(
                    user_id,
                    f"{pe('📢')} <b>Force Join Channel (Optional):</b> Send a public channel username (e.g. <code>@mychannel</code>) or channel ID.\nBot must be an <b>Admin</b> in that channel. Or click <b>Skip Channel</b>:",
                    markup=kb([("Skip Channel", "gw_skip_chan", "primary"), ("Cancel", "gw_cancel", "danger")])
                )
                return

        if step == "gw_force_chan":
            if txt.lower() in ["skip", "none", "no"]:
                data["force_channel"] = None
                wiz["step"] = "gw_conditions"
                cond_txt, cond_kb = build_giveaway_wizard_conditions_ui(user_id, data)
                await update_giveaway_wizard_msg(user_id, cond_txt, markup=cond_kb)
                return
            norm_ref = _normalize_chat_ref(txt)
            ok, label, err_msg = await is_bot_admin_in_chat(client, norm_ref)
            if not ok:
                await update_giveaway_wizard_msg(
                    user_id,
                    f"{pe('❌')} {err_msg or 'Bot is not admin in that channel.'}\n\nSend another channel (@username / ID) or click <b>Skip Channel</b>:",
                    markup=kb([("Skip Channel", "gw_skip_chan", "primary"), ("Cancel", "gw_cancel", "danger")])
                )
                return
            data["force_channel"] = label
            wiz["step"] = "gw_conditions"
            cond_txt, cond_kb = build_giveaway_wizard_conditions_ui(user_id, data)
            await update_giveaway_wizard_msg(user_id, cond_txt, markup=cond_kb)
            return

        if step == "gw_minmsg":
            if not txt.isdigit() or int(txt) < 0:
                await update_giveaway_wizard_msg(
                    user_id,
                    f"{pe('❌')} Enter a valid non-negative number (e.g. <code>10</code> or <code>0</code>):",
                    markup=kb([("Back to Conditions", "gw_back_cond", "danger")])
                )
                return
            data["min_messages"] = int(txt)
            wiz["step"] = "gw_conditions"
            cond_txt, cond_kb = build_giveaway_wizard_conditions_ui(user_id, data)
            await update_giveaway_wizard_msg(user_id, cond_txt, markup=cond_kb)
            return

        if step == "gw_notes":
            data["notes"] = "" if txt.lower() in ["skip", "none"] else txt
            wiz["step"] = "gw_time"
            await update_giveaway_wizard_msg(
                user_id,
                f"{pe('⏱')} <b>Step 6/6:</b> Enter <b>Giveaway Duration</b> (e.g., <code>30m</code>, <code>2h</code>, <code>1d</code>):",
                markup=kb([("Cancel", "gw_cancel", "danger")])
            )
            return

        if step == "gw_time":
            data["duration_str"] = txt
            dur_sec = parse_duration_seconds(txt)
            now_ts = time.time()
            end_ts = now_ts + dur_sec
            gw_id = f"gw_{int(now_ts)}_{random.randint(1000, 9999)}"
            wiz["step"] = None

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
                "created_by": user_id,
                "target_chat_id": data.get("target_chat_id", TRACK_GROUP_ID),
                "host": data.get("host") or "Admin",
                "amount": data.get("amount") or "$10",
                "winners_count": max(1, int(data.get("winners_count", 1) or 1)),
                "title": data.get("title") or "GIVEAWAY",
                "banner_photo_id": data.get("banner_photo_id"),
                "force_channel": data.get("force_channel"),
                "force_group": True,
                "cond_name": bool(data.get("cond_name", False)),
                "cond_bio": bool(data.get("cond_bio", False)),
                "cond_premium": bool(data.get("cond_premium", False)),
                "min_messages": int(data.get("min_messages", 0) or 0),
                "captcha": bool(data.get("captcha", True)),
                "notes": data.get("notes", ""),
                "start_time": now_ts,
                "end_time": end_ts,
                "participants": [],
                "affiliate_links": {},
                "affiliates_by_name": {},
                "posts": []
            }
            await giveaways_db.insert_one(gw_doc)

            post_text = build_giveaway_post_text(gw_doc)
            post_kb = get_giveaway_post_kb(gw_id)
            posted_locs = []
            target_grp = gw_doc["target_chat_id"]
            f_chan = gw_doc.get("force_channel")

            destinations = [target_grp]
            if f_chan and str(f_chan) != str(target_grp):
                destinations.append(f_chan)

            for dest in destinations:
                try:
                    if gw_doc.get("banner_photo_id"):
                        res = await send_photo_msg(dest, gw_doc["banner_photo_id"], caption=post_text, markup=post_kb)
                        if res and "message_id" in res:
                            posted_locs.append({"chat_id": res.get("chat", {}).get("id", dest), "message_id": res["message_id"], "is_photo": True})
                    else:
                        res = await send_msg(dest, post_text, markup=post_kb)
                        if res and "message_id" in res:
                            posted_locs.append({"chat_id": res.get("chat", {}).get("id", dest), "message_id": res["message_id"], "is_photo": False})
                except Exception as e:
                    print(f"[giveaway post error] dest={dest}: {e}")

            await giveaways_db.update_one({"_id": gw_id}, {"$set": {"posts": posted_locs}})
            start_giveaway_countdown(gw_id)

            await update_giveaway_wizard_msg(
                user_id,
                f"{pe('✅')} <b>Giveaway Started!</b>\n\n<b>ID:</b> <code>{gw_id}</code>\n<b>Ends:</b> {html.escape(format_duration_left(end_ts))}",
                markup=kb([("Manage Giveaway", "gw_manage", "primary", "⚙️")])
            )
            return

    if user_id in active_tickets:
        target_id = active_tickets[user_id]
        try:
            await message.copy(target_id)
        except Exception:
            await send_msg(user_id, f"{pe('❌')} Failed to deliver message.")
        return

    if user_id in user_states:
        state_info = user_states[user_id]
        state = state_info.get("state")

        if state == "wait_for_support":
            tkt_id = f"TKT-{random.randint(1000, 9999)}"
            del user_states[user_id]
            pending_tickets[user_id] = {"tkt_id": tkt_id, "reason": message.text, "msgs": [message.id]}
            lang = await get_lang(user_id)
            await send_msg(message.chat.id, TR[lang]["sup_sent"].format(tkt=tkt_id), reply_to=message.id)
            admin_ids = await get_all_admin_ids()
            admin_kb = kb(
                [("Accept", f"tkt_acc_{user_id}", "success", "✅"), ("Reject", f"tkt_rej_{user_id}", "danger", "❌")]
            )
            safe_reason = html.escape(message.text or "")
            safe_u_name = html.escape(message.from_user.first_name or "User")
            for a_id in admin_ids:
                try:
                    sent = await send_msg(
                        a_id,
                        f"{pe('🎟')} <b>New Support Ticket ({tkt_id})</b>\n"
                        f"From: <a href='tg://user?id={user_id}'>{safe_u_name}</a> (<code>{user_id}</code>)\n"
                        f"Reason: {safe_reason}",
                        markup=admin_kb
                    )
                    if sent and "message_id" in sent:
                        admin_ticket_msgs.setdefault(user_id, []).append((a_id, sent["message_id"]))
                except Exception:
                    pass
            return

        if state == "wait_for_address":
            method = state_info["method"]
            amount = state_info["amount"]
            del user_states[user_id]
            u_doc = await get_or_create_user(user_id, message.from_user)
            if float(u_doc.get("balance", 0.0)) < amount:
                return await send_msg(message.chat.id, f"{pe('❌')} Insufficient real balance.", reply_to=message.id)
            await users_db.update_one({"user_id": user_id}, {"$inc": {"balance": -amount}})
            safe_addr = html.escape(message.text or "")
            safe_u_name = html.escape(message.from_user.first_name or "User")
            safe_u_handle = f"@{html.escape(message.from_user.username)}" if message.from_user.username else "N/A"
            wd_text = (
                f"{pe('💸')} <b>NEW WITHDRAWAL REQUEST</b>\n\n"
                f"{pe('👤')} <b>User:</b> <a href='tg://user?id={user_id}'>{safe_u_name}</a> (<code>{user_id}</code>)\n"
                f"• Username: <code>{safe_u_handle}</code>\n"
                f"{pe('🏦')} <b>Method:</b> {method}\n"
                f"{pe('💰')} <b>Amount:</b> ${usd(amount)}\n"
                f"{pe('📍')} <b>Address/Details:</b> <code>{safe_addr}</code>"
            )
            admin_kb = kb(
                [("Approve", f"wd_app_{user_id}", "success", "✅"), ("Reject", f"wd_rej_{user_id}", "danger", "❌")]
            )
            admin_ids = await get_all_admin_ids()
            sent_panels = []
            for a_id in admin_ids:
                try:
                    s_res = await send_msg(a_id, wd_text, markup=admin_kb)
                    if s_res and "message_id" in s_res:
                        sent_panels.append({"chat_id": a_id, "message_id": s_res["message_id"]})
                except Exception:
                    pass
            pending_withdrawals[user_id] = {
                "amount": amount,
                "method": method,
                "address": safe_addr,
                "user_name": safe_u_name,
                "user_handle": safe_u_handle,
                "admin_msgs": sent_panels
            }
            await send_msg(message.chat.id, f"{pe('✅')} Withdrawal request for <b>${usd(amount)}</b> submitted! Please wait for admin approval.", reply_to=message.id)
            return

        if state == "wait_for_tx_link":
            target_uid = state_info["target_uid"]
            wd_info = pending_withdrawals.get(target_uid)
            del user_states[user_id]
            if not wd_info:
                return await send_msg(message.chat.id, f"{pe('❌')} Withdrawal request already processed.", reply_to=message.id)
            tx_link = html.escape(message.text or "")
            amount = wd_info["amount"]
            await users_db.update_one({"user_id": target_uid}, {"$inc": {"total_withdrawn": amount}})
            del pending_withdrawals[target_uid]
            t_lang = await get_lang(target_uid)
            try:
                await send_msg(target_uid, TR[t_lang]["wd_app_tx"].format(amount=usd(amount), tx_link=tx_link), disable_web_page_preview=False)
            except Exception:
                pass
            approver_tag = format_admin_tag(user_id, message.from_user)
            panel_done_txt = (
                f"{pe('✅')} <b>WITHDRAW APPROVED</b>\n\n"
                f"• <b>Approved By:</b> {approver_tag}\n"
                f"• <b>User:</b> <a href='tg://user?id={wd_info.get('user_name') and target_uid or target_uid}'>{wd_info.get('user_name', 'User')}</a> (<code>{target_uid}</code>)\n"
                f"• <b>Amount:</b> ${usd(amount)}\n"
                f"• <b>Method:</b> {wd_info.get('method', 'N/A')}\n"
                f"• <b>Address:</b> <code>{wd_info.get('address', 'N/A')}</code>\n"
                f"• <b>Tx Link:</b> {tx_link}"
            )
            await _update_all_admin_wd_panels(wd_info, panel_done_txt)
            await send_msg(message.chat.id, f"{pe('✅')} Withdrawal approved by {approver_tag} for user <code>{target_uid}</code>!", reply_to=message.id)
            return

        if state == "wait_for_rej_reason":
            target_uid = state_info["target_uid"]
            wd_info = pending_withdrawals.get(target_uid)
            del user_states[user_id]
            if not wd_info:
                return await send_msg(message.chat.id, f"{pe('❌')} Withdrawal already handled.", reply_to=message.id)
            reason = html.escape(message.text or "No reason provided")
            amount = wd_info["amount"]
            rej_kb = kb(
                [("Refund Funds", f"wd_ref_yes_{target_uid}", "success", "💰"), ("No Refund", f"wd_ref_no_{target_uid}", "danger", "❌")]
            )
            await send_msg(message.chat.id, f"Reason: <b>{reason}</b>\n\nDo you want to refund <b>${usd(amount)}</b> to user <code>{target_uid}</code>?", markup=rej_kb, owner_id=user_id)
            pending_withdrawals[target_uid]["reason"] = reason
            return


@app.on_message(filters.private & filters.photo, group=4)
async def private_photo_handler(client: Client, message: Message):
    if not message.from_user or not message.photo:
        return
    user_id = message.from_user.id
    if user_id in giveaway_wizard and await is_admin(user_id):
        wiz = giveaway_wizard[user_id]
        if wiz.get("step") == "gw_banner":
            wiz["data"]["banner_photo_id"] = message.photo.file_id
            wiz["step"] = "gw_force_chan"
            await update_giveaway_wizard_msg(
                user_id,
                f"{pe('✅')} Banner photo saved!\n\n{pe('📢')} <b>Force Join Channel (Optional):</b> Send a public channel username (e.g. <code>@mychannel</code>) or channel ID.\nBot must be an <b>Admin</b> in that channel. Or click <b>Skip Channel</b>:",
                markup=kb([("Skip Channel", "gw_skip_chan", "primary"), ("Cancel", "gw_cancel", "danger")])
            )


# ================= CALLBACK QUERY HANDLER =================
@app.on_callback_query()
async def cb_handler(client: Client, call: CallbackQuery):
    if not call.from_user:
        return
    uid = call.from_user.id
    data = call.data or ""
    if await check_double_cb(uid, data):
        return

    if data == "noop":
        return await answer_cb(call.id, show_alert=False)

    if data == "del":
        if call.message:
            owner = msg_owner.get((call.message.chat.id, call.message.id))
            if owner and uid != owner and not await is_admin(uid):
                lang = await get_lang(uid)
                return await answer_cb(call.id, TR[lang]["not_your_btn"], show_alert=True)
            await del_msg(call.message.chat.id, call.message.id)
        return await answer_cb(call.id, show_alert=False)

    if data.startswith("req_confirm_"):
        try:
            target_req_uid = int(data.split("_")[2])
        except Exception:
            return await answer_cb(call.id, "Invalid request.", show_alert=True)
        if uid != target_req_uid and not await is_admin(uid):
            return await answer_cb(call.id, "This button is not for you!", show_alert=True)
        req_info = pending_join_requests.pop(target_req_uid, None)
        target_chat = (req_info or {}).get("chat_id", TRACK_GROUP_ID)
        inviter_id = (req_info or {}).get("inviter_id")
        await unmute_user_in_group(client, target_chat, target_req_uid)
        await users_db.update_one({"user_id": target_req_uid}, {"$set": {"ever_joined_group": True}}, upsert=True)
        if inviter_id:
            asyncio.create_task(credit_direct_affiliate(client, target_req_uid, inviter_id, target_chat, user_obj=call.from_user))
        await answer_cb(call.id, "Confirmed! You can now send messages in the group.", show_alert=True)
        if call.message:
            try:
                await edit_msg(
                    call.message.chat.id,
                    call.message.id,
                    f"{pe('✅')} {mention(target_req_uid, call.from_user.first_name)} <b>confirmed & unmuted!</b> You can now send messages in the group."
                )
            except Exception:
                pass
        return

    if data == "check_fsub":
        if await is_user_subscribed(client, uid):
            await answer_cb(call.id, "Verified! Welcome.", show_alert=False)
            lang = await get_lang(uid)
            user = await get_or_create_user(uid, call.from_user)
            welcome_body = TR[lang]["welcome"].format(tag=REQUIRED_USERNAME_TAG, link=user.get("bio_link") or "No Link Generated")
            if call.message:
                await edit_msg(call.message.chat.id, call.message.id, welcome_body, markup=get_main_menu(lang), owner_id=uid, disable_web_page_preview=True)
        else:
            await answer_cb(call.id, "You haven't joined both the channel and group yet!", show_alert=True)
        return

    if data.startswith("gw_enter:"):
        parts = data.split(":")
        gw_id = parts[1] if len(parts) > 1 else ""
        aff_name = parts[2] if len(parts) > 2 and parts[2] else None
        if not await is_user_subscribed(client, uid):
            await answer_cb(call.id, "Please join the official channel and group first!", show_alert=True)
            return
        ok, msg_txt = await record_giveaway_entry(client, uid, call.from_user, gw_id, aff_name=aff_name)
        if msg_txt:
            await answer_cb(call.id, msg_txt, show_alert=True)
        else:
            await answer_cb(call.id, show_alert=False)
        return

    if data.startswith("rain_join_"):
        event_id = data.replace("rain_join_", "")
        event = await rain_db.find_one({"_id": event_id})
        if not event:
            return await answer_cb(call.id, "Rain event has ended.", show_alert=True)
        if uid in event.get("participants", []):
            return await answer_cb(call.id, "You already participated!", show_alert=True)
        today = str(datetime.date.today())
        user_act = await activity_db.aggregate([
            {"$match": {"user_id": uid, "date": today}},
            {"$group": {"_id": None, "total": {"$sum": "$message_count"}}}
        ]).to_list(1)
        daily_msgs = user_act[0]["total"] if user_act else 0
        if daily_msgs < event.get("min_msgs", 0):
            return await answer_cb(call.id, f"Need {event['min_msgs']} daily msgs! You have {daily_msgs}.", show_alert=True)
        u_doc = await get_or_create_user(uid, call.from_user)
        daily_turn = float(u_doc.get("daily_coin_wagered", 0.0)) if u_doc.get("last_wager_date") == today else 0.0
        min_turn = float(event.get("min_turnover", 0.0))
        if daily_turn < min_turn:
            return await answer_cb(call.id, f"Need {usd(min_turn)} daily coin turnover! You have {usd(daily_turn)}.", show_alert=True)
        await rain_db.update_one({"_id": event_id}, {"$addToSet": {"participants": uid}})
        return await answer_cb(call.id, "Participated in Rain! Good luck!", show_alert=True)

    # ---- Giveaway Wizard & Management Callbacks ----
    if data.startswith("gw_") and await is_admin(uid):
        if data == "gw_start_new":
            giveaway_wizard[uid] = {
                "step": "gw_host",
                "dm_chat_id": call.message.chat.id if call.message else uid,
                "wizard_msg_id": call.message.id if call.message else None,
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
            await answer_cb(call.id, show_alert=False)
            await update_giveaway_wizard_msg(
                uid,
                f"{pe('👤')} <b>Step 1/6:</b> Who is <b>Hosting</b> this giveaway? (Send name or @username):",
                markup=kb([("Cancel", "gw_cancel", "danger")])
            )
            return

        if data == "gw_cancel":
            giveaway_wizard.pop(uid, None)
            await answer_cb(call.id, "Cancelled.", show_alert=False)
            if call.message:
                await edit_msg(call.message.chat.id, call.message.id, f"{pe('❌')} Giveaway setup cancelled.")
            return

        if data == "gw_skip_banner":
            wiz = giveaway_wizard.get(uid)
            if wiz:
                wiz["step"] = "gw_force_chan"
                await answer_cb(call.id, show_alert=False)
                await update_giveaway_wizard_msg(
                    uid,
                    f"{pe('📢')} <b>Force Join Channel (Optional):</b> Send a public channel username (e.g. <code>@mychannel</code>) or channel ID.\nBot must be an <b>Admin</b> in that channel. Or click <b>Skip Channel</b>:",
                    markup=kb([("Skip Channel", "gw_skip_chan", "primary"), ("Cancel", "gw_cancel", "danger")])
                )
            return

        if data == "gw_skip_chan":
            wiz = giveaway_wizard.get(uid)
            if wiz:
                wiz["data"]["force_channel"] = None
                wiz["step"] = "gw_conditions"
                await answer_cb(call.id, show_alert=False)
                cond_txt, cond_kb = build_giveaway_wizard_conditions_ui(uid, wiz["data"])
                await update_giveaway_wizard_msg(uid, cond_txt, markup=cond_kb)
            return

        if data == "gw_back_cond":
            wiz = giveaway_wizard.get(uid)
            if wiz:
                wiz["step"] = "gw_conditions"
                await answer_cb(call.id, show_alert=False)
                cond_txt, cond_kb = build_giveaway_wizard_conditions_ui(uid, wiz["data"])
                await update_giveaway_wizard_msg(uid, cond_txt, markup=cond_kb)
            return

        if data in ["gw_toggle_name", "gw_toggle_bio", "gw_toggle_prem", "gw_toggle_cap"]:
            wiz = giveaway_wizard.get(uid)
            if wiz:
                key_map = {
                    "gw_toggle_name": "cond_name",
                    "gw_toggle_bio": "cond_bio",
                    "gw_toggle_prem": "cond_premium",
                    "gw_toggle_cap": "captcha"
                }
                k = key_map[data]
                wiz["data"][k] = not bool(wiz["data"].get(k, False))
                await answer_cb(call.id, show_alert=False)
                cond_txt, cond_kb = build_giveaway_wizard_conditions_ui(uid, wiz["data"])
                await update_giveaway_wizard_msg(uid, cond_txt, markup=cond_kb)
            return

        if data == "gw_ask_minmsg":
            wiz = giveaway_wizard.get(uid)
            if wiz:
                wiz["step"] = "gw_minmsg"
                await answer_cb(call.id, show_alert=False)
                await update_giveaway_wizard_msg(
                    uid,
                    f"{pe('💬')} Enter <b>minimum messages required in the group</b> (send <code>0</code> for none):",
                    markup=kb([("Back to Conditions", "gw_back_cond", "danger")])
                )
            return

        if data == "gw_to_notes":
            wiz = giveaway_wizard.get(uid)
            if wiz:
                wiz["step"] = "gw_notes"
                await answer_cb(call.id, show_alert=False)
                await update_giveaway_wizard_msg(
                    uid,
                    f"{pe('📝')} Enter any <b>Bonus Entries / Notes</b> (or click <b>Skip Notes</b>):",
                    markup=kb([("Skip Notes", "gw_skip_notes", "primary"), ("Cancel", "gw_cancel", "danger")])
                )
            return

        if data == "gw_skip_notes":
            wiz = giveaway_wizard.get(uid)
            if wiz:
                wiz["data"]["notes"] = ""
                wiz["step"] = "gw_time"
                await answer_cb(call.id, show_alert=False)
                await update_giveaway_wizard_msg(
                    uid,
                    f"{pe('⏱')} <b>Step 6/6:</b> Enter <b>Giveaway Duration</b> (e.g., <code>30m</code>, <code>2h</code>, <code>1d</code>):",
                    markup=kb([("Cancel", "gw_cancel", "danger")])
                )
            return

        if data == "gw_manage":
            active_gws = await giveaways_db.find({"status": "active"}).to_list(20)
            await answer_cb(call.id, show_alert=False)
            if not active_gws:
                if call.message:
                    await edit_msg(
                        call.message.chat.id,
                        call.message.id,
                        f"{pe('ℹ️')} <b>No active giveaways right now.</b>",
                        markup=kb([("Start New Giveaway", "gw_start_new", "success", "🎉")])
                    )
                return
            rows = []
            for g in active_gws:
                g_id = g["_id"]
                g_title = str(g.get("title", g_id))[:22]
                rows.append([btn(f"🏁 End: {g_title}", data=f"gw_end_now:{g_id}", style="primary"),
                             btn(f"❌ Cancel", data=f"gw_cancel_gw:{g_id}", style="danger")])
            if call.message:
                await edit_msg(call.message.chat.id, call.message.id, f"{pe('⚙️')} <b>Active Giveaways ({len(active_gws)}):</b>", markup={"inline_keyboard": rows})
            return

        if data.startswith("gw_end_now:"):
            gw_id = data.split(":", 1)[1]
            await answer_cb(call.id, "Preparing winner review...", show_alert=False)
            await finalize_giveaway(gw_id, cancelled=False)
            return

        if data.startswith("gw_cancel_gw:"):
            gw_id = data.split(":", 1)[1]
            await answer_cb(call.id, "Giveaway cancelled!", show_alert=False)
            await finalize_giveaway(gw_id, cancelled=True)
            return

        if data.startswith("gw_rev_confirm:"):
            gw_id = data.split(":", 1)[1]
            if gw_id not in pending_giveaway_reviews:
                return await answer_cb(call.id, "Review expired or already confirmed.", show_alert=True)
            await answer_cb(call.id, "Winners confirmed & announced!", show_alert=False)
            await _publish_final_giveaway_result(gw_id, cancelled=False)
            if call.message:
                await edit_msg(call.message.chat.id, call.message.id, f"{pe('✅')} <b>Giveaway winners confirmed and published!</b>")
            return

        if data.startswith("gw_rev_cancel:"):
            gw_id = data.split(":", 1)[1]
            if gw_id not in pending_giveaway_reviews:
                return await answer_cb(call.id, "Review expired or already handled.", show_alert=True)
            await answer_cb(call.id, "Giveaway cancelled!", show_alert=False)
            await _publish_final_giveaway_result(gw_id, cancelled=True)
            if call.message:
                await edit_msg(call.message.chat.id, call.message.id, f"{pe('❌')} <b>Giveaway cancelled and updated!</b>")
            return

        if data.startswith("gw_rev_reroll:"):
            gw_id = data.split(":", 1)[1]
            rev = pending_giveaway_reviews.get(gw_id)
            if not rev:
                return await answer_cb(call.id, "Review expired.", show_alert=True)
            desired = max(1, int(rev["gw"].get("winners_count", 1) or 1))
            participants = rev["participants"]
            prev_winners = set(rev.get("winners", []))
            new_winners = await _pick_weighted_winners(rev["gw"], participants, desired, exclude_uids=prev_winners)
            if len(new_winners) < desired:
                extra = await _pick_weighted_winners(rev["gw"], participants, desired - len(new_winners), exclude_uids=set(new_winners))
                new_winners.extend(extra)
            rev["winners"] = new_winners
            await answer_cb(call.id, "Rerolled winners!", show_alert=False)
            await _send_or_update_admin_review(gw_id, admin_chat_id=call.message.chat.id if call.message else uid, edit_msg_id=call.message.id if call.message else None)
            return

        if data.startswith("gw_rev_all:"):
            gw_id = data.split(":", 1)[1]
            rev = pending_giveaway_reviews.get(gw_id)
            if not rev:
                return await answer_cb(call.id, "Review expired.", show_alert=True)
            desired = max(1, int(rev["gw"].get("winners_count", 1) or 1))
            participants = rev["participants"]
            prev_winners = set(rev.get("winners", []))
            new_winners = await _pick_weighted_winners(rev["gw"], participants, desired, exclude_uids=prev_winners)
            if len(new_winners) < desired:
                extra = await _pick_weighted_winners(rev["gw"], participants, desired - len(new_winners), exclude_uids=set(new_winners))
                new_winners.extend(extra)
            rev["winners"] = new_winners
            await answer_cb(call.id, "All winners rerolled!", show_alert=False)
            await _send_or_update_admin_review(gw_id, admin_chat_id=call.message.chat.id if call.message else uid, edit_msg_id=call.message.id if call.message else None)
            return

        if data.startswith("gw_rev_pick:"):
            parts = data.split(":")
            gw_id = parts[1] if len(parts) > 1 else ""
            slot_idx = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
            rev = pending_giveaway_reviews.get(gw_id)
            if not rev:
                return await answer_cb(call.id, "Review expired.", show_alert=True)
            winners = list(rev.get("winners", []))
            if 0 <= slot_idx < len(winners):
                replacement = await _pick_weighted_winners(rev["gw"], rev["participants"], 1, exclude_uids=set(winners))
                if replacement:
                    winners[slot_idx] = replacement[0]
                    rev["winners"] = winners
                    await answer_cb(call.id, f"Rerolled Winner #{slot_idx + 1}!", show_alert=False)
                else:
                    await answer_cb(call.id, "No other eligible participants to reroll.", show_alert=True)
            else:
                await answer_cb(call.id, "Invalid winner slot.", show_alert=True)
            await _send_or_update_admin_review(gw_id, admin_chat_id=call.message.chat.id if call.message else uid, edit_msg_id=call.message.id if call.message else None)
            return

    # ---- Blackjack Callbacks ----
    if data.startswith("bj_start:"):
        parts = data.split(":")
        owner_uid = int(parts[1])
        bet_amt = round(float(parts[2]), 2)
        if uid != owner_uid:
            return await answer_cb(call.id, "This game belongs to another player!", show_alert=True)
        user = await get_or_create_user(uid, call.from_user)
        bal = float(user.get("coin_balance", 0.0))
        conf = await get_config()
        min_bet = float(conf.get("min_bet", 1.0))
        if bet_amt < min_bet or bal < bet_amt:
            return await answer_cb(call.id, f"Insufficient coin balance ({usd(bal)})!", show_alert=True)

        async with bj_lock:
            if uid in bj_sessions or uid in busy or uid in user_match:
                return await answer_cb(call.id, "Finish your active game first!", show_alert=True)
            await users_db.update_one({"user_id": uid}, {"$inc": {"coin_balance": -bet_amt}})
            deck = [(r, s) for s in BJ_SUITS for r in BJ_RANKS]
            random.shuffle(deck)
            p_hand = [draw_bj_card(deck), draw_bj_card(deck)]
            d_hand = [draw_bj_card(deck), draw_bj_card(deck)]
            sess = {"bet": bet_amt, "deck": deck, "player_hand": p_hand, "dealer_hand": d_hand, "doubled": False}
            bj_sessions[uid] = sess

        await answer_cb(call.id, show_alert=False)
        chat_id = call.message.chat.id if call.message else uid
        msg_id = call.message.id if call.message else 0
        p_val, _ = bj_hand_value(p_hand)
        d_val, _ = bj_hand_value(d_hand)
        if p_val == 21 and d_val == 21:
            async with bj_lock:
                bj_sessions.pop(uid, None)
            await finish_bj_game(uid, chat_id, msg_id, sess, "push", 1.0)
            return
        if p_val == 21:
            async with bj_lock:
                bj_sessions.pop(uid, None)
            await finish_bj_game(uid, chat_id, msg_id, sess, "blackjack", 2.2)
            return
        await edit_msg(chat_id, msg_id, build_bj_text(uid, sess, hide_dealer=True), markup=get_bj_kb(uid, sess), owner_id=uid)
        return

    if data.startswith("bj_hit:"):
        owner_uid = int(data.split(":")[1])
        if uid != owner_uid:
            return await answer_cb(call.id, "This game belongs to another player!", show_alert=True)
        async with bj_lock:
            sess = bj_sessions.get(uid)
            if not sess:
                return await answer_cb(call.id, "Session expired.", show_alert=True)
            sess["player_hand"].append(draw_bj_card(sess["deck"]))
            p_val, _ = bj_hand_value(sess["player_hand"])
            if p_val >= 21:
                bj_sessions.pop(uid, None)
        await answer_cb(call.id, show_alert=False)
        chat_id = call.message.chat.id if call.message else uid
        msg_id = call.message.id if call.message else 0
        if p_val > 21:
            await finish_bj_game(uid, chat_id, msg_id, sess, "bust", 0.0)
        elif p_val == 21:
            await resolve_bj_dealer(uid, chat_id, msg_id, sess)
        else:
            await edit_msg(chat_id, msg_id, build_bj_text(uid, sess, hide_dealer=True), markup=get_bj_kb(uid, sess), owner_id=uid)
        return

    if data.startswith("bj_stand:"):
        owner_uid = int(data.split(":")[1])
        if uid != owner_uid:
            return await answer_cb(call.id, "This game belongs to another player!", show_alert=True)
        async with bj_lock:
            sess = bj_sessions.pop(uid, None)
        if not sess:
            return await answer_cb(call.id, "Session expired.", show_alert=True)
        await answer_cb(call.id, show_alert=False)
        chat_id = call.message.chat.id if call.message else uid
        msg_id = call.message.id if call.message else 0
        await resolve_bj_dealer(uid, chat_id, msg_id, sess)
        return

    if data.startswith("bj_double:"):
        owner_uid = int(data.split(":")[1])
        if uid != owner_uid:
            return await answer_cb(call.id, "This game belongs to another player!", show_alert=True)
        async with bj_lock:
            sess = bj_sessions.get(uid)
            if not sess or sess.get("doubled") or len(sess["player_hand"]) != 2:
                return await answer_cb(call.id, "Double not available now.", show_alert=True)
            u_doc = await get_or_create_user(uid, call.from_user)
            if float(u_doc.get("coin_balance", 0.0)) < sess["bet"]:
                return await answer_cb(call.id, "Not enough coins to double!", show_alert=True)
            await users_db.update_one({"user_id": uid}, {"$inc": {"coin_balance": -sess["bet"]}})
            sess["bet"] = round(sess["bet"] * 2, 2)
            sess["doubled"] = True
            sess["player_hand"].append(draw_bj_card(sess["deck"]))
            bj_sessions.pop(uid, None)
        await answer_cb(call.id, "Doubled & drew 1 card!", show_alert=False)
        chat_id = call.message.chat.id if call.message else uid
        msg_id = call.message.id if call.message else 0
        await resolve_bj_dealer(uid, chat_id, msg_id, sess)
        return

    if data.startswith("bj_cashout:"):
        owner_uid = int(data.split(":")[1])
        if uid != owner_uid:
            return await answer_cb(call.id, "This game belongs to another player!", show_alert=True)
        async with bj_lock:
            sess = bj_sessions.pop(uid, None)
        if not sess:
            return await answer_cb(call.id, "Session expired.", show_alert=True)
        cash_amt = calc_bj_cashout(sess)
        if cash_amt <= 0:
            return await answer_cb(call.id, "Cashout not available for current hand.", show_alert=True)
        await answer_cb(call.id, f"Cashed out {usd(cash_amt)}!", show_alert=False)
        chat_id = call.message.chat.id if call.message else uid
        msg_id = call.message.id if call.message else 0
        await finish_bj_game(uid, chat_id, msg_id, sess, "cashout", 0.0, fixed_payout=cash_amt)
        return

    # ---- Casino Game Callbacks ----
    if data.startswith("mode:"):
        _, game, stake_s, mode = data.split(":")
        stake = float(stake_s)
        if call.message:
            owner = msg_owner.get((call.message.chat.id, call.message.id))
            if owner and uid != owner:
                return await answer_cb(call.id, "This game belongs to another player!", show_alert=True)
        await answer_cb(call.id, show_alert=False)
        if call.message:
            await edit_msg(call.message.chat.id, call.message.id, target_screen_text(game), markup=target_screen_kb(game, stake, mode), owner_id=uid)
        return

    if data.startswith("back_mode:"):
        _, game, stake_s = data.split(":")
        stake = float(stake_s)
        if call.message:
            owner = msg_owner.get((call.message.chat.id, call.message.id))
            if owner and uid != owner:
                return await answer_cb(call.id, "This game belongs to another player!", show_alert=True)
        await answer_cb(call.id, show_alert=False)
        if call.message:
            await edit_msg(call.message.chat.id, call.message.id, mode_screen_text(game), markup=mode_screen_kb(game, stake), owner_id=uid)
        return

    if data.startswith("tgt:"):
        _, game, stake_s, mode, tgt_s = data.split(":")
        stake, target = float(stake_s), int(tgt_s)
        if call.message:
            owner = msg_owner.get((call.message.chat.id, call.message.id))
            if owner and uid != owner:
                return await answer_cb(call.id, "This game belongs to another player!", show_alert=True)
        user = await get_or_create_user(uid, call.from_user)
        if float(user.get("coin_balance", 0.0)) < stake:
            return await answer_cb(call.id, "Not enough coins!", show_alert=True)
        await answer_cb(call.id, show_alert=False)
        opp_kb = kb(
            [("Play with Bot", f"opp:{game}:{stake}:{mode}:{target}:bot", "success", "🤖"),
             ("Play with Player", f"opp:{game}:{stake}:{mode}:{target}:pvp", "primary", "👥")],
            [("Back", f"tgt_back:{game}:{stake}:{mode}", "danger", "❌")]
        )
        if call.message:
            await edit_msg(call.message.chat.id, call.message.id, f"{game_pe(game)} <b>Select opponent</b>\n\n{pe('💰')} <b>Bet:</b> {usd(stake)} {pe('🪙')}", markup=opp_kb, owner_id=uid)
        return

    if data.startswith("tgt_back:"):
        _, game, stake_s, mode = data.split(":")
        stake = float(stake_s)
        if call.message:
            owner = msg_owner.get((call.message.chat.id, call.message.id))
            if owner and uid != owner:
                return await answer_cb(call.id, "This game belongs to another player!", show_alert=True)
        await answer_cb(call.id, show_alert=False)
        if call.message:
            await edit_msg(call.message.chat.id, call.message.id, target_screen_text(game), markup=target_screen_kb(game, stake, mode), owner_id=uid)
        return

    if data.startswith("opp:"):
        _, game, stake_s, mode, tgt_s, who = data.split(":")
        stake, target = float(stake_s), int(tgt_s)
        if call.message:
            owner = msg_owner.get((call.message.chat.id, call.message.id))
            if owner and uid != owner:
                return await answer_cb(call.id, "This game belongs to another player!", show_alert=True)
        if uid in busy or uid in user_match or uid in bj_sessions:
            return await answer_cb(call.id, "You already have an active game!", show_alert=True)
        user = await get_or_create_user(uid, call.from_user)
        if float(user.get("coin_balance", 0.0)) < stake:
            return await answer_cb(call.id, "Not enough coins!", show_alert=True)
        busy.add(uid)
        try:
            gid = await db_open_game(uid, game, mode, stake, opponent=0 if who == "bot" else -1)
        except Exception as e:
            busy.discard(uid)
            return await answer_cb(call.id, str(e), show_alert=True)
        await answer_cb(call.id, show_alert=False)
        chat_id = call.message.chat.id if call.message else uid
        if call.message:
            asyncio.create_task(clear_buttons(chat_id, call.message.id))
        m = Match(game, mode, target, stake, (uid, 0 if who == "bot" else -1))
        sess = {
            "gid": gid, "gid_b": None, "chat_id": chat_id, "game": game,
            "mode": mode, "target": target, "stake": stake, "type": who,
            "ua": uid, "ub": None, "match": m, "turn_uid": uid,
            "u_rolls": [], "b_rolls": [], "round_num": 1, "rolling": False,
            "status": "waiting" if who == "pvp" else "playing",
            "created_at": time.time(), "last_action": time.time(),
            "prompt_msg_id": 0, "lock": asyncio.Lock()
        }
        matches[gid] = sess
        user_match[uid] = gid
        if who == "bot":
            sent = await send_msg(
                chat_id,
                f"{game_pe(game)} <b>Match started!</b> ({get_mode_label(mode)} · First to {target})\n\n{mention(uid)}, <b>your turn!</b>",
                markup=turn_kb(sess, show_bot_first=True, is_round_start=True),
                owner_id=uid
            )
            sess["prompt_msg_id"] = sent["message_id"] if sent else 0
        else:
            join_kb = kb([("Join Game", f"join:{gid}", "success", "🤝")])
            sent = await send_msg(chat_id, f"{game_pe(game)} {mention(uid)} <b>created a PvP match!</b>\n\n{pe('💰')} <b>Bet:</b> {usd(stake)} {pe('🪙')}", markup=join_kb, owner_id=uid)
            sess["prompt_msg_id"] = sent["message_id"] if sent else 0
        return

    if data.startswith("join:"):
        gid = data.split(":")[1]
        sess = matches.get(gid)
        if not sess or sess.get("status") != "waiting":
            return await answer_cb(call.id, "Match is no longer available.", show_alert=True)
        if uid == sess["ua"]:
            return await answer_cb(call.id, "You cannot join your own match!", show_alert=True)
        if uid in busy or uid in user_match or uid in bj_sessions:
            return await answer_cb(call.id, "Finish your current game first!", show_alert=True)
        user = await get_or_create_user(uid, call.from_user)
        if float(user.get("coin_balance", 0.0)) < sess["stake"]:
            return await answer_cb(call.id, "Not enough coins!", show_alert=True)
        busy.add(uid)
        try:
            gid_b = await db_open_game(uid, sess["game"], sess["mode"], sess["stake"], opponent=sess["ua"])
        except Exception as e:
            busy.discard(uid)
            return await answer_cb(call.id, str(e), show_alert=True)
        await answer_cb(call.id, show_alert=False)
        sess["gid_b"] = gid_b
        sess["ub"] = uid
        sess["status"] = "playing"
        sess["match"].players = (sess["ua"], uid)
        user_match[uid] = gid
        sess["last_action"] = time.time()
        if sess.get("prompt_msg_id"):
            asyncio.create_task(clear_buttons(sess["chat_id"], sess["prompt_msg_id"]))
        sent = await send_msg(
            sess["chat_id"],
            f"{game_pe(sess['game'])} {mention(sess['ua'])} <b>vs</b> {mention(uid)}!\n\n{mention(sess['ua'])}, <b>your turn!</b>",
            markup=turn_kb(sess, is_round_start=True),
            owner_id=sess["ua"]
        )
        sess["prompt_msg_id"] = sent["message_id"] if sent else 0
        return

    if data.startswith("roll:"):
        _, gid, order = data.split(":")
        sess = matches.get(gid)
        if not sess or sess.get("status") != "playing":
            return await answer_cb(call.id, "Game ended or expired.", show_alert=True)
        if uid != sess.get("turn_uid"):
            return await answer_cb(call.id, "It's not your turn right now!", show_alert=True)
        await answer_cb(call.id, show_alert=False)
        reply_to = call.message.id if call.message else None
        asyncio.create_task(handle_roll_button(sess, uid, order, reply_to_id=reply_to))
        return

    if data.startswith("cashout:"):
        gid = data.split(":")[1]
        sess = matches.get(gid)
        if not sess or sess.get("status") != "playing":
            return await answer_cb(call.id, "Match already ended.", show_alert=True)
        if uid != sess["ua"]:
            return await answer_cb(call.id, "Only the player can cash out!", show_alert=True)
        cash_amt = calc_cashout(sess["stake"], sess["match"].score[0], sess["match"].score[1], sess["target"])
        if cash_amt <= 0:
            return await answer_cb(call.id, "Cashout not available right now.", show_alert=True)
        await answer_cb(call.id, f"Cashed out {usd(cash_amt)}!", show_alert=False)
        await finish_match(sess, cash_amt, cashed_out=True, reply_to_id=call.message.id if call.message else None)
        return

    # ---- Menu & Leaderboard Callbacks ----
    lang = await get_lang(uid)
    tr = TR.get(lang, TR["en"])
    is_private_cb = bool(call.message and call.message.chat.type == enums.ChatType.PRIVATE)

    if data.startswith("ldb_view:"):
        parts = data.split(":")
        scope = parts[1] if len(parts) > 1 else "all"
        metric = parts[2] if len(parts) > 2 else "message"
        text = await generate_scoped_leaderboard(scope=scope, metric=metric)
        btns = build_leaderboard_kb(tr, scope=scope, metric=metric, is_private=is_private_cb)
        await answer_cb(call.id, show_alert=False)
        if call.message:
            await edit_msg(call.message.chat.id, call.message.id, text, markup=btns, owner_id=uid, disable_web_page_preview=True)
        return

    if data == "menu_main":
        if call.message:
            owner = msg_owner.get((call.message.chat.id, call.message.id))
            if owner and uid != owner:
                return await answer_cb(call.id, tr["not_your_btn"], show_alert=True)
        await answer_cb(call.id, show_alert=False)
        user = await get_or_create_user(uid, call.from_user)
        welcome_body = tr["welcome"].format(tag=REQUIRED_USERNAME_TAG, link=user.get("bio_link") or "No Link Generated")
        if call.message:
            await edit_msg(call.message.chat.id, call.message.id, welcome_body, markup=get_main_menu(lang), owner_id=uid, disable_web_page_preview=True)
        return

    if data == "menu_verify":
        if call.message:
            owner = msg_owner.get((call.message.chat.id, call.message.id))
            if owner and uid != owner:
                return await answer_cb(call.id, tr["not_your_btn"], show_alert=True)
        if await is_ip_verified(uid):
            await mark_user_permanently_verified(uid)
            await answer_cb(call.id, "Already verified!", show_alert=False)
            if call.message:
                await edit_msg(call.message.chat.id, call.message.id, tr["verify_ok"], markup=kb([(tr["btn_back"], "menu_main", "danger", "🔙")]), owner_id=uid)
            return
        if not await is_bot_banned(uid):
            await answer_cb(call.id, show_alert=False)
            await send_auto_verify_prompt(call.message.chat.id if call.message else uid, uid, force=True)
            return
        user_data = await get_or_create_user(uid, call.from_user)
        try:
            chat_info = await asyncio.wait_for(app.get_chat(uid), timeout=5)
        except Exception:
            chat_info = None
        full_name = f"{call.from_user.first_name or ''} {call.from_user.last_name or ''}".lower()
        name_ok = REQUIRED_USERNAME_TAG.lower() in full_name
        bio_link = (user_data.get("bio_link") or "").strip()
        bio_ok = bool(bio_link and chat_info and bio_link in (chat_info.bio or ""))
        if name_ok and bio_ok:
            await mark_user_permanently_verified(uid)
            await answer_cb(call.id, "Verified!", show_alert=False)
            msg_txt = tr["verify_ok"]
        else:
            await answer_cb(call.id, "Verification failed!", show_alert=True)
            msg_txt = tr["verify_fail"].format(tag=REQUIRED_USERNAME_TAG)
        if call.message:
            await edit_msg(call.message.chat.id, call.message.id, msg_txt, markup=kb([(tr["btn_back"], "menu_main", "danger", "🔙")]), owner_id=uid)
        return

    if data == "menu_affiliate":
        conf = await get_config()
        if not conf.get("affiliate_enabled", True):
            return await answer_cb(call.id, "Affiliate system is currently disabled.", show_alert=True)
        await answer_cb(call.id, show_alert=False)
        user = await get_or_create_user(uid, call.from_user)
        invite_link = user.get("affiliate_link")
        if not invite_link:
            try:
                invite = await asyncio.wait_for(
                    app.create_chat_invite_link(TRACK_GROUP_ID, name=f"Affiliate_{uid}", creates_join_request=True),
                    timeout=5
                )
                invite_link = invite.invite_link
                await users_db.update_one({"user_id": uid}, {"$set": {"affiliate_link": invite_link}})
            except Exception:
                invite_link = "Error creating link"
        markup = kb(
            [("Affiliate Status", "menu_aff_stats", "primary", "📊")],
            [(tr["btn_back"], "menu_main", "danger", "🔙")]
        )
        if call.message:
            await edit_msg(call.message.chat.id, call.message.id, tr["affiliate_link"].format(link=invite_link), markup=markup, owner_id=uid, disable_web_page_preview=True)
        return

    if data == "menu_aff_stats":
        await answer_cb(call.id, show_alert=False)
        user = await get_or_create_user(uid, call.from_user)
        conf = await get_config()
        real_aff = len(user.get("affiliates", []))
        left_aff = len(user.get("left_affiliates", []))
        fake_aff = len(user.get("fake_affiliates", []))
        text = tr["affiliate_stats"].format(real=real_aff, left=left_aff, fake=fake_aff, reward=conf.get("affiliate_reward", 3.0), req=conf.get("affiliate_req", 100))
        if call.message:
            await edit_msg(call.message.chat.id, call.message.id, text, markup=kb([(tr["btn_back"], "menu_affiliate", "danger", "🔙")]), owner_id=uid)
        return

    if data == "menu_leaderboard":
        await answer_cb(call.id, show_alert=False)
        text = await generate_scoped_leaderboard(scope="all", metric="message")
        btns = build_leaderboard_kb(tr, scope="all", metric="message", is_private=is_private_cb)
        if call.message:
            await edit_msg(call.message.chat.id, call.message.id, text, markup=btns, owner_id=uid, disable_web_page_preview=True)
        return

    if data in ["ldb_coins", "ldb_coins_daily", "ldb_coins_weekly", "ldb_coins_monthly"]:
        await answer_cb(call.id, show_alert=False)
        scope_map = {
            "ldb_coins": "all",
            "ldb_coins_daily": "daily",
            "ldb_coins_weekly": "weekly",
            "ldb_coins_monthly": "monthly",
        }
        sc = scope_map.get(data, "all")
        text = await generate_scoped_leaderboard(scope=sc, metric="coins")
        btns = build_leaderboard_kb(tr, scope=sc, metric="coins", is_private=is_private_cb)
        if call.message:
            await edit_msg(call.message.chat.id, call.message.id, text, markup=btns, owner_id=uid, disable_web_page_preview=True)
        return

    if data in ["ldb_msgs", "ldb_msgs_daily", "ldb_msgs_weekly", "ldb_msgs_monthly"]:
        await answer_cb(call.id, show_alert=False)
        scope_map = {
            "ldb_msgs": "all",
            "ldb_msgs_daily": "daily",
            "ldb_msgs_weekly": "weekly",
            "ldb_msgs_monthly": "monthly",
        }
        sc = scope_map.get(data, "all")
        text = await generate_scoped_leaderboard(scope=sc, metric="message")
        btns = build_leaderboard_kb(tr, scope=sc, metric="message", is_private=is_private_cb)
        if call.message:
            await edit_msg(call.message.chat.id, call.message.id, text, markup=btns, owner_id=uid, disable_web_page_preview=True)
        return

    if data == "menu_draw":
        conf = await get_config()
        if not conf.get("draw_enabled", True):
            return await answer_cb(call.id, "Draw now disabled, soon coming.", show_alert=True)
        await answer_cb(call.id, show_alert=False)
        draw_data = await config_db.find_one({"_id": "latest_draw"})
        if not draw_data or not draw_data.get("winners"):
            text = tr["draw_none"]
        else:
            winners_text = ""
            for i, wid in enumerate(draw_data["winners"], 1):
                u_doc = await users_db.find_one({"user_id": wid})
                name = await fetch_real_name(wid, u_doc.get("name") if u_doc else None)
                winners_text += f"{i}. {html.escape(name)}\n"
            text = tr["draw_res"].format(time=draw_data["time"], total=draw_data["total"], amt=draw_data.get("amount", 2.0), winners=winners_text or "None\n")
        if call.message:
            await edit_msg(call.message.chat.id, call.message.id, text, markup=kb([(tr["btn_back"], "menu_main", "danger", "🔙")]), owner_id=uid, disable_web_page_preview=True)
        return

    if data == "menu_support":
        if uid in active_tickets or uid in pending_tickets:
            return await answer_cb(call.id, tr["sup_pending"], show_alert=True)
        await answer_cb(call.id, show_alert=False)
        user_states[uid] = {"state": "wait_for_support"}
        if call.message:
            await edit_msg(call.message.chat.id, call.message.id, tr["sup_ask"], markup=kb([(tr["btn_back"], "menu_main", "danger", "🔙")]), owner_id=uid)
        return

    if data == "menu_lang":
        await answer_cb(call.id, show_alert=False)
        btns = kb(
            [("English", "lang_en", "primary", "🇬🇧"), ("Русский", "lang_ru", "danger", "🇷🇺")],
            [("Hindi", "lang_hi", "success", "🇮🇳")],
            [(tr["btn_back"], "menu_main", "danger", "🔙")]
        )
        if call.message:
            await edit_msg(call.message.chat.id, call.message.id, "Select your language / Выберите язык / Choose language:", markup=btns, owner_id=uid)
        return

    if data.startswith("lang_"):
        new_lang = data.split("_")[1]
        if new_lang in TR:
            user_langs[uid] = new_lang
            await users_db.update_one({"user_id": uid}, {"$set": {"lang": new_lang}}, upsert=True)
            await answer_cb(call.id, "Language updated!", show_alert=False)
            user = await get_or_create_user(uid, call.from_user)
            welcome_body = TR[new_lang]["welcome"].format(tag=REQUIRED_USERNAME_TAG, link=user.get("bio_link") or "No Link Generated")
            if call.message:
                await edit_msg(call.message.chat.id, call.message.id, f"{TR[new_lang]['lang_set']}\n\n{welcome_body}", markup=get_main_menu(new_lang), owner_id=uid, disable_web_page_preview=True)
        return

    if data == "claim_bonus":
        u_doc = await get_or_create_user(uid, call.from_user)
        now_ts = time.time()
        last_claim = float(u_doc.get("last_bonus_claim", 0) or 0)
        rem = BONUS_COOLDOWN_SECONDS - (now_ts - last_claim)
        if rem > 0:
            hrs, r_sec = divmod(int(rem), 3600)
            mins, secs = divmod(r_sec, 60)
            return await answer_cb(call.id, f"Bonus available in {hrs}h {mins}m {secs}s!", show_alert=True)

        total_refs = len(u_doc.get("affiliates", []))
        ref_offset = int(u_doc.get("bonus_ref_offset", 0) or 0)
        new_refs_since_claim = max(0, total_refs - ref_offset)
        bonus_amt = calc_bonus_coins(new_refs_since_claim)

        await users_db.update_one(
            {"user_id": uid},
            {"$set": {"last_bonus_claim": now_ts, "bonus_ref_offset": total_refs}}
        )
        if await is_bot_banned(uid):
            return await answer_cb(call.id, "Bonus timer reset, but bot-banned accounts cannot receive rewards.", show_alert=True)

        await users_db.update_one({"user_id": uid}, {"$inc": {"coin_balance": bonus_amt}})
        await answer_cb(call.id, f"Claimed {bonus_amt:,} Coins! Next claim in 4 hours.", show_alert=True)
        if call.message:
            await edit_msg(
                call.message.chat.id,
                call.message.id,
                f"{pe('✅')} <b>Bonus Claimed!</b>\n\n{pe('🪙')} You received <b>+{bonus_amt:,} Coins</b> (Base 1,500 + {new_refs_since_claim} new refs × 250).\n{pe('⏱')} Next claim available in <b>4 hours</b>.",
                owner_id=uid
            )
        return

    # ---- Ticket & Withdrawal Callbacks ----
    if data.startswith("tkt_acc_"):
        if not await is_admin(uid):
            return await answer_cb(call.id, "Admin only.", show_alert=True)
        target_uid = int(data.split("_")[2])
        if target_uid in active_tickets:
            return await answer_cb(call.id, "Ticket already accepted.", show_alert=True)
        tkt_info = pending_tickets.pop(target_uid, None)
        active_tickets[uid] = target_uid
        active_tickets[target_uid] = uid
        await answer_cb(call.id, "Ticket accepted!", show_alert=False)
        for a_id, a_mid in admin_ticket_msgs.get(target_uid, []):
            try:
                await edit_msg(a_id, a_mid, f"{pe('✅')} Ticket accepted by admin <code>{uid}</code>.")
            except Exception:
                pass
        admin_ticket_msgs.pop(target_uid, None)
        t_lang = await get_lang(target_uid)
        try:
            await send_msg(target_uid, TR[t_lang]["tkt_joined"])
        except Exception:
            pass
        if call.message:
            await send_msg(call.message.chat.id, f"{pe('👨‍💻')} Connected to user <code>{target_uid}</code>. Send messages here; use /close to end.")
        return

    if data.startswith("tkt_rej_"):
        if not await is_admin(uid):
            return await answer_cb(call.id, "Admin only.", show_alert=True)
        target_uid = int(data.split("_")[2])
        tkt_info = pending_tickets.pop(target_uid, None)
        tkt_id = tkt_info["tkt_id"] if tkt_info else "Ticket"
        await answer_cb(call.id, "Ticket rejected.", show_alert=False)
        for a_id, a_mid in admin_ticket_msgs.get(target_uid, []):
            try:
                await edit_msg(a_id, a_mid, f"{pe('❌')} Ticket {tkt_id} rejected by admin <code>{uid}</code>.")
            except Exception:
                pass
        admin_ticket_msgs.pop(target_uid, None)
        t_lang = await get_lang(target_uid)
        try:
            await send_msg(target_uid, TR[t_lang]["tkt_rejected"].format(tkt=tkt_id))
        except Exception:
            pass
        return

    if data == "wd_method_redcube":
        st = user_states.get(uid)
        if not st or st.get("state") != "wait_for_method":
            return await answer_cb(call.id, "Session expired.", show_alert=True)
        user_states[uid] = {"state": "wait_for_address", "method": "Redcube Wallet", "amount": st["amount"]}
        await answer_cb(call.id, show_alert=False)
        if call.message:
            await edit_msg(call.message.chat.id, call.message.id, f"{pe('🏦')} <b>Method:</b> Redcube Wallet\n\nPlease send your <b>Redcube Wallet address / details</b>:", owner_id=uid)
        return

    if data.startswith("wd_app_"):
        if not await is_admin(uid):
            return await answer_cb(call.id, "Admin only.", show_alert=True)
        target_uid = int(data.split("_")[2])
        if target_uid not in pending_withdrawals:
            return await answer_cb(call.id, "Already processed.", show_alert=True)
        user_states[uid] = {"state": "wait_for_tx_link", "target_uid": target_uid}
        await answer_cb(call.id, show_alert=False)
        if call.message:
            await send_msg(call.message.chat.id, f"{pe('🔗')} Please send the <b>Transaction Link / Hash</b> to approve withdrawal for user <code>{target_uid}</code>:", reply_to=call.message.id)
        return

    if data.startswith("wd_rej_"):
        if not await is_admin(uid):
            return await answer_cb(call.id, "Admin only.", show_alert=True)
        target_uid = int(data.split("_")[2])
        if target_uid not in pending_withdrawals:
            return await answer_cb(call.id, "Already processed.", show_alert=True)
        user_states[uid] = {"state": "wait_for_rej_reason", "target_uid": target_uid}
        await answer_cb(call.id, show_alert=False)
        if call.message:
            await send_msg(call.message.chat.id, f"{pe('✏️')} Please enter the <b>Rejection Reason</b> for user <code>{target_uid}</code>:", reply_to=call.message.id)
        return

    if data.startswith("wd_ref_yes_"):
        if not await is_admin(uid):
            return await answer_cb(call.id, "Admin only.", show_alert=True)
        target_uid = int(data.split("_")[3])
        wd_info = pending_withdrawals.pop(target_uid, None)
        if not wd_info:
            return await answer_cb(call.id, "Already handled.", show_alert=True)
        amt = wd_info["amount"]
        reason = wd_info.get("reason", "Rejected")
        await users_db.update_one({"user_id": target_uid}, {"$inc": {"balance": amt}})
        await answer_cb(call.id, "Refunded & Rejected!", show_alert=False)
        t_lang = await get_lang(target_uid)
        try:
            await send_msg(target_uid, TR[t_lang]["wd_rej_refund"].format(amount=usd(amt), reason=reason))
        except Exception:
            pass
        rejector_tag = format_admin_tag(uid, call.from_user)
        panel_rej_txt = (
            f"{pe('❌')} <b>WITHDRAW REJECTED (REFUNDED)</b>\n\n"
            f"• <b>Rejected By:</b> {rejector_tag}\n"
            f"• <b>User:</b> <a href='tg://user?id={target_uid}'>{wd_info.get('user_name', 'User')}</a> (<code>{target_uid}</code>)\n"
            f"• <b>Amount:</b> ${usd(amt)}\n"
            f"• <b>Reason:</b> {reason}"
        )
        await _update_all_admin_wd_panels(wd_info, panel_rej_txt)
        if call.message:
            await edit_msg(call.message.chat.id, call.message.id, f"{pe('❌')} Withdrawal rejected and refunded to <code>{target_uid}</code>.")
        return

    if data.startswith("wd_ref_no_"):
        if not await is_admin(uid):
            return await answer_cb(call.id, "Admin only.", show_alert=True)
        target_uid = int(data.split("_")[3])
        wd_info = pending_withdrawals.pop(target_uid, None)
        if not wd_info:
            return await answer_cb(call.id, "Already handled.", show_alert=True)
        amt = wd_info["amount"]
        reason = wd_info.get("reason", "Rejected")
        await answer_cb(call.id, "Rejected without refund.", show_alert=False)
        t_lang = await get_lang(target_uid)
        try:
            await send_msg(target_uid, TR[t_lang]["wd_rej_norefund"].format(amount=usd(amt), reason=reason))
        except Exception:
            pass
        rejector_tag = format_admin_tag(uid, call.from_user)
        panel_rej_txt = (
            f"{pe('❌')} <b>WITHDRAW REJECTED (NO REFUND)</b>\n\n"
            f"• <b>Rejected By:</b> {rejector_tag}\n"
            f"• <b>User:</b> <a href='tg://user?id={target_uid}'>{wd_info.get('user_name', 'User')}</a> (<code>{target_uid}</code>)\n"
            f"• <b>Amount:</b> ${usd(amt)}\n"
            f"• <b>Reason:</b> {reason}"
        )
        await _update_all_admin_wd_panels(wd_info, panel_rej_txt)
        if call.message:
            await edit_msg(call.message.chat.id, call.message.id, f"{pe('❌')} Withdrawal rejected (no refund) for <code>{target_uid}</code>.")
        return


# ================= WEB APP AUTO-VERIFICATION & ALT IP SERVER =================
async def _handle_verify_webapp_page(request: web.Request) -> web.Response:
    uid_raw = request.query.get("uid", "")
    html_page = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Verifying Account...</title>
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
      border: 1px solid #334155;
      border-radius: 16px;
      padding: 28px 22px;
      max-width: 380px;
      width: 100%;
      box-shadow: 0 12px 30px rgba(0,0,0,0.35);
    }}
    .spinner {{
      width: 38px;
      height: 38px;
      border: 4px solid #334155;
      border-top-color: #22c55e;
      border-radius: 50%;
      animation: spin 0.85s linear infinite;
      margin: 0 auto 16px;
    }}
    @keyframes spin {{ to {{ transform: rotate(360deg); }} }}
    .ok {{ color: #4ade80; font-weight: 600; }}
    .err {{ color: #f87171; font-weight: 600; }}
    p {{ color: #cbd5e1; font-size: 14px; line-height: 1.5; margin: 8px 0 0; }}
  </style>
</head>
<body>
  <div class="card">
    <div id="spinner" class="spinner"></div>
    <h2 id="title">Verifying your account...</h2>
    <p id="desc">Please wait a moment while we complete automatic verification.</p>
  </div>
  <script>
    (async function() {{
      const tgApp = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
      if (tgApp) {{
        tgApp.ready();
        tgApp.expand();
      }}
      const initData = tgApp ? (tgApp.initData || "") : "";
      const fallbackUid = "{html.escape(uid_raw)}";
      try {{
        const resp = await fetch("/api/verify-auto", {{
          method: "POST",
          headers: {{ "Content-Type": "application/json" }},
          body: JSON.stringify({{ initData: initData, uid: fallbackUid }})
        }});
        const data = await resp.json();
        document.getElementById("spinner").style.display = "none";
        if (resp.ok && data.ok) {{
          document.getElementById("title").innerHTML = '<span class="ok">Verification Complete!</span>';
          document.getElementById("desc").textContent = "Your account is now verified. You can return to Telegram.";
          setTimeout(() => {{
            if (tgApp) tgApp.close();
          }}, 1200);
        }} else {{
          document.getElementById("title").innerHTML = '<span class="err">Verification Failed</span>';
          document.getElementById("desc").textContent = data.error || "Please open this button inside Telegram.";
        }}
      }} catch (e) {{
        document.getElementById("spinner").style.display = "none";
        document.getElementById("title").innerHTML = '<span class="err">Network Error</span>';
        document.getElementById("desc").textContent = "Could not reach verification server. Please try again.";
      }}
    }})();
  </script>
</body>
</html>"""
    return web.Response(text=html_page, content_type="text/html")


async def _handle_verify_auto_api(request: web.Request) -> web.Response:
    try:
        payload = await request.json()
    except Exception:
        payload = {}

    init_data = (payload.get("initData") or "").strip()
    uid_raw = payload.get("uid")
    fallback_uid = int(uid_raw) if str(uid_raw or "").isdigit() else None

    valid, uid, u_obj = verify_telegram_webapp_init_data(init_data, fallback_uid=fallback_uid)
    if not valid or not uid:
        return web.json_response({"ok": False, "error": "Invalid or missing Telegram WebApp session."}, status=401)

    client_ip = get_client_ip(request)
    full_name = (u_obj.get("first_name") or "").strip()
    if u_obj.get("last_name"):
        full_name = f"{full_name} {u_obj['last_name']}".strip()
    if not full_name:
        full_name = "User"

    existing_doc = await users_db.find_one({"user_id": uid}) or {}
    was_already_verified = bool(existing_doc.get("ip_verified") is True or existing_doc.get("verified") is True)

    extra_fields = {
        "name": full_name,
        "username": u_obj.get("username"),
    }
    if client_ip and client_ip != "unknown":
        extra_fields["last_ip"] = client_ip

    await mark_user_permanently_verified(uid, extra_set=extra_fields, set_on_insert={"name": full_name})
    user_names[uid] = full_name

    if not was_already_verified and client_ip and client_ip != "unknown":
        try:
            updated_doc = await users_db.find_one({"user_id": uid}) or {}
            alt_docs = await find_linked_alt_accounts(uid, updated_doc)
            if alt_docs:
                asyncio.create_task(alert_admins_alt_ip(uid, u_obj, client_ip, alt_docs))
        except Exception as e:
            print(f"[alt ip check error] uid={uid}: {e}")

    if not was_already_verified:
        try:
            await send_msg(uid, f"{pe('✅')} <b>Account Verified!</b> Your account has been verified and saved permanently.")
        except Exception:
            pass

    return web.json_response({"ok": True, "user_id": uid, "already_verified": was_already_verified})


async def start_keepalive_server():
    async def health(request):
        return web.Response(text="Bot is alive and running!")

    app_web = web.Application()
    app_web.router.add_get("/", health)
    app_web.router.add_get("/health", health)
    app_web.router.add_get("/verify-app", _handle_verify_webapp_page)
    app_web.router.add_post("/api/verify-auto", _handle_verify_auto_api)

    runner = web.AppRunner(app_web)
    await runner.setup()
    port = int(os.environ.get("PORT", 8080))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    print(f"🌐 Keep-alive & Verification WebApp server running on port {port}")


# ================= MAIN EXECUTION =================
async def main():
    await start_keepalive_server()
    await app.start()
    try:
        me = await app.get_me()
        if me:
            globals()["BOT_ID"] = int(me.id)
            if me.username:
                globals()["BOT_USERNAME"] = me.username
    except Exception:
        pass
    print(f"🚀 Advanced56Bot Started Successfully (@{BOT_USERNAME or 'Bot'})!")
    try:
        pre_verified = await users_db.find(
            {"$or": [{"ip_verified": True}, {"verified": True}]},
            {"user_id": 1}
        ).to_list(length=None)
        for doc in pre_verified:
            if doc.get("user_id"):
                verified_users_cache.add(int(doc["user_id"]))
        print(f"🔐 Loaded {len(verified_users_cache)} already-verified users into cache.")
    except Exception:
        pass
    asyncio.create_task(sync_existing_group_members_to_db(app))
    asyncio.create_task(sweeper())
    asyncio.create_task(weekly_race_timer_task())
    asyncio.create_task(weekly_refferal_race_timer_task())
    asyncio.create_task(background_verification_check())

    active_gws = await giveaways_db.find({"status": "active"}).to_list(length=None)
    for gw in active_gws:
        start_giveaway_countdown(gw["_id"])

    await idle()
    await app.stop()
    if HTTP_SESSION and not HTTP_SESSION.closed:
        await HTTP_SESSION.close()


if __name__ == "__main__":
    try:
        loop.run_until_complete(main())
    except KeyboardInterrupt:
        print("Bot stopped.")

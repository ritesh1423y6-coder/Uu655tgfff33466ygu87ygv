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
BANNED_PROMOS = ["@raika", "@dices", "@booplay", "@axoms", "@StarkCasiinoBot" , "@BetHeisenGroup"]
CASINO_NAME = "@Redcube"
RAIN_STICKER_PACK = "redcube_stickers"
RAIN_MINI_APP_SHORT_NAME = os.environ.get("RAIN_MINI_APP_SHORT_NAME", "").strip()

BONUS_COOLDOWN_SECONDS = 4 * 3600  # 4 hours
BASE_BONUS_COINS = 1500
EXTRA_REF_COINS = 250
VERIFY_PROMPT_COOLDOWN = 300  # 5 minutes cooldown so verification never spams

# ================= HTTP SESSION & GAME STATE =================
HTTP_SESSION: aiohttp.ClientSession | None = None
BOT_USERNAME: str = ""
BOT_ID: int = 0
_helper_rr_index: int = 0
RAIN_STICKER_FILE_ID_CACHE: str | None = None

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


async def del_msg_later(chat_id: int, message_id: int, delay: int = 60):
    await asyncio.sleep(delay)
    await del_msg(chat_id, message_id)


async def answer_cb(cb_id: str, text: str = None, show_alert: bool = True):
    try:
        await tg("answerCallbackQuery", callback_query_id=cb_id, text=text, show_alert=show_alert, retries=0)
    except Exception:
        pass


async def get_rain_sticker_file_id() -> str | None:
    global RAIN_STICKER_FILE_ID_CACHE
    if RAIN_STICKER_FILE_ID_CACHE:
        return RAIN_STICKER_FILE_ID_CACHE
    try:
        res = await tg("getStickerSet", name=RAIN_STICKER_PACK, retries=0)
        stickers = res.get("stickers") or []
        if not stickers:
            return None
        # Prefer sticker whose emoji matches rain/coin/money
        rain_emojis = {"🌧", "⛈", "☔", "💰", "🪙", "💸", "🤑", "💧"}
        for st in stickers:
            if (st.get("emoji") or "") in rain_emojis and st.get("file_id"):
                RAIN_STICKER_FILE_ID_CACHE = st["file_id"]
                return RAIN_STICKER_FILE_ID_CACHE
        RAIN_STICKER_FILE_ID_CACHE = stickers[0].get("file_id")
        return RAIN_STICKER_FILE_ID_CACHE
    except Exception as e:
        print(f"[get_rain_sticker_file_id error]: {e}")
        return None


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


# ================= AUTO WEB APP VERIFICATION (ONE-TIME DB LOCK) =================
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
            "<b>Tap the button below to open the bot and verify your account.</b>"
        )
    else:
        text = (
            f"{pe('🛡')} <b>Account Verification Required</b>\n\n"
            "<b>Tap Verify below — your account will verify automatically as soon as the Web App opens.</b>"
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


async def has_required_name_and_bio(uid: int, user_obj=None) -> tuple[bool, str]:
    if await is_admin(uid):
        return True, ""
    try:
        u_chat = await asyncio.wait_for(app.get_chat(uid), timeout=4)
    except Exception:
        u_chat = None

    first_n = (getattr(user_obj, "first_name", None) if user_obj else None) or (getattr(u_chat, "first_name", None) if u_chat else None) or ""
    last_n = (getattr(user_obj, "last_name", None) if user_obj else None) or (getattr(u_chat, "last_name", None) if u_chat else None) or ""
    full_name = f"{first_n} {last_n}".lower()
    if REQUIRED_USERNAME_TAG.lower() not in full_name:
        return False, f"Name must contain {REQUIRED_USERNAME_TAG}!"

    bio_txt = ((getattr(u_chat, "bio", None) if u_chat else None) or "").lower()
    if GROUP_INVITE_LINK.lower() not in bio_txt:
        return False, f"Bio must contain the group link ({GROUP_INVITE_LINK})!"

    return True, ""


# ================= PREMIUM EMOJIS / LANGUAGE DICTIONARY =================
TR = {
    "en": {
        "welcome_head": f"Welcome <b>{{name}}</b>! {pe('👋')}\n\n",
        "welcome": f"{pe('✅')} <b>Welcome to the Tracker Bot!</b>\n\nTo verify your account:\n1. Add <code>{{tag}}</code> to your Telegram Name.\n2. Add this link to your Bio: {{link}}\n\nUse the buttons below to navigate.",
        "lang_set": f"{pe('✅')} Language set to English.",
        "verify_ok": f"{pe('✅')} <b>Verification Successful!</b> Your name and bio are now being tracked.",
        "verify_fail": f"{pe('❌')} <b>Verification Failed:</b>\nPlease ensure your name contains <code>{{tag}}</code> and your bio has the tracking link.",
        "help": f"{pe('✏️')} <b>Available Commands:</b>\n/start - Open Menu\n/lang - Change Language\n/verify - Verify profile\n/affiliate - Get referral link\n/leaderboard - View Activity\n/bal - Check balance\n/bonus - Claim free coins\n/tip - Tip coins to a user\n/bj - Play Blackjack\n/plinko - Play Plinko Web App\n/mines - Play Mines Web App\n/duo - Show your duo card\n/reqduo - Request a duo\n/rep - Give daily rep to a duo\n/duoname - Set duo group name\n/duostyle - Change duo card style\n/unduo - End your duo\n/support - Contact support\n/close - Close active ticket\n/profile - View Stats",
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
        "help": f"{pe('✏️')} <b>Available Commands:</b>\n/start - Open Menu\n/lang - Change Language\n/verify - Verify profile\n/affiliate - Get referral link\n/leaderboard - View Activity\n/bal - Check balance\n/bonus - Claim free coins\n/tip - Tip coins to a user\n/bj - Play Blackjack\n/plinko - Play Plinko Web App\n/mines - Play Mines Web App\n/duo - Show your duo card\n/reqduo - Request a duo\n/rep - Give daily rep to a duo\n/duoname - Set duo group name\n/duostyle - Change duo card style\n/unduo - End your duo\n/support - Contact support\n/close - Close active ticket\n/profile - View Stats",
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
            "refferal_race_enabled": False,
            "duo_prizes_enabled": True,
            "duo_prize_1": 10.0,
            "duo_prize_2": 8.0,
            "duo_prize_3": 6.0,
        }
        try:
            await config_db.insert_one({"_id": "settings", **conf})
        except Exception:
            pass
    else:
        conf.setdefault("duo_prizes_enabled", True)
        conf.setdefault("duo_prize_1", 10.0)
        conf.setdefault("duo_prize_2", 8.0)
        conf.setdefault("duo_prize_3", 6.0)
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


def get_duo_group_name(duo: dict) -> str:
    raw = (duo.get("duo_name") or "").strip()
    return raw if raw else "Unknown Duo"


async def get_user_duo(uid: int) -> dict | None:
    return await duos_db.find_one({"users": uid, "active": True})


def _duo_level_from_xp(xp: int) -> tuple[int, int, int]:
    xp_val = max(0, int(xp or 0))
    level = (xp_val // 100) + 1
    into_lvl = xp_val % 100
    return level, into_lvl, 100


async def get_duo_prizes_config() -> tuple[bool, list[float]]:
    conf = await get_config()
    enabled = bool(conf.get("duo_prizes_enabled", True))
    p1 = float(conf.get("duo_prize_1", 10.0) or 0.0)
    p2 = float(conf.get("duo_prize_2", 8.0) or 0.0)
    p3 = float(conf.get("duo_prize_3", 6.0) or 0.0)
    return enabled, [p1, p2, p3]


async def process_duo_message_activity(uid: int, user_obj=None):
    now = time.time()
    today_str = str(datetime.date.today())
    yesterday_str = str(datetime.date.today() - datetime.timedelta(days=1))

    pts_inc = 0 if await is_bot_banned(uid) else 5
    if pts_inc > 0:
        await users_db.update_one({"user_id": uid}, {"$inc": {"points": pts_inc}})

    last_xp_ts = duo_xp_cooldown.get(uid, 0.0)
    if (now - last_xp_ts) < 30.0:
        return
    duo_xp_cooldown[uid] = now

    duo = await get_user_duo(uid)
    if not duo:
        return

    u1, u2 = duo["users"][0], duo["users"][1]
    day_map = dict(duo.get("daily_chat_days") or {})
    day_map[today_str] = True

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
    duo_group_name = html.escape(get_duo_group_name(duo))
    duo_type = html.escape(str(duo.get("duo_type") or "Friends"))
    style_key = str(duo.get("style", "classic"))
    style_name = html.escape(DUO_STYLES.get(style_key, style_key.title()))
    streak = int(duo.get("streak", 0) or 0)
    rep = int(duo.get("rep", 0) or 0)
    xp_val = int(duo.get("xp", 0) or 0)
    gold_badge = f" {pe('👑')} <b>GOLD CARD (#1)</b>" if rank == 1 else ""
    rank_line = f"{pe('🏆')} <b>Rank:</b> #{rank}{gold_badge}\n" if rank else ""

    return (
        f"{pe('👥')} <b>DUO CARD</b> [{style_name}]{gold_badge}\n\n"
        f"{pe('💡')} <b>Duo Name:</b> <b>{duo_group_name}</b>\n"
        f"{pe('🤝')} <b>Type:</b> <b>{duo_type}</b>\n"
        f"{pe('👤')} <b>Partners:</b> <a href='tg://user?id={u1}'>{n1}</a> ♥ <a href='tg://user?id={u2}'>{n2}</a>\n"
        f"{rank_line}"
        f"{pe('📈')} <b>Daily Streak:</b> {streak} day(s)\n"
        f"{pe('⭐')} <b>Level:</b> {lvl} (<code>{xp_val}</code> XP · {into_lvl}/{req_lvl})\n"
        f"{pe('💎')} <b>Reputation:</b> {rep}"
    )


async def distribute_weekly_duo_prizes():
    enabled, prizes_total = await get_duo_prizes_config()
    if not enabled:
        return

    now = time.time()
    week_sec = 7 * 24 * 3600
    doc = await config_db.find_one({"_id": "duo_weekly_payouts"}) or {}
    cycle_start = float(doc.get("cycle_start") or 0.0)
    if cycle_start <= 0:
        await config_db.update_one(
            {"_id": "duo_weekly_payouts"},
            {"$set": {"cycle_start": now, "updated_at": now}},
            upsert=True
        )
        return

    if (now - cycle_start) < week_sec:
        return

    top_duos = await get_ranked_duos(limit=3)
    lines = []

    for idx, d in enumerate(top_duos):
        if idx >= len(prizes_total):
            break
        total_amt = round(float(prizes_total[idx]), 2)
        if total_amt <= 0:
            continue
        half_amt = round(total_amt / 2.0, 2)
        u1, u2 = d["users"][0], d["users"][1]
        for uid in (u1, u2):
            if not await is_bot_banned(uid):
                await users_db.update_one({"user_id": uid}, {"$inc": {"balance": half_amt}}, upsert=True)
                try:
                    await send_msg(
                        uid,
                        f"{pe('🏆')} <b>Weekly Duo Leaderboard Reward!</b>\n\n"
                        f"<b>Your duo placed #{idx + 1} (${usd(total_amt)} total) and ${usd(half_amt)} has been credited to your account!</b>"
                    )
                except Exception:
                    pass
        d_name = html.escape(get_duo_group_name(d))
        lines.append(f"<b>#{idx + 1} ({d_name}):</b> ${usd(total_amt)} (${usd(half_amt)} each)")

    await config_db.update_one(
        {"_id": "duo_weekly_payouts"},
        {"$set": {"cycle_start": now, "last_payout_at": now}},
        upsert=True
    )
    if lines:
        try:
            await send_msg(
                TRACK_GROUP_ID,
                f"{pe('🏆')} <b>WEEKLY DUO LEADERBOARD PAYOUTS</b>\n\n" + "\n".join(lines),
                disable_web_page_preview=True
            )
        except Exception:
            pass


async def weekly_duo_payout_task():
    while True:
        try:
            await distribute_weekly_duo_prizes()
        except Exception as e:
            print(f"[weekly_duo_payout_task error]: {e}")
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
        return await send_msg(message.chat.id, f"{pe('ℹ️')} <b>This user is not in a duo yet.</b> <b>Use /reqduo to pair up!</b>", reply_to=message.id)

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

    ok_req, err_req = await has_required_name_and_bio(req_id, requester)
    if not ok_req:
        return await send_msg(message.chat.id, f"{pe('❌')} <b>{html.escape(err_req)}</b>", reply_to=message.id)

    target_id, safe_target_name = await resolve_target_user(message, arg_index=1)
    if not target_id:
        return await send_msg(message.chat.id, "<b>Usage: Reply to someone or use /reqduo @username</b>", reply_to=message.id)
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
        target_user_obj = None
        target_display = safe_target_name or "User"

    ok_tgt, err_tgt = await has_required_name_and_bio(target_id, target_user_obj)
    if not ok_tgt:
        return await send_msg(
            message.chat.id,
            f"{pe('❌')} <b>{target_display}: {html.escape(err_tgt)}</b>",
            reply_to=message.id
        )

    if await get_user_duo(req_id):
        return await send_msg(message.chat.id, f"{pe('⚠️')} <b>You are already in a duo.</b>", reply_to=message.id)
    if await get_user_duo(target_id):
        return await send_msg(message.chat.id, f"{pe('⚠️')} <b>{target_display} is already in a duo.</b>", reply_to=message.id)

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
         ("Best Friend", f"duo_pick:{req_key}:Best Friend"),
         ("Friend", f"duo_pick:{req_key}:Friend")],
        [("Cancel", f"duo_cancel:{req_key}", "danger")]
    )
    txt = (
        f"{pe('🤝')} <b>Pick a duo type</b>\n\n"
        f"<b>Choose what kind of duo you and {target_display} are.</b>"
    )
    await send_msg(message.chat.id, txt, markup=type_kb, reply_to=message.id, owner_id=req_id)


@app.on_message(filters.command("setduoprize"))
async def setduoprize_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    if len(message.command) < 4:
        return await send_msg(
            message.chat.id,
            "<b>Usage: /setduoprize [1st] [2nd] [3rd]</b>\n<b>Example: /setduoprize 10 8 6</b>",
            reply_to=message.id
        )
    try:
        p1 = round(float(message.command[1].replace("$", "").strip()), 2)
        p2 = round(float(message.command[2].replace("$", "").strip()), 2)
        p3 = round(float(message.command[3].replace("$", "").strip()), 2)
    except ValueError:
        return await send_msg(message.chat.id, f"{pe('❌')} <b>Invalid prize amounts!</b>", reply_to=message.id)
    if p1 < 0 or p2 < 0 or p3 < 0:
        return await send_msg(message.chat.id, f"{pe('⚠️')} <b>Prize amounts cannot be negative.</b>", reply_to=message.id)

    await config_db.update_one(
        {"_id": "settings"},
        {"$set": {"duo_prize_1": p1, "duo_prize_2": p2, "duo_prize_3": p3}},
        upsert=True
    )
    CONFIG_CACHE["time"] = 0
    await send_msg(
        message.chat.id,
        f"{pe('✅')} <b>Weekly Duo Prizes Updated!</b>\n\n"
        f"• <b>1st:</b> ${usd(p1)} (${usd(round(p1/2, 2))} each)\n"
        f"• <b>2nd:</b> ${usd(p2)} (${usd(round(p2/2, 2))} each)\n"
        f"• <b>3rd:</b> ${usd(p3)} (${usd(round(p3/2, 2))} each)",
        reply_to=message.id
    )


@app.on_message(filters.command("duoprizes"))
async def duoprizes_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    if len(message.command) < 2 or message.command[1].lower() not in ("on", "off"):
        conf = await get_config()
        curr = "ON" if conf.get("duo_prizes_enabled", True) else "OFF"
        return await send_msg(
            message.chat.id,
            f"<b>Usage: /duoprizes [on/off]</b>\n<b>Current Status: {curr}</b>",
            reply_to=message.id
        )
    new_state = message.command[1].lower() == "on"
    await config_db.update_one({"_id": "settings"}, {"$set": {"duo_prizes_enabled": new_state}}, upsert=True)
    CONFIG_CACHE["time"] = 0
    await send_msg(
        message.chat.id,
        f"{pe('✅')} <b>Weekly Duo Prizes turned {'ON' if new_state else 'OFF'}.</b>",
        reply_to=message.id
    )


@app.on_message(filters.command("rep"))
async def rep_cmd(client: Client, message: Message):
    if not await enforce_auto_verify(client, message):
        return
    if not message.from_user:
        return
    giver_id = message.from_user.id
    ok_g, err_g = await has_required_name_and_bio(giver_id, message.from_user)
    if not ok_g:
        return await send_msg(message.chat.id, f"{pe('❌')} <b>{html.escape(err_g)}</b>", reply_to=message.id)

    today_str = str(datetime.date.today())
    giver_doc = await get_or_create_user(giver_id, message.from_user)
    if giver_doc.get("last_duo_rep_date") == today_str:
        return await send_msg(message.chat.id, f"{pe('⚠️')} <b>You have already given your daily rep today!</b>", reply_to=message.id)

    target_uid, _ = await resolve_target_user(message, arg_index=1)
    if not target_uid:
        return await send_msg(message.chat.id, "<b>Usage: Reply to a duo member or use /rep @username</b>", reply_to=message.id)

    target_duo = await get_user_duo(target_uid)
    if not target_duo:
        return await send_msg(message.chat.id, f"{pe('❌')} <b>That user is not in an active duo.</b>", reply_to=message.id)

    giver_duo = await get_user_duo(giver_id)
    if giver_duo and giver_duo["_id"] == target_duo["_id"]:
        return await send_msg(message.chat.id, f"{pe('⚠️')} <b>You cannot give daily rep to your own duo.</b>", reply_to=message.id)

    await users_db.update_one({"user_id": giver_id}, {"$set": {"last_duo_rep_date": today_str}})
    await duos_db.update_one({"_id": target_duo["_id"]}, {"$inc": {"rep": 1, "xp": 15}})
    d_name = html.escape(get_duo_group_name(target_duo))
    await send_msg(message.chat.id, f"{pe('💎')} <b>Daily Rep Given! {d_name} received +1 Rep & +15 XP.</b>", reply_to=message.id)


@app.on_message(filters.command("duoname"))
async def duoname_cmd(client: Client, message: Message):
    if not await enforce_auto_verify(client, message):
        return
    if not message.from_user:
        return
    uid = message.from_user.id
    ok_u, err_u = await has_required_name_and_bio(uid, message.from_user)
    if not ok_u:
        return await send_msg(message.chat.id, f"{pe('❌')} <b>{html.escape(err_u)}</b>", reply_to=message.id)

    duo = await get_user_duo(uid)
    if not duo:
        return await send_msg(message.chat.id, f"{pe('❌')} <b>You are not in a duo.</b>", reply_to=message.id)

    if len(message.command) < 2:
        current_name = html.escape(get_duo_group_name(duo))
        return await send_msg(
            message.chat.id,
            f"<b>Usage: /duoname [duo group name]</b>\n<b>Current Duo Name: {current_name}</b>",
            reply_to=message.id
        )

    new_name = message.text.split(None, 1)[1].strip()
    if len(new_name) > 40:
        new_name = new_name[:40].strip()
    if not new_name:
        new_name = "Unknown Duo"

    await duos_db.update_one({"_id": duo["_id"]}, {"$set": {"duo_name": new_name}})
    await send_msg(
        message.chat.id,
        f"{pe('✅')} <b>Duo name updated to <code>{html.escape(new_name)}</code>!</b>",
        reply_to=message.id
    )


@app.on_message(filters.command("duostyle"))
async def duostyle_cmd(client: Client, message: Message):
    if not await enforce_auto_verify(client, message):
        return
    if not message.from_user:
        return
    uid = message.from_user.id
    ok_u, err_u = await has_required_name_and_bio(uid, message.from_user)
    if not ok_u:
        return await send_msg(message.chat.id, f"{pe('❌')} <b>{html.escape(err_u)}</b>", reply_to=message.id)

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
    await send_msg(message.chat.id, f"{pe('❌')} <b>Duo ended successfully.</b>", reply_to=message.id)


# ================= PLINKO & MINES WEB APP COMMANDS (DM + GROUP) =================
@app.on_message(filters.command("plinko"))
async def plinko_cmd(client: Client, message: Message):
    if not await enforce_auto_verify(client, message):
        return
    if not message.from_user:
        return
    uid = message.from_user.id
    await get_or_create_user(uid, message.from_user)
    is_private = (message.chat.type == enums.ChatType.PRIVATE)

    if is_private:
        webapp_url = f"{WEBAPP_BASE_URL}/plinko-app?uid={uid}"
        markup = {"inline_keyboard": [[btn("Plinko", style="success", web_app_url=webapp_url)]]}
    else:
        bot_uname = BOT_USERNAME or (BOT_TOKEN.split(":")[0] if ":" in BOT_TOKEN else "Bot")
        dm_url = f"https://t.me/{bot_uname}?start=plinko"
        markup = {"inline_keyboard": [[btn("Play Plinko", style="success", url=dm_url)]]}

    text = (
        f"{pe('🎮')} <b>PLINKO WEB APP</b>\n\n"
        f"<b>Drop balls into the Plinko board and win multipliers using your Coins!</b>\n"
        f"<b>Tap the Plinko button below to launch the Web App.</b>"
    )
    await send_msg(message.chat.id, text, markup=markup, reply_to=message.id, owner_id=uid)


@app.on_message(filters.command("mines"))
async def mines_cmd(client: Client, message: Message):
    if not await enforce_auto_verify(client, message):
        return
    if not message.from_user:
        return
    uid = message.from_user.id
    await get_or_create_user(uid, message.from_user)
    is_private = (message.chat.type == enums.ChatType.PRIVATE)

    if is_private:
        webapp_url = f"{WEBAPP_BASE_URL}/mines-app?uid={uid}"
        markup = {"inline_keyboard": [[btn("Mines", style="success", web_app_url=webapp_url)]]}
    else:
        bot_uname = BOT_USERNAME or (BOT_TOKEN.split(":")[0] if ":" in BOT_TOKEN else "Bot")
        dm_url = f"https://t.me/{bot_uname}?start=mines"
        markup = {"inline_keyboard": [[btn("Play Mines", style="success", url=dm_url)]]}

    text = (
        f"{pe('💣')} <b>MINES WEB APP</b>\n\n"
        f"<b>Uncover safe tiles, avoid hidden mines, and cash out multipliers with your Coins!</b>\n"
        f"<b>Tap the Mines button below to launch the Web App.</b>"
    )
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
    text = f"{pe('⚠️')} <b>Please join our official channel and group to use this bot!</b>\n\n<b>Click the buttons below to join, then click Check {pe('✅')}.</b>"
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
        f"{pe('🤖')} <b>Dealers:</b> {d_display}  (<b>{d_val_txt}</b>)\n"
        f"{pe('👤')} <b>You:</b> {format_bj_cards(p_hand)}  (<b>{p_val}{soft_tag}</b>)"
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
        res_line = f"{pe('⚠️')} <b>Bot-Banned Account: No reward/payout credited (Stake: {usd(bet)})</b> {pe('🪙')}"
    elif outcome == "blackjack":
        res_line = f"{pe('🎉')} <b>BLACKJACK! Payout: {usd(payout)}</b> {pe('🪙')}"
    elif outcome == "win":
        res_line = f"{pe('👑')} <b>You Win! Payout: {usd(payout)}</b> {pe('🪙')}"
    elif outcome == "push":
        res_line = f"{pe('🤝')} <b>Push (Tie)! Stake returned: {usd(payout)}</b> {pe('🪙')}"
    elif outcome == "cashout":
        res_line = f"{pe('💸')} <b>Cashed Out! Received: {usd(payout)}</b> {pe('🪙')}"
    elif outcome == "bust":
        res_line = f"{pe('❌')} <b>Bust (Over 21)! Lost: {usd(bet)}</b> {pe('🪙')}"
    else:
        res_line = f"{pe('👎')} <b>Dealer Wins! Lost: {usd(bet)}</b> {pe('🪙')}"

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
        f"• <b>Username:</b> <code>{joined_uname}</code>\n\n"
        f"{pe('🏆')} <b>Referrer (Link Owner):</b> <a href='tg://user?id={inviter_id}'>{inviter_name}</a> (<code>{inviter_id}</code>)\n"
        f"• <b>Total Referrals:</b> <b>{inviter_ref_count}</b>\n"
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
            await send_msg(inviter_id, f"{pe('🎉')} <b>Congratulations! You reached {ref_req} members. ${reward} added!</b>")
        except Exception:
            pass

    if not inviter_banned:
        try:
            await send_msg(inviter_id, f"{pe('🪙')} <b>Referral Confirmed! You received +{EXTRA_REF_COINS} Coins.</b>")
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
    return (f"{game_pe(game)} <b>Select game mode</b>\n\n• <b>Normal mode: Highest value wins</b>\n"
            f"• <b>Crazy mode: Lowest value wins</b>\n• <b>Double mode: 2 emojis are rolled in 1 round</b>\n"
            f"• <b>Triple mode: 3 emojis are rolled in 1 round</b>")


def mode_screen_kb(game: str, stake: float):
    emo = get_game_emo(game)
    return kb(
        [("Normal", f"mode:{game}:{stake}:normal", "primary", emo), ("Crazy", f"mode:{game}:{stake}:crazy", "danger", "💀")],
        [("Double", f"mode:{game}:{stake}:double", "primary", emo), ("Double Crazy", f"mode:{game}:{stake}:double_crazy", "danger", "💀")],
        [("Triple", f"mode:{game}:{stake}:triple", "primary", emo), ("Triple Crazy", f"mode:{game}:{stake}:triple_crazy", "danger", "💀")],
        [("Delete", "del", "danger", "❌")]
    )


def target_screen_text(game: str) -> str:
    return f"{game_pe(game)} <b>Select the number of points needed to win</b>\n\n{pe('ℹ️')} <b>First to reach the selected number of points wins the match!</b>"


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
    m = sess["match"]
    rows = []
    if sess["type"] == "bot":
        cashout = calc_cashout(sess["stake"], m.score[0], m.score[1], sess["target"])
        if cashout > 0 and is_round_start and not sess["u_rolls"] and not sess["b_rolls"]:
            rows.append([(f"Cashout {usd(cashout)}", f"cashout:{gid}", "success", "🪙")])
    return kb(*rows) if rows else None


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
        lines.append(f"• <b>Must be a member of {html.escape(str(f_chan))}</b>")
    if f_grp:
        lines.append("• <b>Must be a member of the group (Mandatory)</b>")
    if gw.get("cond_name"):
        lines.append(f"• <b>Name must contain <code>{html.escape(REQUIRED_USERNAME_TAG)}</code></b>")
    if gw.get("cond_bio"):
        lines.append(f"• <b>Bio must contain group link (<code>{html.escape(GROUP_INVITE_LINK)}</code>)</b>")
    if gw.get("cond_premium"):
        lines.append("• <b>Only Telegram Premium users</b>")

    min_msgs = gw.get("min_messages", 0)
    notes = (gw.get("notes") or "").strip()
    if min_msgs and int(min_msgs) > 0:
        lines.extend([
            "",
            f"{pe('🎁')} <b>Bonus Entries:</b>",
            f"<b>Active in English chats min message: {int(min_msgs)}</b>"
        ])
        if notes:
            lines.append(f"<b>{html.escape(notes)}</b>")
    elif notes:
        lines.extend([
            "",
            f"{pe('🎁')} <b>Bonus Entries:</b>",
            f"<b>{html.escape(notes)}</b>"
        ])

    lines.extend([
        "",
        f"{pe('👥')} <b>Entries:</b> {entries_count}",
        f"{pe('⏱')} <b>Giveaway Ends In:</b> {html.escape(time_left)}",
        "",
        f"{pe('➡️')} <b>To participate in the giveaway, press the button below!</b>"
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
        f"• <b>Number of Winners: {w_cnt}</b>\n"
        f"• <b>Force Join Channel: {html.escape(str(f_chan_label))}</b>\n"
        f"• <b>Force Join Group: Mandatory</b>\n"
        f"• <b>Name required (<code>{REQUIRED_USERNAME_TAG}</code>): {'ON' if gw.get('cond_name') else 'OFF'}</b>\n"
        f"• <b>Bio required (Group link): {'ON' if gw.get('cond_bio') else 'OFF'}</b>\n"
        f"• <b>Only Premium users: {'ON' if gw.get('cond_premium') else 'OFF'}</b>\n"
        f"• <b>Min message in group: {gw.get('min_messages') or 'OFF'}</b>\n"
        f"• <b>Captcha check: {'ON' if gw.get('captcha', True) else 'OFF'}</b>\n\n"
        f"<b>Click Next (Notes) when ready.</b>"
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
            f"{pe('⚠️')} <b>You must join the required chat(s) before participating:</b>\n" + "\n".join(f"• {x}" for x in missing_txt) + "\n\n<b>Join above and click Join Giveaway.</b>",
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
            f"{pe('🤖')} <b>Captcha Verification: What is {a_num} + {b_num}?</b>\n\n<b>Reply with the answer number.</b>"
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
        banned_tag = " <b>(No reward - Bot Banned)</b>" if await is_bot_banned(w_uid) else ""
        lines.append(f"<b>{i}. <a href='tg://user?id={w_uid}'>{w_name}</a> (<code>{w_uid}</code>){banned_tag}</b>")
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
        f"<b>Giveaway: {title}</b>\n"
        f"<b>Prize Pool: {amount}</b>\n"
        f"<b>Total Entries: {len(participants)}</b>\n\n"
        f"{w_block}\n\n"
        f"<b>Choose an action below:</b>"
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
            f"{pe('💰')} <b>Prize Pool: {amount}</b>\n"
            f"{pe('👥')} <b>Total Entries: {len(participants)}</b>"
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
                await send_msg(w_uid, f"{pe('🎉')} <b>Congratulations! You won {amount} in giveaway {title}!</b>")
            except Exception:
                pass
        end_text = (
            f"{pe('🎉')} <b>{title} ENDED!</b> {pe('🎉')}\n\n"
            f"{pe('💰')} <b>Prize Pool: {amount}</b>\n"
            f"{pe('🏆')} <b>Winners ({len(selected_winners)}/{desired_winners}):</b>\n" + "\n".join(winner_lines) + "\n\n"
            f"{pe('👥')} <b>Total Entries: {len(participants)}</b>"
        )
    else:
        end_text = (
            f"{pe('🎉')} <b>{title} ENDED!</b> {pe('🎉')}\n\n"
            f"{pe('💰')} <b>Prize Pool: {amount}</b>\n"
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


# ================= MATCH ENGINE & SELF-ROLL HANDLER =================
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
            w_line = f"{pe('👑')} <b>Winner: {p1_mention} — {m.score[0]} points</b>"
            l_line = f"{pe('👎')} <b>Loser: {p2_mention} — {m.score[1]} points</b>"
            win_amt = eff_payout_a
        else:
            w_line = f"{pe('👑')} <b>Winner: {p2_mention} — {m.score[1]} points</b>"
            l_line = f"{pe('👎')} <b>Loser: {p1_mention} — {m.score[0]} points</b>"
            win_amt = 0.0
        who_tag = "bot"
    else:
        await db_close_game(gid, eff_payout_a)
        if sess.get("gid_b"):
            await db_close_game(sess["gid_b"], eff_payout_b)
        if eff_payout_a == eff_payout_b and eff_payout_a > 0:
            w_line = f"{pe('🤝')} <b>Match Tied!</b>"
            l_line = f"<b>Both players got {m.score[0]} points</b>"
            win_amt = eff_payout_a
        elif eff_payout_a > 0:
            w_line, l_line, win_amt = f"{pe('👑')} <b>Winner: {p1_mention} — {m.score[0]} points</b>", f"{pe('👎')} <b>Loser: {p2_mention} — {m.score[1]} points</b>", eff_payout_a
        elif eff_payout_b > 0:
            w_line, l_line, win_amt = f"{pe('👑')} <b>Winner: {p2_mention} — {m.score[1]} points</b>", f"{pe('👎')} <b>Loser: {p1_mention} — {m.score[0]} points</b>", eff_payout_b
        else:
            w_line, l_line, win_amt = f"{pe('👑')} <b>Match Finished</b>", "<b>No reward credited</b>", 0.0
        who_tag = "pvp"

    end_text = f"{pe('🏆')} <b>The game has ended</b>\n\n{w_line}\n{l_line}\n<b>Winnings — {usd(win_amt)}</b> {pe('🪙')}"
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
                f"{pe('🎮')} <b>Game: {game.title()} (Mode: {get_mode_label(mode)})</b>\n"
                f"{pe('👑')} <b>Winner: {safe_display_name}</b>\n"
                f"{pe('💰')} <b>Won: {usd(win_amt)} Coins</b>"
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
    score_header = f"{game_pe(game)} <b>Score (Round {sess['round_num'] - 1})</b>\n\n• <b>{p1_mention}: {m.score[0]} points</b>\n• <b>{p2_mention}: {m.score[1]} points</b>{tie_note}"

    if sess["type"] == "bot" and random.choice([True, False]):
        score_msg = await send_msg(chat_id, f"{score_header}\n\n<b>{p2_mention} is rolling first...</b>", reply_to=reply_to_id)
        bot_reply_id = score_msg["message_id"] if score_msg else reply_to_id
        bot_rolls = await send_emoji_roll(chat_id, game, m.rolls_needed, reply_to=bot_reply_id, is_bot=True)
        sess["b_rolls"] = bot_rolls
        sess["turn_uid"] = ua
        sess["last_action"] = time.time()
        sess["rolling"] = False
        sent = await send_msg(chat_id, f"<b>{p1_mention}, your turn!</b> {game_pe(game)}\n<i>Send {m.rolls_needed}x {get_game_emo(game)} yourself (auto-roll in 2 min):</i>", markup=turn_kb(sess, is_round_start=True), owner_id=ua, reply_to=reply_to_id)
        sess["prompt_msg_id"] = sent["message_id"] if sent else 0
    else:
        sess["turn_uid"] = ua
        sess["last_action"] = time.time()
        sess["rolling"] = False
        sent = await send_msg(chat_id, f"{score_header}\n\n<b>{p1_mention}, your turn!</b> {game_pe(game)}\n<i>Send {m.rolls_needed}x {get_game_emo(game)} yourself (auto-roll in 2 min):</i>", markup=turn_kb(sess, is_round_start=True), owner_id=ua, reply_to=reply_to_id)
        sess["prompt_msg_id"] = sent["message_id"] if sent else 0


async def handle_self_roll(sess: dict, uid: int, raw_val: int, reply_to_id: int | None = None):
    lock: asyncio.Lock = sess["lock"]
    chat_id, game, m = sess["chat_id"], sess["game"], sess["match"]
    needed = m.rolls_needed
    val = fix_dice_value(game, raw_val)

    async with lock:
        if sess.get("status") != "playing" or sess.get("rolling"):
            return
        if uid != sess.get("turn_uid"):
            return
        sess["last_action"] = time.time()

        if sess["type"] == "bot":
            if len(sess["u_rolls"]) >= needed:
                return
            sess["u_rolls"].append(val)
            if len(sess["u_rolls"]) < needed:
                return
            # All player rolls collected -> bot rolls if needed
            sess["rolling"] = True
            if sess.get("prompt_msg_id"):
                asyncio.create_task(clear_buttons(chat_id, sess["prompt_msg_id"]))
                sess["prompt_msg_id"] = None
        else:
            if uid == sess["ua"]:
                if len(sess["u_rolls"]) >= needed:
                    return
                sess["u_rolls"].append(val)
                if len(sess["u_rolls"]) < needed:
                    return
                if sess.get("prompt_msg_id"):
                    asyncio.create_task(clear_buttons(chat_id, sess["prompt_msg_id"]))
                    sess["prompt_msg_id"] = None
                sess["turn_uid"] = sess["ub"]
                sent = await send_msg(
                    chat_id,
                    f"<b>{mention(sess['ub'])}, your turn!</b> {game_pe(game)}\n<i>Send {m.rolls_needed}x {get_game_emo(game)} yourself (auto-roll in 2 min):</i>",
                    markup=turn_kb(sess, is_round_start=False),
                    owner_id=sess["ub"],
                    reply_to=reply_to_id
                )
                sess["prompt_msg_id"] = sent["message_id"] if sent else 0
                return
            elif uid == sess["ub"]:
                if len(sess["b_rolls"]) >= needed:
                    return
                sess["b_rolls"].append(val)
                if len(sess["b_rolls"]) < needed:
                    return
                sess["rolling"] = True
                if sess.get("prompt_msg_id"):
                    asyncio.create_task(clear_buttons(chat_id, sess["prompt_msg_id"]))
                    sess["prompt_msg_id"] = None
            else:
                return

    # Bot rolls outside lock if bot match
    try:
        if sess["type"] == "bot":
            rem_b = needed - len(sess["b_rolls"])
            if rem_b > 0:
                b_msg = await send_msg(chat_id, f"{pe('🤖')} <b>{html.escape(CASINO_NAME)}'s turn...</b>", reply_to=reply_to_id)
                new_b = await send_emoji_roll(chat_id, game, rem_b, reply_to=b_msg["message_id"] if b_msg else reply_to_id, is_bot=True)
                sess["b_rolls"] += new_b
        async with lock:
            if sess.get("status") != "playing":
                return
            await evaluate_round(sess, reply_to_id=reply_to_id)
    except Exception as e:
        print(f"[handle_self_roll error] gid={sess.get('gid')}: {e}")
        async with lock:
            sess["rolling"] = False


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
                    sent = await send_msg(chat_id, f"<b>{mention(sess['ua'])}, your turn!</b> {game_pe(game)}\n<i>Send {m.rolls_needed}x {get_game_emo(game)} yourself (auto-roll in 2 min):</i>", markup=turn_kb(sess, is_round_start=False), owner_id=sess["ua"], reply_to=reply_to_id)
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
                    sent = await send_msg(chat_id, f"<b>{mention(sess['ub'])}, your turn!</b> {game_pe(game)}\n<i>Send {m.rolls_needed}x {get_game_emo(game)} yourself (auto-roll in 2 min):</i>", markup=turn_kb(sess, is_round_start=False), owner_id=sess["ub"], reply_to=reply_to_id)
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
                    sent = await send_msg(chat_id, f"{pe('⚠️')} <b>{mention(sess['turn_uid'])}, tap below to continue your turn:</b>", markup=turn_kb(sess), owner_id=sess["turn_uid"], reply_to=reply_to_id)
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
                        log_text += f"<b>{i+1}. {safe_name} ({score:,} Coins) - No reward (Bot Banned)</b>\n"
                        continue
                    if reward > 0:
                        await users_db.update_one({"user_id": uid}, {"$inc": {"balance": reward}})
                        log_text += f"<b>{i+1}. {safe_name} ({score:,} Coins) - Won {usd(reward)}</b>\n"
                        try:
                            await send_msg(uid, f"{pe('🎉')} <b>Congratulations! You placed #{i+1} in the 7-day Coin Race and won {usd(reward)} real balance!</b>")
                        except Exception:
                            pass
                    else:
                        log_text += f"<b>{i+1}. {safe_name} ({score:,} Coins)</b>\n"
            else:
                log_text += "<b>No activity recorded during this race period.</b>\n"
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
                await send_msg(OWNER_ID, f"{pe('🛡')} <b>Admin Alert: 7-day Weekly Race has successfully ended and auto-turned OFF.</b>\n\n{log_text}")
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
                        log_text += f"<b>{i+1}. {safe_name} ({score} Referrals) - No reward (Bot Banned)</b>\n"
                        continue
                    if reward > 0:
                        await users_db.update_one({"user_id": uid}, {"$inc": {"balance": reward}})
                        log_text += f"<b>{i+1}. {safe_name} ({score} Referrals) - Won {usd(reward)}</b>\n"
                        try:
                            await send_msg(uid, f"{pe('🎉')} <b>Congratulations! You placed #{i+1} in the 7-day Referral Race and won {usd(reward)} real balance!</b>")
                        except Exception:
                            pass
                    else:
                        log_text += f"<b>{i+1}. {safe_name} ({score} Referrals)</b>\n"
            else:
                log_text += "<b>No approved referrals recorded during this race period.</b>\n"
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
                await send_msg(OWNER_ID, f"{pe('🛡')} <b>Admin Alert: 7-day Referral Race has successfully ended.</b>\n\n{log_text}")
            except Exception:
                pass


def build_rain_post_kb(event_id: str, is_private: bool = False, uid: int = 0) -> dict:
    if is_private:
        webapp_url = f"{WEBAPP_BASE_URL}/rain-app?event_id={event_id}&uid={uid}"
        return {"inline_keyboard": [[btn("Participate", style="success", icon="☔", web_app_url=webapp_url)]]}
    bot_uname = BOT_USERNAME or (BOT_TOKEN.split(":")[0] if ":" in BOT_TOKEN else "Bot")
    # Agar BotFather me /newapp se 'rain' banaya hai to ye direct Mini App kholega:
    if RAIN_MINI_APP_SHORT_NAME:
        direct_app_url = f"https://t.me/{bot_uname}/{RAIN_MINI_APP_SHORT_NAME}?startapp={event_id}"
        return {"inline_keyboard": [[btn("Participate", url=direct_app_url, style="success", icon="☔")]]}
    # DM fallback (yaha double rain_ hata diya hai):
    join_url = f"https://t.me/{bot_uname}?start={event_id}"
    return {"inline_keyboard": [[btn("Participate", url=join_url, style="success", icon="☔")]]}


async def rain_timer_task(chat_id, message_id, event_id, end_time, total_amt, win_count, min_msgs, min_turnover, host_id=0, host_name="Admin"):
    host_mention = f"<a href='tg://user?id={host_id}'>{html.escape(host_name)}</a>" if host_id else html.escape(host_name)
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
                f"{pe('👤')} <b>Host: {host_mention}</b>\n"
                f"{pe('🌩')} <b>Total Prize: ${usd(total_amt)}</b>\n"
                f"{pe('🏆')} <b>Winners: {win_count}</b>\n"
                f"{pe('✏️')} <b>Required Activity: {min_msgs} daily messages in this group.</b>\n"
                f"{pe('🔄')} <b>Min Daily Coin Turnover: {usd(min_turnover)}</b>\n\n"
                f"{pe('👥')} <b>Participants: {parts_count}</b>\n"
                f"{pe('⏱')} <b>Ends In: {time_str}</b>"
            )
            markup = build_rain_post_kb(event_id, is_private=(chat_id > 0))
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
                mentions.append(f"<b><a href='tg://user?id={wid}'>{html.escape(u_info['name'])}</a> (No reward - Bot Banned)</b>")
                continue
            await users_db.update_one({"user_id": wid}, {"$inc": {"balance": win_amount_each}}, upsert=True)
            mentions.append(f"<b><a href='tg://user?id={wid}'>{html.escape(u_info['name'])}</a></b>")
            try:
                await send_msg(wid, f"{pe('🎉')} <b>Congratulations! You won ${usd(win_amount_each)} real cash in the Rain Event!</b>")
            except Exception:
                pass
    if not mentions:
        final_text = f"{pe('🌧')} <b>RAIN EVENT ENDED!</b> {pe('⛈')}\n{pe('👤')} <b>Host: {host_mention}</b>\n\n{pe('❌')} <b>No eligible participants joined in time!</b>"
    else:
        final_text = f"{pe('🌧')} <b>RAIN EVENT ENDED!</b> {pe('⛈')}\n{pe('👤')} <b>Host: {host_mention}</b>\n\n{pe('🌩')} <b>Total Dropped: ${usd(total_amt)}</b>\n{pe('🎁')} <b>Prize Each: ${usd(win_amount_each)}</b>\n\n{pe('🏆')} <b>Winners:</b>\n"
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
                    await send_msg(sess["chat_id"], f"{pe('⏳')} <b>No opponent joined {mention(ua)}'s PvP match — stake refunded.</b>", owner_id=ua)
                elif sess.get("status") == "playing":
                    if sess.get("rolling") and now - sess.get("last_action", now) >= 40:
                        sess["rolling"] = False
                        sent = await send_msg(
                            sess["chat_id"],
                            f"{pe('⚠️')} <b>{mention(sess['turn_uid'])}, tap below to continue your turn:</b>",
                            markup=turn_kb(sess, is_round_start=True),
                            owner_id=sess["turn_uid"]
                        )
                        if sent and "message_id" in sent:
                            sess["prompt_msg_id"] = sent["message_id"]
                    elif not sess.get("rolling") and now - sess.get("last_action", now) >= 120:
                        turn_uid = sess.get("turn_uid") or sess["ua"]
                        order = "me" if sess["type"] == "bot" else "pvp"
                        sess["last_action"] = now
                        notice = await send_msg(
                            sess["chat_id"],
                            f"{pe('⏳')} <b>2 minutes passed — auto-rolling remaining dice(s) for {mention(turn_uid)}!</b>"
                        )
                        reply_id = notice["message_id"] if (notice and "message_id" in notice) else (sess.get("prompt_msg_id") or None)
                        asyncio.create_task(handle_roll_button(sess, turn_uid, order, reply_to_id=reply_id))
            except Exception as e:
                print(f"Sweeper Error on Game ID {gid}: {e}")


# ================= /TOP DAILY POINTS LEADERBOARD & /APPROVEALL =================

@app.on_message(filters.command("approveall"))
async def approveall_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return

    args = message.text.split()
    if len(args) >= 2 and args[1].lstrip("-").isdigit():
        target_chat_id = int(args[1])
    elif message.chat.type != enums.ChatType.PRIVATE:
        target_chat_id = message.chat.id
    else:
        return await send_msg(
            message.chat.id,
            "<b>Usage: Group me /approveall bhejo ya DM me /approveall &lt;group_id&gt;</b>",
            reply_to=message.id
        )

    status_msg = await send_msg(
        message.chat.id,
        f"{pe('⏳')} <b>Approving all pending join requests...</b>",
        reply_to=message.id
    )

    try:
        # Pending count check (agar bot ko access mile to exact count dikhayega)
        pending_count = 0
        try:
            async for _ in client.get_chat_join_requests(target_chat_id):
                pending_count += 1
        except Exception:
            pending_count = None

        await client.approve_all_chat_join_requests(target_chat_id)

        count_line = f"{pe('👥')} <b>Total Approved: {pending_count}</b>\n" if pending_count is not None else ""
        done_txt = (
            f"{pe('✅')} <b>All Pending Join Requests Approved!</b>\n\n"
            f"{count_line}"
            f"{pe('💬')} <b>Chat ID:</b> <code>{target_chat_id}</code>"
        )
    except Exception as e:
        done_txt = (
            f"{pe('❌')} <b>Approve All Failed!</b>\n\n"
            f"<b>Reason:</b> <code>{html.escape(str(e))}</code>\n"
            f"<i>Make sure bot is Admin with 'Invite Users' permission.</i>"
        )

    if status_msg and "message_id" in status_msg:
        await edit_msg(message.chat.id, status_msg["message_id"], done_txt)
    else:
        await send_msg(message.chat.id, done_txt, reply_to=message.id)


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
            await asyncio.sleep(0.1)
        except Exception:
            pass

    done_txt = (
        f"{pe('✅')} <b>Verification Prompt Sent!</b>\n\n"
        f"{pe('👥')} <b>Delivered To: {sent_count} unverified users</b>"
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
        return await send_msg(message.chat.id, "<b>Usage: Reply to a user or use /botban [username/user_id]</b>", reply_to=message.id)
    if target_id == OWNER_ID:
        return await send_msg(message.chat.id, f"{pe('❌')} <b>Cannot bot-ban the owner.</b>", reply_to=message.id)

    await get_or_create_user(target_id)
    await users_db.update_one({"user_id": target_id}, {"$set": {"bot_banned": True}})
    bot_banned_cache.add(target_id)
    await send_msg(
        message.chat.id,
        f"{pe('❌')} <b>User Reward-Banned from Bot!</b>\n\n{pe('👤')} <b>User: <a href='tg://user?id={target_id}'>{safe_name}</a> (<code>{target_id}</code>)</b>\n<b>This user can still play/use the bot, but will receive no rewards.</b>",
        reply_to=message.id
    )


@app.on_message(filters.command("botunban"))
async def botunban_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    target_id, safe_name = await resolve_target_user(message, arg_index=1)
    if not target_id:
        return await send_msg(message.chat.id, "<b>Usage: Reply to a user or use /botunban [username/user_id]</b>", reply_to=message.id)

    await get_or_create_user(target_id)
    await users_db.update_one({"user_id": target_id}, {"$set": {"bot_banned": False}})
    bot_banned_cache.discard(target_id)
    await send_msg(
        message.chat.id,
        f"{pe('✅')} <b>User Unbanned from Reward Restriction!</b>\n\n{pe('👤')} <b>User: <a href='tg://user?id={target_id}'>{safe_name}</a> (<code>{target_id}</code>)</b>\n<b>Rewards, draws, rain, and giveaways are now enabled again for this user.</b>",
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
        f"{pe('📍')} <b>Chat ID: <code>{target_chat}</code></b>\n"
        f"{pe('👥')} <b>Processed Members: {unmuted_count}</b>"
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
    await send_msg(message.chat.id, "<b>Select your language / Выберите язык / Choose language:</b>", markup=btns, reply_to=message.id, owner_id=message.from_user.id)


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
        await send_msg(message.chat.id, f"{pe('✅')} <b>Anonymous Mode ON. Your name will now be shown as 'Anonymous' in win logs.</b>", reply_to=message.id)
    else:
        await send_msg(message.chat.id, f"{pe('❌')} <b>Anonymous Mode OFF. Your real name will now be shown in win logs.</b>", reply_to=message.id)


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
        f"{pe('🪙')} <b>Coin Balance: {usd(coin_bal)}</b>\n"
        f"{pe('💰')} <b>Real Balance (Withdrawals): {usd(bal)}</b>\n"
        f"{pe('⭐')} <b>Points: {pts:,}</b>\n\n"
        f"{pe('📈')} <b>Coins Turnover (Today): {usd(daily_wagered)}</b>\n"
        f"{pe('📈')} <b>Coins Turnover (Total): {usd(coin_wagered)}</b>\n"
        f"{pe('🏆')} <b>Total Coins Won: {usd(coin_won)}</b>\n"
        f"{pe('📤')} <b>Total Real Cash Withdrawn: {usd(withdrawn)}</b>\n"
        f"{pe('💬')} <b>Group Messages: {total_msgs}</b>\n"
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
        return await send_msg(message.chat.id, "<b>Usage: /tip 100 (reply) or /tip 100 @username</b>", reply_to=message.id)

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
        return await send_msg(message.chat.id, f"{pe('❌')} <b>Insufficient coin balance! You have {usd(float(sender_doc.get('coin_balance', 0.0)))} coins.</b>", reply_to=message.id)

    await get_or_create_user(target_id)
    await users_db.update_one({"user_id": sender_id}, {"$inc": {"coin_balance": -amt}})
    if not await is_bot_banned(target_id):
        await users_db.update_one({"user_id": target_id}, {"$inc": {"coin_balance": amt}})

    sender_name = html.escape(message.from_user.first_name or "User")
    text = (
        f"{pe('🪙')} <b>Coin Tip Sent!</b>\n\n"
        f"{pe('📤')} <b>From: <a href='tg://user?id={sender_id}'>{sender_name}</a></b>\n"
        f"{pe('📥')} <b>To: <a href='tg://user?id={target_id}'>{safe_target_name}</a></b>\n"
        f"{pe('💰')} <b>Amount: {usd(amt)} Coins</b>"
    )
    await send_msg(message.chat.id, text, reply_to=message.id)


@app.on_message(filters.command("addreffer"))
async def addreffer_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    if len(message.command) < 2:
        return await send_msg(message.chat.id, "<b>Usage: /addreffer [amount] [@username/user_id]</b>", reply_to=message.id)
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
        f"{pe('✅')} <b>Added {add_amt} Referrals to Referral Race!</b>\n\n{pe('👤')} <b>User: <a href='tg://user?id={target_id}'>{safe_name}</a> (<code>{target_id}</code>)</b>\n{pe('🏆')} <b>Current Weekly Referrals: {total_ref}</b>",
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
        await send_msg(message.chat.id, f"{pe('✅')} <b>Group <code>{target_chat}</code> authorized successfully!</b>", reply_to=message.id)
    except Exception:
        await send_msg(message.chat.id, "<b>Usage: /access [group_id] or use in group.</b>")


@app.on_message(filters.command("revoke"))
async def revoke_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    try:
        target_chat = int(message.command[1]) if len(message.command) > 1 else message.chat.id
        await auth_groups_db.update_one({"chat_id": target_chat}, {"$set": {"authorized": False}}, upsert=True)
        auth_groups_cache.discard(target_chat)
        await send_msg(message.chat.id, f"{pe('❌')} <b>Access revoked for group <code>{target_chat}</code>.</b>", reply_to=message.id)
    except Exception:
        await send_msg(message.chat.id, "<b>Usage: /revoke [group_id] or use in group.</b>")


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
        if not await is_ip_verified(uid):
            await send_auto_verify_prompt(message.chat.id, uid, reply_to=message.id, force=True)
            return

    if not await is_bot_banned(uid) and not await is_ip_verified(uid):
        await send_auto_verify_prompt(message.chat.id, uid, reply_to=message.id, force=True)
        return

    if start_arg:
        if start_arg.startswith("rain_"):
            event_id = start_arg.replace("rain_rain_", "rain_", 1)
            ev = await rain_db.find_one({"_id": event_id})
            if not ev:
                return await send_msg(message.chat.id, f"{pe('❌')} <b>This Rain Event has already ended!</b>", reply_to=message.id)
            markup = build_rain_post_kb(event_id, is_private=True, uid=uid)
            await send_msg(
                message.chat.id,
                f"{pe('🌧')} <b>RAIN EVENT</b>\n\n<b>Tap Participate below to open the Rain Web App and join!</b>",
                markup=markup,
                reply_to=message.id,
                owner_id=uid
            )
            return
        if start_arg == "plinko":
            webapp_url = f"{WEBAPP_BASE_URL}/plinko-app?uid={uid}"
            markup = {"inline_keyboard": [[btn("Plinko", style="success", web_app_url=webapp_url)]]}
            return await send_msg(message.chat.id, f"{pe('🎮')} <b>PLINKO WEB APP</b>\n\n<b>Tap Plinko below to play!</b>", markup=markup, reply_to=message.id, owner_id=uid)
        if start_arg == "mines":
            webapp_url = f"{WEBAPP_BASE_URL}/mines-app?uid={uid}"
            markup = {"inline_keyboard": [[btn("Mines", style="success", web_app_url=webapp_url)]]}
            return await send_msg(message.chat.id, f"{pe('💣')} <b>MINES WEB APP</b>\n\n<b>Tap Mines below to play!</b>", markup=markup, reply_to=message.id, owner_id=uid)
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
            f"<b>Please follow the group rules and click Verify below to confirm your entry.</b>"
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
        await send_msg(message.chat.id, f"{pe('🛡')} <b>Admin Access Recognized! Send /adminhelp to see your commands.</b>")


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
            return await send_msg(message.chat.id, f"{pe('❌')} <b>Error creating link. Ensure bot is admin in the tracking group.</b>", reply_to=message.id)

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
        return await send_msg(message.chat.id, f"<b>{TR[lang]['draw_none']}</b>", reply_to=message.id)
    winners_text = ""
    for i, wid in enumerate(draw_data["winners"], 1):
        u_doc = await users_db.find_one({"user_id": wid})
        name = await fetch_real_name(wid, u_doc.get("name") if u_doc else None)
        winners_text += f"<b>{i}. {html.escape(name)}</b>\n"
    text = TR[lang]["draw_res"].format(
        time=draw_data["time"], total=draw_data["total"],
        amt=draw_data.get("amount", 2.0), winners=winners_text or "<b>None</b>\n"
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
        text += f"<b>No {scope_labels[scope].lower()} activity recorded yet.</b>"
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
            text += f"<b>{i}. {safe_name} - {score:,} {symbol}</b>\n"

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
           f"{pe('💬')} <b>Messages Today: {daily_msgs}</b>\n" \
           f"{pe('📈')} <b>Current Rank: {rank}</b>"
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
        f"{pe('🪙')} <b>Coin Balance: {float(user.get('coin_balance', 0.0)):,.2f}</b>\n"
        f"{pe('💸')} <b>Real Balance: {float(user.get('balance', 0.0)):,.2f} (Withdraw Only)</b>\n"
        f"{pe('⭐')} <b>Points: {int(user.get('points', 0) or 0):,}</b>"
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
        return await send_msg(message.chat.id, f"{pe('⚠️')} <b>Withdrawals are disabled.</b>", reply_to=message.id)
    user = await get_or_create_user(user_id, message.from_user)
    min_wd = float(conf.get("min_withdrawal", 20.0))
    bal = float(user.get("balance", 0.0))
    if bal < min_wd:
        return await send_msg(message.chat.id, f"{pe('❌')} <b>Your real balance is {usd(bal)}. Minimum withdrawal is {usd(min_wd)}.</b>\n\n<b>Note: Coin balance cannot be withdrawn.</b>", reply_to=message.id)
    user_states[user_id] = {"state": "wait_for_method", "amount": bal}
    markup = kb(
        [("Redcube Wallet", "wd_method_redcube", "success", "🏦")],
        [(TR[lang]["btn_back"], "menu_main", "danger", "🔙")]
    )
    await send_msg(message.chat.id, f"{pe('💰')} <b>Withdrawable Balance: {usd(bal)}</b>\n\n<b>Please select the withdrawal method:</b>", markup=markup, reply_to=message.id, owner_id=user_id)


@app.on_message(filters.command("close") & filters.private)
async def close_cmd(client: Client, message: Message):
    if not await enforce_auto_verify(client, message):
        return
    if not await pass_fsub(client, message):
        return
    user_id = message.from_user.id
    if user_id not in active_tickets:
        return await send_msg(message.chat.id, "<b>No active ticket.</b>", reply_to=message.id)
    target_id = active_tickets[user_id]
    del active_tickets[user_id]
    if target_id in active_tickets:
        del active_tickets[target_id]
    await send_msg(message.chat.id, f"{pe('✅')} <b>Ticket closed.</b>", reply_to=message.id)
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
            return await send_msg(chat_id, f"{pe('⚠️')} <b>You do not have permission to toggle the race.</b>", reply_to=message.id)
        new_state = args[0].lower() == "on"
        update_data = {"race_enabled": new_state}
        if new_state:
            update_data["race_start_time"] = time.time()
            await users_db.update_many({}, {"$set": {"weekly_coin_wagered": 0.0}})
        else:
            update_data["race_start_time"] = None
        await config_db.update_one({"_id": "settings"}, {"$set": update_data}, upsert=True)
        CONFIG_CACHE["time"] = 0
        return await send_msg(chat_id, f"{pe('✅')} <b>Weekly Coin Race has been turned {'ON (7-Day Timer Started)' if new_state else 'OFF'}.</b>", reply_to=message.id)

    if not race_on:
        return await send_msg(chat_id, f"{pe('⚠️')} <b>Weekly Coin Race is currently OFF. Admins can enable it using /race on.</b>", reply_to=message.id)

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
           f"<b>The top 3 weekly coin Wagered will share a total prize pool of $50!</b>\n" \
           f"{pe('⏱')} <b>Time Remaining: {time_left_str}</b>\n\n" \
           f"{pe('📈')} <b>Top 5 Wageres This Week:</b>\n"
    if not results:
        text += "<b>No activity yet this week. Be the first!</b>"
    else:
        for i, res in enumerate(results, start=1):
            name = await fetch_real_name(res["user_id"], res.get("name"))
            score = round(res.get("weekly_coin_wagered", 0))
            text += f"<b>{i}. {html.escape(name)} - {score:,} Coins</b>\n"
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
            return await send_msg(chat_id, f"{pe('⚠️')} <b>You do not have permission to toggle the referral race.</b>", reply_to=message.id)
        new_state = args[0].lower() == "on"
        update_data = {"refferal_race_enabled": new_state}
        if new_state:
            update_data["refferal_race_start_time"] = time.time()
            await users_db.update_many({}, {"$set": {"weekly_referrals": 0}})
        else:
            update_data["refferal_race_start_time"] = None
        await config_db.update_one({"_id": "settings"}, {"$set": update_data}, upsert=True)
        CONFIG_CACHE["time"] = 0
        return await send_msg(chat_id, f"{pe('✅')} <b>Weekly Referral Race has been turned {'ON (7-Day Timer Started)' if new_state else 'OFF'}.</b>", reply_to=message.id)

    if not race_on:
        return await send_msg(chat_id, f"{pe('⚠️')} <b>Weekly Referral Race is currently OFF. Admins can enable it using /refferal on.</b>", reply_to=message.id)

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
           f"<b>The top 3 referrers will share a total prize pool of $50!</b>\n" \
           f"{pe('⏱')} <b>Time Remaining: {time_left_str}</b>\n\n" \
           f"{pe('📈')} <b>Top 7 Referrers This Week:</b>\n"
    if not results:
        text += "<b>No approved referrals yet this week. Be the first!</b>"
    else:
        for i, res in enumerate(results, start=1):
            name = await fetch_real_name(res["user_id"], res.get("name"))
            score = res.get("weekly_referrals", 0)
            text += f"<b>{i}. {html.escape(name)} - {score} Referrals</b>\n"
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
                return await send_msg(message.chat.id, f"{pe('⚠️')} <b>Invalid User ID or Username.</b>", reply_to=message.id)
    else:
        return await send_msg(message.chat.id, f"{pe('⚠️')} <b>Usage: Reply to user or use /report [username/id]</b>", reply_to=message.id)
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

        text = (
            f"{pe('📊')} <b>Full Report for <a href='tg://user?id={target_id}'>{safe_name}</a> (<code>{target_id}</code>)</b>:\n\n"
            f"{pe('❌')} <b>Reward Ban Status: {banned_status}</b>\n"
            f"{pe('🪙')} <b>Coin Balance: {usd(u_doc.get('coin_balance', 0.0))}</b>\n"
            f"{pe('💰')} <b>Real Balance: {usd(u_doc.get('balance', 0.0))}</b>\n"
            f"{pe('⭐')} <b>Points: {int(u_doc.get('points', 0) or 0):,}</b>\n"
            f"{pe('📈')} <b>Coins Wagered (Total): {usd(u_doc.get('coin_wagered', 0.0))}</b>\n"
            f"{pe('📈')} <b>Coins Wagered (Weekly): {usd(weekly_wager)}</b>\n"
            f"{pe('📈')} <b>Coins Wagered (Today): {usd(daily_wager)}</b>\n"
            f"{pe('🏆')} <b>Coins Won: {usd(u_doc.get('coin_won', 0.0))}</b>\n"
            f"{pe('📤')} <b>Real Withdrawn: {usd(u_doc.get('total_withdrawn', 0.0))}</b>\n"
            f"{pe('💬')} <b>Total Messages: {total_msgs}</b>"
        )
        await send_msg(message.chat.id, text, reply_to=message.id)
    except Exception as e:
        await send_msg(message.chat.id, f"{pe('⚠️')} <b>Error: {e}</b>", reply_to=message.id)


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
        f"{pe('👥')} <b>Total Users: {total_users:,}</b>\n"
        f"{pe('🌐')} <b>IP Verified Users: {ip_verified_users:,}</b>\n"
        f"{pe('✅')} <b>Verified Users: {verified_users:,}</b>\n"
        f"{pe('❌')} <b>Unverified Users: {unverified_users:,}</b>\n"
        f"{pe('🎮')} <b>Active Games Playing Now: {active_games}</b>\n\n"
        f"{pe('💰')} <b>Total User Real Balance: ${usd(total_real_bal)}</b>\n"
        f"{pe('📤')} <b>Total Withdrawn: ${usd(total_withdrawn)}</b>\n"
        f"{pe('⏳')} <b>Pending Withdraw Requests: {pending_wd_users}</b>\n\n"
        f"{pe('🪙')} <b>Total Coin Balance: {usd(total_coin_bal)}</b>\n"
        f"{pe('📈')} <b>Total Coin Turnover: {usd(total_coin_wagered)}</b>\n"
        f"{pe('🎟')} <b>Pending / Active Tickets: {pending_tkts} / {active_tkts}</b>"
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
        text += "<b>No users with coin balance found.</b>"
    else:
        for idx, u in enumerate(top_users, 1):
            uid = u["user_id"]
            name = html.escape(await fetch_real_name(uid, u.get("name")))
            c_bal = float(u.get("coin_balance", 0.0))
            text += f"<b>{idx}. <a href='tg://user?id={uid}'>{name}</a> (<code>{uid}</code>) — {usd(c_bal)} Coins</b>\n"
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
        text += "<b>No users with real balance found.</b>"
    else:
        for idx, u in enumerate(top_users, 1):
            uid = u["user_id"]
            name = html.escape(await fetch_real_name(uid, u.get("name")))
            r_bal = float(u.get("balance", 0.0))
            text += f"<b>{idx}. <a href='tg://user?id={uid}'>{name}</a> (<code>{uid}</code>) — ${usd(r_bal)}</b>\n"
    await send_msg(message.chat.id, text, reply_to=message.id)


@app.on_message(filters.command(["givewayref", "giveawayref", "affiliategiveway"]))
async def givewayref_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    cmd_name = message.command[0].lower()
    if len(message.command) < 2:
        return await send_msg(message.chat.id, f"<b>Usage: /{cmd_name} [name]</b>", reply_to=message.id)

    raw_name = message.command[1].strip()
    aff_name = re.sub(r"[^a-zA-Z0-9_-]", "", raw_name)
    if not aff_name:
        return await send_msg(message.chat.id, f"{pe('❌')} <b>Invalid name! Use letters, numbers, _ or -.</b>", reply_to=message.id)

    active_gw = await giveaways_db.find_one({"status": "active"}, sort=[("end_time", -1)])
    if not active_gw:
        return await send_msg(message.chat.id, "<b>No active giveaways</b>", reply_to=message.id)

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
        return await send_msg(message.chat.id, f"<b>Usage: /{cmd_name} [name]</b>", reply_to=message.id)

    raw_name = message.command[1].strip()
    aff_name = re.sub(r"[^a-zA-Z0-9_-]", "", raw_name)
    gw = await giveaways_db.find_one(
        {f"affiliate_links.{aff_name}": {"$exists": True}},
        sort=[("end_time", -1)]
    )
    if not gw:
        gw = await giveaways_db.find_one({"status": "active"}, sort=[("end_time", -1)])
    if not gw:
        return await send_msg(message.chat.id, "<b>No active giveaways</b>", reply_to=message.id)

    aff_users = gw.get("affiliates_by_name", {}).get(aff_name, [])
    text = (
        f"{pe('📊')} <b>Giveaway Referral Check</b>\n\n"
        f"{pe('🎉')} <b>Giveaway: {html.escape(str(gw.get('title', gw['_id'])))}</b>\n"
        f"{pe('💡')} <b>Name: <code>{html.escape(aff_name)}</code></b>\n"
        f"{pe('👥')} <b>Total Entries via Link: {len(aff_users)}</b>\n"
        f"{pe('📍')} <b>Status: {html.escape(str(gw.get('status', 'unknown')).upper())}</b>"
    )
    await send_msg(message.chat.id, text, reply_to=message.id)


@app.on_message(filters.command("resetamount"))
async def resetamount_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    if len(message.command) < 2:
        return await send_msg(message.chat.id, "<b>Usage: /resetamount [amount] [@username/user_id]</b>", reply_to=message.id)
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
        f"{pe('✅')} <b>Real Balance Reset!</b>\n\n{pe('👤')} <b>User: <a href='tg://user?id={target_id}'>{safe_name}</a> (<code>{target_id}</code>)</b>\n{pe('💰')} <b>New Real Balance: ${usd(new_amt)}</b>",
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
    text = f"{pe('🎉')} <b>GIVEAWAY MANAGER</b>\n\n<b>Choose an option below:</b>"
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
            f"🃏 <b>Usage: /bj 50 or /bj all (minimum {usd(min_bet)})</b>",
            reply_to=message.id
        )

    stake = parse_bet(message.command[1], bal)
    if stake == -1.0:
        return await send_msg(chat_id, f"{pe('❌')} <b>Invalid amount.</b>", reply_to=message.id)
    if stake < min_bet:
        return await send_msg(chat_id, f"{pe('⚠️')} <b>Minimum bet is {usd(min_bet)}</b>", reply_to=message.id)
    if stake > bal:
        return await send_msg(chat_id, f"{pe('⚠️')} <b>Insufficient coin balance.</b>\n{pe('💼')} <b>Current: {usd(bal)}</b> {pe('🪙')}", reply_to=message.id)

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


# ================= CASINO GAMES COMMANDS (MAX 2 ACTIVE GAMES PER GROUP) =================
# ================= SMUG-STYLE PVP SETUP HELPERS =================
PVP_GAMES_META = {
    "dice":     {"emo": "🎲", "name": "Dice"},
    "bowl":     {"emo": "🎳", "name": "Bowling"},
    "basket":   {"emo": "🏀", "name": "Basketball"},
    "bask":     {"emo": "🏀", "name": "Basketball"},
    "football": {"emo": "⚽", "name": "Football"},
    "dart":     {"emo": "🎯", "name": "Darts"},
    "slot":     {"emo": "🎰", "name": "Slots"},
}
PVP_PENDING_SETUPS: dict[str, dict] = {}


def _mode_from_rolls_and_crazy(rolls: int, crazy: bool) -> str:
    if rolls >= 3:
        return "triple_crazy" if crazy else "triple"
    if rolls == 2:
        return "double_crazy" if crazy else "double"
    return "crazy" if crazy else "normal"


def _rolls_from_mode(mode: str) -> int:
    if mode in ("triple", "triple_crazy"):
        return 3
    if mode in ("double", "double_crazy"):
        return 2
    return 1


async def _post_pvp_match_card(
    chat_id: int,
    uid: int,
    game: str,
    stake: float,
    mode: str,
    target_wins: int,
    rolls: int,
    edit_message_id: int | None = None,
):
    if uid in busy or uid in user_match or uid in bj_sessions:
        txt = f"{pe('⚠️')} <b>Finish your active game first!</b>"
        return await (edit_msg(chat_id, edit_message_id, txt) if edit_message_id else send_msg(chat_id, txt))

    try:
        gid = await db_open_game(uid, game, mode, stake, opponent=-1)
    except Exception as e:
        txt = f"{pe('❌')} <b>{html.escape(str(e))}</b>"
        return await (edit_msg(chat_id, edit_message_id, txt) if edit_message_id else send_msg(chat_id, txt))

    busy.add(uid)
    m = Match(game, mode, target_wins, stake, (uid, 0))
    sess = {
        "gid": gid, "type": "pvp", "chat_id": chat_id, "game": game,
        "stake": stake, "mode": mode, "target": target_wins, "match": m,
        "ua": uid, "ub": 0, "u_rolls": [], "b_rolls": [],
        "turn_uid": uid, "round_num": 1, "status": "waiting",
        "rolling": False, "last_action": time.time(), "created_at": time.time(),
        "lock": asyncio.Lock(), "prompt_msg_id": 0,
    }
    matches[gid] = sess
    user_match[uid] = gid

    g_meta = PVP_GAMES_META.get(game, {"emo": "🎲", "name": game.title()})
    win_amt = round(stake * 1.92, 2)
    text = (
        f"<blockquote>"
        f"{pe('🎯')} <b>New PvP Match!</b>\n"
        f"{game_pe(game)} <b>Game:</b> {g_meta['name']}\n"
        f"{pe('👤')} <b>Creator:</b> {mention(uid)}\n"
        f"{pe('💰')} <b>Bet:</b> <code>{usd(stake)}</code> | {pe('🏆')} <b>Win:</b> <code>{usd(win_amt)}</code>\n"
        f"{pe('⚙️')} <b>Mode:</b> {get_mode_label(mode)}\n"
        f"{pe('🎲')} <b>Format:</b> <b>{rolls}</b> roll(s) | First to <b>{target_wins}</b>"
        f"</blockquote>\n"
        f"Tap <b>Accept Match</b> below to play!"
    )
    pvp_kb = kb(
        [("Accept Match", f"pvp_join:{gid}", "success", "✅"),
         ("Cancel", f"pvp_cancel:{gid}", "danger", "❌")]
    )
    if edit_message_id:
        res = await edit_msg(chat_id, edit_message_id, text, markup=pvp_kb, owner_id=uid)
    else:
        res = await send_msg(chat_id, text, markup=pvp_kb, owner_id=uid)
    if res and "message_id" in res:
        sess["prompt_msg_id"] = res["message_id"]
    return res


@app.on_message(filters.command(["dice", "bowl", "basket", "bask", "football", "dart", "dices", "slot", "slots", "casino"]))
async def _send_opp_selector(
    chat_id: int,
    uid: int,
    game: str,
    stake: float,
    mode: str,
    target: int,
    rolls: int,
    edit_message_id: int | None = None,
    reply_to: int | None = None,
):
    opp_kb = kb(
        [("PvB (Bot)", f"opp:{game}:{stake}:{mode}:{target}:bot", "primary", "🤖"),
         ("PvP (Player)", f"opp:{game}:{stake}:{mode}:{target}:pvp", "success", "👤")],
        [("Cancel", "del", "danger", "❌")]
    )
    txt = (
        f"{game_pe(game)} <b>Choose your opponent</b>\n\n"
        f"{pe('💰')} <b>Stake:</b> <code>{usd(stake)}</code> {pe('🪙')}\n"
        f"{pe('⚙️')} <b>Mode:</b> {get_mode_label(mode)}\n"
        f"{pe('🏆')} <b>First to:</b> {target} ({rolls} roll/round)"
    )
    if edit_message_id:
        return await edit_msg(chat_id, edit_message_id, txt, markup=opp_kb, owner_id=uid)
    return await send_msg(chat_id, txt, markup=opp_kb, owner_id=uid, reply_to=reply_to)

async def games_cmd(client: Client, message: Message):
    if not await enforce_auto_verify(client, message):
        return
    uid = message.from_user.id
    chat_id = message.chat.id
    if message.chat.type == enums.ChatType.PRIVATE:
        return await send_msg(chat_id, f"{pe('⚠️')} <b>{mention(uid)}, PvP Games can only be played in our official Group Chat!</b>", reply_to=message.id)

    if not await is_admin(uid) and not await is_group_authorized(chat_id):
        return
    active_group_games = sum(1 for s in matches.values() if s.get("chat_id") == chat_id and s.get("status") in ["waiting", "playing"])
    if active_group_games >= 2:
        msg = await send_msg(chat_id, f"{pe('⏳')} <b>Please wait for the active games to end! Maximum 2 games allowed at once.</b>", reply_to=message.id)
        if msg and "message_id" in msg:
            await asyncio.sleep(3)
            await del_msg(chat_id, msg["message_id"])
        return

    conf = await get_config()
    min_bet = float(conf.get("min_bet", 1.0))
    user = await get_or_create_user(uid, message.from_user)
    bal = float(user.get("coin_balance", 0.0))

    raw_cmd = message.command[0].lower()
    game = {"dices": "dice", "slots": "slot", "casino": "slot", "bask": "basket"}.get(raw_cmd, raw_cmd)

    if len(message.command) < 2:
        return await send_msg(
            chat_id,
            f"{game_pe(game)} <b>Usage:</b>\n"
            f"• <code>/{raw_cmd} 50</code> (Mode → Points → Rolls)\n"
            f"• <code>/{raw_cmd} 50 2d3w c</code> (Crazy, 2 rolls, first to 3)",
            reply_to=message.id,
        )

    stake = parse_bet(message.command[1], bal)
    if stake == -1.0 or stake < min_bet:
        return await send_msg(chat_id, f"{pe('⚠️')} <b>Minimum bet is {usd(min_bet)}</b>", reply_to=message.id)
    if bal < stake:
        return await send_msg(chat_id, f"{pe('⚠️')} <b>Not enough coins to play</b>\n\n{pe('💼')} <b>Current coin balance: {usd(bal)}</b> {pe('🪙')}", owner_id=uid, reply_to=message.id)

    # Shortcut format: /dice 50 2d3w [c]
    if len(message.command) >= 3:
        m_fmt = re.fullmatch(r"(\d+)d(\d+)w", message.command[2].lower())
        if m_fmt:
            rolls = max(1, min(3, int(m_fmt.group(1))))
            wins = max(1, min(3, int(m_fmt.group(2))))
            is_crazy = len(message.command) >= 4 and message.command[3].lower() in ("c", "crazy")
            mode = _mode_from_rolls_and_crazy(rolls, is_crazy)
            await _send_opp_selector(chat_id, uid, game, stake, mode, wins, rolls, reply_to=message.id)
            return

    # Step 1: Select Mode (Normal / Crazy)
    sid = f"pvp_{uid}_{int(time.time() * 1000)}"
    PVP_PENDING_SETUPS[sid] = {"uid": uid, "chat_id": chat_id, "game": game, "stake": stake}
    mode_kb = kb(
        [("Normal", f"pvp_smode:{sid}:normal", "primary", "🎲"),
         ("Crazy", f"pvp_smode:{sid}:crazy", "danger", "💀")],
        [("Cancel", "del", "danger", "❌")],
    )
    await send_msg(
        chat_id,
        f"{game_pe(game)} <b>{PVP_GAMES_META[game]['name']} — Select Mode</b>\n"
        f"{pe('💰')} <b>Bet:</b> <code>{usd(stake)}</code>",
        markup=mode_kb,
        owner_id=uid,
        reply_to=message.id,
    )

# ================= RAIN & DRAW ADMIN COMMANDS =================
@app.on_message(filters.command("rain"))
async def rain_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    if len(message.command) < 6:
        return await send_msg(message.chat.id, "<b>Usage: /rain [amount] [winners] [min_daily_msgs] [min_daily_turnover] [time_in_mins]</b>\n<b>Example: /rain 50 5 10 100 1</b>", reply_to=message.id)
    try:
        total_amt = float(message.command[1])
        win_count = int(message.command[2])
        min_msgs = int(message.command[3])
        min_turnover = float(message.command[4])
        mins = float(message.command[5])
    except ValueError:
        return await send_msg(message.chat.id, f"{pe('❌')} <b>Invalid values! Check numbers.</b>", reply_to=message.id)
    if total_amt <= 0 or win_count <= 0 or mins <= 0:
        return await send_msg(message.chat.id, f"{pe('❌')} <b>Amount, winners, and time must be greater than 0.</b>", reply_to=message.id)

    host_id = message.from_user.id
    host_name = (message.from_user.first_name or "Admin") + (f" {message.from_user.last_name}" if message.from_user.last_name else "")
    host_mention = f"<a href='tg://user?id={host_id}'>{html.escape(host_name)}</a>"

    end_time = time.time() + (mins * 60)
    event_id = f"rain_{int(time.time())}"
    await rain_db.insert_one({
        "_id": event_id, "chat_id": message.chat.id, "amount": total_amt, "winners_count": win_count,
        "min_msgs": min_msgs, "min_turnover": min_turnover, "end_time": end_time,
        "host_id": host_id, "host_name": host_name,
        "participants": [], "participant_ips": []
    })
    time_str = f"{int(mins)}m 0s"
    text = (
        f"{pe('🌧')} <b>RAIN EVENT!</b> {pe('⛈')}\n\n"
        f"{pe('👤')} <b>Host: {host_mention}</b>\n"
        f"{pe('🌩')} <b>Total Prize: ${usd(total_amt)}</b>\n"
        f"{pe('🏆')} <b>Winners: {win_count}</b>\n"
        f"{pe('✏️')} <b>Required Activity: {min_msgs} daily messages in this group.</b>\n"
        f"{pe('🔄')} <b>Min Daily Coin Turnover: {usd(min_turnover)}</b>\n\n"
        f"{pe('👥')} <b>Participants: 0</b>\n"
        f"{pe('⏱')} <b>Ends In: {time_str}</b>"
    )
    markup = build_rain_post_kb(event_id, is_private=(message.chat.type == enums.ChatType.PRIVATE), uid=host_id)
    res = await send_msg(message.chat.id, text, markup=markup)
    if res and "message_id" in res:
        rain_msg_id = res["message_id"]
        # Pin the rain message
        try:
            await tg("pinChatMessage", retries=0, chat_id=message.chat.id, message_id=rain_msg_id, disable_notification=False)
        except Exception:
            pass
        # Send the coin rain sticker from redcube_stickers right below
        try:
            sticker_fid = await get_rain_sticker_file_id()
            if sticker_fid:
                await tg("sendSticker", retries=0, chat_id=message.chat.id, sticker=sticker_fid)
        except Exception:
            pass
        asyncio.create_task(rain_timer_task(message.chat.id, rain_msg_id, event_id, end_time, total_amt, win_count, min_msgs, min_turnover, host_id=host_id, host_name=host_name))

@app.on_message(filters.command("startdraw") & filters.private)
async def startdraw_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    conf = await get_config()
    if not conf.get("draw_enabled", True):
        return await send_msg(message.chat.id, f"{pe('⚠️')} <b>Draw now disabled, soon coming.</b>", reply_to=message.id)
    winners_count = conf.get("draw_winners_count", 10)
    prize_amt = conf.get("draw_amount", 2.0)
    all_users = await users_db.find({"verified": True}).to_list(length=None)
    eligible = []
    for u in all_users:
        if u.get("won_draw", False):
            continue
        pipeline = [{"$match": {"user_id": u["user_id"]}}, {"$group": {"_id": None, "total": {"$sum": "$message_count"}}}]
        act = await activity_db.aggregate(pipeline).to_list(1)
        msg_cnt = act[0]["total"] if act else 0
        if msg_cnt >= 100:
            eligible.append(u["user_id"])
    total_participants = len(eligible)
    selected_winners = random.sample(eligible, min(winners_count, total_participants)) if total_participants > 0 else []
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    await config_db.update_one({"_id": "latest_draw"}, {"$set": {"time": now_str, "total": total_participants, "amount": prize_amt, "winners": selected_winners}}, upsert=True)
    winners_text = ""
    for i, wid in enumerate(selected_winners, 1):
        u_doc = await users_db.find_one({"user_id": wid})
        name = await fetch_real_name(wid, u_doc.get("name") if u_doc else None)
        if await is_bot_banned(wid):
            winners_text += f"<b>{i}. {html.escape(name)} (No reward - Bot Banned)</b>\n"
            continue
        await users_db.update_one({"user_id": wid}, {"$inc": {"balance": prize_amt}, "$set": {"won_draw": True}})
        winners_text += f"<b>{i}. {html.escape(name)}</b>\n"
        try:
            await send_msg(wid, f"{pe('🎉')} <b>Congratulations! You won ${prize_amt} in the Daily Draw!</b>")
        except Exception:
            pass
    text = f"{pe('🎉')} <b>DAILY DRAW RESULTS</b> {pe('🎉')}\n\n{pe('⏱')} <b>Time:</b> {now_str}\n{pe('👥')} <b>Total Participants:</b> {total_participants}\n{pe('🎁')} <b>Prize:</b> ${prize_amt} each\n\n{pe('🏆')} <b>Winners:</b>\n{winners_text or '<b>None</b>\n'}"
    try:
        await send_msg(TRACK_GROUP_ID, text, disable_web_page_preview=True)
        await send_msg(message.chat.id, f"{pe('✅')} <b>Draw results published to the tracking group!</b>", reply_to=message.id)
    except Exception as e:
        await send_msg(message.chat.id, f"{pe('❌')} <b>Error publishing draw: {e}</b>", reply_to=message.id)


# ================= ADMIN PANEL & COMMANDS =================
@app.on_message(filters.command("addadmin"))
async def addadmin_cmd(client: Client, message: Message):
    if not message.from_user or message.from_user.id != OWNER_ID:
        return
    target_id, safe_name = await resolve_target_user(message, arg_index=1)
    if not target_id:
        return await send_msg(message.chat.id, "<b>Usage: Reply to a user or use /addadmin [@username/user_id]</b>", reply_to=message.id)
    if target_id == OWNER_ID:
        return await send_msg(message.chat.id, f"{pe('ℹ️')} <b>Owner is already a permanent admin.</b>", reply_to=message.id)

    await admins_db.update_one(
        {"user_id": target_id},
        {"$set": {"user_id": target_id, "name": safe_name, "added_at": time.time()}},
        upsert=True
    )
    ADMIN_CACHE["time"] = 0
    await send_msg(
        message.chat.id,
        f"{pe('✅')} <b>Admin Added!</b>\n\n{pe('🛡')} <b>User: <a href='tg://user?id={target_id}'>{safe_name}</a> (<code>{target_id}</code>)</b>",
        reply_to=message.id
    )


@app.on_message(filters.command("removeadmin"))
async def removeadmin_cmd(client: Client, message: Message):
    if not message.from_user or message.from_user.id != OWNER_ID:
        return
    target_id, safe_name = await resolve_target_user(message, arg_index=1)
    if not target_id:
        return await send_msg(message.chat.id, "<b>Usage: Reply to a user or use /removeadmin [@username/user_id]</b>", reply_to=message.id)
    if target_id == OWNER_ID:
        return await send_msg(message.chat.id, f"{pe('❌')} <b>Cannot remove the owner.</b>", reply_to=message.id)

    res = await admins_db.delete_one({"user_id": target_id})
    ADMIN_CACHE["time"] = 0
    if res.deleted_count > 0:
        await send_msg(
            message.chat.id,
            f"{pe('❌')} <b>Admin Removed!</b>\n\n{pe('👤')} <b>User: <a href='tg://user?id={target_id}'>{safe_name}</a> (<code>{target_id}</code>)</b>",
            reply_to=message.id
        )
    else:
        await send_msg(message.chat.id, f"{pe('⚠️')} <b>This user is not an admin.</b>", reply_to=message.id)


@app.on_message(filters.command("adminlist"))
async def adminlist_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    admins = await admins_db.find().to_list(100)
    owner_doc = await users_db.find_one({"user_id": OWNER_ID})
    owner_name = html.escape(await fetch_real_name(OWNER_ID, owner_doc.get("name") if owner_doc else None))

    txt = f"{pe('🛡')} <b>BOT ADMINS LIST</b>\n\n"
    txt += f"{pe('👑')} <b>Owner:</b> <a href='tg://user?id={OWNER_ID}'>{owner_name}</a> (<code>{OWNER_ID}</code>)\n\n"

    admin_lines = []
    for idx, a in enumerate(admins, start=1):
        aid = a.get("user_id")
        if not aid or aid == OWNER_ID:
            continue
        u_doc = await users_db.find_one({"user_id": aid})
        nm = html.escape(await fetch_real_name(aid, u_doc.get("name") if u_doc else a.get("name")))
        admin_lines.append(f"<b>{idx}. <a href='tg://user?id={aid}'>{nm}</a> (<code>{aid}</code>)</b>")

    if admin_lines:
        txt += f"{pe('👥')} <b>Admins ({len(admin_lines)}):</b>\n" + "\n".join(admin_lines)
    else:
        txt += "<b>No additional admins added yet.</b>"

    await send_msg(message.chat.id, txt, reply_to=message.id)

@app.on_message(filters.command("adminhelp") & filters.private)
async def admin_help_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    txt = f"{pe('🛡')} <b>Admin Command Reference</b>\n\n" \
          f"<b>Config & Set:</b>\n" \
          f"/setreward [amt] [req] - Set affiliate prize & req\n" \
          f"/setdraw [winners] [amt] - Set draw winners & amount\n" \
          f"/setminwd [amt] - Set min withdrawal\n" \
          f"/setminbet [amt] - Set min coin bet\n" \
          f"/setduoprize [1st] [2nd] [3rd] - Set weekly duo prizes\n" \
          f"/duoprizes [on/off] - Toggle weekly duo prizes\n" \
          f"/resetamount [amt] [@user/id] - Reset user real balance\n" \
          f"/addreffer [amt] [@user/id] - Add referrals to race\n\n" \
          f"<b>Toggles:</b>\n" \
          f"/draw [on/off] - Toggle draw\n" \
          f"/withdrawals [on/off] - Toggle withdrawals\n" \
          f"/affiliate_toggle [on/off] - Toggle affiliates\n" \
          f"/race [on/off] - Toggle 7-day Coin Race\n" \
          f"/refferal [on/off] - Toggle 7-day Referral Race\n\n" \
          f"<b>Balances & Coins:</b>\n" \
          f"/addbal [amt] [@user/id] | /removebal [amt] [@user/id]\n" \
          f"/addcoins [amt] [@user/id] | /removecoins [amt] [@user/id]\n" \
          f"/coinsreport - Top 20 coin balances\n" \
          f"/balancereport - Top 20 real balances\n\n" \
          f"<b>Events & Giveaway:</b>\n" \
          f"/rain [amt] [win] [msgs] [turnover] [mins]\n" \
          f"/startdraw - Run draw\n" \
          f"/giveaway - Open Giveaway Manager\n" \
          f"/givewayref [name] | /givewaycheck [name]\n\n" \
          f"<b>Users, Groups & Moderation:</b>\n" \
          f"/access [group_id] | /revoke [group_id]\n" \
          f"/approveall [group_id] - Approve all pending join requests\n" \
          f"/sendverify - Send verify button to unverified users\n" \
          f"/botban [@user/id] | /botunban [@user/id] - Reward ban/unban\n" \
          f"/unmuteall [group_id] - Unmute tracked/known members\n" \
          f"/report [@user/id] | /reportbot | /broadcast"
    await send_msg(message.chat.id, txt, reply_to=message.id)


@app.on_message(filters.command("setreward") & filters.private)
async def set_reward_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    if len(message.command) < 3:
        return await send_msg(message.chat.id, "<b>Usage: /setreward [reward_amount] [required_invites]</b>", reply_to=message.id)
    try:
        reward = float(message.command[1])
        req = int(message.command[2])
        await config_db.update_one({"_id": "settings"}, {"$set": {"affiliate_reward": reward, "affiliate_req": req}}, upsert=True)
        CONFIG_CACHE["time"] = 0
        await send_msg(message.chat.id, f"{pe('✅')} <b>Affiliate reward updated: ${reward} for every {req} invites.</b>", reply_to=message.id)
    except Exception as e:
        await send_msg(message.chat.id, f"{pe('❌')} <b>Error: {e}</b>", reply_to=message.id)


@app.on_message(filters.command("setdraw") & filters.private)
async def set_draw_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    if len(message.command) < 3:
        return await send_msg(message.chat.id, "<b>Usage: /setdraw [winners_count] [prize_amount]</b>", reply_to=message.id)
    try:
        wc = int(message.command[1])
        amt = float(message.command[2])
        await config_db.update_one({"_id": "settings"}, {"$set": {"draw_winners_count": wc, "draw_amount": amt}}, upsert=True)
        CONFIG_CACHE["time"] = 0
        await send_msg(message.chat.id, f"{pe('✅')} <b>Draw settings updated: {wc} winners, ${amt} each.</b>", reply_to=message.id)
    except Exception as e:
        await send_msg(message.chat.id, f"{pe('❌')} <b>Error: {e}</b>", reply_to=message.id)


@app.on_message(filters.command("setminwd") & filters.private)
async def set_min_wd_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    if len(message.command) < 2:
        return await send_msg(message.chat.id, "<b>Usage: /setminwd [amount]</b>", reply_to=message.id)
    try:
        amt = float(message.command[1])
        await config_db.update_one({"_id": "settings"}, {"$set": {"min_withdrawal": amt}}, upsert=True)
        CONFIG_CACHE["time"] = 0
        await send_msg(message.chat.id, f"{pe('✅')} <b>Minimum withdrawal set to ${amt}.</b>", reply_to=message.id)
    except Exception as e:
        await send_msg(message.chat.id, f"{pe('❌')} <b>Error: {e}</b>", reply_to=message.id)


@app.on_message(filters.command("setminbet") & filters.private)
async def set_min_bet_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    if len(message.command) < 2:
        return await send_msg(message.chat.id, "<b>Usage: /setminbet [amount]</b>", reply_to=message.id)
    try:
        amt = float(message.command[1])
        await config_db.update_one({"_id": "settings"}, {"$set": {"min_bet": amt}}, upsert=True)
        CONFIG_CACHE["time"] = 0
        await send_msg(message.chat.id, f"{pe('✅')} <b>Minimum coin bet set to {usd(amt)}.</b>", reply_to=message.id)
    except Exception as e:
        await send_msg(message.chat.id, f"{pe('❌')} <b>Error: {e}</b>", reply_to=message.id)


@app.on_message(filters.command("draw") & filters.private)
async def draw_toggle_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    if len(message.command) < 2 or message.command[1].lower() not in ["on", "off"]:
        return await send_msg(message.chat.id, "<b>Usage: /draw [on/off]</b>", reply_to=message.id)
    st = message.command[1].lower() == "on"
    await config_db.update_one({"_id": "settings"}, {"$set": {"draw_enabled": st}}, upsert=True)
    CONFIG_CACHE["time"] = 0
    await send_msg(message.chat.id, f"{pe('✅')} <b>Draw system turned {'ON' if st else 'OFF'}.</b>", reply_to=message.id)


@app.on_message(filters.command("withdrawals") & filters.private)
async def wd_toggle_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    if len(message.command) < 2 or message.command[1].lower() not in ["on", "off"]:
        return await send_msg(message.chat.id, "<b>Usage: /withdrawals [on/off]</b>", reply_to=message.id)
    st = message.command[1].lower() == "on"
    await config_db.update_one({"_id": "settings"}, {"$set": {"withdrawal_enabled": st}}, upsert=True)
    CONFIG_CACHE["time"] = 0
    await send_msg(message.chat.id, f"{pe('✅')} <b>Withdrawals turned {'ON' if st else 'OFF'}.</b>", reply_to=message.id)


@app.on_message(filters.command("affiliate_toggle") & filters.private)
async def aff_toggle_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    if len(message.command) < 2 or message.command[1].lower() not in ["on", "off"]:
        return await send_msg(message.chat.id, "<b>Usage: /affiliate_toggle [on/off]</b>", reply_to=message.id)
    st = message.command[1].lower() == "on"
    await config_db.update_one({"_id": "settings"}, {"$set": {"affiliate_enabled": st}}, upsert=True)
    CONFIG_CACHE["time"] = 0
    await send_msg(message.chat.id, f"{pe('✅')} <b>Affiliate system turned {'ON' if st else 'OFF'}.</b>", reply_to=message.id)


@app.on_message(filters.command(["addbal", "removebal"]))
async def bal_mod_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    if len(message.command) < 2:
        return await send_msg(message.chat.id, f"<b>Usage: /{message.command[0]} [amount] [@username/user_id]</b>", reply_to=message.id)
    try:
        amt = float(message.command[1])
    except ValueError:
        return await send_msg(message.chat.id, f"{pe('❌')} <b>Invalid amount!</b>", reply_to=message.id)
    target_id, safe_name = await resolve_target_user(message, arg_index=2)
    if not target_id:
        return await send_msg(message.chat.id, f"{pe('⚠️')} <b>Reply to a user or provide a username/user ID.</b>", reply_to=message.id)
    await get_or_create_user(target_id)
    if message.command[0].lower() == "addbal":
        await users_db.update_one({"user_id": target_id}, {"$inc": {"balance": amt}})
        await send_msg(message.chat.id, f"{pe('✅')} <b>Added ${amt} real balance to <a href='tg://user?id={target_id}'>{safe_name}</a> (<code>{target_id}</code>).</b>", reply_to=message.id)
    else:
        await users_db.update_one({"user_id": target_id}, {"$inc": {"balance": -amt}})
        await send_msg(message.chat.id, f"{pe('❌')} <b>Removed ${amt} real balance from <a href='tg://user?id={target_id}'>{safe_name}</a> (<code>{target_id}</code>).</b>", reply_to=message.id)

@app.on_message(filters.command("coinresetall"))
async def coinresetall_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    res = await users_db.update_many(
        {"coin_balance": {"$gt": 5000.0}},
        {"$set": {"coin_balance": 5000.0}}
    )
    await send_msg(
        message.chat.id,
        f"{pe('✅')} <b>Coin Reset Completed!</b>\n\n"
        f"{pe('👥')} <b>Updated Users (above 5,000): {res.modified_count}</b>\n"
        f"{pe('🪙')} <b>New Coin Balance: 5,000.00</b>\n"
        f"<i>Users with 5,000 or fewer coins were not changed.</i>",
        reply_to=message.id
    )

@app.on_message(filters.command(["addcoins", "removecoins"]))
async def coins_mod_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    if len(message.command) < 2:
        return await send_msg(message.chat.id, f"<b>Usage: /{message.command[0]} [amount] [@username/user_id]</b>", reply_to=message.id)
    try:
        amt = float(message.command[1])
    except ValueError:
        return await send_msg(message.chat.id, f"{pe('❌')} <b>Invalid amount!</b>", reply_to=message.id)
    target_id, safe_name = await resolve_target_user(message, arg_index=2)
    if not target_id:
        return await send_msg(message.chat.id, f"{pe('⚠️')} <b>Reply to a user or provide a username/user ID.</b>", reply_to=message.id)
    await get_or_create_user(target_id)
    if message.command[0].lower() == "addcoins":
        await users_db.update_one({"user_id": target_id}, {"$inc": {"coin_balance": amt}})
        await send_msg(message.chat.id, f"{pe('✅')} <b>Added {usd(amt)} coins to <a href='tg://user?id={target_id}'>{safe_name}</a> (<code>{target_id}</code>).</b>", reply_to=message.id)
    else:
        await users_db.update_one({"user_id": target_id}, {"$inc": {"coin_balance": -amt}})
        await send_msg(message.chat.id, f"{pe('❌')} <b>Removed {usd(amt)} coins from <a href='tg://user?id={target_id}'>{safe_name}</a> (<code>{target_id}</code>).</b>", reply_to=message.id)


@app.on_message(filters.command("broadcast") & filters.private)
async def broadcast_cmd(client: Client, message: Message):
    if not message.from_user or not await is_admin(message.from_user.id):
        return
    if not message.reply_to_message:
        return await send_msg(message.chat.id, f"{pe('⚠️')} <b>Reply to a message with /broadcast</b>", reply_to=message.id)
    user_states[message.from_user.id] = {"state": "wait_broadcast_target", "msg_id": message.reply_to_message.id}
    btns = kb([("Users Only", "bc_users", "primary", "👤"), ("Groups Only", "bc_groups", "primary", "👥")], [("Both", "bc_both", "success", "🌐")])
    await send_msg(message.chat.id, "<b>Where do you want to broadcast?</b>", markup=btns, reply_to=message.id, owner_id=message.from_user.id)


# ================= CHAT JOIN REQUEST & GROUP ACTIVITY =================
@app.on_chat_join_request()
async def join_request_handler(client: Client, request: ChatJoinRequest):
    user = request.from_user
    chat_id = request.chat.id
    if chat_id != TRACK_GROUP_ID and not await is_group_authorized(chat_id):
        return
    if not user or user.is_bot:
        return

    inviter_id = None
    if request.invite_link and request.invite_link.creator:
        if not request.invite_link.creator.is_bot:
            inviter_id = request.invite_link.creator.id
    if not inviter_id and request.invite_link and request.invite_link.name and request.invite_link.name.startswith("Affiliate_"):
        try:
            inviter_id = int(request.invite_link.name.split("_", 1)[1])
        except Exception:
            inviter_id = None

    pending_join_requests[user.id] = {
        "inviter_id": inviter_id,
        "chat_id": chat_id,
        "ts": time.time()
    }
    await get_or_create_user(user.id, user)

    try:
        bot_uname = BOT_USERNAME or (BOT_TOKEN.split(":")[0] if ":" in BOT_TOKEN else "Bot")
        verify_url = f"https://t.me/{bot_uname}?start=req_{user.id}"
        dm_text = (
            f"{pe('🛡')} <b>Welcome to @redcube!</b>\n\n"
            f"<b>Your join request has been received. Click the button below to verify and enter the group.</b>"
        )
        await send_msg(user.id, dm_text, markup={"inline_keyboard": [[btn("Verify", url=verify_url, style="success", icon="✅")]]})
    except Exception:
        pass

@app.on_message(filters.group & filters.dice)
async def self_roll_dice_handler(client: Client, message: Message):
    if not message.from_user or message.from_user.is_bot:
        return
    if message.forward_date or message.forward_from:
        return

    uid = message.from_user.id
    chat_id = message.chat.id
    gid = user_match.get(uid)
    if not gid:
        return

    sess = matches.get(gid)
    if not sess or sess.get("status") != "playing" or sess.get("chat_id") != chat_id:
        return

    if uid == sess.get("turn_uid") and message.dice.emoji == get_game_emo(sess["game"]):
        asyncio.create_task(handle_self_roll(sess, uid, int(message.dice.value), reply_to_id=message.id))


@app.on_message(filters.group & ~filters.dice)
async def group_activity_handler(client: Client, message: Message):
    if not message.from_user or message.from_user.is_bot:
        return
    uid = message.from_user.id
    chat_id = message.chat.id

    is_adm = await is_admin(uid)
    if not is_adm and not await is_group_authorized(chat_id):
        return

    if not is_adm:
        full_name = f"{message.from_user.first_name or ''} {message.from_user.last_name or ''}"
        name_tags = re.findall(r"@[a-zA-Z0-9_]{3,}", full_name)
        disallowed_tags = [t for t in name_tags if t.lower() != REQUIRED_USERNAME_TAG.lower()]
        if disallowed_tags:
            try:
                await message.delete()
            except Exception:
                pass
            warn_msg = await send_msg(
                chat_id,
                f"{pe('⚠️')} <b>{mention(uid, message.from_user.first_name)}, other casino/channel tags in your name are not allowed!</b>\n"
            )
            if warn_msg and "message_id" in warn_msg:
                asyncio.create_task(del_msg_later(chat_id, warn_msg["message_id"], 60))
            return

    if message.text and not is_adm:
        t_low = message.text.lower()
        if any(p in t_low for p in BANNED_PROMOS):
            try:
                await message.delete()
            except Exception:
                pass
            return

    await get_or_create_user(uid, message.from_user)
    today = str(datetime.date.today())
    await activity_db.update_one(
        {"user_id": uid, "group_id": chat_id, "date": today},
        {"$inc": {"message_count": 1}},
        upsert=True
    )
    asyncio.create_task(process_duo_message_activity(uid, message.from_user))

    await get_or_create_user(uid, message.from_user)
    today = str(datetime.date.today())
    await activity_db.update_one(
        {"user_id": uid, "group_id": chat_id, "date": today},
        {"$inc": {"message_count": 1}},
        upsert=True
    )
    asyncio.create_task(process_duo_message_activity(uid, message.from_user))


# ================= PRIVATE MESSAGES & STATES =================
@app.on_message(filters.private & ~filters.command([
    "start", "help", "lang", "verify", "affiliate", "leaderboard", "daily", "weekly", "monthly",
    "draw", "support", "withdraw", "close", "profile", "stats", "race", "refferal",
    "addreffer", "resetamount", "givewayref", "givewaycheck", "giveaway", "startdraw",
    "adminhelp", "setreward", "setdraw", "setminwd", "setminbet", "setduoprize", "duoprizes",
    "access", "revoke", "approveall", "addbal", "removebal", "addcoins", "removecoins", "coinsreport",
    "balancereport", "report", "reportbot", "broadcast", "bonus", "tip", "bj", "blackjack",
    "plinko", "mines",
    "anonymous", "announumus", "coinresetall" , "botban", "botunban", "unmuteall", "sendverify", "addadmin" , "removeadmin" , "adminlist"
]))
async def private_states_handler(client: Client, message: Message):
    if not message.from_user:
        return
    if await check_double_msg((message.chat.id, message.id)):
        return
    uid = message.from_user.id
    lang = await get_lang(uid)

    if uid in active_tickets:
        target_id = active_tickets[uid]
        try:
            await asyncio.wait_for(message.copy(target_id), timeout=4)
        except Exception as e:
            await send_msg(uid, f"{pe('❌')} <b>Error sending message: {e}</b>")
        return

    for (c_uid, gw_id), cap_sess in list(giveaway_captcha_sessions.items()):
        if c_uid == uid:
            if (time.time() - cap_sess.get("ts", 0)) > 180:
                giveaway_captcha_sessions.pop((c_uid, gw_id), None)
                continue
            txt_ans = (message.text or "").strip()
            if txt_ans == str(cap_sess.get("ans")):
                giveaway_captcha_sessions.pop((c_uid, gw_id), None)
                ok, msg_txt = await complete_giveaway_join(uid, gw_id, aff_name=cap_sess.get("aff_name"))
                await send_msg(uid, f"{pe('✅')} <b>{html.escape(msg_txt)}</b>" if ok else f"{pe('ℹ️')} <b>{html.escape(msg_txt)}</b>")
                return
            else:
                await send_msg(uid, f"{pe('❌')} <b>Wrong answer! Try again:</b>")
                return

    wiz = giveaway_wizard.get(uid)
    if wiz and wiz.get("step"):
        step = wiz["step"]
        data = wiz["data"]
        txt = (message.text or "").strip()
        if step == "wait_host":
            data["host"] = txt or (message.from_user.first_name or "Host")
            wiz["step"] = "wait_amount"
            await update_giveaway_wizard_msg(uid, f"{pe('💰')} <b>Enter Prize Pool amount (e.g., $100 or 5,000 Coins):</b>")
            return
        elif step == "wait_amount":
            data["amount"] = txt or "$10"
            wiz["step"] = "wait_winners"
            await update_giveaway_wizard_msg(uid, f"{pe('🏆')} <b>How many winners should be selected? (Send a number, e.g., 1, 3, 5):</b>")
            return
        elif step == "wait_winners":
            try:
                w_cnt = max(1, int(re.findall(r"\d+", txt)[0]))
            except Exception:
                w_cnt = 1
            data["winners_count"] = w_cnt
            wiz["step"] = "wait_title"
            await update_giveaway_wizard_msg(uid, f"{pe('🎉')} <b>Enter Giveaway Title (e.g., MEGA GIVEAWAY):</b>")
            return
        elif step == "wait_title":
            data["title"] = txt or "GIVEAWAY"
            wiz["step"] = "wait_banner"
            skip_kb = kb([("Skip Banner", "gw_skip_banner", "primary", "➡️")])
            await update_giveaway_wizard_msg(uid, f"{pe('🖼')} <b>Send a banner photo or click Skip Banner:</b>", markup=skip_kb)
            return
        elif step == "wait_banner":
            if message.photo:
                data["banner_photo_id"] = message.photo.file_id
            wiz["step"] = "wait_channel"
            skip_kb = kb([("Skip Channel", "gw_skip_channel", "primary", "➡️")])
            await update_giveaway_wizard_msg(uid, f"{pe('📢')} <b>Send Force Join Channel (@username or link) or click Skip Channel:</b>", markup=skip_kb)
            return
        elif step == "wait_channel":
            if txt:
                norm_ref = _normalize_chat_ref(txt)
                if not norm_ref:
                    skip_kb = kb([("Skip Channel", "gw_skip_channel", "primary", "➡️")])
                    await update_giveaway_wizard_msg(uid, f"{pe('❌')} <b>Invalid channel reference! Send a public @username or channel ID, or click Skip Channel:</b>", markup=skip_kb)
                    return
                ok_adm, ch_label, err_msg = await is_bot_admin_in_chat(client, norm_ref)
                if not ok_adm:
                    skip_kb = kb([("Skip Channel", "gw_skip_channel", "primary", "➡️")])
                    await update_giveaway_wizard_msg(uid, f"{pe('❌')} <b>{err_msg}</b>", markup=skip_kb)
                    return
                data["force_channel"] = ch_label or str(norm_ref)
            wiz["step"] = "conditions"
            cond_txt, cond_kb = build_giveaway_wizard_conditions_ui(uid, data)
            await update_giveaway_wizard_msg(uid, cond_txt, markup=cond_kb)
            return
        elif step == "wait_minmsg":
            try:
                m_cnt = max(0, int(re.findall(r"\d+", txt)[0]))
            except Exception:
                m_cnt = 0
            data["min_messages"] = m_cnt
            wiz["step"] = "conditions"
            cond_txt, cond_kb = build_giveaway_wizard_conditions_ui(uid, data)
            await update_giveaway_wizard_msg(uid, cond_txt, markup=cond_kb)
            return
        elif step == "wait_notes":
            data["notes"] = "" if txt.lower() == "skip" else txt
            wiz["step"] = "wait_duration"
            await update_giveaway_wizard_msg(uid, f"{pe('⏱')} <b>Enter Giveaway Duration (e.g., 10m, 1h, 2d):</b>")
            return
        elif step == "wait_duration":
            dur_str = txt or "1h"
            data["duration_str"] = dur_str
            dur_sec = parse_duration_seconds(dur_str)
            gw_id = f"gw_{int(time.time())}_{uid}"
            end_time = time.time() + dur_sec
            target_chat = data.get("target_chat_id", TRACK_GROUP_ID)

            if not BOT_USERNAME:
                try:
                    me = await client.get_me()
                    if me and me.username:
                        globals()["BOT_USERNAME"] = me.username
                except Exception:
                    pass

            gw_doc = {
                "_id": gw_id,
                "title": data.get("title") or "GIVEAWAY",
                "amount": data.get("amount") or "$10",
                "winners_count": max(1, int(data.get("winners_count", 1) or 1)),
                "host": data.get("host") or "Host",
                "banner_photo_id": data.get("banner_photo_id"),
                "force_channel": data.get("force_channel"),
                "force_group": True,
                "target_chat_id": target_chat,
                "cond_name": bool(data.get("cond_name", False)),
                "cond_bio": bool(data.get("cond_bio", False)),
                "cond_premium": bool(data.get("cond_premium", False)),
                "min_messages": int(data.get("min_messages", 0) or 0),
                "captcha": bool(data.get("captcha", True)),
                "notes": data.get("notes") or "",
                "end_time": end_time,
                "status": "active",
                "participants": [],
                "posts": [],
                "created_by": uid,
                "created_at": time.time()
            }
            await giveaways_db.insert_one(gw_doc)

            post_text = build_giveaway_post_text(gw_doc)
            post_kb = get_giveaway_post_kb(gw_id)
            posts_locs = []

            if data.get("banner_photo_id"):
                p_res = await send_photo_msg(target_chat, data["banner_photo_id"], caption=post_text, markup=post_kb)
                if p_res and "message_id" in p_res:
                    posts_locs.append({"chat_id": target_chat, "message_id": p_res["message_id"], "is_photo": True})
            else:
                p_res = await send_msg(target_chat, post_text, markup=post_kb)
                if p_res and "message_id" in p_res:
                    posts_locs.append({"chat_id": target_chat, "message_id": p_res["message_id"], "is_photo": False})

            await giveaways_db.update_one({"_id": gw_id}, {"$set": {"posts": posts_locs}})
            start_giveaway_countdown(gw_id)
            wiz["step"] = None
            giveaway_wizard.pop(uid, None)
            await send_msg(uid, f"{pe('✅')} <b>Giveaway Launched! ID: <code>{gw_id}</code></b>")
            return

    if uid in user_states:
        st = user_states[uid]
        state_name = st.get("state")

        if state_name == "wait_for_support":
            reason = message.text or "No text provided"
            del user_states[uid]
            tkt_id = f"TKT-{random.randint(1000, 9999)}"
            pending_tickets[uid] = {"tkt": tkt_id, "reason": reason, "user": message.from_user}
            await send_msg(uid, TR[lang]["sup_sent"].format(tkt=tkt_id), reply_to=message.id)
            admin_txt = f"{pe('🎟')} <b>New Support Ticket: {tkt_id}</b>\n\n{pe('👤')} <b>From: {mention(uid, message.from_user.first_name)}</b>\n<b>Reason:</b>\n{html.escape(reason)}"
            admin_kb = kb([("Accept", f"tkt_acc_{uid}", "success", "✅"), ("Reject", f"tkt_rej_{uid}", "danger", "❌")])
            for a_id in await get_all_admin_ids():
                try:
                    r = await send_msg(a_id, admin_txt, markup=admin_kb, owner_id=a_id)
                    if r and "message_id" in r:
                        admin_ticket_msgs.setdefault(uid, []).append((a_id, r["message_id"]))
                except Exception:
                    pass
            return

        elif state_name == "wait_for_address":
            addr = (message.text or "").strip()
            if not addr:
                return await send_msg(uid, f"{pe('❌')} <b>Please enter a valid address/details.</b>", reply_to=message.id)
            amt = st.get("amount", 0.0)
            method = st.get("method", "Redcube Wallet")
            del user_states[uid]
            u_doc = await get_or_create_user(uid, message.from_user)
            if float(u_doc.get("balance", 0.0)) < amt:
                return await send_msg(uid, f"{pe('❌')} <b>Insufficient real balance.</b>", reply_to=message.id)
            await users_db.update_one({"user_id": uid}, {"$inc": {"balance": -amt, "total_withdrawn": amt}})
            pending_withdrawals[uid] = {"amount": amt, "address": addr, "method": method, "user": message.from_user, "admin_msgs": []}
            await send_msg(uid, f"{pe('✅')} <b>Withdrawal request for ${usd(amt)} submitted! Awaiting admin approval.</b>", reply_to=message.id)
            adm_txt = (
                f"{pe('💸')} <b>New Withdrawal Request</b>\n\n"
                f"{pe('👤')} <b>User: {mention(uid, message.from_user.first_name)}</b> (<code>{uid}</code>)\n"
                f"{pe('🏦')} <b>Method:</b> {html.escape(method)}\n"
                f"{pe('💰')} <b>Amount:</b> <b>${usd(amt)}</b>\n"
                f"{pe('📍')} <b>Details:</b> <code>{html.escape(addr)}</code>"
            )
            adm_kb = kb([("Approve", f"wd_app_{uid}", "success", "✅"), ("Reject", f"wd_rej_{uid}", "danger", "❌")])
            for a_id in await get_all_admin_ids():
                try:
                    r = await send_msg(a_id, adm_txt, markup=adm_kb, owner_id=a_id)
                    if r and "message_id" in r:
                        pending_withdrawals[uid]["admin_msgs"].append({"chat_id": a_id, "message_id": r["message_id"]})
                except Exception:
                    pass
            return

        elif state_name == "wait_wd_tx_link":
            target_uid = st.get("target_uid")
            tx_link = (message.text or "").strip()
            del user_states[uid]
            wd_info = pending_withdrawals.pop(target_uid, None)
            if not wd_info:
                return await send_msg(uid, f"{pe('⚠️')} <b>Withdrawal already processed.</b>", reply_to=message.id)
            t_lang = await get_lang(target_uid)
            amt = wd_info.get("amount", 0.0)
            await send_msg(target_uid, TR[t_lang]["wd_app_tx"].format(amount=usd(amt), tx_link=html.escape(tx_link)), disable_web_page_preview=False)
            admin_tag = format_admin_tag(uid, message.from_user)
            done_adm_txt = (
                f"{pe('✅')} <b>Withdrawal Approved</b>\n\n"
                f"{pe('🛡')} <b>By:</b> {admin_tag}"
            )
            await _update_all_admin_wd_panels(wd_info, done_adm_txt)
            await send_msg(uid, f"{pe('✅')} <b>Withdrawal approved and sent to user!</b>", reply_to=message.id)
            return

        elif state_name == "wait_wd_reject_reason":
            target_uid = st.get("target_uid")
            reason = (message.text or "Rejected by admin").strip()
            st["reason"] = reason
            st["state"] = "wait_wd_reject_refund"
            refund_kb = kb(
                [("Refund", f"wd_ref_yes_{target_uid}", "success", "🔄"),
                 ("No Refund", f"wd_ref_no_{target_uid}", "danger", "❌")]
            )
            await send_msg(uid, f"<b>Reason recorded:</b> {html.escape(reason)}\n\n<b>Refund ${usd(st.get('amount', 0.0))} to user's balance?</b>", markup=refund_kb, reply_to=message.id, owner_id=uid)
            return


# ================= CALLBACK QUERIES HANDLER =================
@app.on_callback_query()
async def callback_handler(client: Client, callback_query: CallbackQuery):
    asyncio.create_task(_process_callback_async(client, callback_query))


async def _process_callback_async(client: Client, callback_query: CallbackQuery):
    data = callback_query.data or ""
    uid = callback_query.from_user.id
    cb_id = callback_query.id
    msg = callback_query.message

    if await check_double_cb(uid, data):
        return

    if data == "del":
        await answer_cb(cb_id, show_alert=False)
        if msg:
            await del_msg(msg.chat.id, msg.id)
        return

    if data == "noop":
        await answer_cb(cb_id, show_alert=False)
        return

    if data == "check_fsub":
        if await is_user_subscribed(client, uid):
            await answer_cb(cb_id, "Verified! Welcome.", show_alert=False)
            if msg:
                await del_msg(msg.chat.id, msg.id)
            user = await get_or_create_user(uid, callback_query.from_user)
            lang = await get_lang(uid)
            welcome_body = TR[lang]["welcome"].format(tag=REQUIRED_USERNAME_TAG, link=user.get("bio_link") or "No Link Generated")
            await send_msg(msg.chat.id if msg else uid, welcome_body, markup=get_main_menu(lang), disable_web_page_preview=True, owner_id=uid)
        else:
            await answer_cb(cb_id, "You have not joined both the channel and group yet!", show_alert=True)
        return

    if data.startswith("req_confirm_"):
        try:
            target_uid = int(data.split("_", 2)[2])
        except Exception:
            return await answer_cb(cb_id, "Invalid request.", show_alert=True)
        if uid != target_uid:
            return await answer_cb(cb_id, "This button is not for you!", show_alert=True)
        req_info = pending_join_requests.pop(uid, None)
        if not req_info:
            return await answer_cb(cb_id, "Already verified or expired!", show_alert=False)
        target_chat = req_info.get("chat_id", TRACK_GROUP_ID)
        inviter_id = req_info.get("inviter_id")
        try:
            await asyncio.wait_for(client.approve_chat_join_request(target_chat, uid), timeout=5)
        except Exception:
            try:
                await tg("approveChatJoinRequest", retries=0, chat_id=target_chat, user_id=uid)
            except Exception:
                pass
        if inviter_id and inviter_id != uid:
            asyncio.create_task(credit_direct_affiliate(client, uid, inviter_id, target_chat, user_obj=callback_query.from_user))
        await answer_cb(cb_id, "Verified! Join request approved.", show_alert=False)
        if msg:
            await edit_msg(msg.chat.id, msg.id, f"{pe('✅')} <b>Verification Complete! Your join request has been approved.</b>")
        return

    # -------- DUO CALLBACKS --------
    if data.startswith("duo_pick:"):
        parts = data.split(":", 2)
        if len(parts) < 3:
            return await answer_cb(cb_id, "Invalid selection.", show_alert=True)
        _, req_key, chosen_type = parts
        req = pending_duo_requests.get(req_key)
        if not req:
            return await answer_cb(cb_id, "This duo request has expired.", show_alert=True)
        if uid != req["req_id"]:
            return await answer_cb(cb_id, "Only the requester can pick the duo type!", show_alert=True)
        if await get_user_duo(req["req_id"]) or await get_user_duo(req["target_id"]):
            pending_duo_requests.pop(req_key, None)
            return await answer_cb(cb_id, "One of you is already in a duo!", show_alert=True)

        req["duo_type"] = chosen_type
        req_name = html.escape(callback_query.from_user.first_name or "User")
        target_name = req["target_name"]
        confirm_kb = kb(
            [("Accept Duo", f"duo_acc:{req_key}", "success", "✅"),
             ("Decline", f"duo_rej:{req_key}", "danger", "❌")]
        )
        txt = (
            f"{pe('🤝')} <b>DUO REQUEST ({html.escape(chosen_type)})</b>\n\n"
            f"<b><a href='tg://user?id={req['req_id']}'>{req_name}</a> invited {target_name} to form a <u>{html.escape(chosen_type)}</u> duo!</b>\n\n"
            f"<b>{target_name}, tap Accept Duo to pair up.</b>"
        )
        await answer_cb(cb_id, f"Selected: {chosen_type}", show_alert=False)
        if msg:
            await edit_msg(msg.chat.id, msg.id, txt, markup=confirm_kb, owner_id=req["target_id"])
        return

    if data.startswith("duo_cancel:"):
        req_key = data.split(":", 1)[1]
        req = pending_duo_requests.get(req_key)
        if not req:
            return await answer_cb(cb_id, "Already cancelled or expired.", show_alert=False)
        if uid != req["req_id"] and not await is_admin(uid):
            return await answer_cb(cb_id, "Only the requester can cancel!", show_alert=True)
        pending_duo_requests.pop(req_key, None)
        await answer_cb(cb_id, "Cancelled.", show_alert=False)
        if msg:
            await edit_msg(msg.chat.id, msg.id, f"{pe('❌')} <b>Duo request cancelled.</b>")
        return

    if data.startswith("duo_acc:"):
        req_key = data.split(":", 1)[1]
        req = pending_duo_requests.get(req_key)
        if not req:
            return await answer_cb(cb_id, "This duo request has expired.", show_alert=True)
        if uid != req["target_id"] and uid != req["req_id"]:
            return await answer_cb(cb_id, "This duo request is not for you!", show_alert=True)

        u1, u2 = req["req_id"], req["target_id"]
        if await get_user_duo(u1) or await get_user_duo(u2):
            pending_duo_requests.pop(req_key, None)
            return await answer_cb(cb_id, "Already in a duo!", show_alert=True)

        ok1, err1 = await has_required_name_and_bio(u1)
        ok2, err2 = await has_required_name_and_bio(u2)
        if not ok1 or not ok2:
            pending_duo_requests.pop(req_key, None)
            reason = err1 if not ok1 else err2
            return await answer_cb(cb_id, f"Requirement failed: {reason}", show_alert=True)

        pending_duo_requests.pop(req_key, None)
        duo_type = req.get("duo_type") or "Friends"
        duo_doc = {
            "users": [u1, u2],
            "duo_type": duo_type,
            "duo_name": "Unknown Duo",
            "style": "classic",
            "xp": 0,
            "streak": 0,
            "rep": 0,
            "active": True,
            "created_at": time.time(),
            "chat_id": req.get("chat_id", msg.chat.id if msg else TRACK_GROUP_ID),
        }
        await duos_db.insert_one(duo_doc)
        await answer_cb(cb_id, "Duo created!", show_alert=False)
        card_txt = await format_duo_card(duo_doc)
        if msg:
            await edit_msg(msg.chat.id, msg.id, f"{pe('🎉')} <b>New {html.escape(duo_type)} Duo Formed!</b>\n\n{card_txt}")
        return

    if data.startswith("duo_rej:"):
        req_key = data.split(":", 1)[1]
        req = pending_duo_requests.get(req_key)
        if not req:
            return await answer_cb(cb_id, "Already declined or expired.", show_alert=False)
        if uid != req["target_id"] and uid != req["req_id"] and not await is_admin(uid):
            return await answer_cb(cb_id, "This duo request is not for you!", show_alert=True)
        pending_duo_requests.pop(req_key, None)
        await answer_cb(cb_id, "Duo request declined.", show_alert=False)
        if msg:
            await edit_msg(msg.chat.id, msg.id, f"{pe('❌')} <b>Duo request declined.</b>")
        return

    if data.startswith("duo_set_style:"):
        parts = data.split(":")
        if len(parts) < 3:
            return await answer_cb(cb_id, "Invalid style.", show_alert=True)
        _, duo_oid_str, style_key = parts[0], parts[1], parts[2]
        duo = await get_user_duo(uid)
        if not duo or str(duo.get("_id")) != duo_oid_str:
            return await answer_cb(cb_id, "This is not your duo!", show_alert=True)
        if style_key not in DUO_STYLES:
            return await answer_cb(cb_id, "Unknown style.", show_alert=True)
        await duos_db.update_one({"_id": duo["_id"]}, {"$set": {"style": style_key}})
        await answer_cb(cb_id, f"Style set to {DUO_STYLES[style_key]}!", show_alert=False)
        if msg:
            await edit_msg(msg.chat.id, msg.id, f"{pe('✅')} <b>Duo card style updated to <b>{html.escape(DUO_STYLES[style_key])}</b>!</b>")
        return

      # -------- RAIN JOIN FALLBACK --------
    if data.startswith("rain_join_"):
        event_id = data.replace("rain_join_", "", 1)
        event = await rain_db.find_one({"_id": event_id})
        if not event:
            return await answer_cb(cb_id, "This Rain event has ended!", show_alert=True)
        if uid in event.get("participants", []):
            return await answer_cb(cb_id, "you have already joined", show_alert=True)

        today = str(datetime.date.today())
        min_turnover = float(event.get("min_turnover", 0.0) or 0.0)
        if min_turnover > 0:
            u = await get_or_create_user(uid, callback_query.from_user)
            daily_wager = float(u.get("daily_coin_wagered", 0.0)) if u.get("last_wager_date") == today else 0.0
            if daily_wager < min_turnover:
                return await answer_cb(
                    cb_id,
                    f"Need {usd(min_turnover)} daily coin turnover! Current: {usd(daily_wager)}",
                    show_alert=True,
                )

        await answer_cb(cb_id, "Please open the Rain Web App via the Participate button!", show_alert=True)
        return

    # -------- BLACKJACK CALLBACKS --------
    if data.startswith("bj_start:"):
        parts = data.split(":")
        try:
            owner_uid = int(parts[1])
            bet_amt = round(float(parts[2]), 2)
        except Exception:
            return await answer_cb(cb_id, "Invalid bet.", show_alert=True)
        if uid != owner_uid:
            return await answer_cb(cb_id, "This game is not yours!", show_alert=True)

        user = await get_or_create_user(uid, callback_query.from_user)
        bal = float(user.get("coin_balance", 0.0))
        conf = await get_config()
        min_bet = float(conf.get("min_bet", 1.0))
        if bet_amt < min_bet:
            return await answer_cb(cb_id, f"Minimum bet is {usd(min_bet)}", show_alert=True)
        if bal < bet_amt:
            return await answer_cb(cb_id, f"Insufficient coins! Current: {usd(bal)}", show_alert=True)

        async with bj_lock:
            if uid in bj_sessions or uid in busy or uid in user_match:
                return await answer_cb(cb_id, "Finish your active game first!", show_alert=True)
            await users_db.update_one({"user_id": uid}, {"$inc": {"coin_balance": -bet_amt}})
            deck = [(r, s) for s in BJ_SUITS for r in BJ_RANKS]
            random.shuffle(deck)
            p_hand = [draw_bj_card(deck), draw_bj_card(deck)]
            d_hand = [draw_bj_card(deck), draw_bj_card(deck)]
            sess = {
                "bet": bet_amt,
                "deck": deck,
                "player_hand": p_hand,
                "dealer_hand": d_hand,
                "doubled": False
            }
            bj_sessions[uid] = sess

        await answer_cb(cb_id, show_alert=False)
        p_val, _ = bj_hand_value(p_hand)
        d_val, _ = bj_hand_value(d_hand)
        if p_val == 21 and d_val == 21:
            async with bj_lock:
                bj_sessions.pop(uid, None)
            if msg:
                await finish_bj_game(uid, msg.chat.id, msg.id, sess, "push", 1.0)
            return
        if p_val == 21:
            async with bj_lock:
                bj_sessions.pop(uid, None)
            if msg:
                await finish_bj_game(uid, msg.chat.id, msg.id, sess, "blackjack", 2.2)
            return
        if msg:
            await edit_msg(msg.chat.id, msg.id, build_bj_text(uid, sess, hide_dealer=True), markup=get_bj_kb(uid, sess), owner_id=uid)
        return

    if data.startswith("bj_hit:"):
        owner_uid = int(data.split(":")[1])
        if uid != owner_uid:
            return await answer_cb(cb_id, "This game is not yours!", show_alert=True)
        async with bj_lock:
            sess = bj_sessions.get(uid)
            if not sess:
                return await answer_cb(cb_id, "This Blackjack round has ended.", show_alert=True)
            sess["player_hand"].append(draw_bj_card(sess["deck"]))
            p_val, _ = bj_hand_value(sess["player_hand"])
            if p_val >= 21:
                bj_sessions.pop(uid, None)
        await answer_cb(cb_id, show_alert=False)
        if not msg:
            return
        if p_val > 21:
            await finish_bj_game(uid, msg.chat.id, msg.id, sess, "bust", 0.0)
        elif p_val == 21:
            await resolve_bj_dealer(uid, msg.chat.id, msg.id, sess)
        else:
            await edit_msg(msg.chat.id, msg.id, build_bj_text(uid, sess, hide_dealer=True), markup=get_bj_kb(uid, sess), owner_id=uid)
        return

    if data.startswith("bj_stand:"):
        owner_uid = int(data.split(":")[1])
        if uid != owner_uid:
            return await answer_cb(cb_id, "This game is not yours!", show_alert=True)
        async with bj_lock:
            sess = bj_sessions.pop(uid, None)
        if not sess:
            return await answer_cb(cb_id, "This Blackjack round has ended.", show_alert=True)
        await answer_cb(cb_id, show_alert=False)
        if msg:
            await resolve_bj_dealer(uid, msg.chat.id, msg.id, sess)
        return

    if data.startswith("bj_double:"):
        owner_uid = int(data.split(":")[1])
        if uid != owner_uid:
            return await answer_cb(cb_id, "This game is not yours!", show_alert=True)
        async with bj_lock:
            sess = bj_sessions.get(uid)
            if not sess or sess.get("doubled") or len(sess["player_hand"]) != 2:
                return await answer_cb(cb_id, "Double is not available now.", show_alert=True)
            extra_bet = float(sess["bet"])
            u_doc = await get_or_create_user(uid, callback_query.from_user)
            if float(u_doc.get("coin_balance", 0.0)) < extra_bet:
                return await answer_cb(cb_id, "Insufficient coins to Double!", show_alert=True)
            await users_db.update_one({"user_id": uid}, {"$inc": {"coin_balance": -extra_bet}})
            sess["bet"] = round(extra_bet * 2, 2)
            sess["doubled"] = True
            sess["player_hand"].append(draw_bj_card(sess["deck"]))
            p_val, _ = bj_hand_value(sess["player_hand"])
            bj_sessions.pop(uid, None)
        await answer_cb(cb_id, show_alert=False)
        if not msg:
            return
        if p_val > 21:
            await finish_bj_game(uid, msg.chat.id, msg.id, sess, "bust", 0.0)
        else:
            await resolve_bj_dealer(uid, msg.chat.id, msg.id, sess)
        return

    if data.startswith("bj_cashout:"):
        owner_uid = int(data.split(":")[1])
        if uid != owner_uid:
            return await answer_cb(cb_id, "This game is not yours!", show_alert=True)
        async with bj_lock:
            sess = bj_sessions.get(uid)
            if not sess:
                return await answer_cb(cb_id, "This Blackjack round has ended.", show_alert=True)
            cashout_val = calc_bj_cashout(sess)
            if cashout_val <= 0:
                return await answer_cb(cb_id, "Cashout not available yet.", show_alert=True)
            bj_sessions.pop(uid, None)
        await answer_cb(cb_id, f"Cashed out {usd(cashout_val)} coins!", show_alert=False)
        if msg:
            await finish_bj_game(uid, msg.chat.id, msg.id, sess, "cashout", 0.0, fixed_payout=cashout_val)
        return

    # -------- SMUG-STYLE PVP SETUP CALLBACKS --------
    if data.startswith("pvp_smode:"):
        _, sid, m_kind = data.split(":")
        st = PVP_PENDING_SETUPS.get(sid)
        if not st or st["uid"] != uid:
            return await answer_cb(cb_id, "This game is not yours!", show_alert=True)
        st["crazy"] = (m_kind == "crazy")
        await answer_cb(cb_id, show_alert=False)
        pts_kb = kb(
            [("First to 1", f"pvp_spts:{sid}:1", "primary", "1️⃣"),
             ("First to 2", f"pvp_spts:{sid}:2", "primary", "2️⃣"),
             ("First to 3", f"pvp_spts:{sid}:3", "success", "🏆")],
            [("Cancel", "del", "danger", "❌")]
        )
        if msg:
            await edit_msg(
                msg.chat.id, msg.id,
                f"{game_pe(st['game'])} <b>Select Points to Win</b>\n\n"
                f"{pe('💰')} <b>Stake:</b> <code>{usd(st['stake'])}</code> | "
                f"{pe('⚙️')} <b>Mode:</b> {'Crazy' if st['crazy'] else 'Normal'}",
                markup=pts_kb, owner_id=uid
            )
        return

    if data.startswith("pvp_spts:"):
        _, sid, pts_s = data.split(":")
        st = PVP_PENDING_SETUPS.get(sid)
        if not st or st["uid"] != uid:
            return await answer_cb(cb_id, "This game is not yours!", show_alert=True)
        st["points"] = int(pts_s)
        await answer_cb(cb_id, show_alert=False)
        rolls_kb = kb(
            [("1 Roll", f"pvp_srolls:{sid}:1", "primary", "🎲"),
             ("2 Rolls", f"pvp_srolls:{sid}:2", "primary", "🎲"),
             ("3 Rolls", f"pvp_srolls:{sid}:3", "success", "🎲")],
            [("Cancel", "del", "danger", "❌")]
        )
        if msg:
            await edit_msg(
                msg.chat.id, msg.id,
                f"{game_pe(st['game'])} <b>Select Rolls per Round</b>\n\n"
                f"{pe('💰')} <b>Stake:</b> <code>{usd(st['stake'])}</code> | "
                f"{pe('🏆')} <b>Target:</b> First to <b>{st['points']}</b>",
                markup=rolls_kb, owner_id=uid
            )
        return

    if data.startswith("pvp_srolls:"):
        _, sid, rolls_s = data.split(":")
        st = PVP_PENDING_SETUPS.pop(sid, None)
        if not st or st["uid"] != uid:
            return await answer_cb(cb_id, "This game is not yours!", show_alert=True)
        rolls = int(rolls_s)
        mode = _mode_from_rolls_and_crazy(rolls, bool(st.get("crazy")))
        await answer_cb(cb_id, show_alert=False)
        if msg:
            await _send_opp_selector(
                msg.chat.id, uid, st["game"], st["stake"], mode, st["points"], rolls,
                edit_message_id=msg.id
            )
        return



    # -------- CASINO MODE / TARGET / MATCH CALLBACKS --------
    if data.startswith("mode:"):
        parts = data.split(":")
        game, stake, mode = parts[1], float(parts[2]), parts[3]
        if msg:
            owner = msg_owner.get((msg.chat.id, msg.id))
            if owner and owner != uid:
                return await answer_cb(cb_id, "This game is not yours!", show_alert=True)
            await answer_cb(cb_id, show_alert=False)
            await edit_msg(msg.chat.id, msg.id, target_screen_text(game), markup=target_screen_kb(game, stake, mode), owner_id=uid)
        return

    if data.startswith("back_mode:"):
        parts = data.split(":")
        game, stake = parts[1], float(parts[2])
        if msg:
            owner = msg_owner.get((msg.chat.id, msg.id))
            if owner and owner != uid:
                return await answer_cb(cb_id, "This game is not yours!", show_alert=True)
            await answer_cb(cb_id, show_alert=False)
            await edit_msg(msg.chat.id, msg.id, mode_screen_text(game), markup=mode_screen_kb(game, stake), owner_id=uid)
        return

    if data.startswith("tgt:"):
        parts = data.split(":")
        game, stake, mode, target = parts[1], float(parts[2]), parts[3], int(parts[4])
        if msg:
            owner = msg_owner.get((msg.chat.id, msg.id))
            if owner and owner != uid:
                return await answer_cb(cb_id, "This game is not yours!", show_alert=True)
            await answer_cb(cb_id, show_alert=False)
            emo = get_game_emo(game)
            opp_kb = kb(
                [("Play with bot", f"opp:{game}:{stake}:{mode}:{target}:bot", "primary", "🤖"),
                 ("Play with player", f"opp:{game}:{stake}:{mode}:{target}:pvp", "success", "👤")],
                [("Back", f"tgt_back:{game}:{stake}:{mode}", "danger", "❌")]
            )
            await edit_msg(msg.chat.id, msg.id, f"{game_pe(game)} <b>Choose your opponent</b>\n\n<b>Stake: {usd(stake)}</b> {pe('🪙')}\n<b>Mode: {get_mode_label(mode)}</b> {emo}\n<b>First to: {target}</b>", markup=opp_kb, owner_id=uid)
        return

    if data.startswith("tgt_back:"):
        parts = data.split(":")
        game, stake, mode = parts[1], float(parts[2]), parts[3]
        if msg:
            owner = msg_owner.get((msg.chat.id, msg.id))
            if owner and owner != uid:
                return await answer_cb(cb_id, "This game is not yours!", show_alert=True)
            await answer_cb(cb_id, show_alert=False)
            await edit_msg(msg.chat.id, msg.id, target_screen_text(game), markup=target_screen_kb(game, stake, mode), owner_id=uid)
        return

    if data.startswith("opp:"):
        parts = data.split(":")
        game, stake, mode, target, who = parts[1], float(parts[2]), parts[3], int(parts[4]), parts[5]
        if msg:
            owner = msg_owner.get((msg.chat.id, msg.id))
            if owner and owner != uid:
                return await answer_cb(cb_id, "This game is not yours!", show_alert=True)
            if uid in busy or uid in user_match or uid in bj_sessions:
                return await answer_cb(cb_id, "Finish your active game first!", show_alert=True)
            try:
                gid = await db_open_game(uid, game, mode, stake, opponent=0 if who == "bot" else -1)
            except Exception as e:
                return await answer_cb(cb_id, str(e), show_alert=True)
            await answer_cb(cb_id, show_alert=False)
            busy.add(uid)
            if who == "bot":
                m = Match(game, mode, target, stake, (uid, 0))
                sess = {
                    "gid": gid, "type": "bot", "chat_id": msg.chat.id, "game": game,
                    "stake": stake, "mode": mode, "target": target, "match": m,
                    "ua": uid, "ub": 0, "u_rolls": [], "b_rolls": [],
                    "turn_uid": uid, "round_num": 1, "status": "playing",
                    "rolling": False, "last_action": time.time(), "created_at": time.time(),
                    "lock": asyncio.Lock(), "prompt_msg_id": 0
                }
                matches[gid] = sess
                user_match[uid] = gid
                sent = await edit_msg(
                    msg.chat.id, msg.id,
                    f"<b>{mention(uid)}, your turn!</b> {game_pe(game)}\n<i>Send {m.rolls_needed}x {get_game_emo(game)} yourself (auto-roll in 2 min):</i>",
                    markup=turn_kb(sess, show_bot_first=True, is_round_start=True), owner_id=uid
                )
                if sent and "message_id" in sent:
                    sess["prompt_msg_id"] = sent["message_id"]
            else:
                m = Match(game, mode, target, stake, (uid, 0))
                sess = {
                    "gid": gid, "type": "pvp", "chat_id": msg.chat.id, "game": game,
                    "stake": stake, "mode": mode, "target": target, "match": m,
                    "ua": uid, "ub": 0, "u_rolls": [], "b_rolls": [],
                    "turn_uid": uid, "round_num": 1, "status": "waiting",
                    "rolling": False, "last_action": time.time(), "created_at": time.time(),
                    "lock": asyncio.Lock(), "prompt_msg_id": 0
                }
                matches[gid] = sess
                user_match[uid] = gid
                g_name = PVP_GAMES_META.get(game, {}).get("name", game.title())
                win_amt = round(stake * 1.92, 2)
                pvp_kb = kb(
                    [("Accept Match", f"pvp_join:{gid}", "success", "✅"),
                     ("Cancel", f"pvp_cancel:{gid}", "danger", "❌")]
                )
                pvp_txt = (
                    f"<blockquote>"
                    f"{pe('🎯')} <b>New PvP Match!</b>\n"
                    f"{game_pe(game)} <b>Game:</b> {g_name}\n"
                    f"{pe('👤')} <b>Creator:</b> {mention(uid)}\n"
                    f"{pe('💰')} <b>Bet:</b> <code>{usd(stake)}</code> | {pe('🏆')} <b>Win:</b> <code>{usd(win_amt)}</code>\n"
                    f"{pe('⚙️')} <b>Mode:</b> {get_mode_label(mode)}\n"
                    f"{pe('🎲')} <b>Format:</b> <b>{m.rolls_needed}</b> roll(s) | First to <b>{target}</b>"
                    f"</blockquote>\n"
                    f"Tap <b>Accept Match</b> below to play!"
                )
                sent = await edit_msg(msg.chat.id, msg.id, pvp_txt, markup=pvp_kb, owner_id=uid)
                if sent and "message_id" in sent:
                    sess["prompt_msg_id"] = sent["message_id"]
        return


    if data.startswith("pvp_cancel:"):
        gid = data.split(":")[1]
        sess = matches.get(gid)
        if not sess:
            return await answer_cb(cb_id, "Match not found.", show_alert=True)
        if uid != sess["ua"]:
            return await answer_cb(cb_id, "Only the creator can cancel!", show_alert=True)
        if sess.get("status") != "waiting":
            return await answer_cb(cb_id, "Match already started!", show_alert=True)
        matches.pop(gid, None)
        user_match.pop(uid, None)
        busy.discard(uid)
        await db_void_game(gid)
        await answer_cb(cb_id, "Match cancelled and stake refunded!", show_alert=False)
        if msg:
            await edit_msg(msg.chat.id, msg.id, f"{pe('❌')} <b>PvP match cancelled — stake refunded.</b>")
        return

    if data.startswith("pvp_join:"):
        gid = data.split(":")[1]
        sess = matches.get(gid)
        if not sess or sess.get("status") != "waiting":
            return await answer_cb(cb_id, "Match unavailable.", show_alert=True)
        if uid == sess["ua"]:
            return await answer_cb(cb_id, "You cannot join your own match!", show_alert=True)
        if uid in busy or uid in user_match or uid in bj_sessions:
            return await answer_cb(cb_id, "Finish your active game first!", show_alert=True)
        try:
            gid_b = await db_open_game(uid, sess["game"], sess["mode"], sess["stake"], opponent=sess["ua"])
        except Exception as e:
            return await answer_cb(cb_id, str(e), show_alert=True)
        await answer_cb(cb_id, "Joined match!", show_alert=False)
        busy.add(uid)
        sess["ub"] = uid
        sess["gid_b"] = gid_b
        m = Match(sess["game"], sess["mode"], sess["target"], sess["stake"], (sess["ua"], uid))
        sess["match"] = m
        #m.rolls_needed = _rolls_from_mode(sess["mode"])

        sess["status"] = "playing"
        sess["turn_uid"] = sess["ua"]
        sess["last_action"] = time.time()
        user_match[uid] = gid
        if msg:
            sent = await edit_msg(
                msg.chat.id, msg.id,
                f"{pe('⚔️')} <b>{mention(sess['ua'])} vs {mention(uid)}!</b>\n\n<b>{mention(sess['ua'])}, your turn!</b> {game_pe(sess['game'])}\n<i>Send {m.rolls_needed}x {get_game_emo(sess['game'])} yourself (auto-roll in 2 min):</i>",
                markup=turn_kb(sess, is_round_start=True), owner_id=sess["ua"]
            )
            if sent and "message_id" in sent:
                sess["prompt_msg_id"] = sent["message_id"]
        return


    if data.startswith("roll:"):
        parts = data.split(":")
        gid, order = parts[1], parts[2]
        sess = matches.get(gid)
        if not sess or sess.get("status") != "playing":
            return await answer_cb(cb_id, "Game ended or expired.", show_alert=True)
        if uid != sess.get("turn_uid"):
            return await answer_cb(cb_id, "It's not your turn!", show_alert=True)
        if sess.get("rolling"):
            return await answer_cb(cb_id, "Rolling in progress, please wait...", show_alert=False)
        await answer_cb(cb_id, show_alert=False)
        reply_id = msg.id if msg else None
        asyncio.create_task(handle_roll_button(sess, uid, order, reply_to_id=reply_id))
        return

    if data.startswith("cashout:"):
        gid = data.split(":")[1]
        sess = matches.get(gid)
        if not sess or sess.get("status") != "playing":
            return await answer_cb(cb_id, "Game ended.", show_alert=True)
        if uid != sess["ua"]:
            return await answer_cb(cb_id, "Only the player can cash out!", show_alert=True)
        async with sess["lock"]:
            if sess.get("status") != "playing" or sess.get("rolling"):
                return await answer_cb(cb_id, "Cannot cash out right now.", show_alert=True)
            m = sess["match"]
            cashout_amt = calc_cashout(sess["stake"], m.score[0], m.score[1], sess["target"])
            if cashout_amt <= 0:
                return await answer_cb(cb_id, "Cashout not available!", show_alert=True)
            await answer_cb(cb_id, f"Cashed out {usd(cashout_amt)} coins!", show_alert=False)
            await finish_match(sess, cashout_amt, 0.0, cashed_out=True, reply_to_id=msg.id if msg else None)
        return

    # -------- BONUS CALLBACK --------
    if data == "claim_bonus":
        u_doc = await get_or_create_user(uid, callback_query.from_user)
        now = time.time()
        last_claim = float(u_doc.get("last_bonus_claim", 0.0) or 0.0)
        rem = (last_claim + BONUS_COOLDOWN_SECONDS) - now
        if rem > 0:
            hrs, r = divmod(int(rem), 3600)
            mins, secs = divmod(r, 60)
            return await answer_cb(cb_id, f"Bonus already claimed! Next claim in {hrs}h {mins}m {secs}s.", show_alert=True)
        ref_cnt = len(u_doc.get("affiliates", []))
        bonus_amt = calc_bonus_coins(ref_cnt)
        if await is_bot_banned(uid):
            await users_db.update_one({"user_id": uid}, {"$set": {"last_bonus_claim": now}})
            return await answer_cb(cb_id, "Timer reset, but no reward for bot-banned accounts.", show_alert=True)
        await users_db.update_one({"user_id": uid}, {"$inc": {"coin_balance": bonus_amt}, "$set": {"last_bonus_claim": now}})
        await answer_cb(cb_id, f"Claimed +{bonus_amt:,} Coins!", show_alert=False)
        if msg:
            await edit_msg(msg.chat.id, msg.id, f"{pe('🎁')} <b>Bonus Claimed!</b>\n\n<b>You received +{bonus_amt:,} Coins ({BASE_BONUS_COINS:,} base + {ref_cnt} referrals × {EXTRA_REF_COINS}).</b>\n<b>Next claim available in 4 hours.</b>", owner_id=uid)
        return

    # -------- GIVEAWAY WIZARD & REVIEW CALLBACKS --------
    if data == "gw_start_new":
        if not await is_admin(uid):
            return await answer_cb(cb_id, "Admins only!", show_alert=True)
        wiz = giveaway_wizard.get(uid) or {"data": {"target_chat_id": TRACK_GROUP_ID, "force_group": True, "captcha": True}}
        wiz["step"] = "wait_host"
        wiz["dm_chat_id"] = msg.chat.id if msg else uid
        giveaway_wizard[uid] = wiz
        await answer_cb(cb_id, show_alert=False)
        await update_giveaway_wizard_msg(uid, f"{pe('👤')} <b>Enter Hosted By name (e.g., @Redcube or Admin Name):</b>")
        return

    if data == "gw_skip_banner":
        wiz = giveaway_wizard.get(uid)
        if not wiz:
            return await answer_cb(cb_id, show_alert=True)
        wiz["data"]["banner_photo_id"] = None
        wiz["step"] = "wait_channel"
        await answer_cb(cb_id, show_alert=False)
        skip_kb = kb([("Skip Channel", "gw_skip_channel", "primary", "➡️")])
        await update_giveaway_wizard_msg(uid, f"{pe('📢')} <b>Send Force Join Channel (@username or link) or click Skip Channel:</b>", markup=skip_kb)
        return

    if data == "gw_skip_channel":
        wiz = giveaway_wizard.get(uid)
        if not wiz:
            return await answer_cb(cb_id, show_alert=True)
        wiz["data"]["force_channel"] = None
        wiz["step"] = "conditions"
        await answer_cb(cb_id, show_alert=False)
        cond_txt, cond_kb = build_giveaway_wizard_conditions_ui(uid, wiz["data"])
        await update_giveaway_wizard_msg(uid, cond_txt, markup=cond_kb)
        return

    if data in ("gw_toggle_name", "gw_toggle_bio", "gw_toggle_prem", "gw_toggle_cap", "gw_ask_minmsg", "gw_to_notes"):
        wiz = giveaway_wizard.get(uid)
        if not wiz:
            return await answer_cb(cb_id, show_alert=True)
        d = wiz["data"]
        if data == "gw_toggle_name":
            d["cond_name"] = not bool(d.get("cond_name", False))
        elif data == "gw_toggle_bio":
            d["cond_bio"] = not bool(d.get("cond_bio", False))
        elif data == "gw_toggle_prem":
            d["cond_premium"] = not bool(d.get("cond_premium", False))
        elif data == "gw_toggle_cap":
            d["captcha"] = not bool(d.get("captcha", True))
        elif data == "gw_ask_minmsg":
            wiz["step"] = "wait_minmsg"
            await answer_cb(cb_id, show_alert=False)
            await update_giveaway_wizard_msg(uid, f"{pe('💬')} <b>Enter minimum messages required in group (0 to disable):</b>")
            return
        elif data == "gw_to_notes":
            wiz["step"] = "wait_notes"
            await answer_cb(cb_id, show_alert=False)
            await update_giveaway_wizard_msg(uid, f"{pe('🎁')} <b>Enter Bonus Entry notes (or send 'skip'):</b>")
            return
        await answer_cb(cb_id, show_alert=False)
        cond_txt, cond_kb = build_giveaway_wizard_conditions_ui(uid, d)
        await update_giveaway_wizard_msg(uid, cond_txt, markup=cond_kb)
        return

    if data == "gw_manage":
        if not await is_admin(uid):
            return await answer_cb(cb_id, "Admins only!", show_alert=True)
        active_list = await giveaways_db.find({"status": "active"}).to_list(10)
        await answer_cb(cb_id, show_alert=False)
        if not active_list:
            if msg:
                await edit_msg(msg.chat.id, msg.id, f"{pe('ℹ️')} <b>No active giveaways right now.</b>")
            return
        rows = []
        for g in active_list:
            gid_s = str(g["_id"])
            rows.append([btn(f"End Now: {g.get('title', gid_s)}", data=f"gw_end_now:{gid_s}", style="danger", icon="🏁")])
        if msg:
            await edit_msg(msg.chat.id, msg.id, f"{pe('⚙️')} <b>Active Giveaways:</b>", markup={"inline_keyboard": rows})
        return

    if data.startswith("gw_end_now:"):
        if not await is_admin(uid):
            return await answer_cb(cb_id, "Admins only!", show_alert=True)
        gw_id = data.split(":", 1)[1]
        await answer_cb(cb_id, "Ending giveaway...", show_alert=False)
        await finalize_giveaway(gw_id, cancelled=False)
        return

    if data.startswith("gw_rev_"):
        if not await is_admin(uid):
            return await answer_cb(cb_id, "Admins only!", show_alert=True)
        parts = data.split(":")
        action = parts[0]
        gw_id = parts[1] if len(parts) > 1 else ""
        rev = pending_giveaway_reviews.get(gw_id)
        if not rev:
            return await answer_cb(cb_id, "Review session expired or already completed.", show_alert=True)

        if action == "gw_rev_confirm":
            await answer_cb(cb_id, "Winners confirmed & published!", show_alert=False)
            await _publish_final_giveaway_result(gw_id, cancelled=False)
            return

        if action == "gw_rev_cancel":
            await answer_cb(cb_id, "Giveaway cancelled!", show_alert=False)
            await _publish_final_giveaway_result(gw_id, cancelled=True)
            return

        if action in ("gw_rev_reroll", "gw_rev_all"):
            desired = max(1, int(rev["gw"].get("winners_count", 1) or 1))
            new_w = await _pick_weighted_winners(rev["gw"], rev["participants"], desired)
            rev["winners"] = new_w
            await answer_cb(cb_id, "Rerolled winners!", show_alert=False)
            await _send_or_update_admin_review(gw_id, admin_chat_id=msg.chat.id if msg else uid, edit_msg_id=msg.id if msg else None)
            return

        if action == "gw_rev_pick" and len(parts) > 2:
            idx = int(parts[2])
            curr_w = list(rev["winners"])
            if 0 <= idx < len(curr_w):
                replacement = await _pick_weighted_winners(rev["gw"], rev["participants"], 1, exclude_uids=set(curr_w))
                if replacement:
                    curr_w[idx] = replacement[0]
                    rev["winners"] = curr_w
                    await answer_cb(cb_id, f"Rerolled Winner #{idx+1}!", show_alert=False)
                else:
                    await answer_cb(cb_id, "No other eligible participants to reroll!", show_alert=True)
            await _send_or_update_admin_review(gw_id, admin_chat_id=msg.chat.id if msg else uid, edit_msg_id=msg.id if msg else None)
            return

    if data.startswith("gw_enter:"):
        parts = data.split(":")
        gw_id = parts[1] if len(parts) > 1 else ""
        aff_name = parts[2] if len(parts) > 2 and parts[2] else None
        ok, msg_txt = await record_giveaway_entry(client, uid, callback_query.from_user, gw_id, aff_name=aff_name)
        if msg_txt:
            await answer_cb(cb_id, msg_txt, show_alert=True)
        else:
            await answer_cb(cb_id, show_alert=False)
        return

    # -------- MAIN MENU & LEADERBOARD CALLBACKS --------
    lang = await get_lang(uid)
    tr = TR.get(lang, TR["en"])

    if data == "menu_main":
        await answer_cb(cb_id, show_alert=False)
        if msg:
            await edit_msg(msg.chat.id, msg.id, tr["welcome"].format(tag=REQUIRED_USERNAME_TAG, link="Use /affiliate"), markup=get_main_menu(lang), disable_web_page_preview=True, owner_id=uid)
        return

    if data == "menu_lang":
        await answer_cb(cb_id, show_alert=False)
        btns = kb(
            [("English", "lang_en", "primary", "🇬🇧"), ("Русский", "lang_ru", "danger", "🇷🇺")],
            [("Hindi", "lang_hi", "success", "🇮🇳")],
            [(tr["btn_back"], "menu_main", "danger", "🔙")]
        )
        if msg:
            await edit_msg(msg.chat.id, msg.id, "<b>Select language:</b>", markup=btns, owner_id=uid)
        return

    if data.startswith("lang_"):
        new_lang = data.split("_", 1)[1]
        if new_lang in TR:
            user_langs[uid] = new_lang
            await users_db.update_one({"user_id": uid}, {"$set": {"lang": new_lang}}, upsert=True)
            await answer_cb(cb_id, TR[new_lang]["lang_set"], show_alert=False)
            if msg:
                await edit_msg(msg.chat.id, msg.id, TR[new_lang]["lang_set"], markup=get_main_menu(new_lang), owner_id=uid)
        return

    if data == "menu_verify":
        user_data = await get_or_create_user(uid, callback_query.from_user)
        try:
            chat_info = await asyncio.wait_for(app.get_chat(uid), timeout=5)
        except Exception:
            chat_info = None
        full_name = f"{callback_query.from_user.first_name or ''} {callback_query.from_user.last_name or ''}".lower()
        name_ok = REQUIRED_USERNAME_TAG.lower() in full_name
        bio_link = (user_data.get("bio_link") or "").strip()
        bio_ok = bool(bio_link and chat_info and bio_link in (chat_info.bio or ""))
        if name_ok and bio_ok:
            await mark_user_permanently_verified(uid)
            await answer_cb(cb_id, "Verified!", show_alert=False)
            if msg:
                await edit_msg(msg.chat.id, msg.id, tr["verify_ok"], markup=kb([(tr["btn_back"], "menu_main", "danger", "🔙")]), owner_id=uid)
        else:
            await answer_cb(cb_id, "Verification failed! Check name & bio.", show_alert=True)
        return

    if data == "menu_affiliate":
        conf = await get_config()
        if not conf.get("affiliate_enabled", True):
            return await answer_cb(cb_id, "Affiliate system is disabled!", show_alert=True)
        user_data = await get_or_create_user(uid, callback_query.from_user)
        invite_link = user_data.get("affiliate_link")
        if not invite_link:
            try:
                invite = await asyncio.wait_for(app.create_chat_invite_link(TRACK_GROUP_ID, name=f"Affiliate_{uid}", creates_join_request=True), timeout=5)
                invite_link = invite.invite_link
                await users_db.update_one({"user_id": uid}, {"$set": {"affiliate_link": invite_link}})
            except Exception:
                return await answer_cb(cb_id, "Could not generate link.", show_alert=True)
        await answer_cb(cb_id, show_alert=False)
        markup = kb([("Affiliate Status", "menu_aff_stats", "primary", "📊")], [(tr["btn_back"], "menu_main", "danger", "🔙")])
        if msg:
            await edit_msg(msg.chat.id, msg.id, tr["affiliate_link"].format(link=invite_link), markup=markup, disable_web_page_preview=True, owner_id=uid)
        return

    if data == "menu_aff_stats":
        u_data = await get_or_create_user(uid, callback_query.from_user)
        conf = await get_config()
        real_cnt = len(u_data.get("affiliates", []))
        left_cnt = len(u_data.get("left_affiliates", []))
        fake_cnt = len(u_data.get("fake_affiliates", []))
        await answer_cb(cb_id, show_alert=False)
        txt = tr["affiliate_stats"].format(real=real_cnt, left=left_cnt, fake=fake_cnt, reward=conf.get("affiliate_reward", 3.0), req=conf.get("affiliate_req", 100))
        if msg:
            await edit_msg(msg.chat.id, msg.id, txt, markup=kb([(tr["btn_back"], "menu_affiliate", "danger", "🔙")]), owner_id=uid)
        return

    if data == "menu_leaderboard":
        await answer_cb(cb_id, show_alert=False)
        txt = await generate_scoped_leaderboard(scope="all", metric="message")
        is_priv = bool(msg and msg.chat.type == enums.ChatType.PRIVATE)
        if msg:
            await edit_msg(msg.chat.id, msg.id, txt, markup=build_leaderboard_kb(tr, "all", "message", is_priv), disable_web_page_preview=True, owner_id=uid)
        return

    if data.startswith("ldb_view:"):
        parts = data.split(":")
        sc = parts[1] if len(parts) > 1 else "all"
        mt = parts[2] if len(parts) > 2 else "message"
        await answer_cb(cb_id, show_alert=False)
        txt = await generate_scoped_leaderboard(scope=sc, metric=mt)
        is_priv = bool(msg and msg.chat.type == enums.ChatType.PRIVATE)
        if msg:
            await edit_msg(msg.chat.id, msg.id, txt, markup=build_leaderboard_kb(tr, sc, mt, is_priv), disable_web_page_preview=True, owner_id=uid)
        return

    if data == "menu_draw":
        conf = await get_config()
        if not conf.get("draw_enabled", True):
            return await answer_cb(cb_id, "Draw disabled right now.", show_alert=True)
        draw_data = await config_db.find_one({"_id": "latest_draw"})
        await answer_cb(cb_id, show_alert=False)
        if not draw_data or not draw_data.get("winners"):
            txt = f"<b>{tr['draw_none']}</b>"
        else:
            w_txt = ""
            for i, wid in enumerate(draw_data["winners"], 1):
                u_d = await users_db.find_one({"user_id": wid})
                nm = await fetch_real_name(wid, u_d.get("name") if u_d else None)
                w_txt += f"<b>{i}. {html.escape(nm)}</b>\n"
            txt = tr["draw_res"].format(time=draw_data["time"], total=draw_data["total"], amt=draw_data.get("amount", 2.0), winners=w_txt)
        if msg:
            await edit_msg(msg.chat.id, msg.id, txt, markup=kb([(tr["btn_back"], "menu_main", "danger", "🔙")]), disable_web_page_preview=True, owner_id=uid)
        return

    if data == "menu_support":
        if uid in active_tickets or uid in pending_tickets:
            return await answer_cb(cb_id, "You already have an open ticket!", show_alert=True)
        user_states[uid] = {"state": "wait_for_support"}
        await answer_cb(cb_id, show_alert=False)
        if msg:
            await edit_msg(msg.chat.id, msg.id, tr["sup_ask"], owner_id=uid)
        return

    # -------- TICKETS & WITHDRAWALS CALLBACKS --------
    if data.startswith("tkt_acc_"):
        if not await is_admin(uid):
            return await answer_cb(cb_id, "Admins only!", show_alert=True)
        t_uid = int(data.replace("tkt_acc_", "", 1))
        t_info = pending_tickets.pop(t_uid, None)
        if not t_info:
            return await answer_cb(cb_id, "Ticket already handled.", show_alert=True)
        active_tickets[uid] = t_uid
        active_tickets[t_uid] = uid
        for a_chat, a_mid in admin_ticket_msgs.pop(t_uid, []):
            try:
                await edit_msg(a_chat, a_mid, f"{pe('✅')} <b>Ticket {t_info['tkt']} accepted by {format_admin_tag(uid, callback_query.from_user)}.</b>")
            except Exception:
                pass
        await answer_cb(cb_id, "Ticket accepted!", show_alert=False)
        t_lang = await get_lang(t_uid)
        await send_msg(t_uid, TR[t_lang]["tkt_joined"])
        await send_msg(uid, f"{pe('✅')} <b>Connected to ticket {t_info['tkt']}. Use /close to end chat.</b>")
        return

    if data.startswith("tkt_rej_"):
        if not await is_admin(uid):
            return await answer_cb(cb_id, "Admins only!", show_alert=True)
        t_uid = int(data.replace("tkt_rej_", "", 1))
        t_info = pending_tickets.pop(t_uid, None)
        if not t_info:
            return await answer_cb(cb_id, "Ticket already handled.", show_alert=True)
        for a_chat, a_mid in admin_ticket_msgs.pop(t_uid, []):
            try:
                await edit_msg(a_chat, a_mid, f"{pe('❌')} <b>Ticket {t_info['tkt']} rejected by {format_admin_tag(uid, callback_query.from_user)}.</b>")
            except Exception:
                pass
        await answer_cb(cb_id, "Ticket rejected.", show_alert=False)
        t_lang = await get_lang(t_uid)
        await send_msg(t_uid, TR[t_lang]["tkt_rejected"].format(tkt=t_info["tkt"]))
        return

    if data == "wd_method_redcube":
        st = user_states.get(uid)
        if not st:
            return await answer_cb(cb_id, "Session expired. Use /withdraw again.", show_alert=True)
        st["method"] = "Redcube Wallet"
        st["state"] = "wait_for_address"
        await answer_cb(cb_id, show_alert=False)
        if msg:
            await edit_msg(msg.chat.id, msg.id, f"{pe('✏️')} <b>Please send your Redcube Wallet details/address:</b>", owner_id=uid)
        return

    if data.startswith("wd_app_"):
        if not await is_admin(uid):
            return await answer_cb(cb_id, "Admins only!", show_alert=True)
        t_uid = int(data.replace("wd_app_", "", 1))
        wd_info = pending_withdrawals.get(t_uid)
        if not wd_info:
            return await answer_cb(cb_id, "Withdrawal not found or already handled.", show_alert=True)
        user_states[uid] = {"state": "wait_wd_tx_link", "target_uid": t_uid}
        await answer_cb(cb_id, show_alert=False)
        await send_msg(uid, f"{pe('🔗')} <b>Send the transaction link for user <code>{t_uid}</code> (${usd(wd_info.get('amount', 0.0))}):</b>", owner_id=uid)
        return

    if data.startswith("wd_rej_"):
        if not await is_admin(uid):
            return await answer_cb(cb_id, "Admins only!", show_alert=True)
        t_uid = int(data.replace("wd_rej_", "", 1))
        wd_info = pending_withdrawals.get(t_uid)
        if not wd_info:
            return await answer_cb(cb_id, "Withdrawal not found or already handled.", show_alert=True)
        user_states[uid] = {"state": "wait_wd_reject_reason", "target_uid": t_uid, "amount": wd_info.get("amount", 0.0)}
        await answer_cb(cb_id, show_alert=False)
        await send_msg(uid, f"{pe('✏️')} <b>Enter rejection reason for user <code>{t_uid}</code>:</b>", owner_id=uid)
        return

    if data.startswith("wd_ref_yes_") or data.startswith("wd_ref_no_"):
        if not await is_admin(uid):
            return await answer_cb(cb_id, "Admins only!", show_alert=True)
        do_refund = data.startswith("wd_ref_yes_")
        t_uid = int(data.split("_")[-1])
        st = user_states.pop(uid, None) or {}
        reason = st.get("reason", "Rejected by admin")
        wd_info = pending_withdrawals.pop(t_uid, None)
        amt = wd_info.get("amount", st.get("amount", 0.0)) if wd_info else st.get("amount", 0.0)
        if do_refund and amt > 0:
            await users_db.update_one({"user_id": t_uid}, {"$inc": {"balance": amt, "total_withdrawn": -amt}})
        t_lang = await get_lang(t_uid)
        tpl = TR[t_lang]["wd_rej_refund"] if do_refund else TR[t_lang]["wd_rej_norefund"]
        await send_msg(t_uid, tpl.format(amount=usd(amt), reason=html.escape(reason)))
        admin_tag = format_admin_tag(uid, callback_query.from_user)
        ref_txt = "Refunded" if do_refund else "Not Refunded"
        done_adm_txt = (
            f"{pe('❌')} <b>Withdrawal Rejected ({ref_txt})</b>\n\n"
            f"{pe('👤')} <b>User:</b> <code>{t_uid}</code>\n"
            f"{pe('💰')} <b>Amount:</b> <b>${usd(amt)}</b>\n"
            f"{pe('📝')} <b>Reason:</b> {html.escape(reason)}\n"
            f"{pe('🛡')} <b>By:</b> {admin_tag}"
        )
        await _update_all_admin_wd_panels(wd_info, done_adm_txt)
        await answer_cb(cb_id, "Withdrawal rejected!", show_alert=False)
        if msg:
            await edit_msg(msg.chat.id, msg.id, f"{pe('❌')} <b>Withdrawal rejected ({ref_txt}).</b>")
        return

    # -------- BROADCAST CALLBACKS --------
    if data in ("bc_users", "bc_groups", "bc_both"):
        if not await is_admin(uid):
            return await answer_cb(cb_id, "Admins only!", show_alert=True)
        st = user_states.pop(uid, None)
        if not st or "msg_id" not in st:
            return await answer_cb(cb_id, "Broadcast session expired.", show_alert=True)
        src_msg_id = st["msg_id"]
        src_chat_id = msg.chat.id if msg else uid
        await answer_cb(cb_id, "Broadcasting...", show_alert=False)
        targets = []
        if data in ("bc_users", "bc_both"):
            u_docs = await users_db.find({}, {"user_id": 1}).to_list(length=None)
            targets.extend([d["user_id"] for d in u_docs if d.get("user_id")])
        if data in ("bc_groups", "bc_both"):
            g_docs = await auth_groups_db.find({"authorized": True}, {"chat_id": 1}).to_list(length=None)
            targets.extend([d["chat_id"] for d in g_docs if d.get("chat_id")])
            if TRACK_GROUP_ID:
                targets.append(TRACK_GROUP_ID)
        targets = list(set(targets))
        sent_ok = 0
        for tid in targets:
            try:
                await asyncio.wait_for(client.copy_message(tid, src_chat_id, src_msg_id), timeout=4)
                sent_ok += 1
                await asyncio.sleep(0.05)
            except Exception:
                pass
        await send_msg(uid, f"{pe('✅')} <b>Broadcast finished! Delivered to {sent_ok}/{len(targets)} chats.</b>")
        return


# ================= WEB SERVER & MINI WEB APPS =================
async def _verify_app_page(request: web.Request) -> web.Response:
    html_page = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Account Verification</title>
  <script src="https://telegram.org/js/telegram-web-app.js"></script>
  <style>
    body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #0f172a; color: #f8fafc; display: flex; align-items: center; justify-content: center; height: 100vh; margin: 0; text-align: center; }
    .card { background: #1e293b; padding: 28px 24px; border-radius: 16px; max-width: 360px; width: 90%; box-shadow: 0 12px 30px rgba(0,0,0,0.4); }
    .status { font-size: 16px; margin-top: 12px; color: #cbd5e1; }
    .ok { color: #4ade80; font-weight: 600; }
    .err { color: #f87171; font-weight: 600; }
  </style>
</head>
<body>
  <div class="card">
    <div id="icon" style="font-size: 40px;">🛡️</div>
    <h2 style="margin: 8px 0 4px;">Account Verification</h2>
    <div id="status" class="status">Verifying your account automatically...</div>
  </div>
  <script>
    const tgApp = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
    if (tgApp) { tgApp.ready(); tgApp.expand(); }
    const params = new URLSearchParams(window.location.search);
    const uid = params.get("uid");
    const initData = tgApp ? (tgApp.initData || "") : "";
    const statusEl = document.getElementById("status");
    const iconEl = document.getElementById("icon");

    fetch("/api/verify-auto", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ uid: uid, initData: initData })
    })
    .then(r => r.json())
    .then(res => {
      if (res.ok) {
        iconEl.textContent = "✅";
        statusEl.className = "status ok";
        statusEl.textContent = "Verified permanently! You can return to Telegram.";
        setTimeout(() => { if (tgApp) tgApp.close(); }, 1200);
      } else {
        iconEl.textContent = "⚠️";
        statusEl.className = "status err";
        statusEl.textContent = res.error || "Could not verify automatically.";
      }
    })
    .catch(() => {
      iconEl.textContent = "❌";
      statusEl.className = "status err";
      statusEl.textContent = "Network error while verifying.";
    });
  </script>
</body>
</html>"""
    return web.Response(text=html_page, content_type="text/html")


async def _api_verify_auto(request: web.Request) -> web.Response:
    try:
        payload = await request.json()
    except Exception:
        payload = {}

    raw_uid = payload.get("uid") or request.query.get("uid")
    init_data = (payload.get("initData") or "").strip()
    ip_addr = get_client_ip(request)

    fallback_uid = None
    if raw_uid and str(raw_uid).lstrip("-").isdigit():
        fallback_uid = int(raw_uid)

    ok_sig, verified_uid, tg_user = verify_telegram_webapp_init_data(init_data, fallback_uid=fallback_uid)
    target_uid = verified_uid or fallback_uid
    if not target_uid:
        return web.json_response({"ok": False, "error": "Missing user ID."}, status=400)

    if await is_ip_verified(target_uid):
        await mark_user_permanently_verified(target_uid, extra_set={"last_ip": ip_addr})
        return web.json_response({"ok": True, "already_verified": True})

    if not ok_sig:
        return web.json_response({"ok": False, "error": "Please open from Telegram Verify button."}, status=401)

    full_name = (tg_user.get("first_name") or "") + (f" {tg_user['last_name']}" if tg_user.get("last_name") else "")
    extra = {"last_ip": ip_addr}
    if full_name.strip():
        extra["name"] = full_name.strip()

    await mark_user_permanently_verified(target_uid, extra_set=extra)
    return web.json_response({"ok": True, "user_id": target_uid})


# ================= RAIN WEB APP (IP CHECK + @REDCUBE + BIO + @REDCUBE_EN) =================
async def _rain_app_page(request: web.Request) -> web.Response:
    html_page = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Rain Event</title>
  <script src="https://telegram.org/js/telegram-web-app.js"></script>
  <style>
    body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: radial-gradient(circle at top, #1e293b, #0b1120); color: #f8fafc; margin: 0; padding: 18px; min-height: 100vh; display: flex; align-items: center; justify-content: center; box-sizing: border-box; }
    .card { width: 100%; max-width: 400px; background: rgba(30, 41, 59, 0.92); border: 1px solid rgba(148,163,184,0.2); border-radius: 20px; padding: 24px 20px; text-align: center; box-shadow: 0 20px 45px rgba(0,0,0,0.45); }
    .badge { display: inline-block; background: rgba(34, 197, 94, 0.15); color: #4ade80; padding: 6px 14px; border-radius: 999px; font-size: 13px; font-weight: 700; margin-bottom: 10px; }
    h2 { margin: 4px 0 8px; font-size: 24px; }
    .stats { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin: 16px 0; }
    .stat { background: #0f172a; padding: 12px; border-radius: 12px; border: 1px solid rgba(255,255,255,0.06); }
    .stat .lbl { font-size: 12px; color: #94a3b8; }
    .stat .val { font-size: 18px; font-weight: 800; margin-top: 4px; color: #f8fafc; }
    .reqs { text-align: left; background: rgba(15, 23, 42, 0.7); padding: 12px 14px; border-radius: 12px; font-size: 13px; color: #cbd5e1; margin-bottom: 16px; line-height: 1.5; }
    button { width: 100%; padding: 14px; border-radius: 12px; border: none; font-size: 16px; font-weight: 800; background: linear-gradient(135deg, #22c55e, #16a34a); color: #052e16; cursor: pointer; transition: transform 0.12s ease, opacity 0.2s; }
    button:active { transform: scale(0.98); }
    button:disabled { opacity: 0.55; cursor: not-allowed; }
    .msg { margin-top: 14px; font-size: 14px; font-weight: 600; min-height: 20px; }
    .ok { color: #4ade80; }
    .err { color: #f87171; }
  </style>
</head>
<body>
  <div class="card">
    <div class="badge">🌧️ LIVE RAIN EVENT</div>
    <h2 id="prize">Loading...</h2>
    <div id="host" style="font-size:13px; color:#94a3b8; margin-bottom:8px;">Host: ...</div>
    <div class="stats">
      <div class="stat">
        <div class="lbl">👥 Participants</div>
        <div class="val" id="parts">0</div>
      </div>
      <div class="stat">
        <div class="lbl">⏱️ Time Left</div>
        <div class="val" id="timer">--:--</div>
      </div>
    </div>
    <div class="reqs">
      <b>Requirements to Participate:</b><br/>
      • Name must contain <b>@redcube</b><br/>
      • Bio must contain the <b>group link</b><br/>
      • Must be joined in <b>@redcube_en</b><br/>
      • 1 account per device/IP only
    </div>
    <button id="joinBtn" onclick="joinRain()">☔ Participate</button>
    <div id="msg" class="msg"></div>
  </div>
  <script>
    const tgApp = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
    if (tgApp) { tgApp.ready(); tgApp.expand(); }
    const params = new URLSearchParams(window.location.search);
    const eventId = params.get("event_id") || "";
    const uid = params.get("uid") || (tgApp && tgApp.initDataUnsafe && tgApp.initDataUnsafe.user ? tgApp.initDataUnsafe.user.id : "");
    const initData = tgApp ? (tgApp.initData || "") : "";
    let endTime = 0;

    function fmtTime(sec) {
      if (sec <= 0) return "Ended";
      const h = Math.floor(sec / 3600);
      const m = Math.floor((sec % 3600) / 60);
      const s = sec % 60;
      if (h > 0) return `${h}h ${m}m ${s}s`;
      return `${m}m ${s}s`;
    }

    function loadStatus() {
      fetch(`/api/rain/status?event_id=${encodeURIComponent(eventId)}`)
        .then(r => r.json())
        .then(d => {
          if (!d.ok) {
            document.getElementById("prize").textContent = "Rain Ended";
            document.getElementById("joinBtn").disabled = true;
            document.getElementById("msg").className = "msg err";
            document.getElementById("msg").textContent = d.error || "Event not found.";
            return;
          }
          document.getElementById("prize").textContent = `$${Number(d.amount).toFixed(2)} (${d.winners_count} Winners)`;
          document.getElementById("host").textContent = `Host: ${d.host_name || "Admin"}`;
          document.getElementById("parts").textContent = d.participants_count;
          endTime = d.end_time;
          updateTimer();
        });
    }

    function updateTimer() {
      if (!endTime) return;
      const rem = Math.max(0, Math.floor(endTime - Date.now() / 1000));
      document.getElementById("timer").textContent = fmtTime(rem);
      if (rem <= 0) document.getElementById("joinBtn").disabled = true;
    }

    function joinRain() {
      const btn = document.getElementById("joinBtn");
      const msg = document.getElementById("msg");
      btn.disabled = true;
      msg.className = "msg";
      msg.textContent = "Checking requirements...";
      fetch("/api/rain/join", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ event_id: eventId, uid: uid, initData: initData })
      })
      .then(r => r.json())
      .then(d => {
        if (d.ok) {
          msg.className = "msg ok";
          msg.textContent = "✅ You have joined the Rain Event!";
          document.getElementById("parts").textContent = d.participants_count;
        } else {
          msg.className = "msg err";
          msg.textContent = d.error || "Could not join.";
          btn.disabled = false;
        }
      })
      .catch(() => {
        msg.className = "msg err";
        msg.textContent = "Network error. Please try again.";
        btn.disabled = false;
      });
    }

    loadStatus();
    setInterval(updateTimer, 1000);
    setInterval(loadStatus, 8000);
  </script>
</body>
</html>"""
    return web.Response(text=html_page, content_type="text/html")


async def _api_rain_status(request: web.Request) -> web.Response:
    event_id = (request.query.get("event_id") or "").strip()
    if not event_id:
        return web.json_response({"ok": False, "error": "Missing event_id"}, status=400)
    ev = await rain_db.find_one({"_id": event_id})
    if not ev:
        return web.json_response({"ok": False, "error": "This Rain Event has ended!"})
    return web.json_response({
        "ok": True,
        "amount": float(ev.get("amount", 0.0)),
        "winners_count": int(ev.get("winners_count", 1)),
        "participants_count": len(ev.get("participants", [])),
        "end_time": float(ev.get("end_time", time.time())),
        "host_name": ev.get("host_name", "Admin")
    })


async def _api_rain_join(request: web.Request) -> web.Response:
    try:
        payload = await request.json()
    except Exception:
        payload = {}

    event_id = str(payload.get("event_id") or "").strip()
    raw_uid = payload.get("uid")
    init_data = (payload.get("initData") or "").strip()
    ip_addr = get_client_ip(request)

    fallback_uid = int(raw_uid) if (raw_uid and str(raw_uid).lstrip("-").isdigit()) else None
    ok_sig, verified_uid, _ = verify_telegram_webapp_init_data(init_data, fallback_uid=fallback_uid)
    uid = verified_uid or fallback_uid
    if not uid or not event_id:
        return web.json_response({"ok": False, "error": "Invalid request."}, status=400)

    ev = await rain_db.find_one({"_id": event_id})
    if not ev or time.time() >= float(ev.get("end_time", 0)):
        return web.json_response({"ok": False, "error": "This Rain Event has ended!"})

    # 1) Already joined by user_id
    if uid in ev.get("participants", []):
        return web.json_response({"ok": False, "error": "You have already joined!"})

    # 2) Strict IP check — block second account on same IP
    existing_ips = ev.get("participant_ips") or []
    if ip_addr and ip_addr != "unknown" and ip_addr in existing_ips:
        return web.json_response({"ok": False, "error": "You have already joined!"})

    # 3) Check @redcube in name + group link in bio
    ok_req, err_req = await has_required_name_and_bio(uid)
    if not ok_req:
        return web.json_response({"ok": False, "error": err_req})

    # 4) Check @redcube_en channel membership
    in_channel = await _check_single_chat_membership(app, FSUB_CHANNEL, uid)
    if not in_channel:
        return web.json_response({"ok": False, "error": f"You must join {FSUB_CHANNEL} first!"})

    # 5) Check daily messages & daily turnover requirements
    min_msgs = int(ev.get("min_msgs", 0) or 0)
    min_turnover = float(ev.get("min_turnover", 0.0) or 0.0)
    today = str(datetime.date.today())
    group_id = ev.get("chat_id", TRACK_GROUP_ID)

    if min_msgs > 0:
        act = await activity_db.aggregate([
            {"$match": {"user_id": uid, "group_id": group_id, "date": today}},
            {"$group": {"_id": None, "total": {"$sum": "$message_count"}}}
        ]).to_list(1)
        msg_cnt = act[0]["total"] if act else 0
        if msg_cnt < min_msgs:
            return web.json_response({"ok": False, "error": f"You need at least {min_msgs} daily messages! Current: {msg_cnt}"})

    if min_turnover > 0:
        u = await get_or_create_user(uid)
        daily_wager = float(u.get("daily_coin_wagered", 0.0)) if u.get("last_wager_date") == today else 0.0
        if daily_wager < min_turnover:
            return web.json_response({"ok": False, "error": f"You need at least {usd(min_turnover)} daily coin turnover! Current: {usd(daily_wager)}"})

    update_ops = {"$addToSet": {"participants": uid}}
    if ip_addr and ip_addr != "unknown":
        update_ops["$addToSet"]["participant_ips"] = ip_addr
    await rain_db.update_one({"_id": event_id}, update_ops)

    updated_ev = await rain_db.find_one({"_id": event_id})
    new_cnt = len(updated_ev.get("participants", [])) if updated_ev else (len(ev.get("participants", [])) + 1)
    return web.json_response({"ok": True, "participants_count": new_cnt})


# ================= ANIMATED PLINKO WEB APP =================
PLINKO_BUCKETS = [3.0, 2.0, 1.5, 0.5, 0.2, 0.5, 1.5, 2.0, 3.0]
PLINKO_WEIGHTS = [3, 8, 15, 24, 28, 24, 15, 8, 3]

async def _plinko_app_page(request: web.Request) -> web.Response:
    html_page = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no" />
  <title>Plinko</title>
  <script src="https://telegram.org/js/telegram-web-app.js"></script>
  <style>
    * { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: radial-gradient(circle at top, #162238 0%, #0b1120 70%);
      color: #f8fafc;
      margin: 0;
      padding: 12px;
      min-height: 100vh;
      display: flex;
      justify-content: center;
      align-items: flex-start;
    }
    .app {
      width: 100%;
      max-width: 410px;
      background: #131c2e;
      border: 1px solid rgba(148, 163, 184, 0.14);
      border-radius: 20px;
      padding: 14px;
      box-shadow: 0 20px 50px rgba(0, 0, 0, 0.55);
    }
    .pe-ico {
      width: 20px;
      height: 20px;
      vertical-align: -4px;
      object-fit: contain;
      display: inline-block;
    }
    .topbar {
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 10px;
    }
    .brand {
      display: flex;
      align-items: center;
      gap: 7px;
      font-size: 18px;
      font-weight: 800;
      letter-spacing: 0.4px;
    }
    .bal-pill {
      display: flex;
      align-items: center;
      gap: 6px;
      background: #0b1322;
      border: 1px solid rgba(34, 197, 94, 0.3);
      padding: 6px 12px;
      border-radius: 999px;
      font-size: 13px;
      font-weight: 700;
      color: #4ade80;
    }
    .history {
      display: flex;
      gap: 6px;
      justify-content: flex-end;
      min-height: 24px;
      margin-bottom: 10px;
      overflow: hidden;
    }
    .hist-pill {
      padding: 3px 9px;
      border-radius: 7px;
      font-size: 11px;
      font-weight: 800;
      color: #fff;
      animation: popIn 0.2s ease;
    }
    @keyframes popIn {
      0% { transform: scale(0.7); opacity: 0; }
      100% { transform: scale(1); opacity: 1; }
    }
    .board-wrap {
      background: #0b1220;
      border-radius: 16px;
      padding: 8px;
      border: 1px solid rgba(255, 255, 255, 0.05);
      margin-bottom: 12px;
    }
    canvas {
      width: 100%;
      max-width: 368px;
      height: auto;
      display: block;
      margin: 0 auto;
      border-radius: 10px;
    }
    .controls {
      background: #0d1526;
      border-radius: 14px;
      padding: 10px;
      border: 1px solid rgba(255, 255, 255, 0.06);
    }
    .field label {
      display: block;
      font-size: 11px;
      color: #94a3b8;
      margin-bottom: 5px;
      font-weight: 600;
    }
    .input-group {
      display: flex;
      background: #080e1a;
      border: 1px solid #26344d;
      border-radius: 10px;
      overflow: hidden;
      margin-bottom: 10px;
    }
    .input-group input {
      width: 100%;
      background: #080e1a;
      color: #fff;
      border: none;
      padding: 10px 12px;
      font-size: 15px;
      font-weight: 700;
      outline: none;
    }
    .quick-btn {
      background: #1e293b;
      color: #cbd5e1;
      border: none;
      border-left: 1px solid #26344d;
      padding: 0 13px;
      font-size: 12px;
      font-weight: 700;
      cursor: pointer;
    }
    .quick-btn:active { background: #334155; }
    .drop-btn {
      width: 100%;
      padding: 13px;
      border-radius: 12px;
      border: none;
      font-size: 15px;
      font-weight: 800;
      background: linear-gradient(135deg, #22c55e 0%, #16a34a 100%);
      color: #052e16;
      box-shadow: 0 6px 20px rgba(34, 197, 94, 0.35);
      cursor: pointer;
      transition: transform 0.1s ease, opacity 0.2s;
    }
    .drop-btn:active { transform: scale(0.98); }
    .drop-btn:disabled { opacity: 0.55; cursor: not-allowed; }
    .status {
      text-align: center;
      font-size: 13px;
      font-weight: 700;
      color: #cbd5e1;
      margin-top: 8px;
      min-height: 20px;
    }
    .status.win { color: #4ade80; }
    .status.lose { color: #f87171; }
  </style>
</head>
<body>
  <div class="app">
    <div class="topbar">
      <div class="brand">
        <img class="pe-ico" src="/api/emoji/5258508428212445001" onerror="this.replaceWith(document.createTextNode('🎮'))" />
        <span>PLINKO</span>
      </div>
      <div class="bal-pill" id="bal">
        <img class="pe-ico" src="/api/emoji/4918300654197277832" onerror="this.replaceWith(document.createTextNode('🪙'))" />
        <span id="balNum">...</span>
      </div>
    </div>

    <div class="history" id="history"></div>

    <div class="board-wrap">
      <canvas id="board" width="368" height="336"></canvas>
    </div>

    <div class="controls">
      <div class="field">
        <label>Bet Amount (Coins)</label>
        <div class="input-group">
          <input id="bet" type="number" min="1" step="1" value="50" />
          <button class="quick-btn" onclick="adjBet(0.5)">½</button>
          <button class="quick-btn" onclick="adjBet(2)">2x</button>
        </div>
      </div>
      <button id="dropBtn" class="drop-btn" onclick="dropBall()">Drop Ball</button>
      <div id="res" class="status">Drop a ball to hit multipliers</div>
    </div>
  </div>

  <script>
    const tgApp = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
    if (tgApp) { tgApp.ready(); tgApp.expand(); }
    const uid = new URLSearchParams(window.location.search).get("uid") || (tgApp && tgApp.initDataUnsafe && tgApp.initDataUnsafe.user ? tgApp.initDataUnsafe.user.id : "");

    const canvas = document.getElementById("board");
    const ctx = canvas.getContext("2d");
    const ROWS = 8;
    const BUCKETS = [3.0, 2.0, 1.5, 0.5, 0.2, 0.5, 1.5, 2.0, 3.0];
    const BUCKET_COLORS = ["#ef4444", "#f97316", "#eab308", "#3b82f6", "#475569", "#3b82f6", "#eab308", "#f97316", "#ef4444"];
    const startY = 34;
    const rowGap = 31;
    const colGap = 36;

    let currentBal = 0;
    let activeBall = null;
    let trail = [];
    let pegFlashes = {};
    let bucketBounce = { idx: -1, offset: 0 };
    let historyList = [];

    function haptic(type) {
      if (tgApp && tgApp.HapticFeedback) {
        if (type === "win") tgApp.HapticFeedback.notificationOccurred("success");
        else if (type === "lose") tgApp.HapticFeedback.notificationOccurred("error");
        else tgApp.HapticFeedback.impactOccurred("light");
      }
    }

    function adjBet(mult) {
      const el = document.getElementById("bet");
      let val = Math.max(1, Math.floor(parseFloat(el.value || "50") * mult));
      if (currentBal > 0 && val > currentBal) val = Math.floor(currentBal);
      el.value = Math.max(1, val);
    }

    function addHistory(mult, bucketIdx) {
      historyList.unshift({ mult, color: BUCKET_COLORS[bucketIdx] || "#475569" });
      if (historyList.length > 6) historyList.pop();
      const el = document.getElementById("history");
      el.innerHTML = historyList.map(h =>
        `<span class="hist-pill" style="background:${h.color}">${h.mult}x</span>`
      ).join("");
    }

    function getPegPos(row, col) {
      const count = row + 3;
      const rowWidth = (count - 1) * colGap;
      const x = (canvas.width - rowWidth) / 2 + col * colGap;
      const y = startY + row * rowGap;
      return { x, y };
    }

    function drawBoard() {
      ctx.clearRect(0, 0, canvas.width, canvas.height);

      const now = performance.now();
      for (let r = 0; r < ROWS; r++) {
        for (let c = 0; c < r + 3; c++) {
          const p = getPegPos(r, c);
          const key = `${r}_${c}`;
          const flashAge = pegFlashes[key] ? (now - pegFlashes[key]) : 999;
          const isFlashing = flashAge < 220;
          if (isFlashing) {
            ctx.beginPath();
            ctx.arc(p.x, p.y, 8, 0, Math.PI * 2);
            ctx.fillStyle = "rgba(250, 204, 21, 0.28)";
            ctx.fill();
          }
          ctx.beginPath();
          ctx.arc(p.x, p.y, 4, 0, Math.PI * 2);
          ctx.fillStyle = isFlashing ? "#fde047" : "#cbd5e1";
          ctx.fill();
        }
      }

      const bWidth = 35;
      const bGap = 4;
      const totalW = BUCKETS.length * (bWidth + bGap) - bGap;
      const bx0 = (canvas.width - totalW) / 2;
      const by = startY + ROWS * rowGap + 10;

      for (let i = 0; i < BUCKETS.length; i++) {
        const bx = bx0 + i * (bWidth + bGap);
        const yOff = (bucketBounce.idx === i) ? bucketBounce.offset : 0;

        ctx.fillStyle = "rgba(0,0,0,0.45)";
        ctx.beginPath();
        ctx.roundRect(bx, by + yOff + 4, bWidth, 28, 7);
        ctx.fill();

        ctx.fillStyle = BUCKET_COLORS[i];
        ctx.globalAlpha = (bucketBounce.idx === i) ? 1.0 : 0.88;
        ctx.beginPath();
        ctx.roundRect(bx, by + yOff, bWidth, 28, 7);
        ctx.fill();
        ctx.globalAlpha = 1.0;

        ctx.fillStyle = "#ffffff";
        ctx.font = "800 11px system-ui";
        ctx.textAlign = "center";
        ctx.fillText(BUCKETS[i] + "x", bx + bWidth / 2, by + yOff + 18);
      }

      for (let i = 0; i < trail.length; i++) {
        const tp = trail[i];
        const alpha = (i + 1) / (trail.length + 1) * 0.45;
        ctx.beginPath();
        ctx.arc(tp.x, tp.y, 4 + (i / trail.length) * 2, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(250, 204, 21, ${alpha})`;
        ctx.fill();
      }

      if (activeBall) {
        ctx.beginPath();
        ctx.arc(activeBall.x, activeBall.y, 7.5, 0, Math.PI * 2);
        ctx.fillStyle = "#facc15";
        ctx.shadowColor = "#facc15";
        ctx.shadowBlur = 14;
        ctx.fill();
        ctx.shadowBlur = 0;
      }
    }

    function animatePath(pathDirs, targetBucket, onDone) {
      const waypoints = [{ x: canvas.width / 2, y: 10, peg: null }];
      let pos = 0;
      for (let r = 0; r < ROWS; r++) {
        const step = pathDirs[r] ? 1 : 0;
        const pegCol = pos + 1;
        pos += step;
        const p = getPegPos(r, pegCol);
        waypoints.push({ x: p.x + (step ? 7 : -7), y: p.y - 5, peg: `${r}_${pegCol}` });
      }
      const bWidth = 35;
      const bGap = 4;
      const totalW = BUCKETS.length * (bWidth + bGap) - bGap;
      const bx0 = (canvas.width - totalW) / 2;
      const by = startY + ROWS * rowGap + 22;
      waypoints.push({ x: bx0 + targetBucket * (bWidth + bGap) + bWidth / 2, y: by, peg: null });

      let seg = 0;
      let t = 0;
      trail = [];
      bucketBounce = { idx: -1, offset: 0 };

      function frame() {
        if (seg >= waypoints.length - 1) {
          activeBall = null;
          trail = [];
          bucketBounce = { idx: targetBucket, offset: 5 };
          drawBoard();
          setTimeout(() => {
            bucketBounce = { idx: targetBucket, offset: 0 };
            drawBoard();
          }, 160);
          onDone();
          return;
        }
        const a = waypoints[seg];
        const b = waypoints[seg + 1];
        t += 0.16;
        const ease = t < 1 ? t : 1;
        activeBall = {
          x: a.x + (b.x - a.x) * ease,
          y: a.y + (b.y - a.y) * ease - Math.sin(ease * Math.PI) * 7
        };
        trail.push({ x: activeBall.x, y: activeBall.y });
        if (trail.length > 7) trail.shift();

        if (t >= 1) {
          if (b.peg) pegFlashes[b.peg] = performance.now();
          seg++;
          t = 0;
        }
        drawBoard();
        requestAnimationFrame(frame);
      }
      requestAnimationFrame(frame);
    }

    function setStatus(txt, cls = "") {
      const el = document.getElementById("res");
      el.className = "status " + cls;
      el.textContent = txt;
    }

    function refreshBal() {
      fetch(`/api/webapp/balance?uid=${encodeURIComponent(uid)}`)
        .then(r => r.json())
        .then(d => {
          if (d.ok) {
            currentBal = Number(d.coin_balance);
            document.getElementById("balNum").textContent = currentBal.toFixed(2);
          }
        });
    }

    function dropBall() {
      const btn = document.getElementById("dropBtn");
      const bet = parseFloat(document.getElementById("bet").value || "0");
      btn.disabled = true;
      haptic("tap");
      setStatus("Dropping ball...");
      fetch("/api/webapp/plinko/play", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ uid: uid, bet: bet, initData: tgApp ? tgApp.initData : "" })
      })
      .then(r => r.json())
      .then(d => {
        if (!d.ok) {
          setStatus(d.error || "Error", "lose");
          btn.disabled = false;
          return;
        }
        animatePath(d.path || [0,1,0,1,0,1,0,1], d.bucket, () => {
          addHistory(d.mult, d.bucket);
          const isWin = d.mult >= 1.0;
          haptic(isWin ? "win" : "lose");
          setStatus(`${d.mult}x → Payout: ${Number(d.payout).toFixed(2)} Coins`, isWin ? "win" : "lose");
          refreshBal();
          btn.disabled = false;
        });
      })
      .catch(() => {
        setStatus("Network error.", "lose");
        btn.disabled = false;
      });
    }

    drawBoard();
    refreshBal();
  </script>
</body>
</html>"""
    return web.Response(text=html_page, content_type="text/html")


async def _mines_app_page(request: web.Request) -> web.Response:
    html_page = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no" />
  <title>Mines</title>
  <script src="https://telegram.org/js/telegram-web-app.js"></script>
  <style>
    * { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: radial-gradient(circle at top, #162238 0%, #0b1120 70%);
      color: #f8fafc;
      margin: 0;
      padding: 12px;
      min-height: 100vh;
      display: flex;
      justify-content: center;
      align-items: flex-start;
    }
    .app {
      width: 100%;
      max-width: 410px;
      background: #131c2e;
      border: 1px solid rgba(148, 163, 184, 0.14);
      border-radius: 20px;
      padding: 14px;
      box-shadow: 0 20px 50px rgba(0, 0, 0, 0.55);
    }
    .pe-ico {
      width: 20px;
      height: 20px;
      vertical-align: -4px;
      object-fit: contain;
      display: inline-block;
    }
    .pe-tile {
      width: 30px;
      height: 30px;
      object-fit: contain;
      display: block;
    }
    .topbar {
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 12px;
    }
    .brand {
      display: flex;
      align-items: center;
      gap: 7px;
      font-size: 18px;
      font-weight: 800;
      letter-spacing: 0.3px;
    }
    .bal-pill {
      display: flex;
      align-items: center;
      gap: 6px;
      background: #0b1322;
      border: 1px solid rgba(34, 197, 94, 0.3);
      padding: 6px 12px;
      border-radius: 999px;
      font-size: 13px;
      font-weight: 700;
      color: #4ade80;
    }
    .stats-bar {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 8px;
      margin-bottom: 12px;
    }
    .stat-card {
      background: #0d1526;
      border: 1px solid rgba(255, 255, 255, 0.06);
      border-radius: 12px;
      padding: 8px 10px;
      text-align: center;
    }
    .stat-lbl { font-size: 11px; color: #94a3b8; text-transform: uppercase; letter-spacing: 0.5px; }
    .stat-val { font-size: 16px; font-weight: 800; margin-top: 2px; color: #f8fafc; }
    .stat-val.green { color: #4ade80; }
    .grid-wrap {
      background: #0b1220;
      border-radius: 16px;
      padding: 10px;
      border: 1px solid rgba(255, 255, 255, 0.05);
      margin-bottom: 12px;
    }
    .grid {
      display: grid;
      grid-template-columns: repeat(5, 1fr);
      gap: 8px;
    }
    .tile {
      aspect-ratio: 1;
      background: linear-gradient(180deg, #2b3b55 0%, #1f2c42 100%);
      border-radius: 10px;
      border-bottom: 4px solid #141d2e;
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 24px;
      cursor: pointer;
      user-select: none;
      transition: transform 0.1s ease, background 0.18s ease, box-shadow 0.2s ease;
    }
    .tile:active:not(.revealed) {
      transform: translateY(2px) scale(0.96);
      border-bottom-width: 2px;
    }
    .tile.safe {
      background: radial-gradient(circle, #15803d 0%, #0f3d24 100%);
      border-bottom: 4px solid #092917;
      box-shadow: 0 0 14px rgba(34, 197, 94, 0.45);
      animation: popIn 0.22s ease;
    }
    .tile.mine {
      background: radial-gradient(circle, #dc2626 0%, #7f1d1d 100%);
      border-bottom: 4px solid #450a0a;
      box-shadow: 0 0 16px rgba(239, 68, 68, 0.6);
      animation: shake 0.35s ease;
    }
    .tile.dim-mine {
      background: #2a1820;
      border-bottom: 4px solid #1a0f14;
      opacity: 0.72;
    }
    @keyframes popIn {
      0% { transform: scale(0.75); }
      70% { transform: scale(1.08); }
      100% { transform: scale(1); }
    }
    @keyframes shake {
      0%, 100% { transform: translateX(0); }
      25% { transform: translateX(-4px); }
      50% { transform: translateX(4px); }
      75% { transform: translateX(-3px); }
    }
    .controls {
      background: #0d1526;
      border-radius: 14px;
      padding: 10px;
      border: 1px solid rgba(255, 255, 255, 0.06);
    }
    .row {
      display: grid;
      grid-template-columns: 1.3fr 1fr;
      gap: 8px;
      margin-bottom: 10px;
    }
    .field label {
      display: block;
      font-size: 11px;
      color: #94a3b8;
      margin-bottom: 4px;
      font-weight: 600;
    }
    .input-group {
      display: flex;
      background: #080e1a;
      border: 1px solid #26344d;
      border-radius: 10px;
      overflow: hidden;
    }
    .input-group input, .field select {
      width: 100%;
      background: #080e1a;
      color: #fff;
      border: none;
      padding: 9px 10px;
      font-size: 14px;
      font-weight: 700;
      outline: none;
    }
    .field select {
      border: 1px solid #26344d;
      border-radius: 10px;
    }
    .quick-btn {
      background: #1e293b;
      color: #cbd5e1;
      border: none;
      border-left: 1px solid #26344d;
      padding: 0 9px;
      font-size: 12px;
      font-weight: 700;
      cursor: pointer;
    }
    .quick-btn:active { background: #334155; }
    .action-btn {
      width: 100%;
      padding: 13px;
      border-radius: 12px;
      border: none;
      font-size: 15px;
      font-weight: 800;
      cursor: pointer;
      transition: transform 0.1s ease, opacity 0.2s;
    }
    .action-btn:active { transform: scale(0.98); }
    .btn-bet {
      background: linear-gradient(135deg, #22c55e 0%, #16a34a 100%);
      color: #052e16;
      box-shadow: 0 6px 20px rgba(34, 197, 94, 0.35);
    }
    .btn-cash {
      background: linear-gradient(135deg, #f59e0b 0%, #d97706 100%);
      color: #1c1917;
      box-shadow: 0 6px 20px rgba(245, 158, 11, 0.35);
    }
    .action-btn:disabled { opacity: 0.55; cursor: not-allowed; }
    .status {
      text-align: center;
      font-size: 13px;
      font-weight: 600;
      color: #cbd5e1;
      margin-top: 8px;
      min-height: 20px;
    }
    .status.win { color: #4ade80; }
    .status.lose { color: #f87171; }
  </style>
</head>
<body>
  <div class="app">
    <div class="topbar">
      <div class="brand">
        <img class="pe-ico" src="/api/emoji/5879841310902324730" onerror="this.replaceWith(document.createTextNode('💣'))" />
        <span>MINES</span>
      </div>
      <div class="bal-pill" id="bal">
        <img class="pe-ico" src="/api/emoji/4918300654197277832" onerror="this.replaceWith(document.createTextNode('🪙'))" />
        <span id="balNum">...</span>
      </div>
    </div>

    <div class="stats-bar">
      <div class="stat-card">
        <div class="stat-lbl">Multiplier</div>
        <div class="stat-val" id="multVal">1.00x</div>
      </div>
      <div class="stat-card">
        <div class="stat-lbl">Current Payout</div>
        <div class="stat-val green" id="payoutVal">0.00</div>
      </div>
    </div>

    <div class="grid-wrap">
      <div id="grid" class="grid"></div>
    </div>

    <div class="controls">
      <div class="row">
        <div class="field">
          <label>Bet Amount (Coins)</label>
          <div class="input-group">
            <input id="bet" type="number" min="1" step="1" value="50" />
            <button class="quick-btn" onclick="adjBet(0.5)">½</button>
            <button class="quick-btn" onclick="adjBet(2)">2x</button>
          </div>
        </div>
        <div class="field">
          <label>Mines</label>
          <select id="minesCount">
            <option value="1">1 Mine</option>
            <option value="2">2 Mines</option>
            <option value="3" selected>3 Mines</option>
            <option value="5">5 Mines</option>
            <option value="8">8 Mines</option>
            <option value="10">10 Mines</option>
            <option value="15">15 Mines</option>
            <option value="20">20 Mines</option>
          </select>
        </div>
      </div>

      <button id="mainBtn" class="action-btn btn-bet" onclick="handleMainBtn()">Bet &amp; Start</button>
      <div id="status" class="status">Place your bet and uncover diamonds</div>
    </div>
  </div>

  <script>
    const tgApp = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
    if (tgApp) { tgApp.ready(); tgApp.expand(); }
    const uid = new URLSearchParams(window.location.search).get("uid") || (tgApp && tgApp.initDataUnsafe && tgApp.initDataUnsafe.user ? tgApp.initDataUnsafe.user.id : "");

    const PE = {
      gem: `<img class="pe-tile" src="/api/emoji/5298988357538328017" onerror="this.replaceWith(document.createTextNode('💎'))" />`,
      bomb: `<img class="pe-tile" src="/api/emoji/5879841310902324730" onerror="this.replaceWith(document.createTextNode('💣'))" />`,
      money: `<img class="pe-ico" src="/api/emoji/5893473283696759404" onerror="this.replaceWith(document.createTextNode('💰'))" />`,
      party: `<img class="pe-ico" src="/api/emoji/6023579259115674297" onerror="this.replaceWith(document.createTextNode('🎉'))" />`
    };

    let sessionId = null;
    let currentBal = 0;
    let isBusy = false;

    function haptic(type) {
      if (tgApp && tgApp.HapticFeedback) {
        if (type === "win") tgApp.HapticFeedback.notificationOccurred("success");
        else if (type === "lose") tgApp.HapticFeedback.notificationOccurred("error");
        else tgApp.HapticFeedback.impactOccurred("light");
      }
    }

    function adjBet(mult) {
      if (sessionId) return;
      const el = document.getElementById("bet");
      let val = Math.max(1, Math.floor((parseFloat(el.value || "50") * mult)));
      if (currentBal > 0 && val > currentBal) val = Math.floor(currentBal);
      el.value = Math.max(1, val);
    }

    function setMainButton(playing, payoutText = "") {
      const btn = document.getElementById("mainBtn");
      document.getElementById("bet").disabled = playing;
      document.getElementById("minesCount").disabled = playing;
      if (playing) {
        btn.className = "action-btn btn-cash";
        btn.innerHTML = payoutText ? `${PE.money} Cashout ${payoutText}` : `${PE.money} Cashout`;
      } else {
        btn.className = "action-btn btn-bet";
        btn.textContent = "Bet & Start";
      }
    }

    function setStatus(htmlTxt, cls = "") {
      const el = document.getElementById("status");
      el.className = "status " + cls;
      el.innerHTML = htmlTxt;
    }

    function refreshBal() {
      fetch(`/api/webapp/balance?uid=${encodeURIComponent(uid)}`)
        .then(r => r.json())
        .then(d => {
          if (d.ok) {
            currentBal = Number(d.coin_balance);
            document.getElementById("balNum").textContent = currentBal.toFixed(2);
          }
        });
    }

    function renderGrid(revealedSafe = [], mineHit = null, allMines = []) {
      const g = document.getElementById("grid");
      g.innerHTML = "";
      for (let i = 0; i < 25; i++) {
        const el = document.createElement("div");
        el.className = "tile";
        if (mineHit === i) {
          el.classList.add("mine", "revealed");
          el.innerHTML = PE.bomb;
        } else if (revealedSafe.includes(i)) {
          el.classList.add("safe", "revealed");
          el.innerHTML = PE.gem;
        } else if (allMines.includes(i)) {
          el.classList.add("dim-mine", "revealed");
          el.innerHTML = PE.bomb;
        }
        el.onclick = () => pickTile(i);
        g.appendChild(el);
      }
    }

    function handleMainBtn() {
      if (sessionId) cashoutMines();
      else startMines();
    }

    function startMines() {
      if (isBusy) return;
      const bet = parseFloat(document.getElementById("bet").value || "0");
      const mines = parseInt(document.getElementById("minesCount").value || "3", 10);
      isBusy = true;
      setStatus("Starting game...");
      fetch("/api/webapp/mines/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ uid: uid, bet: bet, mines: mines, initData: tgApp ? tgApp.initData : "" })
      })
      .then(r => r.json())
      .then(d => {
        isBusy = false;
        if (!d.ok) { setStatus(d.error || "Error", "lose"); return; }
        haptic("tap");
        sessionId = d.session_id;
        document.getElementById("multVal").textContent = "1.00x";
        document.getElementById("payoutVal").textContent = bet.toFixed(2);
        setMainButton(true, bet.toFixed(2));
        setStatus("Pick a tile to find diamonds");
        renderGrid([]);
        refreshBal();
      })
      .catch(() => { isBusy = false; setStatus("Network error", "lose"); });
    }

    function pickTile(idx) {
      if (!sessionId || isBusy) return;
      isBusy = true;
      fetch("/api/webapp/mines/pick", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ uid: uid, session_id: sessionId, index: idx })
      })
      .then(r => r.json())
      .then(d => {
        isBusy = false;
        if (!d.ok) { setStatus(d.error || "Error", "lose"); return; }
        if (d.hit_mine) {
          haptic("lose");
          sessionId = null;
          renderGrid(d.revealed || [], idx, d.all_mines || []);
          document.getElementById("multVal").textContent = "0.00x";
          document.getElementById("payoutVal").textContent = "0.00";
          setMainButton(false);
          setStatus("Boom! You hit a mine.", "lose");
        } else {
          haptic("tap");
          renderGrid(d.revealed || [], null);
          document.getElementById("multVal").textContent = `${d.mult}x`;
          document.getElementById("payoutVal").textContent = Number(d.current_payout).toFixed(2);
          setMainButton(true, Number(d.current_payout).toFixed(2));
          setStatus("Safe! Cashout or keep going.", "win");
        }
      })
      .catch(() => { isBusy = false; setStatus("Network error", "lose"); });
    }

    function cashoutMines() {
      if (!sessionId || isBusy) return;
      isBusy = true;
      fetch("/api/webapp/mines/cashout", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ uid: uid, session_id: sessionId })
      })
      .then(r => r.json())
      .then(d => {
        isBusy = false;
        if (!d.ok) { setStatus(d.error || "Error", "lose"); return; }
        haptic("win");
        sessionId = null;
        if (d.all_mines) renderGrid(d.revealed || [], null, d.all_mines);
        setMainButton(false);
        setStatus(`${PE.party} Cashed out ${Number(d.payout).toFixed(2)} Coins!`, "win");
        refreshBal();
      })
      .catch(() => { isBusy = false; setStatus("Network error", "lose"); });
    }

    renderGrid([]);
    refreshBal();
  </script>
</body>
</html>"""
    return web.Response(text=html_page, content_type="text/html")


async def _api_webapp_balance(request: web.Request) -> web.Response:
    raw_uid = request.query.get("uid", "").strip()
    if not raw_uid.lstrip("-").isdigit():
        return web.json_response({"ok": False, "error": "Invalid user ID"}, status=400)
    uid = int(raw_uid)
    u = await get_or_create_user(uid)
    return web.json_response({"ok": True, "coin_balance": float(u.get("coin_balance", 0.0))})


async def _api_webapp_plinko_play(request: web.Request) -> web.Response:
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    raw_uid = str(payload.get("uid") or "").strip()
    if not raw_uid.lstrip("-").isdigit():
        return web.json_response({"ok": False, "error": "Invalid user ID"}, status=400)
    uid = int(raw_uid)
    bet = round(float(payload.get("bet") or 0), 2)
    conf = await get_config()
    min_bet = float(conf.get("min_bet", 1.0))
    if bet < min_bet:
        return web.json_response({"ok": False, "error": f"Minimum bet is {usd(min_bet)}"})
    u = await get_or_create_user(uid)
    if float(u.get("coin_balance", 0.0)) < bet:
        return web.json_response({"ok": False, "error": "Insufficient coin balance"})

    await users_db.update_one({"user_id": uid}, {"$inc": {"coin_balance": -bet}})
    bucket_idx = random.choices(range(len(PLINKO_BUCKETS)), weights=PLINKO_WEIGHTS, k=1)[0]
    mult = PLINKO_BUCKETS[bucket_idx]
    # Build an 8-row L/R path whose sum of right-turns equals bucket_idx
    path = [1] * bucket_idx + [0] * (8 - bucket_idx)
    random.shuffle(path)

    raw_payout = round(bet * mult, 2)
    banned = await is_bot_banned(uid)
    payout = 0.0 if banned else raw_payout
    if payout > 0:
        await users_db.update_one({"user_id": uid}, {"$inc": {"coin_balance": payout}})
    await update_coin_stats(uid, bet, max(0.0, payout - bet))
    return web.json_response({"ok": True, "mult": mult, "payout": payout, "bucket": bucket_idx, "path": path})


async def _api_webapp_mines_start(request: web.Request) -> web.Response:
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    raw_uid = str(payload.get("uid") or "").strip()
    if not raw_uid.lstrip("-").isdigit():
        return web.json_response({"ok": False, "error": "Invalid user ID"}, status=400)
    uid = int(raw_uid)
    bet = round(float(payload.get("bet") or 0), 2)
    mines_cnt = max(1, min(20, int(payload.get("mines") or 3)))
    conf = await get_config()
    min_bet = float(conf.get("min_bet", 1.0))
    if bet < min_bet:
        return web.json_response({"ok": False, "error": f"Minimum bet is {usd(min_bet)}"})
    u = await get_or_create_user(uid)
    if float(u.get("coin_balance", 0.0)) < bet:
        return web.json_response({"ok": False, "error": "Insufficient coin balance"})

    await users_db.update_one({"user_id": uid}, {"$inc": {"coin_balance": -bet}})
    mine_positions = set(random.sample(range(25), mines_cnt))
    sid = f"mines_{uid}_{int(time.time() * 1000)}"
    active_webapp_sessions[sid] = {
        "uid": uid,
        "bet": bet,
        "mines_cnt": mines_cnt,
        "mines": mine_positions,
        "revealed": [],
    }
    return web.json_response({"ok": True, "session_id": sid})


async def _api_webapp_mines_pick(request: web.Request) -> web.Response:
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    sid = str(payload.get("session_id") or "")
    idx = int(payload.get("index", -1))
    sess = active_webapp_sessions.get(sid)
    if not sess or idx < 0 or idx >= 25:
        return web.json_response({"ok": False, "error": "Invalid game session"})
    if idx in sess["mines"]:
        active_webapp_sessions.pop(sid, None)
        await update_coin_stats(sess["uid"], sess["bet"], 0.0)
        return web.json_response({
            "ok": True,
            "hit_mine": True,
            "revealed": sess["revealed"],
            "all_mines": list(sess["mines"])
        })
    if idx not in sess["revealed"]:
        sess["revealed"].append(idx)
    hits = len(sess["revealed"])
    mult = round(1.0 + (hits * 0.25 * (sess["mines_cnt"] / 3.0)), 2)
    curr_payout = round(sess["bet"] * mult, 2)
    return web.json_response({
        "ok": True,
        "hit_mine": False,
        "revealed": sess["revealed"],
        "mult": mult,
        "current_payout": curr_payout
    })


async def _api_webapp_mines_cashout(request: web.Request) -> web.Response:
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    sid = str(payload.get("session_id") or "")
    sess = active_webapp_sessions.pop(sid, None)
    if not sess:
        return web.json_response({"ok": False, "error": "Invalid game session"})
    hits = len(sess["revealed"])
    mult = round(1.0 + (hits * 0.25 * (sess["mines_cnt"] / 3.0)), 2)
    raw_payout = round(sess["bet"] * mult, 2)
    banned = await is_bot_banned(sess["uid"])
    payout = 0.0 if banned else raw_payout
    if payout > 0:
        await users_db.update_one({"user_id": sess["uid"]}, {"$inc": {"coin_balance": payout}})
    await update_coin_stats(sess["uid"], sess["bet"], max(0.0, payout - sess["bet"]))
    return web.json_response({
        "ok": True,
        "payout": payout,
        "revealed": sess["revealed"],
        "all_mines": list(sess["mines"])
    })

EMOJI_MEDIA_CACHE: dict[str, tuple[bytes, str]] = {}


async def _api_premium_emoji(request: web.Request) -> web.Response:
    eid = request.match_info.get("eid", "").strip()
    if not eid.isdigit():
        return web.Response(status=400, text="Invalid emoji id")

    if eid in EMOJI_MEDIA_CACHE:
        raw_bytes, ctype = EMOJI_MEDIA_CACHE[eid]
        return web.Response(
            body=raw_bytes,
            content_type=ctype,
            headers={"Cache-Control": "public, max-age=86400"}
        )

    try:
        stickers = await tg("getCustomEmojiStickers", custom_emoji_ids=[eid], retries=0)
        if not stickers:
            return web.Response(status=404, text="Not found")
        st = stickers[0]

        if st.get("is_animated") and not st.get("is_video"):
            thumb = st.get("thumbnail") or st.get("thumb") or {}
            file_id = thumb.get("file_id") or st.get("file_id")
            ctype = "image/webp"
        elif st.get("is_video"):
            file_id = st.get("file_id")
            ctype = "video/webm"
        else:
            file_id = st.get("file_id")
            ctype = "image/webp"

        f_info = await tg("getFile", file_id=file_id, retries=0)
        f_path = f_info.get("file_path")
        if not f_path:
            return web.Response(status=404, text="File path missing")

        file_url = f"https://api.telegram.org/file/bot{BOT_TOKEN}/{f_path}"
        s = await get_session()
        async with s.get(file_url, timeout=8) as resp:
            if resp.status != 200:
                return web.Response(status=502, text="Download failed")
            raw_bytes = await resp.read()

        if f_path.endswith(".webm"):
            ctype = "video/webm"
        elif f_path.endswith(".webp"):
            ctype = "image/webp"

        EMOJI_MEDIA_CACHE[eid] = (raw_bytes, ctype)
        return web.Response(
            body=raw_bytes,
            content_type=ctype,
            headers={"Cache-Control": "public, max-age=86400"}
        )
    except Exception as e:
        return web.Response(status=500, text=str(e))


async def start_web_server():
    port = int(os.environ.get("PORT", 8080))
    web_app = web.Application()
    web_app.router.add_get("/", lambda r: web.Response(text="OK"))
    web_app.router.add_get("/verify-app", _verify_app_page)
    web_app.router.add_post("/api/verify-auto", _api_verify_auto)
    web_app.router.add_get("/rain-app", _rain_app_page)
    web_app.router.add_get("/api/rain/status", _api_rain_status)
    web_app.router.add_post("/api/rain/join", _api_rain_join)
    web_app.router.add_get("/plinko-app", _plinko_app_page)
    web_app.router.add_get("/mines-app", _mines_app_page)
    web_app.router.add_get("/api/webapp/balance", _api_webapp_balance)
    web_app.router.add_post("/api/webapp/plinko/play", _api_webapp_plinko_play)
    web_app.router.add_post("/api/webapp/mines/start", _api_webapp_mines_start)
    web_app.router.add_post("/api/webapp/mines/pick", _api_webapp_mines_pick)
    web_app.router.add_post("/api/webapp/mines/cashout", _api_webapp_mines_cashout)
    web_app.router.add_get("/api/emoji/{eid}", _api_premium_emoji)
    runner = web.AppRunner(web_app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    print(f"🌐 Web server running on 0.0.0.0:{port}")

async def main():
    await get_session()
    await start_web_server()
    await app.start()
    try:
        me = await app.get_me()
        globals()["BOT_USERNAME"] = me.username or ""
        globals()["BOT_ID"] = me.id
        print(f"🤖 Bot started as @{BOT_USERNAME} ({BOT_ID})")
    except Exception as e:
        print(f"[get_me error]: {e}")

    asyncio.create_task(sync_existing_group_members_to_db(app))
    asyncio.create_task(sweeper())
    asyncio.create_task(weekly_race_timer_task())
    asyncio.create_task(weekly_refferal_race_timer_task())
    asyncio.create_task(weekly_duo_payout_task())
    asyncio.create_task(background_verification_check())

    active_gws = await giveaways_db.find({"status": "active"}).to_list(None)
    for gw in active_gws:
        start_giveaway_countdown(str(gw["_id"]))

    await idle()
    await app.stop()
    if HTTP_SESSION and not HTTP_SESSION.closed:
        await HTTP_SESSION.close()


if __name__ == "__main__":
    try:
        loop.run_until_complete(main())
    except (KeyboardInterrupt, SystemExit):
        pass

"""
SM SHADIN VPN Shop Bot - Auto Balance Version
=============================================
Customer ra ei bot diye package dekhte parbe, balance diye kinte
parbe, ar Deposit kore balance barate parbe.

Main menu (screenshot-er moto):
  Buy VPN, Buy Proxy, Balance, Deposit, Referral, Support

Auto Balance system (Turso / SQLite database):
  - /start korlei user-er account toiri hoy, balance surute ৳0
  - Balance button-e chap dile asol balance dekhay
  - Deposit: age taka-r poriman likhun, tarpor TrxID / screenshot
    pathan. SMS AutoPay chalu thakle: TrxID + amount jodi apnar
    phone-e asa bKash/Nagad SMS-er sathe exactly mile, tahole
    balance AUTO jog hobe, admin Approve lagbe na. Na mille
    ager moto admin-er kache Approve / Reject request jabe
    (backup, jate customer-er taka na atke).
    SMS ashe apnar phone-er SMS forwarder app theke, bot-er
    POST /sms endpoint-e, secret diye. PIN kokhono bot-ke
    dite hobe na, PIN charai ei system chole.
    Ek TrxID diye dubar balance deoa jabe na (used check ache).
  - Buy VPN: package beche Balance diye kinte parben (balance
    porjapto thakle dam kete jabe, order admin-er kache jabe, admin
    VPN account pathabe). Balance kom thakle age Deposit korte hobe.
  - Buy Proxy: 9Proxy / RapidProxy / 711Proxy / H143Proxy
    package beche VPN-er motoi Balance ba bKash/Nagad diye kena jay.
    Order admin-er kache jabe, admin Proxy details pathabe
    (/sendproxy diye).
  - Admin command: /addbalance <user_id> <taka>  (shudhu admin)
    /exportbalances  (shudhu admin, balance-er backup list)
    /exportusers + /importusers  (shudhu admin, user list backup/restore)
  /broadcast <message>  (shudhu admin, sob user-ke message pathay)
  /updatenotice  (shudhu admin, sob user-ke update message pathay)
  /sendvpn <user_id> <details>  (shudhu admin, customer-ke VPN account pathay)
  /sendproxy <user_id> <details>  (shudhu admin, customer-ke Proxy details pathay)
  /users  (shudhu admin, mot bot user sonkha dekhay)
  /away on | /away off  (shudhu admin, away mode chalu/bondho)
  /admin  (shudhu admin, button diye Admin Panel — VPN/Proxy dam, nam,
    meyad, payment number, minimum deposit, Binance UID, USDT rate sob
    bot-er bhitorei bodlano jay, bot.py-te hat dite hoy na)
  /importproducts  (shudhu admin, Backup .txt file diye products +
    payment settings firiye ana)

Guruttopurno sotorkota (Render FREE) + Turso (ei version):
  Balance / user / order / product-er data age ei bot-er SQLite
  file-e (balance.db) thakto. Render-er free service restart /
  redeploy hole ei file-er data muche jete pare.
  EI VERSION-e Turso (free online database, libsql) jog kora hoyeche:
  Render env-e TURSO_DATABASE_URL + TURSO_AUTH_TOKEN thakle sob data
  Turso-te thakbe — restart/redeploy holeo ar muche jabe na.
  Turso set kora na thakle, ba Turso-te jawa na gele, bot ager moto
  balance.db file-ei cholbe (bot bondho hobe na).
  SOTORKO: shop bot-er jonno ALADA Turso database lagbe (jemon
  sm-shadin-shop). Video bot-er database (video-bot-users) kokhono
  shop bot-e bosabe na — dui bot-er `users` table-er gathon alada,
  ek database-e gele tothyo noshto hobe.
  ARO SOTORKO: Turso khali obosthay suru hoy — purono balance.db-r
  data nije theke Turso-te jabe na. Age /exportusers + /exportbalances
  + Admin Panel-er Backup diye backup niye, Turso chalu korar pore
  /importusers + /importproducts diye firiye anben, ar balance
  /addbalance diye firiye anben. Backup na niye Turso chalu korle
  purono balance 0 dekhabe!

Ei version ta Render-er FREE Web Service-e cholar jonno toiri:
Render Web Service health check-er jonno $PORT-e ekta choto server
khola lage, tai bot-er sathe ekta health server-o cholbe.

Setup (token kokhono ei file-e likhbe na):
  BOT_TOKEN : @BotFather theke pawa token
  ADMIN_ID  : tomar nijer Telegram numeric ID (@userinfobot theke pawa jay)

Run:
  pip install -r requirements.txt
  BOT_TOKEN=... ADMIN_ID=... python bot.py
"""

import asyncio
import hashlib
import hmac
import html
import json
import logging
import os
import re
import secrets
import sqlite3

try:
    import libsql
except ImportError:  # Turso na thakle ager moto SQLite file-e cholbe
    libsql = None
import string
import urllib.parse
import urllib.request
import threading
import time
from io import BytesIO
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    Update,
)
from telegram.ext import (
    ApplicationBuilder,
    ApplicationHandlerStop,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
ADMIN_ID = os.environ.get("ADMIN_ID", "")
# SMS AutoPay secret: Render env-e set korte hobe, code-e kokhono likhbe na.
# SMS forwarder app ei secret pathabe, na mille /sms request reject hobe.
# Secret na thakle /sms bondho thakbe, auto-match cholbe na.
SMS_SECRET = os.environ.get("SMS_SECRET", "")
DB_PATH = os.environ.get("DB_PATH", "balance.db")
# Turso (free online database) — video bot-er moto eki poddhoti:
# TURSO_DATABASE_URL + TURSO_AUTH_TOKEN thakle data Turso-te thakbe,
# na thakle ager moto balance.db file-ei cholbe. Video bot-er database
# (video-bot-users) ekhane kokhono bosabe na — shop-er jonno alada
# database lagbe (jemon sm-shadin-shop).
TURSO_DATABASE_URL = os.environ.get("TURSO_DATABASE_URL", "")
TURSO_AUTH_TOKEN = os.environ.get("TURSO_AUTH_TOKEN", "")
# Turso-te ekbar jawa na gele (bhul URL/token ba net somossa)
# baki somoytay file-e cholbe — bot bondho hobe na. Kintu mone rakhben:
# fallback somoye lekha data file-e jabe, Turso-te na; tai /stats-e
# songrokkhon-er line-ta dekhe niben.
_turso_unreachable = False
_turso_unreachable_at = 0.0
TURSO_RETRY_SECONDS = 60

BOT_USERNAME = "sm_shadin_shop_bot"
PAYMENT_NUMBER = "01879173170"
# Binance Pay (manual deposit, 2026-11-24, user-er deoa UID + rate):
# Deposit-er prothom message-ei UID dekhano hoy, bKash/Nagad number-er niche.
# Customer doshomik poriman likhle (jemon 0.20) seta USDT dhora hoy,
# minimum 0.20 USDT; 1 USDT = ৳125 hisebe BDT balance-e jog hoy (admin
# approve korle). Kono auto-credit nei — Binance personal UID transfer-er
# kono SMS/webhook nei, tai SMS AutoPay ekhane cholbe na; admin Binance
# app-e Order ID dekhe verify korbe.
BINANCE_UID = "1204191349"
# Binance Pay auto-verify (2026-12-24): Render env-e BINANCE_API_KEY +
# BINANCE_API_SECRET thakle customer-er Order ID Binance API diye check
# hobe. Real Order ID + exact USDT amount mille balance AUTO jog hobe;
# na mille sorasori REJECT hobe, manual request admin-er kache jabe na.
# API key obosshoi READ-ONLY hote hobe (withdraw/spot off). Secret
# kokhono code-e ba chat-e likhbe na, shudhu Render env-e thakbe.
# Key set na thakle ager moto manual Approve/Reject cholbe.
BINANCE_API_KEY = os.environ.get("BINANCE_API_KEY", "").strip()
BINANCE_API_SECRET = os.environ.get("BINANCE_API_SECRET", "").strip()
USDT_TO_BDT = 125
ORDER_LINK = "https://t.me/BestservicSM"
CHANNEL_LINK = "https://t.me/socialmarketing22"
# Force-join channel (2026-10-28, user-er deoa channel):
# Bot-e dhukar age ei channel-e join korte hobe, tarpor Verify Access.
# BOT KE EI CHANNEL-E ADMIN BANATE HOBE, na hole Telegram bot-ke
# getChatMember diye join check korte dibe na, ar sob user atke jabe.
FORCE_JOIN_CHANNEL = "@smshadinproxy"
FORCE_JOIN_LINK = "https://t.me/smshadinproxy"

# (VPN name, duration, price in BDT)
# Screenshot-er dam-er upor protitite ৳10 jog kora (2026-11-01):
# Screenshot: 10, 6, 6, 6, 10, 10, 10, 40, 100, 40 -> +10 = 20, 16, 16, 16, 20, 20, 20, 50, 110, 50
PACKAGES = [
    ("Nord VPN", "7 din", 20),
    ("Express VPN", "3 din", 16),
    ("CyberGhost VPN", "3 din", 16),
    ("PIA VPN", "3 din", 16),
    ("Surfshark VPN", "7 din", 20),
    ("IPVanish VPN", "7 din", 20),
    ("HMA VPN", "7 din", 20),
    ("Proton VPN", "14 din", 50),
    ("Nord VPN", "30 din", 110),
    ("HMA VPN", "30 din", 50),
]

# Proxy package: (name, duration, price in BDT)
# Screenshot-er dam-er upor protitite ৳10 jog kora hoyeche.
# Jemon: 9Proxy 10 IP 49 -> 59, 9Proxy 100 MB 15 -> 25, ityadi.
# Stock sonkha bot-e dekhano hoyni, karon bot stock auto komay na.
PROXIES = [
    ("10 IP (9Proxy)", "TK", 59),
    ("100 MB (9Proxy)", "TK", 25),
    ("200 MB (9Proxy)", "TK", 35),
    ("100 MB (RapidProxy)", "TK", 25),
    ("200 MB (RapidProxy)", "TK", 35),
    ("100 MB (711Proxy)", "TK", 25),
    ("200 MB (711Proxy)", "TK", 35),
    ("100 MB (H143Proxy)", "TK", 5),
    ("200 MB (H143Proxy)", "TK", 10),
    ("500 MB (H143Proxy)", "TK", 20),
    ("1 GB (H143Proxy)", "TK", 40),
]

WAITING_PAYMENT = "waiting_payment"
WAITING_PROXY_PAYMENT = "waiting_proxy_payment"
WAITING_DEPOSIT_AMOUNT = "waiting_deposit_amount"
WAITING_DEPOSIT_PROOF = "waiting_deposit_proof"
WAITING_SUPPORT = "waiting_support"

MAIN_MENU = ReplyKeyboardMarkup(
    [
        [KeyboardButton("🛒 Buy VPN"), KeyboardButton("🌐 Buy Proxy")],
        [KeyboardButton("💳 Balance"), KeyboardButton("💰 Deposit")],
        [KeyboardButton("🔗 Referral"), KeyboardButton("🎧 Support")],
        [KeyboardButton("📦 আমার অর্ডার")],
    ],
    resize_keyboard=True,
)


def main_menu_for(user_id):
    """Admin-er menu-te extra '⚙️ Admin Panel' button thake, onno sobar menu ager motoi."""
    if is_admin(user_id):
        return ReplyKeyboardMarkup(
            [
                [KeyboardButton("🛒 Buy VPN"), KeyboardButton("🌐 Buy Proxy")],
                [KeyboardButton("💳 Balance"), KeyboardButton("💰 Deposit")],
                [KeyboardButton("🔗 Referral"), KeyboardButton("🎧 Support")],
                [KeyboardButton("📦 আমার অর্ডার"), KeyboardButton("⚙️ Admin Panel")],
            ],
            resize_keyboard=True,
        )
    return MAIN_MENU


# ---------------- একাধিক অ্যাডমিন (২০২৬-১২-১১) ----------------
# সেফটির জন্য শাদিনের দ্বিতীয় আইডিও অ্যাডমিন থাকবে, যাতে একটা
# আইডিতে সমস্যা হলেও আরেকটা দিয়ে বট চালানো যায়।
# - Render env ADMIN_ID-তে কমা দিয়ে একাধিক ID দেওয়া যায়:
#   যেমন "111111,222222" — পুরনো একটা ID-ও আগের মতো চলবে।
#   এরাই "মূল অ্যাডমিন" — শুধু এরাই অ্যাডমিন যোগ/বাদ করতে পারবে,
#   এদের প্যানেল থেকে বাদ দেওয়া যাবে না।
# - অতিরিক্ত অ্যাডমিন অ্যাডমিন প্যানেলের "👥 অ্যাডমিন ম্যানেজ" থেকে
#   numeric ID লিখে যোগ করা যায়; তালিকা ডেটাবেসের settings-এ
#   থাকে, তাই আর ফাইল আপলোড লাগবে না। অতিরিক্ত অ্যাডমিন বাকি
#   সব প্যানেল কাজ পারবে, শুধু অ্যাডমিন তালিকা বদলাতে পারবে না।
# - DB পড়তে সমস্যা হলে env-এর মূল অ্যাডমিন সবসময় কাজ করবে।
_extra_admins_cache = None
_extra_admins_cache_at = 0.0


def _parse_admin_ids(raw):
    ids = []
    for part in re.split(r"[,\s]+", str(raw or "")):
        part = part.strip()
        if not part:
            continue
        try:
            value = int(part)
        except ValueError:
            continue
        if value > 0 and value not in ids:
            ids.append(value)
    return ids


def env_admin_ids():
    """Render env ADMIN_ID-র মূল অ্যাডমিনদের তালিকা।"""
    return _parse_admin_ids(ADMIN_ID)


def admin_id_int():
    ids = env_admin_ids()
    return ids[0] if ids else None


def is_main_admin(user_id):
    try:
        return int(user_id) in env_admin_ids()
    except (TypeError, ValueError):
        return False


def extra_admin_ids(force=False):
    """প্যানেল থেকে যোগ করা অতিরিক্ত অ্যাডমিন (DB settings-এ থাকে)।"""
    global _extra_admins_cache, _extra_admins_cache_at
    now = time.time()
    if (
        not force
        and _extra_admins_cache is not None
        and now - _extra_admins_cache_at < 30
    ):
        return list(_extra_admins_cache)
    try:
        ids = _parse_admin_ids(get_setting("extra_admin_ids", ""))
    except Exception as exc:
        logger.warning("extra_admin_ids porte parini: %s", exc)
        return list(_extra_admins_cache or [])
    _extra_admins_cache = ids
    _extra_admins_cache_at = now
    return list(ids)


def all_admin_ids():
    ids = env_admin_ids()
    for value in extra_admin_ids():
        if value not in ids:
            ids.append(value)
    return ids


def is_admin(user_id):
    try:
        uid = int(user_id)
    except (TypeError, ValueError):
        return False
    if uid in env_admin_ids():
        return True
    return uid in extra_admin_ids()


def add_extra_admin(new_id):
    """অতিরিক্ত অ্যাডমিন যোগ করো। Returns (ok, message)।"""
    global _extra_admins_cache, _extra_admins_cache_at
    try:
        uid = int(new_id)
    except (TypeError, ValueError):
        return False, "❌ এটা ঠিক numeric ID মনে হচ্ছে না। শুধু সংখ্যার ID লিখুন।"
    if uid <= 0:
        return False, "❌ এটা ঠিক numeric ID মনে হচ্ছে না। শুধু সংখ্যার ID লিখুন।"
    if uid in env_admin_ids():
        return False, "ℹ️ এই ID আগেই মূল অ্যাডমিন (Render env-এ আছে)।"
    extras = extra_admin_ids(force=True)
    if uid in extras:
        return False, "ℹ️ এই ID আগেই অতিরিক্ত অ্যাডমিন তালিকায় আছে।"
    extras.append(uid)
    set_setting("extra_admin_ids", ",".join(str(x) for x in extras))
    _extra_admins_cache = extras
    _extra_admins_cache_at = time.time()
    return True, f"✅ নতুন অ্যাডমিন যোগ হয়েছে: {uid}"


def remove_extra_admin(remove_id):
    """অতিরিক্ত অ্যাডমিন বাদ দাও। মূল অ্যাডমিন বাদ দেওয়া যায় না।"""
    global _extra_admins_cache, _extra_admins_cache_at
    try:
        uid = int(remove_id)
    except (TypeError, ValueError):
        return False, "❌ এটা ঠিক numeric ID মনে হচ্ছে না।"
    if uid in env_admin_ids():
        return False, "❌ মূল অ্যাডমিনকে প্যানেল থেকে বাদ দেওয়া যাবে না।"
    extras = extra_admin_ids(force=True)
    if uid not in extras:
        return False, "ℹ️ এই ID অতিরিক্ত অ্যাডমিন তালিকায় নেই।"
    extras = [x for x in extras if x != uid]
    set_setting("extra_admin_ids", ",".join(str(x) for x in extras))
    _extra_admins_cache = extras
    _extra_admins_cache_at = time.time()
    return True, f"✅ অ্যাডমিন বাদ দেওয়া হয়েছে: {uid}"


def admins_list_text():
    lines = ["👥 অ্যাডমিন ম্যানেজ\n", "মূল অ্যাডমিন (Render env — বাদ দেওয়া যাবে না):"]
    mains = env_admin_ids()
    if mains:
        lines += [f"• {x}" for x in mains]
    else:
        lines.append("• (env-এ ADMIN_ID বসানো নেই)")
    lines.append("\nঅতিরিক্ত অ্যাডমিন (প্যানেল থেকে যোগ করা):")
    extras = extra_admin_ids(force=True)
    if extras:
        lines += [f"• {x}" for x in extras]
    else:
        lines.append("• এখনো কেউ নেই")
    lines.append(
        "\nদ্বিতীয় আইডি যোগ করতে ওই আইডি থেকে @userinfobot-এ "
        "/start দিয়ে numeric ID নিন, তারপর নিচের বাটনে চাপ দিয়ে ID লিখুন।"
    )
    return "\n".join(lines)


# ---------------- Database ----------------

def _ensure_shop_tables(conn):
    """Fallback file-e table na thakle baniye nao, bot jeno na vange."""
    for ddl in (
        "CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, username TEXT, first_name TEXT, balance INTEGER NOT NULL DEFAULT 0)",
        "CREATE TABLE IF NOT EXISTS deposits (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, username TEXT, amount INTEGER, trxid TEXT, status TEXT DEFAULT 'pending', created_at TEXT DEFAULT CURRENT_TIMESTAMP)",
        "CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)",
        "CREATE TABLE IF NOT EXISTS sms_payments (trxid TEXT PRIMARY KEY, amount INTEGER, used INTEGER NOT NULL DEFAULT 0, received_at TEXT DEFAULT CURRENT_TIMESTAMP)",
        "CREATE TABLE IF NOT EXISTS orders (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, kind TEXT, name TEXT, duration TEXT, price INTEGER, pay_method TEXT, status TEXT DEFAULT 'done', created_at TEXT DEFAULT CURRENT_TIMESTAMP)",
        "CREATE TABLE IF NOT EXISTS products (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, name TEXT, duration TEXT, price INTEGER, active INTEGER NOT NULL DEFAULT 1, sort_order INTEGER NOT NULL DEFAULT 0)",
    ):
        conn.execute(ddl)
    conn.commit()


def _open_conn():
    """Database connection dao — Turso thakle Turso, na thakle SQLite file.

    TURSO_DATABASE_URL + TURSO_AUTH_TOKEN set kora thakle online
    database-e jay — Render restart holeo data thake. Na thakle ager
    moto balance.db file-e jay. Turso-te jawa na gele bot bondho na
    hoye apatoto file-e chole, ar /stats-e seta dekhiye dey.
    """
    global _turso_unreachable, _turso_unreachable_at
    if (
        _turso_unreachable
        and time.time() - _turso_unreachable_at >= TURSO_RETRY_SECONDS
    ):
        _turso_unreachable = False
    if TURSO_DATABASE_URL and libsql is not None and not _turso_unreachable:
        try:
            conn = libsql.connect(
                TURSO_DATABASE_URL, auth_token=TURSO_AUTH_TOKEN or ""
            )
            conn.execute("SELECT 1").fetchone()
            return conn
        except Exception as exc:
            _turso_unreachable = True
            _turso_unreachable_at = time.time()
            logger.warning("Turso-te jawa jayni (%s) — apatoto file-e cholche", exc)
    conn = sqlite3.connect(DB_PATH)
    _ensure_shop_tables(conn)
    return conn


_shared_conn = None
_shared_lock = threading.Lock()


class _SharedConn:
    """Sthayi connection-er morok: close() no-op, tai purono code nirapod."""

    def _run(self, method, sql, params):
        conn = _get_shared()
        try:
            return getattr(conn, method)(sql) if params is None else getattr(conn, method)(sql, params)
        except Exception as exc:
            text = str(exc).lower()
            if "no such table" in text:
                _ensure_shop_tables(conn)
                return getattr(conn, method)(sql) if params is None else getattr(conn, method)(sql, params)
            if any(k in text for k in ("hrana", "stream not found", "404", "502", "connection closed", "closed", "unreachable", "timed out", "timeout")):
                # Purono Turso connection more geche — fele diye notun
                # connection-e ekbar abar chesta koro, bot chup thakbe na.
                logger.warning("DB connection hariye geche (%s) — abar connect korchi", exc)
                _drop_shared()
                conn = _get_shared()
                return getattr(conn, method)(sql) if params is None else getattr(conn, method)(sql, params)
            raise

    def execute(self, sql, params=None):
        with _shared_lock:
            return self._run("execute", sql, params)

    def executemany(self, sql, params):
        with _shared_lock:
            return self._run("executemany", sql, params)

    def commit(self):
        with _shared_lock:
            try:
                _get_shared().commit()
            except Exception as exc:
                logger.warning("DB commit failed (%s)", exc)
                _drop_shared()

    def close(self):
        pass


def _get_shared():
    global _shared_conn
    if (
        _shared_conn is not None
        and _turso_unreachable
        and time.time() - _turso_unreachable_at >= TURSO_RETRY_SECONDS
    ):
        _drop_shared()  # Turso fire eseche kina abar try hobe
    if _shared_conn is None:
        _shared_conn = _open_conn()
    return _shared_conn


def _drop_shared():
    global _shared_conn
    if _shared_conn is not None:
        try:
            _shared_conn.close()
        except Exception:
            pass
    _shared_conn = None


def get_conn():
    """Sthayi connection dao — protibar notun Turso connect noy (speed)."""
    return _SharedConn()


def db_storage_label():
    """Data kothay thakche, /stats-e dekhanor jonno."""
    if TURSO_DATABASE_URL and libsql is not None:
        if _turso_unreachable:
            return "⚠️ Turso-te jawa jayni, apatoto file-e cholche"
        return "Turso (স্থায়ী ✅)"
    if TURSO_DATABASE_URL and libsql is None:
        return "⚠️ Turso set kora, kintu libsql install hoyni"
    return "অস্থায়ী ফাইল ⚠️ (restart-e muche jete pare)"


def init_db():
    conn = get_conn()
    conn.execute(
        "CREATE TABLE IF NOT EXISTS users ("
        "user_id INTEGER PRIMARY KEY, "
        "username TEXT, "
        "first_name TEXT, "
        "balance INTEGER NOT NULL DEFAULT 0)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS deposits ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "user_id INTEGER, "
        "username TEXT, "
        "amount INTEGER, "
        "trxid TEXT, "
        "status TEXT DEFAULT 'pending', "
        "created_at TEXT DEFAULT CURRENT_TIMESTAMP)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS settings ("
        "key TEXT PRIMARY KEY, "
        "value TEXT)"
    )
    # SMS AutoPay: forwarder app theke asa bKash/Nagad SMS-er record.
    # trxid PRIMARY KEY + used flag diye ek TrxID dubar credit atkay.
    # Sender phone number ekhane save kora hoy na, shudhu TrxID + amount.
    conn.execute(
        "CREATE TABLE IF NOT EXISTS sms_payments ("
        "trxid TEXT PRIMARY KEY, "
        "amount INTEGER, "
        "used INTEGER NOT NULL DEFAULT 0, "
        "received_at TEXT DEFAULT CURRENT_TIMESTAMP)"
    )
    # Referral + orders: purono DB-teo column/table na thakle jog hobe.
    _cols = [r[1] for r in conn.execute("PRAGMA table_info(users)").fetchall()]
    for _col, _ddl in (
        ("referred_by", "INTEGER"),
        ("ref_orders_total", "INTEGER NOT NULL DEFAULT 0"),
        ("ref_bonus_paid", "INTEGER NOT NULL DEFAULT 0"),
    ):
        if _col not in _cols:
            conn.execute(f"ALTER TABLE users ADD COLUMN {_col} {_ddl}")
    # Binance Pay deposit: purono DB-te method column na thakle jog hobe.
    _dep_cols = [r[1] for r in conn.execute("PRAGMA table_info(deposits)").fetchall()]
    if "method" not in _dep_cols:
        conn.execute("ALTER TABLE deposits ADD COLUMN method TEXT DEFAULT 'bkash'")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS orders ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "user_id INTEGER, "
        "kind TEXT, "
        "name TEXT, "
        "duration TEXT, "
        "price INTEGER, "
        "pay_method TEXT, "
        "status TEXT DEFAULT 'done', "
        "created_at TEXT DEFAULT CURRENT_TIMESTAMP)"
    )
    # Admin Panel-er products: VPN / Proxy dam, nam, meyad ekhan theke bodlano jay.
    # active=0 mane muche fela (soft delete) — purono order-er copy alada
    # thake, tai order-er kono khoti hoy na.
    conn.execute(
        "CREATE TABLE IF NOT EXISTS products ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "kind TEXT, "
        "name TEXT, "
        "duration TEXT, "
        "price INTEGER, "
        "active INTEGER NOT NULL DEFAULT 1, "
        "sort_order INTEGER NOT NULL DEFAULT 0)"
    )
    conn.commit()
    seed_products_if_empty()
    conn.close()


def parse_sms_payment(text, trxid_hint="", amount_hint=0):
    """bKash/Nagad SMS text theke TrxID + amount ber korun.

    Returns (trxid, amount) ba (None, 0) jodi na paoa jay.
    PIN ba password kokhono ekhane asbe na, shudhu SMS-er TrxID/amount.
    """
    if not text:
        return (trxid_hint.upper() if trxid_hint else None, int(amount_hint or 0))
    upper = text.upper()
    trxid = None
    m = re.search(r"TRX\s*ID\s*[:\-]?\s*([A-Z0-9]{8,12})", upper)
    if m:
        trxid = m.group(1)
    elif trxid_hint:
        trxid = trxid_hint.upper()
    amount = 0
    m2 = re.search(r"TK\.?\s*([\d,]+(?:\.\d+)?)", upper)
    if m2:
        try:
            amount = int(round(float(m2.group(1).replace(",", ""))))
        except ValueError:
            amount = 0
    if not amount and amount_hint:
        amount = int(amount_hint)
    return (trxid, amount)


def save_sms_payment(trxid, amount):
    if not trxid or not amount:
        return False
    conn = get_conn()
    conn.execute(
        "INSERT OR IGNORE INTO sms_payments (trxid, amount, used)"
        " VALUES (?, ?, 0)",
        (trxid.upper(), int(amount)),
    )
    conn.commit()
    conn.close()
    return True


def find_unused_sms(trxid, amount):
    """TrxID + amount exactly mile, ekhono bebohar hoyni, amon SMS khujun."""
    conn = get_conn()
    row = conn.execute(
        "SELECT trxid, amount FROM sms_payments "
        "WHERE trxid = ? AND amount = ? AND used = 0",
        (trxid.upper(), int(amount)),
    ).fetchone()
    conn.close()
    return row is not None


def mark_sms_used(trxid):
    conn = get_conn()
    conn.execute(
        "UPDATE sms_payments SET used = 1 WHERE trxid = ?", (trxid.upper(),)
    )
    conn.commit()
    conn.close()


def is_trxid_already_credited(trxid):
    """Ei TrxID diye age balance deoa hoyeche kina (auto ba manual)."""
    if not trxid:
        return False
    conn = get_conn()
    row = conn.execute(
        "SELECT id FROM deposits WHERE UPPER(trxid) = ? "
        "AND status IN ('approved', 'auto_approved')",
        (trxid.upper(),),
    ).fetchone()
    conn.close()
    return row is not None


def _norm_binance_id(value):
    """Order ID tulonar jonno sajano: M_ prefix thakleo na thakleo mile."""
    text = str(value or "").strip().upper().replace(" ", "")
    if text.startswith("M_"):
        text = text[2:]
    return text


def _binance_tx_matches(tx, order_id, usdt_cents):
    """Ekta Binance Pay transaction customer-er Order ID + exact USDT
    amount-er sathe mile kina. Shudhu incoming (amount > 0) USDT."""
    try:
        amount = float(tx.get("amount", 0))
    except (TypeError, ValueError):
        return False
    if amount <= 0:
        return False
    if str(tx.get("currency", "")).upper() != "USDT":
        return False
    if int(round(amount * 100)) != int(usdt_cents):
        return False
    wanted = _norm_binance_id(order_id)
    if not wanted:
        return False
    for key in ("transactionId", "orderId", "id", "merchantTradeNo"):
        if tx.get(key) and _norm_binance_id(tx.get(key)) == wanted:
            return True
    return False


def verify_binance_pay(order_id, usdt_cents):
    """Binance Pay history API diye Order ID verify korun.
    Returns (matched: bool, reason: str). Reason: matched / not_found /
    api_not_set / api_error. Secret kokhono log-e jabe na."""
    if not BINANCE_API_KEY or not BINANCE_API_SECRET:
        return (False, "api_not_set")
    try:
        # Server time niye timestamp sajano, clock ulta-palta holeo cholbe.
        with urllib.request.urlopen(
            "https://api.binance.com/api/v3/time", timeout=10
        ) as resp:
            server_ms = int(json.loads(resp.read().decode())["serverTime"])
    except Exception:
        server_ms = int(time.time() * 1000)
    params = {
        "startTime": server_ms - 30 * 24 * 60 * 60 * 1000,
        "endTime": server_ms,
        "limit": 100,
        "recvWindow": 10000,
        "timestamp": server_ms,
    }
    query = urllib.parse.urlencode(params)
    signature = hmac.new(
        BINANCE_API_SECRET.encode(), query.encode(), hashlib.sha256
    ).hexdigest()
    url = (
        "https://api.binance.com/sapi/v1/pay/transactions?"
        + query + "&signature=" + signature
    )
    req = urllib.request.Request(url, headers={"X-MBX-APIKEY": BINANCE_API_KEY})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            payload = json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        # Binance error code-ta rekhe deoa holo, jate karon bujha jay
        # (jemon -1022 = secret bhul/ulta, -2015 = key/IP/permission).
        # Code chara ar kichu log-e jabe na, secret kokhono na.
        err_code = ""
        try:
            err_code = str(json.loads(exc.read().decode()).get("code", ""))
        except Exception:
            pass
        logger.warning("Binance Pay verify API error code: %s", err_code or exc.code)
        return (False, f"api_error:{err_code or exc.code}")
    except Exception as exc:
        logger.warning("Binance Pay verify API error: %s", type(exc).__name__)
        return (False, "api_error")
    rows = payload.get("data") or []
    for tx in rows:
        if isinstance(tx, dict) and _binance_tx_matches(tx, order_id, usdt_cents):
            return (True, "matched")
    return (False, "not_found")


def auto_approve_pending_deposit(trxid, amount):
    """SMS pore asle pending deposit auto-approve korun (timing race-er fix).
    Shudhu prothom pending deposit-ti credit hobe, duplicate pending gulo
    manual review-er jonno thakbe, jate ek payment-e dubar balance na jay.
    Returns (user_id, new_balance) ba None."""
    if not find_unused_sms(trxid, amount):
        return None
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT id, user_id FROM deposits "
            "WHERE UPPER(trxid) = ? AND amount = ? AND status = 'pending' "
            "ORDER BY id ASC LIMIT 1",
            (trxid.upper(), int(amount)),
        ).fetchone()
        if not row:
            return None
        dep_id, user_id = row
        dup = conn.execute(
            "SELECT id FROM deposits WHERE UPPER(trxid) = ? "
            "AND status IN ('approved', 'auto_approved') AND id != ?",
            (trxid.upper(), dep_id),
        ).fetchone()
        if dup:
            return None
        conn.execute(
            "UPDATE deposits SET status = 'auto_approved' WHERE id = ?", (dep_id,)
        )
        conn.execute(
            "UPDATE sms_payments SET used = 1 WHERE trxid = ?", (trxid.upper(),)
        )
        conn.execute(
            "INSERT OR IGNORE INTO users (user_id, balance) VALUES (?, 0)",
            (user_id,),
        )
        conn.execute(
            "UPDATE users SET balance = MAX(balance + ?, 0) WHERE user_id = ?",
            (int(amount), user_id),
        )
        bal = conn.execute(
            "SELECT balance FROM users WHERE user_id = ?", (user_id,)
        ).fetchone()
        conn.commit()
        return (user_id, bal[0] if bal else int(amount))
    finally:
        conn.close()


def tg_send(chat_id, text):
    """Health server thread theke Telegram Bot API diye message pathan.
    Async loop lage na, tai /sms thread thekeo call kora jay."""
    if not BOT_TOKEN or not chat_id:
        return
    try:
        import urllib.request as _req

        data = json.dumps({"chat_id": chat_id, "text": text}).encode()
        req = _req.Request(
            "https://api.telegram.org/bot" + BOT_TOKEN + "/sendMessage",
            data=data,
            headers={"Content-Type": "application/json"},
        )
        _req.urlopen(req, timeout=10).read()
    except Exception as exc:
        logger.warning("tg_send failed: %s", exc)


async def notify_admins(bot, text=None, photo=None, caption=None,
                        reply_markup=None, parse_mode=None):
    """Sob admin-er kache pathao — ekjon fail korle bakira pabe."""
    sent = 0
    for admin_id in all_admin_ids():
        try:
            if photo is not None:
                await bot.send_photo(
                    chat_id=admin_id, photo=photo, caption=caption,
                    reply_markup=reply_markup, parse_mode=parse_mode,
                )
            else:
                await bot.send_message(
                    chat_id=admin_id, text=text,
                    reply_markup=reply_markup, parse_mode=parse_mode,
                )
            sent += 1
        except Exception as exc:
            logger.warning("Admin %s-ke notify korte parini: %s", admin_id, exc)
    return sent


def tg_send_admins(text):
    """SMS thread theke sob admin-ke pathao."""
    for admin_id in all_admin_ids():
        tg_send(admin_id, text)


_ensure_user_cache = {}


def ensure_user(user):
    # Protibar tap-e Turso-te lekha slow kore — 10 minute cache.
    now = time.time()
    if now - _ensure_user_cache.get(user.id, 0) < 600:
        return
    _ensure_user_cache[user.id] = now
    conn = get_conn()
    conn.execute(
        "INSERT OR IGNORE INTO users (user_id, username, first_name, balance)"
        " VALUES (?, ?, ?, 0)",
        (user.id, user.username or "", user.full_name),
    )
    conn.execute(
        "UPDATE users SET username = ?, first_name = ? WHERE user_id = ?",
        (user.username or "", user.full_name, user.id),
    )
    conn.commit()
    conn.close()


def get_balance(user_id):
    conn = get_conn()
    row = conn.execute(
        "SELECT balance FROM users WHERE user_id = ?", (user_id,)
    ).fetchone()
    conn.close()
    return row[0] if row else 0


def add_balance(user_id, amount):
    """Balance-e amount jog korun (negative hole katbe, 0-er niche jabe na)."""
    conn = get_conn()
    conn.execute(
        "INSERT OR IGNORE INTO users (user_id, balance) VALUES (?, 0)",
        (user_id,),
    )
    conn.execute(
        "UPDATE users SET balance = MAX(balance + ?, 0) WHERE user_id = ?",
        (amount, user_id),
    )
    row = conn.execute(
        "SELECT balance FROM users WHERE user_id = ?", (user_id,)
    ).fetchone()
    conn.commit()
    conn.close()
    return row[0] if row else 0


def set_referrer(user_id, referrer_id):
    """Notun user referral link diye asle, sudhu prothombar referrer set korun."""
    try:
        referrer_id = int(referrer_id)
    except (TypeError, ValueError):
        return
    if referrer_id == user_id:
        return
    conn = get_conn()
    conn.execute(
        "INSERT OR IGNORE INTO users (user_id, balance) VALUES (?, 0)",
        (referrer_id,),
    )
    conn.execute(
        "UPDATE users SET referred_by = ? WHERE user_id = ? AND referred_by IS NULL",
        (referrer_id, user_id),
    )
    conn.commit()
    conn.close()


def get_referral_stats(user_id):
    conn = get_conn()
    row = conn.execute(
        "SELECT COUNT(*) FROM users WHERE referred_by = ?", (user_id,)
    ).fetchone()
    referred_count = row[0] if row else 0
    row = conn.execute(
        "SELECT ref_orders_total, ref_bonus_paid FROM users WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    conn.close()
    total_orders = row[0] if row else 0
    bonus_paid = row[1] if row else 0
    return referred_count, total_orders, bonus_paid


def record_referral_order(buyer_id):
    """Balance order hole referrer-er count baran. 10 order porpor ৳5 bonus due hole True."""
    conn = get_conn()
    row = conn.execute(
        "SELECT referred_by FROM users WHERE user_id = ?", (buyer_id,)
    ).fetchone()
    if not row or not row[0]:
        conn.close()
        return None
    referrer_id = row[0]
    conn.execute(
        "UPDATE users SET ref_orders_total = ref_orders_total + 1 WHERE user_id = ?",
        (referrer_id,),
    )
    row = conn.execute(
        "SELECT ref_orders_total FROM users WHERE user_id = ?", (referrer_id,)
    ).fetchone()
    total = row[0] if row else 0
    bonus_due = (total > 0 and total % 10 == 0)
    if bonus_due:
        conn.execute(
            "UPDATE users SET ref_bonus_paid = ref_bonus_paid + 1 WHERE user_id = ?",
            (referrer_id,),
        )
    conn.commit()
    conn.close()
    return (referrer_id, total, bonus_due)


def record_order(user_id, kind, name, duration, price, pay_method, status="done"):
    conn = get_conn()
    conn.execute(
        "INSERT INTO orders (user_id, kind, name, duration, price, pay_method, status)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        (user_id, kind, name, duration, price, pay_method, status),
    )
    conn.commit()
    conn.close()


def get_user_orders(user_id, limit=10):
    conn = get_conn()
    rows = conn.execute(
        "SELECT kind, name, duration, price, pay_method, status, created_at"
        " FROM orders WHERE user_id = ? ORDER BY id DESC LIMIT ?",
        (user_id, limit),
    ).fetchall()
    conn.close()
    return rows


def get_user_deposits(user_id, limit=5):
    conn = get_conn()
    rows = conn.execute(
        "SELECT amount, trxid, status, created_at FROM deposits"
        " WHERE user_id = ? ORDER BY id DESC LIMIT ?",
        (user_id, limit),
    ).fetchall()
    conn.close()
    return rows


def create_deposit(user_id, username, amount, trxid, method="bkash"):
    conn = get_conn()
    cur = conn.execute(
        "INSERT INTO deposits (user_id, username, amount, trxid, status, method)"
        " VALUES (?, ?, ?, ?, 'pending', ?)",
        (user_id, username or "", amount, trxid, method),
    )
    dep_id = cur.lastrowid
    conn.commit()
    conn.close()
    return dep_id


def get_deposit(dep_id):
    conn = get_conn()
    row = conn.execute(
        "SELECT user_id, amount, status FROM deposits WHERE id = ?",
        (dep_id,),
    ).fetchone()
    conn.close()
    return row


def set_deposit_status(dep_id, status):
    conn = get_conn()
    conn.execute(
        "UPDATE deposits SET status = ? WHERE id = ?", (status, dep_id)
    )
    conn.commit()
    conn.close()


def get_all_user_ids():
    conn = get_conn()
    rows = conn.execute("SELECT user_id FROM users").fetchall()
    conn.close()
    return [row[0] for row in rows]


def get_user_count():
    conn = get_conn()
    row = conn.execute("SELECT COUNT(*) FROM users").fetchone()
    conn.close()
    return row[0] if row else 0


_settings_cache = {}


def get_setting(key, default=""):
    now = time.time()
    cached = _settings_cache.get(key)
    if cached and now - cached[1] < 30:
        return cached[0] if cached[0] is not None else default
    conn = get_conn()
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    conn.close()
    value = row[0] if row else None
    _settings_cache[key] = (value, now)
    return value if value is not None else default


def set_setting(key, value):
    _settings_cache[key] = (value, time.time())
    conn = get_conn()
    conn.execute(
        "INSERT INTO settings (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )
    conn.commit()
    conn.close()


# ---------------- Products (Admin Panel theke bodlano jay) ----------------
# PACKAGES / PROXIES list ekhon shudhu seed default — prothombar DB khali
# thakle ekhan theke products table-e bosano hoy. Tarpor sob kichu DB thekei pore.

def seed_products_if_empty():
    conn = get_conn()
    row = conn.execute("SELECT COUNT(*) FROM products").fetchone()
    if row and row[0] == 0:
        items = []
        for i, (name, duration, price) in enumerate(PACKAGES):
            items.append(("vpn", name, duration, price, i))
        for j, (name, duration, price) in enumerate(PROXIES):
            items.append(("proxy", name, duration, price, j))
        conn.executemany(
            "INSERT INTO products (kind, name, duration, price, sort_order)"
            " VALUES (?, ?, ?, ?, ?)",
            items,
        )
        conn.commit()
    conn.close()


_products_cache = {}


def get_products(kind):
    """Chalu (active) product-er list: [(id, name, duration, price), ...]."""
    now = time.time()
    cached = _products_cache.get(kind)
    if cached and now - cached[1] < 60:
        return cached[0]
    conn = get_conn()
    rows = conn.execute(
        "SELECT id, name, duration, price FROM products"
        " WHERE kind = ? AND active = 1 ORDER BY sort_order, id",
        (kind,),
    ).fetchall()
    conn.close()
    _products_cache[kind] = (rows, time.time())
    return rows


def get_product(pid):
    """Ekta product: (id, kind, name, duration, price, active) ba None."""
    conn = get_conn()
    row = conn.execute(
        "SELECT id, kind, name, duration, price, active FROM products WHERE id = ?",
        (pid,),
    ).fetchone()
    conn.close()
    return row


def find_product_by_name(kind, name, duration):
    conn = get_conn()
    row = conn.execute(
        "SELECT id, kind, name, duration, price, active FROM products"
        " WHERE kind = ? AND name = ? AND duration = ?",
        (kind, name, duration),
    ).fetchone()
    conn.close()
    return row


def add_product(kind, name, duration, price):
    conn = get_conn()
    row = conn.execute(
        "SELECT COALESCE(MAX(sort_order), -1) + 1 FROM products WHERE kind = ?",
        (kind,),
    ).fetchone()
    cur = conn.execute(
        "INSERT INTO products (kind, name, duration, price, sort_order)"
        " VALUES (?, ?, ?, ?, ?)",
        (kind, name, duration, int(price), row[0]),
    )
    pid = cur.lastrowid
    conn.commit()
    conn.close()
    return pid


def update_product(pid, name=None, duration=None, price=None):
    sets = []
    vals = []
    if name is not None:
        sets.append("name = ?")
        vals.append(name)
    if duration is not None:
        sets.append("duration = ?")
        vals.append(duration)
    if price is not None:
        sets.append("price = ?")
        vals.append(int(price))
    if not sets:
        return
    vals.append(pid)
    conn = get_conn()
    conn.execute(f"UPDATE products SET {', '.join(sets)} WHERE id = ?", vals)
    conn.commit()
    conn.close()


def deactivate_product(pid):
    """Soft delete — row muche fela hoy na, shudhu active=0 hoy."""
    conn = get_conn()
    conn.execute("UPDATE products SET active = 0 WHERE id = ?", (pid,))
    conn.commit()
    conn.close()


def reactivate_product(pid, price=None):
    conn = get_conn()
    if price is not None:
        conn.execute(
            "UPDATE products SET active = 1, price = ? WHERE id = ?",
            (int(price), pid),
        )
    else:
        conn.execute("UPDATE products SET active = 1 WHERE id = ?", (pid,))
    conn.commit()
    conn.close()


# ---------------- Payment settings (Admin Panel theke bodlano jay) ----------------
# settings table-e na thakle purono hardcoded dam-i default hisebe cholbe.

def get_payment_number():
    return get_setting("payment_number", PAYMENT_NUMBER)


def get_min_deposit():
    try:
        return int(get_setting("min_deposit", "20"))
    except (TypeError, ValueError):
        return 20


def get_binance_uid():
    return get_setting("binance_uid", BINANCE_UID)


def get_usdt_rate():
    try:
        return int(get_setting("usdt_rate", str(USDT_TO_BDT)))
    except (TypeError, ValueError):
        return USDT_TO_BDT


def products_backup_text():
    """Backup file-er text — /importproducts diye ei format-ei firano jay."""
    lines = ["SM SHADIN Products Backup", "VPN:"]
    for _pid, name, duration, price in get_products("vpn"):
        lines.append(f"vpn|{name}|{duration}|{price}")
    lines.append("PROXY:")
    for _pid, name, duration, price in get_products("proxy"):
        lines.append(f"proxy|{name}|{duration}|{price}")
    lines.append("PAYMENT:")
    lines.append(f"payment_number|{get_payment_number()}")
    lines.append(f"min_deposit|{get_min_deposit()}")
    lines.append(f"binance_uid|{get_binance_uid()}")
    lines.append(f"usdt_rate|{get_usdt_rate()}")
    return "\n".join(lines) + "\n"


def parse_products_backup(text):
    """Backup text theke (products, settings) ber korun.
    products: [(kind, name, duration, price), ...]
    settings: {"payment_number": ..., "min_deposit": ..., ...}"""
    products = []
    settings = {}
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) == 4 and parts[0] in ("vpn", "proxy"):
            try:
                price = int(parts[3])
            except ValueError:
                continue
            if parts[1] and parts[2] and price > 0:
                products.append((parts[0], parts[1], parts[2], price))
        elif len(parts) == 2 and parts[0] in (
            "payment_number", "min_deposit", "binance_uid", "usdt_rate"
        ):
            settings[parts[0]] = parts[1]
    return products, settings


# ---------------- Health server (Render free) ----------------

def start_health_server():
    """Render free Web Service-er health check-er jonno $PORT-e server kholo.

    GET /  -> health text (keepalive ping er jonno)
    POST /sms -> SMS forwarder app theke SMS record ney.
      Secret chara /sms kokhono accept korbe na, nahole je keu
      vua TrxID pathiye free balance nite parto.
      Body JSON: {"text": "<bKash/Nagad SMS>", "secret": "..."}
      ba header X-Secret, ba ?secret=... . Secret Render env SMS_SECRET.
      Shudhu TrxID + amount save hoy, sender number save hoy na.
    """
    port = int(os.environ.get("PORT", "10000"))

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"SM SHADIN bot is running")

        def do_POST(self):
            try:
                if not self.path.startswith("/sms"):
                    self.send_response(404)
                    self.end_headers()
                    return
                if not SMS_SECRET:
                    self.send_response(503)
                    self.end_headers()
                    self.wfile.write(b"SMS_SECRET not set")
                    return
                length = int(self.headers.get("Content-Length", 0) or 0)
                raw = self.rfile.read(length) if length > 0 else b""
                raw_text = raw.decode("utf-8", "ignore") if raw else ""
                try:
                    data = json.loads(raw_text) if raw_text else {}
                except ValueError:
                    data = {}
                if not isinstance(data, dict):
                    data = {}
                secret = (
                    data.get("secret", "")
                    or self.headers.get("X-Secret", "")
                    or ""
                )
                # ?secret=... query-o allow, forwarder app-e subidhar jonno
                if "secret=" in self.path:
                    import urllib.parse as _up
                    q = _up.urlparse(self.path).query
                    secret = secret or _up.parse_qs(q).get("secret", [""])[0]
                if secret != SMS_SECRET:
                    self.send_response(401)
                    self.end_headers()
                    self.wfile.write(b"unauthorized")
                    return
                text = data.get("text", "") or data.get("message", "") or data.get("sms", "") or data.get("msg", "") or data.get("body", "") or raw_text
                trxid, amount = parse_sms_payment(
                    text,
                    data.get("trxid", ""),
                    data.get("amount", 0),
                )
                if not trxid or not amount:
                    self.send_response(400)
                    self.end_headers()
                    self.wfile.write(b"trxid or amount not found")
                    return
                save_sms_payment(trxid, amount)
                credited = auto_approve_pending_deposit(trxid, amount)
                if credited:
                    cust_id, new_bal = credited
                    tg_send(cust_id, f"✅ Auto Payment সফল! ৳{amount} আপনার ব্যালেন্সে যোগ হয়েছে। বর্তমান ব্যালেন্স: ৳{new_bal}")
                    tg_send_admins( f"🤖 Auto-credited (SMS pore eseche, pending deposit auto-approve)! User ID: {cust_id}, পরিমাণ: ৳{amount}, বর্তমান ব্যালেন্স: ৳{new_bal}")
                logger.info("SMS received trxid=%s amount=%s credited=%s", trxid, amount, bool(credited))
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"ok": True, "trxid": trxid, "amount": amount}).encode())
            except Exception as exc:
                logger.warning("SMS endpoint error: %s", exc)
                try:
                    self.send_response(500)
                    self.end_headers()
                except Exception:
                    pass

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    logger.info("Health server cholche, port: %s", port)


def package_keyboard():
    buttons = []
    for pid, name, duration, price in get_products("vpn"):
        buttons.append([
            InlineKeyboardButton(
                f"{name} - {duration} - ৳{price}", callback_data=f"pkg:{pid}"
            )
        ])
    buttons.append([InlineKeyboardButton("📢 Community Channel", url=CHANNEL_LINK)])
    buttons.append([InlineKeyboardButton("💬 Support", url=ORDER_LINK)])
    return InlineKeyboardMarkup(buttons)


def proxy_keyboard():
    buttons = []
    for pid, name, duration, price in get_products("proxy"):
        buttons.append([
            InlineKeyboardButton(
                f"{name} - {duration} - ৳{price}", callback_data=f"proxy:{pid}"
            )
        ])
    buttons.append([InlineKeyboardButton("📢 Community Channel", url=CHANNEL_LINK)])
    buttons.append([InlineKeyboardButton("💬 Support", url=ORDER_LINK)])
    return InlineKeyboardMarkup(buttons)


def welcome_text():
    return (
        "👋 স্বাগতম! SM SHADIN VPN Shop-এ।\n\n"
        "নিচের মেনু থেকে অপশন বেছে নিন।"
    )


def customer_label(user):
    if user.username:
        return f"{user.full_name} (@{user.username})"
    return user.full_name


def esc(value):
    """HTML-escape a value for use inside an HTML-parsed Telegram message."""
    return html.escape(str(value), quote=False)


def code(value):
    """Wrap ONE copyable value in <code> so tapping it copies just that value."""
    return f"<code>{esc(value)}</code>"


def raw_command_text(update, skip_tokens):
    """Return the raw text after the command and `skip_tokens` leading words.

    Why this exists: context.args splits on ALL whitespace, so
    " ".join(context.args) turns every newline into a space and a
    multi-line admin message arrives as one jumbled paragraph.
    Splitting the original message text instead preserves line breaks.
    Falls back to "" if the message has no such remainder.
    """
    text = update.message.text or ""
    parts = text.split(None, skip_tokens)
    if len(parts) > skip_tokens:
        return parts[-1]
    return ""


# Field labels recognised in admin-typed delivery details. A plain
# "word: value" regex cannot tell a value word from the next label
# ("abc password:" looks like one label), so fields are split on these
# known labels; anything else falls back to a first-colon split.
DELIVERY_LABELS = {
    "username", "user", "email", "password", "pass", "passwd",
    "server", "host", "ip", "port", "expiry", "expire", "expires",
    "duration", "type", "protocol", "country", "location", "config",
    "link", "url", "name", "account", "id", "key", "token", "pin",
    "address", "city", "plan", "package", "service", "domain",
    "proxy", "vpn", "login", "userid", "method",
}


def format_delivery_details(details):
    """Format admin-typed delivery details for tap-to-copy.

    Each "Label: value" field becomes its own line with ONLY the value in
    <code>, so tapping copies just that field (email, password, server,
    IP, port, ...). A line without a recognised label is split on its
    first colon if it has one, otherwise wrapped whole in <code>.
    Values are HTML-escaped, so a value containing & < > cannot break
    the message formatting.
    """
    text = (details or "").strip()
    if not text:
        return ""
    out = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        fields = []  # (label or None, value)
        cur_label = None
        cur_val = []

        def flush():
            if cur_label is not None or cur_val:
                fields.append((cur_label, " ".join(cur_val).strip(" ,;")))

        for tok in line.split():
            stem, sep, rest = tok.partition(":")
            if sep and stem.lower() in DELIVERY_LABELS:
                flush()
                cur_label = stem
                cur_val = [rest] if rest else []
            else:
                cur_val.append(tok)
        flush()
        if not any(label for label, _ in fields):
            # No recognised label: a bare URL stays whole, otherwise
            # first-colon split, else whole line.
            if re.match(r"^[A-Za-z][A-Za-z0-9+.\-]*://", line):
                fields = [(None, line)]
            elif ":" in line:
                label, _, val = line.partition(":")
                if val.strip():
                    fields = [(label.strip(), val.strip())]
                else:
                    fields = [(None, line)]
            else:
                fields = [(None, line)]
        for label, value in fields:
            if label and value:
                out.append(f"{esc(label)}: {code(value)}")
            elif label:
                out.append(esc(label) + ":")
            else:
                out.append(code(value))
    return "\n".join(out)



# ---------------- Force join (channel join + Verify Access) ----------------

_member_cache = {}


async def is_channel_member(bot, user_id):
    """True = joined, False = not joined, None = check kora jayni (bot admin na / channel vul)."""
    now = time.time()
    cached = _member_cache.get(user_id)
    if cached and cached[0] is True and now - cached[1] < 600:
        return True
    try:
        member = await bot.get_chat_member(chat_id=FORCE_JOIN_CHANNEL, user_id=user_id)
        result = member.status in ("member", "administrator", "creator", "restricted")
        _member_cache[user_id] = (result, time.time())
        return result
    except Exception as e:
        logger.warning(f"Force-join check failed for {user_id}: {e}")
        return None


def force_join_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📢 Join Now", url=FORCE_JOIN_LINK)],
        [InlineKeyboardButton("Verify Access", callback_data="verify_join")],
    ])


def force_join_text():
    # Screenshot-er lekha hubuhu, shobdo bodlano hoyni.
    # VIP badge-ta Telegram-er custom icon, text hisebe copy kora jay na,
    # tai header-e shudhu lekha-tai rakha hoyeche. Channel-er link
    # Join Now button-e ache, message-er modhye alada link deoa hoyni,
    # screenshot-eo message-er modhye link chilo na.
    return (
        "<b>ACCESS RESTRICTED</b>\n"
        "—————————————————\n\n"
        "👥 প্রিয় ইউজার, আমাদের বটের সম্পূর্ণ সার্ভিস এবং সিকিউর ট্রানজেকশন "
        "উপভোগ করতে আমাদের অফিসিয়াল কমিউনিটিতে যুক্ত হওয়া বাধ্যতামূলক।\n\n"
        "<b>📢 নিচের চ্যানেলগুলোতে জয়েন করে আপনার এক্সেস আনলক করুন:</b>\n\n"
        "—————————————————\n\n"
        "📌 জয়েন করা সম্পন্ন হলে নিচের '<b><u>Verify Access</u></b>' বাটনে ক্লিক করুন।"
    )


async def check_force_join(message, bot, user_id):
    """Menu/message handler-er jonno: allowed hole True, gate dekhale False."""
    if is_admin(user_id):
        return True
    member = await is_channel_member(bot, user_id)
    if member is True:
        return True
    if member is None:
        await message.reply_text(
            "⚠️ ভেরিফাই চেক করা যাচ্ছে না। বটকে চ্যানেলে অ্যাডমিন করা আছে কিনা দেখুন।\n"
            f"চ্যানেল: {FORCE_JOIN_LINK}\n"
            f"সরাসরি যোগাযোগ: {ORDER_LINK}"
        )
        return False
    await message.reply_text(force_join_text(), reply_markup=force_join_keyboard(), parse_mode="HTML")
    return False


async def verify_join_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    if is_admin(user_id):
        await query.message.reply_text(welcome_text(), reply_markup=main_menu_for(user_id))
        return
    member = await is_channel_member(context.bot, user_id)
    if member is True:
        await query.message.reply_text(
            "✅ ভেরিফাই সফল! আপনি চ্যানেলে জয়েন করেছেন।\n\n" + welcome_text(),
            reply_markup=main_menu_for(user_id),
        )
    elif member is None:
        await query.message.reply_text(
            "⚠️ ভেরিফাই চেক করা যাচ্ছে না। বটকে চ্যানেলে অ্যাডমিন করা আছে কিনা দেখুন।\n"
            f"চ্যানেল: {FORCE_JOIN_LINK}\n"
            f"সরাসরি যোগাযোগ: {ORDER_LINK}"
        )
    else:
        await query.answer(
            "❌ আপনি এখনো জয়েন করেননি। প্রথমে Join Now দিয়ে চ্যানেলে জয়েন করুন, তারপর Verify Access চাপুন।",
            show_alert=True,
        )
        await query.message.reply_text(
            "❌ আপনি এখনো জয়েন করেননি।\n"
            "প্রথমে Join Now দিয়ে চ্যানেলে জয়েন করুন, তারপর Verify Access চাপুন।",
            reply_markup=force_join_keyboard(),
        )


# ---------------- Menu handlers ----------------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ensure_user(update.message.from_user)
    if context.args and context.args[0].isdigit():
        set_referrer(update.message.from_user.id, context.args[0])
    context.user_data.clear()
    if not await check_force_join(update.message, context.bot, update.message.from_user.id):
        return
    await update.message.reply_text(welcome_text(), reply_markup=main_menu_for(update.message.from_user.id))


async def packages_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ensure_user(update.message.from_user)
    if not await check_force_join(update.message, context.bot, update.message.from_user.id):
        return
    await update.message.reply_text("📦 VPN প্যাকেজসমূহ:", reply_markup=package_keyboard())


async def support_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ensure_user(update.message.from_user)
    if not await check_force_join(update.message, context.bot, update.message.from_user.id):
        return
    context.user_data["state"] = WAITING_SUPPORT
    await update.message.reply_text(
        "🎧 Support: আপনার সমস্যা বা প্রশ্ন এখানে লিখে পাঠান, অ্যাডমিন বট থেকেই উত্তর দেবে।\n\n"
        "সরাসরি মেসেজ করতে চাইলে:\n"
        f"👉 {ORDER_LINK}\n\n"
        f"📢 Community Channel: {CHANNEL_LINK}"
    )


async def menu_buy_vpn(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ensure_user(update.message.from_user)
    if not await check_force_join(update.message, context.bot, update.message.from_user.id):
        return
    await update.message.reply_text(
        "📦 VPN প্যাকেজসমূহ:", reply_markup=package_keyboard()
    )


async def menu_buy_proxy(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ensure_user(update.message.from_user)
    if not await check_force_join(update.message, context.bot, update.message.from_user.id):
        return
    await update.message.reply_text(
        "🌐 Proxy প্যাকেজসমূহ:", reply_markup=proxy_keyboard()
    )


async def menu_balance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.message.from_user
    ensure_user(user)
    if not await check_force_join(update.message, context.bot, user.id):
        return
    balance = get_balance(user.id)
    await update.message.reply_text(
        f"💳 আপনার বর্তমান ব্যালেন্স: ৳{balance}\n\n"
        "ব্যালেন্স বাড়াতে নিচের Deposit অপশন ব্যবহার করুন।"
    )


async def menu_deposit(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ensure_user(update.message.from_user)
    if not await check_force_join(update.message, context.bot, update.message.from_user.id):
        return
    context.user_data["state"] = WAITING_DEPOSIT_AMOUNT
    context.user_data.pop("package", None)
    context.user_data.pop("proxy", None)
    context.user_data.pop("deposit_amount", None)
    context.user_data.pop("deposit_method", None)
    context.user_data.pop("deposit_usdt", None)
    await update.message.reply_text(
        "💰 Deposit করতে প্রথমে কত জমা দেবেন, শুধু সংখ্যাটা লিখুন।\n"
        "বিকাশ / নগদ হলে টাকা, Binance Pay হলে USDT লিখুন (যেমন 0.20)।\n"
        f"Minimum deposit ৳{get_min_deposit()} / 0.20 USDT।\n\n"
        "টাকা পাঠাবেন এই নম্বরে:\n"
        f"বিকাশ / নগদ: {code(get_payment_number())}\n"
        f"🟡 Binance Pay UID: {code(get_binance_uid())}"
        , parse_mode="HTML",
    )


async def menu_referral(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.message.from_user
    ensure_user(user)
    if not await check_force_join(update.message, context.bot, user.id):
        return
    link = f"https://t.me/{BOT_USERNAME}?start={user.id}"
    referred_count, total_orders, bonus_paid = get_referral_stats(user.id)
    progress = total_orders % 10
    remaining = 10 - progress if progress else 10
    if total_orders == 0:
        remaining = 10
    await update.message.reply_text(
        "🔗 আপনার Referral লিংক:\n"
        f"{code(link)}\n\n"
        f"👥 আপনি রেফার করেছেন: {referred_count} জন\n"
        f"🛒 তাদের মোট অর্ডার: {total_orders} টা\n"
        f"🎁 বোনাস পেয়েছেন: ৳{bonus_paid * 5}\n"
        f"⏳ পরের ৳5 বোনাসের জন্য আরো {remaining} টা অর্ডার লাগবে\n\n"
        "নিয়ম: আপনার লিংক দিয়ে আসা বন্ধুরা মোট 10 টা Balance অর্ডার করলেই "
        "আপনি ৳5 বোনাস পাবেন, প্রতি 10 অর্ডারে আবার ৳5।"
        , parse_mode="HTML",
    )


async def menu_my_orders(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.message.from_user
    ensure_user(user)
    if not await check_force_join(update.message, context.bot, user.id):
        return
    orders = get_user_orders(user.id, 10)
    deposits = get_user_deposits(user.id, 5)
    if not orders and not deposits:
        await update.message.reply_text(
            "📦 আপনার এখনো কোনো অর্ডার বা Deposit নেই।\n"
            "Buy VPN বা Buy Proxy থেকে প্রথম অর্ডার করুন।"
        )
        return
    lines = ["📦 আপনার শেষ অর্ডার:"]
    for kind, name, duration, price, pay_method, status, created_at in orders:
        lines.append(f"• {kind}: {name} - {duration} - ৳{price} ({status})")
    if deposits:
        lines.append("\n💰 শেষ Deposit:")
        for amount, trxid, status, created_at in deposits:
            lines.append(f"• ৳{amount} - {status}")
    lines.append(f"\n💳 বর্তমান ব্যালেন্স: ৳{get_balance(user.id)}")
    await update.message.reply_text("\n".join(lines))


async def menu_support(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ensure_user(update.message.from_user)
    if not await check_force_join(update.message, context.bot, update.message.from_user.id):
        return
    context.user_data["state"] = WAITING_SUPPORT
    await update.message.reply_text(
        "🎧 Support: আপনার সমস্যা বা প্রশ্ন এখানে লিখে পাঠান, অ্যাডমিন বট থেকেই উত্তর দেবে।\n\n"
        "সরাসরি মেসেজ করতে চাইলে:\n"
        f"👉 {ORDER_LINK}\n\n"
        f"📢 Community Channel: {CHANNEL_LINK}"
    )


# ---------------- Package / buy with balance ----------------

async def package_selected(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    ensure_user(query.from_user)
    pid = int(query.data.split(":")[1])
    row = get_product(pid)
    if not row or not row[5]:
        await query.answer("এই প্যাকেজটি আর পাওয়া যাচ্ছে না।", show_alert=True)
        await query.edit_message_text(
            "📦 VPN প্যাকেজসমূহ:", reply_markup=package_keyboard()
        )
        return
    _, _, name, duration, price, _ = row
    balance = get_balance(query.from_user.id)
    context.user_data["package"] = (name, duration, price)
    text = (
        f"✅ আপনি বেছেছেন: {name} - {duration}\n"
        f"💰 দাম: ৳{price}\n"
        f"💳 আপনার ব্যালেন্স: ৳{balance}\n\n"
        "কীভাবে কিনতে চান, বেছে নিন:"
    )
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton(
            f"💳 Balance দিয়ে কিনুন (৳{price})",
            callback_data=f"paybal:{pid}",
        )],
        [InlineKeyboardButton(
            "💵 বিকাশ / নগদ দিয়ে কিনুন",
            callback_data=f"paycash:{pid}",
        )],
        [InlineKeyboardButton("⬅️ প্যাকেজ লিস্টে ফিরুন", callback_data="back")],
    ])
    await query.edit_message_text(text, reply_markup=keyboard)


async def pay_with_balance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user = query.from_user
    ensure_user(user)
    pid = int(query.data.split(":")[1])
    row = get_product(pid)
    if not row or not row[5]:
        await query.answer("এই প্যাকেজটি আর পাওয়া যাচ্ছে না।", show_alert=True)
        await query.edit_message_text(
            "📦 VPN প্যাকেজসমূহ:", reply_markup=package_keyboard()
        )
        return
    _, _, name, duration, price, _ = row
    if not all_admin_ids():
        await query.answer("এখন অর্ডার নেওয়া যাচ্ছে না।", show_alert=True)
        await query.edit_message_text(
            "দুঃখিত, এখন অর্ডার নেওয়া যাচ্ছে না। সরাসরি এখানে মেসেজ করুন:\n"
            f"👉 {ORDER_LINK}"
        )
        return
    balance = get_balance(user.id)
    if balance < price:
        await query.answer(
            f"ব্যালেন্স কম! আপনার ব্যালেন্স ৳{balance}, দরকার ৳{price}। "
            "আগে Deposit করুন।",
            show_alert=True,
        )
        return
    new_balance = add_balance(user.id, -price)
    record_order(user.id, "VPN", name, duration, price, "balance", "done")
    _ref = record_referral_order(user.id)
    caption = (
        "🛒 নতুন অর্ডার (Balance দিয়ে পেমেন্ট)!\n"
        f"📦 প্যাকেজ: {name} - {duration}\n"
        f"💰 দাম: ৳{price}\n"
        f"👤 কাস্টমার: {esc(customer_label(user))}\n"
        f"🆔 User ID: {code(user.id)}\n"
        f"💳 বাকি ব্যালেন্স: ৳{new_balance}"
    )
    await notify_admins(context.bot, text=caption, parse_mode="HTML")
    if _ref and _ref[2]:
        _ref_id, _ref_total, _ = _ref
        add_balance(_ref_id, 5)
        try:
            await context.bot.send_message(
                chat_id=_ref_id,
                text="🎁 Referral বোনাস! আপনার রেফার করা বন্ধুদের মোট অর্ডার "
                f"{_ref_total} টা হয়েছে, তাই আপনার ব্যালেন্সে ৳5 যোগ হয়েছে।",
            )
        except Exception as exc:
            logger.warning("Referral bonus janate parini: %s", exc)
    context.user_data.clear()
    await query.answer("অর্ডার সম্পন্ন!")
    await query.edit_message_text(
        f"✅ অর্ডার সম্পন্ন! {name} - {duration} এর ৳{price} "
        f"আপনার ব্যালেন্স থেকে কাটা হয়েছে।\n"
        f"💳 বাকি ব্যালেন্স: ৳{new_balance}\n\n"
        "অ্যাডমিন যত দ্রুত সম্ভব আপনার VPN অ্যাকাউন্ট পাঠিয়ে দেবে।"
    )


async def pay_with_cash(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    pid = int(query.data.split(":")[1])
    row = get_product(pid)
    if not row or not row[5]:
        await query.answer("এই প্যাকেজটি আর পাওয়া যাচ্ছে না।", show_alert=True)
        await query.edit_message_text(
            "📦 VPN প্যাকেজসমূহ:", reply_markup=package_keyboard()
        )
        return
    _, _, name, duration, price, _ = row
    context.user_data["package"] = (name, duration, price)
    context.user_data["state"] = WAITING_PAYMENT
    text = (
        f"✅ আপনি বেছেছেন: {name} - {duration}\n"
        f"💰 দাম: ৳{price}\n\n"
        f"💳 পেমেন্ট করুন:\n"
        f"বিকাশ / নগদ: {code(get_payment_number())}\n\n"
        "পেমেন্ট করার পর TrxID লিখে পাঠান, অথবা পেমেন্টের স্ক্রিনশট পাঠান।\n"
        "আমরা যাচাই করে আপনার অ্যাকাউন্ট পাঠিয়ে দেবো।"
    )
    back = InlineKeyboardMarkup([
        [InlineKeyboardButton("⬅️ প্যাকেজ লিস্টে ফিরুন", callback_data="back")],
    ])
    await query.edit_message_text(text, reply_markup=back, parse_mode="HTML")


async def back_to_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    context.user_data.clear()
    await query.edit_message_text(
        "📦 VPN প্যাকেজসমূহ:", reply_markup=package_keyboard()
    )


# ---------------- Proxy / buy with balance ----------------

async def proxy_selected(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    ensure_user(query.from_user)
    pid = int(query.data.split(":")[1])
    row = get_product(pid)
    if not row or not row[5]:
        await query.answer("এই প্যাকেজটি আর পাওয়া যাচ্ছে না।", show_alert=True)
        await query.edit_message_text(
            "🌐 Proxy প্যাকেজসমূহ:", reply_markup=proxy_keyboard()
        )
        return
    _, _, name, duration, price, _ = row
    balance = get_balance(query.from_user.id)
    context.user_data["proxy"] = (name, duration, price)
    text = (
        f"✅ আপনি বেছেছেন: {name} - {duration}\n"
        f"💰 দাম: ৳{price}\n"
        f"💳 আপনার ব্যালেন্স: ৳{balance}\n\n"
        "কীভাবে কিনতে চান, বেছে নিন:"
    )
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton(
            f"💳 Balance দিয়ে কিনুন (৳{price})",
            callback_data=f"proxpaybal:{pid}",
        )],
        [InlineKeyboardButton(
            "💵 বিকাশ / নগদ দিয়ে কিনুন",
            callback_data=f"proxpaycash:{pid}",
        )],
        [InlineKeyboardButton("⬅️ Proxy লিস্টে ফিরুন", callback_data="proxyback")],
    ])
    await query.edit_message_text(text, reply_markup=keyboard)


async def pay_proxy_with_balance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user = query.from_user
    ensure_user(user)
    pid = int(query.data.split(":")[1])
    row = get_product(pid)
    if not row or not row[5]:
        await query.answer("এই প্যাকেজটি আর পাওয়া যাচ্ছে না।", show_alert=True)
        await query.edit_message_text(
            "🌐 Proxy প্যাকেজসমূহ:", reply_markup=proxy_keyboard()
        )
        return
    _, _, name, duration, price, _ = row
    if not all_admin_ids():
        await query.answer("এখন অর্ডার নেওয়া যাচ্ছে না।", show_alert=True)
        await query.edit_message_text(
            "দুঃখিত, এখন অর্ডার নেওয়া যাচ্ছে না। সরাসরি এখানে মেসেজ করুন:\n"
            f"👉 {ORDER_LINK}"
        )
        return
    balance = get_balance(user.id)
    if balance < price:
        await query.answer(
            f"ব্যালেন্স কম! আপনার ব্যালেন্স ৳{balance}, দরকার ৳{price}। "
            "আগে Deposit করুন।",
            show_alert=True,
        )
        return
    new_balance = add_balance(user.id, -price)
    record_order(user.id, "Proxy", name, duration, price, "balance", "done")
    _ref = record_referral_order(user.id)
    caption = (
        "🛒 নতুন Proxy অর্ডার (Balance দিয়ে পেমেন্ট)!\n"
        f"🌐 প্যাকেজ: {name} - {duration}\n"
        f"💰 দাম: ৳{price}\n"
        f"👤 কাস্টমার: {esc(customer_label(user))}\n"
        f"🆔 User ID: {code(user.id)}\n"
        f"💳 বাকি ব্যালেন্স: ৳{new_balance}"
    )
    await notify_admins(context.bot, text=caption, parse_mode="HTML")
    if _ref and _ref[2]:
        _ref_id, _ref_total, _ = _ref
        add_balance(_ref_id, 5)
        try:
            await context.bot.send_message(
                chat_id=_ref_id,
                text="🎁 Referral বোনাস! আপনার রেফার করা বন্ধুদের মোট অর্ডার "
                f"{_ref_total} টা হয়েছে, তাই আপনার ব্যালেন্সে ৳5 যোগ হয়েছে।",
            )
        except Exception as exc:
            logger.warning("Referral bonus janate parini: %s", exc)
    context.user_data.clear()
    await query.answer("অর্ডার সম্পন্ন!")
    await query.edit_message_text(
        f"✅ অর্ডার সম্পন্ন! {name} - {duration} এর ৳{price} "
        f"আপনার ব্যালেন্স থেকে কাটা হয়েছে।\n"
        f"💳 বাকি ব্যালেন্স: ৳{new_balance}\n\n"
        "অ্যাডমিন যত দ্রুত সম্ভব আপনার Proxy details পাঠিয়ে দেবে।"
    )


async def pay_proxy_with_cash(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    pid = int(query.data.split(":")[1])
    row = get_product(pid)
    if not row or not row[5]:
        await query.answer("এই প্যাকেজটি আর পাওয়া যাচ্ছে না।", show_alert=True)
        await query.edit_message_text(
            "🌐 Proxy প্যাকেজসমূহ:", reply_markup=proxy_keyboard()
        )
        return
    _, _, name, duration, price, _ = row
    context.user_data["proxy"] = (name, duration, price)
    context.user_data["state"] = WAITING_PROXY_PAYMENT
    text = (
        f"✅ আপনি বেছেছেন: {name} - {duration}\n"
        f"💰 দাম: ৳{price}\n\n"
        f"💳 পেমেন্ট করুন:\n"
        f"বিকাশ / নগদ: {code(get_payment_number())}\n\n"
        "পেমেন্ট করার পর TrxID লিখে পাঠান, অথবা পেমেন্টের স্ক্রিনশট পাঠান।\n"
        "আমরা যাচাই করে আপনার Proxy details পাঠিয়ে দেবো।"
    )
    back = InlineKeyboardMarkup([
        [InlineKeyboardButton("⬅️ Proxy লিস্টে ফিরুন", callback_data="proxyback")],
    ])
    await query.edit_message_text(text, reply_markup=back, parse_mode="HTML")


async def back_to_proxy_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    context.user_data.clear()
    await query.edit_message_text(
        "🌐 Proxy প্যাকেজসমূহ:", reply_markup=proxy_keyboard()
    )


# ---------------- Deposit approve / reject (admin) ----------------

async def approve_deposit(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not is_admin(query.from_user.id):
        await query.answer("শুধু অ্যাডমিন Approve করতে পারবে।", show_alert=True)
        return
    dep_id = int(query.data.split(":")[1])
    row = get_deposit(dep_id)
    if not row:
        await query.answer("এই Deposit পাওয়া যায়নি।", show_alert=True)
        return
    user_id, amount, status = row
    if status != "pending":
        await query.answer("এই request আগেই সম্পন্ন করা হয়েছে।", show_alert=True)
        return
    new_balance = add_balance(user_id, amount)
    set_deposit_status(dep_id, "approved")
    try:
        await context.bot.send_message(
            chat_id=user_id,
            text=f"✅ আপনার Deposit Approve হয়েছে! ৳{amount} যোগ হয়েছে।\n"
            f"💳 বর্তমান ব্যালেন্স: ৳{new_balance}",
        )
    except Exception as exc:
        logger.warning("Customer-ke janate parini: %s", exc)
    await query.answer("Approve করা হয়েছে!")
    note = f"\n\n✅ Approved! ব্যালেন্সে ৳{amount} যোগ হয়েছে।"
    try:
        if query.message.photo:
            await query.edit_message_caption(
                caption=(query.message.caption or "") + note, parse_mode="HTML"
            )
        else:
            await query.edit_message_text(
                (query.message.text or "") + note, parse_mode="HTML"
            )
    except Exception as exc:
        logger.warning("Admin message edit korte parini: %s", exc)


async def reject_deposit(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not is_admin(query.from_user.id):
        await query.answer("শুধু অ্যাডমিন Reject করতে পারবে।", show_alert=True)
        return
    dep_id = int(query.data.split(":")[1])
    row = get_deposit(dep_id)
    if not row:
        await query.answer("এই Deposit পাওয়া যায়নি।", show_alert=True)
        return
    user_id, amount, status = row
    if status != "pending":
        await query.answer("এই request আগেই সম্পন্ন করা হয়েছে।", show_alert=True)
        return
    set_deposit_status(dep_id, "rejected")
    try:
        await context.bot.send_message(
            chat_id=user_id,
            text=f"❌ আপনার ৳{amount} Deposit request Reject হয়েছে।\n"
            "কোনো ভুল হলে Support-এ মেসেজ করুন।",
        )
    except Exception as exc:
        logger.warning("Customer-ke janate parini: %s", exc)
    await query.answer("Reject করা হয়েছে!")
    note = "\n\n❌ Rejected!"
    try:
        if query.message.photo:
            await query.edit_message_caption(
                caption=(query.message.caption or "") + note, parse_mode="HTML"
            )
        else:
            await query.edit_message_text(
                (query.message.text or "") + note, parse_mode="HTML"
            )
    except Exception as exc:
        logger.warning("Admin message edit korte parini: %s", exc)


# ---------------- Admin commands ----------------

async def addbalance_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.message.from_user
    if not is_admin(user.id):
        await update.message.reply_text("এই কমান্ড শুধু অ্যাডমিন ব্যবহার করতে পারবে।")
        return
    if len(context.args) != 2:
        await update.message.reply_text(
            "ব্যবহার: /addbalance <user_id> <taka>\nযেমন: /addbalance 123456789 100"
        )
        return
    try:
        target_id = int(context.args[0])
        amount = int(context.args[1])
    except ValueError:
        await update.message.reply_text("User ID আর টাকা, দুটোই সংখ্যায় লিখতে হবে।")
        return
    new_balance = add_balance(target_id, amount)
    await update.message.reply_text(
        f"✅ User {code(target_id)}-এর ব্যালেন্স এখন ৳{new_balance} "
        f"({amount:+d} যোগ করা হয়েছে)।"
        , parse_mode="HTML",
    )
    try:
        await context.bot.send_message(
            chat_id=target_id,
            text=f"💳 অ্যাডমিন আপনার ব্যালেন্স আপডেট করেছে।\n"
            f"বর্তমান ব্যালেন্স: ৳{new_balance}",
        )
    except Exception:
        pass


async def exportbalances_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.message.from_user
    if not is_admin(user.id):
        await update.message.reply_text("এই কমান্ড শুধু অ্যাডমিন ব্যবহার করতে পারবে।")
        return
    conn = get_conn()
    rows = conn.execute(
        "SELECT user_id, username, balance FROM users "
        "WHERE balance != 0 ORDER BY balance DESC"
    ).fetchall()
    conn.close()
    if not rows:
        await update.message.reply_text("কোনো ব্যালেন্স জমা নেই (সবাই ৳0)।")
        return
    lines = ["💳 Balance Backup List:"]
    for user_id, username, balance in rows:
        name = f"@{username}" if username else ""
        lines.append(f"{code(user_id)} {esc(name)} : ৳{balance}")
    text = "\n".join(lines)
    if len(text) > 4000:
        text = text[:4000] + "\n... (আরও আছে)"
    await update.message.reply_text(text, parse_mode="HTML")


async def exportusers_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.message.from_user
    if not is_admin(user.id):
        await update.message.reply_text("এই কমান্ড শুধু অ্যাডমিন ব্যবহার করতে পারবে।")
        return
    ids = get_all_user_ids()
    if not ids:
        await update.message.reply_text("কোনো ইউজার পাওয়া যায়নি।")
        return
    sep = chr(10)
    header = f"👥 User Backup List (মোট {len(ids)} জন):"
    chunk = header
    for uid in ids:
        line = str(uid)
        if len(chunk) + 1 + len(line) > 3800:
            await update.message.reply_text(chunk)
            chunk = line
        else:
            chunk = chunk + sep + line
    await update.message.reply_text(chunk)
    await update.message.reply_text("এই লিস্টটা সেভ করে রাখো। Deploy-এর পর /importusers দিয়ে ফিরিয়ে দিতে পারবে। ব্যালেন্স আলাদা করে /exportbalances + /addbalance দিয়ে ফেরাতে হবে।")


async def importusers_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.message.from_user
    if not is_admin(user.id):
        await update.message.reply_text("এই কমান্ড শুধু অ্যাডমিন ব্যবহার করতে পারবে।")
        return
    raw = raw_command_text(update, 1) or " ".join(context.args)
    ids = []
    for num in re.findall(r"\d+", raw or ""):
        try:
            val = int(num)
        except ValueError:
            continue
        if val >= 1000000 and val not in ids:
            ids.append(val)
    if not ids:
        await update.message.reply_text(
            "ব্যবহার: /importusers <user_id লিস্ট>\n"
            "যেমন: /importusers 123456789 987654321\n"
            "বা /exportusers-এর লিস্টটা কপি করে /importusers-এর পরে পেস্ট করো।"
        )
        return
    # NOTE (Turso): libsql-er Connection-e `total_changes` nei, tai
    # notun user-er sonkha COUNT(*) diye mapa hoy — sqlite3-eo eki
    # folafol dey (INSERT OR IGNORE-e duplicate barle count bare na).
    def _do_import():
        conn = get_conn()
        try:
            before = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            for i in range(0, len(ids), 100):
                chunk = ids[i:i + 100]
                marks = ",".join("(?, 0)" for _ in chunk)
                conn.execute(
                    f"INSERT OR IGNORE INTO users (user_id, balance) VALUES {marks}",
                    tuple(chunk),
                )
            conn.commit()
            after = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            return after - before
        finally:
            conn.close()

    await update.message.reply_text(
        f"⏳ {len(ids)} জন ইউজার ইম্পোর্ট হচ্ছে, একটু অপেক্ষা করুন..."
    )
    added = await asyncio.to_thread(_do_import)
    total = get_user_count()
    await update.message.reply_text(
        f"✅ Import শেষ! নতুন ইউজার যোগ: {added} জন, মোট ইউজার: {total} জন।"
    )


async def do_broadcast(bot, message):
    """Sob user-ke broadcast — ekshathe 10 jon kore (parallel).

    Age ekjon ekjon kore pathano hoto, 400-500 user-e onek minute
    lege bot atke thakto. Ekhon batch-e jay, flood limit ele
    opekkha kore abar chesta kore. Returns (peyeche, payni).
    """
    user_ids = get_all_user_ids()
    text = f"📢 SM SHADIN Shop:\n\n{message}"
    success = 0
    failed = 0
    sem = asyncio.Semaphore(10)

    async def _send(uid):
        nonlocal success, failed
        async with sem:
            for attempt in range(3):
                try:
                    await bot.send_message(chat_id=uid, text=text)
                    success += 1
                    return
                except Exception as exc:
                    wait = getattr(exc, "retry_after", None)
                    if wait and attempt < 2:
                        await asyncio.sleep(float(wait) + 1)
                        continue
                    failed += 1
                    logger.warning("Broadcast pathate parini %s: %s", uid, exc)
                    return

    await asyncio.gather(*(_send(uid) for uid in user_ids))
    return success, failed


async def broadcast_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.message.from_user
    if not is_admin(user.id):
        await update.message.reply_text("এই কমান্ড শুধু অ্যাডমিন ব্যবহার করতে পারবে।")
        return
    message = (raw_command_text(update, 1) or " ".join(context.args)).strip()
    if not message:
        await update.message.reply_text(
            "ব্যবহার: /broadcast <মেসেজ>\nযেমন: /broadcast নতুন অফার! আজ থেকে সব VPN-এ ছাড়।"
        )
        return
    if len(message) > 4000:
        await update.message.reply_text("মেসেজটা অনেক বড়, ৪০০০ অক্ষরের মধ্যে লিখুন।")
        return
    user_ids = get_all_user_ids()
    if not user_ids:
        await update.message.reply_text("কোনো ইউজার পাওয়া যায়নি। কেউ /start করলে তবেই broadcast যাবে।")
        return
    await update.message.reply_text(f"📢 Broadcast শুরু হচ্ছে, মোট ইউজার: {len(user_ids)} জন...")
    success, failed = await do_broadcast(context.bot, message)
    await update.message.reply_text(f"✅ Broadcast শেষ! পেয়েছে: {success} জন, পায়নি: {failed} জন।")


async def updatenotice_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.message.from_user
    if not is_admin(user.id):
        await update.message.reply_text("এই কমান্ড শুধু অ্যাডমিন ব্যবহার করতে পারবে।")
        return
    user_ids = get_all_user_ids()
    if not user_ids:
        await update.message.reply_text("কোনো ইউজার পাওয়া যায়নি। কেউ /start করলে তবেই notice যাবে।")
        return
    await update.message.reply_text(f"📢 Update notice পাঠানো হচ্ছে, মোট ইউজার: {len(user_ids)} জন...")
    text = "📢 বটটি আপডেট করা হয়েছে, নতুন ফিচার ব্যবহার করতে /start বাটনে ক্লিক করুন।"
    success = 0
    failed = 0
    for uid in user_ids:
        try:
            await context.bot.send_message(chat_id=uid, text=text)
            success += 1
        except Exception as exc:
            logger.warning("Update notice pathate parini %s: %s", uid, exc)
            failed += 1
        await asyncio.sleep(0.05)
    await update.message.reply_text(f"✅ Update notice শেষ! পেয়েছে: {success} জন, পায়নি: {failed} জন।")


async def sendvpn_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.message.from_user
    if not is_admin(user.id):
        await update.message.reply_text("এই কমান্ড শুধু অ্যাডমিন ব্যবহার করতে পারবে।")
        return
    if len(context.args) < 2:
        await update.message.reply_text(
            "ব্যবহার: /sendvpn <user_id> <VPN details>\n"
            "যেমন: /sendvpn 123456789 NordVPN username: abc password: xyz server: us1"
        )
        return
    try:
        target_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("User ID সংখ্যায় লিখতে হবে। যেমন: /sendvpn 123456789 username: abc")
        return
    details = (raw_command_text(update, 2) or " ".join(context.args[1:])).strip()
    if not details:
        await update.message.reply_text("VPN details লিখতে হবে। যেমন: /sendvpn 123456789 username: abc password: xyz")
        return
    try:
        await context.bot.send_message(
            chat_id=target_id,
            text=(
                "🎉 আপনার VPN অ্যাকাউন্ট রেডি!\n\n"
                f"{format_delivery_details(details)}\n\n"
                f"কোনো সমস্যা হলে Support-এ মেসেজ করুন:\n{ORDER_LINK}"
            ),
            parse_mode="HTML",
        )
    except Exception as exc:
        logger.warning("VPN pathate parini %s: %s", target_id, exc)
        await update.message.reply_text(
            f"❌ User {code(target_id)}-কে পাঠানো যায়নি। ইউজার বট block করেছে বা User ID ভুল হতে পারে।"
            , parse_mode="HTML",
        )
        return
    await update.message.reply_text(f"✅ VPN অ্যাকাউন্ট User {code(target_id)}-কে পাঠানো হয়েছে।", parse_mode="HTML")


async def sendproxy_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.message.from_user
    if not is_admin(user.id):
        await update.message.reply_text("এই কমান্ড শুধু অ্যাডমিন ব্যবহার করতে পারবে।")
        return
    if len(context.args) < 2:
        await update.message.reply_text(
            "ব্যবহার: /sendproxy <user_id> <Proxy details>\n"
            "যেমন: /sendproxy 123456789 host: x.x.x.x port: 8080 username: abc password: xyz"
        )
        return
    try:
        target_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("User ID সংখ্যায় লিখতে হবে। যেমন: /sendproxy 123456789 host: x.x.x.x")
        return
    details = (raw_command_text(update, 2) or " ".join(context.args[1:])).strip()
    if not details:
        await update.message.reply_text("Proxy details লিখতে হবে।")
        return
    try:
        await context.bot.send_message(
            chat_id=target_id,
            text=(
                "🎉 আপনার Proxy রেডি!\n\n"
                f"{format_delivery_details(details)}\n\n"
                f"কোনো সমস্যা হলে Support-এ মেসেজ করুন:\n{ORDER_LINK}"
            ),
            parse_mode="HTML",
        )
    except Exception as exc:
        logger.warning("Proxy pathate parini %s: %s", target_id, exc)
        await update.message.reply_text(
            f"❌ User {code(target_id)}-কে পাঠানো যায়নি। ইউজার বট block করেছে বা User ID ভুল হতে পারে।"
            , parse_mode="HTML",
        )
        return
    await update.message.reply_text(f"✅ Proxy details User {code(target_id)}-কে পাঠানো হয়েছে।", parse_mode="HTML")


async def users_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.message.from_user
    if not is_admin(user.id):
        await update.message.reply_text("এই কমান্ড শুধু অ্যাডমিন ব্যবহার করতে পারবে।")
        return
    count = get_user_count()
    await update.message.reply_text(f"👥 মোট বট ইউজার: {count} জন\n(এরা সবাই বটে /start করেছে।)")


async def reply_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin: /reply <user_id> <message> — Support-এ আসা কাস্টমারকে বট থেকে উত্তর।"""
    user = update.message.from_user
    if not is_admin(user.id):
        await update.message.reply_text("এই কমান্ড শুধু অ্যাডমিন ব্যবহার করতে পারবে।")
        return
    if len(context.args) < 2 or not context.args[0].isdigit():
        await update.message.reply_text(
            "ব্যবহার: /reply <user_id> <মেসেজ>\nযেমন: /reply 123456789 আপনার VPN রেডি!"
        )
        return
    target_id = int(context.args[0])
    text = raw_command_text(update, 2) or " ".join(context.args[1:])
    try:
        await context.bot.send_message(
            chat_id=target_id,
            text=f"🎧 Support থেকে উত্তর:\n{text}",
        )
        await update.message.reply_text(f"✅ {code(target_id)}-কে উত্তর পাঠানো হয়েছে।", parse_mode="HTML")
    except Exception as exc:
        logger.warning("Reply pathate parini: %s", exc)
        await update.message.reply_text(
            "❌ ওই ইউজারকে মেসেজ পাঠানো যায়নি। হয়তো সে বট /start করেনি।"
        )


def get_stats_text():
    """Stats-er lekha — /stats command ar Admin Panel, dujonei eki lekha dekhay."""
    conn = get_conn()
    total_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    total_balance = conn.execute("SELECT COALESCE(SUM(balance), 0) FROM users").fetchone()[0]
    total_orders = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    order_total = conn.execute(
        "SELECT COALESCE(SUM(price), 0) FROM orders WHERE status = 'done'"
    ).fetchone()[0]
    dep_count = conn.execute(
        "SELECT COUNT(*) FROM deposits WHERE status IN ('approved', 'auto_approved')"
    ).fetchone()[0]
    dep_total = conn.execute(
        "SELECT COALESCE(SUM(amount), 0) FROM deposits WHERE status IN ('approved', 'auto_approved')"
    ).fetchone()[0]
    ref_users = conn.execute(
        "SELECT COUNT(*) FROM users WHERE referred_by IS NOT NULL"
    ).fetchone()[0]
    conn.close()
    return (
        "📊 SM SHADIN Stats:\n"
        f"👥 মোট ইউজার: {total_users} জন\n"
        f"💳 ইউজারদের মোট ব্যালেন্স: ৳{total_balance}\n"
        f"🛒 মোট অর্ডার: {total_orders} টা (৳{order_total})\n"
        f"💰 Approve হওয়া Deposit: {dep_count} টা (৳{dep_total})\n"
        f"🔗 Referral দিয়ে আসা ইউজার: {ref_users} জন\n"
        f"💾 সংরক্ষণ: {db_storage_label()}"
    )


async def binancecheck_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin test: /binancecheck <Order ID> <USDT> — API kaj kore kina dekha."""
    if not is_admin(update.effective_user.id):
        return
    if len(context.args) != 2:
        await update.message.reply_text(
            "ব্যবহার: /binancecheck <Order ID> <USDT>\n"
            "যেমন: /binancecheck 123456789012345678 0.20"
        )
        return
    order_id = context.args[0].strip()
    try:
        usdt_cents = int(round(float(context.args[1]) * 100))
    except ValueError:
        await update.message.reply_text("USDT পরিমাণটা সংখ্যায় লিখুন, যেমন 0.20")
        return
    if not BINANCE_API_KEY or not BINANCE_API_SECRET:
        await update.message.reply_text(
            "❌ Binance API key/secret Render env-এ set করা নেই। "
            "BINANCE_API_KEY আর BINANCE_API_SECRET set করুন।"
        )
        return
    matched, reason = await asyncio.to_thread(
        verify_binance_pay, order_id, usdt_cents
    )
    if matched:
        await update.message.reply_text(
            f"✅ Binance Pay verify সফল! Order ID {code(order_id)} "
            f"আর {usdt_cents / 100:.2f} USDT মিলেছে।",
            parse_mode="HTML",
        )
    elif reason == "not_found":
        await update.message.reply_text(
            "❌ এই Order ID / পরিমাণ Binance Pay history-তে পাওয়া যায়নি।"
        )
    else:
        err_code = reason.split(":", 1)[1] if ":" in reason else ""
        meaning = {
            "-1022": "secret code ভুল বা key/secret উল্টা বসেছে",
            "-2015": "API key, IP বা permission ঠিক নেই",
            "-2014": "API key ঠিক নেই",
            "-1021": "সময় মেলেনি, আবার চেষ্টা করুন",
        }.get(err_code, "API key read-only আছে কিনা আর secret ঠিক আছে কিনা দেখুন")
        await update.message.reply_text(
            "⚠️ Binance API-তে এখন যোগাযোগ করা যাচ্ছে না।\n"
            f"Error code: {code(err_code or '-')}\n"
            f"মানে: {meaning}।",
            parse_mode="HTML",
        )


async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.message.from_user
    if not is_admin(user.id):
        await update.message.reply_text("এই কমান্ড শুধু অ্যাডমিন ব্যবহার করতে পারবে।")
        return
    await update.message.reply_text(get_stats_text())


async def away_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.message.from_user
    if not is_admin(user.id):
        await update.message.reply_text("এই কমান্ড শুধু অ্যাডমিন ব্যবহার করতে পারবে।")
        return
    if context.args and context.args[0].lower() in ("on", "off"):
        mode = context.args[0].lower()
        set_setting("away", mode)
        if mode == "on":
            await update.message.reply_text(
                "✅ Away mode ON হয়েছে। এখন থেকে কাস্টমার ফ্রি-টেক্সট লিখলে "
                "অফলাইন মেসেজ পাবে।"
            )
        else:
            await update.message.reply_text(
                "✅ Away mode OFF হয়েছে। কাস্টমার আবার আগের মতো মেনু গাইড পাবে।"
            )
        return
    current = get_setting("away", "off")
    await update.message.reply_text(
        f"Away mode এখন: {current.upper()}\n"
        "চালু করতে: /away on\n"
        "বন্ধ করতে: /away off"
    )


# ---------------- Admin Panel (button diye sob bodlano jay) ----------------
# /admin ba menu-r "⚙️ Admin Panel" button — shudhu admin-er jonno.
# VPN/Proxy-r dam, nam, meyad, payment number, minimum deposit,
# Binance UID, USDT rate — sob bot-er bhitorei bodlano jay,
# bot.py-te ar kokhono hat dite hobe na.
# Prottek callback-e ar prottek free-text step-e is_admin abar check kora hoy.
# Free-text step cholakalin admin-er lekha menu button-er regex-e na giye
# ekhanei dhora hoy (group -1 handler, niche main()-e dekhun), jate step-er
# lekhar modhye 'Support'/'Balance' shobdo thakleo step na vange.
# Prottek input step-e ❌ বাতিল button ache — chaple state clear hoye panel-e fire ashe.

def admin_panel_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🛒 VPN Products", callback_data="adm:vpn")],
        [InlineKeyboardButton("🌐 Proxy Products", callback_data="adm:proxy")],
        [InlineKeyboardButton("💳 Payment Settings", callback_data="adm:pay")],
        [InlineKeyboardButton("📊 Stats", callback_data="adm:stats"),
         InlineKeyboardButton("👥 Users", callback_data="adm:users")],
        [InlineKeyboardButton("📣 Broadcast", callback_data="adm:bcast")],
        [InlineKeyboardButton("👥 অ্যাডমিন ম্যানেজ", callback_data="adm:admins")],
        [InlineKeyboardButton("💾 Backup", callback_data="adm:backup")],
    ])



def admins_keyboard():
    buttons = [
        [InlineKeyboardButton("➕ নতুন অ্যাডমিন যোগ করুন", callback_data="adm:addadmin")],
    ]
    for uid in extra_admin_ids(force=True):
        buttons.append([InlineKeyboardButton(
            f"🗑 বাদ দিন: {uid}", callback_data=f"adm:deladmin:{uid}"
        )])
    buttons.append([InlineKeyboardButton("⬅️ Admin Panel", callback_data="adm:panel")])
    return InlineKeyboardMarkup(buttons)


def admin_panel_text():
    return (
        "⚙️ Admin Panel\n\n"
        "এখান থেকে দাম, প্রোডাক্ট আর পেমেন্ট সেটিংস বদলাতে পারবেন — "
        "কোডে হাত দিতে হবে না।"
    )


def admin_cancel_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("❌ বাতিল", callback_data="adm:cancel")]
    ])


def admin_back_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("⬅️ Admin Panel", callback_data="adm:panel")]
    ])


def admin_products_keyboard(kind):
    rows = get_products(kind)
    buttons = []
    for pid, name, duration, price in rows:
        buttons.append([InlineKeyboardButton(
            f"{name} - {duration} - ৳{price}", callback_data=f"adm:prod:{pid}"
        )])
    label = "VPN" if kind == "vpn" else "Proxy"
    buttons.append([InlineKeyboardButton(
        f"➕ নতুন {label} যোগ করুন", callback_data=f"adm:add:{kind}"
    )])
    buttons.append([InlineKeyboardButton("⬅️ Admin Panel", callback_data="adm:panel")])
    return InlineKeyboardMarkup(buttons)


def admin_products_text(kind):
    label = "VPN" if kind == "vpn" else "Proxy"
    icon = "🛒" if kind == "vpn" else "🌐"
    rows = get_products(kind)
    lines = [f"{icon} {label} Products (মোট {len(rows)} টা):"]
    for _pid, name, duration, price in rows:
        lines.append(f"• {name} - {duration} - ৳{price}")
    lines.append("\nবদলাতে একটাতে চাপ দিন।")
    return "\n".join(lines)


def admin_product_text(row):
    _pid, kind, name, duration, price, _active = row
    icon = "🛒" if kind == "vpn" else "🌐"
    return (
        f"{icon} {name}\n"
        f"মেয়াদ: {duration}\n"
        f"দাম: ৳{price}"
    )


def admin_product_keyboard(pid, kind):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("✏️ দাম বদলান", callback_data=f"adm:price:{pid}")],
        [InlineKeyboardButton("✏️ নাম/মেয়াদ বদলান", callback_data=f"adm:rename:{pid}")],
        [InlineKeyboardButton("🗑️ মুছুন", callback_data=f"adm:del:{pid}")],
        [InlineKeyboardButton("⬅️ Back", callback_data=f"adm:{kind}")],
    ])


def payment_settings_text():
    return (
        "💳 Payment Settings\n\n"
        f"বিকাশ / নগদ নম্বর: {code(get_payment_number())}\n"
        f"Minimum Deposit: ৳{get_min_deposit()}\n"
        f"🟡 Binance UID: {code(get_binance_uid())}\n"
        f"USDT Rate: 1 USDT = ৳{get_usdt_rate()}\n\n"
        "বদলাতে নিচের বোতাম চাপুন।"
    )


def payment_settings_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📱 নম্বর বদলান", callback_data="adm:paynum")],
        [InlineKeyboardButton("💰 Minimum Deposit বদলান", callback_data="adm:paymin")],
        [InlineKeyboardButton("🟡 Binance UID বদলান", callback_data="adm:payuid")],
        [InlineKeyboardButton("💱 USDT Rate বদলান", callback_data="adm:payrate")],
        [InlineKeyboardButton("⬅️ Admin Panel", callback_data="adm:panel")],
    ])


async def admin_edit(query, text, reply_markup=None, parse_mode=None):
    """Panel message edit — aki text hole Telegram error dey, seta ignore korun."""
    try:
        await query.edit_message_text(
            text, reply_markup=reply_markup, parse_mode=parse_mode
        )
    except Exception as exc:
        logger.warning("Admin panel edit korte parini: %s", exc)


async def admin_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.message.from_user
    if not is_admin(user.id):
        await update.message.reply_text("এই কমান্ড শুধু অ্যাডমিন ব্যবহার করতে পারবে।")
        return
    context.user_data.pop("admin_state", None)
    await update.message.reply_text(admin_panel_text(), reply_markup=admin_panel_keyboard())


async def admin_panel_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Reply keyboard-er '⚙️ Admin Panel' button."""
    user = update.message.from_user
    if not is_admin(user.id):
        return
    ensure_user(user)
    context.user_data.pop("admin_state", None)
    await update.message.reply_text(admin_panel_text(), reply_markup=admin_panel_keyboard())


async def admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user = query.from_user
    if not is_admin(user.id):
        await query.answer("শুধু অ্যাডমিন ব্যবহার করতে পারবে।", show_alert=True)
        return
    await query.answer()
    parts = (query.data or "").split(":")
    action = parts[1] if len(parts) > 1 else ""

    if action in ("panel", "cancel"):
        context.user_data.pop("admin_state", None)
        await admin_edit(query, admin_panel_text(), admin_panel_keyboard())
        return

    if action in ("vpn", "proxy"):
        await admin_edit(
            query, admin_products_text(action), admin_products_keyboard(action)
        )
        return

    if action == "prod":
        try:
            row = get_product(int(parts[2]))
        except (IndexError, ValueError):
            row = None
        if not row or not row[5]:
            await admin_edit(query, "❌ এই প্রোডাক্টটি আর নেই।", admin_back_keyboard())
            return
        await admin_edit(
            query, admin_product_text(row), admin_product_keyboard(row[0], row[1])
        )
        return

    if action == "price":
        try:
            row = get_product(int(parts[2]))
        except (IndexError, ValueError):
            row = None
        if not row or not row[5]:
            await admin_edit(query, "❌ এই প্রোডাক্টটি আর নেই।", admin_back_keyboard())
            return
        context.user_data["admin_state"] = {"step": "edit_price", "pid": row[0]}
        await admin_edit(
            query,
            f"✏️ {row[2]} - {row[3]}\nবর্তমান দাম: ৳{row[4]}\n\n"
            "নতুন দাম শুধু সংখ্যায় লিখুন। যেমন: 25",
            admin_cancel_keyboard(),
        )
        return

    if action == "rename":
        try:
            row = get_product(int(parts[2]))
        except (IndexError, ValueError):
            row = None
        if not row or not row[5]:
            await admin_edit(query, "❌ এই প্রোডাক্টটি আর নেই।", admin_back_keyboard())
            return
        context.user_data["admin_state"] = {"step": "edit_name", "pid": row[0]}
        await admin_edit(
            query,
            f"✏️ {row[2]} - {row[3]}\n\n"
            "নতুন নাম আর মেয়াদ একসাথে লিখুন, মাঝখানে | দিন।\n"
            "যেমন: Nord VPN | 7 din",
            admin_cancel_keyboard(),
        )
        return

    if action == "del":
        try:
            row = get_product(int(parts[2]))
        except (IndexError, ValueError):
            row = None
        if not row or not row[5]:
            await admin_edit(query, "❌ এই প্রোডাক্টটি আর নেই।", admin_back_keyboard())
            return
        await admin_edit(
            query,
            f"🗑️ মুছে ফেলবেন?\n{row[2]} - {row[3]} - ৳{row[4]}\n\n"
            "পুরনো অর্ডারের কোনো ক্ষতি হবে না।",
            InlineKeyboardMarkup([
                [InlineKeyboardButton(
                    "✅ হ্যাঁ, মুছুন", callback_data=f"adm:delok:{row[0]}"
                )],
                [InlineKeyboardButton(
                    "❌ না", callback_data=f"adm:prod:{row[0]}"
                )],
            ]),
        )
        return

    if action == "delok":
        try:
            row = get_product(int(parts[2]))
        except (IndexError, ValueError):
            row = None
        if not row:
            await admin_edit(query, "❌ এই প্রোডাক্টটি আর নেই।", admin_back_keyboard())
            return
        kind = row[1]
        deactivate_product(row[0])
        await admin_edit(
            query,
            f"✅ মুছে ফেলা হয়েছে: {row[2]} - {row[3]}\n\n" + admin_products_text(kind),
            admin_products_keyboard(kind),
        )
        return

    if action == "add":
        kind = parts[2] if len(parts) > 2 else "vpn"
        if kind not in ("vpn", "proxy"):
            kind = "vpn"
        label = "VPN" if kind == "vpn" else "Proxy"
        context.user_data["admin_state"] = {"step": f"{kind}_add_name"}
        await admin_edit(
            query,
            f"➕ নতুন {label} যোগ করুন\n\nপ্রথমে নাম লিখুন। যেমন: Nord VPN",
            admin_cancel_keyboard(),
        )
        return

    if action == "pay":
        await admin_edit(
            query, payment_settings_text(), payment_settings_keyboard(),
            parse_mode="HTML",
        )
        return

    if action == "paynum":
        context.user_data["admin_state"] = {"step": "pay_number"}
        await admin_edit(
            query,
            f"📱 বর্তমান নম্বর: {code(get_payment_number())}\n\n"
            "নতুন বিকাশ / নগদ নম্বর লিখুন।",
            admin_cancel_keyboard(), parse_mode="HTML",
        )
        return

    if action == "paymin":
        context.user_data["admin_state"] = {"step": "pay_min"}
        await admin_edit(
            query,
            f"💰 বর্তমান Minimum Deposit: ৳{get_min_deposit()}\n\n"
            "নতুন Minimum Deposit শুধু সংখ্যায় লিখুন।",
            admin_cancel_keyboard(),
        )
        return

    if action == "payuid":
        context.user_data["admin_state"] = {"step": "pay_uid"}
        await admin_edit(
            query,
            f"🟡 বর্তমান Binance UID: {code(get_binance_uid())}\n\n"
            "নতুন Binance UID লিখুন।",
            admin_cancel_keyboard(), parse_mode="HTML",
        )
        return

    if action == "payrate":
        context.user_data["admin_state"] = {"step": "pay_rate"}
        await admin_edit(
            query,
            f"💱 বর্তমান USDT Rate: 1 USDT = ৳{get_usdt_rate()}\n\n"
            "নতুন rate শুধু সংখ্যায় লিখুন। যেমন: 125",
            admin_cancel_keyboard(),
        )
        return

    if action == "stats":
        await admin_edit(query, get_stats_text(), admin_back_keyboard())
        return

    if action == "users":
        count = get_user_count()
        await admin_edit(
            query,
            f"👥 মোট বট ইউজার: {count} জন\n(এরা সবাই বটে /start করেছে।)",
            admin_back_keyboard(),
        )
        return

    if action == "bcast":
        context.user_data["admin_state"] = {"step": "broadcast"}
        await admin_edit(
            query,
            "📣 Broadcast: সব ইউজারকে যে মেসেজ পাঠাতে চান, সেটা লিখুন।",
            admin_cancel_keyboard(),
        )
        return

    if action == "admins":
        if not is_admin(user.id):
            await admin_edit(
                query,
                "👥 অ্যাডমিন ম্যানেজ শুধু মূল অ্যাডমিন করতে পারবে।\n"
                "আপনি অতিরিক্ত অ্যাডমিন — বাকি সব প্যানেল কাজ করতে পারবেন।",
                admin_panel_keyboard(),
            )
        else:
            await admin_edit(query, admins_list_text(), admins_keyboard())
        return

    if action == "addadmin":
        if not is_admin(user.id):
            await admin_edit(
                query, "❌ শুধু মূল অ্যাডমিন নতুন অ্যাডমিন যোগ করতে পারবে।",
                admin_panel_keyboard(),
            )
            return
        context.user_data["admin_state"] = {"step": "add_admin_id"}
        await admin_edit(
            query,
            "➕ নতুন অ্যাডমিনের numeric Telegram ID লিখুন।\n"
            "দ্বিতীয় আইডি থেকে @userinfobot-এ /start দিলেই ID পাবেন।",
            admin_cancel_keyboard(),
        )
        return

    if action == "deladmin":
        if not is_admin(user.id):
            await admin_edit(
                query, "❌ শুধু মূল অ্যাডমিন অ্যাডমিন বাদ দিতে পারবে।",
                admin_panel_keyboard(),
            )
            return
        _ok, msg = remove_extra_admin(parts[2] if len(parts) > 2 else "")
        await admin_edit(
            query, msg + "\n\n" + admins_list_text(), admins_keyboard()
        )
        return

    if action == "backup":
        buf = BytesIO(products_backup_text().encode("utf-8"))
        await context.bot.send_document(
            chat_id=user.id,
            document=buf,
            filename="sm-shadin-products-backup.txt",
            caption=(
                "💾 Products + Payment Settings Backup\n\n"
                "এই ফাইলটা সেভ করে রাখুন। Render restart/redeploy-তে DB মুছে গেলে "
                "/importproducts দিয়ে এই ফাইলটা পাঠিয়ে সব ফিরিয়ে আনতে পারবেন।"
            ),
        )
        return


def parse_admin_int(text):
    """'৳25' / '25' / '25,000' theke positive int, na hole None."""
    raw = (text or "").strip().replace("৳", "").replace(",", "").replace(" ", "")
    try:
        val = int(raw)
    except (TypeError, ValueError):
        return None
    return val if val > 0 else None


async def handle_admin_state(update, context):
    """Admin Panel-er free-text step handle korun. Consume korle True."""
    admin_state = context.user_data.get("admin_state")
    if not admin_state:
        return False
    user = update.message.from_user
    if not is_admin(user.id):
        context.user_data.pop("admin_state", None)
        return False
    step = admin_state.get("step", "")
    text = (update.message.text or "").strip()
    if update.message.photo:
        await update.message.reply_text("❌ এই ধাপে ছবি না, শুধু লেখা পাঠান।")
        return True

    async def done(msg, parse_mode=None):
        context.user_data.pop("admin_state", None)
        await update.message.reply_text(
            msg, reply_markup=admin_panel_keyboard(), parse_mode=parse_mode
        )

    async def retry(msg):
        await update.message.reply_text(msg, reply_markup=admin_cancel_keyboard())

    if step == "import_products_wait":
        await retry(
            "💾 Backup .txt ফাইলটা পাঠান।\n"
            "অথবা বাতিল করতে ❌ বাতিল চাপুন।"
        )
        return True

    if step == "edit_price":
        price = parse_admin_int(text)
        if price is None:
            await retry("❌ দাম সংখ্যায় লিখুন। যেমন: 25")
            return True
        pid = admin_state.get("pid")
        row = get_product(pid)
        if not row or not row[5]:
            await done("❌ এই প্রোডাক্টটি আর নেই।")
            return True
        update_product(pid, price=price)
        await done(f"✅ দাম বদলানো হয়েছে!\n{row[2]} - {row[3]} - ৳{price}")
        return True

    if step == "edit_name":
        parts = [p.strip() for p in text.split("|")]
        if len(parts) != 2 or not parts[0] or not parts[1]:
            await retry("❌ এভাবে লিখুন: নাম | মেয়াদ\nযেমন: Nord VPN | 7 din")
            return True
        pid = admin_state.get("pid")
        row = get_product(pid)
        if not row or not row[5]:
            await done("❌ এই প্রোডাক্টটি আর নেই।")
            return True
        update_product(pid, name=parts[0][:64], duration=parts[1][:32])
        await done(f"✅ বদলানো হয়েছে!\n{parts[0]} - {parts[1]} - ৳{row[4]}")
        return True

    if step in ("vpn_add_name", "proxy_add_name"):
        kind = "vpn" if step.startswith("vpn") else "proxy"
        if not text or len(text) > 64:
            await retry("❌ নামটা আবার লিখুন (খালি না, ৬৪ অক্ষরের মধ্যে)।")
            return True
        admin_state["name"] = text
        admin_state["step"] = f"{kind}_add_duration"
        await update.message.reply_text(
            f"নাম: {text}\n\nএবার মেয়াদ লিখুন। যেমন: 7 din (Proxy হলে TK লিখুন)",
            reply_markup=admin_cancel_keyboard(),
        )
        return True

    if step in ("vpn_add_duration", "proxy_add_duration"):
        kind = "vpn" if step.startswith("vpn") else "proxy"
        if not text or len(text) > 32:
            await retry("❌ মেয়াদটা আবার লিখুন। যেমন: 7 din")
            return True
        admin_state["duration"] = text
        admin_state["step"] = f"{kind}_add_price"
        await update.message.reply_text(
            f"{admin_state.get('name')} - {text}\n\nএবার দাম শুধু সংখ্যায় লিখুন। যেমন: 20",
            reply_markup=admin_cancel_keyboard(),
        )
        return True

    if step in ("vpn_add_price", "proxy_add_price"):
        kind = "vpn" if step.startswith("vpn") else "proxy"
        price = parse_admin_int(text)
        if price is None:
            await retry("❌ দাম সংখ্যায় লিখুন। যেমন: 20")
            return True
        name = admin_state.get("name", "")
        duration = admin_state.get("duration", "")
        add_product(kind, name, duration, price)
        label = "VPN" if kind == "vpn" else "Proxy"
        await done(f"✅ নতুন {label} যোগ হয়েছে!\n{name} - {duration} - ৳{price}")
        return True

    if step == "pay_number":
        num = text.replace(" ", "").replace("-", "")
        if not num.isdigit() or not 10 <= len(num) <= 12:
            await retry("❌ নম্বরটা শুধু সংখ্যায় লিখুন। যেমন: 01879173170")
            return True
        set_setting("payment_number", num)
        await done(
            f"✅ বিকাশ / নগদ নম্বর বদলানো হয়েছে: {code(num)}",
            parse_mode="HTML",
        )
        return True

    if step == "pay_min":
        val = parse_admin_int(text)
        if val is None:
            await retry("❌ Minimum Deposit সংখ্যায় লিখুন। যেমন: 20")
            return True
        set_setting("min_deposit", str(val))
        await done(f"✅ Minimum Deposit বদলানো হয়েছে: ৳{val}")
        return True

    if step == "pay_uid":
        uid = text.replace(" ", "")
        if not uid.isdigit() or len(uid) < 5:
            await retry("❌ Binance UID শুধু সংখ্যায় লিখুন।")
            return True
        set_setting("binance_uid", uid)
        await done(
            f"✅ Binance UID বদলানো হয়েছে: {code(uid)}",
            parse_mode="HTML",
        )
        return True

    if step == "pay_rate":
        val = parse_admin_int(text)
        if val is None:
            await retry("❌ USDT Rate সংখ্যায় লিখুন। যেমন: 125")
            return True
        set_setting("usdt_rate", str(val))
        await done(f"✅ USDT Rate বদলানো হয়েছে: 1 USDT = ৳{val}")
        return True

    if step == "add_admin_id":
        if not is_admin(user.id):
            context.user_data.pop("admin_state", None)
            await update.message.reply_text(
                "❌ শুধু মূল অ্যাডমিন নতুন অ্যাডমিন যোগ করতে পারবে।",
                reply_markup=admin_panel_keyboard(),
            )
            return True
        ok, msg = add_extra_admin(text.strip().replace(" ", ""))
        if not ok and "numeric" in msg:
            await retry(msg + "\nআবার ID লিখুন।")
            return True
        context.user_data.pop("admin_state", None)
        await update.message.reply_text(
            msg + "\n\n" + admins_list_text(), reply_markup=admins_keyboard()
        )
        return True

    if step == "broadcast":
        if not text:
            await retry("❌ মেসেজটা লিখুন।")
            return True
        if len(text) > 4000:
            await retry("❌ মেসেজটা অনেক বড়, ৪০০০ অক্ষরের মধ্যে লিখুন।")
            return True
        context.user_data.pop("admin_state", None)
        await update.message.reply_text("📢 Broadcast শুরু হচ্ছে...")
        success, failed = await do_broadcast(context.bot, text)
        await update.message.reply_text(
            f"✅ Broadcast শেষ! পেয়েছে: {success} জন, পায়নি: {failed} জন।",
            reply_markup=admin_panel_keyboard(),
        )
        return True

    # Ochena step hole clear kore din, jate atke na thake.
    context.user_data.pop("admin_state", None)
    return False


async def handle_admin_state_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin Panel-er step cholakalin admin-er text ekhane dhora hoy.
    Menu button-er regex handler-er age (group -1) chalano hoy, jate step-er
    lekha menu-te na chole jay. Step na thakle kichu na kore chere din —
    tahole porer group-er menu handler ager motoi cholbe."""
    if context.user_data.get("admin_state") and is_admin(update.message.from_user.id):
        if await handle_admin_state(update, context):
            raise ApplicationHandlerStop


async def importproducts_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.message.from_user
    if not is_admin(user.id):
        await update.message.reply_text("এই কমান্ড শুধু অ্যাডমিন ব্যবহার করতে পারবে।")
        return
    context.user_data["admin_state"] = {"step": "import_products_wait"}
    await update.message.reply_text(
        "💾 Products Import: Backup .txt ফাইলটা এখানে পাঠান।\n"
        "ফরম্যাট: vpn|নাম|মেয়াদ|দাম — প্রতি লাইনে একটা করে।\n"
        "আগের নাম-মেয়াদ মিললে দাম আপডেট হবে, না মিললে নতুন যোগ হবে।",
        reply_markup=admin_cancel_keyboard(),
    )


async def handle_admin_document(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Backup .txt file pele products + payment settings firiye anun."""
    user = update.message.from_user
    if not is_admin(user.id):
        await handle_unknown(update, context)
        return
    admin_state = context.user_data.get("admin_state") or {}
    if admin_state.get("step") != "import_products_wait":
        await handle_unknown(update, context)
        return
    doc = update.message.document
    if not doc or not (doc.file_name or "").lower().endswith(".txt"):
        await update.message.reply_text(
            "❌ শুধু .txt ফাইল পাঠান।",
            reply_markup=admin_cancel_keyboard(),
        )
        return
    try:
        tg_file = await doc.get_file()
        raw = await tg_file.download_as_bytearray()
        text = bytes(raw).decode("utf-8", "ignore")
    except Exception as exc:
        logger.warning("Backup file porte parini: %s", exc)
        await update.message.reply_text(
            "❌ ফাইলটা পড়া যায়নি, আবার পাঠান।",
            reply_markup=admin_cancel_keyboard(),
        )
        return
    products, settings = parse_products_backup(text)
    added = 0
    updated = 0
    for kind, name, duration, price in products:
        row = find_product_by_name(kind, name, duration)
        if row:
            reactivate_product(row[0], price=price)
            updated += 1
        else:
            add_product(kind, name, duration, price)
            added += 1
    applied = 0
    if "payment_number" in settings:
        num = settings["payment_number"].replace(" ", "")
        if num.isdigit() and 10 <= len(num) <= 12:
            set_setting("payment_number", num)
            applied += 1
    if "min_deposit" in settings:
        try:
            val = int(settings["min_deposit"])
            if val > 0:
                set_setting("min_deposit", str(val))
                applied += 1
        except ValueError:
            pass
    if "binance_uid" in settings:
        uid = settings["binance_uid"].replace(" ", "")
        if uid.isdigit() and len(uid) >= 5:
            set_setting("binance_uid", uid)
            applied += 1
    if "usdt_rate" in settings:
        try:
            val = int(settings["usdt_rate"])
            if val > 0:
                set_setting("usdt_rate", str(val))
                applied += 1
        except ValueError:
            pass
    context.user_data.pop("admin_state", None)
    await update.message.reply_text(
        "✅ Import শেষ!\n"
        f"🆕 নতুন প্রোডাক্ট: {added} টা\n"
        f"🔄 দাম আপডেট: {updated} টা\n"
        f"💳 পেমেন্ট সেটিংস: {applied} টা",
        reply_markup=admin_panel_keyboard(),
    )


# ---------------- Auto reply (preset, keyword based) ----------------
# Admin-er manual reply charai customer-er sadharon proshner uttor dey.
# Kono keyword na mille ager away/menu-guide logic cholbe.

def price_list_text(kind):
    """Auto-reply-er jonno ek line-e dam-er list, DB theke.
    Proxy-te duration 'TK' hole seta dekhano hoy na."""
    parts = []
    for _pid, name, duration, price in get_products(kind):
        if duration == "TK":
            parts.append(f"{name} ৳{price}")
        else:
            parts.append(f"{name} {duration} ৳{price}")
    return ", ".join(parts)


def auto_reply_text(text):
    if not text:
        return None
    t = text.lower()
    if any(k in t for k in ("deposit", "ডিপোজিট", "জমা")):
        return (
            "💰 Deposit করতে Deposit বোতাম চাপুন, তারপর টাকার পরিমাণ লিখুন।\n"
            f"Minimum deposit ৳{get_min_deposit()}।\n"
            f"বিকাশ / নগদ Send Money করুন: {code(get_payment_number())}\n\n"
            "✅ TrxID সেন্ট করেন, আপনার ব্যালেন্স সাথে সাথে এড হয়ে যাবে অটো বট চেকের মাধ্যমে।\n"
            "ধন্যবাদ।"
        )
    if any(k in t for k in ("payment", "bkash", "nagad", "বিকাশ", "নগদ", "পেমেন্ট", "টাকা পাঠ")):
        return (
            "💳 পেমেন্ট করুন:\n"
            f"বিকাশ / নগদ Send Money: {code(get_payment_number())}\n\n"
            "টাকা পাঠানোর পর TrxID এখানে লিখে পাঠান।\n"
            "✅ TrxID সেন্ট করেন, আপনার ব্যালেন্স সাথে সাথে এড হয়ে যাবে অটো বট চেকের মাধ্যমে।"
        )
    if any(k in t for k in ("proxy", "প্রক্সি")):
        return (
            "🌐 Proxy প্যাকেজ:\n"
            f"{price_list_text('proxy')}\n\n"
            "কিনতে নিচের মেনু থেকে Buy Proxy চাপুন।"
        )
    if any(k in t for k in ("price", "dam", "দাম", "প্রাইস", "package", "প্যাকেজ", "list", "লিস্ট")):
        return (
            "📦 VPN প্যাকেজ:\n"
            f"{price_list_text('vpn')}\n\n"
            "কিনতে নিচের মেনু থেকে Buy VPN চাপুন।"
        )
    if any(k in t for k in ("kinbo", "kinte", "kivabe", "কিনবো", "কিনতে", "কিভাবে", "কেমনে", "order", "অর্ডার")):
        return (
            "🛒 কিভাবে কিনবেন:\n"
            "১. নিচের মেনু থেকে Buy VPN বা Buy Proxy চাপুন\n"
            "২. প্যাকেজ বেছে নিন\n"
            "৩. Balance দিয়ে কিনুন, অথবা বিকাশ / নগদে টাকা পাঠিয়ে TrxID পাঠান\n"
            "৪. পেমেন্ট যাচাই হলে অ্যাকাউন্ট পাঠিয়ে দেওয়া হবে"
        )
    if any(k in t for k in ("kobe", "kখন", "কবে", "কখন", "delivery", "ডেলিভারি", "account", "অ্যাকাউন্ট", "পাবো")):
        return (
            "⏳ পেমেন্ট যাচাই হলে যত দ্রুত সম্ভব আপনার VPN / Proxy অ্যাকাউন্ট পাঠিয়ে দেওয়া হবে।\n"
            "দেরি হলে Support-এ মেসেজ করুন।"
        )
    if any(k in t for k in ("balance", "ব্যালেন্স")):
        return (
            "💳 আপনার ব্যালেন্স দেখতে নিচের মেনু থেকে Balance চাপুন।\n"
            f"ব্যালেন্স বাড়াতে Deposit চাপুন। Minimum deposit ৳{get_min_deposit()}।"
        )
    if any(k in t for k in ("support", "help", "সমস্যা", "problem", "kotha", "কথা")):
        return (
            "🎧 Support-এর জন্য এখানে মেসেজ করুন:\n"
            f"👉 {ORDER_LINK}\n"
            "অথবা কমিউনিটি চ্যানেল: https://t.me/socialmarketing22"
        )
    if any(k in t for k in ("referral", "রেফার", "invite", "ইনভাইট")):
        return (
            "🔗 Referral লিংক আর আপনার রেফার কাউন্ট দেখতে নিচের মেনু থেকে Referral চাপুন।\n"
            "নিয়ম: আপনার লিংক দিয়ে আসা বন্ধুদের মোট 10 টা Balance অর্ডার হলে আপনি ৳5 বোনাস পাবেন।"
        )
    if any(k in t for k in ("meyad", "মেয়াদ", "expiry", "শেষ", "sesh")):
        return (
            "📅 প্যাকেজের মেয়াদ শেষ হলে আবার নতুন করে একই প্যাকেজ কিনতে হবে।\n"
            "মেয়াদ শেষ হওয়ার আগেই নতুন প্যাকেজ কিনে রাখতে পারেন।"
        )
    if any(k in t for k in ("hi", "hello", "salam", "সালাম", "হাই", "আসসালামু")):
        return (
            "👋 আসসালামু আলাইকুম! SM SHADIN Shop-এ স্বাগতম।\n"
            "নিচের মেনু থেকে Buy VPN চাপ দিয়ে প্যাকেজ বেছে নিন, "
            "অথবা দাম লিখলে প্যাকেজের দাম দেখতে পাবেন।"
        )
    return None


# ---------------- Text / photo input ----------------

async def handle_payment_proof(update: Update, context: ContextTypes.DEFAULT_TYPE):
    state = context.user_data.get("state")
    package = context.user_data.get("package")
    user = update.message.from_user
    ensure_user(user)
    if not await check_force_join(update.message, context.bot, user.id):
        return

    # Admin Panel-er free-text step (photo asleo ekhane dhora hoy;
    # text message age group -1 handler-e dhora hoyeche).
    if context.user_data.get("admin_state"):
        if await handle_admin_state(update, context):
            return

    # Support: Support button chaple porer message admin-er kache jabe.
    if state == WAITING_SUPPORT:
        if not all_admin_ids():
            await update.message.reply_text(
                "দুঃখিত, এখন Support মেসেজ পাঠানো যাচ্ছে না। সরাসরি এখানে মেসেজ করুন:\n"
                f"👉 {ORDER_LINK}"
            )
            context.user_data.clear()
            return
        if update.message.photo:
            await notify_admins(
                context.bot,
                photo=update.message.photo[-1].file_id,
                caption=(
                    "🎧 নতুন Support মেসেজ!\n"
                    f"👤 কাস্টমার: {esc(customer_label(user))}\n"
                    f"🆔 User ID: {code(user.id)}\n"
                    f"📝 মেসেজ: {esc(update.message.caption or '')}\n"
                    "উত্তর দিতে: /reply "
                    f"{code(user.id)} {esc('<আপনার মেসেজ>')}"
                ),
                parse_mode="HTML",
            )
        else:
            await notify_admins(
                context.bot,
                text=(
                    "🎧 নতুন Support মেসেজ!\n"
                    f"👤 কাস্টমার: {esc(customer_label(user))}\n"
                    f"🆔 User ID: {code(user.id)}\n"
                    f"📝 মেসেজ: {esc(update.message.text)}\n"
                    "উত্তর দিতে: /reply "
                    f"{code(user.id)} {esc('<আপনার মেসেজ>')}"
                ),
                parse_mode="HTML",
            )
        context.user_data.clear()
        await update.message.reply_text(
            "✅ আপনার মেসেজ অ্যাডমিনের কাছে পৌঁছেছে! অ্যাডমিন বট থেকেই উত্তর দেবে।"
        )
        return

    # Step 1: Deposit-er poriman — integer hole BDT (bKash/Nagad),
    # doshomik hole USDT (Binance Pay, 1 USDT = ৳125).
    if state == WAITING_DEPOSIT_AMOUNT:
        if update.message.photo:
            await update.message.reply_text(
                "আগে কত জমা দেবেন, শুধু সংখ্যাটা লিখুন।"
            )
            return
        raw = (update.message.text or "").strip().replace("৳", "").replace("$", "").replace(" ", "")
        if "." in raw:
            try:
                usdt = float(raw)
            except ValueError:
                await update.message.reply_text("শুধু সংখ্যাটা লিখুন।")
                return
            if usdt < 0.20:
                await update.message.reply_text(
                    "Binance Pay minimum deposit 0.20 USDT। 0.20 বা তার বেশি লিখুন।"
                )
                return
            # Paisa hisebe integer math — float rounding jhamela erabe.
            usdt_cents = int(round(usdt * 100))
            amount = (usdt_cents * get_usdt_rate() + 50) // 100
            context.user_data["deposit_amount"] = amount
            context.user_data["deposit_usdt"] = usdt_cents / 100
            context.user_data["deposit_method"] = "binance"
            context.user_data["state"] = WAITING_DEPOSIT_PROOF
            await update.message.reply_text(
                f"💰 {usdt_cents / 100:.2f} USDT (৳{amount}) Deposit করুন Binance Pay দিয়ে:\n"
                f"🟡 Binance UID: {code(get_binance_uid())}\n\n"
                "✅ পেমেন্টের পর Binance Pay Order ID টা এখানে লিখে পাঠান।\n"
                "সঠিক Order ID দিলে বট অটো চেক করে সাথে সাথে ব্যালেন্সে টাকা যোগ করে দেবে। ভুল Order ID দিলে সরাসরি reject হয়ে যাবে।",
                parse_mode="HTML",
            )
            return
        raw_int = raw.replace(",", "")
        try:
            amount = int(raw_int)
        except ValueError:
            await update.message.reply_text(
                "শুধু সংখ্যাটা লিখুন।"
            )
            return
        if amount < get_min_deposit():
            await update.message.reply_text(
                f"Minimum deposit ৳{get_min_deposit()}। {get_min_deposit()} বা তার বেশি লিখুন।"
            )
            return
        context.user_data["deposit_amount"] = amount
        context.user_data["deposit_method"] = "bkash"
        context.user_data["state"] = WAITING_DEPOSIT_PROOF
        await update.message.reply_text(
            f"💰 ৳{amount} Deposit করুন:\n"
            f"বিকাশ / নগদ Send Money করুন: {code(get_payment_number())}\n\n"
            "✅ TrxID সেন্ট করেন, আপনার ব্যালেন্স সাথে সাথে এড হয়ে যাবে অটো বট চেকের মাধ্যমে।\n"
            "ধন্যবাদ।"
            , parse_mode="HTML",
        )
        return

    # Step 2: Deposit-er proman (TrxID / screenshot)
    if state == WAITING_DEPOSIT_PROOF:
        amount = context.user_data.get("deposit_amount", 0)
        method = context.user_data.get("deposit_method", "bkash")
        if not all_admin_ids():
            await update.message.reply_text(
                "দুঃখিত, এখন Deposit নেওয়া যাচ্ছে না। সরাসরি এখানে মেসেজ করুন:\n"
                f"👉 {ORDER_LINK}"
            )
            return
        if update.message.photo:
            trxid = (update.message.caption or "").strip()
        else:
            trxid = (update.message.text or "").strip()
        # ---- SMS AutoPay: text TrxID hole age auto-match check korun ----
        # Binance Pay-te SMS nei, tai auto-match shudhu bKash/Nagad-er jonno.
        if method == "bkash" and not update.message.photo and trxid:
            trxid_clean = trxid.upper().strip()
            if " " in trxid_clean:
                _m = re.search(r"\b[A-Z0-9]{8,12}\b", trxid_clean)
                if _m:
                    trxid_clean = _m.group(0)
            if is_trxid_already_credited(trxid_clean):
                context.user_data.clear()
                await update.message.reply_text(
                    "❌ এই TrxID দিয়ে আগেই ব্যালেন্স দেওয়া হয়েছে।\n"
                    "একই TrxID দুবার ব্যবহার করা যাবে না।\n"
                    "এটা আপনার পেমেন্ট হলে Support-এ মেসেজ করুন।"
                )
                return
            if find_unused_sms(trxid_clean, amount):
                dep_id = create_deposit(user.id, user.username, amount, trxid_clean)
                set_deposit_status(dep_id, "auto_approved")
                mark_sms_used(trxid_clean)
                new_balance = add_balance(user.id, amount)
                context.user_data.clear()
                await update.message.reply_text(
                    f"✅ Auto Payment সফল! ৳{amount} আপনার ব্যালেন্সে যোগ হয়েছে।\n"
                    f"💳 বর্তমান ব্যালেন্স: ৳{new_balance}\n"
                    f"📝 TrxID: {code(trxid_clean)}"
                    , parse_mode="HTML",
                )
                if all_admin_ids():
                    try:
                        await notify_admins(
                            context.bot,
                            text=(
                                "🤖 Auto-credited (SMS match, kono manual kaj lageni)!\n"
                                f"👤 কাস্টমার: {esc(customer_label(user))}\n"
                                f"🆔 User ID: {code(user.id)}\n"
                                f"💵 পরিমাণ: ৳{amount}\n"
                                f"📝 TrxID: {code(trxid_clean)}\n"
                                f"💳 বর্তমান ব্যালেন্স: ৳{new_balance}"
                            ),
                            parse_mode="HTML",
                        )
                    except Exception:
                        pass
                return
        # ---- Binance Pay: Order ID duplicate check (kono SMS auto-match nei) ----
        if method == "binance" and trxid:
            _m = re.search(r"(?:M_)?\d{10,}", trxid.replace(" ", ""), re.IGNORECASE)
            order_id = _m.group(0) if _m else trxid.replace(" ", "")
            if is_trxid_already_credited(order_id):
                context.user_data.clear()
                await update.message.reply_text(
                    "❌ এই Order ID দিয়ে আগেই ব্যালেন্স দেওয়া হয়েছে।\n"
                    "একই Order ID দুবার ব্যবহার করা যাবে না।\n"
                    "এটা আপনার পেমেন্ট হলে Support-এ মেসেজ করুন।"
                )
                return
            trxid = order_id
            # ---- Binance Pay auto-verify (API key set thakle) ----
            # Real Order ID + exact USDT mille AUTO credit; na mille
            # sorasori REJECT, manual request admin-er kache jabe na.
            if BINANCE_API_KEY and BINANCE_API_SECRET and not update.message.photo:
                usdt_value = context.user_data.get("deposit_usdt")
                usdt_cents = int(round(float(usdt_value) * 100)) if usdt_value else 0
                matched, reason = await asyncio.to_thread(
                    verify_binance_pay, order_id, usdt_cents
                )
                if matched:
                    dep_id = create_deposit(
                        user.id, user.username, amount, order_id, "binance"
                    )
                    set_deposit_status(dep_id, "auto_approved")
                    new_balance = add_balance(user.id, amount)
                    context.user_data.clear()
                    await update.message.reply_text(
                        f"✅ Auto Payment সফল! {usdt_cents / 100:.2f} USDT "
                        f"(৳{amount}) আপনার ব্যালেন্সে যোগ হয়েছে।\n"
                        f"💳 বর্তমান ব্যালেন্স: ৳{new_balance}\n"
                        f"📝 Order ID: {code(order_id)}",
                        parse_mode="HTML",
                    )
                    try:
                        await notify_admins(
                            context.bot,
                            text=(
                                "🤖 Auto-credited (Binance Pay API verify, "
                                "manual kaj lageni)!\n"
                                f"👤 কাস্টমার: {esc(customer_label(user))}\n"
                                f"🆔 User ID: {code(user.id)}\n"
                                f"💵 পরিমাণ: {usdt_cents / 100:.2f} USDT = ৳{amount}\n"
                                f"📝 Order ID: {code(order_id)}\n"
                                f"💳 বর্তমান ব্যালেন্স: ৳{new_balance}"
                            ),
                            parse_mode="HTML",
                        )
                    except Exception:
                        pass
                    return
                if reason == "not_found":
                    # Bhul Order ID / bhul poriman: sorasori reject.
                    # State rekhe deoa holo, customer sothik Order ID
                    # abar pathate parbe, amount notun kore likhte hobe na.
                    await update.message.reply_text(
                        "❌ Deposit reject হয়েছে। এই Order ID / পরিমাণ "
                        "Binance Pay-তে পাওয়া যায়নি।\n"
                        "পেমেন্ট করে থাকলে ১ মিনিট অপেক্ষা করে সঠিক "
                        "Order ID টা আবার পাঠান।"
                    )
                    return
                # API error: bhul reject na kore abar chesta korte bola.
                await update.message.reply_text(
                    "⚠️ এখন Binance verify করা যাচ্ছে না। "
                    "একটু পরে একই Order ID টা আবার পাঠান।"
                )
                return
        dep_id = create_deposit(user.id, user.username, amount, trxid, method)
        if method == "binance":
            usdt = context.user_data.get("deposit_usdt")
            usdt_text = f"{usdt:.2f} USDT" if usdt else f"{amount / get_usdt_rate():.2f} USDT"
            caption = (
                "💰 নতুন Deposit Request! (Binance Pay)\n"
                f"👤 কাস্টমার: {esc(customer_label(user))}\n"
                f"🆔 User ID: {code(user.id)}\n"
                f"💵 পরিমাণ: {usdt_text} = ৳{amount} (1 USDT = ৳{get_usdt_rate()})\n"
                f"🟡 Binance UID: {code(get_binance_uid())}\n"
                f"📝 Order ID: {code(trxid) if trxid else '-'}\n"
                "⚠️ Manual check korun — Binance app-e Order ID দেখে verify করুন। SMS auto-match এখানে চলে না।"
            )
        else:
            caption = (
                "💰 নতুন Deposit Request!\n"
                f"👤 কাস্টমার: {esc(customer_label(user))}\n"
                f"🆔 User ID: {code(user.id)}\n"
                f"💵 পরিমাণ: ৳{amount}\n"
                f"📝 TrxID / মেসেজ: {code(trxid) if trxid else '-'}\n"
                "⚠️ Auto-match hoyni (SMS ekhono aseni ba TrxID mileni) — manual check korun."
            )
        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "✅ Approve", callback_data=f"dep_approve:{dep_id}"
                ),
                InlineKeyboardButton(
                    "❌ Reject", callback_data=f"dep_reject:{dep_id}"
                ),
            ]
        ])
        if update.message.photo:
            photo_id = update.message.photo[-1].file_id
            await notify_admins(
                context.bot, photo=photo_id,
                caption=caption, reply_markup=keyboard, parse_mode="HTML",
            )
        else:
            await notify_admins(
                context.bot, text=caption, reply_markup=keyboard, parse_mode="HTML",
            )
        context.user_data.clear()
        if method == "binance":
            await update.message.reply_text(
                "✅ Deposit request পৌঁছেছে! অ্যাডমিন Binance Pay Order ID "
                "চেক করে Approve করলে আপনার ব্যালেন্সে টাকা যোগ হয়ে যাবে।"
            )
        else:
            await update.message.reply_text(
                "✅ Deposit request পৌঁছেছে! SMS-এর সাথে TrxID মেলেনি, তাই "
                "অটো হয়নি — অ্যাডমিন চেক করে Approve করলে "
                "আপনার ব্যালেন্সে টাকা যোগ হয়ে যাবে।"
            )
        return

    # Cash-e Proxy kenar proman (manual jachai)
    proxy = context.user_data.get("proxy")
    if state == WAITING_PROXY_PAYMENT and proxy:
        if not all_admin_ids():
            logger.warning("ADMIN_ID set kora nei, tai proxy order forward kora jayni.")
            await update.message.reply_text(
                "দুঃখিত, এখন অর্ডার নেওয়া যাচ্ছে না। সরাসরি এখানে মেসেজ করুন:\n"
                f"👉 {ORDER_LINK}"
            )
            return
        pname, pduration, pprice = proxy
        pcaption = (
            "🛒 নতুন Proxy অর্ডার!\n"
            f"🌐 প্যাকেজ: {pname} - {pduration}\n"
            f"💰 দাম: ৳{pprice}\n"
            f"👤 কাস্টমার: {esc(customer_label(user))}\n"
            f"🆔 User ID: {code(user.id)}"
        )
        if update.message.photo:
            photo_id = update.message.photo[-1].file_id
            text = update.message.caption or ""
            await notify_admins(
                context.bot,
                photo=photo_id,
                caption=pcaption + (f"\n📝 মেসেজ: {esc(text)}" if text else ""),
                parse_mode="HTML",
            )
        else:
            await notify_admins(
                context.bot,
                text=pcaption + f"\n📝 TrxID / মেসেজ: {code(update.message.text)}",
                parse_mode="HTML",
            )
        record_order(user.id, "Proxy", pname, pduration, pprice, "cash", "pending")
        context.user_data.clear()
        await update.message.reply_text(
            "✅ অর্ডার পৌঁছেছে! আমরা পেমেন্ট যাচাই করে যত দ্রুত সম্ভব "
            "আপনার Proxy details পাঠিয়ে দেবো।"
        )
        return

    # Cash-e VPN kenar proman (ager moto, manual jachai)
    if state != WAITING_PAYMENT or not package:
        # Age preset auto-reply check: keyword mille preset uttor, state clear hobe na
        # jate customer tarporo TrxID / order pathate pare.
        if update.message.text:
            _auto = auto_reply_text(update.message.text)
            if _auto:
                await update.message.reply_text(_auto, parse_mode="HTML")
                return
        if get_setting("away", "off") == "on":
            await update.message.reply_text(
                "⏳ শাদিন ভাই এখন অফলাইন আছেন। অনলাইন আসলে আপনার "
                "মেসেজের রিপ্লাই দেবেন।\n\n"
                "জরুরি হলে Support-এ মেসেজ করুন:\n"
                f"👉 {ORDER_LINK}"
            )
        else:
            await update.message.reply_text(
                "নিচের মেনু থেকে Buy VPN চাপ দিয়ে একটি প্যাকেজ বেছে নিন, "
                "তারপর TrxID বা স্ক্রিনশট পাঠান।"
            )
        return

    name, duration, price = package
    caption = (
        "🛒 নতুন অর্ডার!\n"
        f"📦 প্যাকেজ: {name} - {duration}\n"
        f"💰 দাম: ৳{price}\n"
        f"👤 কাস্টমার: {esc(customer_label(user))}\n"
        f"🆔 User ID: {code(user.id)}"
    )
    if not all_admin_ids():
        logger.warning("ADMIN_ID set kora nei, tai order forward kora jayni.")
        await update.message.reply_text(
            "দুঃখিত, এখন অর্ডার নেওয়া যাচ্ছে না। সরাসরি এখানে মেসেজ করুন:\n"
            f"👉 {ORDER_LINK}"
        )
        return
    if update.message.photo:
        photo_id = update.message.photo[-1].file_id
        text = update.message.caption or ""
        await notify_admins(
            context.bot,
            photo=photo_id,
            caption=caption + (f"\n📝 মেসেজ: {esc(text)}" if text else ""),
            parse_mode="HTML",
        )
    else:
        await notify_admins(
            context.bot,
            text=caption + f"\n📝 TrxID / মেসেজ: {code(update.message.text)}",
            parse_mode="HTML",
        )
    record_order(user.id, "VPN", name, duration, price, "cash", "pending")
    context.user_data.clear()
    await update.message.reply_text(
        "✅ অর্ডার পৌঁছেছে! আমরা পেমেন্ট যাচাই করে যত দ্রুত সম্ভব "
        "আপনার VPN অ্যাকাউন্ট পাঠিয়ে দেবো।"
    )


async def handle_unknown(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Auto reply: oporichito command / sticker / voice / file ele
    chup na theke menu-r dike nirdesh dao. Shudhu private chat-e."""
    if update.message is None or (
        update.message.chat and update.message.chat.type != "private"
    ):
        return
    user = update.message.from_user
    ensure_user(user)
    if not await check_force_join(update.message, context.bot, user.id):
        return
    await update.message.reply_text(
        "👋 আমি এই মেসেজটা বুঝতে পারিনি।\n"
        "নিচের মেনু থেকে অপশন বেছে নিন, অথবা মেনু আবার পেতে "
        "/start লিখুন।\n"
        "সাহায্য লাগলে Support বাটনে চাপ দিন।",
        reply_markup=main_menu_for(user.id),
    )


async def _global_error_handler(update, context):
    """Kono handler-e somossa hole bot chup thakbe na — log kore
    user-ke janiye debe, porer tap abar kaj korbe."""
    logger.warning("Handler error: %s", context.error)
    try:
        if update is not None and getattr(update, "message", None):
            await update.message.reply_text("একটু সমস্যা হয়েছে, আবার চাপ দিন।")
    except Exception:
        pass


def main():
    if not BOT_TOKEN:
        raise SystemExit("BOT_TOKEN environment variable set kora nei!")
    start_health_server()  # age health server, nahole Render restart kore dey
    init_db()
    app = ApplicationBuilder().token(BOT_TOKEN).concurrent_updates(True).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("packages", packages_command))
    app.add_handler(CommandHandler("support", support_command))
    app.add_handler(CommandHandler("addbalance", addbalance_command))
    app.add_handler(CommandHandler("exportbalances", exportbalances_command))
    app.add_handler(CommandHandler("exportusers", exportusers_command))
    app.add_handler(CommandHandler("importusers", importusers_command))
    app.add_handler(CommandHandler("broadcast", broadcast_command))
    app.add_handler(CommandHandler("updatenotice", updatenotice_command))
    app.add_handler(CommandHandler("sendvpn", sendvpn_command))
    app.add_handler(CommandHandler("sendproxy", sendproxy_command))
    app.add_handler(CommandHandler("users", users_command))
    app.add_handler(CommandHandler("away", away_command))
    app.add_handler(CommandHandler("reply", reply_command))
    app.add_handler(CommandHandler("stats", stats_command))
    app.add_handler(CommandHandler("binancecheck", binancecheck_command))
    app.add_handler(CommandHandler("admin", admin_command))
    app.add_handler(CommandHandler("importproducts", importproducts_command))
    # Admin Panel-er step-er text menu button-er age dhora hoy (group -1),
    # jate step-er lekha menu-te na chole jay. Step na thakle kichu hoy na.
    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND, handle_admin_state_message
        ),
        group=-1,
    )
    app.add_handler(MessageHandler(filters.Regex("Buy VPN"), menu_buy_vpn))
    app.add_handler(MessageHandler(filters.Regex("Buy Proxy"), menu_buy_proxy))
    app.add_handler(MessageHandler(filters.Regex("Balance"), menu_balance))
    app.add_handler(MessageHandler(filters.Regex("Deposit"), menu_deposit))
    app.add_handler(MessageHandler(filters.Regex("Referral"), menu_referral))
    app.add_handler(MessageHandler(filters.Regex("Support"), menu_support))
    app.add_handler(MessageHandler(filters.Regex("আমার অর্ডার"), menu_my_orders))
    app.add_handler(MessageHandler(filters.Regex("Admin Panel"), admin_panel_menu))
    app.add_handler(CallbackQueryHandler(verify_join_callback, pattern=r"^verify_join$"))
    app.add_handler(CallbackQueryHandler(package_selected, pattern=r"^pkg:\d+$"))
    app.add_handler(CallbackQueryHandler(pay_with_balance, pattern=r"^paybal:\d+$"))
    app.add_handler(CallbackQueryHandler(pay_with_cash, pattern=r"^paycash:\d+$"))
    app.add_handler(CallbackQueryHandler(back_to_list, pattern=r"^back$"))
    app.add_handler(CallbackQueryHandler(proxy_selected, pattern=r"^proxy:\d+$"))
    app.add_handler(CallbackQueryHandler(pay_proxy_with_balance, pattern=r"^proxpaybal:\d+$"))
    app.add_handler(CallbackQueryHandler(pay_proxy_with_cash, pattern=r"^proxpaycash:\d+$"))
    app.add_handler(CallbackQueryHandler(back_to_proxy_list, pattern=r"^proxyback$"))
    app.add_handler(CallbackQueryHandler(approve_deposit, pattern=r"^dep_approve:\d+$"))
    app.add_handler(CallbackQueryHandler(reject_deposit, pattern=r"^dep_reject:\d+$"))
    app.add_handler(CallbackQueryHandler(admin_callback, pattern=r"^adm:"))
    app.add_handler(MessageHandler(filters.Document.ALL, handle_admin_document))
    app.add_handler(
        MessageHandler(
            filters.PHOTO | (filters.TEXT & ~filters.COMMAND),
            handle_payment_proof,
        )
    )
    # Auto reply catch-all: uporer kono handler-e na porle (oporichito
    # command, sticker, voice, audio ityadi) shesh-e eta cholbe.
    app.add_handler(MessageHandler(filters.ALL & ~filters.StatusUpdate.ALL, handle_unknown))
    try:
        asyncio.get_event_loop()
    except RuntimeError:
        asyncio.set_event_loop(asyncio.new_event_loop())
    app.add_error_handler(_global_error_handler)
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()

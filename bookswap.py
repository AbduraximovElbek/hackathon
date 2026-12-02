import html
import json
import sqlite3
import threading
import time
import urllib.request
from datetime import datetime, timedelta
import telebot
from telebot import types

# ==================== SOZLAMALAR ====================
TOKEN = "9132617343:AAG1wX3nU_iuhuk8vmqRtmkOSuJwv4y-m0c"
NETLIFY_URL = "https://bookswapuz.netlify.app"
CHANNEL_USERNAME = "@BookSwap_Uzcom"
CHANNEL_URL = "https://t.me/BookSwap_Uzcom"
ADMIN_ID = 0  # O'z Telegram ID raqamingizni yozing (/myid yuborsangiz bot ko'rsatadi)

bot = telebot.TeleBot(TOKEN, parse_mode="HTML")
db_lock = threading.Lock()

try:
    BOT_USERNAME = bot.get_me().username
except Exception:
    BOT_USERNAME = "BookSwapUzBot"


def esc(text):
    return html.escape(str(text or ""))


# ==================== KANALGA OBUNANI TEKSHIRISH ====================
def is_subscribed(user_id):
    try:
        member = bot.get_chat_member(CHANNEL_USERNAME, user_id)
        return member.status in ("member", "administrator", "creator")
    except Exception as e:
        print(f"[OGOHLANTIRISH] Kanal a'zoligini tekshirib bo'lmadi ({CHANNEL_USERNAME}): {e}")
        return False


def send_subscription_prompt(chat_id, payload=""):
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(
        types.InlineKeyboardButton("📢 Kanalga obuna bo'lish", url=CHANNEL_URL),
        types.InlineKeyboardButton("✅ Obunani tekshirish", callback_data=f"checksub:{payload}"),
    )
    bot.send_message(
        chat_id,
        f"👋 <b>BookSwap</b> botidan foydalanish uchun avval rasmiy kanalimizga obuna bo‘ling:\n\n"
        f"👉 {CHANNEL_USERNAME}\n\n"
        f"Obuna bo‘lgach, pastdagi <b>«✅ Obunani tekshirish»</b> tugmasini bosing.",
        reply_markup=kb,
    )


# ==================== MA'LUMOTLAR BAZASI (SQLite) ====================
def get_db():
    conn = sqlite3.connect("bookswap.db", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db_lock:
        conn = get_db()
        cur = conn.cursor()

        cur.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                full_name TEXT,
                username TEXT,
                city TEXT DEFAULT 'Urganch',
                points INTEGER DEFAULT 0,
                swaps_count INTEGER DEFAULT 0,
                donations_count INTEGER DEFAULT 0,
                referred_by INTEGER,
                joined_at TEXT
            )
        """)

        cur.execute("""
            CREATE TABLE IF NOT EXISTS books (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner_id INTEGER,
                title TEXT,
                author TEXT,
                city TEXT,
                photo_id TEXT,
                cover_url TEXT,
                status TEXT DEFAULT 'approved',
                created_at TEXT
            )
        """)

        cur.execute("""
            CREATE TABLE IF NOT EXISTS wishlist (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                keyword TEXT,
                created_at TEXT
            )
        """)

        cur.execute("""
            CREATE TABLE IF NOT EXISTS swaps (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                book_id INTEGER,
                owner_id INTEGER,
                requester_id INTEGER,
                status TEXT DEFAULT 'pending',
                loan_days INTEGER DEFAULT 0,
                due_date TEXT,
                reminded INTEGER DEFAULT 0,
                created_at TEXT
            )
        """)

        cur.execute("""
            CREATE TABLE IF NOT EXISTS charity (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT,
                collected INTEGER DEFAULT 0,
                target INTEGER DEFAULT 100
            )
        """)

        if cur.execute("SELECT COUNT(*) FROM books").fetchone()[0] == 0:
            now = datetime.now().strftime("%Y-%m-%d %H:%M")
            cur.executemany(
                "INSERT INTO books (owner_id, title, author, city, photo_id, cover_url, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (0, "Atom odatlar (Atomic Habits)", "Jeyms Klir", "Urganch", "", "", "approved", now),
                    (0, "O'tkan kunlar", "Abdulla Qodiriy", "Toshkent", "", "", "approved", now),
                    (0, "Sariq devni minib", "Xudoyberdi To'xtaboyev", "Urganch", "", "", "approved", now),
                ],
            )

        if cur.execute("SELECT COUNT(*) FROM charity").fetchone()[0] == 0:
            cur.executemany(
                "INSERT INTO charity (title, collected, target) VALUES (?, ?, ?)",
                [
                    ("Urganch maktab kutubxonalari uchun kitob yig'imi", 142, 300),
                    ("Bolalar uyi uchun ertak va badiiy adabiyotlar", 85, 150),
                ],
            )

        conn.commit()
        conn.close()


def register_user(user, referred_by=None):
    with db_lock:
        conn = get_db()
        cur = conn.cursor()
        existing = cur.execute("SELECT * FROM users WHERE user_id = ?", (user.id,)).fetchone()
        if not existing:
            now = datetime.now().strftime("%Y-%m-%d %H:%M")
            cur.execute(
                "INSERT INTO users (user_id, full_name, username, referred_by, joined_at) VALUES (?, ?, ?, ?, ?)",
                (user.id, user.full_name, user.username or "", referred_by, now),
            )
            if referred_by and referred_by != user.id:
                ref_user = cur.execute("SELECT * FROM users WHERE user_id = ?", (referred_by,)).fetchone()
                if ref_user:
                    cur.execute("UPDATE users SET points = points + 15 WHERE user_id = ?", (referred_by,))
                    try:
                        bot.send_message(
                            referred_by,
                            f"🎉 Sizning referal havolangiz orqali <b>{esc(user.full_name)}</b> qo‘shildi! Sizga <b>+15 ball</b> berildi.",
                        )
                    except Exception:
                        pass
            conn.commit()
        conn.close()


# ==================== ASOSIY MENYU VA START ====================
def main_reply_keyboard():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    kb.add(
        types.KeyboardButton("➕ Kitob qo'shish"),
        types.KeyboardButton("🔢 ISBN skaner"),
        types.KeyboardButton("🔔 Kutayotgan kitobim"),
        types.KeyboardButton("🏆 Top kitobxonlar"),
        types.KeyboardButton("🎁 Xayriya aksiyalari"),
        types.KeyboardButton("🔗 Do'stlarni taklif qilish"),
    )
    return kb


def complete_start(chat_id, user, payload=""):
    referred_by = None
    if payload.startswith("ref_"):
        try:
            referred_by = int(payload.replace("ref_", ""))
        except ValueError:
            pass

    register_user(user, referred_by=referred_by)

    if payload.startswith("book_"):
        try:
            book_id = int(payload.replace("book_", ""))
            send_book_card(chat_id, book_id)
            return
        except ValueError:
            pass

    inline_kb = types.InlineKeyboardMarkup(row_width=1)
    inline_kb.add(
        types.InlineKeyboardButton("📚 BookSwap'ni ochish", web_app=types.WebAppInfo(url=NETLIFY_URL)),
        types.InlineKeyboardButton("🔍 Chatda kitob qidirish (Inline)", switch_inline_query_current_chat=" "),
    )

    bot.send_message(
        chat_id,
        "Welcome to BookSwap! 📚\n\n"
        "Kitoblarni bepul almashing, yangi asarlar kashf eting va xayriya aksiyalarida qatnashing.",
        reply_markup=inline_kb,
    )
    bot.send_message(
        chat_id,
        "Quyidagi menyudan kerakli bo‘limni tanlang (bekor qilish uchun /cancel):",
        reply_markup=main_reply_keyboard(),
    )


@bot.message_handler(commands=["start"])
def handle_start(message):
    args = message.text.split()
    payload = args[1] if len(args) > 1 else ""

    if not is_subscribed(message.from_user.id):
        send_subscription_prompt(message.chat.id, payload)
        return

    complete_start(message.chat.id, message.from_user, payload)


@bot.callback_query_handler(func=lambda c: c.data.startswith("checksub:"))
def handle_check_subscription(call):
    payload = call.data.split(":", 1)[1]
    if is_subscribed(call.from_user.id):
        bot.answer_callback_query(call.id, "✅ Obuna tasdiqlandi! Xush kelibsiz!")
        try:
            bot.delete_message(call.message.chat.id, call.message.message_id)
        except Exception:
            pass
        complete_start(call.message.chat.id, call.from_user, payload)
    else:
        bot.answer_callback_query(
            call.id,
            "❌ Siz hali @BookSwap_Uzcom kanaliga obuna bo‘lmadingiz! Avval obuna bo‘ling.",
            show_alert=True,
        )


@bot.message_handler(commands=["myid"])
def handle_myid(message):
    bot.send_message(message.chat.id, f"Sizning Telegram ID raqamingiz: <code>{message.from_user.id}</code>")


@bot.message_handler(commands=["cancel"])
def handle_cancel(message):
    bot.clear_step_handler_by_chat_id(message.chat.id)
    bot.send_message(message.chat.id, "❌ Amal bekor qilindi.", reply_markup=main_reply_keyboard())


def send_book_card(chat_id, book_id):
    with db_lock:
        conn = get_db()
        book = conn.execute("SELECT * FROM books WHERE id = ? AND status = 'approved'", (book_id,)).fetchone()
        conn.close()

    if not book:
        bot.send_message(chat_id, "😕 Ushbu kitob topilmadi yoki hali tasdiqlanmagan.")
        return

    caption = (
        f"📖 <b>{esc(book['title'])}</b>\n"
        f"✍️ Muallif: {esc(book['author'])}\n"
        f"📍 Shahar: {esc(book['city'])}\n"
        f"🔗 Ulashish havolasi: <code>https://t.me/{BOT_USERNAME}?start=book_{book['id']}</code>"
    )
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(
        types.InlineKeyboardButton("🔄 Almashish so'rash", callback_data=f"req_swap_{book['id']}"),
        types.InlineKeyboardButton("📱 Ilovada ko'rish", web_app=types.WebAppInfo(url=f"{NETLIFY_URL}?book={book['id']}")),
    )

    if book["photo_id"]:
        bot.send_photo(chat_id, book["photo_id"], caption=caption, reply_markup=kb)
    elif book["cover_url"]:
        bot.send_photo(chat_id, book["cover_url"], caption=caption, reply_markup=kb)
    else:
        bot.send_message(chat_id, caption, reply_markup=kb)


# ==================== 1. KITOB QO'SHISH VA MODERATSIYA ====================
@bot.message_handler(commands=["add"])
@bot.message_handler(func=lambda m: m.text == "➕ Kitob qo'shish")
def start_add_book(message):
    if not is_subscribed(message.from_user.id):
        return send_subscription_prompt(message.chat.id)
    register_user(message.from_user)
    msg = bot.send_message(
        message.chat.id,
        "📸 <b>1/4-qadam:</b> Kitob muqovasining rasmini yuboring (rasm bo'lmasa <code>o'tkazish</code> deb yozing):",
    )
    bot.register_next_step_handler(msg, step_book_photo)


def step_book_photo(message):
    if message.text and message.text.startswith("/"):
        return handle_cancel(message)
    photo_id = message.photo[-1].file_id if message.photo else ""
    msg = bot.send_message(message.chat.id, "📖 <b>2/4-qadam:</b> Kitob nomini kiriting:")
    bot.register_next_step_handler(msg, step_book_title, photo_id)


def step_book_title(message, photo_id):
    if not message.text or message.text.startswith("/"):
        return handle_cancel(message)
    title = message.text.strip()
    msg = bot.send_message(message.chat.id, "✍️ <b>3/4-qadam:</b> Muallif ism-sharifini kiriting:")
    bot.register_next_step_handler(msg, step_book_author, photo_id, title)


def step_book_author(message, photo_id, title):
    if not message.text or message.text.startswith("/"):
        return handle_cancel(message)
    author = message.text.strip()
    msg = bot.send_message(message.chat.id, "📍 <b>4/4-qadam:</b> Qaysi shahardasiz? (masalan: Urganch):")
    bot.register_next_step_handler(msg, step_book_city, photo_id, title, author)


def step_book_city(message, photo_id, title, author):
    if not message.text or message.text.startswith("/"):
        return handle_cancel(message)
    city = message.text.strip()
    save_new_book(message.from_user, title, author, city, photo_id=photo_id)


def save_new_book(user, title, author, city, photo_id="", cover_url=""):
    needs_moderation = ADMIN_ID != 0 and user.id != ADMIN_ID
    status = "pending" if needs_moderation else "approved"
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    with db_lock:
        conn = get_db()
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO books (owner_id, title, author, city, photo_id, cover_url, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (user.id, title, author, city, photo_id, cover_url, status, now),
        )
        book_id = cur.lastrowid
        cur.execute("UPDATE users SET points = points + 5 WHERE user_id = ?", (user.id,))
        conn.commit()
        conn.close()

    if needs_moderation:
        bot.send_message(
            user.id,
            f"⏳ <b>«{esc(title)}»</b> moderatsiyaga yuborildi. Admin tasdiqlagach barchaga ko‘rinadi!",
            reply_markup=main_reply_keyboard(),
        )
        mod_kb = types.InlineKeyboardMarkup()
        mod_kb.add(
            types.InlineKeyboardButton("✅ Tasdiqlash", callback_data=f"mod_ok_{book_id}"),
            types.InlineKeyboardButton("❌ O'chirish", callback_data=f"mod_no_{book_id}"),
        )
        mod_text = (
            f"🛡 <b>Yangi e'lon moderatsiyasi</b>\n\n"
            f"📖 Kitob: <b>{esc(title)}</b>\n"
            f"✍️ Muallif: {esc(author)}\n"
            f"📍 Shahar: {esc(city)}\n"
            f"👤 Egasi: {esc(user.full_name)} (<code>{user.id}</code>)"
        )
        if photo_id:
            bot.send_photo(ADMIN_ID, photo_id, caption=mod_text, reply_markup=mod_kb)
        else:
            bot.send_message(ADMIN_ID, mod_text, reply_markup=mod_kb)
    else:
        bot.send_message(
            user.id,
            f"✅ <b>«{esc(title)}»</b> muvaffaqiyatli joylandi! (+5 ball)\n"
            f"🔗 Ulashish havolasi: <code>https://t.me/{BOT_USERNAME}?start=book_{book_id}</code>",
            reply_markup=main_reply_keyboard(),
        )
        notify_wishlist_matches(book_id, title, author, city, user.id)


@bot.callback_query_handler(func=lambda c: c.data.startswith("mod_"))
def handle_moderation(call):
    if ADMIN_ID != 0 and call.from_user.id != ADMIN_ID:
        bot.answer_callback_query(call.id, "Faqat admin uchun!")
        return

    parts = call.data.split("_")
    action, book_id = parts[1], int(parts[2])

    with db_lock:
        conn = get_db()
        book = conn.execute("SELECT * FROM books WHERE id = ?", (book_id,)).fetchone()
        if not book:
            conn.close()
            bot.answer_callback_query(call.id, "Kitob topilmadi.")
            return

        if action == "ok":
            conn.execute("UPDATE books SET status = 'approved' WHERE id = ?", (book_id,))
            conn.commit()
            conn.close()
            bot.answer_callback_query(call.id, "Tasdiqlandi!")
            bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=None)
            try:
                bot.send_message(
                    book["owner_id"],
                    f"🎉 <b>«{esc(book['title'])}»</b> e'loningiz tasdiqlandi!\n"
                    f"🔗 Havola: <code>https://t.me/{BOT_USERNAME}?start=book_{book_id}</code>",
                )
            except Exception:
                pass
            notify_wishlist_matches(book_id, book["title"], book["author"], book["city"], book["owner_id"])
        else:
            conn.execute("DELETE FROM books WHERE id = ?", (book_id,))
            conn.commit()
            conn.close()
            bot.answer_callback_query(call.id, "O'chirildi!")
            bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=None)
            try:
                bot.send_message(book["owner_id"], f"❌ <b>«{esc(book['title'])}»</b> e'loningiz rad etildi.")
            except Exception:
                pass


# ==================== 2. ISBN SKANERI ====================
@bot.message_handler(commands=["isbn"])
@bot.message_handler(func=lambda m: m.text == "🔢 ISBN skaner")
def start_isbn_lookup(message):
    if not is_subscribed(message.from_user.id):
        return send_subscription_prompt(message.chat.id)
    register_user(message.from_user)
    msg = bot.send_message(
        message.chat.id,
        "🔢 Kitob orqasidagi <b>10 yoki 13 xonali ISBN</b> raqamini kiriting (masalan: <code>9780735211292</code>):",
    )
    bot.register_next_step_handler(msg, process_isbn)


def fetch_book_by_isbn(isbn_clean):
    try:
        url = f"https://www.googleapis.com/books/v1/volumes?q=isbn:{isbn_clean}"
        req = urllib.request.urlopen(url, timeout=6)
        data = json.loads(req.read().decode("utf-8"))
        if data.get("totalItems", 0) > 0:
            info = data["items"][0]["volumeInfo"]
            title = info.get("title", "")
            authors = ", ".join(info.get("authors", ["Noma'lum muallif"]))
            cover = info.get("imageLinks", {}).get("thumbnail", "").replace("http://", "https://")
            if title:
                return title, authors, cover
    except Exception:
        pass

    try:
        url = f"https://openlibrary.org/api/books?bibkeys=ISBN:{isbn_clean}&format=json&jscmd=data"
        req = urllib.request.urlopen(url, timeout=6)
        data = json.loads(req.read().decode("utf-8"))
        key = f"ISBN:{isbn_clean}"
        if key in data:
            info = data[key]
            title = info.get("title", "")
            authors = ", ".join([a["name"] for a in info.get("authors", [])]) or "Noma'lum muallif"
            cover = info.get("cover", {}).get("large", "")
            if title:
                return title, authors, cover
    except Exception:
        pass

    return None


def process_isbn(message):
    if not message.text or message.text.startswith("/"):
        return handle_cancel(message)
    isbn_clean = "".join(ch for ch in message.text if ch.isdigit() or ch.upper() == "X")
    if len(isbn_clean) not in (10, 13):
        bot.send_message(message.chat.id, "⚠️ ISBN 10 yoki 13 ta belgidan iborat bo‘lishi kerak. Qayta urinib ko‘ring: /isbn")
        return

    bot.send_message(message.chat.id, "🔎 Xalqaro kitob bazasidan qidirilmoqda...")
    result = fetch_book_by_isbn(isbn_clean)
    if not result:
        bot.send_message(
            message.chat.id,
            "😕 Ushbu ISBN bo‘yicha ma’lumot topilmadi. Kitobni qo‘lda qo‘shish uchun <b>➕ Kitob qo'shish</b> tugmasini bosing.",
        )
        return

    title, author, cover = result
    msg = bot.send_message(
        message.chat.id,
        f"✅ <b>Kitob topildi!</b>\n\n"
        f"📖 Nomi: <b>{esc(title)}</b>\n"
        f"✍️ Muallif: <b>{esc(author)}</b>\n\n"
        f"📍 Joylash uchun shahringiz nomini yozing (masalan: <code>Urganch</code>):",
    )
    bot.register_next_step_handler(msg, step_isbn_city, title, author, cover)


def step_isbn_city(message, title, author, cover):
    if not message.text or message.text.startswith("/"):
        return handle_cancel(message)
    save_new_book(message.from_user, title, author, message.text.strip(), cover_url=cover)


# ==================== 3. KUTAYOTGAN KITOBIM (WISHLIST) ====================
@bot.message_handler(commands=["wish"])
@bot.message_handler(func=lambda m: m.text == "🔔 Kutayotgan kitobim")
def start_wishlist(message):
    if not is_subscribed(message.from_user.id):
        return send_subscription_prompt(message.chat.id)
    register_user(message.from_user)
    msg = bot.send_message(
        message.chat.id,
        "🔔 Qaysi kitobni qidiryapsiz? Nomini yozing — platformaga joylanishi bilanoq sizga xabar beraman:",
    )
    bot.register_next_step_handler(msg, save_wishlist)


def save_wishlist(message):
    if not message.text or message.text.startswith("/"):
        return handle_cancel(message)
    keyword = message.text.strip()
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    with db_lock:
        conn = get_db()
        conn.execute("INSERT INTO wishlist (user_id, keyword, created_at) VALUES (?, ?, ?)", (message.from_user.id, keyword, now))
        matches = conn.execute(
            "SELECT * FROM books WHERE status = 'approved' AND LOWER(title) LIKE ?",
            (f"%{keyword.lower()}%",),
        ).fetchall()
        conn.commit()
        conn.close()

    bot.send_message(
        message.chat.id,
        f"✅ <b>«{esc(keyword)}»</b> kutish ro‘yxatiga qo‘shildi!",
        reply_markup=main_reply_keyboard(),
    )
    if matches:
        bot.send_message(message.chat.id, f"🎉 Darvoqe, hozir bazada <b>{len(matches)} ta</b> mos kitob bor:")
        for b in matches[:3]:
            send_book_card(message.chat.id, b["id"])


def notify_wishlist_matches(book_id, title, author, city, owner_id):
    with db_lock:
        conn = get_db()
        wishes = conn.execute("SELECT DISTINCT user_id, keyword FROM wishlist").fetchall()
        conn.close()

    for w in wishes:
        if w["user_id"] != owner_id and w["keyword"].lower() in title.lower():
            try:
                kb = types.InlineKeyboardMarkup()
                kb.add(types.InlineKeyboardButton("📖 Kitobni ko'rish", callback_data=f"view_book_{book_id}"))
                bot.send_message(
                    w["user_id"],
                    f"🔔 <b>Siz kutayotgan kitob qo‘shildi!</b>\n\n"
                    f"📖 <b>{esc(title)}</b> — {esc(author)}\n"
                    f"📍 Shahar: {esc(city)}",
                    reply_markup=kb,
                )
            except Exception:
                pass


@bot.callback_query_handler(func=lambda c: c.data.startswith("view_book_"))
def handle_view_book_cb(call):
    book_id = int(call.data.replace("view_book_", ""))
    bot.answer_callback_query(call.id)
    send_book_card(call.message.chat.id, book_id)


# ==================== 4. ALMASHISH SO'ROVLARI VA LOKATSIYA ====================
@bot.callback_query_handler(func=lambda c: c.data.startswith("req_swap_"))
def handle_request_swap(call):
    if not is_subscribed(call.from_user.id):
        bot.answer_callback_query(call.id, "Avval @BookSwap_Uzcom kanaliga obuna bo'ling!", show_alert=True)
        return send_subscription_prompt(call.message.chat.id)

    register_user(call.from_user)
    book_id = int(call.data.replace("req_swap_", ""))
    requester = call.from_user

    with db_lock:
        conn = get_db()
        book = conn.execute("SELECT * FROM books WHERE id = ?", (book_id,)).fetchone()
        if not book:
            conn.close()
            bot.answer_callback_query(call.id, "Kitob topilmadi.")
            return
        if book["owner_id"] == requester.id:
            conn.close()
            bot.answer_callback_query(call.id, "Bu sizning o'z kitobingiz!")
            return
        if book["owner_id"] == 0:
            conn.close()
            bot.answer_callback_query(call.id, "Namunaviy kitob. Yangi qo'shilgan kitoblarni tanlang!")
            return

        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO swaps (book_id, owner_id, requester_id, status, created_at) VALUES (?, ?, ?, 'pending', ?)",
            (book_id, book["owner_id"], requester.id, now),
        )
        swap_id = cur.lastrowid
        conn.commit()
        conn.close()

    bot.answer_callback_query(call.id, "So'rov yuborildi!")
    bot.send_message(requester.id, f"📨 <b>«{esc(book['title'])}»</b> kitobi egasiga almashish so‘rovi yuborildi!")

    owner_kb = types.InlineKeyboardMarkup(row_width=2)
    owner_kb.add(
        types.InlineKeyboardButton("✅ Doimiy almashish", callback_data=f"swap_acc_{swap_id}_0"),
        types.InlineKeyboardButton("📅 14 kunga o'qishga", callback_data=f"swap_acc_{swap_id}_14"),
        types.InlineKeyboardButton("❌ Rad etish", callback_data=f"swap_dec_{swap_id}"),
    )
    uname = f"@{requester.username}" if requester.username else esc(requester.full_name)
    bot.send_message(
        book["owner_id"],
        f"🔄 <b>Yangi almashish so‘rovi!</b>\n\n"
        f"📖 Kitob: <b>{esc(book['title'])}</b>\n"
        f"👤 So‘rovchi: <b>{esc(requester.full_name)}</b> ({uname})\n\n"
        f"Almashish turini tanlang:",
        reply_markup=owner_kb,
    )


@bot.callback_query_handler(func=lambda c: c.data.startswith("swap_"))
def handle_swap_decision(call):
    parts = call.data.split("_")
    decision, swap_id = parts[1], int(parts[2])
    loan_days = int(parts[3]) if len(parts) > 3 else 0

    with db_lock:
        conn = get_db()
        swap = conn.execute("SELECT * FROM swaps WHERE id = ?", (swap_id,)).fetchone()
        if not swap or swap["status"] != "pending":
            conn.close()
            bot.answer_callback_query(call.id, "Bu so'rov allaqachon ko'rib chiqilgan.")
            return

        book = conn.execute("SELECT * FROM books WHERE id = ?", (swap["book_id"],)).fetchone()
        if decision == "acc":
            due_date = (datetime.now() + timedelta(days=loan_days)).strftime("%Y-%m-%d %H:%M") if loan_days > 0 else ""
            conn.execute(
                "UPDATE swaps SET status = 'accepted', loan_days = ?, due_date = ? WHERE id = ?",
                (loan_days, due_date, swap_id),
            )
            conn.execute(
                "UPDATE users SET swaps_count = swaps_count + 1, points = points + 10 WHERE user_id IN (?, ?)",
                (swap["owner_id"], swap["requester_id"]),
            )
            conn.commit()
            conn.close()

            bot.answer_callback_query(call.id, "Almashish tasdiqlandi!")
            bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=None)

            term_text = f"14 kun muddatga (qaytarish: {due_date[:10]})" if loan_days > 0 else "doimiy almashishga"
            loc_kb = types.ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=True)
            loc_kb.add(types.KeyboardButton("📍 Uchrashuv lokatsiyasini yuborish", request_location=True))

            for uid in (swap["owner_id"], swap["requester_id"]):
                try:
                    bot.send_message(
                        uid,
                        f"🤝 <b>«{esc(book['title'])}»</b> bo‘yicha almashish tasdiqlandi ({term_text})!\n"
                        f"Uchrashuv joyini kelishish uchun pastdagi tugma orqali lokatsiya yuborishingiz mumkin:",
                        reply_markup=loc_kb,
                    )
                except Exception:
                    pass
        else:
            conn.execute("UPDATE swaps SET status = 'declined' WHERE id = ?", (swap_id,))
            conn.commit()
            conn.close()
            bot.answer_callback_query(call.id, "Rad etildi.")
            bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=None)
            try:
                bot.send_message(swap["requester_id"], f"❌ <b>«{esc(book['title'])}»</b> bo‘yicha almashish so‘rovingiz rad etildi.")
            except Exception:
                pass


@bot.message_handler(content_types=["location"])
def handle_meeting_location(message):
    sender_id = message.from_user.id
    with db_lock:
        conn = get_db()
        swap = conn.execute(
            "SELECT * FROM swaps WHERE status = 'accepted' AND (owner_id = ? OR requester_id = ?) ORDER BY id DESC LIMIT 1",
            (sender_id, sender_id),
        ).fetchone()
        conn.close()

    if not swap:
        bot.send_message(sender_id, "📍 Lokatsiya qabul qilindi, lekin faol almashish topilmadi.", reply_markup=main_reply_keyboard())
        return

    partner_id = swap["requester_id"] if swap["owner_id"] == sender_id else swap["owner_id"]
    try:
        bot.send_message(partner_id, f"📍 <b>{esc(message.from_user.full_name)}</b> uchrashuv nuqtasi lokatsiyasini yubordi:")
        bot.send_location(partner_id, message.location.latitude, message.location.longitude)
        bot.send_message(sender_id, "✅ Uchrashuv lokatsiyasi suhbatdoshingizga yuborildi!", reply_markup=main_reply_keyboard())
    except Exception:
        bot.send_message(sender_id, "⚠️ Lokatsiyani yuborishda xatolik yuz berdi.", reply_markup=main_reply_keyboard())


# ==================== 5. INLINE QIDIRUV (@bot_nomi kitob) ====================
@bot.inline_handler(lambda query: True)
def handle_inline_query(inline_query):
    q = inline_query.query.strip().lower()
    with db_lock:
        conn = get_db()
        if q:
            books = conn.execute(
                "SELECT * FROM books WHERE status = 'approved' AND (LOWER(title) LIKE ? OR LOWER(author) LIKE ? OR LOWER(city) LIKE ?) LIMIT 15",
                (f"%{q}%", f"%{q}%", f"%{q}%"),
            ).fetchall()
        else:
            books = conn.execute("SELECT * FROM books WHERE status = 'approved' ORDER BY id DESC LIMIT 10").fetchall()
        conn.close()

    results = []
    for b in books:
        kb = types.InlineKeyboardMarkup()
        kb.add(
            types.InlineKeyboardButton(
                "📚 Ko'rish / Almashish",
                url=f"https://t.me/{BOT_USERNAME}?start=book_{b['id']}",
            )
        )
        results.append(
            types.InlineQueryResultArticle(
                id=str(b["id"]),
                title=f"📖 {b['title']}",
                description=f"✍️ {b['author']} • 📍 {b['city']}",
                input_message_content=types.InputTextMessageContent(
                    f"📚 <b>BookSwap — Bepul kitob almashish</b>\n\n"
                    f"📖 <b>{esc(b['title'])}</b>\n"
                    f"✍️ Muallif: {esc(b['author'])}\n"
                    f"📍 Shahar: {esc(b['city'])}",
                    parse_mode="HTML",
                ),
                reply_markup=kb,
            )
        )

    bot.answer_inline_query(inline_query.id, results, cache_time=5)


# ==================== 6. REYTING, XAYRIYA, REFERAL VA SHIKOYAT ====================
@bot.message_handler(commands=["top"])
@bot.message_handler(func=lambda m: m.text == "🏆 Top kitobxonlar")
def handle_top_readers(message):
    if not is_subscribed(message.from_user.id):
        return send_subscription_prompt(message.chat.id)
    with db_lock:
        conn = get_db()
        top_users = conn.execute(
            "SELECT full_name, city, swaps_count, donations_count, points FROM users ORDER BY points DESC, swaps_count DESC LIMIT 10"
        ).fetchall()
        conn.close()

    if not top_users:
        bot.send_message(message.chat.id, "Hozircha reyting bo‘sh.")
        return

    medals = ["🥇", "🥈", "🥉"]
    lines = ["🏆 <b>BookSwap Top-10 faol kitobxonlar:</b>\n"]
    for idx, u in enumerate(top_users, start=1):
        prefix = medals[idx - 1] if idx <= 3 else f"{idx}."
        lines.append(
            f"{prefix} <b>{esc(u['full_name'])}</b> ({esc(u['city'])}) — <b>{u['points']} ball</b> "
            f"(🔄 {u['swaps_count']} | 🎁 {u['donations_count']})"
        )
    bot.send_message(message.chat.id, "\n".join(lines))


@bot.message_handler(commands=["charity"])
@bot.message_handler(func=lambda m: m.text == "🎁 Xayriya aksiyalari")
def handle_charity(message):
    if not is_subscribed(message.from_user.id):
        return send_subscription_prompt(message.chat.id)
    with db_lock:
        conn = get_db()
        campaigns = conn.execute("SELECT * FROM charity").fetchall()
        conn.close()

    kb = types.InlineKeyboardMarkup(row_width=1)
    lines = ["🎁 <b>Faol xayriya aksiyalari:</b>\n"]
    for c in campaigns:
        pct = min(100, int((c["collected"] / c["target"]) * 100))
        filled = pct // 10
        bar = "▓" * filled + "░" * (10 - filled)
        lines.append(f"• <b>{esc(c['title'])}</b>\n  {bar} {pct}% ({c['collected']} / {c['target']} ta kitob)\n")
        kb.add(types.InlineKeyboardButton(f"➕ Hissa qo'shish: {c['title'][:25]}...", callback_data=f"donate_{c['id']}"))

    bot.send_message(message.chat.id, "\n".join(lines), reply_markup=kb)


@bot.callback_query_handler(func=lambda c: c.data.startswith("donate_"))
def handle_donate_cb(call):
    if not is_subscribed(call.from_user.id):
        bot.answer_callback_query(call.id, "Avval @BookSwap_Uzcom kanaliga obuna bo'ling!", show_alert=True)
        return send_subscription_prompt(call.message.chat.id)

    register_user(call.from_user)
    cid = int(call.data.replace("donate_", ""))
    with db_lock:
        conn = get_db()
        conn.execute("UPDATE charity SET collected = collected + 1 WHERE id = ?", (cid,))
        conn.execute("UPDATE users SET donations_count = donations_count + 1, points = points + 15 WHERE user_id = ?", (call.from_user.id,))
        conn.commit()
        conn.close()

    bot.answer_callback_query(call.id, "Rahmat! +15 ball qo'shildi!")
    bot.send_message(call.from_user.id, "❤️ Xayriya aksiyasiga kitob ajratganingiz uchun rahmat! Sizga <b>+15 ball</b> berildi.")


@bot.message_handler(func=lambda m: m.text == "🔗 Do'stlarni taklif qilish")
def handle_referral(message):
    if not is_subscribed(message.from_user.id):
        return send_subscription_prompt(message.chat.id)
    register_user(message.from_user)
    ref_link = f"https://t.me/{BOT_USERNAME}?start=ref_{message.from_user.id}"
    bot.send_message(
        message.chat.id,
        f"🔗 <b>Do‘stlaringizni BookSwap’ga taklif qiling!</b>\n\n"
        f"Har bir taklif qilingan do‘stingiz uchun <b>+15 ball</b> olasiz:\n"
        f"<code>{ref_link}</code>",
    )


@bot.message_handler(commands=["report"])
def handle_report(message):
    msg = bot.send_message(message.chat.id, "⚠️ Shikoyat yoki taklifingizni yozib yuboring:")
    bot.register_next_step_handler(msg, forward_report)


def forward_report(message):
    if not message.text or message.text.startswith("/"):
        return handle_cancel(message)
    bot.send_message(message.chat.id, "✅ Xabaringiz administratorga yuborildi.", reply_markup=main_reply_keyboard())
    if ADMIN_ID != 0:
        bot.send_message(
            ADMIN_ID,
            f"🚨 <b>Yangi shikoyat/taklif:</b>\n"
            f"👤 {esc(message.from_user.full_name)} (<code>{message.from_user.id}</code>)\n"
            f"💬 {esc(message.text)}",
        )


# ==================== 7. QAYTARISH ESLATMASI ====================
def due_date_reminder_worker():
    while True:
        try:
            now = datetime.now()
            limit = now + timedelta(days=2)
            with db_lock:
                conn = get_db()
                rows = conn.execute(
                    "SELECT s.*, b.title FROM swaps s JOIN books b ON s.book_id = b.id "
                    "WHERE s.status = 'accepted' AND s.loan_days > 0 AND s.reminded = 0 AND s.due_date != ''"
                ).fetchall()
                for r in rows:
                    due = datetime.strptime(r["due_date"], "%Y-%m-%d %H:%M")
                    if now <= due <= limit:
                        conn.execute("UPDATE swaps SET reminded = 1 WHERE id = ?", (r["id"],))
                        for uid in (r["owner_id"], r["requester_id"]):
                            try:
                                bot.send_message(
                                    uid,
                                    f"⏰ <b>Qaytarish eslatmasi:</b>\n"
                                    f"<b>«{esc(r['title'])}»</b> kitobini qaytarish muddati ({r['due_date'][:10]}) yaqinlashmoqda!",
                                )
                            except Exception:
                                pass
                conn.commit()
                conn.close()
        except Exception:
            pass
        time.sleep(3600)


if __name__ == "__main__":
    init_db()
    threading.Thread(target=due_date_reminder_worker, daemon=True).start()
    print(f"@{BOT_USERNAME} (@BookSwap_Uzcom majburiy obuna bilan) ishga tushdi...")
    bot.infinity_polling(skip_pending=True)
import os
import io
import json
import time
import urllib.parse
import threading
import telebot
from telebot import types
import qrcode

BOT_TOKEN = os.getenv("BOT_TOKEN", "YOUR_BOT_TOKEN_HERE")
ADMIN_IDS = {int(x) for x in os.getenv("ADMIN_IDS", "123456789").split(",") if x.strip().isdigit()}
UPI_ID = os.getenv("UPI_ID", "sima6241@ptaxis")
PAYEE_NAME = os.getenv("PAYEE_NAME", "AddMoney")
MINI_APP_URL = os.getenv("MINI_APP_URL", "https://example.com/miniapp")
DATA_FILE = os.getenv("DATA_FILE", "bot_data.json")
PAGE_SIZE = 10

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")
DATA_LOCK = threading.RLock()

PLANS = {
    "starter": {"name": "Starter Plan", "price": 99, "days": 7},
    "pro": {"name": "Pro Plan", "price": 299, "days": 30},
    "vip": {"name": "VIP Plan", "price": 799, "days": 90},
}

DEFAULT_DATA = {
    "users": {},          # str(user_id): {"balance": 0.0, "username": "", "name": ""}
    "pending_utr": {},    # utr: {"user_id": int, "amount": float, "status": "pending", "ts": int}
    "active_plans": [],   # list of dicts (never truncated; paginated in admin panel)
}

def load_data():
    with DATA_LOCK:
        if not os.path.exists(DATA_FILE):
            save_data(DEFAULT_DATA)
            return json.loads(json.dumps(DEFAULT_DATA))
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            for k, v in DEFAULT_DATA.items():
                if k not in data:
                    data[k] = json.loads(json.dumps(v))
            return data
        except Exception:
            return json.loads(json.dumps(DEFAULT_DATA))

def save_data(data):
    with DATA_LOCK:
        tmp = f"{DATA_FILE}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, DATA_FILE)

def ensure_user(data, user):
    uid = str(user.id)
    if uid not in data["users"]:
        data["users"][uid] = {
            "balance": 0.0,
            "username": user.username or "",
            "name": (user.first_name or "") + (" " + user.last_name if user.last_name else ""),
        }
    else:
        data["users"][uid]["username"] = user.username or data["users"][uid].get("username", "")
    return data["users"][uid]

def build_upi_uri(amount: float) -> str:
    amt = f"{float(amount):.2f}"
    return (
        f"upi://pay?pa={urllib.parse.quote(UPI_ID)}"
        f"&pn={urllib.parse.quote(PAYEE_NAME)}&am={amt}&cu=INR"
    )

def generate_qr_png(amount: float) -> io.BytesIO:
    uri = build_upi_uri(amount)
    qr = qrcode.QRCode(version=None, error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=8, border=2)
    qr.add_data(uri)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf

def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS

def main_keyboard(user_id: int):
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("➕ Add Money", callback_data="add_money"),
        types.InlineKeyboardButton("📦 Plans", callback_data="plans"),
    )
    kb.add(
        types.InlineKeyboardButton("💼 Wallet", callback_data="wallet"),
        types.InlineKeyboardButton("🚀 Open Mini App", web_app=types.WebAppInfo(url=MINI_APP_URL)),
    )
    if is_admin(user_id):
        kb.add(types.InlineKeyboardButton("🛡️ Admin: Active Plans", callback_data="admin_plans:0"))
    return kb

@bot.message_handler(commands=["start"])
def cmd_start(message):
    data = load_data()
    u = ensure_user(data, message.from_user)
    save_data(data)

    # Quick 0.6s emoji loading feel without blocking
    loading = bot.send_message(message.chat.id, "⚡")
    time.sleep(0.6)
    try:
        bot.delete_message(message.chat.id, loading.message_id)
    except Exception:
        pass

    text = (
        f"<b>𝐒𝐨𝐧𝐮 𝐁𝐨𝐭 𝐇𝐮𝐛</b>\n"
        f"Balance: <b>₹{u['balance']:.2f}</b>\n"
        f"UPI ID: <code>{UPI_ID}</code>\n\n"
        f"Add Money par click karke amount daalein — QR code generate hoga."
    )
    bot.send_message(message.chat.id, text, reply_markup=main_keyboard(message.from_user.id))

@bot.callback_query_handler(func=lambda c: c.data == "add_money")
def cb_add_money(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "💰 Kitna amount add karna hai? (Example: <code>199</code>)")
    bot.register_next_step_handler(msg, process_add_money_amount)

def process_add_money_amount(message):
    try:
        amount = float((message.text or "").strip())
        if amount <= 0:
            raise ValueError()
    except ValueError:
        bot.send_message(message.chat.id, "❌ Valid amount daalein (e.g. 100).")
        return

    qr_buf = generate_qr_png(amount)
    caption = (
        f"<b>📲 QR Code Generated</b>\n"
        f"Amount: <b>₹{amount:.2f}</b>\n"
        f"UPI ID: <code>{UPI_ID}</code>\n\n"
        f"QR scan karke payment karein aur neeche <b>UTR number</b> bhej dein."
    )
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton("✍️ Submit UTR", callback_data=f"enter_utr:{amount:.2f}"))
    bot.send_photo(message.chat.id, qr_buf, caption=caption, reply_markup=kb)

@bot.callback_query_handler(func=lambda c: c.data.startswith("enter_utr:"))
def cb_enter_utr(call):
    bot.answer_callback_query(call.id)
    amount = float(call.data.split(":", 1)[1])
    msg = bot.send_message(call.message.chat.id, f"🧾 ₹{amount:.2f} ke liye UTR number bhejein:")
    bot.register_next_step_handler(msg, lambda m: process_utr(m, amount))

def process_utr(message, amount: float):
    utr = (message.text or "").strip()
    if len(utr) < 6:
        bot.send_message(message.chat.id, "❌ Sahi UTR daalein.")
        return

    data = load_data()
    ensure_user(data, message.from_user)
    if utr in data["pending_utr"]:
        bot.send_message(message.chat.id, "⚠️ Yeh UTR pehle se submit ho chuka hai.")
        return

    data["pending_utr"][utr] = {
        "user_id": message.from_user.id,
        "amount": float(amount),
        "status": "pending",
        "ts": int(time.time()),
    }
    save_data(data)

    bot.send_message(message.chat.id, f"✅ UTR <code>{utr}</code> pending mein hai. Admin approval ka wait karein.")

    for admin_id in ADMIN_IDS:
        try:
            kb = types.InlineKeyboardMarkup()
            kb.add(
                types.InlineKeyboardButton("✅ Approve", callback_data=f"utr_ok:{utr}"),
                types.InlineKeyboardButton("❌ Reject", callback_data=f"utr_no:{utr}"),
            )
            bot.send_message(
                admin_id,
                f"<b>New UTR Request</b>\nUser: <code>{message.from_user.id}</code>\nAmount: <b>₹{amount:.2f}</b>\nUTR: <code>{utr}</code>",
                reply_markup=kb,
            )
        except Exception:
            pass

@bot.callback_query_handler(func=lambda c: c.data.startswith(("utr_ok:", "utr_no:")))
def cb_utr_review(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id, "Admin only", show_alert=True)
        return
    action, utr = call.data.split(":", 1)
    data = load_data()
    entry = data["pending_utr"].get(utr)
    if not entry or entry["status"] != "pending":
        bot.answer_callback_query(call.id, "Already processed", show_alert=True)
        return

    uid = str(entry["user_id"])
    amt = float(entry["amount"])
    if action == "utr_ok":
        entry["status"] = "approved"
        data["users"].setdefault(uid, {"balance": 0.0, "username": "", "name": ""})
        data["users"][uid]["balance"] = round(float(data["users"][uid].get("balance", 0.0)) + amt, 2)
        save_data(data)
        bot.edit_message_text(f"✅ Approved UTR <code>{utr}</code> (+₹{amt:.2f})", call.message.chat.id, call.message.message_id)
        try:
            bot.send_message(entry["user_id"], f"🎉 Payment approved! ₹{amt:.2f} wallet mein add ho gaye.")
        except Exception:
            pass
    else:
        entry["status"] = "rejected"
        save_data(data)
        bot.edit_message_text(f"❌ Rejected UTR <code>{utr}</code>", call.message.chat.id, call.message.message_id)
        try:
            bot.send_message(entry["user_id"], f"❌ UTR <code>{utr}</code> reject ho gaya.")
        except Exception:
            pass
    bot.answer_callback_query(call.id, "Done")

@bot.callback_query_handler(func=lambda c: c.data == "plans")
def cb_plans(call):
    bot.answer_callback_query(call.id)
    kb = types.InlineKeyboardMarkup(row_width=1)
    for code, p in PLANS.items():
        kb.add(types.InlineKeyboardButton(f"{p['name']} — ₹{p['price']} ({p['days']}d)", callback_data=f"buy_plan:{code}"))
    bot.send_message(call.message.chat.id, "<b>Available Plans</b>", reply_markup=kb)

@bot.callback_query_handler(func=lambda c: c.data.startswith("buy_plan:"))
def cb_buy_plan(call):
    code = call.data.split(":", 1)[1]
    plan = PLANS.get(code)
    if not plan:
        bot.answer_callback_query(call.id, "Invalid plan", show_alert=True)
        return

    data = load_data()
    u = ensure_user(data, call.from_user)
    price = float(plan["price"])
    if u["balance"] < price:
        bot.answer_callback_query(call.id, "Insufficient balance", show_alert=True)
        return

    u["balance"] = round(u["balance"] - price, 2)
    now = int(time.time())
    record = {
        "id": f"PLN-{now}-{call.from_user.id}",
        "user_id": call.from_user.id,
        "username": call.from_user.username or "",
        "name": (call.from_user.first_name or "") + (" " + call.from_user.last_name if call.from_user.last_name else ""),
        "plan_code": code,
        "plan_name": plan["name"],
        "price": price,
        "activated_at": now,
        "expires_at": now + plan["days"] * 86400,
    }
    data["active_plans"].append(record)  # NEVER truncated or dropped
    save_data(data)

    bot.answer_callback_query(call.id, "Plan activated!", show_alert=True)
    bot.send_message(call.message.chat.id, f"✅ <b>{plan['name']}</b> activate ho gaya! Remaining balance: ₹{u['balance']:.2f}")

@bot.callback_query_handler(func=lambda c: c.data == "wallet")
def cb_wallet(call):
    bot.answer_callback_query(call.id)
    data = load_data()
    u = ensure_user(data, call.from_user)
    uid = call.from_user.id
    user_plans = [p for p in data["active_plans"] if p.get("user_id") == uid]
    bot.send_message(
        call.message.chat.id,
        f"<b>💼 Wallet</b>\nBalance: <b>₹{u['balance']:.2f}</b>\nActive Plans: <b>{len(user_plans)}</b>",
    )

# Admin Active Plans Viewer — ALL plans preserved, paginated safely so Telegram never crashes or truncates
def render_admin_plans_page(page: int):
    data = load_data()
    plans = data["active_plans"]
    total = len(plans)
    total_pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(page, total_pages - 1))

    start = page * PAGE_SIZE
    end = start + PAGE_SIZE
    chunk = plans[start:end]

    lines = [f"<b>🛡️ All Active Plans</b> (Total: <b>{total}</b> | Page {page + 1}/{total_pages})\n"]
    if not chunk:
        lines.append("Koi active plan nahi hai.")
    else:
        for idx, p in enumerate(chunk, start=start + 1):
            uname = f"@{p['username']}" if p.get("username") else (p.get("name") or "User")
            lines.append(
                f"{idx}. <code>{p.get('user_id')}</code> ({uname}) — <b>{p.get('plan_name')}</b> (₹{p.get('price', 0)})"
            )

    text = "\n".join(lines)
    if len(text) > 3900:
        text = text[:3880] + "\n..."

    kb = types.InlineKeyboardMarkup(row_width=3)
    nav = []
    if page > 0:
        nav.append(types.InlineKeyboardButton("⬅️ Prev", callback_data=f"admin_plans:{page - 1}"))
    nav.append(types.InlineKeyboardButton(f"{page + 1}/{total_pages}", callback_data="noop"))
    if page < total_pages - 1:
        nav.append(types.InlineKeyboardButton("Next ➡️", callback_data=f"admin_plans:{page + 1}"))
    if nav:
        kb.row(*nav)
    kb.add(types.InlineKeyboardButton("🔄 Refresh", callback_data=f"admin_plans:{page}"))
    return text, kb

@bot.message_handler(commands=["activeplans"])
def cmd_active_plans(message):
    if not is_admin(message.from_user.id):
        return
    text, kb = render_admin_plans_page(0)
    bot.send_message(message.chat.id, text, reply_markup=kb)

@bot.callback_query_handler(func=lambda c: c.data.startswith("admin_plans:"))
def cb_admin_plans(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id, "Admin only", show_alert=True)
        return
    page = int(call.data.split(":", 1)[1])
    text, kb = render_admin_plans_page(page)
    try:
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=kb)
    except Exception:
        bot.send_message(call.message.chat.id, text, reply_markup=kb)
    bot.answer_callback_query(call.id)

@bot.callback_query_handler(func=lambda c: c.data == "noop")
def cb_noop(call):
    bot.answer_callback_query(call.id)

def run_polling_forever():
    while True:
        try:
            bot.infinity_polling(skip_pending=True, timeout=30, long_polling_timeout=25)
        except Exception as e:
            print(f"[Polling error] {e}")
            time.sleep(3)

if __name__ == "__main__":
    print("Bot starting with QR Add-Money & Paginated Admin Active Plans...")
    run_polling_forever()

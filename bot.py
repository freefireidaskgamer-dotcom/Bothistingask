import os
import json
import threading
from flask import Flask, send_from_directory
import telebot
from telebot.types import ReplyKeyboardMarkup, KeyboardButton, WebAppInfo

# Environment variables (Render / Railway par set karo)
BOT_TOKEN = os.getenv("BOT_TOKEN", "8855463512:AAH0T8FF_bex_2Sn2SVPXVcKv8fu_On98xw")
WEB_APP_URL = os.getenv("WEB_APP_URL", "https://your-railway-domain.up.railway.app")

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")
app = Flask(__name__, static_folder=".")

# Serve Mini App HTML
@app.route("/")
def serve_mini_app():
    return send_from_directory(".", "index.html")

@app.route("/health")
def health():
    return "OK", 200

# /start command with Mini App button + fallback bot buttons
@bot.message_handler(commands=["start"])
def send_welcome(message):
    markup = ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    web_app_btn = KeyboardButton(
        text="🚀 Open Mini App",
        web_app=WebAppInfo(url=WEB_APP_URL)
    )
    markup.add(web_app_btn)
    markup.add(
        KeyboardButton("👤 My Profile"),
        KeyboardButton("💳 Add Funds"),
        KeyboardButton("🎁 Redeem"),
        KeyboardButton("🆘 Support")
    )
    bot.send_message(
        message.chat.id,
        f"👋 Welcome <b>{message.from_user.first_name}</b>!\n\n"
        "Neeche diye gaye <b>🚀 Open Mini App</b> button par click karke naya Neon UI dashboard kholo.",
        reply_markup=markup
    )

# Handle data sent from Mini App (index.html)
@bot.message_handler(content_types=["web_app_data"])
def handle_webapp_data(message):
    try:
        data = json.loads(message.web_app_data.data)
        action = data.get("action")
        value = data.get("value", "")

        if action == "send_like":
            bot.send_message(
                message.chat.id,
                f"🔥 <b>Request Received!</b>\nUID: <code>{value}</code>\nStatus: Processing..."
            )
        elif action == "redeem_code":
            bot.send_message(
                message.chat.id,
                f"🎁 <b>Redeem Code Checking:</b> <code>{value}</code>"
            )
        elif action == "profile":
            bot.send_message(
                message.chat.id,
                f"👤 <b>Profile</b>\nName: {message.from_user.first_name}\nID: <code>{message.from_user.id}</code>\nBalance: ₹0.00"
            )
        elif action == "add_funds":
            bot.send_message(message.chat.id, "💳 <b>Add Funds:</b> UPI payment link/QR yahan add karo.")
        elif action == "refer":
            ref_link = f"https://t.me/{bot.get_me().username}?start={message.from_user.id}"
            bot.send_message(message.chat.id, f"🤝 <b>Your Invite Link:</b>\n{ref_link}")
        elif action == "history":
            bot.send_message(message.chat.id, "📜 <b>History:</b> Abhi koi order nahi hai.")
        elif action == "leaderboard":
            bot.send_message(message.chat.id, "🏆 <b>Leaderboard:</b> Jaldi update hoga!")
        elif action == "check_status":
            bot.send_message(message.chat.id, "📊 <b>Bot Status:</b> ● ONLINE & RUNNING")
        elif action == "support":
            bot.send_message(message.chat.id, "🆘 <b>Support:</b> Admin se sampark karein.")
        else:
            bot.send_message(message.chat.id, f"✅ Action received: <b>{action}</b>")
    except Exception as e:
        bot.send_message(message.chat.id, f"⚠️ Error: {e}")

def run_flask():
    port = int(os.getenv("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

if __name__ == "__main__":
    threading.Thread(target=run_flask, daemon=True).start()
    print("Bot + Mini App server started...")
    bot.infinity_polling(skip_pending=True)

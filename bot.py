import logging
import os
import re
import sqlite3
from html import escape
from pathlib import Path

from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ParseMode
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    ContextTypes, filters
)

load_dotenv(Path(__file__).with_name(".env"))
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
DB_PATH = Path(__file__).with_name("bot_users.sqlite3")

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(message)s",
    level=logging.INFO,
)
log = logging.getLogger("bd-number-assistant")


def init_db():
    with sqlite3.connect(DB_PATH) as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS active_users (
                user_id INTEGER PRIMARY KEY,
                active INTEGER NOT NULL DEFAULT 1
            )
        """)


def set_active(user_id):
    with sqlite3.connect(DB_PATH) as con:
        con.execute(
            "INSERT INTO active_users(user_id, active) VALUES(?, 1) "
            "ON CONFLICT(user_id) DO UPDATE SET active=1", (user_id,)
        )


def is_active(user_id):
    with sqlite3.connect(DB_PATH) as con:
        row = con.execute(
            "SELECT active FROM active_users WHERE user_id=?", (user_id,)
        ).fetchone()
    return bool(row and row[0])


def normalize_number(raw):
    digits = re.sub(r"\D", "", raw or "")
    if digits.startswith("8801") and len(digits) == 13:
        digits = "0" + digits[3:]
    elif len(digits) == 10 and digits.startswith("1"):
        digits = "0" + digits
    return digits


def valid_number(number):
    return bool(re.fullmatch(r"01[3-9]\d{8}", number))


def prefix_operator(number):
    # Prefix indication only; number portability may change the current operator.
    return {
        "13": "Grameenphone (প্রিফিক্স অনুযায়ী)",
        "17": "Grameenphone (প্রিফিক্স অনুযায়ী)",
        "14": "Banglalink (প্রিফিক্স অনুযায়ী)",
        "19": "Banglalink (প্রিফিক্স অনুযায়ী)",
        "16": "Airtel (প্রিফিক্স অনুযায়ী)",
        "18": "Robi (প্রিফিক্স অনুযায়ী)",
        "15": "Teletalk (প্রিফিক্স অনুযায়ী)",
    }.get(number[1:3], "নিশ্চিত করা যায়নি")


def main_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🚀 বট চালু করুন", callback_data="activate")],
        [InlineKeyboardButton("ℹ️ সাহায্য", callback_data="help")],
    ])


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🇧🇩 <b>BD Number Assistant</b>\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "স্বাগতম! নিচের Start বাটনে চাপ দিয়ে বট চালু করুন।\n"
        "তারপর বাংলাদেশি মোবাইল নম্বর পাঠালে নম্বরের ফরম্যাট ও "
        "প্রিফিক্স-ভিত্তিক সম্ভাব্য অপারেটর দেখাবে।\n\n"
        "🔒 ব্যক্তিগত মালিকের নাম, ঠিকানা, লাইভ লোকেশন বা গোপন "
        "Telegram/WhatsApp অ্যাকাউন্ট শনাক্ত করা হয় না।",
        parse_mode=ParseMode.HTML,
        reply_markup=main_keyboard(),
    )


async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if q.data == "activate":
        set_active(q.from_user.id)
        await q.message.reply_text(
            "✅ <b>বট চালু হয়েছে!</b>\n\n"
            "এখন একটি বাংলাদেশি নম্বর পাঠান। আপনার Active Status "
            "পরবর্তীবারের জন্যও সংরক্ষিত থাকবে।",
            parse_mode=ParseMode.HTML,
        )
    elif q.data == "help":
        await q.message.reply_text(
            "📱 উদাহরণ:\n01712345678\n+8801712345678\n8801712345678\n\n"
            "শুধু নম্বরের বৈধতা ও প্রিফিক্স-ভিত্তিক অপারেটর দেখানো হয়।"
        )


async def handle_number(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not is_active(user.id):
        await update.message.reply_text("প্রথমে /start লিখে বট চালু করুন।")
        return

    number = normalize_number(update.message.text)
    if not valid_number(number):
        await update.message.reply_text(
            "⚠️ নম্বরটি সঠিক নয়।\n"
            "উদাহরণ: 01712345678 অথবা +8801712345678"
        )
        return

    operator = escape(prefix_operator(number))
    await update.message.reply_text(
        "✅ <b>নম্বর যাচাই সম্পন্ন</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"📱 <b>নম্বর:</b> <code>{escape(number)}</code>\n"
        "🧾 <b>ফরম্যাট:</b> বৈধ বাংলাদেশি মোবাইল নম্বর\n"
        f"📶 <b>সম্ভাব্য অপারেটর:</b> {operator}\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "ℹ️ নম্বর পোর্ট করা থাকলে বর্তমান অপারেটর আলাদা হতে পারে।\n"
        "🔐 ব্যক্তিগত পরিচয় বা গোপন অ্যাকাউন্ট তথ্য অনুসন্ধান করা হয় না।",
        parse_mode=ParseMode.HTML,
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "প্রথমে /start দিয়ে Start বাটনে চাপুন। "
        "তারপর বাংলাদেশি মোবাইল নম্বর পাঠান।"
    )


def main():
    if not BOT_TOKEN or BOT_TOKEN == "PASTE_NEW_BOT_TOKEN_HERE":
        raise SystemExit(
            "BOT_TOKEN সেট করা হয়নি। .env ফাইলে নতুন BotFather token বসান।"
        )
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CallbackQueryHandler(buttons))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_number))
    print("🤖 Bot is running. Press Ctrl+C to stop.")
    app.run_polling()


if __name__ == "__main__":
    main()

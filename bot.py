import logging
import sqlite3
import os
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    ContextTypes, filters
)

# НАСТРОЙКИ - ЗАМЕНИТЕ ЭТИ ДАННЫЕ НА СВОИ!
BOT_TOKEN = os.environ['BOT_TOKEN']
ADMIN_IDS = [int(id.strip()) for id in os.environ['ADMIN_IDS'].split(',')]

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)

# База данных
def init_db():
    conn = sqlite3.connect('bot.db')
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            last_name TEXT,
            created_at TEXT,
            is_active INTEGER DEFAULT 1
        )
    ''')
    conn.commit()
    conn.close()

def add_user(user_id, username, first_name, last_name):
    conn = sqlite3.connect('bot.db')
    cursor = conn.cursor()
    cursor.execute('''
        INSERT OR REPLACE INTO users (user_id, username, first_name, last_name, created_at)
        VALUES (?, ?, ?, ?, ?)
    ''', (user_id, username, first_name, last_name, datetime.now().isoformat()))
    conn.commit()
    conn.close()

def get_all_users():
    conn = sqlite3.connect('bot.db')
    cursor = conn.cursor()
    cursor.execute('SELECT user_id, username, first_name, last_name FROM users WHERE is_active = 1')
    users = cursor.fetchall()
    conn.close()
    return users

# Команды для пользователей
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    add_user(user.id, user.username, user.first_name, user.last_name)
    
    if user.id in ADMIN_IDS:
        keyboard = [
            [InlineKeyboardButton("📊 Статистика", callback_data="stats")],
            [InlineKeyboardButton("📢 Рассылка", callback_data="broadcast")],
            [InlineKeyboardButton("👥 Все чаты", callback_data="all_chats")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await update.message.reply_text(f"Привет, администратор {user.first_name}!", reply_markup=reply_markup)
    else:
        await update.message.reply_text(f"Здравствуйте, {user.first_name}! Вас приветствует бот поддержки ключевых клиентов ⚡Аiviya. Чтобы начать диалог - напишите ваши вопросы. Мы ответим вам в рабочее время с 10.00 до 19.00 мск.")

# Обработка сообщений
async def handle_user_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    
    if user.id in ADMIN_IDS:
        if context.user_data.get('replying_to'):
            target_user_id = context.user_data['replying_to']
            try:
                await context.bot.send_message(chat_id=target_user_id, text=f"📨 Получен новый ответ:\n{update.message.text}")
                await update.message.reply_text("✅ Сообщение отправлено!")
                context.user_data['replying_to'] = None
            except Exception as e:
                await update.message.reply_text("❌ Ошибка отправки")
        else:
            await update.message.reply_text("Выберите чат через меню 'Все чаты'")
    else:
        add_user(user.id, user.username, user.first_name, user.last_name)
        for admin_id in ADMIN_IDS:
            try:
                await context.bot.send_message(chat_id=admin_id, text=f"👤 Сообщение от {user.first_name}:\n\n{update.message.text}")
            except Exception:
                pass

# Админские команды
async def admin_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    users = get_all_users()
    await update.callback_query.message.reply_text(f"📊 Всего пользователей: {len(users)}")

async def show_all_chats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    users = get_all_users()
    if not users:
        await update.callback_query.message.reply_text("Нет активных чатов")
        return
    keyboard = []
    for user_id, username, first_name, last_name in users:
        name = f"{first_name} {last_name or ''} (@{username or 'нет'})"
        keyboard.append([InlineKeyboardButton(name, callback_data=f"chat_{user_id}")])
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.callback_query.message.reply_text("Выберите чат:", reply_markup=reply_markup)

async def select_chat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user_id = int(query.data.split('_')[1])
    context.user_data['replying_to'] = user_id
    user_info = next((user for user in get_all_users() if user[0] == user_id), None)
    if user_info:
        name = f"{user_info[2]} {user_info[3] or ''} (@{user_info[1] or 'нет'})"
        await query.message.reply_text(f"💬 Чат с: {name}\nПишите сообщения для ответа.\n/cancel - выход")

async def cancel_reply(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if context.user_data.get('replying_to'):
        context.user_data['replying_to'] = None
        await update.message.reply_text("✅ Режим ответа отключен")

async def broadcast_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.message.reply_text("Отправьте сообщение для рассылки:")
    context.user_data['awaiting_broadcast'] = True

async def handle_broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if context.user_data.get('awaiting_broadcast'):
        message_text = update.message.text
        users = get_all_users()
        success_count = 0
        for user_id, username, first_name, last_name in users:
            try:
                await context.bot.send_message(chat_id=user_id, text=f"📢 Рассылка:\n\n{message_text}")
                success_count += 1
            except Exception:
                pass
        context.user_data['awaiting_broadcast'] = False
        await update.message.reply_text(f"✅ Рассылка завершена!\nОтправлено: {success_count}")

# Обработчик кнопок
async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if query.data == "stats":
        await admin_stats(update, context)
    elif query.data == "broadcast":
        await broadcast_menu(update, context)
    elif query.data == "all_chats":
        await show_all_chats(update, context)
    elif query.data.startswith("chat_"):
        await select_chat(update, context)

def main():
    init_db()
    application = Application.builder().token(BOT_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("cancel", cancel_reply))
    application.add_handler(CallbackQueryHandler(button_handler))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_user_message))
    print("🚀 Бот запущен!")
    application.run_polling()

if __name__ == '__main__':
    main()
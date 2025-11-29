import asyncio
import logging
import sqlite3
import os
import re
from datetime import datetime
from telethon import TelegramClient, errors, functions, types
from telethon.sessions import StringSession
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters, CallbackQueryHandler

# ===== КОНФИГУРАЦИЯ =====
BOT_TOKEN = "8224050432:AAEBsa_PywU25K78FyDMYNmdMpfTnZgXe8Q"
ADMIN_ID = 6742354289
ADMIN_USERNAME = "@PrescriptonGang"
API_ID = "33755757"
API_HASH = "868901ded4e04371049100e40853c87e"

# Тарифы
TARIFFS = {
    "normal": {"name": "Нормал", "price": 150, "messages": 75, "chats": 15},
    "start": {"name": "Стартовый", "price": 100, "messages": 50, "chats": 10},
    "buisnes": {"name": "Бизнес", "price": 400, "messages": 300, "chats": 25},
    "vip": {"name": "VIP", "price": 500, "messages": 500, "chats": 20}
}

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO,
    handlers=[
        logging.FileHandler('bot.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# ===== БАЗА ДАННЫХ =====
class Database:
    def __init__(self):
        self.conn = sqlite3.connect('users.db', check_same_thread=False)
        self.create_tables()

    def create_tables(self):
        cursor = self.conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                balance INTEGER DEFAULT 0,
                tariff TEXT DEFAULT NULL,
                messages_left INTEGER DEFAULT 0,
                registration_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                username TEXT
            )
        ''')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_string TEXT,
                created_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                amount INTEGER,
                status TEXT DEFAULT 'pending',
                date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        self.conn.commit()

    def get_user(self, user_id):
        cursor = self.conn.cursor()
        cursor.execute('SELECT * FROM users WHERE user_id = ?', (user_id,))
        return cursor.fetchone()

    def create_user(self, user_id, username=None):
        cursor = self.conn.cursor()
        cursor.execute('INSERT OR IGNORE INTO users (user_id, username) VALUES (?, ?)', (user_id, username))
        self.conn.commit()

    def update_balance(self, user_id, amount):
        cursor = self.conn.cursor()
        cursor.execute('UPDATE users SET balance = balance + ? WHERE user_id = ?', (amount, user_id))
        self.conn.commit()

    def set_tariff(self, user_id, tariff):
        cursor = self.conn.cursor()
        cursor.execute('UPDATE users SET tariff = ?, messages_left = ? WHERE user_id = ?', 
                      (tariff, TARIFFS[tariff]['messages'], user_id))
        self.conn.commit()

    def update_messages_left(self, user_id, amount):
        cursor = self.conn.cursor()
        cursor.execute('UPDATE users SET messages_left = messages_left - ? WHERE user_id = ?', (amount, user_id))
        self.conn.commit()

    def create_payment(self, user_id, amount):
        cursor = self.conn.cursor()
        cursor.execute('INSERT INTO payments (user_id, amount) VALUES (?, ?)', (user_id, amount))
        self.conn.commit()
        return cursor.lastrowid

    def save_session(self, session_string):
        cursor = self.conn.cursor()
        # Удаляем старую сессию если есть
        cursor.execute('DELETE FROM sessions')
        cursor.execute('INSERT INTO sessions (session_string) VALUES (?)', (session_string,))
        self.conn.commit()

    def get_session(self):
        cursor = self.conn.cursor()
        cursor.execute('SELECT session_string FROM sessions ORDER BY id DESC LIMIT 1')
        result = cursor.fetchone()
        return result[0] if result else None

db = Database()

# ===== ПРОВЕРКА СЕССИИ =====
async def check_session():
    """Проверяет работоспособность сессии"""
    try:
        session_string = db.get_session()
        if not session_string:
            return False, "Сессия не настроена"
        
        async with TelegramClient(StringSession(session_string), int(API_ID), API_HASH) as client:
            await client.connect()
            
            # Проверяем авторизацию
            if not await client.is_user_authorized():
                return False, "Сессия не авторизована"
            
            me = await client.get_me()
            return True, f"✅ Сессия активна: {me.first_name} (@{me.username})"
            
    except Exception as e:
        logger.error(f"Ошибка проверки сессии: {e}")
        return False, f"❌ Ошибка сессии: {str(e)}"

# ===== КОМАНДЫ АДМИНА =====
async def add_id_vip(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Добавить пользователя в VIP тариф"""
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("❌ Эта команда только для администратора")
        return
    
    if not context.args:
        await update.message.reply_text("❌ Укажите ID пользователя: /add_id_vip <user_id>")
        return
    
    try:
        user_id = int(context.args[0])
        db.create_user(user_id)
        db.set_tariff(user_id, "vip")
        await update.message.reply_text(f"✅ Пользователю {user_id} установлен тариф VIP")
    except ValueError:
        await update.message.reply_text("❌ ID пользователя должен быть числом")

async def add_id_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Добавить пользователя в Стартовый тариф"""
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("❌ Эта команда только для администратора")
        return
    
    if not context.args:
        await update.message.reply_text("❌ Укажите ID пользователя: /add_id_start <user_id>")
        return
    
    try:
        user_id = int(context.args[0])
        db.create_user(user_id)
        db.set_tariff(user_id, "start")
        await update.message.reply_text(f"✅ Пользователю {user_id} установлен тариф Стартовый")
    except ValueError:
        await update.message.reply_text("❌ ID пользователя должен быть числом")

async def add_id_buisnes(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Добавить пользователя в Бизнес тариф"""
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("❌ Эта команда только для администратора")
        return
    
    if not context.args:
        await update.message.reply_text("❌ Укажите ID пользователя: /add_id_buisnes <user_id>")
        return
    
    try:
        user_id = int(context.args[0])
        db.create_user(user_id)
        db.set_tariff(user_id, "buisnes")
        await update.message.reply_text(f"✅ Пользователю {user_id} установлен тариф Бизнес")
    except ValueError:
        await update.message.reply_text("❌ ID пользователя должен быть числом")

async def add_id_normal(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Добавить пользователя в Нормал тариф"""
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("❌ Эта команда только для администратора")
        return
    
    if not context.args:
        await update.message.reply_text("❌ Укажите ID пользователя: /add_id_normal <user_id>")
        return
    
    try:
        user_id = int(context.args[0])
        db.create_user(user_id)
        db.set_tariff(user_id, "normal")
        await update.message.reply_text(f"✅ Пользователю {user_id} установлен тариф Нормал")
    except ValueError:
        await update.message.reply_text("❌ ID пользователя должен быть числом")

async def price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показать цены тарифов"""
    text = "💳 Доступные тарифы:\n\n"
    for tariff in TARIFFS.values():
        text += f"• {tariff['name']}: {tariff['price']} руб - {tariff['messages']} сообщений, до {tariff['chats']} чатов\n"
    
    await update.message.reply_text(text)

# ===== TELEGRAM БОТ =====
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    db.create_user(user.id, user.username)
    
    # Проверяем сессию
    session_ok, session_msg = await check_session()
    session_status = session_msg
    
    if user.id == ADMIN_ID:
        keyboard = [
            [InlineKeyboardButton("🔄 Рассылка", callback_data="broadcast")],
            [InlineKeyboardButton("📊 Статистика", callback_data="stats")],
            [InlineKeyboardButton("👥 Пользователи", callback_data="users")],
            [InlineKeyboardButton("🔍 Проверить сессию", callback_data="check_session")],
            [InlineKeyboardButton("⚙️ Настроить сессию", callback_data="setup_session")]
        ]
        text = f"👑 Панель администратора\n\n{session_status}"
    else:
        keyboard = [
            [InlineKeyboardButton("💳 Тарифы", callback_data="tariffs")],
            [InlineKeyboardButton("📊 Мой профиль", callback_data="profile")],
            [InlineKeyboardButton("🔄 Рассылка", callback_data="broadcast")],
            [InlineKeyboardButton("💸 Пополнить баланс", callback_data="add_balance")]
        ]
        text = f"🤖 Добро пожаловать, {user.first_name}!\n\n{session_status}\n\nЭто бот для автоматической рассылки сообщений в Telegram чаты.\n\nВыберите действие:"
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    if update.message:
        await update.message.reply_text(text, reply_markup=reply_markup)
    else:
        await update.callback_query.edit_message_text(text, reply_markup=reply_markup)

async def check_session_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик проверки сессии"""
    query = update.callback_query
    session_ok, session_msg = await check_session()
    
    if session_ok:
        await query.answer(session_msg, show_alert=True)
    else:
        text = f"{session_msg}\n\n"
        text += "Чтобы настроить сессию, нажмите 'Настроить сессию'"
        await query.answer(text, show_alert=True)

async def setup_session_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик настройки сессии через кнопку"""
    query = update.callback_query
    user_id = query.from_user.id
    
    if user_id != ADMIN_ID:
        await query.answer("❌ Эта функция только для администратора", show_alert=True)
        return
    
    context.user_data['setup_stage'] = 'phone'
    context.user_data['user_id'] = user_id
    
    text = "🔐 Настройка сессии\n\n"
    text += "Введите ваш номер телефона в международном формате:\n"
    text += "Пример: +79123456789"
    
    await query.edit_message_text(text)

async def setup_session_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Команда для настройки сессии через бота"""
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("❌ Эта команда только для администратора")
        return
    
    context.user_data['setup_stage'] = 'phone'
    context.user_data['user_id'] = update.effective_user.id
    
    await update.message.reply_text(
        "🔐 Настройка сессии\n\n"
        "Введите ваш номер телефона в международном формате:\n"
        "Пример: +79123456789"
    )

async def handle_session_setup(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик настройки сессии"""
    user_id = update.effective_user.id
    
    # Проверяем, что это настройка сессии и пользователь - админ
    if context.user_data.get('setup_stage') and context.user_data.get('user_id') == user_id and user_id == ADMIN_ID:
        stage = context.user_data.get('setup_stage')
        text = update.message.text
        
        try:
            if stage == 'phone':
                # Проверяем формат номера
                if not re.match(r'^\+\d{10,15}$', text):
                    await update.message.reply_text("❌ Неверный формат номера. Пример: +79123456789\nПопробуйте снова:")
                    return
                
                context.user_data['phone'] = text
                context.user_data['setup_stage'] = 'code'
                
                # Создаем клиент и запрашиваем код
                client = TelegramClient(StringSession(), int(API_ID), API_HASH)
                await client.connect()
                sent_code = await client.send_code_request(text)
                context.user_data['phone_code_hash'] = sent_code.phone_code_hash
                context.user_data['client'] = client
                
                await update.message.reply_text(
                    "✅ Код подтверждения отправлен!\n\n"
                    "Введите код из Telegram:"
                )
                
            elif stage == 'code':
                # Получаем сохраненные данные
                client = context.user_data['client']
                phone = context.user_data['phone']
                phone_code_hash = context.user_data['phone_code_hash']
                
                # Входим в аккаунт
                await client.sign_in(
                    phone=phone, 
                    code=text, 
                    phone_code_hash=phone_code_hash
                )
                
                # Сохраняем сессию в БАЗУ ДАННЫХ
                session_string = client.session.save()
                db.save_session(session_string)
                
                await client.disconnect()
                
                # Очищаем данные
                context.user_data.clear()
                
                await update.message.reply_text(
                    "✅ Сессия успешно создана и сохранена!\n\n"
                    "Теперь вы можете использовать рассылку."
                )
                
                # Возвращаемся в главное меню
                await start(update, context)
                
        except errors.PhoneNumberInvalidError:
            await update.message.reply_text("❌ Неверный номер телефона. Попробуйте снова:")
        except errors.PhoneCodeInvalidError:
            await update.message.reply_text("❌ Неверный код. Попробуйте снова:")
        except errors.SessionPasswordNeededError:
            await update.message.reply_text("🔐 Этот аккаунт защищен двухфакторной аутентификацией. Введите пароль:")
            context.user_data['setup_stage'] = 'password'
        except Exception as e:
            await update.message.reply_text(f"❌ Ошибка: {str(e)}")
            if 'client' in context.user_data:
                await context.user_data['client'].disconnect()
            context.user_data.clear()
        return

async def tariffs(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    keyboard = []
    for tariff_id, tariff in TARIFFS.items():
        keyboard.append([
            InlineKeyboardButton(
                f"{tariff['name']} - {tariff['price']} руб ({tariff['messages']} сообщений)", 
                callback_data=f"buy_{tariff_id}"
            )
        ])
    keyboard.append([InlineKeyboardButton("🔙 Назад", callback_data="back")])
    
    text = "💳 Доступные тарифы:\n\n"
    for tariff in TARIFFS.values():
        text += f"• {tariff['name']}: {tariff['price']} руб - {tariff['messages']} сообщений, до {tariff['chats']} чатов\n"
    
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard))

async def buy_tariff(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    tariff_id = query.data.split('_')[1]
    user_id = query.from_user.id
    
    if user_id == ADMIN_ID:
        db.set_tariff(user_id, tariff_id)
        await query.answer("✅ Тариф активирован бесплатно!", show_alert=True)
        await profile(update, context)
        return
    
    user = db.get_user(user_id)
    tariff = TARIFFS[tariff_id]
    
    if user[1] >= tariff['price']:
        db.update_balance(user_id, -tariff['price'])
        db.set_tariff(user_id, tariff_id)
        await query.answer("✅ Тариф успешно активирован!", show_alert=True)
        await profile(update, context)
    else:
        await query.answer(f"❌ Недостаточно средств на балансе. Нужно: {tariff['price']} руб", show_alert=True)

async def profile(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user_id = query.from_user.id
    user = db.get_user(user_id)
    
    tariff_name = "Не выбран"
    if user[2]:
        tariff_name = TARIFFS[user[2]]['name']
    
    text = f"📊 Ваш профиль:\n"
    text += f"🆔 ID: {user[0]}\n"
    text += f"💳 Баланс: {user[1]} руб\n"
    text += f"📦 Тариф: {tariff_name}\n"
    text += f"✉️ Осталось сообщений: {user[3]}\n"
    text += f"📅 Регистрация: {user[4][:10]}\n"
    
    keyboard = [
        [InlineKeyboardButton("💳 Пополнить баланс", callback_data="add_balance")],
        [InlineKeyboardButton("💳 Тарифы", callback_data="tariffs")],
        [InlineKeyboardButton("🔙 Назад", callback_data="back")]
    ]
    
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard))

async def add_balance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user_id = query.from_user.id
    
    if user_id == ADMIN_ID:
        db.update_balance(user_id, 1000000)
        await query.answer("✅ Баланс пополнен на 1.000.000 руб!", show_alert=True)
        await profile(update, context)
        return
    
    keyboard = [
        [InlineKeyboardButton("100 руб", callback_data="balance_100")],
        [InlineKeyboardButton("300 руб", callback_data="balance_300")],
        [InlineKeyboardButton("500 руб", callback_data="balance_500")],
        [InlineKeyboardButton("1000 руб", callback_data="balance_1000")],
        [InlineKeyboardButton("🔙 Назад", callback_data="back")]
    ]
    
    text = "💳 Пополнение баланса:\n\n"
    text += "Выберите сумму для пополнения, затем свяжитесь с администратором для оплаты.\n\n"
    text += f"👤 Администратор: {ADMIN_USERNAME}"
    
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard))

async def balance_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    amount = int(query.data.split('_')[1])
    user_id = query.from_user.id
    
    payment_id = db.create_payment(user_id, amount)
    
    text = f"💳 Запрос на пополнение баланса\n\n"
    text += f"Сумма: {amount} руб\n"
    text += f"ID платежа: {payment_id}\n"
    text += f"Ваш ID: {user_id}\n\n"
    text += f"Для оплаты свяжитесь с администратором: {ADMIN_USERNAME}\n\n"
    text += "После оплаты администратор пополнит ваш баланс."
    
    await query.edit_message_text(text)

async def broadcast_setup(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user_id = query.from_user.id
    
    # Проверка сессии
    session_ok, session_msg = await check_session()
    if not session_ok:
        text = f"❌ {session_msg}\n\n"
        text += "Чтобы настроить сессию, нажмите 'Настроить сессию'"
        await query.edit_message_text(text)
        return
    
    user = db.get_user(user_id)
    
    # Проверка доступа
    if user_id != ADMIN_ID:
        if not user[2]:
            await query.answer("❌ У вас нет активного тарифа!", show_alert=True)
            return
        if user[3] <= 0:
            await query.answer("❌ У вас закончились сообщения!", show_alert=True)
            return
    
    context.user_data['broadcast_stage'] = 'message'
    context.user_data['user_id'] = user_id
    
    text = "🔄 Настройка рассылки:\n\n"
    text += "📝 Введите сообщение для рассылки (текст, фото, ссылки):"
    
    await query.edit_message_text(text)

async def handle_broadcast_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    text = update.message.text
    
    # Сначала проверяем настройку сессии
    if context.user_data.get('setup_stage') and context.user_data.get('user_id') == user_id:
        await handle_session_setup(update, context)
        return
    
    # Затем проверяем настройку рассылки
    stage = context.user_data.get('broadcast_stage')
    if not stage or context.user_data.get('user_id') != user_id:
        return
    
    try:
        if stage == 'message':
            # Сохраняем сообщение
            context.user_data['message'] = text
            context.user_data['broadcast_stage'] = 'messages_per_chat'
            
            user = db.get_user(user_id)
            max_messages_per_chat = 100 if user_id == ADMIN_ID else min(50, user[3])
            
            await update.message.reply_text(
                f"✅ Сообщение сохранено!\n\n"
                f"Введите количество сообщений для отправки в КАЖДЫЙ чат (1-{max_messages_per_chat}):\n"
                f"Каждое сообщение будет отправлено указанное количество раз в каждый чат."
            )
        
        elif stage == 'messages_per_chat':
            messages_per_chat = int(text)
            user = db.get_user(user_id)
            max_messages_per_chat = 100 if user_id == ADMIN_ID else min(50, user[3])
            
            if messages_per_chat < 1 or messages_per_chat > max_messages_per_chat:
                await update.message.reply_text(f"❌ Количество сообщений должно быть от 1 до {max_messages_per_chat}")
                return
            
            context.user_data['messages_per_chat'] = messages_per_chat
            context.user_data['broadcast_stage'] = 'interval'
            
            await update.message.reply_text(
                f"✅ Количество сообщений сохранено: {messages_per_chat} на чат\n\n"
                f"Введите интервал между сообщениями (в секундах):\n"
                f"Рекомендуем: 15-30 секунд для избежания блокировки"
            )
        
        elif stage == 'interval':
            interval = float(text)
            if interval < 5 or interval > 3600:
                await update.message.reply_text("❌ Интервал должен быть от 5 до 3600 секунд (рекомендуется 15-30)")
                return
            context.user_data['interval'] = interval
            context.user_data['broadcast_stage'] = 'chats'
            
            user = db.get_user(user_id)
            max_chats = 100 if user_id == ADMIN_ID else TARIFFS[user[2]]['chats']
            
            # Расчет общего количества сообщений
            total_messages_needed = context.user_data['messages_per_chat'] * max_chats
            messages_left = 1000000 if user_id == ADMIN_ID else user[3]
            
            if user_id != ADMIN_ID and total_messages_needed > messages_left:
                await update.message.reply_text(
                    f"❌ Недостаточно сообщений!\n"
                    f"Нужно: {total_messages_needed} сообщений\n"
                    f"Доступно: {messages_left} сообщений\n\n"
                    f"Уменьшите количество сообщений на чат или количество чатов."
                )
                context.user_data['broadcast_stage'] = 'messages_per_chat'
                return
            
            await update.message.reply_text(
                f"✅ Интервал сохранен: {interval} сек\n"
                f"📊 Всего будет отправлено: до {total_messages_needed} сообщений\n\n"
                f"Теперь отправьте ссылки на чаты (по одной на сообщение).\n"
                f"Формат: @username или https://t.me/username или +79123456789\n\n"
                f"Отправьте 'готово' когда закончите (максимум {max_chats} чатов):\n"
                f"1/{max_chats}:"
            )
            context.user_data['chats'] = []
        
        elif stage == 'chats':
            if text.lower() == 'готово':
                if not context.user_data['chats']:
                    await update.message.reply_text("❌ Вы не добавили ни одного чата!")
                    return
                
                total_messages = len(context.user_data['chats']) * context.user_data['messages_per_chat']
                await update.message.reply_text(
                    f"✅ Все чаты получены! Начинаю рассылку...\n"
                    f"📊 Статистика:\n"
                    f"• Чатов: {len(context.user_data['chats'])}\n"
                    f"• Сообщений на чат: {context.user_data['messages_per_chat']}\n"
                    f"• Всего сообщений: {total_messages}\n"
                    f"• Интервал: {context.user_data['interval']} сек"
                )
                await start_broadcast(update, context)
                return
            
            # Проверка валидности ссылки/username/номера
            if not re.match(r'https?://t\.me/[\w@]+|@[\w]+|t\.me/[\w@]+|\+\d{10,15}', text):
                await update.message.reply_text("❌ Неверный формат. Используйте: @username, https://t.me/username или номер телефона")
                return
            
            user = db.get_user(user_id)
            max_chats = 100 if user_id == ADMIN_ID else TARIFFS[user[2]]['chats']
            
            context.user_data['chats'].append(text)
            current_count = len(context.user_data['chats'])
            
            if current_count >= max_chats:
                total_messages = len(context.user_data['chats']) * context.user_data['messages_per_chat']
                await update.message.reply_text(
                    f"✅ Достигнут лимит чатов! Начинаю рассылку...\n"
                    f"📊 Всего сообщений: {total_messages}"
                )
                await start_broadcast(update, context)
            else:
                await update.message.reply_text(
                    f"✅ Чат добавлен! {current_count}/{max_chats}\n"
                    f"Отправьте следующую ссылку или 'готово' для начала рассылки:"
                )
    
    except ValueError:
        await update.message.reply_text("❌ Введите корректное число")

async def start_broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    data = context.user_data
    
    try:
        # Запуск рассылки
        success, stats = await run_telethon_broadcast(data, user_id, update)
        
        if success:
            # Списание сообщений у обычных пользователей
            if user_id != ADMIN_ID:
                total_messages_used = len(data['chats']) * data['messages_per_chat']
                db.update_messages_left(user_id, total_messages_used)
            
            await update.message.reply_text(
                f"✅ Рассылка завершена успешно!\n\n"
                f"📊 Статистика:\n"
                f"• Успешных отправок: {stats['success']}\n"
                f"• Ошибок: {stats['errors']}\n"
                f"• Всего чатов: {len(data['chats'])}\n"
                f"• Сообщений на чат: {data['messages_per_chat']}\n"
                f"• Всего отправлено: {stats['success']} сообщений\n"
                f"• Интервал: {data['interval']} сек\n"
                f"• Осталось сообщений: {db.get_user(user_id)[3] if user_id != ADMIN_ID else '∞'}"
            )
        else:
            await update.message.reply_text("❌ Ошибка при рассылке. Проверьте сессию и настройки.")
    
    except Exception as e:
        logger.error(f"Ошибка рассылки: {e}")
        await update.message.reply_text(f"❌ Критическая ошибка: {str(e)}")
    
    # Очистка данных
    context.user_data.clear()

async def run_telethon_broadcast(data, user_id, update=None):
    """Запуск рассылки через Telethon с одновременной отправкой во все чаты"""
    stats = {'success': 0, 'errors': 0}
    
    try:
        session_string = db.get_session()
        if not session_string:
            logger.error("Сессия не найдена в базе данных")
            return False, stats
            
        async with TelegramClient(StringSession(session_string), int(API_ID), API_HASH) as client:
            await client.connect()
            
            # Проверяем авторизацию
            if not await client.is_user_authorized():
                logger.error("Сессия не авторизована")
                return False, stats
            
            # Проверяем, есть ли у аккаунта Telegram Premium
            me = await client.get_me()
            has_premium = getattr(me, 'premium', False)
            
            # Добавляем премиум эмодзи если есть премиум
            message = data['message']
            if has_premium:
                message = "⭐ " + message
            
            interval = data['interval']
            chats = data['chats']
            messages_per_chat = data['messages_per_chat']
            
            # Отправка прогресса
            if update:
                progress_msg = await update.message.reply_text("🔄 Начинаю рассылку... 0%")
            
            total_chats = len(chats)
            total_messages = total_chats * messages_per_chat
            sent_messages = 0
            
            # Создаем задачи для одновременной отправки
            tasks = []
            
            for chat_identifier in chats:
                # Создаем задачу для каждого чата
                task = asyncio.create_task(
                    send_to_chat(client, chat_identifier, message, messages_per_chat, interval, stats)
                )
                tasks.append(task)
            
            # Запускаем все задачи одновременно
            await asyncio.gather(*tasks, return_exceptions=True)
            
            if update:
                await progress_msg.delete()
            
            logger.info(f"Рассылка завершена. Успешно: {stats['success']}, Ошибок: {stats['errors']}")
            return True, stats
            
    except Exception as e:
        logger.error(f"Ошибка Telethon: {e}")
        return False, stats

async def send_to_chat(client, chat_identifier, message, messages_per_chat, interval, stats):
    """Отправка сообщений в один чат"""
    try:
        # Пытаемся получить entity чата
        try:
            entity = await client.get_entity(chat_identifier)
        except ValueError:
            # Если не найден, пробуем вступить в чат
            try:
                if re.match(r'\+\d{10,15}', chat_identifier):
                    # Это номер телефона
                    entity = await client.get_entity(chat_identifier)
                else:
                    # Это username или ссылка - пробуем вступить
                    entity = await client.join_chat(chat_identifier)
            except Exception as e:
                logger.warning(f"Не удалось вступить в чат {chat_identifier}: {e}")
                stats['errors'] += messages_per_chat
                return

        # Отправляем указанное количество сообщений в этот чат
        for message_num in range(messages_per_chat):
            try:
                await client.send_message(entity, message)
                stats['success'] += 1
                logger.info(f"Отправлено сообщение {message_num + 1}/{messages_per_chat} в {chat_identifier}")
                
                # Задержка между сообщениями в одном чате (кроме последнего сообщения)
                if interval > 0 and message_num < messages_per_chat - 1:
                    await asyncio.sleep(interval)
                
            except errors.FloodWaitError as e:
                logger.warning(f"Flood wait: {e.seconds} секунд")
                await asyncio.sleep(e.seconds)
                # Пробуем снова после ожидания
                try:
                    await client.send_message(entity, message)
                    stats['success'] += 1
                except:
                    stats['errors'] += 1
            
            except Exception as e:
                logger.error(f"Ошибка отправки сообщения {message_num + 1} в {chat_identifier}: {e}")
                stats['errors'] += 1
                # Прерываем отправку в этот чат при ошибке
                break
    
    except errors.ChatWriteForbiddenError:
        logger.warning(f"Нет прав для отправки в {chat_identifier}")
        stats['errors'] += messages_per_chat
    
    except Exception as e:
        logger.error(f"Ошибка работы с чатом {chat_identifier}: {e}")
        stats['errors'] += messages_per_chat

async def admin_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    cursor = db.conn.cursor()
    
    # Статистика пользователей
    cursor.execute('SELECT COUNT(*) FROM users')
    total_users = cursor.fetchone()[0]
    
    cursor.execute('SELECT COUNT(*) FROM users WHERE tariff IS NOT NULL')
    active_users = cursor.fetchone()[0]
    
    cursor.execute('SELECT SUM(balance) FROM users')
    total_balance = cursor.fetchone()[0] or 0
    
    # Проверяем сессию
    session_ok, session_msg = await check_session()
    session_status = "✅ Активна" if session_ok else f"❌ {session_msg}"
    
    text = f"📊 Статистика бота:\n\n"
    text += f"👥 Всего пользователей: {total_users}\n"
    text += f"✅ Активных: {active_users}\n"
    text += f"💰 Общий баланс: {total_balance} руб\n"
    text += f"🔐 Сессия: {session_status}\n"
    text += f"🆔 Админ: {ADMIN_USERNAME}"
    
    keyboard = [[InlineKeyboardButton("🔙 Назад", callback_data="back")]]
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard))

async def admin_users(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    cursor = db.conn.cursor()
    
    cursor.execute('SELECT user_id, username, balance, tariff, messages_left FROM users ORDER BY registration_date DESC LIMIT 10')
    users = cursor.fetchall()
    
    text = "👥 Последние пользователи:\n\n"
    for user in users:
        text += f"🆔 {user[0]} | @{user[1] or 'N/A'}\n"
        text += f"💰 {user[2]} руб | 📦 {user[3] or 'Нет'} | ✉️ {user[4]}\n\n"
    
    keyboard = [[InlineKeyboardButton("🔙 Назад", callback_data="back")]]
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard))

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    data = query.data
    
    try:
        if data == "tariffs":
            await tariffs(update, context)
        elif data == "profile":
            await profile(update, context)
        elif data == "add_balance":
            await add_balance(update, context)
        elif data == "broadcast":
            await broadcast_setup(update, context)
        elif data == "stats":
            await admin_stats(update, context)
        elif data == "users":
            await admin_users(update, context)
        elif data == "check_session":
            await check_session_handler(update, context)
        elif data == "setup_session":
            await setup_session_handler(update, context)
        elif data.startswith("buy_"):
            await buy_tariff(update, context)
        elif data.startswith("balance_"):
            await balance_handler(update, context)
        elif data == "back":
            await start(update, context)
    except Exception as e:
        logger.error(f"Ошибка обработки callback: {e}")
        await query.answer("Произошла ошибка")

def main():
    # Создаем папку для сессий (на всякий случай)
    os.makedirs('sessions', exist_ok=True)
    
    # Проверяем обязательные параметры
    required_params = [
        ("BOT_TOKEN", BOT_TOKEN),
        ("API_ID", API_ID),
        ("API_HASH", API_HASH)
    ]
    
    for param_name, param_value in required_params:
        if "YOUR_" in str(param_value) or not param_value:
            print(f"❌ Замените {param_name} в коде на реальное значение")
            return
    
    # Создаем приложение
    application = Application.builder().token(BOT_TOKEN).build()
    
    # Обработчики
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("setup_session", setup_session_command))
    application.add_handler(CommandHandler("add_id_vip", add_id_vip))
    application.add_handler(CommandHandler("add_id_start", add_id_start))
    application.add_handler(CommandHandler("add_id_buisnes", add_id_buisnes))
    application.add_handler(CommandHandler("add_id_normal", add_id_normal))
    application.add_handler(CommandHandler("price", price))
    application.add_handler(CallbackQueryHandler(button_handler))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_broadcast_input))
    
    # Запуск бота
    print("🤖 Бот запущен...")
    print(f"👑 Админ ID: {ADMIN_ID}")
    print(f"📞 Админ: {ADMIN_USERNAME}")
    print("📝 Логи сохраняются в bot.log")
    
    # Проверяем сессию при запуске
    async def check_session_on_start():
        session_ok, session_msg = await check_session()
        if session_ok:
            print(f"✅ {session_msg}")
        else:
            print(f"❌ {session_msg}")
            print("💡 Используйте команду /setup_session в боте для настройки сессии")
    
    # Запускаем проверку сессии
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    loop.run_until_complete(check_session_on_start())
    
    application.run_polling()

if __name__ == "__main__":
    main()
import telebot
import sqlite3
import time
from datetime import datetime, timedelta
from telebot import types
import random
import string

# ========== НАСТРОЙКИ ==========
TOKEN = "8229547947:AAEMIyjgtHIGLyO9gva_kA6vYZVVcUWARwU"
ADMIN_USERNAME = "cartoon1_11"  # без @
DAILY_FEE = 30000

# ========== БАЗА ДАННЫХ ==========
conn = sqlite3.connect('debts.db', check_same_thread=False)
cursor = conn.cursor()

# Таблица пользователей
cursor.execute('''
CREATE TABLE IF NOT EXISTS users (
    tg_id TEXT PRIMARY KEY,
    tg_username TEXT,
    game_nick TEXT,
    server TEXT,
    debt INTEGER DEFAULT 0,
    last_update TEXT,
    created TEXT
)
''')

# Таблица платежей
cursor.execute('''
CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT,
    amount INTEGER,
    code TEXT,
    status TEXT DEFAULT 'pending',
    date TEXT
)
''')
conn.commit()

# ========== БОТ ==========
bot = telebot.TeleBot(TOKEN)

# Временные данные
temp = {}

# ========== ФУНКЦИИ ==========
def generate_code():
    """Генерация кода платежа"""
    return 'PAY-' + ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))

def get_debt(user_id):
    """Получить долг с учетом просрочки"""
    cursor.execute('SELECT debt, last_update FROM users WHERE tg_id = ?', (user_id,))
    row = cursor.fetchone()
    if not row:
        return 0
    
    debt, last = row
    if last:
        try:
            last_date = datetime.strptime(last, '%Y-%m-%d')
            days = (datetime.now() - last_date).days
            if days > 0:
                debt += days * DAILY_FEE
                cursor.execute('UPDATE users SET debt = ?, last_update = ? WHERE tg_id = ?',
                              (debt, datetime.now().strftime('%Y-%m-%d'), user_id))
                conn.commit()
        except:
            pass
    return debt

# ========== КОМАНДЫ ==========
@bot.message_handler(commands=['start'])
def start(message):
    """Главное меню"""
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    btn1 = types.KeyboardButton("📋 Мой долг")
    btn2 = types.KeyboardButton("💰 Оплатить")
    btn3 = types.KeyboardButton("📜 Правила")
    btn4 = types.KeyboardButton("🆘 Помощь")
    markup.add(btn1, btn2, btn3, btn4)
    
    welcome_text = (
        f"👋 Привет, {message.from_user.first_name}!\n\n"
        f"🤖 Бот для учета долгов в семье\n"
        f"💰 Ежедневный взнос: {DAILY_FEE:,} ₽\n\n"
        f"🔽 Выбери действие:"
    ).replace(',', ' ')
    
    bot.send_message(message.chat.id, welcome_text, reply_markup=markup)

@bot.message_handler(commands=['register'])
def register(message):
    """Регистрация нового игрока"""
    user_id = str(message.from_user.id)
    
    # Проверка на уже зарегистрированного
    cursor.execute('SELECT * FROM users WHERE tg_id = ?', (user_id,))
    if cursor.fetchone():
        bot.reply_to(message, "❌ Ты уже зарегистрирован!")
        return
    
    if not message.from_user.username:
        bot.reply_to(message, "❌ Установи username в Telegram (в настройках)!")
        return
    
    temp[user_id] = {'tg_username': f"@{message.from_user.username}"}
    
    msg = bot.reply_to(message, "🎮 Введи свой **игровой никнейм** (как в игре):")
    bot.register_next_step_handler(msg, process_nick)

def process_nick(message):
    """Обработка ника"""
    user_id = str(message.from_user.id)
    temp[user_id]['game_nick'] = message.text.strip()
    
    msg = bot.reply_to(message, "🌍 Введи **название сервера** (например: Amazing RP):")
    bot.register_next_step_handler(msg, process_server)

def process_server(message):
    """Обработка сервера и сохранение"""
    user_id = str(message.from_user.id)
    server = message.text.strip()
    
    data = temp[user_id]
    tg_username = data['tg_username']
    game_nick = data['game_nick']
    
    now = datetime.now().strftime('%Y-%m-%d')
    
    try:
        cursor.execute('''
            INSERT INTO users (tg_id, tg_username, game_nick, server, debt, last_update, created)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (user_id, tg_username, game_nick, server, 0, now, now))
        conn.commit()
        
        bot.reply_to(
            message,
            f"✅ **Регистрация готова!**\n\n"
            f"👤 Игрок: {game_nick}\n"
            f"🌍 Сервер: {server}\n"
            f"💰 Долг: 0 ₽\n\n"
            f"Теперь админ может добавить тебе долг."
        )
        
        # Уведомление админу
        try:
            bot.send_message(
                f'@{ADMIN_USERNAME}',
                f"📢 **Новая регистрация**\n\n"
                f"👤 {game_nick}\n"
                f"🌍 {server}\n"
                f"📱 {tg_username}"
            )
        except:
            pass
        
        del temp[user_id]
        
    except Exception as e:
        bot.reply_to(message, f"❌ Ошибка: {e}")

@bot.message_handler(func=lambda message: message.text == "📋 Мой долг")
def my_debt(message):
    """Проверка своего долга"""
    user_id = str(message.from_user.id)
    
    cursor.execute('SELECT game_nick, server, debt FROM users WHERE tg_id = ?', (user_id,))
    user = cursor.fetchone()
    
    if not user:
        bot.reply_to(message, "❌ Ты не зарегистрирован! Используй /register")
        return
    
    game_nick, server, debt = user
    current_debt = get_debt(user_id)
    
    response = (
        f"📊 **ТВОЙ ДОЛГ**\n\n"
        f"👤 Игрок: {game_nick}\n"
        f"🌍 Сервер: {server}\n"
        f"💰 Сумма: {current_debt:,} ₽\n\n"
        f"⏰ +{DAILY_FEE:,} ₽ каждый день в 00:00"
    ).replace(',', ' ')
    
    bot.send_message(message.chat.id, response)

@bot.message_handler(func=lambda message: message.text == "💰 Оплатить")
def pay(message):
    """Оплата долга"""
    user_id = str(message.from_user.id)
    
    # Проверка регистрации
    cursor.execute('SELECT game_nick FROM users WHERE tg_id = ?', (user_id,))
    user = cursor.fetchone()
    
    if not user:
        bot.reply_to(message, "❌ Ты не зарегистрирован! Используй /register")
        return
    
    game_nick = user[0]
    current_debt = get_debt(user_id)
    
    if current_debt <= 0:
        bot.reply_to(message, "✅ У тебя нет долга!")
        return
    
    # Генерируем код платежа
    code = generate_code()
    
    # Сохраняем платеж
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    cursor.execute('''
        INSERT INTO payments (user_id, amount, code, status, date)
        VALUES (?, ?, ?, ?, ?)
    ''', (user_id, current_debt, code, 'pending', now))
    conn.commit()
    
    payment_text = (
        f"💰 **ОПЛАТА ДОЛГА**\n\n"
        f"👤 Игрок: {game_nick}\n"
        f"💰 Сумма: {current_debt:,} ₽\n\n"
        f"🔢 **КОД ПЛАТЕЖА:** `{code}`\n\n"
        f"💳 **Реквизиты:**\n"
        f"• Сбербанк: 2202 2022 2022 2022\n"
        f"• Тинькофф: 5536 9137 1234 5678\n\n"
        f"📌 **ВАЖНО!** В комментарии к платежу укажи код: `{code}`\n\n"
        f"📸 После оплаты отправь СКРИНШОТ сюда"
    ).replace(',', ' ')
    
    bot.send_message(message.chat.id, payment_text)
    
    msg = bot.reply_to(message, "📸 Отправь скриншот подтверждения оплаты:")
    bot.register_next_step_handler(msg, process_payment, code, current_debt, game_nick)

def process_payment(message, code, amount, game_nick):
    """Обработка скриншота"""
    if not message.photo:
        bot.reply_to(message, "❌ Отправь фото (скриншот)!")
        return
    
    user_id = str(message.from_user.id)
    file_id = message.photo[-1].file_id
    
    # Получаем username
    cursor.execute('SELECT tg_username FROM users WHERE tg_id = ?', (user_id,))
    tg_username = cursor.fetchone()[0]
    
    # Кнопки для админа
    keyboard = types.InlineKeyboardMarkup()
    btn1 = types.InlineKeyboardButton("✅ Подтвердить", callback_data=f"confirm_{code}")
    btn2 = types.InlineKeyboardButton("❌ Отклонить", callback_data=f"reject_{code}")
    keyboard.add(btn1, btn2)
    
    # Отправляем админу
    caption = (
        f"💰 **НОВЫЙ ПЛАТЕЖ**\n\n"
        f"👤 Игрок: {game_nick}\n"
        f"📱 {tg_username}\n"
        f"🔢 Код: `{code}`\n"
        f"💰 Сумма: {amount:,} ₽"
    ).replace(',', ' ')
    
    bot.send_photo(
        f'@{ADMIN_USERNAME}',
        file_id,
        caption=caption,
        parse_mode='Markdown',
        reply_markup=keyboard
    )
    
    bot.send_message(
        message.chat.id,
        f"✅ Заявка отправлена админу!\nКод: `{code}`\nОжидай подтверждения."
    )

@bot.message_handler(func=lambda message: message.text == "📜 Правила")
def rules(message):
    """Правила семьи"""
    rules_text = (
        f"📜 **ПРАВИЛА СЕМЬИ**\n\n"
        f"💰 Ежедневный взнос: {DAILY_FEE:,} ₽\n"
        f"⏰ Срок оплаты: до 00:00\n\n"
        f"⚠️ **ШТРАФЫ:**\n"
        f"• 3 дня без оплаты: 90,000 + 15%\n"
        f"• 7 дней без оплаты: 210,000 + 40,000 + ИСКЛЮЧЕНИЕ\n\n"
        f"👑 Админ: @{ADMIN_USERNAME}"
    ).replace(',', ' ')
    
    bot.send_message(message.chat.id, rules_text)

@bot.message_handler(func=lambda message: message.text == "🆘 Помощь")
def help_message(message):
    """Помощь"""
    help_text = (
        f"🆘 **ПОМОЩЬ**\n\n"
        f"📱 **Команды:**\n"
        f"• /register - регистрация\n"
        f"• /start - главное меню\n\n"
        f"👑 **Админ:** @{ADMIN_USERNAME}\n"
        f"По всем вопросам обращайся к админу."
    )
    
    bot.send_message(message.chat.id, help_text)

# ========== АДМИН КОМАНДЫ ==========
@bot.message_handler(commands=['add'])
def add_debt(message):
    """Добавить долг (только админ)"""
    if message.from_user.username != ADMIN_USERNAME:
        bot.reply_to(message, "❌ Нет прав!")
        return
    
    try:
        parts = message.text.split()
        if len(parts) < 3:
            bot.reply_to(message, "❌ Использование: /add @username сумма")
            return
        
        tg_username = parts[1]
        if not tg_username.startswith('@'):
            tg_username = '@' + tg_username
        
        amount = int(parts[2])
        
        # Ищем пользователя
        cursor.execute('SELECT tg_id, game_nick FROM users WHERE tg_username = ?', (tg_username,))
        user = cursor.fetchone()
        
        if not user:
            bot.reply_to(message, f"❌ Пользователь {tg_username} не найден!")
            return
        
        user_id, game_nick = user
        
        # Обновляем долг
        now = datetime.now().strftime('%Y-%m-%d')
        cursor.execute('''
            UPDATE users SET debt = ?, last_update = ?, created = ? 
            WHERE tg_id = ?
        ''', (amount, now, now, user_id))
        conn.commit()
        
        bot.reply_to(
            message,
            f"✅ Долг добавлен!\n\n"
            f"👤 {game_nick}\n"
            f"💰 {amount:,} ₽".replace(',', ' ')
        )
        
        # Уведомление должнику
        try:
            bot.send_message(
                user_id,
                f"⚠️ Вам добавлен долг: {amount:,} ₽".replace(',', ' ')
            )
        except:
            pass
            
    except Exception as e:
        bot.reply_to(message, f"❌ Ошибка: {e}")

# ========== КНОПКИ ПОДТВЕРЖДЕНИЯ ==========
@bot.callback_query_handler(func=lambda call: True)
def callback_handler(call):
    """Обработка нажатий на кнопки"""
    
    if call.data.startswith('confirm_'):
        code = call.data.replace('confirm_', '')
        
        # Получаем платеж
        cursor.execute('SELECT user_id, amount FROM payments WHERE code = ? AND status = "pending"', (code,))
        payment = cursor.fetchone()
        
        if not payment:
            bot.answer_callback_query(call.id, "❌ Платеж не найден или уже обработан")
            return
        
        user_id, amount = payment
        
        # Обновляем статус платежа
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        cursor.execute('''
            UPDATE payments SET status = 'confirmed' WHERE code = ?
        ''', (code,))
        
        # Обновляем долг пользователя
        current_debt = get_debt(user_id)
        new_debt = max(0, current_debt - amount)
        today = datetime.now().strftime('%Y-%m-%d')
        
        cursor.execute('''
            UPDATE users SET debt = ?, last_update = ? WHERE tg_id = ?
        ''', (new_debt, today, user_id))
        
        conn.commit()
        
        # Обновляем сообщение админа
        bot.edit_message_caption(
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            caption=call.message.caption + "\n\n✅ **ПОДТВЕРЖДЕНО**",
            parse_mode='Markdown'
        )
        
        bot.answer_callback_query(call.id, "✅ Платеж подтвержден!")
        
        # Уведомляем пользователя
        try:
            bot.send_message(
                user_id,
                f"✅ **Платеж подтвержден!**\n\n"
                f"💰 Сумма: {amount:,} ₽\n"
                f"💎 Остаток: {new_debt:,} ₽".replace(',', ' ')
            )
        except:
            pass
    
    elif call.data.startswith('reject_'):
        code = call.data.replace('reject_', '')
        
        # Получаем платеж
        cursor.execute('SELECT user_id FROM payments WHERE code = ?', (code,))
        payment = cursor.fetchone()
        
        if not payment:
            bot.answer_callback_query(call.id, "❌ Платеж не найден")
            return
        
        user_id = payment[0]
        
        # Обновляем статус
        cursor.execute('''
            UPDATE payments SET status = 'rejected' WHERE code = ?
        ''', (code,))
        conn.commit()
        
        # Обновляем сообщение админа
        bot.edit_message_caption(
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            caption=call.message.caption + "\n\n❌ **ОТКЛОНЕНО**",
            parse_mode='Markdown'
        )
        
        bot.answer_callback_query(call.id, "❌ Платеж отклонен")
        
        # Уведомляем пользователя
        try:
            bot.send_message(
                user_id,
                f"❌ **Платеж отклонен!**\n\n"
                f"🔢 Код: {code}\n"
                f"📞 Свяжись с @{ADMIN_USERNAME}"
            )
        except:
            pass

# ========== ЕЖЕДНЕВНОЕ НАЧИСЛЕНИЕ ==========
def daily_check():
    """Проверка каждый час"""
    while True:
        now = datetime.now()
        if now.hour == 0 and now.minute == 0:
            # Начисляем долги всем
            cursor.execute('SELECT tg_id FROM users')
            users = cursor.fetchall()
            
            for (user_id,) in users:
                try:
                    new_debt = get_debt(user_id)
                    # Уведомление
                    try:
                        bot.send_message(
                            user_id,
                            f"⚠️ **Ежедневное начисление**\n\n"
                            f"💰 +{DAILY_FEE:,} ₽\n"
                            f"💎 Текущий долг: {new_debt:,} ₽".replace(',', ' ')
                        )
                    except:
                        pass
                except:
                    pass
            
            # Уведомление админу
            try:
                bot.send_message(
                    f'@{ADMIN_USERNAME}',
                    f"✅ Ежедневное начисление выполнено"
                )
            except:
                pass
        
        time.sleep(60)  # Проверка каждую минуту

import threading
thread = threading.Thread(target=daily_check, daemon=True)
thread.start()

# ========== ЗАПУСК ==========
if __name__ == "__main__":
    print("🚀 Бот запущен")
    print(f"👑 Админ: @{ADMIN_USERNAME}")
    print("📋 Кнопки: Мой долг, Оплатить, Правила, Помощь")
    print("✅ Все команды работают!")
    
    bot.infinity_polling()
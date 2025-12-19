import asyncio
import logging
import sqlite3
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    ReplyKeyboardMarkup, KeyboardButton, 
    InlineKeyboardMarkup, InlineKeyboardButton
)

# --- КОНФИГУРАЦИЯ ---
API_TOKEN = "8388968900:AAEgcozKeK1l8UWbbk_pM13EEuJg4sJK8bI"
OWNER_ID = 8096962823 
SECOND_ADMIN_ID = 7977205266 

# --- РАБОТА С БАЗОЙ ДАННЫХ ---
def db_init():
    conn = sqlite3.connect("bot_data.db")
    cursor = conn.cursor()
    cursor.execute("CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, is_muted INTEGER DEFAULT 0)")
    cursor.execute("CREATE TABLE IF NOT EXISTS admins (user_id INTEGER PRIMARY KEY, username TEXT)")
    cursor.execute("CREATE TABLE IF NOT EXISTS content (key TEXT PRIMARY KEY, value TEXT)")
    cursor.execute("INSERT OR IGNORE INTO admins (user_id, username) VALUES (?, ?)", (OWNER_ID, "Владелец"))
    cursor.execute("INSERT OR IGNORE INTO admins (user_id, username) VALUES (?, ?)", (SECOND_ADMIN_ID, "Администратор"))
    cursor.execute("INSERT OR IGNORE INTO content (key, value) VALUES ('schedule', '📚 Расписание пока не загружено.')")
    cursor.execute("INSERT OR IGNORE INTO content (key, value) VALUES ('tasks', '📎 Задания пока не загружены.')")
    conn.commit()
    conn.close()

def get_admins():
    conn = sqlite3.connect("bot_data.db")
    cursor = conn.cursor()
    cursor.execute("SELECT user_id FROM admins")
    admins = {row[0] for row in cursor.fetchall()}
    conn.close()
    return admins

def update_content(key, value):
    conn = sqlite3.connect("bot_data.db")
    cursor = conn.cursor()
    cursor.execute("UPDATE content SET value = ? WHERE key = ?", (value, key))
    conn.commit()
    conn.close()

def get_content(key):
    conn = sqlite3.connect("bot_data.db")
    cursor = conn.cursor()
    cursor.execute("SELECT value FROM content WHERE key = ?", (key,))
    res = cursor.fetchone()
    conn.close()
    return res[0] if res else "Пусто"

async def auto_broadcast_triple(bot: Bot, text: str):
    conn = sqlite3.connect("bot_data.db")
    cursor = conn.cursor()
    cursor.execute("SELECT user_id FROM users WHERE is_muted = 0")
    users = cursor.fetchall()
    conn.close()
    for i in range(1):
        for (u_id,) in users:
            try: await bot.send_message(u_id, text, parse_mode="HTML")
            except: pass
        if i < 2: await asyncio.sleep(1)

# --- СОСТОЯНИЯ ---
class AdminStates(StatesGroup):
    waiting_for_broadcast = State()
    waiting_for_schedule = State()
    waiting_for_tasks = State()
    waiting_for_confirm_sch = State()
    waiting_for_confirm_tasks = State()
    waiting_for_new_admin = State()
    waiting_for_del_admin = State()
    at_edu = State() # Метка нахождения в Обучении
    at_other = State() # Метка нахождения в Прочем
    at_admin_main = State() # Метка в корне админки

# --- КЛАВИАТУРЫ ---
def get_main_kb(user_id):
    buttons = [[KeyboardButton(text="📚 Расписание"), KeyboardButton(text="📎 Задания")],
               [KeyboardButton(text="⚙️ Настройки")]]
    if user_id in get_admins():
        buttons.append([KeyboardButton(text="🛠 Административная панель")])
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)

def get_admin_main_kb():
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text="📚 Обучение"), KeyboardButton(text="⚙️ Прочее")],
                                         [KeyboardButton(text="↩️ Вернуться")]], resize_keyboard=True)

def get_admin_edu_kb():
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text="📥 Загрузить расписание"), KeyboardButton(text="📥 Загрузить задания")],
                                         [KeyboardButton(text="🗑️ Удалить расписание"), KeyboardButton(text="🗑️ Удалить задания")],
                                         [KeyboardButton(text="🚨 Оповещение")],
                                         [KeyboardButton(text="↩️ Вернуться")]], resize_keyboard=True)

def get_admin_other_kb():
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text="📈 Статистика"), KeyboardButton(text="⚔️ Список администрации")],
                                         [KeyboardButton(text="➕ Добавить администратора"), KeyboardButton(text="➖ Удалить администратора")],
                                         [KeyboardButton(text="↩️ Вернуться")]], resize_keyboard=True)

def get_confirm_kb():
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🚨 Оповестить пользователей", callback_data="confirm_notify")],
                                                 [InlineKeyboardButton(text="📥 Сохранить без оповещений", callback_data="confirm_silent")]])

bot = Bot(token=API_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

# --- ТЕКСТЫ ---
def get_welcome_text(message: types.Message):
    name = message.from_user.username if message.from_user.username else message.from_user.first_name
    return f"Привет, @{name}! 👋\n\n⏳ Я Ваш бот-помощник, выберите необходимый пункт:"

# --- ХЕНДЛЕРЫ ---
@dp.message(Command("start"))
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    db_init()
    conn = sqlite3.connect("bot_data.db")
    cursor = conn.cursor()
    cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (uid,))
    if uid in get_admins():
        username = f"@{message.from_user.username}" if message.from_user.username else message.from_user.first_name
        cursor.execute("UPDATE admins SET username = ? WHERE user_id = ?", (username, uid))
    conn.commit(); conn.close()
    await message.answer(get_welcome_text(message), reply_markup=get_main_kb(uid))

@dp.message(F.text == "📚 Расписание")
async def show_sch(m: types.Message): await m.answer(get_content("schedule"), parse_mode="HTML")

@dp.message(F.text == "📎 Задания")
async def show_tsk(m: types.Message): await m.answer(get_content("tasks"), parse_mode="HTML")

# --- АДМИН-НАВИГАЦИЯ ---
@dp.message(F.text == "🛠 Административная панель")
async def adm_main(m: types.Message, state: FSMContext):
    if m.from_user.id in get_admins():
        await state.set_state(AdminStates.at_admin_main)
        await m.answer("👋 Вы находитесь в административной панели:", reply_markup=get_admin_main_kb())

@dp.message(F.text == "📚 Обучение")
async def adm_edu(m: types.Message, state: FSMContext):
    if m.from_user.id in get_admins():
        await state.set_state(AdminStates.at_edu)
        await m.answer("📚 Вы находитесь в управлении обучением:", reply_markup=get_admin_edu_kb())

@dp.message(F.text == "⚙️ Прочее")
async def adm_other(m: types.Message, state: FSMContext):
    if m.from_user.id in get_admins():
        await state.set_state(AdminStates.at_other)
        await m.answer("⚙️ Вы находитесь в основном управлении:", reply_markup=get_admin_other_kb())

@dp.message(F.text == "↩️ Вернуться")
async def smart_back(m: types.Message, state: FSMContext):
    current_state = await state.get_state()
    uid = m.from_user.id
    
    if current_state in [AdminStates.at_edu, AdminStates.at_other]:
        await state.set_state(AdminStates.at_admin_main)
        await m.answer("👋 Вы находитесь в административной панели:", reply_markup=get_admin_main_kb())
    else:
        await state.clear()
        await m.answer(get_welcome_text(m), reply_markup=get_main_kb(uid))

# --- ЛОГИКА ОБУЧЕНИЯ ---
@dp.message(F.text == "🚨 Оповещение")
async def broad_start(m: types.Message, state: FSMContext):
    if m.from_user.id in get_admins():
        await m.answer("✏️ Введите текст для оповещения пользователей:"); await state.set_state(AdminStates.waiting_for_broadcast)

@dp.message(AdminStates.waiting_for_broadcast)
async def broad_proc(m: types.Message, state: FSMContext):
    await m.answer("🚀 Запускаем оповещение пользователей...")
    await auto_broadcast_triple(bot, f"🚨 Важное оповещение:\n\n{m.text}")
    await m.answer("✅ Рассылка завершена!"); await state.set_state(AdminStates.at_edu)

@dp.message(F.text == "📥 Загрузить расписание")
async def sch_up(m: types.Message, state: FSMContext):
    if m.from_user.id in get_admins():
        await m.answer("✏️ Отправьте новое расписание:"); await state.set_state(AdminStates.waiting_for_schedule)

@dp.message(AdminStates.waiting_for_schedule)
async def sch_proc(m: types.Message, state: FSMContext):
    await state.update_data(txt=m.html_text)
    await m.answer(f"✅ Информация получена:\n\n{m.text}", reply_markup=get_confirm_kb())
    await state.set_state(AdminStates.waiting_for_confirm_sch)

@dp.callback_query(AdminStates.waiting_for_confirm_sch)
async def sch_conf(cb: types.CallbackQuery, state: FSMContext):
    data = await state.get_data(); update_content("schedule", data['txt'])
    if cb.data == "confirm_notify":
        await cb.message.edit_text("✅ Сохранено... Оповещаю!"); await auto_broadcast_triple(bot, "🔔 Обновлено расписание!")
    else: await cb.message.edit_text("📥 Сохранено без уведомлений пользователям!")
    await state.set_state(AdminStates.at_edu); await cb.answer()

@dp.message(F.text == "🗑️ Удалить расписание")
async def sch_del(m: types.Message):
    if m.from_user.id in get_admins():
        update_content("schedule", "📚 Расписание пока не загружено..."); await m.answer("❌ Расписание удалено!")

@dp.message(F.text == "📥 Загрузить задания")
async def tsk_up(m: types.Message, state: FSMContext):
    if m.from_user.id in get_admins():
        await m.answer("✏️ Отправьте новые задания:"); await state.set_state(AdminStates.waiting_for_tasks)

@dp.message(AdminStates.waiting_for_tasks)
async def tsk_proc(m: types.Message, state: FSMContext):
    await state.update_data(txt=m.html_text)
    await m.answer(f"✅ Информация получена:\n\n{m.text}", reply_markup=get_confirm_kb())
    await state.set_state(AdminStates.waiting_for_confirm_tasks)

@dp.callback_query(AdminStates.waiting_for_confirm_tasks)
async def tsk_conf(cb: types.CallbackQuery, state: FSMContext):
    data = await state.get_data(); update_content("tasks", data['txt'])
    if cb.data == "confirm_notify":
        await cb.message.edit_text("✅ Сохранено. Оповещаю..."); await auto_broadcast_triple(bot, "🔔 Обновлены задания!")
    else: await cb.message.edit_text("💾 Сохранено без уведомления.")
    await state.set_state(AdminStates.at_edu); await cb.answer()

@dp.message(F.text == "🗑️ Удалить задания")
async def tsk_del(m: types.Message):
    if m.from_user.id in get_admins():
        update_content("tasks", "📎 Задания пока не загружены..."); await m.answer("❌ Задания удалены!")

# --- ПРОЧЕЕ ---
@dp.message(F.text == "📈 Статистика")
async def stats(m: types.Message):
    if m.from_user.id in get_admins():
        conn = sqlite3.connect("bot_data.db"); cur = conn.cursor()
        total = cur.execute("SELECT COUNT(*) FROM users").fetchone()
        muted = cur.execute("SELECT COUNT(*) FROM users WHERE is_muted = 1").fetchone()
        conn.close()
        await m.answer(f"📈 Статистика:\n\n👥 Всего пользователей: {total[0]}\n🔕 Без уведомлений: {muted[0]}\n✅ Активных пользователей: {total[0]-muted[0]}")

@dp.message(F.text == "⚔️ Список администрации")
async def adm_list(m: types.Message):
    if m.from_user.id in get_admins():
        conn = sqlite3.connect("bot_data.db"); cur = conn.cursor()
        rows = cur.execute("SELECT user_id, username FROM admins").fetchall(); conn.close()
        text = "⚔️ Список адмиистрации:\n\n" + "\n".join([f"• `{r[0]}` — {r[1]}" for r in rows])
        await m.answer(text, parse_mode="Markdown")

@dp.message(F.text == "➕ Добавить администратора")
async def add_adm(m: types.Message, state: FSMContext):
    if m.from_user.id in get_admins():
        await m.answer("✏️ Введите ID пользователя для внесения в списки администрации:"); await state.set_state(AdminStates.waiting_for_new_admin)

@dp.message(AdminStates.waiting_for_new_admin)
async def add_adm_proc(m: types.Message, state: FSMContext):
    if m.text.isdigit():
        conn = sqlite3.connect("bot_data.db"); cur = conn.cursor()
        cur.execute("INSERT OR IGNORE INTO admins (user_id, username) VALUES (?, 'Не зарегистрирован')", (int(m.text),))
        conn.commit(); conn.close(); await m.answer("✅ Пользователь добавлен"); await state.set_state(AdminStates.at_other)

@dp.message(F.text == "➖ Удалить администратора")
async def del_adm(m: types.Message, state: FSMContext):
    if m.from_user.id in get_admins():
        await m.answer("✏️ Введите ID пользователя для вынесения из списка администрации:"); await state.set_state(AdminStates.waiting_for_del_admin)

@dp.message(AdminStates.waiting_for_del_admin)
async def del_adm_proc(m: types.Message, state: FSMContext):
    if m.text.isdigit() and int(m.text) != OWNER_ID:
        conn = sqlite3.connect("bot_data.db"); cur = conn.cursor()
        cur.execute("DELETE FROM admins WHERE user_id = ?", (int(m.text),))
        conn.commit(); conn.close(); await m.answer("❌ Пользователь удален!"); await state.set_state(AdminStates.at_other)

# --- НАСТРОЙКИ ---
@dp.message(F.text == "⚙️ Настройки")
async def sett(m: types.Message):
    keyboard = ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text="🔕 Отключить уведомления")], [KeyboardButton(text="🔔 Включить уведомления")], [KeyboardButton(text="↩️ Вернуться")]], resize_keyboard=True)
    await m.answer("👋 Вы находитесь в основном меню настроек:", reply_markup=keyboard)

@dp.message(F.text == "🔕 Отключить уведомления")
async def mut(m: types.Message):
    conn = sqlite3.connect("bot_data.db"); cur = conn.cursor()
    cur.execute("UPDATE users SET is_muted = 1 WHERE user_id = ?", (m.from_user.id,)); conn.commit(); conn.close()
    await m.answer("🔕 Уведомления отключены!")

@dp.message(F.text == "🔔 Включить уведомления")
async def unmut(m: types.Message):
    conn = sqlite3.connect("bot_data.db"); cur = conn.cursor()
    cur.execute("UPDATE users SET is_muted = 0 WHERE user_id = ?", (m.from_user.id,)); conn.commit(); conn.close()
    await m.answer("🔔 Уведомления включены!")

async def main():
    db_init(); logging.basicConfig(level=logging.INFO); await dp.start_polling(bot)

if __name__ == "__main__":
    try: asyncio.run(main())
    except: pass

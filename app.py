import telebot
import requests
import json
import io
import os
import time
import re
import logging
from datetime import datetime
from urllib.parse import quote
from flask import Flask
from threading import Thread

# ==========================================
# ০. লগিং ও সার্ভার সেটআপ (24/7 সচল রাখার জন্য)
# ==========================================
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
app = Flask(__name__)

@app.route('/')
def home(): return "BDRIS Multi-Admin Bot is Live 24/7!"

def run_server(): 
    # Replit বা Render এ সাধারণত 8080 বা 10000 পোর্ট লাগে
    port = int(os.environ.get('PORT', 8080))
    app.run(host='0.0.0.0', port=port)

def keep_alive(): Thread(target=run_server, daemon=True).start()

# ==========================================
# ১. কনফিগারেশন ও সিকিউরিটি (Dynamic User System)
# ==========================================
API_TOKEN = os.environ.get('API_TOKEN', '7519763838:AAFJXoQooL3Uk2G2nvtDzc3qO77Mw21c8NQ')
bot = telebot.TeleBot(API_TOKEN)

MASTER_ADMIN = int(os.environ.get('MASTER_ADMIN', 123456789)) # ⚠️ আপনার আইডি দিন
ALLOWED_USERS_FILE = 'allowed_users.json'

def load_allowed_users():
    if os.path.exists(ALLOWED_USERS_FILE):
        try:
            with open(ALLOWED_USERS_FILE, 'r') as f: return json.load(f)
        except: pass
    return [MASTER_ADMIN]

def save_allowed_users(users):
    with open(ALLOWED_USERS_FILE, 'w') as f: json.dump(list(set(users)), f)

ALLOWED_USERS = load_allowed_users()
def is_authorized(chat_id): return chat_id in ALLOWED_USERS

# ==========================================
# ২. মাল্টি-ইউজার সেশন ও কিপ-অ্যালাইভ ইঞ্জিন
# ==========================================
user_sessions = {}

def session_heartbeat(chat_id):
    """প্রতি ৫ মিনিট পর পর ড্যাশবোর্ডে হিট করে সেশন সচল রাখবে"""
    logging.info(f"Heartbeat thread started for User: {chat_id}")
    while True:
        u_sess = user_sessions.get(chat_id)
        # যদি ইউজার সেশন ইনঅ্যাক্টিভ হয় তবে লুপ বন্ধ হবে
        if not u_sess or not u_sess.get("is_alive"):
            logging.info(f"Heartbeat stopped for {chat_id}")
            break
            
        try:
            # ড্যাশবোর্ডে রিকোয়েস্ট পাঠিয়ে সেশন সচল রাখা
            headers = {'User-Agent': u_sess["ua"], 'Referer': 'https://bdris.gov.bd/admin/'}
            res = u_sess["req_session"].get("https://bdris.gov.bd/admin/dashboard", headers=headers, timeout=30)
            
            if res.status_code == 200:
                logging.info(f"Keep-alive success for {chat_id}")
            else:
                logging.warning(f"Keep-alive failed for {chat_id}. Status: {res.status_code}")
        except Exception as e:
            logging.error(f"Keep-alive error for {chat_id}: {e}")
        
        time.sleep(300) # ঠিক ৫ মিনিট পর পর

def get_session(chat_id):
    if chat_id not in user_sessions:
        user_sessions[chat_id] = {
            "req_session": requests.Session(),
            "csrf": "",
            "ua": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/147.0.0.0 Safari/537.36",
            "is_alive": False,
            "id_cache": {},
            "current_page": "https://bdris.gov.bd/admin/",
            "sharok_no": 1,
            "app_start": 0,
            "app_length": 5
        }
    return user_sessions[chat_id]

# ==========================================
# ৩. কোর ইঞ্জিন (API & Navigation)
# ==========================================
def navigate_to(chat_id, url):
    u_sess = get_session(chat_id)
    headers = {'User-Agent': u_sess["ua"], 'Referer': u_sess["current_page"]}
    try:
        res = u_sess["req_session"].get(url, headers=headers, timeout=40)
        csrf_match = re.search(r'name="_csrf" content="([^"]+)"', res.text)
        if csrf_match: u_sess["csrf"] = csrf_match.group(1)
        u_sess["current_page"] = url
        return True, res.text
    except Exception as e:
        bot.send_message(chat_id, f"⚠️ Connection Error: {e}")
        return False, None

def call_api(chat_id, url, method="GET", data=None):
    u_sess = get_session(chat_id)
    headers = {
        'x-csrf-token': u_sess["csrf"], 'x-requested-with': 'XMLHttpRequest',
        'user-agent': u_sess["ua"], 'referer': u_sess["current_page"], 'origin': 'https://bdris.gov.bd'
    }
    try:
        if method == "POST":
            res = u_sess["req_session"].post(url, headers=headers, data=data, timeout=40)
        else:
            res = u_sess["req_session"].get(url, headers=headers, timeout=40)
        return res
    except Exception as e:
        bot.send_message(chat_id, f"⚠️ API Error: {e}")
        return None

# ==========================================
# ৪. ডাটা ও পিডিএফ লজিক (Max Timeout=180s)
# ==========================================
def download_server_pdf(chat_id, enc_id, filename_base):
    u_sess = get_session(chat_id)
    if not u_sess["csrf"]: navigate_to(chat_id, "https://bdris.gov.bd/admin/")
        
    check_url = f"https://bdris.gov.bd/admin/new-certificate/check?data={enc_id}"
    check_headers = {
        'User-Agent': u_sess["ua"], 'Referer': 'https://bdris.gov.bd/admin/',
        'x-csrf-token': u_sess["csrf"], 'x-requested-with': 'XMLHttpRequest', 'client': 'bris'
    }
    
    try:
        bot.send_message(chat_id, "⏳ সার্ভারে প্রি-চেক হচ্ছে...")
        u_sess["req_session"].get(check_url, headers=check_headers, timeout=60)
        
        print_url = f"https://bdris.gov.bd/admin/new-certificate/print?data={enc_id}"
        bot.send_message(chat_id, "📥 পিডিএফ জেনারেট হচ্ছে (৩ মিনিট পর্যন্ত সময় লাগতে পারে)...")
        
        res = u_sess["req_session"].get(print_url, headers={'User-Agent': u_sess["ua"], 'Referer': 'https://bdris.gov.bd/admin/'}, timeout=180)
        
        if 'application/pdf' in res.headers.get('Content-Type', ''):
            pdf_file = io.BytesIO(res.content)
            bot.send_document(chat_id, pdf_file, visible_file_name=f"{filename_base}.pdf")
            bot.send_message(chat_id, "✅ পিডিএফ পাঠানো হয়েছে!")
        else:
            bot.send_message(chat_id, "⚠️ সার্ভার পিডিএফ ফাইল পাঠায়নি (HTML দিয়েছে)। সেশন চেক করুন।")
    except Exception as e:
        bot.send_message(chat_id, f"❌ ডাউনলোড এরর: {e}")

# ==========================================
# ৫. কমান্ড হ্যান্ডলার (Login & Admin)
# ==========================================
@bot.message_handler(commands=['login'])
def login_handler(m):
    chat_id = m.chat.id
    if not is_authorized(chat_id): return
    try:
        args = m.text.split()
        if len(args) < 3:
            bot.send_message(chat_id, "⚠️ নিয়ম: `/login SESSION_ID TS_ID`", parse_mode='Markdown')
            return
        
        u_sess = get_session(chat_id)
        u_sess["req_session"].cookies.set("SESSION", args[1].strip(), domain='bdris.gov.bd')
        u_sess["req_session"].cookies.set("TS0108b707", args[2].strip(), domain='bdris.gov.bd')
        
        if not u_sess["is_alive"]:
            u_sess["is_alive"] = True
            Thread(target=session_heartbeat, args=(chat_id,), daemon=True).start()
        
        bot.send_message(chat_id, "✅ সেশন সেট হয়েছে এবং ৫ মিনিটের হার্টবিট চালু হয়েছে!")
    except Exception as e: bot.send_message(chat_id, f"❌ ভুল: {e}")

@bot.message_handler(commands=['add'])
def add_user(m):
    if m.chat.id != MASTER_ADMIN: return
    try:
        uid = int(m.text.split()[1].strip())
        ALLOWED_USERS.append(uid)
        save_allowed_users(ALLOWED_USERS)
        bot.send_message(m.chat.id, f"✅ ইউজার `{uid}` যুক্ত হয়েছে।")
    except: bot.send_message(m.chat.id, "❌ সঠিক আইডি দিন।")

# ==========================================
# ৬. মেইন রাউটার ও মেনু
# ==========================================
@bot.message_handler(func=lambda m: True)
def router(m):
    chat_id = m.chat.id
    if not is_authorized(chat_id):
        bot.send_message(chat_id, f"🚫 Access Denied! ID: `{chat_id}`")
        return

    u_sess = get_session(chat_id)
    t = m.text

    if "/start" in t or "Menu" in t:
        bot.send_message(chat_id, "🚀 BDRIS Multi-Admin Bot\n\nসেশন দিতে: `/login SESSION TS`", reply_markup=main_menu())
    
    elif t == "🚀 Fetch CSRF (Connect)":
        if not u_sess["is_alive"]:
            bot.send_message(chat_id, "❌ আগে `/login` করুন।")
            return
        success, _ = navigate_to(chat_id, "https://bdris.gov.bd/admin/")
        if success: bot.send_message(chat_id, f"✅ কানেক্টেড! CSRF: `{u_sess['csrf']}`", parse_mode='Markdown')

    elif t == "🖨️ Server PDF Print":
        if not u_sess["is_alive"]:
            bot.send_message(chat_id, "❌ আগে `/login` করুন।")
            return
        msg = bot.send_message(chat_id, "🔢 UBRN দিন:")
        bot.register_next_step_handler(msg, lambda m: download_server_by_ubrn(m))

def download_server_by_ubrn(m):
    chat_id = m.chat.id
    ubrn = m.text.strip()
    res = call_api(chat_id, f"https://bdris.gov.bd/api/br/info/ubrn/{ubrn}")
    if res and res.status_code == 200:
        enc_id = res.json().get('encryptedId')
        if enc_id: download_server_pdf(chat_id, enc_id, f"Birth_{ubrn}")
        else: bot.send_message(chat_id, "❌ Encrypted ID পাওয়া যায়নি।")
    else: bot.send_message(chat_id, "❌ UBRN পাওয়া যায়নি।")

def main_menu():
    markup = telebot.types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.row("📋 Applications", "📝 Correction", "🔄 Reprint")
    markup.row("🖨️ Server PDF Print", "🚀 Fetch CSRF (Connect)")
    return markup

if __name__ == "__main__":
    keep_alive()
    print("🚀 Bot is Starting...")
    while True:
        try: bot.infinity_polling(timeout=30)
        except: time.sleep(5)

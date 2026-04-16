import logging
import os
import json
import requests
import gspread
from flask import Flask, request
from google.oauth2.service_account import Credentials
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

# --- KONFIGURASI ---
TOKEN = os.getenv("BOT_TOKEN")
# URL Render (otomatis terisi oleh Render)
RENDER_URL = os.getenv("RENDER_EXTERNAL_URL") 
# Isi JSON Kredensial dari Google Cloud (Env Var)
GDRIVE_CREDENTIALS_JSON = os.getenv("GDRIVE_CREDENTIALS")
# Nama file Google Sheets kamu
SHEET_NAME = "DataVAMahasiswa" 

app = Flask(__name__)

# Setup Logging
logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

# --- FUNGSI GOOGLE SHEETS ---
def get_data_from_sheets():
    """Mengambil data terbaru dari Google Sheets"""
    try:
        if not GDRIVE_CREDENTIALS_JSON:
            logger.error("❌ Environment Variable GDRIVE_CREDENTIALS tidak ditemukan!")
            return []

        scopes = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]
        service_account_info = json.loads(GDRIVE_CREDENTIALS_JSON)
        creds = Credentials.from_service_account_info(service_account_info, scopes=scopes)
        client = gspread.authorize(creds)
        
        sheet = client.open(SHEET_NAME).sheet1
        data = sheet.get_all_records()
        logger.info(f"✅ Berhasil menarik {len(data)} baris data dari Google Sheets.")
        return data
    except Exception as e:
        logger.error(f"❌ Gagal akses Google Sheets: {e}")
        return []

# --- LOGIKA BOT ---
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    pesan = (
        "👋 **Bot Cek Data & Rekening Aktif!**\n\n"
        "1️⃣ Kirim **Angka** untuk Cek Rekening.\n"
        "2️⃣ Kirim **Nama** untuk Cari Data Mahasiswa (Real-time dari Sheets)."
    )
    await update.message.reply_text(pesan, parse_mode="Markdown")

async def cari_mahasiswa(update: Update, nama_dicari: str):
    """Mencari data mahasiswa langsung dari Google Sheets"""
    data_terbaru = get_data_from_sheets()
    
    if not data_terbaru:
        await update.message.reply_text("⚠️ Gagal mengambil data dari Google Sheets atau data kosong.")
        return

    hasil = [m for m in data_terbaru if nama_dicari.lower() in str(m.get('Nama Mahasiswa', '')).lower()]
    
    if not hasil:
        await update.message.reply_text(f"❌ Mahasiswa bernama **'{nama_dicari}'** tidak ditemukan.")
        return

    pesan = f"🔍 **Ditemukan {len(hasil)} Data:**\n\n"
    for mhs in hasil[:5]: # Batasi 5 hasil
        pesan += (
            f"🎓 **Nama:** `{mhs.get('Nama Mahasiswa')}`\n"
            f"🆔 **NIM:** `{mhs.get('NIM')}`\n"
            f"📚 **Jurusan:** `{mhs.get('Jurusan')}`\n"
            f"💳 **VA:** `{mhs.get('VA')}`\n"
            "----------------------------\n"
        )
    await update.message.reply_text(pesan, parse_mode="Markdown")

async def cek_rekening(update: Update, context: ContextTypes.DEFAULT_TYPE, text_input: str):
    """Logika cek rekening via API gimita.id"""
    parts = text_input.split()
    acc_num = parts[0]
    bank = parts[1].lower() if len(parts) > 1 else "bank_cimb"
    
    msg = await update.message.reply_text(f"🔍 Mengecek `{acc_num}`...")
    
    try:
        url = "https://api.gimita.id/api/stalker/rekening"
        res = requests.get(url, params={"account_number": acc_num, "bank_code": bank}, timeout=15).json()
        
        if res.get('success'):
            d = res.get('data', {})
            teks = f"✅ **Ditemukan!**\n👤 {d.get('customer_name')}\n🏦 {d.get('bank_name')}\n🔢 `{d.get('account_number')}`"
        else:
            teks = f"❌ {res.get('message', 'Tidak ditemukan.')}"
    except:
        teks = "⚠️ Server API sedang gangguan."

    await context.bot.edit_message_text(chat_id=update.effective_chat.id, message_id=msg.message_id, text=teks, parse_mode="Markdown")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    if not text: return

    if text[0].isdigit():
        await cek_rekening(update, context, text)
    else:
        await cari_mahasiswa(update, text)

# --- SETUP WEBHOOK & FLASK ---
ptb_app = Application.builder().token(TOKEN).build()
ptb_app.add_handler(CommandHandler("start", start))
ptb_app.add_handler(MessageHandler(filters.TEXT & (~filters.COMMAND), handle_message))

@app.route(f'/{TOKEN}', methods=['POST'])
async def webhook():
    update = Update.de_json(request.get_json(force=True), ptb_app.bot)
    await ptb_app.initialize()
    await ptb_app.process_update(update)
    return "OK", 200

@app.route('/health')
def health(): return "OK", 200

if __name__ == '__main__':
    port = int(os.environ.get("PORT", 8080))
    # Jalankan Flask server
    app.run(host='0.0.0.0', port=port)

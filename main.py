import os
import logging
import sys
from telegram import Update
from telegram.ext import Updater, CommandHandler, MessageHandler, Filters, CallbackContext
import yt_dlp
import tempfile
import shutil
from http.server import HTTPServer, BaseHTTPRequestHandler
import threading

# Configure logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO,
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)

# Bot token validation
BOT_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN')
if not BOT_TOKEN:
    logger.error("TELEGRAM_BOT_TOKEN environment variable is not set!")
    sys.exit(1)

logger.info(f"Bot token loaded successfully")

class HealthCheckHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/health':
            self.send_response(200)
            self.send_header('Content-type', 'text/plain')
            self.end_headers()
            self.wfile.write(b'OK')
        else:
            self.send_response(404)
            self.end_headers()
    
    def log_message(self, format, *args):
        pass

def start_health_server():
    port = int(os.environ.get('PORT', 8080))
    server = HTTPServer(('0.0.0.0', port), HealthCheckHandler)
    logger.info(f"Health check server starting on port {port}")
    server.serve_forever()

def start(update: Update, context: CallbackContext) -> None:
    try:
        username = update.effective_user.first_name or update.effective_user.username or "មិត្តភក្តិ"
        update.message.reply_text(f'សួស្ដី {username} ផ្ញើតំណភ្ជាប់ YouTube មកខ្ញុំ')
        logger.info(f"Start command from user: {username}")
    except Exception as e:
        logger.error(f"Error in start command: {e}")

def help_command(update: Update, context: CallbackContext) -> None:
    try:
        update.message.reply_text(
            'គ្រាន់តែផ្ញើតំណភ្ជាប់ YouTube មកខ្ញុំ ហើយខ្ញុំនឹងដកយកអូឌីយ៉ូ និងផ្ញើជាឯកសារ MP3 មកវិញ។'
        )
        logger.info("Help command executed")
    except Exception as e:
        logger.error(f"Error in help command: {e}")

def is_youtube_url(url: str) -> bool:
    youtube_domains = ['youtube.com', 'youtu.be', 'www.youtube.com', 'm.youtube.com']
    return any(domain in url.lower() for domain in youtube_domains)

def download_audio(update: Update, context: CallbackContext) -> None:
    try:
        if not update.message or not update.message.text:
            return

        message = update.message.text.strip()
        
        if update.message.reply_to_message and update.message.reply_to_message.text:
            replied_message = update.message.reply_to_message.text.strip()
            if is_youtube_url(replied_message):
                message = replied_message
            elif not is_youtube_url(message):
                update.message.reply_text('សូមផ្ញើតំណភ្ជាប់ YouTube ត្រឹមត្រូវ ឬឆ្លើយតបទៅកាន់សារដែលមានតំណនោះ។')
                return
        elif not is_youtube_url(message):
            update.message.reply_text('សូមផ្ញើតំណភ្ជាប់ YouTube ត្រឹមត្រូវ ឬឆ្លើយតបទៅកាន់សារដែលមានតំណនោះ។')
            return

        processing_msg = update.message.reply_text('🎵 កំពុងដំណើរការសំណើរបស់អ្នក...')

        with tempfile.TemporaryDirectory() as temp_dir:
            ydl_opts = {
                'format': 'bestaudio/best',
                'outtmpl': os.path.join(temp_dir, '%(title)s.%(ext)s'),
                'noplaylist': True,
                'postprocessors': [{
                    'key': 'FFmpegExtractAudio',
                    'preferredcodec': 'mp3',
                    'preferredquality': '192',
                }],
            }

            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(message, download=False)
                title = info.get('title', 'Unknown Title') if info else 'Unknown Title'
                duration = info.get('duration', 0) if info else 0
                
                def clean_filename(text):
                    cleaned = ""
                    for c in text:
                        if c.isalnum() or c in (' ', '-', '_') or ord(c) > 127:
                            cleaned += c
                        else:
                            cleaned += " "
                    return " ".join(cleaned.split())

                safe_title = clean_filename(title)[:80].strip()
                
                ydl.download([message])
                
                downloaded_files = list(os.listdir(temp_dir))
                if not downloaded_files:
                    processing_msg.edit_text('❌ កំហុស៖ គ្មានឯកសារបានទាញយកទេ។')
                    return

                audio_file = os.path.join(temp_dir, downloaded_files[0])
                file_size = os.path.getsize(audio_file)
                
                if file_size > 50 * 1024 * 1024:
                    processing_msg.edit_text('❌ កំហុស៖ ឯកសារធំពេក (លើសពី 50MB)។')
                    return

                processing_msg.edit_text('📤 កំពុងផ្ទុកឯកសារអូឌីយ៉ូ...')

                with open(audio_file, 'rb') as audio:
                    update.message.reply_audio(
                        audio=audio,
                        title=safe_title,
                        duration=duration,
                        filename=f"{safe_title}.mp3"
                    )

                processing_msg.delete()

    except Exception as e:
        logger.error(f"Error processing YouTube link: {e}")
        try:
            processing_msg.edit_text(f'❌ កំហុស៖ {str(e)}')
        except:
            update.message.reply_text(f'❌ កំហុស៖ {str(e)}')

def error_handler(update: object, context: CallbackContext) -> None:
    logger.error(f"Exception while handling an update: {context.error}")

def main():
    try:
        logger.info("Starting Telegram YouTube Bot...")
        
        # Start health check server
        health_thread = threading.Thread(target=start_health_server, daemon=True)
        health_thread.start()
        
        # Create bot
        updater = Updater(BOT_TOKEN, use_context=True)
        dp = updater.dispatcher
        
        # Add handlers
        dp.add_error_handler(error_handler)
        dp.add_handler(CommandHandler("start", start))
        dp.add_handler(CommandHandler("help", help_command))
        dp.add_handler(MessageHandler(Filters.text & ~Filters.command, download_audio))
        
        logger.info("Bot starting...")
        updater.start_polling(drop_pending_updates=True)
        updater.idle()
        
    except Exception as e:
        logger.error(f"Critical error: {e}")
        sys.exit(1)

if __name__ == '__main__':
    main()
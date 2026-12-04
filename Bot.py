
import os
import threading
import requests
import telebot
from flask import Flask, request, abort

BOT_TOKEN = os.getenv("BOT_TOKEN")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET")
HOSTNAME = os.getenv("RENDER_EXTERNAL_HOSTNAME")

if not all([BOT_TOKEN, GROQ_API_KEY, WEBHOOK_SECRET]):
    raise RuntimeError("Server kalitlari sozlanmagan!")

if not HOSTNAME:
    raise RuntimeError("Render hostname topilmadi!")

bot = telebot.TeleBot(BOT_TOKEN)
app = Flask(__name__)

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL = "openai/gpt-oss-20b"

histories = {}
locks = {}
main_lock = threading.Lock()


def get_lock(user_id):
    with main_lock:
        if user_id not in locks:
            locks[user_id] = threading.Lock()
        return locks[user_id]


def ask_ai(user_id, question):
    with get_lock(user_id):
        history = histories.setdefault(user_id, [])

        messages = [
            {
                "role": "system",
                "content": "Sen aqlli AI yordamchisan. "
                "O'zbek tilida aniq va tushunarli javob ber."
            }
        ] + history + [
            {"role": "user", "content": question}
        ]

        response = requests.post(
            GROQ_URL,
            headers={
                "Authorization": f"Bearer {GROQ_API_KEY}",
                "Content-Type": "application/json"
            },
            json={
                "model": MODEL,
                "messages": messages,
                "max_completion_tokens": 1500
            },
            timeout=60
        )

        response.raise_for_status()
        answer = response.json()["choices"][0]["message"]["content"]

        histories[user_id] = (
            history + [
                {"role": "user", "content": question},
                {"role": "assistant", "content": answer}
            ]
        )[-20:]

        return answer


@bot.message_handler(commands=["start"])
def start(message):
    bot.reply_to(
        message,
        "Assalomu alaykum! 🤖\n"
        "Men Groq AI yordamchisiman.\n"
        "Savolingizni yozing!"
    )


@bot.message_handler(commands=["clear"])
def clear(message):
    histories.pop(message.from_user.id, None)
    bot.reply_to(message, "Suhbat tarixi tozalandi! ✅")


@bot.message_handler(content_types=["text"])
def chat(message):
    user_id = message.from_user.id
    question = message.text.strip()

    if not question:
        return

    try:
        status = bot.reply_to(message, "🤔 Javob tayyorlayapman...")
        answer = ask_ai(user_id, question)

        try:
            bot.delete_message(message.chat.id, status.message_id)
        except Exception:
            pass

        for i in range(0, len(answer), 4000):
            bot.send_message(message.chat.id, answer[i:i+4000])

    except Exception as error:
        print("AI XATOSI:", error)
        bot.reply_to(
            message,
            "Kechirasiz, AI bilan bog'lanishda xatolik yuz berdi."
        )


@app.route("/", methods=["GET"])
def home():
    return "GROQ AI BOT ISHLAYAPTI!", 200


@app.route("/telegram", methods=["POST"])
def telegram_webhook():
    if request.headers.get(
        "X-Telegram-Bot-Api-Secret-Token"
    ) != WEBHOOK_SECRET:
        abort(403)

    data = request.get_json(silent=True)

    if not data:
        abort(400)

    update = telebot.types.Update.de_json(data)

    threading.Thread(
        target=bot.process_new_updates,
        args=([update],),
        daemon=True
    ).start()

    return "OK", 200


webhook_url = f"https://{HOSTNAME}/telegram"

result = bot.set_webhook(
    url=webhook_url,
    secret_token=WEBHOOK_SECRET
)

print("WEBHOOK:", result)
print("GROQ AI BOT ISHGA TUSHDI!")

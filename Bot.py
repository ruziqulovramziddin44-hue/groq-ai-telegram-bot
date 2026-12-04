
import os
import time
import requests
import telebot
from threading import Lock

# API kalitlari server sozlamalaridan olinadi
BOT_TOKEN = os.getenv("BOT_TOKEN")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

if not BOT_TOKEN or not GROQ_API_KEY:
    raise RuntimeError("BOT_TOKEN yoki GROQ_API_KEY sozlanmagan!")

bot = telebot.TeleBot(BOT_TOKEN)

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL = "openai/gpt-oss-20b"

histories = {}
locks = {}
main_lock = Lock()

def get_lock(user_id):
    with main_lock:
        if user_id not in locks:
            locks[user_id] = Lock()
        return locks[user_id]

def ask_ai(user_id, question):
    with get_lock(user_id):
        history = histories.setdefault(user_id, [])

        messages = [
            {
                "role": "system",
                "content": "Sen foydali, aqlli AI yordamchisan. "
                           "Foydalanuvchiga o'zbek tilida aniq va tushunarli javob ber."
            }
        ] + history + [
            {"role": "user", "content": question}
        ]

        headers = {
            "Authorization": f"Bearer {GROQ_API_KEY}",
            "Content-Type": "application/json"
        }

        payload = {
            "model": MODEL,
            "messages": messages,
            "temperature": 0.7,
            "max_completion_tokens": 1500
        }

        response = requests.post(
            GROQ_URL,
            headers=headers,
            json=payload,
            timeout=90
        )

        if response.status_code != 200:
            raise Exception(response.text[:1000])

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
        "Men Groq AI yordamchisiman.\n\n"
        "Savolingizni yozing, men javob beraman.\n"
        "/clear - Suhbat tarixini tozalash"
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

    status = bot.reply_to(message, "🤔 Javob tayyorlayapman...")

    try:
        answer = ask_ai(user_id, question)

        bot.delete_message(message.chat.id, status.message_id)

        for i in range(0, len(answer), 4000):
            bot.send_message(message.chat.id, answer[i:i+4000])

    except requests.exceptions.Timeout:
        bot.reply_to(message, "⏳ AI javobi kechikyapti. Qayta urinib ko'ring.")

    except Exception as error:
        print("AI XATOSI:", error)
        bot.reply_to(
            message,
            "AI bilan bog'lanishda xatolik yuz berdi. Keyinroq urinib ko'ring."
        )

print("GROQ AI BOT ISHGA TUSHDI!")

while True:
    try:
        bot.infinity_polling(
            skip_pending=True,
            timeout=30,
            long_polling_timeout=30
        )
    except Exception as error:
        print("Telegram xatosi:", error)
        time.sleep(5)


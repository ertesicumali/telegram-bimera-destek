import os
import requests
from flask import Flask, request, jsonify

app = Flask(__name__)

TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
EVREN_API_KEY = os.getenv("EVREN_API_KEY") or os.getenv("DEEPSEEK_API_KEY")
BASE_URL = (os.getenv("EVREN_BASE_URL") or "https://api.deepseek.com").rstrip("/")
MODEL_NAME = os.getenv("EVREN_MODEL", "deepseek-flash")

SYSTEM_PROMPT = (
    "Sen Bimera sağlık yazılımları için kısa, net ve Türkçe yanıt veren "
    "bir destek asistanısın. Emin olmadığın sürüm veya kurum ayarlarında "
    "uydurma; destek birimine yönlendir."
)


def send_telegram(chat_id: int, text: str) -> None:
    if not TELEGRAM_TOKEN:
        return
    requests.post(
        f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
        json={"chat_id": chat_id, "text": text[:4000]},
        timeout=15,
    )


def ask_evren_api(user_text: str) -> str:
    if not EVREN_API_KEY:
        return "EVREN_API_KEY tanımlı değil."

    endpoint = (
        f"{BASE_URL}/chat/completions"
        if BASE_URL.endswith("/v1")
        else f"{BASE_URL}/v1/chat/completions"
    )
    headers = {
        "Authorization": f"Bearer {EVREN_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": MODEL_NAME,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_text},
        ],
    }
    r = requests.post(endpoint, headers=headers, json=payload, timeout=45)
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"].strip()


@app.get("/")
def health():
    return "OK", 200


@app.post("/webhook")
def webhook():
    update = request.get_json(silent=True) or {}
    msg = update.get("message") or update.get("edited_message")
    if not msg:
        return jsonify({"ok": True}), 200

    chat_id = msg["chat"]["id"]
    text = (msg.get("text") or "").strip()

    if text == "/start":
        send_telegram(chat_id, f"Bimera Destek aktif. Model: {MODEL_NAME}")
    elif text == "/durum":
        send_telegram(chat_id, f"OK | {BASE_URL} | {MODEL_NAME}")
    else:
        try:
            reply = ask_evren_api(text)
        except requests.HTTPError as e:
            reply = f"API hatası ({e.response.status_code}): {e.response.text[:300]}"
        except Exception as e:
            reply = f"Bağlantı hatası: {e}"
        send_telegram(chat_id, reply)

    return jsonify({"ok": True}), 200

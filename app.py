import os
import re
import requests
from flask import Flask, request, jsonify

app = Flask(__name__)


def normalize_base_url(raw_url: str | None) -> str:
    cleaned = (raw_url or "").strip()
    match = re.search(r"https?://[^\s\]\)\"']+", cleaned)
    url = match.group(0) if match else "https://evren-llmapi.ssyz.org.tr"
    return url.rstrip("/")


TELEGRAM_TOKEN = (os.getenv("TELEGRAM_BOT_TOKEN") or "").strip()
EVREN_API_KEY = (
    os.getenv("EVREN_API_KEY") or os.getenv("DEEPSEEK_API_KEY") or ""
).strip()
BASE_URL = normalize_base_url(os.getenv("EVREN_BASE_URL"))
MODEL_NAME = (os.getenv("EVREN_MODEL") or "deepseek-v4.1-flash").strip()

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
        "X-API-Key": EVREN_API_KEY,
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
    data = r.json()
    content = data["choices"][0]["message"].get("content") or ""
    return content.strip() or "Model boş yanıt döndürdü."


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
    command = text.split()[0].split("@")[0].lower() if text.startswith("/") else ""

    if command == "/start":
        send_telegram(chat_id, f"Bimera Destek aktif. Model: {MODEL_NAME}")
    elif command == "/durum":
        send_telegram(chat_id, f"OK | {BASE_URL} | {MODEL_NAME}")
    else:
        try:
            reply = ask_evren_api(text)
        except requests.HTTPError as e:
            status = e.response.status_code if e.response is not None else "?"
            body = e.response.text[:300] if e.response is not None else str(e)
            reply = f"API hatası ({status}): {body}"
        except Exception as e:
            reply = f"Bağlantı hatası: {e}"
        send_telegram(chat_id, reply)

    return jsonify({"ok": True}), 200

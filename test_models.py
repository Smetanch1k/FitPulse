"""Проверка доступа к Gemini API.

Ключ берётся из переменной окружения GEMINI_API_KEY (см. .env.example).
Запуск: python test_models.py
"""

import os

from dotenv import load_dotenv
from google import genai

load_dotenv()

api_key = os.environ.get("GEMINI_API_KEY")
if not api_key:
    raise SystemExit(
        "Не найден GEMINI_API_KEY. Создайте .env по образцу .env.example и укажите ключ."
    )

client = genai.Client(api_key=api_key)

try:
    print("Модели с поддержкой generateContent:")
    for model in client.models.list():
        actions = getattr(model, "supported_actions", None) or []
        if "generateContent" in actions:
            print(model.name)
except Exception as exc:  # noqa: BLE001 - диагностическая утилита
    print(f"Ошибка: {exc}")

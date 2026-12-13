# ============================================
# 1. Файл: config.py - Конфигурация
# ============================================

import os
from datetime import timedelta
from dotenv import load_dotenv

# Загружаем переменные из .env файла
load_dotenv()


class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'hard-to-guess-key'
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or 'sqlite:///fitness.db'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "connect_args": {
            "timeout": 30,
            "check_same_thread": False
        }
    }

    # Email конфигурациясы (еске салғыштар үшін)
    MAIL_SERVER = 'smtp.gmail.com'
    MAIL_PORT = 587
    MAIL_USE_TLS = True
    MAIL_USERNAME = os.environ.get('MAIL_USERNAME')  # Ваш email
    MAIL_PASSWORD = os.environ.get('MAIL_PASSWORD')  # Пароль приложения

    # API кілттері - БЕЗОПАСНО
    GEMINI_API_KEY = os.environ.get('GEMINI_API_KEY')

    # Еске салғыш жиілігі
    REMINDER_INTERVAL = timedelta(hours=24)  # Күніне бір рет
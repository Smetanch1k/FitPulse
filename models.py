# ============================================
# 2. Файл: models.py - Дерекқор модельдері
# ============================================

from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime
import json

db = SQLAlchemy()


class User(UserMixin, db.Model):
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Физикалық деректер
    age = db.Column(db.Integer)
    gender = db.Column(db.String(10))
    height = db.Column(db.Float)  # см
    weight = db.Column(db.Float)  # кг
    fitness_level = db.Column(db.String(20))  # Жаңа бастаушы, Орташа, Тәжірибелі
    goal = db.Column(db.String(50))  # Салмақ жоғалту, Бұлшық ет жинау, т.б.

    # Байланыстар
    plans = db.relationship('FitnessPlan', backref='user', lazy=True)
    reminders = db.relationship('Reminder', backref='user', lazy=True)

    @property
    def bmi(self):
        """BMI есептеу"""
        if self.height and self.weight:
            height_m = self.height / 100
            return self.weight / (height_m * height_m)
        return None

    def get_bmi_category(self):
        """BMI категориясын анықтау"""
        bmi = self.bmi
        if not bmi:
            return "Белгісіз"
        if bmi < 18.5:
            return "Аз салмақ"
        elif bmi < 25:
            return "Қалыпты салмақ"
        elif bmi < 30:
            return "Артық салмақ"
        else:
            return "Семіздік"


class FitnessPlan(db.Model):
    __tablename__ = 'fitness_plans'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    title = db.Column(db.String(200))
    plan_data = db.Column(db.Text)  # JSON форматта сақталады
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    start_date = db.Column(db.DateTime)
    end_date = db.Column(db.DateTime)
    is_active = db.Column(db.Boolean, default=True)
    motivation = db.Column(db.Text)  # Мотивациялық хабарлама

    # Жоспар түрі
    plan_type = db.Column(db.String(50))  # weekly, monthly, custom

    def get_plan(self):
        """JSON жоспарды оқу"""
        return json.loads(self.plan_data) if self.plan_data else {}

    def set_plan(self, data):
        """Жоспарды JSON-ға сақтау"""
        self.plan_data = json.dumps(data, ensure_ascii=False)


class DailyTask(db.Model):
    __tablename__ = 'daily_tasks'

    id = db.Column(db.Integer, primary_key=True)
    plan_id = db.Column(db.Integer, db.ForeignKey('fitness_plans.id'), nullable=False)
    day_number = db.Column(db.Integer)  # Жоспардың қай күні
    task_type = db.Column(db.String(50))  # workout, meal, rest
    title = db.Column(db.String(200))
    description = db.Column(db.Text)
    duration = db.Column(db.Integer)  # минут
    calories = db.Column(db.Integer)  # жуық шамамен
    sets = db.Column(db.String(20))  # мысалы: "3" немесе "4"
    reps = db.Column(db.String(20))  # мысалы: "10-12" немесе "15"
    muscle_group = db.Column(db.String(50))  # chest, back, legs, ...
    is_completed = db.Column(db.Boolean, default=False)
    completed_at = db.Column(db.DateTime)

    # Байланыс
    plan = db.relationship('FitnessPlan', backref='tasks')


class Reminder(db.Model):
    __tablename__ = 'reminders'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    reminder_type = db.Column(db.String(50))  # workout, meal, motivation
    message = db.Column(db.String(500))
    scheduled_time = db.Column(db.DateTime)
    sent_at = db.Column(db.DateTime)
    is_sent = db.Column(db.Boolean, default=False)


class Progress(db.Model):
    __tablename__ = 'progress'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    date = db.Column(db.DateTime, default=datetime.utcnow)
    weight = db.Column(db.Float)
    mood = db.Column(db.Integer)  # 1-5 аралығы
    notes = db.Column(db.Text)
    completed_tasks = db.Column(db.Integer)
    total_tasks = db.Column(db.Integer)


class WaterLog(db.Model):
    __tablename__ = 'water_log'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    date = db.Column(db.Date, default=datetime.utcnow)
    glasses = db.Column(db.Integer, default=0)  # Ішілген стакан саны
    goal = db.Column(db.Integer, default=8)  # Мақсат (стакан)
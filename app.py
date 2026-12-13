from flask import Flask, render_template, request, jsonify, redirect, url_for, flash
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta
import json
import threading
import time
from config import Config
from models import db, User, FitnessPlan, DailyTask, Reminder, Progress, WaterLog
from fitness_ai import FitnessAI

app = Flask(__name__)
app.config.from_object(Config)

# Инициализация
db.init_app(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

fitness_ai = FitnessAI(Config.GEMINI_API_KEY)


# ============================================
# Пайдаланушыны жүктеу
# ============================================

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


# ============================================
# Маршруттар
# ============================================

@app.route('/')
def index():
    return render_template('index.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']

        if User.query.filter_by(username=username).first():
            flash('Бұл логин бос емес')
            return redirect(url_for('register'))

        if User.query.filter_by(email=email).first():
            flash('Бұл email тіркелген')
            return redirect(url_for('register'))

        user = User(
            username=username,
            email=email,
            password_hash=generate_password_hash(password)
        )

        db.session.add(user)
        db.session.commit()

        flash('Тіркелу сәтті өтті! Кіріңіз.')
        return redirect(url_for('login'))

    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        user = User.query.filter_by(username=username).first()

        if user and check_password_hash(user.password_hash, password):
            login_user(user)
            return redirect(url_for('dashboard'))

        flash('Қате логин немесе пароль')

    return render_template('login.html')


@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('index'))


# ============================================
# Профиль толтыру
# ============================================

@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    if request.method == 'POST':
        old_goal = current_user.goal

        current_user.age = int(request.form['age'])
        current_user.gender = request.form['gender']
        current_user.height = float(request.form['height'])
        current_user.weight = float(request.form['weight'])
        current_user.fitness_level = request.form['fitness_level']
        current_user.goal = request.form['goal']

        db.session.commit()

        # Егер мақсат өзгерсе — ескі жоспарды деактивтеу
        if old_goal and old_goal != current_user.goal:
            FitnessPlan.query.filter_by(
                user_id=current_user.id, is_active=True
            ).update({'is_active': False})
            db.session.commit()
            flash('Мақсат өзгерді! Жаңа жоспар құру керек.')
        else:
            flash('Профиль жаңартылды!')

        return redirect(url_for('dashboard'))

    return render_template('profile.html', user=current_user)


# ============================================
# Негізгі бет — Dashboard
# ============================================

@app.route('/dashboard')
@login_required
def dashboard():
    active_plan = FitnessPlan.query.filter_by(
        user_id=current_user.id,
        is_active=True
    ).first()

    today_tasks = []
    current_day = None
    day_motivation = None
    plan_data = None

    if active_plan:
        start_date = active_plan.start_date.date()
        today_date = datetime.now().date()
        days_passed = (today_date - start_date).days

        if days_passed >= 0:
            current_day = days_passed + 1
            max_day = (active_plan.end_date.date() - start_date).days + 1
            if current_day > max_day:
                current_day = max_day

            today_tasks = DailyTask.query.filter_by(
                plan_id=active_plan.id,
                day_number=current_day
            ).all()

            # Plan data-дан мотивацияны алу
            try:
                plan_data = json.loads(active_plan.plan_data) if active_plan.plan_data else {}
                for week in plan_data.get('weekly_schedule', []):
                    for day in week.get('days', []):
                        if day.get('day') == current_day:
                            day_motivation = day.get('day_motivation', '')
                            break
                    if day_motivation:
                        break
            except Exception:
                pass
        else:
            current_day = 0
            today_tasks = []

    # Бүгінгі прогресс
    today_progress = Progress.query.filter_by(
        user_id=current_user.id,
        date=datetime.now().date()
    ).first()

    # Прогресс есептеу
    completed_count = sum(1 for t in today_tasks if t.is_completed)
    total_count = len(today_tasks)

    return render_template(
        'dashboard.html',
        user=current_user,
        active_plan=active_plan,
        today_tasks=today_tasks,
        progress=today_progress,
        current_day=current_day,
        day_motivation=day_motivation,
        completed_count=completed_count,
        total_count=total_count,
        plan_data=plan_data
    )


# ============================================
# Жаңа жоспар құру (Асинхронды - Polling)
# ============================================

plan_status_store = {}

def async_generate_plan(app, user_id, duration):
    with app.app_context():
        try:
            user = User.query.get(user_id)
            
            # Ескі жоспарды деактивтеу
            FitnessPlan.query.filter_by(
                user_id=user.id, is_active=True
            ).update({'is_active': False})

            # AI көмегімен жоспар құру
            plan_data = fitness_ai.generate_plan(user, int(duration))

            # Жоспарды сақтау
            new_plan = FitnessPlan(
                user_id=user.id,
                title=plan_data.get('title', f'{duration} күндік жоспар'),
                plan_data=json.dumps(plan_data, ensure_ascii=False),
                start_date=datetime.now(),
                end_date=datetime.now() + timedelta(days=int(duration)),
                plan_type='monthly',
                motivation=plan_data.get('motivation', '')
            )
            db.session.add(new_plan)
            db.session.flush()

            # Тапсырмаларды сақтау
            for week in plan_data.get('weekly_schedule', []):
                for day_data in week.get('days', []):
                    day_number = day_data['day']
                    tasks = day_data.get('tasks', [])
                    for task in tasks:
                        daily_task = DailyTask(
                            plan_id=new_plan.id,
                            day_number=day_number,
                            task_type=task.get('type', 'workout'),
                            title=task.get('title', 'Жаттығу'),
                            description=task.get('description', ''),
                            duration=task.get('duration', 0),
                            calories=task.get('calories', 0),
                            sets=str(task.get('sets', '3')),
                            reps=str(task.get('reps', '10-12')),
                            muscle_group=task.get('muscle_group', 'full_body')
                        )
                        db.session.add(daily_task)
            db.session.commit()
            plan_status_store[user_id] = {'status': 'completed', 'message': 'Жоспар сәтті құрылды! 🎉'}
        except Exception as e:
            plan_status_store[user_id] = {'status': 'error', 'message': f'AI қателігі: {str(e)}'}


@app.route('/create_plan', methods=['POST'])
@login_required
def create_plan():
    duration = request.form.get('duration', 30)

    # Егер қазірдің өзінде жасалып жатса
    if plan_status_store.get(current_user.id, {}).get('status') == 'processing':
        return jsonify({'status': 'processing', 'message': 'Жоспар қазір құрылуда...'})

    plan_status_store[current_user.id] = {'status': 'processing'}

    # Фондық процесті іске қосу
    thread = threading.Thread(target=async_generate_plan, args=(app, current_user.id, duration))
    thread.start()

    return jsonify({'status': 'processing', 'message': 'AI жоспар құруды бастады'})


@app.route('/api/plan_status', methods=['GET'])
@login_required
def get_plan_status():
    status_info = plan_status_store.get(current_user.id, {'status': 'none'})
    
    if status_info.get('status') == 'completed':
        flash(status_info.get('message', 'Жаңа жоспар құрылды! 🎉'))
        del plan_status_store[current_user.id]
    elif status_info.get('status') == 'error':
        flash(status_info.get('message', 'Қате шықты'))
        del plan_status_store[current_user.id]
        
    return jsonify(status_info)


# ============================================
# Тапсырманы орындау — ТҮЗЕТІЛГЕН
# ============================================

@app.route('/complete_task/<int:task_id>', methods=['POST'])
@login_required
def complete_task(task_id):
    task = DailyTask.query.get_or_404(task_id)

    if task.plan.user_id != current_user.id:
        return jsonify({'error': 'Рұқсат жоқ'}), 403

    task.is_completed = True
    task.completed_at = datetime.now()

    # Жоспардың басталу күнінен бүгінгі day_number есептеу (ТҮЗЕТІЛДІ)
    plan = task.plan
    start_date = plan.start_date.date()
    today_date = datetime.now().date()
    current_day = (today_date - start_date).days + 1

    # Прогресс жаңарту
    progress = Progress.query.filter_by(
        user_id=current_user.id,
        date=datetime.now().date()
    ).first()

    if not progress:
        progress = Progress(
            user_id=current_user.id,
            date=datetime.now().date()
        )
        db.session.add(progress)

    # Бүгінгі тапсырмалар статистикасы — ДҰРЫС day_number
    today_tasks = DailyTask.query.filter_by(
        plan_id=task.plan_id,
        day_number=current_day
    ).all()

    completed = sum(1 for t in today_tasks if t.is_completed)
    total = len(today_tasks)
    progress.completed_tasks = completed
    progress.total_tasks = total

    db.session.commit()

    # JSON жауап — фронтенд үшін деректер
    percentage = int((completed / total * 100)) if total > 0 else 0

    return jsonify({
        'success': True,
        'completed': completed,
        'total': total,
        'percentage': percentage,
        'task_id': task_id
    })


# ============================================
# Прогресс жаңарту
# ============================================

@app.route('/update_progress', methods=['POST'])
@login_required
def update_progress():
    weight = request.form.get('weight', type=float)
    mood = request.form.get('mood', type=int)
    notes = request.form.get('notes')

    progress = Progress.query.filter_by(
        user_id=current_user.id,
        date=datetime.now().date()
    ).first()

    if not progress:
        progress = Progress(user_id=current_user.id, date=datetime.now().date())
        db.session.add(progress)

    if weight:
        progress.weight = weight
        current_user.weight = weight

    if mood:
        progress.mood = mood

    if notes:
        progress.notes = notes

    db.session.commit()

    flash('Прогресс жаңартылды!')
    return redirect(url_for('dashboard'))


# ============================================
# Мотивация API
# ============================================

@app.route('/api/motivation', methods=['GET'])
@login_required
def api_motivation():
    active_plan = FitnessPlan.query.filter_by(
        user_id=current_user.id, is_active=True
    ).first()

    day_number = 1
    completed_ratio = 0

    if active_plan:
        start_date = active_plan.start_date.date()
        today_date = datetime.now().date()
        day_number = max(1, (today_date - start_date).days + 1)

        today_tasks = DailyTask.query.filter_by(
            plan_id=active_plan.id, day_number=day_number
        ).all()

        if today_tasks:
            completed = sum(1 for t in today_tasks if t.is_completed)
            completed_ratio = completed / len(today_tasks)

    motivation = fitness_ai.generate_daily_motivation(
        current_user, day_number, completed_ratio
    )

    return jsonify({'motivation': motivation})


# ============================================
# Еске салғыштарды жоспарлау
# ============================================

def schedule_reminders(user_id, plan_id):
    """Пайдаланушыға еске салғыштар орнату"""
    morning_reminder = Reminder(
        user_id=user_id,
        reminder_type='workout',
        message='Қайырлы таң! Бүгінгі жаттығуыңызды орындауға дайынсыз ба? 💪',
        scheduled_time=datetime.now().replace(hour=8, minute=0, second=0)
    )

    lunch_reminder = Reminder(
        user_id=user_id,
        reminder_type='meal',
        message='Дұрыс тамақтану - табыс кілті! Түскі асты ұмытпаңыз. 🥗',
        scheduled_time=datetime.now().replace(hour=13, minute=0, second=0)
    )

    evening_reminder = Reminder(
        user_id=user_id,
        reminder_type='motivation',
        message='Бүгінгі жетістіктеріңізді жазып қойыңыз! Ертең жаңа күн. 🌙',
        scheduled_time=datetime.now().replace(hour=20, minute=0, second=0)
    )

    db.session.add(morning_reminder)
    db.session.add(lunch_reminder)
    db.session.add(evening_reminder)
    db.session.commit()


# ============================================
# Еске салғыштарды жіберу (фоновый процесс)
# ============================================

def reminder_worker():
    """Фондық процесс - еске салғыштарды жіберу"""
    while True:
        with app.app_context():
            now = datetime.now()
            reminders = Reminder.query.filter_by(
                is_sent=False
            ).filter(
                Reminder.scheduled_time <= now
            ).all()

            for reminder in reminders:
                send_reminder_email(reminder)
                reminder.is_sent = True
                reminder.sent_at = now
                db.session.commit()

            time.sleep(60)


def send_reminder_email(reminder):
    """Email арқылы еске салғыш жіберу"""
    user = User.query.get(reminder.user_id)
    if user and user.email:
        try:
            print(f"Еске салғыш жіберілді: {user.email} - {reminder.message}")
        except Exception as e:
            print(f"Email жіберу қатесі: {e}")


# ============================================
# API — мобильді қосымша үшін
# ============================================

@app.route('/api/user/data', methods=['GET'])
@login_required
def api_user_data():
    return jsonify({
        'id': current_user.id,
        'username': current_user.username,
        'bmi': current_user.bmi,
        'bmi_category': current_user.get_bmi_category(),
        'goal': current_user.goal
    })


@app.route('/api/today/tasks', methods=['GET'])
@login_required
def api_today_tasks():
    active_plan = FitnessPlan.query.filter_by(
        user_id=current_user.id,
        is_active=True
    ).first()

    if not active_plan:
        return jsonify({'tasks': []})

    # ТҮЗЕТІЛДІ: plan-relative day_number
    start_date = active_plan.start_date.date()
    today_date = datetime.now().date()
    current_day = max(1, (today_date - start_date).days + 1)

    tasks = DailyTask.query.filter_by(
        plan_id=active_plan.id,
        day_number=current_day
    ).all()

    return jsonify({
        'tasks': [{
            'id': t.id,
            'title': t.title,
            'description': t.description,
            'type': t.task_type,
            'duration': t.duration,
            'calories': t.calories,
            'sets': t.sets,
            'reps': t.reps,
            'muscle_group': t.muscle_group,
            'is_completed': t.is_completed
        } for t in tasks]
    })


@app.route('/api/reminder/next', methods=['GET'])
@login_required
def api_next_reminder():
    reminder = Reminder.query.filter_by(
        user_id=current_user.id,
        is_sent=False
    ).order_by(Reminder.scheduled_time).first()

    if reminder:
        return jsonify({
            'message': reminder.message,
            'time': reminder.scheduled_time.isoformat(),
            'type': reminder.reminder_type
        })

    return jsonify({'message': None})


# ============================================
# Phase 2 — Жаңа Мүмкіндіктер (Су, График, Чат)
# ============================================

@app.route('/api/water/add', methods=['POST'])
@login_required
def api_water_add():
    date_today = datetime.now().date()
    water = WaterLog.query.filter_by(user_id=current_user.id, date=date_today).first()
    if not water:
        water = WaterLog(user_id=current_user.id, date=date_today, glasses=0)
        db.session.add(water)
    
    water.glasses += 1
    db.session.commit()
    return jsonify({'success': True, 'glasses': water.glasses, 'goal': water.goal})

@app.route('/api/water/remove', methods=['POST'])
@login_required
def api_water_remove():
    date_today = datetime.now().date()
    water = WaterLog.query.filter_by(user_id=current_user.id, date=date_today).first()
    if water and water.glasses > 0:
        water.glasses -= 1
        db.session.commit()
        return jsonify({'success': True, 'glasses': water.glasses, 'goal': water.goal})
    return jsonify({'success': False, 'message': '0-ден төмен болмайды'})

@app.route('/api/water/today', methods=['GET'])
@login_required
def api_water_today():
    date_today = datetime.now().date()
    water = WaterLog.query.filter_by(user_id=current_user.id, date=date_today).first()
    if water:
        return jsonify({'glasses': water.glasses, 'goal': water.goal})
    return jsonify({'glasses': 0, 'goal': 8})

@app.route('/api/progress/history', methods=['GET'])
@login_required
def api_progress_history():
    # Соңғы 14 күннің деректері
    fourteen_days_ago = datetime.now().date() - timedelta(days=14)
    history = Progress.query.filter(
        Progress.user_id == current_user.id,
        Progress.date >= fourteen_days_ago
    ).order_by(Progress.date.asc()).all()

    dates = []
    weights = []
    tasks_completed = []

    for p in history:
        dates.append(p.date.strftime('%d.%m'))
        weights.append(p.weight if p.weight else None)
        tasks_completed.append(p.completed_tasks if p.completed_tasks else 0)

    return jsonify({
        'dates': dates,
        'weights': weights,
        'tasks_completed': tasks_completed
    })

@app.route('/api/chat', methods=['POST'])
@login_required
def api_chat():
    data = request.json
    message = data.get('message', '')
    if not message:
        return jsonify({'error': 'Бос хабарлама'}), 400
        
    ai_response = fitness_ai.chat_response(current_user, message)
    return jsonify({'response': ai_response})

@app.route('/api/notifications', methods=['GET'])
@login_required
def api_notifications():
    # Кездейсоқ мотивация немесе су ішу еске салғыш жіберу (алдын-ала дайындалған нұсқалар немесе AI арқылы)
    types = [
        {'type': 'water', 'message': '💧 Су ішуді ұмытпаңыз! Бір стакан су ағзаңызды сергітеді.'},
        {'type': 'motivation', 'message': '🔥 Сіз кереметсіз! Жаттығуларды тастамаңыз!'},
        {'type': 'tip', 'message': '🥗 Жаттығудан кейін ақуыз ішу бұлшықетті қалпына келтіреді.'},
        {'type': 'water', 'message': '💧 Шөлдегенді күтпеңіз, қазір бір стакан су ішіп алыңыз.'}
    ]
    import random
    notif = random.choice(types)
    return jsonify(notif)


# ============================================
# Қосымшаны іске қосу
# ============================================

if __name__ == '__main__':
    with app.app_context():
        db.create_all()

    # Фондық процесті бастау
    reminder_thread = threading.Thread(target=reminder_worker, daemon=True)
    reminder_thread.start()

    app.run(debug=True, host='0.0.0.0', port=5000)
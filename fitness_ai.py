# ============================================
# Файл: fitness_ai.py - AI функциялары (жаңартылған)
# Датасеттен жаттығулар алу + Gemini API
# ============================================

from google import genai
import json
import random
import csv
import os


class FitnessAI:
    # Мақсаттарды ағылшынға аудару
    GOAL_MAP = {
        'Салмақ жоғалту': 'weight_loss',
        'Бұлшық ет жинау': 'muscle_gain',
        'Денсаулықты жақсарту': 'endurance',
        'Төзімділікті арттыру': 'endurance',
        'Күш арттыру': 'strength',
        'Массу набрать': 'muscle_gain',
        'Набрать массу': 'muscle_gain',
    }

    LEVEL_MAP = {
        'Жаңа бастаушы': 'beginner',
        'Орташа': 'intermediate',
        'Тәжірибелі': 'advanced',
    }

    # Бұлшық ет тобының аудармасы (қазақша)
    MUSCLE_GROUP_KZ = {
        'chest': 'Кеуде',
        'back': 'Арқа',
        'legs': 'Аяқ',
        'shoulders': 'Иық',
        'arms': 'Қол',
        'core': 'Пресс / корпус',
        'full_body': 'Толық дене',
    }

    # Жаттығу аттарының аудармасы
    EXERCISE_NAME_KZ = {
        'bench press': 'Жатып штанга көтеру',
        'incline dumbbell press': 'Қисық орындықта гантель көтеру',
        'chest fly': 'Кеуде Fly жаттығуы',
        'push ups': 'Бұғып тұрып көтерілу',
        'pull ups': 'Турниктен тартылу',
        'lat pulldown': 'Блоктан тарту',
        'barbell row': 'Штангамен еңкею тарту',
        'seated cable row': 'Отырып кабельден тарту',
        'squat': 'Отырып тұру (приседание)',
        'leg press': 'Аяқ пресс',
        'lunges': 'Қадамдап отыру (выпады)',
        'romanian deadlift': 'Румын тартуы',
        'overhead press': 'Бастан жоғары көтеру',
        'lateral raise': 'Бүйірге гантель көтеру',
        'arnold press': 'Арнольд пресс',
        'front raise': 'Алға гантель көтеру',
        'bicep curl': 'Бицепс бүгу',
        'hammer curl': 'Балғамен бүгу',
        'tricep pushdown': 'Трицепс тарту',
        'tricep dips': 'Брусьяда отыру',
        'tricep pushdown': 'Трицепс блок тарту',
        'plank': 'Планка',
        'sit ups': 'Шалқалап отыру',
        'leg raises': 'Аяқ көтеру',
        'russian twist': 'Орыс бұрылысы',
        'burpees': 'Бурпи',
        'mountain climbers': 'Тау шабуылы',
        'kettlebell swing': 'Гиря силку',
        'jump squats': 'Секіріп отыру-тұру',
    }

    def __init__(self, api_key):
        self.client = genai.Client(api_key=api_key)
        self.dataset = []
        self._load_dataset()

    def _call_gemini(self, prompt, model_name='gemini-2.0-flash'):
        """Gemini API-ды шақыру және қателерді өңдеу (retry + fallback)"""
        import time
        
        # Модельдер тізімі: басымдық бойынша
        models_to_try = [model_name]
        if model_name != 'gemini-1.5-flash':
            models_to_try.append('gemini-1.5-flash')
        if 'gemini-1.5-flash-8b' not in models_to_try:
            models_to_try.append('gemini-1.5-flash-8b')
        
        last_error = None
        
        for model in models_to_try:
            for retry in range(2):  # Барлығы 2 талпыныс әр модельге
                try:
                    response = self.client.models.generate_content(
                        model=model,
                        contents=prompt
                    )
                    return response
                except Exception as e:
                    last_error = e
                    error_str = str(e).lower()
                    
                    # Егер квота бітсе (429) немесе жүйе жүктемесі көп болса
                    if "429" in error_str or "resource_exhausted" in error_str or "503" in error_str:
                        wait_time = 5 * (retry + 1)
                        print(f"⚠️ {model} қатесі ({error_str[:50]}...), {retry+1}-ші рет қайталау... ({wait_time} сек күту)")
                        time.sleep(wait_time)
                        continue
                    else:
                        # Басқа қате болса (мысалы 400), бірден келесі модельге немесе тоқтату
                        print(f"❌ Gemini қатесі ({model}): {e}")
                        break 
            
            print(f"🔄 {model} сәтсіз аяқталды, келесі модельге өтеміз...")
            
        raise last_error if last_error else Exception("Gemini API-ге қосылу мүмкін болмады.")

    def _load_dataset(self):
        """CSV датасетті жүктеу"""
        csv_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                'workout_training_dataset_2000.csv')
        try:
            with open(csv_path, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                self.dataset = list(reader)
            print(f"✅ Датасет жүктелді: {len(self.dataset)} жаттығу")
        except Exception as e:
            print(f"⚠️ Датасет жүктеу қатесі: {e}")
            self.dataset = []

    def _get_exercises_for_user(self, user):
        """Пайдаланушының мақсаты мен деңгейіне сәйкес жаттығулар алу"""
        goal_en = self.GOAL_MAP.get(user.goal, 'muscle_gain')
        level_en = self.LEVEL_MAP.get(user.fitness_level, 'beginner')

        # Датасеттен фильтрлеу
        filtered = [row for row in self.dataset
                    if row['goal'] == goal_en and row['level'] == level_en]

        if not filtered:
            # Тек мақсат бойынша фильтрлеу
            filtered = [row for row in self.dataset if row['goal'] == goal_en]

        if not filtered:
            filtered = self.dataset  # Барлығын алу

        return filtered

    def _group_exercises_by_day(self, exercises):
        """Жаттығуларды күндерге топтастыру"""
        by_day = {}
        for ex in exercises:
            day = ex.get('day', 'day1')
            if day not in by_day:
                by_day[day] = []
            by_day[day].append(ex)
        return by_day

    def _format_exercises_for_prompt(self, exercises, max_items=60):
        """Промпт үшін жаттығуларды форматтау"""
        # Repeat-ды болдырмау үшін бірегейлерін алу
        unique = {}
        for ex in exercises:
            key = f"{ex['exercise']}_{ex['muscle_group']}"
            if key not in unique:
                unique[key] = ex

        items = list(unique.values())[:max_items]
        lines = []
        for ex in items:
            name_kz = self.EXERCISE_NAME_KZ.get(ex['exercise'], ex['exercise'])
            muscle_kz = self.MUSCLE_GROUP_KZ.get(ex['muscle_group'], ex['muscle_group'])
            lines.append(
                f"- {name_kz} ({ex['exercise']}): {ex['sets']} сеттен {ex['reps']} рет, "
                f"бұлшық ет тобы: {muscle_kz}"
            )
        return '\n'.join(lines)

    def generate_plan(self, user, duration_days=30):
        """Пайдаланушыға арналған жеке жоспар құру — датасетке негізделген"""
        bmi_value = f"{user.bmi:.1f}" if user.bmi is not None else "Есептелмеген"
        bmi_category = user.get_bmi_category() if user.bmi is not None else "Деректер толық емес"

        # Датасеттен тиісті жаттығуларды алу
        user_exercises = self._get_exercises_for_user(user)
        exercises_text = self._format_exercises_for_prompt(user_exercises)

        prompt = f"""
        Сен тәжірибелі фитнес тренерсің. Пайдаланушыға {duration_days} күндік жеке жоспар құрып бер.
        Жоспар 1-күннен бастап, {duration_days}-күнге дейін болуы керек.

        ПАЙДАЛАНУШЫ ДЕРЕКТЕРІ:
        - Жасы: {user.age}
        - Жынысы: {user.gender}
        - Бойы: {user.height} см
        - Салмағы: {user.weight} кг
        - BMI: {bmi_value} ({bmi_category})
        - Фитнес деңгейі: {user.fitness_level}
        - Мақсаты: {user.goal}

        ДАТАСЕТТЕГІ ҚОЛЖЕТІМДІ ЖАТТЫҒУЛАР (тек осылардан таңда):
        {exercises_text}

        ЖОСПАР ҚҰРЫЛЫМЫ (ТЕК JSON):
        {{
            "title": "Жоспар атауы - пайдаланушы мақсатына сай",
            "description": "Жоспар сипаттамасы",
            "daily_motivation": "Бүгінге арналған мотивациялық хабарлама (2-3 сөйлем)",
            "weekly_schedule": [
                {{
                    "week": 1,
                    "focus": "Аптаның негізгі бағыты",
                    "days": [
                        {{
                            "day": 1,
                            "day_motivation": "Бүгінгі мотивация",
                            "tasks": [
                                {{
                                    "type": "workout",
                                    "title": "Жаттығу атауы қазақша",
                                    "description": "Толық сипаттама қазақша",
                                    "exercise_name_en": "bench press",
                                    "muscle_group": "chest",
                                    "sets": "4",
                                    "reps": "10-12",
                                    "duration": 15,
                                    "calories": 100
                                }}
                            ]
                        }}
                    ]
                }}
            ],
            "nutrition_tips": "Тамақтану бойынша кеңестер",
            "motivation": "Жалпы мотивациялық хабарлама"
        }}

        ЕРЕЖЕЛЕР:
        1. Күндер 1-ден {duration_days}-ге дейін рет-ретімен болуы керек.
        2. Әр күнде 3-5 жаттығу болуы керек (tasks массиві).
        3. Тек ДАТАСЕТТЕГІ жаттығуларды қолдан, жаңасын ойлап тапсаң - бермеуі мүмкін.
        4. Мақсатқа сай жаттығулар бер:
           - "Бұлшық ет жинау" → ауыр күш жаттығулары (bench press, squat, deadlift, ...)
           - "Салмақ жоғалту" → кардио + жеңіл күш (burpees, mountain climbers, ...)
           - "Денсаулықты жақсарту" / "Төзімділікті арттыру" → аралас
        5. Демалыс күндері (әр 3-4 күн сайын): type="rest" тапсырма бер.
        6. Әр күн үшін мотивациялық хабарлама жаз (day_motivation).
        7. sets болуы КЕРЕК (мысалы "3" немесе "4") және reps болуы КЕРЕК (мысалы "10-12").
        8. muscle_group ағылшынша: chest, back, legs, shoulders, arms, core, full_body.
        9. Барлық title, description, motivation қазақ тілінде болсын.
        """

        try:
            response = self._call_gemini(prompt, model_name='gemini-2.0-flash')

            # JSON бөлігін алу
            json_str = response.text
            if '```json' in json_str:
                json_str = json_str.split('```json')[1].split('```')[0]
            elif '```' in json_str:
                json_str = json_str.split('```')[1].split('```')[0]

            json_str = json_str.strip()
            plan_data = json.loads(json_str)

            # Tasks құрылымын тексеру
            for week in plan_data.get('weekly_schedule', []):
                for day in week.get('days', []):
                    if 'tasks' not in day:
                        old_task = {}
                        for key in ['type', 'title', 'description', 'duration',
                                    'calories', 'sets', 'reps', 'muscle_group',
                                    'exercise_name_en']:
                            if key in day:
                                old_task[key] = day[key]
                        day['tasks'] = [old_task]
                        for key in list(old_task.keys()):
                            day.pop(key, None)

                    # Әр тапсырмаға sets/reps қосу (егер жоқ болса)
                    for task in day.get('tasks', []):
                        if 'sets' not in task or not task['sets']:
                            task['sets'] = '3'
                        if 'reps' not in task or not task['reps']:
                            task['reps'] = '10-12'
                        if 'muscle_group' not in task or not task['muscle_group']:
                            task['muscle_group'] = 'full_body'

            # Күндерді 1-ден бастап реттеу
            min_day = 999
            has_days = False
            for week in plan_data.get('weekly_schedule', []):
                for day in week.get('days', []):
                    if 'day' in day:
                        has_days = True
                        if day['day'] < min_day:
                            min_day = day['day']

            if has_days and min_day != 1:
                offset = min_day - 1
                for week in plan_data.get('weekly_schedule', []):
                    for day in week.get('days', []):
                        day['day'] -= offset

            return plan_data

        except Exception as e:
            print(f"AI жоспар құру қатесі: {e}")
            import traceback
            traceback.print_exc()
            return self._get_default_plan(user, duration_days)

    def generate_daily_motivation(self, user, day_number, completed_ratio=0):
        """Күнге арналған мотивациялық хабарлама генерациялау"""
        prompt = f"""
        Сен әлемдегі ең мықты, жанашыр және энергияға толы фитнес-мотиваторсың.
        Сенің мақсатың - пайдаланушыны бүгінгі жаттығуын жасауға шабыттандыру.

        Пайдаланушы аты: {user.username}
        Оның басты мақсаты: {user.goal}
        Салмағы: {user.weight} кг (Осы дерекке сай шағын кеңес немесе мақтау қос)
        Фитнес деңгейі: {user.fitness_level}
        Бүгін жоспардың {day_number}-күні.
        Бүгінгі орындалу пайызы: {int(completed_ratio * 100)}%

        Егер орындалу 100% болса, оны қатты мақтап, "Сен чемпионсың!" деп айт.
        Егер 0% болса, орнынан тұрып әрекет етуге итермеле.
        2-3 сөйлем ғана жаз. Қазақ тілінде. 
        Жасанды емес, шынайы адам сияқты сөйле. Сөздерің от қылсын! 🔥
        """

        try:
            response = self._call_gemini(prompt, model_name='gemini-2.5-flash')
            return response.text.strip()
        except Exception as e:
            print(f"AI мотивация қатесі: {e}")
            motivations = [
                "💪 Бүгін де алдыға қарай! Әр жаттығу сізді мақсатыңызға жақындатады!",
                "🔥 Сіздің дене-бойыңыз - сіздің ғибадатханаңыз. Оны құрметтеңіз!",
                "🏆 Кешегіден жақсырақ бол! Бүгін жаңа жетістік жаса!",
                "⭐ Кішкентай қадамдар үлкен нәтижеге апарады. Жалғастыр!"
            ]
            return random.choice(motivations)

    def chat_response(self, user, message):
        """Пайдаланушының сұрағына жауап беру (AI Чат)"""
        prompt = f"""
        Сен - кәсіби фитнес тренер, нутрициолог және мотиваторсың. Атың - "AI Тренер".
        Сен пайдаланушыға көмектесіп жатырсың.
        Пайдаланушының деректері:
        - Аты: {user.username}
        - Мақсаты: {user.goal}
        - Жасы: {user.age}, Жынысы: {user.gender}
        - Салмағы: {user.weight} кг, Бойы: {user.height} см
        - Деңгейі: {user.fitness_level}

        Пайдаланушының сұрағы немесе хабарламасы: "{message}"

        Нұсқаулар:
        1. Қысқа, нақты және пайдалы жауап бер (максимум 4-5 сөйлем).
        2. Оның жеке мақсаты мен дене бітімін ескере отырып кеңес бер.
        3. Жауапты қазақ тілінде жаз. 
        4. Эмодзилерді орынды қолдан.
        """
        try:
            response = self._call_gemini(prompt, model_name='gemini-2.5-flash')
            return response.text.strip()
        except Exception as e:
            print(f"AI чат қатесі: {e}")
            if "429" in str(e) or "resource_exhausted" in str(e).lower():
                return "Кешіріңіз, AI жүйесінің лимиті таусылды (Quota Exceeded). Біраз уақыттан соң (30-60 сек) қайталап көріңіз немесе ертеңге дейін күте тұрыңыз. ⏳🛠️"
            return "Кешіріңіз, қазір менің жүйемде аздап ақау бар. Сұрағыңызды сәлден соң қайталаңызшы! 🛠️"

    def _get_default_plan(self, user, duration_days=30):
        """Резервтік жоспар — датасетке негізделген"""
        user_exercises = self._get_exercises_for_user(user)
        by_day = self._group_exercises_by_day(user_exercises)

        plan = {
            "title": f"{user.goal} - {duration_days} күндік жоспар",
            "description": f"Сіздің мақсатыңызға ({user.goal}) арналған жеке жоспар",
            "daily_motivation": "Бүгін де алдыға! Әр жаттығу мақсатыңызға жақындатады! 💪",
            "weekly_schedule": [],
            "nutrition_tips": "Күніне 2 литр су ішіңіз. Ақуызға бай тағамдарды көбірек қолданыңыз.",
            "motivation": "Әр күн - жаңа мүмкіндік! Сіз мұны жасай аласыз! 🏆"
        }

        # Датасеттен бірегей жаттығулар алу
        unique_exercises = {}
        for ex in user_exercises:
            key = f"{ex['exercise']}_{ex['muscle_group']}"
            if key not in unique_exercises:
                unique_exercises[key] = ex
        all_exercises = list(unique_exercises.values())

        # Бұлшық ет топтары бойынша топтастыру
        by_muscle = {}
        for ex in all_exercises:
            mg = ex['muscle_group']
            if mg not in by_muscle:
                by_muscle[mg] = []
            by_muscle[mg].append(ex)

        muscle_groups = list(by_muscle.keys())

        for week_num in range(1, (duration_days // 7) + 2):
            week_days = []
            for day_in_week in range(1, 8):
                day_index = (week_num - 1) * 7 + day_in_week
                if day_index > duration_days:
                    break

                # Демалыс күндері (4 және 7)
                if day_in_week in (4, 7):
                    tasks = [{
                        "type": "rest",
                        "title": "Демалыс күні 🧘",
                        "description": "Бүгін демалыңыз. Созылу жасауға болады.",
                        "muscle_group": "full_body",
                        "sets": "0",
                        "reps": "0",
                        "duration": 0,
                        "calories": 0
                    }]
                else:
                    # Күнге бұлшық ет тобын таңдау (ротация)
                    mg_index = (day_index - 1) % len(muscle_groups) if muscle_groups else 0
                    target_muscles = []
                    if muscle_groups:
                        target_muscles.append(muscle_groups[mg_index])
                        if len(muscle_groups) > 1:
                            target_muscles.append(
                                muscle_groups[(mg_index + 1) % len(muscle_groups)])

                    # Сол бұлшық ет тобынан 3-5 жаттығу таңдау
                    day_exercises = []
                    for mg in target_muscles:
                        day_exercises.extend(by_muscle.get(mg, []))

                    if not day_exercises:
                        day_exercises = all_exercises

                    selected = random.sample(day_exercises,
                                             min(random.randint(3, 5), len(day_exercises)))
                    tasks = []
                    for ex in selected:
                        name_kz = self.EXERCISE_NAME_KZ.get(ex['exercise'], ex['exercise'])
                        muscle_kz = self.MUSCLE_GROUP_KZ.get(
                            ex['muscle_group'], ex['muscle_group'])
                        tasks.append({
                            "type": "workout",
                            "title": name_kz,
                            "description": f"{muscle_kz} жаттығуы: {ex['sets']} сеттен {ex['reps']} рет",
                            "exercise_name_en": ex['exercise'],
                            "muscle_group": ex['muscle_group'],
                            "sets": str(ex['sets']),
                            "reps": str(ex['reps']),
                            "duration": random.randint(5, 15),
                            "calories": random.randint(50, 200)
                        })

                motivations = [
                    "Бүгін арқа мен бицепс күні! 💪",
                    "Кеуде мен трицепс уақыты! 🔥",
                    "Аяқ күні — ең маңызды! 🦵",
                    "Кардио уақыты — майды жағамыз! 🏃",
                    "Толық дене жаттығуы! 💥",
                ]

                week_days.append({
                    "day": day_index,
                    "day_motivation": random.choice(motivations),
                    "tasks": tasks
                })

            plan["weekly_schedule"].append({
                "week": week_num,
                "focus": f"{week_num}-апта: Прогрессивті жүктеме",
                "days": week_days
            })

        return plan
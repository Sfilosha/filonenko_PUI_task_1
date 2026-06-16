import machine
import utime
import math

# --- НАЛАШТУВАННЯ ПІНІВ ---
PIN_POWER_BTN = 14
PIN_START_BTN = 15
PIN_TEMP_POT  = 26
PIN_WATER_POT = 27
PIN_LED_R     = 16
PIN_LED_G     = 17
PIN_LED_B     = 18
PIN_BUZZER    = 19

# Ініціалізація периферії
power_btn = machine.Pin(PIN_POWER_BTN, machine.Pin.IN, machine.Pin.PULL_DOWN)
start_btn = machine.Pin(PIN_START_BTN, machine.Pin.IN, machine.Pin.PULL_DOWN)
temp_adc  = machine.ADC(machine.Pin(PIN_TEMP_POT))
water_adc = machine.ADC(machine.Pin(PIN_WATER_POT))

# Налаштування PWM для RGB LED та Бузера
pwm_r = machine.PWM(machine.Pin(PIN_LED_R))
pwm_g = machine.PWM(machine.Pin(PIN_LED_G))
pwm_b = machine.PWM(machine.Pin(PIN_LED_B))
buzzer = machine.PWM(machine.Pin(PIN_BUZZER))

for p in [pwm_r, pwm_g, pwm_b]:
    p.freq(1000)
    p.duty_u16(0)
buzzer.duty_u16(0)

# --- ГЛОБАЛЬНІ СТАНІ ТА ЗМІННІ ---
STATES = ["OFF", "IDLE", "PRECHECK", "HEATING", "READY", "KEEP_WARM", "ERROR_NO_WATER", "ERROR_OVERHEAT"]
current_state = "OFF"

# Таймери стабільності та ефектів
last_debounce_time = 0
DEBOUNCE_DELAY = 50 # мс

# Стани кнопок для edge-trigger (фіксація натискання)
prev_power_raw = 0
prev_start_raw = 0

# Змінні життєвого циклу станів
state_entry_time = 0
ready_chime_done = False

# --- ДОПОМІЖНІ ФУНКЦІЇ ---
def set_rgb(r, g, b):
    # Корекція яскравості (0-100% в 16-бітний PWM)
    pwm_r.duty_u16(int(r * 655.35))
    pwm_g.duty_u16(int(g * 655.35))
    pwm_b.duty_u16(int(b * 655.35))

def play_tone(freq, volume=50):
    if freq == 0:
        buzzer.duty_u16(0)
    else:
        buzzer.freq(freq)
        buzzer.duty_u16(int(volume * 655.35 * 0.1)) # обмеження гучності

def change_state(new_state):
    global current_state, state_entry_time, ready_chime_done
    if new_state in STATES and new_state != current_state:
        current_state = new_state
        state_entry_time = utime.ticks_ms()
        ready_chime_done = False
        play_tone(0) # Скидаємо звук при переході
        print("STATE:" + current_state) # Журнал істини для Serial

# --- ЗЧИТУВАННЯ СЕНСОРІВ З ГІСТЕРЕЗИСОМ ---
def read_sensors():
    # На Pico ADC видає 0-65535
    temp_val = (temp_adc.read_u16() / 65535.0) * 120.0 # Симуляція 0-120°C
    water_val = (water_adc.read_u16() / 65535.0) * 100.0 # Симуляція 0-100%
    return temp_val, water_val

# --- ОБРОБКА АКТУАТОРІВ (НЕБЛОКУЮЧИЙ ФІДБЕК) ---
def update_feedback(now, temp, water):
    global ready_chime_done
    elapsed = utime.ticks_diff(now, state_entry_time)

    if current_state == "OFF":
        set_rgb(0, 0, 0)
        play_tone(0)

    elif current_state == "IDLE":
        set_rgb(35, 35, 35) # Тьмяний білий (за аналогією з opacity: 0.35)
        play_tone(0)

    elif current_state == "PRECHECK":
        # Високочастотне мерехтіння білим (флікер 120мс)
        if (elapsed // 60) % 2 == 0:
            set_rgb(70, 70, 70)
        else:
            set_rgb(10, 10, 10)
        play_tone(0)

    elif current_state == "HEATING":
        # Синусоїдальне дихання (Період 2200 мс як у CSS)
        angle = (elapsed % 2200) / 2200.0 * 2.0 * math.pi
        brightness = 50 + 50 * math.sin(angle - math.pi / 2) # Оптімізація 0-100%
        # Плавний Синій колір (#2f8cff)
        set_rgb(brightness * 0.18, brightness * 0.55, brightness)
        play_tone(0)

    elif current_state == "READY":
        # Зелений спалах Double Flash тривалістю 900мс
        if elapsed < 900:
            # Копіюємо таймінг анімації greenFlash з CSS
            if elapsed in range(0, 135) or elapsed in range(315, 450) or elapsed in range(630, 765):
                set_rgb(0, 0, 0) # Фаза затемнення
            else:
                set_rgb(21, 100, 61) # Яскравий зелений (#37ff9d)
        else:
            set_rgb(21, 100, 61) # Статичний зелений після спалаху

        # Звуковий патерн: 2 короткі "піп" при вході
        if not ready_chime_done:
            if elapsed < 150:
                play_tone(2000, 30) # Перший піп
            elif elapsed < 300:
                play_tone(0)        # Пауза 150мс
            elif elapsed < 450:
                play_tone(2000, 30) # Другий піп
            else:
                play_tone(0)
                ready_chime_done = True

    elif current_state == "KEEP_WARM":
        # Серцебиття раз на 5 секунд (5000 мс як у CSS)
        cycle_pos = elapsed % 5000
        # Базове бірюзове свічення (#43f0ff)
        r, g, b = 26, 94, 100
        if cycle_pos > 4500: # Останні 500мс циклу — пульсація
            p = (cycle_pos - 4500) / 500.0
            scale = 1.0 + 0.04 * math.sin(p * math.pi) # Збільшення яскравості на 4%
            set_rgb(r * scale, g * scale, b * scale)
        else:
            set_rgb(r, g, b)
        play_tone(0)

    elif current_state == "ERROR_NO_WATER":
        # Переривчастий помаранчевий (блимання 700мс як у CSS)
        if (elapsed // 350) % 2 == 0:
            set_rgb(100, 69, 22) # Помаранчевий (#ffb03a)
        else:
            set_rgb(15, 10, 3)   # Пауза з тьмяним залишком

        # Звук: Довгий + 2 коротких кожні 3 сек
        sound_cycle = elapsed % 3000
        if sound_cycle < 600:
            play_tone(800, 40)  # Довгий сигнали
        elif sound_cycle < 800:
            play_tone(0)
        elif sound_cycle < 1000:
            play_tone(800, 40)  # Короткий
        elif sound_cycle < 1200:
            play_tone(0)
        elif sound_cycle < 1400:
            play_tone(800, 40)  # Другий короткий
        else:
            play_tone(0)

    elif current_state == "ERROR_OVERHEAT":
        # Різкий червоний стробоскоп циклу redCritical (3000 мс)
        # Три швидкі спалахи на початку циклу (кожен спалах ~200мс)
        sound_cycle = elapsed % 3000
        is_on = False
        
        if sound_cycle < 200 and (sound_cycle // 100) % 2 == 0: is_on = True
        elif sound_cycle in range(400, 600) and (sound_cycle // 100) % 2 == 0: is_on = True
        elif sound_cycle in range(800, 1000) and (sound_cycle // 100) % 2 == 0: is_on = True
        
        if is_on:
            set_rgb(100, 18, 18) # Критичний червоний (#ff2f2f)
            play_tone(3000, 60)   # Різкий писк
        else:
            set_rgb(10, 0, 0)
            play_tone(0)

# --- ГОЛОВНИЙ ЦИКЛ АВТОМАТА (FSM) ---
print("STATE:OFF") # Стартовий лог

while True:
    now = utime.ticks_ms()
    temp, water = read_sensors()

    # 1. Обробка Debounce для кнопок із фіксацією Edge (натиснув-відпустив)
    power_raw = power_btn.value()
    start_raw = start_btn.value()
    
    power_pressed = False
    start_pressed = False

    if now - last_debounce_time > DEBOUNCE_DELAY:
        if power_raw == 1 and prev_power_raw == 0:
            power_pressed = True
            play_tone(1500, 20) # Клік-підтвердження натискання кнопки
            utime.sleep_ms(30)
        if start_raw == 1 and prev_start_raw == 0:
            start_pressed = True
            play_tone(1500, 20)
            utime.sleep_ms(30)
        
        prev_power_raw = power_raw
        prev_start_raw = start_raw
        last_debounce_time = now

    # 2. Перевірка КРИТИЧНИХ аварійних пріоритетів (Гістерезис перегріву)
    if temp > 105.0:
        change_state("ERROR_OVERHEAT")
    elif current_state == "ERROR_OVERHEAT" and temp < 85.0:
        change_state("IDLE") # Вихід з аварії лише після охолодження до 85°C

    # 3. Перевірка помилки користувача (Гістерезис води)
    if current_state != "OFF" and current_state != "ERROR_OVERHEAT":
        if water < 15.0: # Поріг спрацювання помилки
            change_state("ERROR_NO_WATER")
        elif current_state == "ERROR_NO_WATER" and water > 25.0: # Поріг відновлення
            change_state("IDLE")

    # 4. Основна логіка переходів станової машини
    if current_state == "OFF":
        if power_pressed:
            change_state("IDLE")

    elif current_state == "IDLE":
        if power_pressed:
            change_state("OFF")
        elif start_pressed:
            change_state("PRECHECK")

    elif current_state == "PRECHECK":
        # Перехід за неблокуючим таймаутом успішної перевірки
        if utime.ticks_diff(now, state_entry_time) > 1000:
            change_state("HEATING")
        if start_pressed or power_pressed: # Скасування користувачем
            change_state("IDLE")

    elif current_state == "HEATING":
        if start_pressed or power_pressed:
            change_state("IDLE")
        elif temp >= 100.0: # Успішний нагрів
            change_state("READY")

    elif current_state == "READY":
        # Cooldown: автоматичний перехід в KEEP_WARM через 3000 мс
        if utime.ticks_diff(now, state_entry_time) > 3000:
            change_state("KEEP_WARM")
        if start_pressed or power_pressed:
            change_state("IDLE")

    elif current_state == "KEEP_WARM":
        if start_pressed or power_pressed:
            change_state("IDLE")

    # Оновлюємо фідбек актуаторів відповідно до поточного стану
    update_feedback(now, temp, water)
    utime.sleep_ms(10) # Оптимізація навантаження процесора
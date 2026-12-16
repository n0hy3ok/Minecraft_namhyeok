
import json
import time
import threading

import paho.mqtt.client as mqtt
import pyperclip

from pynput.mouse import Controller, Button
from pynput.keyboard import Controller as KeyboardController
from pynput.keyboard import Key


# =====================================
# 1. MQTT 설정
# =====================================

BROKER_HOST = "192.168.45.201"
BROKER_PORT = 1883
MQTT_TOPIC = "minecraft/gesture"

mouse = Controller()
keyboard = KeyboardController()

# 반복 동작 설정
BREAK_INTERVAL = 1.0
PLACE_INTERVAL = 1.0

left_pressed = False
right_busy = False

lock = threading.Lock()
chat_lock = threading.Lock()

# =====================================
# 2. Minecraft 채팅 알림
# =====================================


def send_chat(message):

    with chat_lock:

        # Minecraft 채팅창 열기
        keyboard.press(Key.enter)
        keyboard.release(Key.enter)

        time.sleep(0.15)

        # 한글 클립보드 복사
        pyperclip.copy(message)

        # 붙여넣기
        with keyboard.pressed(Key.ctrl):
            keyboard.press("v")
            keyboard.release("v")

        time.sleep(0.15)

        # 채팅 전송
        keyboard.press(Key.enter)
        keyboard.release(Key.enter)

        time.sleep(0.15)



# =====================================
# 3. 마우스 제어
# =====================================

def left_down():

    global left_pressed

    with lock:

        if left_pressed:
            return

        left_pressed = True

    # 마우스 반복 동작 먼저 시작
    threading.Thread(
        target=repeat_break,
        daemon=True
    ).start()

    # 채팅 알림은 별도 실행
    threading.Thread(
        target=send_chat,
        args=("블록 파괴중.",),
        daemon=True
    ).start()

def repeat_break():

    global left_pressed

    while True:

        with lock:
            if not left_pressed:
                break

        mouse.click(Button.left)

        print("블록 파괴 실행")

        time.sleep(BREAK_INTERVAL)

    print("블록 파괴 반복 종료")


def left_up():

    global left_pressed

    with lock:

        if not left_pressed:
            return

        left_pressed = False

    mouse.release(Button.left)

    threading.Thread(
        target=send_chat,
        args=("블록 파괴 완료.",),
        daemon=True
    ).start()

    print("블록 파괴 반복 중단")


def right_click():

    global right_busy

    with lock:

        if right_busy:
            return

        right_busy = True

    threading.Thread(
        target=repeat_right_click,
        daemon=True
    ).start()

    threading.Thread(
        target=send_chat,
        args=("블록 설치중.",),
        daemon=True
    ).start()


def repeat_right_click():

    global right_busy

    while right_busy:

        mouse.click(Button.right)

        print("블록 설치 실행")

        time.sleep(PLACE_INTERVAL)


def right_end():

    global right_busy

    with lock:

        if not right_busy:
            return

        right_busy = False

    threading.Thread(
        target=send_chat,
        args=("블록 설치 완료.",),
        daemon=True
    ).start()

    print("블록 설치 반복 중단")


# =====================================
# 4. MQTT 메시지 수신
# =====================================

def on_connect(client, userdata, flags, reason_code, properties):

    if reason_code == 0:

        print("MQTT 서버 연결 성공")

        client.subscribe(
            MQTT_TOPIC,
            qos=1
        )

    else:

        print("MQTT 연결 실패:", reason_code)


def on_message(client, userdata, msg):

    try:

        data = json.loads(
            msg.payload.decode("utf-8")
        )

        command = data.get("command")

        print("수신 명령:", command)

        if command == "left_down":

            left_down()

        elif command == "left_up":

            left_up()

        elif command == "right_click":

            right_click()

        elif command == "right_end":

            right_end()

    except Exception as error:

        print("메시지 처리 오류:", error)


# =====================================
# 5. MQTT 실행
# =====================================

client = mqtt.Client(
    mqtt.CallbackAPIVersion.VERSION2,
    client_id="minecraft_controller"
)

client.on_connect = on_connect
client.on_message = on_message

client.connect(
    BROKER_HOST,
    BROKER_PORT,
    60
)

print("Minecraft 손 제스처 제어 대기 중")

try:

    client.loop_forever()

except KeyboardInterrupt:

    print("프로그램 종료")

finally:

    mouse.release(Button.left)

    client.disconnect()


import cv2
import json
import time
import numpy as np
import paho.mqtt.client as mqtt

from pathlib import Path
from mediapipe.tasks import python
from mediapipe.tasks.python import vision
import mediapipe as mp

# =====================================
# 1. MQTT 설정
# =====================================

BROKER_HOST = "localhost" //main pc ip
BROKER_PORT = 1883
MQTT_TOPIC = "minecraft/gesture"

client = mqtt.Client(
    mqtt.CallbackAPIVersion.VERSION2,
    client_id="raspberry_hand_controller"
)

client.connect(BROKER_HOST, BROKER_PORT, 60)
client.loop_start()


def send_command(command):
    message = {
        "command": command,
        "timestamp": time.time()
    }

    client.publish(
        MQTT_TOPIC,
        json.dumps(message),
        qos=1
    )

    print("MQTT 전송:", message)


# =====================================
# 2. MediaPipe Hand Landmarker 설정
# =====================================

MODEL_PATH = Path(__file__).with_name(
    "hand_landmarker.task"
)

if not MODEL_PATH.exists():
    raise FileNotFoundError(
        f"모델 파일을 찾을 수 없습니다: {MODEL_PATH}"
    )

base_options = python.BaseOptions(
    model_asset_path=str(MODEL_PATH)
)

options = vision.HandLandmarkerOptions(
    base_options=base_options,
    running_mode=vision.RunningMode.VIDEO,
    num_hands=1,
    min_hand_detection_confidence=0.5,
    min_hand_presence_confidence=0.5,
    min_tracking_confidence=0.5
)

detector = vision.HandLandmarker.create_from_options(
    options
)


# =====================================
# 3. 카메라 설정
# =====================================

cap = cv2.VideoCapture(0)

if not cap.isOpened():
    raise RuntimeError("카메라 연결 실패")

print("손 제스처 인식 시스템 시작")


# =====================================
# 4. 손가락 접촉 판별
# =====================================

# 손바닥 너비 대비 손가락 사이 거리
# ON: 접촉 판정
# OFF: 접촉 해제 판정

PINCH_ON = 0.15
PINCH_OFF = 0.15

left_active = False
right_active = False

last_timestamp = 0


def calculate_distance(a, b):
    return np.sqrt(
        (a.x - b.x) ** 2 +
        (a.y - b.y) ** 2
    )


def is_pinching(landmarks, finger_a, finger_b):
    distance = calculate_distance(
        landmarks[finger_a],
        landmarks[finger_b]
    )

    palm_width = calculate_distance(
        landmarks[5],
        landmarks[17]
    )

    if palm_width < 0.001:
        return False

    ratio = distance / palm_width

    return ratio


# =====================================
# 5. 메인 인식 루프
# =====================================

try:

    while cap.isOpened():

        success, frame = cap.read()

        if not success:
            continue

        frame = cv2.flip(frame, 1)

        rgb_frame = cv2.cvtColor(
            frame,
            cv2.COLOR_BGR2RGB
        )

        mp_image = mp.Image(
            image_format=mp.ImageFormat.SRGB,
            data=rgb_frame
        )

        timestamp = int(time.monotonic() * 1000)

        if timestamp <= last_timestamp:
            timestamp = last_timestamp + 1

        last_timestamp = timestamp

        result = detector.detect_for_video(
            mp_image,
            timestamp
        )

        # 손이 인식되지 않은 경우
        if not result.hand_landmarks:

            if left_active:
                send_command("left_up")
                left_active = False

            if right_active:
                send_command("right_end")
                right_active = False

            cv2.putText(
                frame,
                "Hand Not Detected",
                (20, 40),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (0, 0, 255),
                2
            )

        else:

            landmarks = result.hand_landmarks[0]

            # 4번 + 8번 : 좌클릭
            left_ratio = is_pinching(
                landmarks, 4, 8
            )

            # 4번 + 12번 : 우클릭
            right_ratio = is_pinching(
                landmarks, 4, 12
            )

            # -----------------------------
            # 좌클릭 / 블럭 파괴
            # -----------------------------

            if not left_active and left_ratio < PINCH_ON:

                left_active = True
                send_command("left_down")

            elif left_active and left_ratio > PINCH_OFF:

                left_active = False
                send_command("left_up")

            # -----------------------------
            # 우클릭 / 블럭 설치
            # -----------------------------

            if not right_active and right_ratio < PINCH_ON:

                right_active = True
                send_command("right_click")

            elif right_active and right_ratio > PINCH_OFF:

                right_active = False
                send_command("right_end")

            # 화면 표시
            cv2.putText(
                frame,
                f"4+8: {left_ratio:.2f}",
                (20, 40),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (0, 255, 0),
                2
            )

            cv2.putText(
                frame,
                f"4+12: {right_ratio:.2f}",
                (20, 75),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (255, 0, 0),
                2
            )

            # 손 랜드마크 표시
            for point in landmarks:

                x = int(point.x * frame.shape[1])
                y = int(point.y * frame.shape[0])

                cv2.circle(
                    frame,
                    (x, y),
                    4,
                    (0, 255, 255),
                    -1
                )

        cv2.imshow(
            "Minecraft Hand Controller",
            frame
        )

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

finally:

    # 프로그램 종료 시 마우스 해제
    if left_active:
        send_command("left_up")

    if right_active:
        send_command("right_end")

    cap.release()
    cv2.destroyAllWindows()

    detector.close()

    client.loop_stop()
    client.disconnect()

    print("손 제스처 인식 시스템 종료")

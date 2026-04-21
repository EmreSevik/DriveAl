"""
DriverAlert AI — Uyku/Yorgunluk Tespit Modülü v2
MediaPipe Tasks API (0.10.14+) ile göz açıklığı ve baş pozisyonu.
Eski API geriye uyumlu.
"""

import cv2
import time
import numpy as np
from typing import Optional
from dataclasses import dataclass


@dataclass
class DrowsinessState:
    """Uyku/yorgunluk durumu."""
    left_eye_open: bool = True
    right_eye_open: bool = True
    left_ear: float = 0.3
    right_ear: float = 0.3
    avg_ear: float = 0.3
    eye_status: str = "OPEN"
    blink_count: int = 0
    blink_rate: float = 0.0
    is_drowsy: bool = False
    drowsy_level: str = "FOCUSED"
    eyes_closed_duration: float = 0.0
    head_pitch: float = 0.0
    head_yaw: float = 0.0
    head_position: str = "Forward"
    attention_status: str = "Focused"


class DrowsinessDetector:
    """
    Göz açıklığı (EAR) tabanlı uyku/yorgunluk tespit sistemi.
    MediaPipe Tasks API veya OpenCV Haar Cascade kullanır.
    """

    LEFT_EYE = [362, 385, 387, 263, 373, 380]
    RIGHT_EYE = [33, 160, 158, 133, 153, 144]
    EAR_THRESHOLD = 0.18       # Göz kapalı eşiği (düşük = daha az hassas)
    EAR_CONSEC_FRAMES = 20     # Kapalı kalması gereken frame sayısı
    BLINK_THRESHOLD = 0.19     # Göz kırpma eşiği

    NOSE_TIP = 1
    CHIN = 152
    LEFT_EYE_CORNER = 263
    RIGHT_EYE_CORNER = 33

    def __init__(self):
        self.state = DrowsinessState()
        self._face_mesh = None
        self._use_new_api = False
        self._landmark_result = None

        self._eyes_closed_start: float = 0.0
        self._blink_timestamps: list = []
        self._closed_frame_count: int = 0
        self._was_eye_closed: bool = False
        self._seatbelt_detected: bool = False

        self._initialize()

    def _initialize(self):
        """MediaPipe'i başlat — yeni veya eski API."""
        # Yeni API (0.10.14+)
        try:
            import mediapipe as mp
            from mediapipe.tasks.python import vision, BaseOptions
            from mediapipe.tasks.python.vision import FaceLandmarker, FaceLandmarkerOptions, RunningMode
            import urllib.request
            import os

            # Model dosyasını indir (gerekiyorsa)
            model_path = "models/face_landmarker.task"
            if not os.path.exists(model_path):
                print("🔄 MediaPipe yüz modeli indiriliyor...")
                url = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task"
                urllib.request.urlretrieve(url, model_path)
                print("✅ Model indirildi")

            options = FaceLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=model_path),
                running_mode=RunningMode.IMAGE,
                num_faces=1,
                min_face_detection_confidence=0.5,
                min_face_presence_confidence=0.5,
                min_tracking_confidence=0.5,
                output_face_blendshapes=False,
            )
            self._face_mesh = FaceLandmarker.create_from_options(options)
            self._use_new_api = True
            print("✅ Uyku tespit modülü başlatıldı (MediaPipe Tasks API)")
            return
        except Exception as e:
            print(f"⚠️ Tasks API başlatılamadı: {e}")

        # Eski API (fallback)
        try:
            import mediapipe as mp
            self._face_mesh = mp.solutions.face_mesh.FaceMesh(
                max_num_faces=1,
                refine_landmarks=True,
                min_detection_confidence=0.5,
                min_tracking_confidence=0.5,
            )
            self._use_new_api = False
            print("✅ Uyku tespit modülü başlatıldı (Legacy API)")
            return
        except Exception as e:
            print(f"⚠️ Legacy API de başlatılamadı: {e}")

        # OpenCV Haar Cascade fallback
        try:
            self._eye_cascade = cv2.CascadeClassifier(
                cv2.data.haarcascades + 'haarcascade_eye.xml'
            )
            self._face_cascade = cv2.CascadeClassifier(
                cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
            )
            self._use_new_api = "opencv"
            print("✅ Uyku tespit modülü başlatıldı (OpenCV Haar Cascade)")
        except Exception as e:
            print(f"⚠️ Uyku tespiti tamamen devre dışı: {e}")

    def process_frame(self, frame: np.ndarray) -> DrowsinessState:
        """Frame üzerinde analiz yap."""
        if self._face_mesh is None and self._use_new_api != "opencv":
            return self.state

        if self._use_new_api == "opencv":
            return self._process_opencv(frame)
        elif self._use_new_api:
            return self._process_new_api(frame)
        else:
            return self._process_legacy(frame)

    def _process_new_api(self, frame: np.ndarray) -> DrowsinessState:
        """MediaPipe Tasks API ile işle."""
        import mediapipe as mp

        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)

        result = self._face_mesh.detect(mp_image)

        if result.face_landmarks and len(result.face_landmarks) > 0:
            face = result.face_landmarks[0]
            h, w = frame.shape[:2]

            landmarks = [(lm.x * w, lm.y * h, lm.z) for lm in face]
            self._analyze_landmarks(landmarks)

        return self.state

    def _process_legacy(self, frame: np.ndarray) -> DrowsinessState:
        """Eski MediaPipe API ile işle."""
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = self._face_mesh.process(rgb_frame)

        if results.multi_face_landmarks:
            face = results.multi_face_landmarks[0]
            h, w = frame.shape[:2]
            landmarks = [(lm.x * w, lm.y * h, lm.z) for lm in face.landmark]
            self._analyze_landmarks(landmarks)

        return self.state

    def _process_opencv(self, frame: np.ndarray) -> DrowsinessState:
        """OpenCV ile basit göz tespiti."""
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = self._face_cascade.detectMultiScale(gray, 1.3, 5)

        if len(faces) > 0:
            (x, y, w, h) = faces[0]
            roi_gray = gray[y:y + h, x:x + w]
            eyes = self._eye_cascade.detectMultiScale(roi_gray, 1.1, 3)

            eyes_open = len(eyes) >= 2
            self.state.left_eye_open = eyes_open
            self.state.right_eye_open = eyes_open
            self.state.eye_status = "OPEN" if eyes_open else "CLOSED"
            self.state.avg_ear = 0.3 if eyes_open else 0.1

            now = time.time()
            if not eyes_open:
                self._closed_frame_count += 1
                if self._eyes_closed_start == 0:
                    self._eyes_closed_start = now
                duration = now - self._eyes_closed_start
                self.state.eyes_closed_duration = round(duration, 1)
                if duration > 3.0:
                    self.state.drowsy_level = "SLEEPING"
                    self.state.is_drowsy = True
                elif duration > 1.5:
                    self.state.drowsy_level = "DROWSY"
                    self.state.is_drowsy = True
                elif duration > 0.5:
                    self.state.drowsy_level = "TIRED"
                    self.state.is_drowsy = False
            else:
                if self._was_eye_closed and self._closed_frame_count < self.EAR_CONSEC_FRAMES:
                    self.state.blink_count += 1
                    self._blink_timestamps.append(now)
                    self._blink_timestamps = [t for t in self._blink_timestamps if now - t < 60]
                    self.state.blink_rate = len(self._blink_timestamps)
                self._was_eye_closed = not eyes_open
                self._closed_frame_count = 0
                self._eyes_closed_start = 0
                self.state.eyes_closed_duration = 0
                self.state.drowsy_level = "FOCUSED"
                self.state.is_drowsy = False

            self.state.head_position = "Forward"
            self.state.attention_status = "Focused" if not self.state.is_drowsy else "Drowsy"

        return self.state

    def _analyze_landmarks(self, landmarks: list):
        """Landmark'lardan EAR ve baş pozisyonu hesapla."""
        try:
            left_ear = self._calculate_ear(landmarks, self.LEFT_EYE)
            right_ear = self._calculate_ear(landmarks, self.RIGHT_EYE)
            avg_ear = (left_ear + right_ear) / 2.0

            self.state.left_ear = round(left_ear, 3)
            self.state.right_ear = round(right_ear, 3)
            self.state.avg_ear = round(avg_ear, 3)
            self.state.left_eye_open = left_ear > self.EAR_THRESHOLD
            self.state.right_eye_open = right_ear > self.EAR_THRESHOLD

            if avg_ear > 0.24:
                self.state.eye_status = "OPEN"
            elif avg_ear > self.EAR_THRESHOLD:
                self.state.eye_status = "CLOSING"
            else:
                self.state.eye_status = "CLOSED"

            # Blink detection
            now = time.time()
            if avg_ear < self.BLINK_THRESHOLD:
                self._closed_frame_count += 1
                if not self._was_eye_closed:
                    self._was_eye_closed = True
            else:
                if self._was_eye_closed and self._closed_frame_count < self.EAR_CONSEC_FRAMES:
                    self.state.blink_count += 1
                    self._blink_timestamps.append(now)
                    self._blink_timestamps = [t for t in self._blink_timestamps if now - t < 60]
                    self.state.blink_rate = len(self._blink_timestamps)
                self._was_eye_closed = False
                self._closed_frame_count = 0

            # Drowsiness detection — daha uzun süre kapalı olması gerekiyor
            if avg_ear < self.EAR_THRESHOLD:
                if self._eyes_closed_start == 0:
                    self._eyes_closed_start = now
                duration = now - self._eyes_closed_start
                self.state.eyes_closed_duration = round(duration, 1)
                if duration > 4.0:
                    self.state.drowsy_level = "SLEEPING"
                    self.state.is_drowsy = True
                elif duration > 2.5:
                    self.state.drowsy_level = "DROWSY"
                    self.state.is_drowsy = True
                elif duration > 1.0:
                    self.state.drowsy_level = "TIRED"
                    self.state.is_drowsy = False
            else:
                self._eyes_closed_start = 0
                self.state.eyes_closed_duration = 0
                self.state.is_drowsy = False
                if self.state.blink_rate > 25:
                    self.state.drowsy_level = "TIRED"
                else:
                    self.state.drowsy_level = "FOCUSED"

            # Head pose
            self._estimate_head_pose(landmarks)
            self._update_attention()

        except (IndexError, ValueError):
            pass

    def _calculate_ear(self, landmarks, eye_indices):
        p1 = np.array(landmarks[eye_indices[0]][:2])
        p2 = np.array(landmarks[eye_indices[1]][:2])
        p3 = np.array(landmarks[eye_indices[2]][:2])
        p4 = np.array(landmarks[eye_indices[3]][:2])
        p5 = np.array(landmarks[eye_indices[4]][:2])
        p6 = np.array(landmarks[eye_indices[5]][:2])
        v1 = np.linalg.norm(p2 - p6)
        v2 = np.linalg.norm(p3 - p5)
        h = np.linalg.norm(p1 - p4)
        return (v1 + v2) / (2.0 * h) if h > 0 else 0.3

    def _estimate_head_pose(self, landmarks):
        try:
            nose = np.array(landmarks[self.NOSE_TIP][:2])
            left_eye = np.array(landmarks[self.LEFT_EYE_CORNER][:2])
            right_eye = np.array(landmarks[self.RIGHT_EYE_CORNER][:2])
            eye_center = (left_eye + right_eye) / 2.0
            eye_distance = np.linalg.norm(left_eye - right_eye)
            if eye_distance > 0:
                yaw = (nose[0] - eye_center[0]) / eye_distance
                pitch = (nose[1] - eye_center[1]) / eye_distance
            else:
                yaw, pitch = 0, 0
            self.state.head_yaw = round(yaw, 2)
            self.state.head_pitch = round(pitch, 2)
            if abs(yaw) < 0.15 and pitch < 0.8:
                self.state.head_position = "Forward"
            elif yaw > 0.15:
                self.state.head_position = "Right"
            elif yaw < -0.15:
                self.state.head_position = "Left"
            elif pitch > 0.8:
                self.state.head_position = "Down"
        except (IndexError, ValueError):
            pass

    def _update_attention(self):
        if self.state.drowsy_level in ("DROWSY", "SLEEPING"):
            self.state.attention_status = "Drowsy"
        elif self.state.head_position != "Forward":
            self.state.attention_status = "Distracted"
        elif self.state.drowsy_level == "TIRED":
            self.state.attention_status = "Tired"
        else:
            self.state.attention_status = "Focused"

    def draw_overlay(self, frame: np.ndarray) -> np.ndarray:
        """HUD overlay çiz."""
        h, w = frame.shape[:2]
        overlay = frame.copy()

        # Üst durum çubuğu (büyütülmüş)
        bar_h = 85
        cv2.rectangle(overlay, (0, 0), (w, bar_h), (0, 0, 0), -1)
        cv2.addWeighted(overlay, 0.7, frame, 0.3, 0, frame)

        # İnce alt çizgi (accent)
        cv2.line(frame, (0, bar_h), (w, bar_h), (60, 60, 80), 1)

        green = (0, 220, 0)
        yellow = (0, 200, 255)
        red = (0, 0, 255)

        items = [
            ("Camera", "Active", green),
            ("Attentive", self.state.attention_status,
             green if self.state.attention_status == "Focused" else red),
            ("Eye", self.state.eye_status,
             green if self.state.eye_status == "OPEN" else red),
            ("Seatbelt", "Fastened" if self._seatbelt_detected else "NOT!",
             green if self._seatbelt_detected else red),
            ("Condition", self.state.drowsy_level,
             green if self.state.drowsy_level == "FOCUSED" else
             yellow if self.state.drowsy_level == "TIRED" else red),
        ]

        spacing = w // (len(items) + 1)
        for i, (label, value, color) in enumerate(items):
            x = spacing * (i + 1)

            # Daha büyük ikon dairesi
            cv2.circle(frame, (x, 26), 20, (30, 30, 30), -1)
            cv2.circle(frame, (x, 26), 20, color, 2)

            # Küçük durum noktası (dairenin içinde)
            cv2.circle(frame, (x, 26), 5, color, -1)

            # Etiket (daha büyük font)
            cv2.putText(frame, label, (x - 30, 58),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.45, (180, 180, 180), 1)
            cv2.putText(frame, value, (x - 30, 78),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.50, color, 2)

        # Sol bilgi
        info_y = bar_h + 28
        cv2.putText(frame, f"Blinks: {self.state.blink_count}", (10, info_y),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.55, (200, 200, 200), 1)

        level_colors = {"FOCUSED": green, "TIRED": yellow, "DROWSY": (0, 100, 255), "SLEEPING": red}
        lc = level_colors.get(self.state.drowsy_level, (200, 200, 200))
        cv2.putText(frame, self.state.drowsy_level, (130, info_y),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.5, lc, 2)

        r_c = green if self.state.right_eye_open else red
        l_c = green if self.state.left_eye_open else red
        cv2.putText(frame, f"R: {self.state.right_ear:.2f}", (10, info_y + 20),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.4, r_c, 1)
        cv2.putText(frame, f"L: {self.state.left_ear:.2f}", (10, info_y + 38),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.4, l_c, 1)

        # Alt orta
        head_c = green if self.state.head_position == "Forward" else yellow
        ht = f"Head: {self.state.head_position}"
        ts = cv2.getTextSize(ht, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 2)[0]
        cv2.putText(frame, ht, ((w - ts[0]) // 2, h - 40),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.55, head_c, 2)

        att_c = green if self.state.attention_status == "Focused" else red
        at = f"Driver {self.state.attention_status}"
        ts2 = cv2.getTextSize(at, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 2)[0]
        cv2.putText(frame, at, ((w - ts2[0]) // 2, h - 18),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.55, att_c, 2)

        # Uyku uyarısı
        if self.state.is_drowsy and int(time.time() * 3) % 2 == 0:
            warn = "!!! UYKU UYARISI !!!"
            ws = cv2.getTextSize(warn, cv2.FONT_HERSHEY_SIMPLEX, 1.1, 3)[0]
            wx = (w - ws[0]) // 2
            wy = h // 2
            cv2.rectangle(frame, (wx - 15, wy - 35), (wx + ws[0] + 15, wy + 10), (0, 0, 160), -1)
            cv2.putText(frame, warn, (wx, wy), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (255, 255, 255), 3)
            cv2.rectangle(frame, (0, 0), (w - 1, h - 1), red, 6)

        return frame

    def set_seatbelt_status(self, detected: bool):
        self._seatbelt_detected = detected

    def get_state_dict(self) -> dict:
        return {
            "left_eye_open": bool(self.state.left_eye_open),
            "right_eye_open": bool(self.state.right_eye_open),
            "ear": float(self.state.avg_ear),
            "eye_status": str(self.state.eye_status),
            "blink_count": int(self.state.blink_count),
            "blink_rate": float(self.state.blink_rate),
            "is_drowsy": bool(self.state.is_drowsy),
            "drowsy_level": str(self.state.drowsy_level),
            "eyes_closed_duration": float(self.state.eyes_closed_duration),
            "head_position": str(self.state.head_position),
            "attention_status": str(self.state.attention_status),
        }

    def release(self):
        if self._face_mesh and hasattr(self._face_mesh, 'close'):
            self._face_mesh.close()

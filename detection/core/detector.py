"""
DriverAlert AI — Ana Algılama Motoru v2
YOLOv8 + MediaPipe ile gerçek zamanlı sürücü davranış ve uyku tespiti.
Yüz tanıma ile sürücü kimlik doğrulama.
"""

import cv2
import time
import yaml
import numpy as np
from pathlib import Path
from typing import Optional, List, Dict, Callable
from ultralytics import YOLO
from detection.utils.video_stream import VideoStream
from detection.core.alert_manager import AlertManager, AlertConfig
from detection.core.drowsiness_detector import DrowsinessDetector
from detection.core.face_recognizer import FaceRecognizer


class DriverDetector:
    """
    YOLOv8 + MediaPipe tabanlı sürücü davranış algılama motoru.
    Sigara, telefon, kemer tespiti + uyku/yorgunluk analizi.
    """

    # Sınıf renkleri (BGR formatı — OpenCV)
    CLASS_COLORS = {
        0: (0, 0, 255),      # cell_phone → Kırmızı
        1: (0, 100, 255),    # cigarette  → Turuncu
        2: (0, 255, 0),      # seatbelt   → Yeşil
    }

    CLASS_NAMES_TR = {
        0: "TELEFON",
        1: "SIGARA",
        2: "KEMER",
    }

    def __init__(self, config_path: str = "models/config.yaml"):
        self.config = self._load_config(config_path)
        self._apply_performance_profile()
        self.model: Optional[YOLO] = None
        self.stream: Optional[VideoStream] = None
        self.alert_manager: Optional[AlertManager] = None
        self.drowsiness: Optional[DrowsinessDetector] = None
        self.face_recognizer: Optional[FaceRecognizer] = None

        # Durum
        self.running = False
        self.current_detections: List[Dict] = []
        self.current_frame = None
        self.annotated_frame = None
        self._fps = 0.0
        self._frame_count = 0

        # Kemer durumu takibi
        self._seatbelt_detected = False
        self._seatbelt_last_seen: float = 0.0
        self._seatbelt_grace_period: float = 3.0  # 3 saniye tolerans

        # Drowsiness durumu (API için)
        self.drowsiness_state: dict = {}

        # Yüz tanıma durumu
        self.face_recognition_state: dict = {}

        # ── Performans ayarları ──
        perf = self.config.get("performance", {})
        self._inference_interval = perf.get("inference_interval", 2)
        self._drowsiness_interval = perf.get("drowsiness_interval", 3)
        self._face_rec_interval = perf.get("face_recognition_interval", 8)
        self._device = perf.get("device", "cpu")
        self._cam_width = perf.get("camera_width", 960)
        self._cam_height = perf.get("camera_height", 540)

        # Son sonuçları cache'le (atlanan frame'ler için)
        self._cached_detections: List[Dict] = []

        # Callback'ler
        self._on_detection_callback: Optional[Callable] = None

    def _load_config(self, config_path: str) -> dict:
        config_file = Path(config_path)
        if not config_file.exists():
            return {
                "model": {"weights": "models/best.pt", "input_size": 416},
                "classes": {0: "cell_phone", 1: "cigarette", 2: "seatbelt"},
                "detection": {"confidence_threshold": 0.45, "nms_threshold": 0.5},
                "alerts": {"cooldown_seconds": 10, "sound_enabled": True},
                "performance": {},
            }
        with open(config_file, "r") as f:
            return yaml.safe_load(f)

    def _apply_performance_profile(self):
        """Config'teki profil ayarlarını uygula."""
        perf = self.config.get("performance", {})
        profile_name = perf.get("profile", "balanced")
        profiles = self.config.get("profiles", {})

        if profile_name in profiles:
            profile = profiles[profile_name]
            # Profil ayarlarını ana config'e uygula
            if "input_size" in profile:
                self.config["model"]["input_size"] = profile["input_size"]
            # Performans ayarlarını profil ile merge et
            for key in ["inference_interval", "drowsiness_interval",
                       "face_recognition_interval", "camera_width", "camera_height"]:
                if key in profile and key not in perf:
                    perf[key] = profile[key]
            self.config["performance"] = perf
            print(f"⚡ Performans profili: {profile_name.upper()}")

    def load_model(self) -> "DriverDetector":
        weights_path = self.config["model"]["weights"]
        if not Path(weights_path).exists():
            raise FileNotFoundError(f"❌ Model dosyası bulunamadı: {weights_path}")

        input_size = self.config["model"].get("input_size", 416)
        print(f"🔄 Model yükleniyor: {weights_path}")
        self.model = YOLO(weights_path)

        # MPS/CUDA/CPU cihaz seçimi
        device = self._device
        if device == "mps":
            try:
                import torch
                if torch.backends.mps.is_available():
                    print(f"🚀 Apple Metal (MPS) hızlandırma aktif")
                else:
                    device = "cpu"
                    print(f"⚠️ MPS desteklenmiyor, CPU kullanılacak")
            except Exception:
                device = "cpu"
        elif device == "cuda":
            try:
                import torch
                if not torch.cuda.is_available():
                    device = "cpu"
                    print(f"⚠️ CUDA bulunamadı, CPU kullanılacak")
            except Exception:
                device = "cpu"

        self._device = device

        print(f"✅ Model yüklendi!")
        print(f"   Sınıflar: {self.model.names}")
        print(f"   Dosya: {weights_path} ({Path(weights_path).stat().st_size / 1024 / 1024:.1f} MB)")
        print(f"   Input boyutu: {input_size}")
        print(f"   Cihaz: {device.upper()}")
        print(f"   Inference interval: her {self._inference_interval}. frame")
        print(f"   Drowsiness interval: her {self._drowsiness_interval}. frame")
        print(f"   Yüz tanıma interval: her {self._face_rec_interval}. frame")

        # Drowsiness detector başlat
        self.drowsiness = DrowsinessDetector()

        # Yüz tanıma başlat
        self.face_recognizer = FaceRecognizer()

        return self

    def start(self, source=0, show_window: bool = True,
              on_detection: Optional[Callable] = None):
        if self.model is None:
            self.load_model()

        self._on_detection_callback = on_detection

        # Alert manager
        alert_config = AlertConfig(
            cooldown_seconds=self.config.get("alerts", {}).get("cooldown_seconds", 10),
            sound_enabled=self.config.get("alerts", {}).get("sound_enabled", True),
        )
        self.alert_manager = AlertManager(alert_config)

        # Video akışı (optimize edilmiş çözünürlük)
        self.stream = VideoStream(
            source=source,
            width=self._cam_width,
            height=self._cam_height,
        )
        self.stream.start()

        self.running = True
        conf_threshold = self.config["detection"]["confidence_threshold"]
        input_size = self.config["model"].get("input_size", 416)

        perf_profile = self.config.get("performance", {}).get("profile", "balanced")
        print(f"\n{'='*50}")
        print(f"🚗 DriverAlert AI v2 — ALGILAMA BAŞLADI")
        print(f"{'='*50}")
        print(f"  Kaynak: {source}")
        print(f"  Güven eşiği: {conf_threshold}")
        print(f"  Input boyutu: {input_size}")
        print(f"  Profil: {perf_profile.upper()}")
        print(f"  Cihaz: {self._device.upper()}")
        print(f"  Kamera: {self._cam_width}x{self._cam_height}")
        print(f"  Uyku tespiti: ✅ Aktif (her {self._drowsiness_interval}. frame)")
        print(f"  Kemer takibi: ✅ Aktif")
        print(f"  Yüz tanıma: ✅ Aktif (her {self._face_rec_interval}. frame)")
        print(f"  Pencere: {'Açık' if show_window else 'Kapalı'}")
        print(f"  Çıkış: 'q' tuşuna basın")
        print(f"{'='*50}\n")

        fps_start = time.time()
        fps_count = 0
        nms_threshold = self.config["detection"].get("nms_threshold", 0.5)
        
        session_start_time = time.time()  # 5 dk limiti için

        try:
            while self.running and self.stream.is_opened:
                ret, frame = self.stream.read()
                if not ret or frame is None:
                    continue

                self.current_frame = frame
                fc = self._frame_count
                do_inference = (fc % self._inference_interval == 0)

                # ═══ AĞIR İŞLER — sadece inference frame'lerinde ═══
                if do_inference:
                    # 1) YOLOv8 (half precision = FP16 hız artışı)
                    results = self.model(
                        frame, conf=conf_threshold, iou=nms_threshold,
                        imgsz=input_size, device=self._device,
                        half=(self._device != "cpu"),
                        verbose=False,
                    )
                    detections = self._parse_results(results)
                    self._cached_detections = detections
                    self.current_detections = detections

                    # 2) Kemer durumu
                    self._update_seatbelt_status(detections)

                    # Kemer durumunu drowsiness modülüne de bildir
                    if self.drowsiness:
                        self.drowsiness.set_seatbelt_status(self._seatbelt_detected)

                    # 3) Drowsiness (inference frame'lerinin bir kısmında)
                    if self.drowsiness and fc % self._drowsiness_interval == 0:
                        drowse_state = self.drowsiness.process_frame(frame)
                        self.drowsiness_state = self.drowsiness.get_state_dict()
                        if drowse_state.is_drowsy:
                            detections.append({
                                "class_id": -1, "class_name": "drowsy",
                                "confidence": min(drowse_state.eyes_closed_duration / 3.0, 1.0),
                            })

                    # 4) Kemer uyarısı
                    if not self._seatbelt_detected and fc > 90:
                        detections.append({
                            "class_id": -2, "class_name": "seatbelt_missing",
                            "confidence": 0.0,
                        })

                    # 5) Uyarılar
                    if self.alert_manager:
                        self.alert_manager.process_detections(detections)

                    # 6) Yüz tanıma (thread — kilitlenmişse ATLA)
                    if (self.face_recognizer and self.face_recognizer.is_available
                            and not self.face_recognizer.is_locked):
                        self.face_recognizer.process_frame(frame)

                    # Yüz tanıma state güncelle
                    if self.face_recognizer and self.face_recognizer.is_available:
                        fr = self.face_recognizer.last_result
                        if fr:
                            self.face_recognition_state = {
                                "recognized": fr.recognized,
                                "driver_name": fr.driver_name,
                                "driver_id": fr.driver_id,
                                "employee_id": fr.employee_id,
                                "confidence": round(fr.confidence, 2),
                                "locked": self.face_recognizer.is_locked,
                            }

                    # 7) Frame üzerine çiz
                    annotated = self._draw_detections(frame, detections)
                    if self.face_recognizer and self.face_recognizer.is_available:
                        annotated = self.face_recognizer.draw_face_overlay(annotated)
                    if self.drowsiness:
                        annotated = self.drowsiness.draw_overlay(annotated)
                    annotated = self._draw_seatbelt_status(annotated)
                    annotated = self._draw_bottom_hud(annotated)
                    self.annotated_frame = annotated

                    if self._on_detection_callback:
                        self._on_detection_callback(detections, annotated)

                # ═══ HAFİF FRAME — önceki sonucu yeniden kullan ═══
                # (annotated_frame zaten var, stream için yeterli)

                # FPS sayacı
                fps_count += 1
                elapsed = time.time() - fps_start
                if elapsed >= 1.0:
                    self._fps = fps_count / elapsed
                    fps_count = 0
                    fps_start = time.time()

                # 5 Dakika (300 saniye) Çalışma Limiti
                if time.time() - session_start_time > 300:
                    print("\n⏳ 5 Dakika çalışma süresi doldu. Kamera otomatik olarak kapanıyor.")
                    break

                # Pencere (show_window modunda)
                if show_window and self.annotated_frame is not None:
                    cv2.imshow("DriverAlert AI", self.annotated_frame)
                    key = cv2.waitKey(1) & 0xFF
                    if key == ord("q"):
                        print("\n🛑 Kullanıcı tarafından durduruldu (q)")
                        break

                self._frame_count += 1

        except KeyboardInterrupt:
            print("\n🛑 Kullanıcı tarafından durduruldu (Ctrl+C)")
        finally:
            self.stop()

    def _parse_results(self, results) -> List[Dict]:
        detections = []
        for result in results:
            boxes = result.boxes
            if boxes is None:
                continue
            for i in range(len(boxes)):
                class_id = int(boxes.cls[i].item())
                confidence = float(boxes.conf[i].item())
                bbox = boxes.xyxy[i].cpu().numpy().tolist()
                class_name = self.model.names.get(class_id, f"class_{class_id}")
                detections.append({
                    "class_id": class_id,
                    "class_name": class_name,
                    "confidence": confidence,
                    "bbox": [round(b, 1) for b in bbox],
                })
        return detections

    def _update_seatbelt_status(self, detections: List[Dict]):
        """Kemer durumunu güncelle."""
        now = time.time()
        for det in detections:
            if det["class_name"] == "seatbelt":
                self._seatbelt_detected = True
                self._seatbelt_last_seen = now
                return

        # Kemer görünmüyorsa, grace period sonrası deaktif et
        if self._seatbelt_detected and (now - self._seatbelt_last_seen > self._seatbelt_grace_period):
            self._seatbelt_detected = False

    def _draw_detections(self, frame: np.ndarray, detections: List[Dict]) -> np.ndarray:
        annotated = frame.copy()

        for det in detections:
            class_id = det["class_id"]
            if class_id < 0:
                continue  # Sanal algılama (drowsy, seatbelt_missing)

            class_name = det["class_name"]
            confidence = det["confidence"]
            bbox = det.get("bbox")
            if not bbox:
                continue

            x1, y1, x2, y2 = [int(b) for b in bbox]
            color = self.CLASS_COLORS.get(class_id, (255, 255, 255))
            tr_name = self.CLASS_NAMES_TR.get(class_id, class_name)

            # Bounding box — köşe çizgileri (modern stil)
            box_w = x2 - x1
            box_h = y2 - y1
            corner_len = min(box_w, box_h) // 4

            # 4 köşe
            cv2.line(annotated, (x1, y1), (x1 + corner_len, y1), color, 3)
            cv2.line(annotated, (x1, y1), (x1, y1 + corner_len), color, 3)
            cv2.line(annotated, (x2, y1), (x2 - corner_len, y1), color, 3)
            cv2.line(annotated, (x2, y1), (x2, y1 + corner_len), color, 3)
            cv2.line(annotated, (x1, y2), (x1 + corner_len, y2), color, 3)
            cv2.line(annotated, (x1, y2), (x1, y2 - corner_len), color, 3)
            cv2.line(annotated, (x2, y2), (x2 - corner_len, y2), color, 3)
            cv2.line(annotated, (x2, y2), (x2, y2 - corner_len), color, 3)

            # İnce tam çerçeve
            cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 1)

            # Etiket
            label = f"{tr_name} {confidence:.0%}"
            (lw, lh), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
            cv2.rectangle(annotated, (x1, y1 - lh - 12), (x1 + lw + 10, y1), color, -1)
            cv2.putText(annotated, label, (x1 + 5, y1 - 5),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)

        return annotated

    def _draw_seatbelt_status(self, frame: np.ndarray) -> np.ndarray:
        """Kemer durumu overlay — büyük, belirgin uyarı."""
        h, w = frame.shape[:2]

        if self._seatbelt_detected:
            # ── YEŞİL KEMER TAKILI PANELİ ──
            panel_w = 250
            panel_h = 70
            panel_x = w - panel_w - 15
            panel_y = 95

            # Yarı saydam yeşil arka plan
            overlay = frame.copy()
            cv2.rectangle(overlay, (panel_x, panel_y),
                         (panel_x + panel_w, panel_y + panel_h),
                         (0, 40, 0), -1)
            cv2.addWeighted(overlay, 0.8, frame, 0.2, 0, frame)

            # Yeşil border
            cv2.rectangle(frame, (panel_x, panel_y),
                         (panel_x + panel_w, panel_y + panel_h),
                         (0, 220, 0), 2)

            # İkon — kemer sembolü (yeşil)
            icon_x = panel_x + 15
            icon_y = panel_y + panel_h // 2
            cv2.line(frame, (icon_x, panel_y + 12), (icon_x + 18, panel_y + panel_h - 12),
                    (0, 220, 0), 3)
            cv2.line(frame, (icon_x + 18, panel_y + 12), (icon_x, panel_y + panel_h - 12),
                    (0, 220, 0), 3)
            cv2.circle(frame, (icon_x + 9, icon_y), 11, (0, 220, 0), 2)

            # Metin
            cv2.putText(frame, "KEMER TAKILI",
                       (panel_x + 42, panel_y + 28),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 220, 0), 2)
            cv2.putText(frame, "Seatbelt Fastened",
                       (panel_x + 42, panel_y + 50),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.45, (100, 220, 100), 1)
        else:
            if self._frame_count > 90:
                # ── BÜYÜK KEMER UYARISI ──
                # Yanıp sönen efekt
                flash = int(time.time() * 2) % 2 == 0

                if flash:
                    # Üst uyarı şeridi
                    cv2.rectangle(frame, (0, 0), (w, 4), (0, 0, 255), -1)
                    cv2.rectangle(frame, (0, h - 4), (w, h), (0, 0, 255), -1)

                # Sağ tarafta büyük kemer uyarısı paneli
                panel_w = 280
                panel_h = 80
                panel_x = w - panel_w - 15
                panel_y = 95

                # Yarı saydam kırmızı arka plan
                overlay = frame.copy()
                cv2.rectangle(overlay, (panel_x, panel_y),
                             (panel_x + panel_w, panel_y + panel_h),
                             (0, 0, 40), -1)
                cv2.addWeighted(overlay, 0.8, frame, 0.2, 0, frame)

                # Kırmızı border
                cv2.rectangle(frame, (panel_x, panel_y),
                             (panel_x + panel_w, panel_y + panel_h),
                             (0, 0, 255), 2)

                # İkon — kemer sembolü
                icon_x = panel_x + 15
                icon_y = panel_y + panel_h // 2

                # Basit kemer ikonu (çizgisel)
                cv2.line(frame, (icon_x, panel_y + 15), (icon_x + 20, panel_y + panel_h - 15),
                        (0, 0, 255), 3)
                cv2.line(frame, (icon_x + 20, panel_y + 15), (icon_x, panel_y + panel_h - 15),
                        (0, 0, 255), 3)
                cv2.circle(frame, (icon_x + 10, icon_y), 12, (0, 0, 255), 2)

                # Metin
                cv2.putText(frame, "KEMER TAKILI DEGIL!",
                           (panel_x + 45, panel_y + 32),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 255), 2)
                cv2.putText(frame, "Seatbelt NOT Fastened",
                           (panel_x + 45, panel_y + 55),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.45, (150, 150, 255), 1)

        return frame

    def _draw_bottom_hud(self, frame: np.ndarray) -> np.ndarray:
        """Alt bilgi çubuğu: FPS, logo, tespit bilgileri."""
        h, w = frame.shape[:2]

        # FPS — sol alt
        fps_text = f"FPS: {self._fps:.0f}"
        cv2.putText(frame, fps_text, (10, h - 60),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)

        # Logo — sağ alt
        cv2.putText(frame, "DriverAlert", (w - 120, h - 60),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 1)

        # Tehlike çerçevesi
        dangerous = [d for d in self.current_detections
                    if d["class_name"] in ("cell_phone", "cigarette")]
        if dangerous:
            cv2.rectangle(frame, (0, 0), (w - 1, h - 1), (0, 0, 255), 4)

        return frame

    def stop(self):
        self.running = False
        if self.stream:
            self.stream.stop()
        if self.drowsiness:
            self.drowsiness.release()
        if self.face_recognizer:
            self.face_recognizer.stop()
        cv2.destroyAllWindows()

        if self.alert_manager:
            stats = self.alert_manager.stats
            print(f"\n{'='*50}")
            print(f"📊 OTURUM RAPORU")
            print(f"{'='*50}")
            print(f"  İşlenen frame: {self._frame_count}")
            print(f"  Toplam uyarı: {stats['total_alerts']}")
            print(f"  Sınıf bazlı: {stats['by_class']}")
            if self.drowsiness:
                ds = self.drowsiness.state
                print(f"  Göz kırpma: {ds.blink_count}")
                print(f"  Kemer: {'Takılı' if self._seatbelt_detected else 'Takılı Değil'}")
            print(f"{'='*50}")

    def get_status(self) -> dict:
        return {
            "running": self.running,
            "fps": round(self._fps, 1),
            "frame_count": self._frame_count,
            "current_detections": self.current_detections,
            "alert_stats": self.alert_manager.stats if self.alert_manager else {},
            "seatbelt_status": "fastened" if self._seatbelt_detected else "not_fastened",
            "drowsiness": self.drowsiness_state,
            "face_recognition": self.face_recognition_state,
        }

    def get_annotated_frame_bytes(self) -> Optional[bytes]:
        if self.annotated_frame is None:
            return None
        ret, buffer = cv2.imencode(".jpg", self.annotated_frame,
                                    [cv2.IMWRITE_JPEG_QUALITY, 65])
        if ret:
            return buffer.tobytes()
        return None

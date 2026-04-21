"""
DriverAlert AI — Detection Servisi
Detection engine'i yöneten servis katmanı.
"""

import time
import threading
import cv2
from typing import Optional
from detection.core.detector import DriverDetector
from backend.app.models.violation_model import ViolationStore


class DetectionService:
    """
    Detection engine'in yaşam döngüsünü yöneten servis.
    API ile detection engine arasında köprü.
    """

    def __init__(self):
        self.detector: Optional[DriverDetector] = None
        self.violation_store = ViolationStore()
        self._thread: Optional[threading.Thread] = None
        self._start_time: Optional[float] = None

    def start_detection(self, source=0, confidence: float = 0.45,
                         show_window: bool = False):
        """
        Algılamayı arka planda başlat.
        """
        if self.detector and self.detector.running:
            return {"success": False, "message": "Algılama zaten çalışıyor"}

        # Kaynak tipini belirle
        if isinstance(source, str):
            try:
                source = int(source)
            except ValueError:
                pass  # Dosya yolu veya RTSP

        # Detector oluştur
        self.detector = DriverDetector()
        self.detector.config["detection"]["confidence_threshold"] = confidence
        self.detector.load_model()

        self._start_time = time.time()

        # Arka plan thread'inde başlat
        self._thread = threading.Thread(
            target=self._run_detection,
            args=(source, show_window),
            daemon=True,
        )
        self._thread.start()

        return {"success": True, "message": f"Algılama başlatıldı (kaynak: {source})"}

    def _run_detection(self, source, show_window: bool):
        """Detection loop — arka planda çalışır."""
        # İşlenmiş alert ID'lerini takip et (duplicate önleme)
        processed_alert_ids = set()

        def on_detection(detections, frame):
            """Her frame sonrası çağrılır."""
            if self.detector and self.detector.alert_manager:
                # Aktif sürücü ismini al
                from backend.app.routers.driver_router import driver_store
                active_name = driver_store.active_driver_name
                active_id = driver_store._active_driver_id

                for alert in self.detector.alert_manager.history[-10:]:
                    alert_id = alert.get("alert_id")
                    if not alert_id or alert_id in processed_alert_ids:
                        continue  # Zaten işlenmiş, atla

                    # Bu alert'i işlenmiş olarak işaretle
                    processed_alert_ids.add(alert_id)

                    # İhlal olarak kaydet
                    self.violation_store.add(
                        violation_type=alert["class_name"],
                        confidence=alert["confidence"],
                        level=alert["level"],
                        driver_name=active_name if active_id else None,
                    )

                    # Sürücü puanını düşür
                    if active_id:
                        driver_store.record_violation(
                            driver_id=active_id,
                            level=alert["level"],
                        )

        try:
            self.detector.start(
                source=source,
                show_window=show_window,
                on_detection=on_detection,
            )
        except Exception as e:
            print(f"❌ Detection hatası: {e}")

    def stop_detection(self):
        """Algılamayı durdur."""
        if self.detector:
            self.detector.stop()
            return {"success": True, "message": "Algılama durduruldu"}
        return {"success": False, "message": "Çalışan algılama yok"}

    def get_status(self) -> dict:
        """Anlık sistem durumu."""
        if not self.detector or not self.detector.running:
            return {
                "running": False,
                "fps": 0,
                "frame_count": 0,
                "current_detections": [],
                "alert_stats": {},
                "uptime_seconds": 0,
            }

        status = self.detector.get_status()
        status["uptime_seconds"] = round(time.time() - self._start_time, 1) if self._start_time else 0
        return status

    def get_frame_bytes(self) -> Optional[bytes]:
        """Anlık annotated frame (JPEG bytes)."""
        if self.detector:
            return self.detector.get_annotated_frame_bytes()
        return None

    def generate_mjpeg_stream(self):
        """MJPEG video stream generator (~15 FPS — tarayıcı için yeterli)."""
        last_bytes = None
        while self.detector and self.detector.running:
            frame_bytes = self.get_frame_bytes()
            if frame_bytes and frame_bytes is not last_bytes:
                last_bytes = frame_bytes
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n\r\n"
                    + frame_bytes
                    + b"\r\n"
                )
            time.sleep(0.066)  # ~15 FPS stream (tarayıcı için yeterli)

    def get_violations(self, limit: int = 100) -> dict:
        """İhlal geçmişi."""
        return {
            "violations": self.violation_store.get_all(limit),
            "stats": self.violation_store.get_stats(),
        }

    def get_alerts(self) -> list:
        """Son uyarılar."""
        if self.detector and self.detector.alert_manager:
            return self.detector.alert_manager.recent_alerts
        return []

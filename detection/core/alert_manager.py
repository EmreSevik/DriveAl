"""
DriverAlert AI — Uyarı Yöneticisi
Tehlikeli davranışlar algılandığında akıllı uyarı sistemi.
"""

import time
import threading
from dataclasses import dataclass, field
from typing import Dict, List, Optional
from datetime import datetime


@dataclass
class Alert:
    """Tek bir uyarı kaydı."""
    alert_id: str
    class_name: str
    class_id: int
    level: str  # INFO, WARNING, CRITICAL
    confidence: float
    timestamp: str
    message: str
    driver_name: Optional[str] = None
    acknowledged: bool = False


@dataclass
class AlertConfig:
    """Uyarı konfigürasyonu."""
    cooldown_seconds: float = 10.0
    sound_enabled: bool = True
    levels: Dict[str, str] = field(default_factory=lambda: {
        "cell_phone": "CRITICAL",
        "cigarette": "CRITICAL",
        "seatbelt_missing": "WARNING",
        "drowsy": "CRITICAL",
    })


class AlertManager:
    """
    Algılanan ihlaller için akıllı uyarı sistemi.
    Aynı ihlal için cooldown süresi içinde tekrar uyarı üretmez.
    """

    # Türkçe uyarı mesajları
    ALERT_MESSAGES = {
        "cell_phone": "⚠️ TELEFON KULLANIMI TESPİT EDİLDİ!",
        "cigarette":  "🚬 SİGARA İÇME TESPİT EDİLDİ!",
        "seatbelt_missing": "🔴 EMNİYET KEMERİ TAKILMADI!",
        "drowsy": "😴 UYKU/YORGUNLUK TESPİT EDİLDİ!",
    }

    CLASS_NAMES = {0: "cell_phone", 1: "cigarette", 2: "seatbelt"}

    def __init__(self, config: Optional[AlertConfig] = None):
        self.config = config or AlertConfig()
        self._last_alert_time: Dict[str, float] = {}
        self._alert_history: List[Alert] = []
        self._alert_counter = 0
        self._lock = threading.Lock()

        # Seatbelt tracking
        self._seatbelt_visible = False
        self._seatbelt_last_seen = 0.0
        self._seatbelt_grace_period = 5.0  # 5 saniye boyunca kemer görünmezse uyar

    def process_detections(self, detections: list) -> List[Alert]:
        """
        Detection sonuçlarını işle ve gerekirse uyarı üret.

        Args:
            detections: [{"class_id": int, "class_name": str, "confidence": float, "bbox": [x1,y1,x2,y2]}, ...]

        Returns:
            Yeni oluşturulan uyarıların listesi
        """
        new_alerts = []
        now = time.time()

        # Seatbelt kontrolü
        seatbelt_detected = False

        for det in detections:
            class_id = det["class_id"]
            class_name = det["class_name"]
            confidence = det["confidence"]

            if class_name == "seatbelt":
                seatbelt_detected = True
                self._seatbelt_last_seen = now
                self._seatbelt_visible = True
                continue

            # Tehlikeli davranış (phone, cigarette)
            alert = self._maybe_create_alert(class_name, class_id, confidence, now)
            if alert:
                new_alerts.append(alert)

        # Kemer kontrolü: uzun süre görünmezse uyar
        if not seatbelt_detected:
            if self._seatbelt_visible and (now - self._seatbelt_last_seen > self._seatbelt_grace_period):
                self._seatbelt_visible = False
            if not self._seatbelt_visible and self._seatbelt_last_seen > 0:
                alert = self._maybe_create_alert("seatbelt_missing", 2, 0.0, now)
                if alert:
                    new_alerts.append(alert)

        # Ses çal
        if new_alerts and self.config.sound_enabled:
            # Uyku uyarısı için özel ses (daha yüksek, daha uzun)
            is_drowsy = any(a.class_name == "drowsy" for a in new_alerts)
            self._play_alert_sound(new_alerts[0].level, is_drowsy=is_drowsy)

        return new_alerts

    def _maybe_create_alert(self, class_name: str, class_id: int,
                             confidence: float, now: float) -> Optional[Alert]:
        """Cooldown kontrolü yaparak uyarı oluştur."""
        with self._lock:
            last_time = self._last_alert_time.get(class_name, 0)

            if now - last_time < self.config.cooldown_seconds:
                return None

            self._alert_counter += 1
            alert_id = f"ALERT-{self._alert_counter:05d}"
            level = self.config.levels.get(class_name, "WARNING")
            message = self.ALERT_MESSAGES.get(class_name, f"⚠️ {class_name} tespit edildi!")

            alert = Alert(
                alert_id=alert_id,
                class_name=class_name,
                class_id=class_id,
                level=level,
                confidence=confidence,
                timestamp=datetime.now().isoformat(),
                message=message,
            )

            self._last_alert_time[class_name] = now
            self._alert_history.append(alert)

            # Konsola yazdır
            icon = "🔴" if level == "CRITICAL" else "🟡"
            print(f"\n{icon} [{level}] {message} (güven: {confidence:.0%})")

            return alert

    def _play_alert_sound(self, level: str, is_drowsy: bool = False):
        """
        Uyarı sesi çal (arka planda).
        Uyku uyarısı: çok daha yüksek sesle, 3 kez tekrar (toplam ~3 saniye).
        Diğer uyarılar: standart kısa ses.
        """
        def _play():
            try:
                import subprocess
                import sys

                if sys.platform == "darwin":
                    if is_drowsy:
                        # ── UYKU UYARISI: yüksek sesli, uzun süren alarm ──
                        # Funk sesi 3 kez + en yüksek ses seviyesinde
                        for _ in range(3):
                            subprocess.Popen(
                                ["afplay", "-v", "10", "/System/Library/Sounds/Funk.aiff"],
                                stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL,
                            ).wait()
                            time.sleep(0.3)
                        # Ekstra bir Sosumi sesi daha (dikkat çekmek için)
                        subprocess.Popen(
                            ["afplay", "-v", "10", "/System/Library/Sounds/Sosumi.aiff"],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                        )
                    else:
                        # Normal uyarı sesi
                        sound = "Basso" if level == "CRITICAL" else "Ping"
                        subprocess.Popen(
                            ["afplay", "-v", "5", f"/System/Library/Sounds/{sound}.aiff"],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                        )
                elif sys.platform == "linux":
                    if is_drowsy:
                        for _ in range(3):
                            subprocess.Popen(
                                ["beep", "-f", "1500", "-l", "500"],
                                stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL,
                            ).wait()
                    else:
                        freq = 1000 if level == "CRITICAL" else 800
                        subprocess.Popen(
                            ["beep", "-f", str(freq), "-l", "300"],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                        )
            except Exception:
                pass  # Ses çalamazsa suskunca devam et

        # Sesi arka planda çal (ana thread'i bloklamadan)
        threading.Thread(target=_play, daemon=True).start()

    @property
    def history(self) -> List[dict]:
        """Tüm uyarı geçmişi (dict listesi olarak)."""
        with self._lock:
            return [
                {
                    "alert_id": a.alert_id,
                    "class_name": a.class_name,
                    "level": a.level,
                    "confidence": a.confidence,
                    "timestamp": a.timestamp,
                    "message": a.message,
                    "driver_name": a.driver_name,
                    "acknowledged": a.acknowledged,
                }
                for a in self._alert_history
            ]

    @property
    def recent_alerts(self) -> List[dict]:
        """Son 50 uyarı."""
        return self.history[-50:]

    @property
    def stats(self) -> dict:
        """Uyarı istatistikleri."""
        with self._lock:
            total = len(self._alert_history)
            by_class = {}
            for a in self._alert_history:
                by_class[a.class_name] = by_class.get(a.class_name, 0) + 1

            return {
                "total_alerts": total,
                "by_class": by_class,
                "seatbelt_status": "takılı" if self._seatbelt_visible else "takılı değil",
            }

    def clear_history(self):
        """Uyarı geçmişini temizle."""
        with self._lock:
            self._alert_history.clear()
            self._alert_counter = 0

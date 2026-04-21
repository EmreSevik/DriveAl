"""
DriverAlert AI — İhlal Veri Modeli
İhlal kayıtları için veri yapıları.
Performans: Batch kayıt — en fazla 30 saniyede bir diske yazar.
"""

import json
import os
import time
import threading
from datetime import datetime
from typing import List, Optional, Dict
from dataclasses import dataclass, field, asdict


@dataclass
class Violation:
    """Tek bir ihlal kaydı."""
    id: str
    violation_type: str        # cell_phone, cigarette, seatbelt_missing
    confidence: float
    timestamp: str
    driver_name: Optional[str] = None
    screenshot_path: Optional[str] = None
    level: str = "WARNING"     # WARNING, CRITICAL
    resolved: bool = False


class ViolationStore:
    """
    JSON tabanlı ihlal veritabanı.
    Performans: Batch kayıt — en fazla 30 saniyede bir diske yazar.
    """

    MAX_MEMORY = 500       # Bellekte en fazla bu kadar kayıt tut
    SAVE_INTERVAL = 30     # Saniyede bir diske yaz

    def __init__(self, db_path: str = "data/violations.json"):
        self.db_path = db_path
        self._violations: List[Violation] = []
        self._counter = 0
        self._lock = threading.Lock()
        self._dirty = False
        self._last_save = time.time()

        # Dizini oluştur
        os.makedirs(os.path.dirname(db_path), exist_ok=True)

        # Varolan verileri yükle
        self._load()

        # Arka plan kayıt thread'i
        self._save_thread = threading.Thread(target=self._auto_save_loop, daemon=True)
        self._save_thread.start()

    def _load(self):
        """JSON dosyasından verileri yükle."""
        if os.path.exists(self.db_path):
            try:
                with open(self.db_path, "r") as f:
                    data = json.load(f)
                all_violations = data.get("violations", [])
                self._counter = data.get("counter", len(all_violations))
                # Bellekte sadece son MAX_MEMORY kaydı tut
                recent = all_violations[-self.MAX_MEMORY:]
                self._violations = [Violation(**v) for v in recent]
                print(f"📂 {len(all_violations)} ihlal ({len(self._violations)} bellekte)")
            except (json.JSONDecodeError, TypeError):
                self._violations = []

    def _save(self):
        """Verileri JSON dosyasına kaydet."""
        data = {
            "counter": self._counter,
            "violations": [asdict(v) for v in self._violations],
            "last_updated": datetime.now().isoformat(),
        }
        try:
            with open(self.db_path, "w") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            self._dirty = False
            self._last_save = time.time()
        except Exception:
            pass

    def _auto_save_loop(self):
        """Arka planda periyodik kayıt."""
        while True:
            time.sleep(self.SAVE_INTERVAL)
            if self._dirty:
                with self._lock:
                    self._save()

    def add(self, violation_type: str, confidence: float,
            level: str = "WARNING", driver_name: str = None,
            screenshot_path: str = None) -> Violation:
        """Yeni ihlal kaydı ekle (diske hemen yazmaz — batch)."""
        with self._lock:
            self._counter += 1
            violation = Violation(
                id=f"VIO-{self._counter:05d}",
                violation_type=violation_type,
                confidence=confidence,
                timestamp=datetime.now().isoformat(),
                driver_name=driver_name,
                screenshot_path=screenshot_path,
                level=level,
            )
            self._violations.append(violation)

            # Bellek sınırı
            if len(self._violations) > self.MAX_MEMORY:
                self._violations = self._violations[-self.MAX_MEMORY:]

            self._dirty = True
            return violation

    def get_all(self, limit: int = 100) -> List[dict]:
        """Tüm ihlalleri döndür (son N adet)."""
        with self._lock:
            return [asdict(v) for v in self._violations[-limit:]][::-1]

    def get_stats(self) -> Dict:
        """İhlal istatistikleri."""
        with self._lock:
            total = self._counter
            by_type: Dict[str, int] = {}
            today_count = 0
            today = datetime.now().date().isoformat()

            for v in self._violations:
                by_type[v.violation_type] = by_type.get(v.violation_type, 0) + 1
                if v.timestamp.startswith(today):
                    today_count += 1

            return {
                "total": total,
                "today": today_count,
                "by_type": by_type,
            }

    def flush(self):
        """Değişiklikleri hemen diske yaz."""
        with self._lock:
            if self._dirty:
                self._save()

    def clear(self):
        """Tüm kayıtları sil."""
        with self._lock:
            self._violations.clear()
            self._counter = 0
            self._save()

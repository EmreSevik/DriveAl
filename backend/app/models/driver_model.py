"""
DriverAlert AI — Sürücü Yönetim Modeli
Sürücü kayıt, fotoğraf yönetimi ve ihlal ilişkilendirme.
"""

import json
import os
import uuid
import hashlib
import shutil
import threading
from datetime import datetime
from typing import List, Optional, Dict
from dataclasses import dataclass, asdict, field


@dataclass
class Warning:
    """Sürücüye gönderilen uyarı kaydı."""
    id: str
    message: str
    sent_by: str = "Admin"
    timestamp: str = ""
    read: bool = False


@dataclass
class Driver:
    """Tek bir sürücü kaydı."""
    id: str
    first_name: str
    last_name: str
    employee_id: str = ""
    phone: str = ""
    photo_path: Optional[str] = None
    created_at: str = ""
    is_active: bool = True
    status: str = "active"  # active, suspended, on_leave
    total_violations: int = 0
    last_violation: Optional[str] = None
    safety_score: int = 100  # 0-100 arası
    warnings: List[dict] = field(default_factory=list)
    total_warnings: int = 0


class DriverStore:
    """
    JSON tabanlı sürücü veritabanı.
    Fotoğraflar face_db/photos/ dizininde saklanır.
    """

    PHOTOS_DIR = "face_db/photos"
    DB_PATH = "data/drivers.json"

    def __init__(self):
        self._drivers: Dict[str, Driver] = {}
        self._active_driver_id: Optional[str] = None
        self._lock = threading.Lock()

        os.makedirs(self.PHOTOS_DIR, exist_ok=True)
        os.makedirs(os.path.dirname(self.DB_PATH), exist_ok=True)
        self._load()

    def _load(self):
        """JSON'dan yükle."""
        if os.path.exists(self.DB_PATH):
            try:
                with open(self.DB_PATH, "r") as f:
                    data = json.load(f)
                for d in data.get("drivers", []):
                    driver = Driver(**d)
                    self._drivers[driver.id] = driver
                self._active_driver_id = data.get("active_driver_id")
                print(f"📂 {len(self._drivers)} sürücü kaydı yüklendi")
            except (json.JSONDecodeError, TypeError) as e:
                print(f"⚠️ Sürücü veritabanı okuma hatası: {e}")

    def _save(self):
        """JSON'a kaydet."""
        data = {
            "drivers": [asdict(d) for d in self._drivers.values()],
            "active_driver_id": self._active_driver_id,
            "last_updated": datetime.now().isoformat(),
        }
        with open(self.DB_PATH, "w") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    def add_driver(self, first_name: str, last_name: str,
                   employee_id: str = "", phone: str = "",
                   photo_data: bytes = None, photo_filename: str = None) -> Driver:
        """Yeni sürücü ekle."""
        with self._lock:
            driver_id = str(uuid.uuid4())[:8].upper()

            # Fotoğraf kaydet
            photo_path = None
            if photo_data and photo_filename:
                ext = os.path.splitext(photo_filename)[1] or ".jpg"
                photo_name = f"{driver_id}{ext}"
                photo_path = os.path.join(self.PHOTOS_DIR, photo_name)
                with open(photo_path, "wb") as f:
                    f.write(photo_data)

            driver = Driver(
                id=driver_id,
                first_name=first_name,
                last_name=last_name,
                employee_id=employee_id,
                phone=phone,
                photo_path=photo_path,
                created_at=datetime.now().isoformat(),
            )

            self._drivers[driver_id] = driver
            self._save()
            print(f"✅ Sürücü eklendi: {first_name} {last_name} (ID: {driver_id})")
            return driver

    def get_driver(self, driver_id: str) -> Optional[Driver]:
        return self._drivers.get(driver_id)

    def get_all_drivers(self) -> List[dict]:
        with self._lock:
            return [asdict(d) for d in sorted(
                self._drivers.values(),
                key=lambda x: x.created_at,
                reverse=True
            )]

    def update_driver(self, driver_id: str, **kwargs) -> Optional[Driver]:
        with self._lock:
            driver = self._drivers.get(driver_id)
            if not driver:
                return None
            for key, value in kwargs.items():
                if hasattr(driver, key) and key != "id":
                    setattr(driver, key, value)
            self._save()
            return driver

    def delete_driver(self, driver_id: str) -> bool:
        with self._lock:
            driver = self._drivers.get(driver_id)
            if not driver:
                return False
            # Fotoğrafı sil
            if driver.photo_path and os.path.exists(driver.photo_path):
                os.remove(driver.photo_path)
            del self._drivers[driver_id]
            if self._active_driver_id == driver_id:
                self._active_driver_id = None
            self._save()
            return True

    def set_active_driver(self, driver_id: Optional[str]):
        """Aktif sürücüyü ayarla."""
        with self._lock:
            if driver_id and driver_id not in self._drivers:
                return False
            self._active_driver_id = driver_id
            self._save()
            return True

    @property
    def active_driver(self) -> Optional[Driver]:
        if self._active_driver_id:
            return self._drivers.get(self._active_driver_id)
        return None

    @property
    def active_driver_name(self) -> str:
        d = self.active_driver
        return f"{d.first_name} {d.last_name}" if d else "Bilinmeyen"

    def record_violation(self, driver_id: str = None, level: str = "CRITICAL"):
        """Sürücüye ihlal kaydet ve güvenlik skorunu güncelle."""
        did = driver_id or self._active_driver_id
        if did and did in self._drivers:
            self._drivers[did].total_violations += 1
            self._drivers[did].last_violation = datetime.now().isoformat()
            # Güvenlik skorunu düşür — CRITICAL: 0.5 puan, WARNING: 0.2 puan
            deduction = 0.5 if level == "CRITICAL" else 0.2
            new_score = self._drivers[did].safety_score - deduction
            self._drivers[did].safety_score = round(max(0, new_score), 1)
            self._save()

    def add_warning(self, driver_id: str, message: str, sent_by: str = "Admin") -> Optional[dict]:
        """Sürücüye uyarı ekle."""
        with self._lock:
            driver = self._drivers.get(driver_id)
            if not driver:
                return None
            warning = {
                "id": f"WRN-{uuid.uuid4().hex[:6].upper()}",
                "message": message,
                "sent_by": sent_by,
                "timestamp": datetime.now().isoformat(),
                "read": False,
            }
            driver.warnings.append(warning)
            driver.total_warnings += 1
            # Uyarı da güvenlik skorunu biraz düşürsün
            driver.safety_score = max(0, driver.safety_score - 2)
            self._save()
            return warning

    def get_driver_warnings(self, driver_id: str) -> List[dict]:
        """Sürücünün uyarılarını getir."""
        driver = self._drivers.get(driver_id)
        if driver:
            return list(reversed(driver.warnings[-50:]))
        return []

    def mark_warnings_read(self, driver_id: str):
        """Sürücünün okunmamış uyarılarını okundu yap."""
        with self._lock:
            driver = self._drivers.get(driver_id)
            if driver:
                for w in driver.warnings:
                    w["read"] = True
                self._save()

    def suspend_driver(self, driver_id: str) -> bool:
        """Sürücüyü askıya al."""
        with self._lock:
            driver = self._drivers.get(driver_id)
            if not driver:
                return False
            driver.status = "suspended"
            driver.is_active = False
            self._save()
            return True

    def reactivate_driver(self, driver_id: str) -> bool:
        """Askıya alınmış sürücüyü aktifleştir."""
        with self._lock:
            driver = self._drivers.get(driver_id)
            if not driver:
                return False
            driver.status = "active"
            driver.is_active = True
            self._save()
            return True

    def get_driver_stats(self, driver_id: str) -> Optional[dict]:
        """Tek sürücünün istatistikleri."""
        driver = self._drivers.get(driver_id)
        if not driver:
            return None
        unread_warnings = sum(1 for w in driver.warnings if not w.get("read", False))
        return {
            "id": driver.id,
            "name": f"{driver.first_name} {driver.last_name}",
            "status": driver.status,
            "safety_score": driver.safety_score,
            "total_violations": driver.total_violations,
            "total_warnings": driver.total_warnings,
            "unread_warnings": unread_warnings,
            "last_violation": driver.last_violation,
        }

    def get_stats(self) -> dict:
        with self._lock:
            total = len(self._drivers)
            active = sum(1 for d in self._drivers.values() if d.status == "active")
            suspended = sum(1 for d in self._drivers.values() if d.status == "suspended")
            total_violations = sum(d.total_violations for d in self._drivers.values())
            avg_safety = (
                round(sum(d.safety_score for d in self._drivers.values()) / total)
                if total > 0 else 100
            )
            return {
                "total_drivers": total,
                "active_drivers": active,
                "suspended_drivers": suspended,
                "total_violations": total_violations,
                "avg_safety_score": avg_safety,
                "current_driver": self.active_driver_name,
                "current_driver_id": self._active_driver_id,
            }

    def authenticate_driver(self, employee_id: str, phone: str) -> Optional[Driver]:
        """Sürücüyü personel no + telefon ile doğrula."""
        for driver in self._drivers.values():
            if driver.employee_id == employee_id and driver.phone == phone:
                if driver.status == "suspended":
                    return None  # Askıya alınmış sürücü giriş yapamaz
                return driver
        return None


# ═══════════════════════════════════
#  ADMIN KULLANICI YÖNETİMİ
# ═══════════════════════════════════

class AdminStore:
    """Basit admin kullanıcı yönetimi."""

    DB_PATH = "data/admins.json"

    def __init__(self):
        self._admins: Dict[str, dict] = {}
        self._lock = threading.Lock()
        os.makedirs(os.path.dirname(self.DB_PATH), exist_ok=True)
        self._load()

    def _load(self):
        if os.path.exists(self.DB_PATH):
            try:
                with open(self.DB_PATH, "r") as f:
                    data = json.load(f)
                self._admins = {a["username"]: a for a in data.get("admins", [])}
            except (json.JSONDecodeError, TypeError):
                self._admins = {}

        # Varsayılan admin yoksa ekle
        if not self._admins:
            self._admins["admin"] = {
                "username": "admin",
                "password_hash": hashlib.sha256("admin123".encode()).hexdigest(),
                "name": "Sistem Yöneticisi",
                "role": "admin",
                "created_at": datetime.now().isoformat(),
            }
            self._save()
            print("✅ Varsayılan admin hesabı oluşturuldu (admin / admin123)")

    def _save(self):
        data = {
            "admins": list(self._admins.values()),
            "last_updated": datetime.now().isoformat(),
        }
        with open(self.DB_PATH, "w") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    def authenticate(self, username: str, password: str) -> Optional[dict]:
        """Admin kullanıcıyı doğrula."""
        admin = self._admins.get(username)
        if admin:
            pw_hash = hashlib.sha256(password.encode()).hexdigest()
            if admin["password_hash"] == pw_hash:
                return {
                    "username": admin["username"],
                    "name": admin["name"],
                    "role": admin["role"],
                }
        return None

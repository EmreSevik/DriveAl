"""
DriverAlert AI — Yüz Tanıma Modülü (Lock-in)
Sürücüyü bir kez tanıdığında kilitler ve tekrar tanıma yapmaz.
Arka plan thread'inde çalışarak ana döngüyü bloklamaz.
"""

import os
import json
import pickle
import time
import cv2
import threading
import numpy as np
from pathlib import Path
from typing import Optional, Dict, List, Tuple
from dataclasses import dataclass


@dataclass
class FaceMatch:
    """Yüz eşleşme sonucu."""
    recognized: bool
    driver_name: str = "Unknown Driver"
    driver_id: str = ""
    employee_id: str = ""
    confidence: float = 0.0
    face_location: Tuple[int, int, int, int] = (0, 0, 0, 0)  # top, right, bottom, left


class FaceRecognizer:
    """
    Kayıtlı sürücü yüzlerini tanıma sistemi.
    LOCK-IN: Sürücü tanındığında thread durur, sonuç sabitlenir.
    """

    ENCODINGS_DIR = "face_db/encodings"
    PHOTOS_DIR = "face_db/photos"
    DRIVERS_DB = "data/drivers.json"
    CACHE_FILE = "face_db/encodings/face_cache.pkl"

    FRAME_SCALE = 0.25
    TOLERANCE = 0.5
    LOCK_IN_CONFIDENCE = 0.45  # Bu güvenin üzerinde tanınırsa kilitle

    def __init__(self):
        self._face_recognition = None
        self._known_encodings: List[np.ndarray] = []
        self._known_names: List[str] = []
        self._known_ids: List[str] = []
        self._known_emp_ids: List[str] = []
        self._last_result: Optional[FaceMatch] = None
        self._available = False

        # Lock-in durumu
        self._locked_in = False  # Sürücü tanındı mı?
        self._locked_result: Optional[FaceMatch] = None

        # Thread
        self._lock = threading.Lock()
        self._worker_thread: Optional[threading.Thread] = None
        self._pending_frame: Optional[np.ndarray] = None
        self._running = True

        os.makedirs(self.ENCODINGS_DIR, exist_ok=True)
        self._initialize()

    def _initialize(self):
        try:
            import face_recognition
            self._face_recognition = face_recognition
            self._available = True
            print("✅ Yüz tanıma modülü yüklendi (lock-in modu)")
        except ImportError:
            print("⚠️ face_recognition bulunamadı — devre dışı")
            self._available = False
            return

        self._load_or_build_encodings()

        # Worker thread
        self._worker_thread = threading.Thread(target=self._worker_loop, daemon=True)
        self._worker_thread.start()

    def _worker_loop(self):
        """Arka plan worker — sürücü tanındığında DURUR."""
        while self._running:
            # Zaten kilitlenmiş mi?
            if self._locked_in:
                time.sleep(1.0)  # Tanındı, artık çalışmaya gerek yok
                continue

            frame = None
            with self._lock:
                if self._pending_frame is not None:
                    frame = self._pending_frame
                    self._pending_frame = None

            if frame is not None:
                result = self._do_recognition(frame)
                with self._lock:
                    self._last_result = result

                    # LOCK-IN: Tanınan sürücüyü kilitle
                    if result and result.recognized and result.confidence >= self.LOCK_IN_CONFIDENCE:
                        self._locked_in = True
                        self._locked_result = result
                        print(f"🔒 Sürücü kilitlendi: {result.driver_name} "
                              f"(ID: {result.employee_id or result.driver_id}, "
                              f"güven: {result.confidence:.0%})")
            else:
                time.sleep(0.05)

    def _do_recognition(self, frame: np.ndarray) -> Optional[FaceMatch]:
        """Asıl yüz tanıma işlemi."""
        fr = self._face_recognition

        small = cv2.resize(frame, (0, 0), fx=self.FRAME_SCALE, fy=self.FRAME_SCALE)
        rgb_small = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)

        face_locations = fr.face_locations(rgb_small, model="hog")
        if not face_locations:
            return None

        face_encodings = fr.face_encodings(rgb_small, face_locations)
        if not face_encodings:
            return None

        top, right, bottom, left = face_locations[0]
        scale = 1.0 / self.FRAME_SCALE
        top, right = int(top * scale), int(right * scale)
        bottom, left = int(bottom * scale), int(left * scale)

        if len(self._known_encodings) > 0:
            distances = fr.face_distance(self._known_encodings, face_encodings[0])
            matches = fr.compare_faces(self._known_encodings, face_encodings[0],
                                       tolerance=self.TOLERANCE)
            best_idx = int(np.argmin(distances)) if len(distances) > 0 else -1

            if best_idx >= 0 and matches[best_idx]:
                return FaceMatch(
                    recognized=True,
                    driver_name=self._known_names[best_idx],
                    driver_id=self._known_ids[best_idx],
                    employee_id=self._known_emp_ids[best_idx],
                    confidence=1.0 - float(distances[best_idx]),
                    face_location=(top, right, bottom, left),
                )

        return FaceMatch(recognized=False, face_location=(top, right, bottom, left))

    def process_frame(self, frame: np.ndarray) -> Optional[FaceMatch]:
        """Frame'i thread'e gönder (kilitlenmişse hiçbir şey yapmaz)."""
        if not self._available:
            return None

        # Kilitliyse direkt kilitlenen sonucu döndür
        if self._locked_in:
            return self._locked_result

        with self._lock:
            self._pending_frame = frame
        return self._last_result

    def draw_face_overlay(self, frame: np.ndarray) -> np.ndarray:
        """Yüz tanıma sonucunu frame üzerine çiz."""
        with self._lock:
            result = self._locked_result if self._locked_in else self._last_result

        if result is None:
            return frame

        top, right, bottom, left = result.face_location
        if top == 0 and right == 0:
            return frame

        h, w = frame.shape[:2]

        if result.recognized:
            name_text = result.driver_name
            id_text = f"ID: {result.employee_id or result.driver_id}"
                
            # Sürücü tanındıysa: yüze kutu ÇİZME. Sol alta belirgin HUD ekle.
            start_x = 10
            start_y = h - 140
            box_width = 320
            
            overlay = frame.copy()
            cv2.rectangle(overlay, (start_x, start_y), (start_x + box_width, start_y + 65), (0, 40, 0), -1)
            cv2.addWeighted(overlay, 0.7, frame, 0.3, 0, frame)
            
            # Çerçeve
            cv2.rectangle(frame, (start_x, start_y), (start_x + box_width, start_y + 65), (0, 200, 0), 2)
            
            # Yazılar
            cv2.putText(frame, name_text.upper(), (start_x + 15, start_y + 30),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
            cv2.putText(frame, id_text, (start_x + 15, start_y + 55),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (180, 255, 180), 1)
            
            return frame

        else:
            color = (0, 0, 255)
            name_text = "Unknown Driver"
            id_text = "Tanimsiz Surucu"

            # Yüz karesi
            cv2.rectangle(frame, (left, top), (right, bottom), color, 2)

            cl = min(right - left, bottom - top) // 4
            for (sx, sy, ex, ey) in [
                (left, top, left+cl, top), (left, top, left, top+cl),
                (right, top, right-cl, top), (right, top, right, top+cl),
                (left, bottom, left+cl, bottom), (left, bottom, left, bottom-cl),
                (right, bottom, right-cl, bottom), (right, bottom, right, bottom-cl),
            ]:
                cv2.line(frame, (sx, sy), (ex, ey), color, 3)

            (nw, nh), _ = cv2.getTextSize(name_text, cv2.FONT_HERSHEY_SIMPLEX, 0.65, 2)
            (iw, ih), _ = cv2.getTextSize(id_text, cv2.FONT_HERSHEY_SIMPLEX, 0.50, 1)
            lw = max(nw, iw) + 16
            lh = nh + ih + 22
            lx = left
            ly = top - lh - 5
            if ly < 0:
                ly = bottom + 5

            bg_color = (0, 0, 60)
            txt2_color = (180, 180, 255)

            overlay = frame.copy()
            cv2.rectangle(overlay, (lx, ly), (lx + lw, ly + lh), bg_color, -1)
            cv2.addWeighted(overlay, 0.7, frame, 0.3, 0, frame)
            cv2.rectangle(frame, (lx, ly), (lx + lw, ly + lh), color, 2)

            cv2.putText(frame, name_text, (lx + 8, ly + nh + 6),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2)
            cv2.putText(frame, id_text, (lx + 8, ly + nh + ih + 16),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.50, txt2_color, 1)

            return frame

    def unlock(self):
        """Kilidi aç — yeniden tanıma başlat (sürücü değiştiğinde)."""
        with self._lock:
            self._locked_in = False
            self._locked_result = None
            self._last_result = None
        print("🔓 Sürücü kilidi açıldı — yeniden tanıma başlıyor")

    # ═══ Encoding İşlemleri ═══

    def _load_drivers_db(self) -> Dict:
        if not os.path.exists(self.DRIVERS_DB):
            return {}
        try:
            with open(self.DRIVERS_DB, "r") as f:
                data = json.load(f)
            return {d["id"]: d for d in data.get("drivers", [])}
        except (json.JSONDecodeError, KeyError):
            return {}

    def _load_or_build_encodings(self):
        if os.path.exists(self.CACHE_FILE):
            try:
                with open(self.CACHE_FILE, "rb") as f:
                    cache = pickle.load(f)
                photos_mtime = self._get_photos_mtime()
                if cache.get("mtime", 0) >= photos_mtime:
                    self._known_encodings = cache["encodings"]
                    self._known_names = cache["names"]
                    self._known_ids = cache["ids"]
                    self._known_emp_ids = cache.get("emp_ids", [""] * len(cache["ids"]))
                    print(f"📂 Cache yüklendi ({len(self._known_encodings)} sürücü)")
                    return
            except (pickle.UnpicklingError, KeyError, EOFError):
                pass
        self._build_encodings()

    def _get_photos_mtime(self) -> float:
        if not os.path.exists(self.PHOTOS_DIR):
            return 0
        return max((os.path.getmtime(os.path.join(self.PHOTOS_DIR, f))
                    for f in os.listdir(self.PHOTOS_DIR)
                    if os.path.isfile(os.path.join(self.PHOTOS_DIR, f))), default=0)

    def _build_encodings(self):
        if not self._available:
            return
        fr = self._face_recognition
        drivers = self._load_drivers_db()
        self._known_encodings, self._known_names = [], []
        self._known_ids, self._known_emp_ids = [], []

        if not os.path.exists(self.PHOTOS_DIR):
            return

        for pf in os.listdir(self.PHOTOS_DIR):
            if not pf.lower().endswith(('.jpg', '.jpeg', '.png', '.webp')):
                continue
            pp = os.path.join(self.PHOTOS_DIR, pf)
            did = os.path.splitext(pf)[0]
            try:
                image = fr.load_image_file(pp)
                encs = fr.face_encodings(image)
                if encs:
                    self._known_encodings.append(encs[0])
                    info = drivers.get(did, {})
                    name = f"{info.get('first_name', '').strip()} {info.get('last_name', '').strip()}".strip() or did
                    self._known_names.append(name)
                    self._known_ids.append(did)
                    self._known_emp_ids.append(info.get("employee_id", ""))
                    print(f"  ✅ {name} (ID: {did})")
            except Exception as e:
                print(f"  ❌ {pf}: {e}")

        self._save_cache()
        print(f"🧠 {len(self._known_encodings)} sürücü encoding hazır")

    def _save_cache(self):
        try:
            with open(self.CACHE_FILE, "wb") as f:
                pickle.dump({
                    "encodings": self._known_encodings,
                    "names": self._known_names,
                    "ids": self._known_ids,
                    "emp_ids": self._known_emp_ids,
                    "mtime": time.time(),
                }, f)
        except Exception:
            pass

    def reload_encodings(self):
        self._build_encodings()

    def stop(self):
        self._running = False

    @property
    def is_available(self) -> bool:
        return self._available

    @property
    def is_locked(self) -> bool:
        return self._locked_in

    @property
    def last_result(self) -> Optional[FaceMatch]:
        with self._lock:
            return self._locked_result if self._locked_in else self._last_result

    @property
    def known_driver_count(self) -> int:
        return len(self._known_encodings)

"""
DriverAlert AI — Video Akışı Yönetimi
Thread-based asenkron frame okuma ile webcam/video/RTSP kaynakları.
"""

import cv2
import time
import threading
from typing import Optional


class VideoStream:
    """
    Thread-based video stream.
    Kamerayı ayrı bir thread'de okuyarak ana thread'i bloklamaz.
    """

    def __init__(self, source=0, width: int = 1280, height: int = 720):
        """
        Args:
            source: 0=webcam, dosya yolu veya RTSP URL
            width: İstenen çözünürlük genişliği
            height: İstenen çözünürlük yüksekliği
        """
        self.source = source
        self.width = width
        self.height = height

        self.cap: Optional[cv2.VideoCapture] = None
        self.frame = None
        self.ret = False
        self.running = False
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

        # FPS hesaplama
        self._fps_start = time.time()
        self._fps_count = 0
        self._fps = 0.0

    def start(self) -> "VideoStream":
        """Video akışını başlat."""
        self.cap = cv2.VideoCapture(self.source)

        if not self.cap.isOpened():
            raise RuntimeError(f"Video kaynağı açılamadı: {self.source}")

        # Çözünürlük ayarla (webcam için)
        if isinstance(self.source, int):
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)

        # İlk frame'i oku
        self.ret, self.frame = self.cap.read()
        if not self.ret:
            raise RuntimeError("İlk frame okunamadı")

        self.running = True
        self._thread = threading.Thread(target=self._update, daemon=True)
        self._thread.start()

        actual_w = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        actual_h = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        print(f"📹 Video akışı başladı: {actual_w}x{actual_h} | Kaynak: {self.source}")

        return self

    def _update(self):
        """Arka planda frame okuma (thread)."""
        while self.running:
            ret, frame = self.cap.read()
            if not ret:
                # Video dosyası bittiyse başa sar
                if not isinstance(self.source, int):
                    self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    continue
                else:
                    self.running = False
                    break

            with self._lock:
                self.ret = ret
                self.frame = frame

            # FPS hesapla
            self._fps_count += 1
            elapsed = time.time() - self._fps_start
            if elapsed >= 1.0:
                self._fps = self._fps_count / elapsed
                self._fps_count = 0
                self._fps_start = time.time()

    def read(self):
        """
        Son frame'i oku.
        Returns:
            tuple: (ret, frame) — OpenCV formatında
        """
        with self._lock:
            return self.ret, self.frame.copy() if self.frame is not None else None

    @property
    def fps(self) -> float:
        """Anlık FPS değeri."""
        return round(self._fps, 1)

    @property
    def is_opened(self) -> bool:
        """Video kaynağı açık mı?"""
        return self.cap is not None and self.cap.isOpened() and self.running

    def stop(self):
        """Video akışını durdur ve kaynakları serbest bırak."""
        self.running = False
        if self._thread is not None:
            self._thread.join(timeout=3.0)
        if self.cap is not None:
            self.cap.release()
        print("📹 Video akışı durduruldu")

    def __del__(self):
        self.stop()

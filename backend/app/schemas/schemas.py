"""
DriverAlert AI — Pydantic Şemaları
API request/response şemaları.
"""

from pydantic import BaseModel
from typing import Optional, List, Dict
from datetime import datetime


# ═══════════════════════════════════
#  REQUEST ŞEMALARI
# ═══════════════════════════════════

class DetectionStartRequest(BaseModel):
    """Algılama başlatma isteği."""
    source: str = "0"  # "0"=webcam, dosya yolu veya RTSP
    confidence: float = 0.45
    show_window: bool = False  # API modunda pencere gösterme


class DriverRegisterRequest(BaseModel):
    """Yeni sürücü kayıt isteği."""
    name: str
    employee_id: Optional[str] = None


# ═══════════════════════════════════
#  RESPONSE ŞEMALARI
# ═══════════════════════════════════

class DetectionInfo(BaseModel):
    """Tek bir algılama bilgisi."""
    class_id: int
    class_name: str
    confidence: float
    bbox: List[float]


class StatusResponse(BaseModel):
    """Sistem durum yanıtı."""
    running: bool
    fps: float
    frame_count: int
    current_detections: List[DetectionInfo] = []
    alert_stats: Dict = {}
    uptime_seconds: float = 0


class ViolationResponse(BaseModel):
    """İhlal kaydı yanıtı."""
    id: str
    violation_type: str
    confidence: float
    timestamp: str
    driver_name: Optional[str] = None
    level: str
    resolved: bool = False


class ViolationListResponse(BaseModel):
    """İhlal listesi yanıtı."""
    violations: List[ViolationResponse]
    stats: Dict


class AlertResponse(BaseModel):
    """Uyarı yanıtı."""
    alert_id: str
    class_name: str
    level: str
    confidence: float
    timestamp: str
    message: str


class MessageResponse(BaseModel):
    """Genel mesaj yanıtı."""
    success: bool
    message: str

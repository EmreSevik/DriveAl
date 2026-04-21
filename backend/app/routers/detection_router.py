"""
DriverAlert AI — API Router
Tüm API endpointleri burada tanımlanır.
"""

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from backend.app.schemas.schemas import (
    DetectionStartRequest,
    StatusResponse,
    MessageResponse,
    ViolationListResponse,
)
from backend.app.services.detection_service import DetectionService


router = APIRouter(prefix="/api", tags=["detection"])

# Global detection servisi
detection_service = DetectionService()


# ═══════════════════════════════════
#  ALGILAMA KONTROL
# ═══════════════════════════════════

@router.post("/detection/start", response_model=MessageResponse)
async def start_detection(request: DetectionStartRequest):
    """Algılamayı başlat."""
    result = detection_service.start_detection(
        source=request.source,
        confidence=request.confidence,
        show_window=request.show_window,
    )
    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["message"])
    return result


@router.post("/detection/stop", response_model=MessageResponse)
async def stop_detection():
    """Algılamayı durdur."""
    result = detection_service.stop_detection()
    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["message"])
    return result


@router.get("/detection/status")
async def get_status():
    """Anlık algılama durumunu döndür."""
    return detection_service.get_status()


# ═══════════════════════════════════
#  VİDEO STREAM
# ═══════════════════════════════════

@router.get("/detection/stream")
async def video_stream():
    """
    MJPEG canlı video akışı.
    Admin panelinde <img> etiketinde kullanılır.
    """
    if not detection_service.detector or not detection_service.detector.running:
        raise HTTPException(status_code=503, detail="Algılama çalışmıyor")

    return StreamingResponse(
        detection_service.generate_mjpeg_stream(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


# ═══════════════════════════════════
#  İHLAL GEÇMİŞİ
# ═══════════════════════════════════

@router.get("/violations")
async def get_violations(limit: int = 100):
    """İhlal geçmişini döndür."""
    return detection_service.get_violations(limit)


@router.delete("/violations", response_model=MessageResponse)
async def clear_violations():
    """İhlal geçmişini temizle."""
    detection_service.violation_store.clear()
    return {"success": True, "message": "İhlal geçmişi temizlendi"}


# ═══════════════════════════════════
#  UYARILAR
# ═══════════════════════════════════

@router.get("/alerts")
async def get_alerts():
    """Son uyarıları döndür."""
    return detection_service.get_alerts()

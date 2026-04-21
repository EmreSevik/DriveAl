"""
DriverAlert AI — Admin Yönetim Router
Admin dashboard için özel endpoint'ler.
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional
from backend.app.routers.driver_router import driver_store
from backend.app.services.detection_service import DetectionService


router = APIRouter(prefix="/api/admin", tags=["admin"])


class WarnDriverRequest(BaseModel):
    message: str


class UpdateDriverRequest(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    employee_id: Optional[str] = None
    phone: Optional[str] = None


# ═══════════════════════════════════
#  DASHBOARD İSTATİSTİKLERİ
# ═══════════════════════════════════

@router.get("/dashboard")
async def get_dashboard():
    """Admin dashboard için toplam istatistikler."""
    stats = driver_store.get_stats()
    drivers = driver_store.get_all_drivers()

    # Her sürücünün kısa özet bilgisi
    driver_summaries = []
    for d in drivers:
        summary = {
            "id": d["id"],
            "name": f"{d['first_name']} {d['last_name']}",
            "employee_id": d.get("employee_id", ""),
            "status": d.get("status", "active"),
            "safety_score": d.get("safety_score", 100),
            "total_violations": d.get("total_violations", 0),
            "total_warnings": d.get("total_warnings", 0),
            "photo_path": d.get("photo_path"),
            "last_violation": d.get("last_violation"),
        }
        driver_summaries.append(summary)

    return {
        "stats": stats,
        "drivers": driver_summaries,
    }


@router.get("/stats")
async def get_system_stats():
    """Genel sistem istatistikleri."""
    stats = driver_store.get_stats()
    return stats


# ═══════════════════════════════════
#  SÜRÜCÜ YÖNETİMİ
# ═══════════════════════════════════

@router.post("/drivers/{driver_id}/warn")
async def warn_driver(driver_id: str, request: WarnDriverRequest):
    """Sürücüye uyarı gönder."""
    warning = driver_store.add_warning(driver_id, request.message)
    if not warning:
        raise HTTPException(status_code=404, detail="Sürücü bulunamadı")
    return {
        "success": True,
        "message": "Uyarı başarıyla gönderildi",
        "warning": warning,
    }


@router.post("/drivers/{driver_id}/suspend")
async def suspend_driver(driver_id: str):
    """Sürücüyü askıya al."""
    if driver_store.suspend_driver(driver_id):
        return {"success": True, "message": "Sürücü askıya alındı"}
    raise HTTPException(status_code=404, detail="Sürücü bulunamadı")


@router.post("/drivers/{driver_id}/activate")
async def activate_driver(driver_id: str):
    """Sürücüyü tekrar aktifleştir."""
    if driver_store.reactivate_driver(driver_id):
        return {"success": True, "message": "Sürücü aktifleştirildi"}
    raise HTTPException(status_code=404, detail="Sürücü bulunamadı")


@router.put("/drivers/{driver_id}")
async def update_driver(driver_id: str, request: UpdateDriverRequest):
    """Sürücü bilgilerini güncelle."""
    updates = {k: v for k, v in request.dict().items() if v is not None}
    if not updates:
        raise HTTPException(status_code=400, detail="Güncellenecek alan yok")

    driver = driver_store.update_driver(driver_id, **updates)
    if not driver:
        raise HTTPException(status_code=404, detail="Sürücü bulunamadı")
    return {
        "success": True,
        "message": "Sürücü bilgileri güncellendi",
    }


@router.get("/drivers/{driver_id}/warnings")
async def get_driver_warnings(driver_id: str):
    """Sürücünün uyarı geçmişi."""
    driver = driver_store.get_driver(driver_id)
    if not driver:
        raise HTTPException(status_code=404, detail="Sürücü bulunamadı")
    return {
        "warnings": driver_store.get_driver_warnings(driver_id),
        "total": driver.total_warnings,
    }


@router.get("/drivers/{driver_id}/stats")
async def get_driver_stats(driver_id: str):
    """Sürücü istatistikleri."""
    stats = driver_store.get_driver_stats(driver_id)
    if not stats:
        raise HTTPException(status_code=404, detail="Sürücü bulunamadı")
    return stats


@router.get("/drivers/{driver_id}/violations")
async def get_driver_violations(driver_id: str):
    """Sürücünün ihlal geçmişi."""
    driver = driver_store.get_driver(driver_id)
    if not driver:
        raise HTTPException(status_code=404, detail="Sürücü bulunamadı")

    from backend.app.routers.detection_router import detection_service
    driver_name = f"{driver.first_name} {driver.last_name}"

    # Tüm ihlallerden bu sürücüye ait olanları filtrele
    all_violations = detection_service.violation_store.get_all(limit=500)
    driver_violations = [
        v for v in all_violations
        if v.get("driver_name") == driver_name
    ]

    return {
        "driver_id": driver_id,
        "driver_name": driver_name,
        "violations": driver_violations,
        "total": len(driver_violations),
    }


# ═══════════════════════════════════
#  KRİTİK UYARILAR
# ═══════════════════════════════════

@router.get("/alerts/critical")
async def get_critical_alerts():
    """Kritik uyarıları getir (detection service'den)."""
    from backend.app.routers.detection_router import detection_service

    alerts = detection_service.get_alerts()
    critical = [a for a in alerts if a.get("level") == "CRITICAL"]
    return {
        "critical_alerts": critical,
        "total": len(critical),
    }

"""
DriverAlert AI — Sürücü Yönetim API Router
Sürücü CRUD, fotoğraf yükleme ve aktif sürücü yönetimi.
"""

import os
from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from fastapi.responses import FileResponse
from typing import Optional
from backend.app.models.driver_model import DriverStore


router = APIRouter(prefix="/api/drivers", tags=["drivers"])

# Global sürücü deposu
driver_store = DriverStore()


@router.get("")
async def list_drivers():
    """Tüm sürücüleri listele."""
    return {
        "drivers": driver_store.get_all_drivers(),
        "stats": driver_store.get_stats(),
    }


@router.post("")
async def add_driver(
    first_name: str = Form(...),
    last_name: str = Form(...),
    employee_id: str = Form(""),
    phone: str = Form(""),
    photo: Optional[UploadFile] = File(None),
):
    """Yeni sürücü ekle (fotoğraf ile)."""
    photo_data = None
    photo_filename = None

    if photo:
        photo_data = await photo.read()
        photo_filename = photo.filename

    driver = driver_store.add_driver(
        first_name=first_name,
        last_name=last_name,
        employee_id=employee_id,
        phone=phone,
        photo_data=photo_data,
        photo_filename=photo_filename,
    )

    return {"success": True, "message": f"Sürücü eklendi: {first_name} {last_name}", "driver": driver.__dict__}


@router.get("/{driver_id}")
async def get_driver(driver_id: str):
    """Sürücü bilgisi getir."""
    driver = driver_store.get_driver(driver_id)
    if not driver:
        raise HTTPException(status_code=404, detail="Sürücü bulunamadı")
    return driver.__dict__


@router.delete("/{driver_id}")
async def delete_driver(driver_id: str):
    """Sürücü sil."""
    if driver_store.delete_driver(driver_id):
        return {"success": True, "message": "Sürücü silindi"}
    raise HTTPException(status_code=404, detail="Sürücü bulunamadı")


@router.post("/{driver_id}/activate")
async def activate_driver(driver_id: str):
    """Sürücüyü aktif olarak ayarla."""
    if driver_store.set_active_driver(driver_id):
        driver = driver_store.get_driver(driver_id)
        return {"success": True, "message": f"Aktif sürücü: {driver.first_name} {driver.last_name}"}
    raise HTTPException(status_code=404, detail="Sürücü bulunamadı")


@router.post("/deactivate")
async def deactivate_driver():
    """Aktif sürücüyü kaldır."""
    driver_store.set_active_driver(None)
    return {"success": True, "message": "Aktif sürücü kaldırıldı"}


@router.get("/{driver_id}/photo")
async def get_driver_photo(driver_id: str):
    """Sürücü fotoğrafını getir."""
    driver = driver_store.get_driver(driver_id)
    if not driver or not driver.photo_path:
        raise HTTPException(status_code=404, detail="Fotoğraf bulunamadı")
    if not os.path.exists(driver.photo_path):
        raise HTTPException(status_code=404, detail="Fotoğraf dosyası bulunamadı")
    return FileResponse(driver.photo_path)

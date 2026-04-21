"""
DriverAlert AI — Kimlik Doğrulama Router
Admin ve sürücü giriş işlemleri.
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional
from backend.app.models.driver_model import DriverStore, AdminStore


router = APIRouter(prefix="/api/auth", tags=["auth"])

# Global stores
admin_store = AdminStore()


class AdminLoginRequest(BaseModel):
    username: str
    password: str


class DriverLoginRequest(BaseModel):
    employee_id: str
    phone: str


@router.post("/admin/login")
async def admin_login(request: AdminLoginRequest):
    """Admin girişi."""
    admin = admin_store.authenticate(request.username, request.password)
    if not admin:
        raise HTTPException(status_code=401, detail="Geçersiz kullanıcı adı veya şifre")
    return {
        "success": True,
        "role": "admin",
        "user": admin,
        "message": f"Hoş geldiniz, {admin['name']}",
    }


@router.post("/driver/login")
async def driver_login(request: DriverLoginRequest):
    """Sürücü girişi (personel no + telefon)."""
    # driver_store'u import edilen router'dan al
    from backend.app.routers.driver_router import driver_store

    driver = driver_store.authenticate_driver(request.employee_id, request.phone)
    if not driver:
        raise HTTPException(
            status_code=401,
            detail="Geçersiz bilgiler veya hesap askıya alınmış"
        )
    return {
        "success": True,
        "role": "driver",
        "user": {
            "id": driver.id,
            "name": f"{driver.first_name} {driver.last_name}",
            "employee_id": driver.employee_id,
            "safety_score": driver.safety_score,
        },
        "message": f"Hoş geldiniz, {driver.first_name} {driver.last_name}",
    }

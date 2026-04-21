"""
DriverAlert AI — FastAPI Backend
Ana uygulama dosyası.
"""

import os
import sys
from pathlib import Path

# Proje kök dizinini Python path'e ekle
project_root = str(Path(__file__).resolve().parent.parent)
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from backend.app.routers.detection_router import router as detection_router
from backend.app.routers.driver_router import router as driver_router
from backend.app.routers.auth_router import router as auth_router
from backend.app.routers.admin_router import router as admin_router


# ═══════════════════════════════════
#  UYGULAMA OLUŞTUR
# ═══════════════════════════════════

app = FastAPI(
    title="DriverAlert AI",
    description="Gerçek zamanlı sürücü davranış izleme sistemi API'si",
    version="1.0.0",
)

# CORS — Admin panel erişimi için
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Router ekle
app.include_router(detection_router)
app.include_router(driver_router)
app.include_router(auth_router)
app.include_router(admin_router)

# Admin panel statik dosyaları
admin_dir = os.path.join(project_root, "admin-panel")
if os.path.exists(admin_dir):
    app.mount("/static", StaticFiles(directory=admin_dir), name="admin-static")

# Sürücü fotoğrafları
photos_dir = os.path.join(project_root, "face_db", "photos")
os.makedirs(photos_dir, exist_ok=True)
app.mount("/photos", StaticFiles(directory=photos_dir), name="driver-photos")


# ═══════════════════════════════════
#  ANA SAYFALAR
# ═══════════════════════════════════

@app.get("/")
async def root():
    """Login sayfasına yönlendir."""
    login_path = os.path.join(admin_dir, "login.html")
    if os.path.exists(login_path):
        return FileResponse(login_path)
    return {"app": "DriverAlert AI", "version": "1.0.0"}


@app.get("/dashboard")
async def dashboard():
    """Admin dashboard sayfasını serve et."""
    index_path = os.path.join(admin_dir, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return {"error": "Dashboard bulunamadı"}


@app.get("/driver-panel")
async def driver_panel():
    """Sürücü panelini serve et."""
    driver_path = os.path.join(admin_dir, "driver.html")
    if os.path.exists(driver_path):
        return FileResponse(driver_path)
    return {"error": "Sürücü paneli bulunamadı"}


@app.get("/login")
async def login_page():
    """Login sayfası."""
    login_path = os.path.join(admin_dir, "login.html")
    if os.path.exists(login_path):
        return FileResponse(login_path)
    return {"error": "Login sayfası bulunamadı"}


@app.get("/health")
async def health_check():
    """Sağlık kontrolü."""
    return {"status": "ok", "app": "DriverAlert AI"}


# ═══════════════════════════════════
#  DEV SERVER
# ═══════════════════════════════════

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "backend.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
    )

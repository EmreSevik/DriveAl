#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════╗
║                    DriverAlert AI v1.0                       ║
║         Gerçek Zamanlı Sürücü Davranış İzleme Sistemi        ║
╚══════════════════════════════════════════════════════════════╝

Kullanım:
    python run.py                          # Webcam + API + Dashboard
    python run.py --source video.mp4       # Video dosyası ile test
    python run.py --no-gui                 # Sadece API (headless)
    python run.py --source 0 --port 8080   # Farklı port

Admin Dashboard:
    http://localhost:8000
    
API Docs:
    http://localhost:8000/docs
"""

import os
import sys
import signal
import argparse
import threading
import time
import webbrowser
from pathlib import Path

# Proje kök dizinini Python path'e ekle
PROJECT_ROOT = str(Path(__file__).resolve().parent)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)


def print_banner():
    """Başlangıç banner'ı göster."""
    banner = """
    ╔══════════════════════════════════════════════════════════╗
    ║                                                          ║
    ║     ██████╗ ██████╗ ██╗██╗   ██╗███████╗██████╗          ║
    ║     ██╔══██╗██╔══██╗██║██║   ██║██╔════╝██╔══██╗         ║
    ║     ██║  ██║██████╔╝██║██║   ██║█████╗  ██████╔╝         ║
    ║     ██║  ██║██╔══██╗██║╚██╗ ██╔╝██╔══╝  ██╔══██╗         ║
    ║     ██████╔╝██║  ██║██║ ╚████╔╝ ███████╗██║  ██║         ║
    ║     ╚═════╝ ╚═╝  ╚═╝╚═╝  ╚═══╝  ╚══════╝╚═╝  ╚═╝         ║
    ║                                                          ║
    ║              █████╗ ██╗     ███████╗██████╗ ████████╗     ║
    ║             ██╔══██╗██║     ██╔════╝██╔══██╗╚══██╔══╝     ║
    ║             ███████║██║     █████╗  ██████╔╝   ██║        ║
    ║             ██╔══██║██║     ██╔══╝  ██╔══██╗   ██║        ║
    ║             ██║  ██║███████╗███████╗██║  ██║   ██║        ║
    ║             ╚═╝  ╚═╝╚══════╝╚══════╝╚═╝  ╚═╝   ╚═╝        ║
    ║                                                          ║
    ║           DriverAlert AI v1.0                            ║
    ║           Gerçek Zamanlı Sürücü İzleme                   ║
    ╚══════════════════════════════════════════════════════════╝
    """
    print(banner)


def check_dependencies():
    """Gerekli paketleri kontrol et."""
    missing = []
    packages = {
        'ultralytics': 'ultralytics',
        'cv2': 'opencv-python',
        'fastapi': 'fastapi',
        'uvicorn': 'uvicorn',
        'yaml': 'PyYAML',
        'numpy': 'numpy',
    }

    for module, pip_name in packages.items():
        try:
            __import__(module)
        except ImportError:
            missing.append(pip_name)

    if missing:
        print(f"\n⚠️  Eksik paketler tespit edildi: {', '.join(missing)}")
        print(f"   Kurulum: pip install -r requirements.txt")
        print(f"   Veya: pip install {' '.join(missing)}")
        return False
    return True


def check_model():
    """Model dosyasını kontrol et."""
    model_path = Path(PROJECT_ROOT) / "models" / "best.pt"
    if not model_path.exists():
        print(f"\n❌ Model dosyası bulunamadı: {model_path}")
        print(f"   best.pt dosyasını models/ klasörüne koyun.")
        return False

    size_mb = model_path.stat().st_size / 1024 / 1024
    print(f"✅ Model bulundu: best.pt ({size_mb:.1f} MB)")
    return True


def run_api_server(host: str, port: int):
    """FastAPI sunucusunu başlat."""
    import uvicorn
    from backend.main import app

    print(f"\n🌐 API Sunucusu başlatılıyor: http://{host}:{port}")
    print(f"   Dashboard: http://localhost:{port}")
    print(f"   API Docs:  http://localhost:{port}/docs")

    uvicorn.run(app, host=host, port=port, log_level="warning")


def run_standalone_detection(source, confidence: float, show_window: bool,
                             profile: str = None):
    """Bağımsız algılama modu (API olmadan)."""
    from detection.core.detector import DriverDetector

    detector = DriverDetector()

    # Profil uygula
    if profile:
        profiles = detector.config.get("profiles", {})
        if profile in profiles:
            detector.config["performance"]["profile"] = profile
            p = profiles[profile]
            detector.config["model"]["input_size"] = p.get("input_size", 416)
            for k in ["inference_interval", "drowsiness_interval",
                     "face_recognition_interval", "camera_width", "camera_height"]:
                if k in p:
                    detector.config["performance"][k] = p[k]
            # Yeniden oku
            perf = detector.config["performance"]
            detector._inference_interval = perf.get("inference_interval", 2)
            detector._drowsiness_interval = perf.get("drowsiness_interval", 3)
            detector._face_rec_interval = perf.get("face_recognition_interval", 8)
            detector._cam_width = perf.get("camera_width", 960)
            detector._cam_height = perf.get("camera_height", 540)
            print(f"⚡ CLI profil: {profile.upper()}")

    detector.load_model()
    detector.config["detection"]["confidence_threshold"] = confidence
    detector.start(source=source, show_window=show_window)


def main():
    parser = argparse.ArgumentParser(
        description="DriverAlert AI — Gerçek Zamanlı Sürücü İzleme",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Örnekler:
  python run.py                        Webcam + Dashboard
  python run.py --source video.mp4     Video dosyası ile test
  python run.py --standalone           API olmadan sadece OpenCV penceresi
  python run.py --port 8080            Farklı port
        """
    )

    parser.add_argument('--source', type=str, default='0',
                       help='Video kaynağı: 0=webcam, dosya yolu veya RTSP URL')
    parser.add_argument('--port', type=int, default=8000,
                       help='API sunucu portu (varsayılan: 8000)')
    parser.add_argument('--host', type=str, default='0.0.0.0',
                       help='API sunucu host (varsayılan: 0.0.0.0)')
    parser.add_argument('--confidence', type=float, default=0.45,
                       help='Güven eşiği (varsayılan: 0.45)')
    parser.add_argument('--profile', type=str, default=None,
                       choices=['fast', 'balanced', 'quality'],
                       help='Performans profili: fast, balanced, quality')
    parser.add_argument('--standalone', action='store_true',
                       help='API olmadan bağımsız çalıştır')
    parser.add_argument('--no-browser', action='store_true',
                       help='Tarayıcıyı otomatik açma')
    parser.add_argument('--no-gui', action='store_true',
                       help='GUI penceresi gösterme (headless)')

    args = parser.parse_args()

    # Banner göster
    print_banner()

    # Bağımlılıkları kontrol et
    if not check_dependencies():
        sys.exit(1)

    # Modeli kontrol et
    if not check_model():
        sys.exit(1)

    # Kaynağı parse et
    try:
        source = int(args.source)
    except ValueError:
        source = args.source
        if not Path(args.source).exists() and not args.source.startswith(('rtsp://', 'http://')):
            print(f"\n❌ Video dosyası bulunamadı: {args.source}")
            sys.exit(1)

    print(f"\n📋 Konfigürasyon:")
    print(f"   Kaynak: {source}")
    print(f"   Güven eşiği: {args.confidence}")
    print(f"   Profil: {args.profile or 'config default'}")
    print(f"   Mod: {'Bağımsız' if args.standalone else 'API + Dashboard'}")
    print(f"   GUI: {'Açık' if not args.no_gui else 'Kapalı'}")

    if args.standalone:
        # Bağımsız mod — sadece OpenCV penceresi
        print(f"\n🚗 Bağımsız algılama başlatılıyor...")
        run_standalone_detection(source, args.confidence, not args.no_gui, args.profile)
    else:
        # API + Dashboard modu
        # Tarayıcıyı otomatik aç
        if not args.no_browser:
            def open_browser():
                time.sleep(2)
                url = f"http://localhost:{args.port}"
                print(f"\n🌐 Dashboard açılıyor: {url}")
                webbrowser.open(url)

            browser_thread = threading.Thread(target=open_browser, daemon=True)
            browser_thread.start()

        # API sunucusunu başlat (ana thread)
        try:
            run_api_server(args.host, args.port)
        except KeyboardInterrupt:
            print("\n\n🛑 Sistem kapatılıyor...")
            sys.exit(0)


if __name__ == "__main__":
    main()

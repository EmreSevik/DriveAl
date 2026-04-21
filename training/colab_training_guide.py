"""
╔══════════════════════════════════════════════════════════════╗
║           DriverAlert AI — Google Colab Eğitim Rehberi       ║
║                                                              ║
║  Bu dosyayı DOĞRUDAN çalıştırma!                            ║
║  Her hücreyi Google Colab'da sırayla çalıştır.              ║
║  Aşağıdaki kodları Colab notebook'una yapıştır.              ║
╚══════════════════════════════════════════════════════════════╝

═══════════════════════════════════════════════════════════
  HÜCRE 1: KURULUM
═══════════════════════════════════════════════════════════

!pip install ultralytics roboflow -q
from google.colab import drive
drive.mount('/content/drive')

import os
os.makedirs('/content/drive/MyDrive/DriverAlert', exist_ok=True)
print("✅ Kurulum tamam!")


═══════════════════════════════════════════════════════════
  HÜCRE 2: DATASET İNDİR (Roboflow)
═══════════════════════════════════════════════════════════

# ⚠️ API Key'ini buraya yaz (roboflow.com → Settings → API Key)
API_KEY = "BURAYA_API_KEY_YAZ"

from roboflow import Roboflow
rf = Roboflow(api_key=API_KEY)

# --- SİGARA DATASETİ ---
# Roboflow Universe'den "smoking detection" arayıp en iyi projeyi seç
# Örnek: (workspace ve proje isimlerini kendine göre değiştir)
project_cig = rf.workspace("WORKSPACE_ADI").project("PROJE_ADI")
dataset_cig = project_cig.version(1).download("yolov8", location="/content/datasets/cigarette")

# --- KEMER DATASETİ ---
project_belt = rf.workspace("WORKSPACE_ADI").project("PROJE_ADI")
dataset_belt = project_belt.version(1).download("yolov8", location="/content/datasets/seatbelt")

print("✅ Datasetler indirildi!")


═══════════════════════════════════════════════════════════
  HÜCRE 3: DATASETLERİ BİRLEŞTİR
═══════════════════════════════════════════════════════════

import os, shutil
from pathlib import Path

CLASSES = {"cell_phone": 0, "cigarette": 1, "seatbelt": 2}

def merge(datasets, output):
    for split in ["train", "valid", "test"]:
        os.makedirs(f"{output}/images/{split}", exist_ok=True)
        os.makedirs(f"{output}/labels/{split}", exist_ok=True)

    total = 0
    for ds_path, class_id, name in datasets:
        count = 0
        prefix = f"c{class_id}_"
        for split in ["train", "valid", "test"]:
            # "valid" veya "val" kontrol et
            for split_name in [split, "val" if split == "valid" else split]:
                img_src = Path(ds_path) / "images" / split_name
                lbl_src = Path(ds_path) / "labels" / split_name
                if not img_src.exists():
                    continue
                for img in img_src.glob("*"):
                    if img.suffix.lower() in [".jpg", ".jpeg", ".png"]:
                        shutil.copy(img, f"{output}/images/{split}/{prefix}{img.name}")
                        count += 1
                for lbl in lbl_src.glob("*.txt"):
                    with open(lbl) as f:
                        lines = f.readlines()
                    new_lines = []
                    for line in lines:
                        parts = line.strip().split()
                        if len(parts) >= 5:
                            parts[0] = str(class_id)
                            new_lines.append(" ".join(parts))
                    if new_lines:
                        with open(f"{output}/labels/{split}/{prefix}{lbl.name}", "w") as f:
                            f.write("\\n".join(new_lines))
                break  # İlk bulunan split_name'i kullan
        print(f"  ✅ {name}: {count} görsel (class {class_id})")
        total += count

    # dataset.yaml oluştur
    yaml = f"path: {os.path.abspath(output)}\\ntrain: images/train\\nval: images/valid\\ntest: images/test\\n\\nnc: {len(CLASSES)}\\nnames: {list(CLASSES.keys())}\\n"
    with open(f"{output}/dataset.yaml", "w") as f:
        f.write(yaml)
    print(f"\\n📊 Toplam: {total} görsel")
    print("✅ Birleştirme tamamlandı!")

merge(
    datasets=[
        ("/content/datasets/cigarette", 1, "Sigara"),
        ("/content/datasets/seatbelt",  2, "Kemer"),
    ],
    output="/content/datasets/merged"
)

# dataset.yaml'ı kontrol et
!cat /content/datasets/merged/dataset.yaml


═══════════════════════════════════════════════════════════
  HÜCRE 4: EĞİTİMİ BAŞLAT (⏱️ ~20-40 dakika)
═══════════════════════════════════════════════════════════

from ultralytics import YOLO

model = YOLO("yolov8n.pt")  # nano: hızlı + hafif

results = model.train(
    data="/content/datasets/merged/dataset.yaml",
    epochs=80,
    imgsz=640,
    batch=32,          # Colab T4 GPU için ideal
    device="cuda",

    # Augmentations
    augment=True,
    hsv_h=0.015,
    hsv_s=0.7,
    hsv_v=0.4,         # Gece simülasyonu
    fliplr=0.5,
    mosaic=1.0,
    degrees=10.0,

    # Early stopping
    patience=15,

    # Kayıt yeri
    project="/content/drive/MyDrive/DriverAlert",
    name="driver_model_v1",

    workers=2,
    verbose=True,
)

print("\\n✅ Eğitim tamamlandı!")


═══════════════════════════════════════════════════════════
  HÜCRE 5: SONUÇLARI KONTROL ET
═══════════════════════════════════════════════════════════

from ultralytics import YOLO

model = YOLO("/content/drive/MyDrive/DriverAlert/driver_model_v1/weights/best.pt")
metrics = model.val(data="/content/datasets/merged/dataset.yaml")

print("\\n📊 MODEL PERFORMANS RAPORU")
print("=" * 40)
print(f"mAP50:     {metrics.box.map50:.3f}  (hedef: >0.80)")
print(f"mAP50-95:  {metrics.box.map:.3f}  (hedef: >0.60)")
print(f"Precision: {metrics.box.p.mean():.3f}")
print(f"Recall:    {metrics.box.r.mean():.3f}")

print("\\n🎯 Hedef Kontrol:")
print(f"  mAP50 > 0.80: {'✅ BAŞARILI' if metrics.box.map50 > 0.80 else '❌ YETERSIZ'}")
print(f"  mAP50 > 0.75: {'✅ BAŞARILI' if metrics.box.map50 > 0.75 else '❌ YETERSIZ'}")


═══════════════════════════════════════════════════════════
  HÜCRE 6: MODELİ GOOGLE DRIVE'A KAYDET
═══════════════════════════════════════════════════════════

import shutil

src = "/content/drive/MyDrive/DriverAlert/driver_model_v1/weights/best.pt"
dst = "/content/drive/MyDrive/DriverAlert/driver_model_v1.pt"
shutil.copy(src, dst)
print(f"✅ Model kaydedildi: {dst}")
print("\\n📥 Şimdi bu dosyayı indir:")
print("   Google Drive → DriverAlert → driver_model_v1.pt")
print("   İndirdikten sonra projedeki models/ klasörüne koy.")

"""

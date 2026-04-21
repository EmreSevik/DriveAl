"""
DriverAlert AI — Dataset İndirme ve Birleştirme Scripti
Bu scripti Google Colab'da veya lokalde çalıştırabilirsiniz.

Kullanım:
    python download_and_merge.py --api_key YOUR_ROBOFLOW_API_KEY
"""

import os
import shutil
import argparse
from pathlib import Path


# ============================================================
#  KONFİGÜRASYON
# ============================================================

CLASSES = {
    "cell_phone": 0,
    "cigarette":  1,
    "seatbelt":   2,
}

# Roboflow'dan indirilecek projeler
# Workspace ve proje isimlerini Roboflow Universe'den bulabilirsin.
# Her dataset için: (workspace, project_name, version, target_class_id)
DATASETS = [
    {
        "name": "cigarette",
        "search_term": "smoking-detection",
        "target_class": 1,
        "folder": "cigarette",
    },
    {
        "name": "seatbelt",
        "search_term": "seatbelt-detection",
        "target_class": 2,
        "folder": "seatbelt",
    },
    # Telefon opsiyonel — COCO modelinde zaten var
    # {
    #     "name": "phone",
    #     "search_term": "cell-phone-detection",
    #     "target_class": 0,
    #     "folder": "phone",
    # },
]


# ============================================================
#  BİRLEŞTİRME FONKSİYONU
# ============================================================

def merge_datasets(base_dir: str, output_dir: str):
    """
    Farklı datasetleri tek bir merged dataset altında birleştirir.
    Her datasetin label dosyalarındaki class ID'leri hedef class ID ile değiştirir.
    Dosya adı çakışmasını önlemek için prefix ekler.
    """
    print("\n" + "=" * 50)
    print("📦 DATASET BİRLEŞTİRME")
    print("=" * 50)

    # Çıktı klasörlerini oluştur
    for split in ["train", "valid", "test"]:
        os.makedirs(f"{output_dir}/images/{split}", exist_ok=True)
        os.makedirs(f"{output_dir}/labels/{split}", exist_ok=True)

    total_images = 0

    for ds_info in DATASETS:
        ds_path = os.path.join(base_dir, ds_info["folder"])
        class_id = ds_info["target_class"]
        prefix = f"c{class_id}_"

        if not os.path.exists(ds_path):
            print(f"⚠️  {ds_info['name']} dataseti bulunamadı: {ds_path}")
            continue

        ds_images = 0
        for split in ["train", "valid", "test"]:
            img_src = Path(ds_path) / "images" / split
            lbl_src = Path(ds_path) / "labels" / split

            if not img_src.exists():
                # Bazı datasetlerde "val" olabilir "valid" yerine
                img_src = Path(ds_path) / "images" / ("val" if split == "valid" else split)
                lbl_src = Path(ds_path) / "labels" / ("val" if split == "valid" else split)

            if not img_src.exists():
                continue

            # Görselleri kopyala
            for img in img_src.glob("*"):
                if img.suffix.lower() in [".jpg", ".jpeg", ".png", ".webp"]:
                    dest = f"{output_dir}/images/{split}/{prefix}{img.name}"
                    shutil.copy(img, dest)
                    ds_images += 1

            # Label dosyalarını kopyala (class ID remap ile)
            for lbl in lbl_src.glob("*.txt"):
                with open(lbl) as f:
                    lines = f.readlines()
                new_lines = []
                for line in lines:
                    parts = line.strip().split()
                    if len(parts) >= 5:  # class x y w h
                        parts[0] = str(class_id)
                        new_lines.append(" ".join(parts))
                if new_lines:
                    dest = f"{output_dir}/labels/{split}/{prefix}{lbl.name}"
                    with open(dest, "w") as f:
                        f.write("\n".join(new_lines))

        total_images += ds_images
        print(f"  ✅ {ds_info['name']:15s} → {ds_images} görsel (class {class_id})")

    # dataset.yaml oluştur
    yaml_content = f"""# DriverAlert AI — Merged Dataset
# Otomatik oluşturuldu, elle değiştirme.

path: {os.path.abspath(output_dir)}
train: images/train
val: images/valid
test: images/test

nc: {len(CLASSES)}
names: {list(CLASSES.keys())}
"""
    yaml_path = f"{output_dir}/dataset.yaml"
    with open(yaml_path, "w") as f:
        f.write(yaml_content)

    print(f"\n  📊 Toplam: {total_images} görsel")
    print(f"  📄 dataset.yaml: {yaml_path}")
    print(f"  ✅ Birleştirme tamamlandı!")
    return yaml_path


# ============================================================
#  MAIN
# ============================================================

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Dataset İndir ve Birleştir")
    parser.add_argument("--api_key", type=str, help="Roboflow API Key")
    parser.add_argument("--skip_download", action="store_true", help="İndirmeyi atla, sadece birleştir")
    parser.add_argument("--base_dir", type=str, default="training/datasets", help="Dataset klasörü")
    parser.add_argument("--output_dir", type=str, default="training/datasets/merged", help="Çıktı klasörü")
    args = parser.parse_args()

    # Adım 1: Dataset indir (opsiyonel)
    if not args.skip_download:
        if not args.api_key:
            print("❌ Roboflow API key gerekli!")
            print("   Kullanım: python download_and_merge.py --api_key YOUR_KEY")
            print("   Veya: --skip_download ile sadece birleştirme yapabilirsiniz")
            exit(1)

        try:
            from roboflow import Roboflow
        except ImportError:
            print("📦 roboflow kurulumu yapılıyor...")
            os.system("pip install roboflow -q")
            from roboflow import Roboflow

        rf = Roboflow(api_key=args.api_key)

        print("=" * 50)
        print("📥 DATASET İNDİRME")
        print("=" * 50)

        for ds_info in DATASETS:
            print(f"\n  🔍 {ds_info['name']} aranıyor...")
            # NOT: Roboflow'dan doğru workspace/project/version bilgisi gerekiyor
            # Aşağıdaki örnekleri kendi projelerinize göre düzenleyin
            print(f"  ℹ️  Roboflow Universe'den '{ds_info['search_term']}' arayıp indirin")
            print(f"     → Format: YOLOv8")
            print(f"     → Konum: {args.base_dir}/{ds_info['folder']}/")

    # Adım 2: Birleştir
    merge_datasets(args.base_dir, args.output_dir)

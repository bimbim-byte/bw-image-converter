# Convert PNG / TIFF ke Black & White (Hitam-Putih)

Alat sederhana berbasis Python untuk mengubah gambar **TIF / TIFF / PNG** menjadi
mode **hitam-putih 1-bit** berdasarkan nilai *threshold*. Dilengkapi antarmuka
grafis (GUI) dengan **pratinjau langsung**, dan antarmuka baris perintah (CLI).

Hasil konversi disimpan di subfolder `Black-White` di dalam folder gambar input,
dengan **nilai DPI dan kompresi asli yang dipertahankan**.

---

## Fitur

- 🖼️ Konversi banyak gambar sekaligus (`.tif`, `.tiff`, `.png`).
- 🎚️ **GUI dengan pratinjau langsung** — geser *slider threshold* dan lihat
  hasilnya secara real-time sebelum konversi dijalankan.
- 🛑 Tombol **Batal** untuk menghentikan proses kapan saja.
- 📂 Tombol **Buka Folder Hasil** dan **Simpan Log**.
- ⏩ Opsi **lewati file yang hasilnya sudah ada** (tidak menimpa ulang).
- ⚙️ Pengaturan (folder terakhir, threshold, opsi) **diingat antar-sesi**.
- 💾 DPI asli dan kompresi TIFF (LZW / Group4 / Zip, dst.) dipertahankan.
- 🔌 Tersedia **CLI** untuk otomasi / scripting.

---

## Persyaratan

- **Python 3.10+**
- [Pillow](https://python-pillow.org/) — pengolahan gambar.
- [Wand](https://docs.wand-py.org/) — *binding* Python untuk **ImageMagick**,
  dipakai untuk menghasilkan TIFF versi 5.0. *(Opsional — bila tidak tersedia,
  program otomatis fallback ke Pillow.)*

> **Catatan untuk TIFF:** agar kompresi TIFF (mis. LZW, Group4) dipertahankan,
> butuh **ImageMagick** terpasang di sistem. Untuk PNG, ImageMagick tidak
> diperlukan.

---

## Instalasi

```bash
# (Opsional) buat virtual environment
python -m venv .venv
.venv\Scripts\activate            # Windows
# source .venv/bin/activate       # Linux / macOS

# Pasang dependensi
pip install -r requirements.txt
```

**Windows** — pastikan [ImageMagick](https://imagemagick.org/script/download.php)
terpasang agar dukungan TIFF penuh (kompresi & versi 5.0) berfungsi.

---

## Cara Penggunaan

### Antarmuka Grafis (GUI)

```bash
python gui.py
```

1. Klik **Pilih Folder...** dan pilih folder berisi gambar.
2. Atur nilai **Threshold** (0–250). Pratinjau di panel kanan berubah seketika.
   Piksel dengan nilai **di bawah** threshold menjadi **hitam**, sisanya **putih**.
3. (Opsional) centang **Lewati file yang hasilnya sudah ada**.
4. Klik **Mulai Konversi**. Hasil muncul di subfolder `Black-White`.

### Baris Perintah (CLI)

```bash
# Pakai threshold dari value.ini
python main.py "D:/folder_gambar"

# Tentukan threshold secara eksplisit
python main.py "D:/folder_gambar" --threshold 128

# Output ke folder kustom + lewati file yang sudah ada
python main.py "D:/folder_gambar" --threshold 100 --output "Hasil_BW" --skip-existing
```

Opsi CLI:

| Opsi              | Keterangan                                               | Default |
| ----------------- | -------------------------------------------------------- | ------- |
| `input_dir`       | Folder berisi gambar (wajib)                             | —       |
| `--threshold N`   | Nilai ambang 0–250                                       | isi `value.ini` (fallback 125) |
| `--output NAMA`   | Nama folder hasil di dalam folder input                  | `Black-White` |
| `--skip-existing` | Lewati file yang hasilnya sudah ada                      | mati    |

**Kode keluar:** `0` sukses (tanpa kegagalan), `1` error argumen, `2` ada file gagal.

---

## Konfigurasi

- **`value.ini`** — berisi satu angka (threshold default untuk CLI), rentang
  `0` – `250`. Contoh: `100`.
- **`settings.json`** (dibuat otomatis oleh GUI) — menyimpan folder terakhir,
  threshold, dan opsi lewati antar-sesi.

---

## Struktur Proyek

```
ConvertPNGtoBlackboard/
├── gui.py            # Antarmuka grafis (tkinter)
├── main.py           # Inti konversi + CLI
├── requirements.txt  # Dependensi Python
├── value.ini         # Threshold default
├── settings.json     # (otomatis) pengaturan GUI
└── Black-White/      # (otomatis) folder hasil konversi
```

---

## Pemecahan Masalah

**Proses berhenti mendadak saat membuka atau menyimpan TIFF berkompresi LZW**

Sebagian *build* Pillow memiliki encoder/decoder LZW bermasalah sehingga proses
bisa berhenti mendadak (bukan sekadar melempar error). Solusinya, pasang ulang
Pillow dari build resmi PyPI di lingkungan yang bersih:

```bash
pip uninstall -y pillow
pip install --upgrade pillow
```

Bila masih bermasalah, buat virtual environment baru seperti pada
[Instalasi](#instalasi) lalu ulangi pemasangan dependensi.

---

## Lisensi

Sesuaikan dengan kebutuhan Anda (mis. **MIT**). Proyek ini dibuat untuk
keperluan konversi dokumen menjadi hitam-putih.
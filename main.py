"""Konversi gambar TIF/TIFF/PNG ke mode Black & White (1-bit).

Pemakaian:
    python main.py <folder_input> [--threshold N] [--output NAMA_FOLDER]

Nilai threshold default dibaca dari value.ini (0-250).
Hasil disimpan di folder <folder_input>/<output> (default: Black-White).
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path
from typing import Callable

from PIL import Image

SUPPORTED_EXTENSIONS = {".tif", ".tiff", ".png"}
OUTPUT_DIR_NAME = "Black-White"
THRESHOLD_FILE = "value.ini"
MAX_THRESHOLD = 250
DEFAULT_DPI = (300, 300)

LogFn = Callable[[str], None]


# ---------------------------------------------------------------- nilai threshold

def validate_threshold(value: int) -> int:
    """Pastikan threshold berada dalam rentang 0..MAX_THRESHOLD."""
    if not isinstance(value, int):
        raise ValueError(f"Threshold harus berupa angka bulat, dapat: {value!r}")
    if not 0 <= value <= MAX_THRESHOLD:
        raise ValueError(f"Threshold harus 0-{MAX_THRESHOLD}, dapat: {value}")
    return value


def read_threshold(path: Path = Path(THRESHOLD_FILE)) -> int | None:
    """Baca nilai threshold dari file INI; kembalikan None jika tidak ada/invalid."""
    try:
        raw = Path(path).read_text(encoding="utf-8").strip()
        return validate_threshold(int(raw))
    except (OSError, ValueError):
        return None


def save_threshold(value: int, path: Path = Path(THRESHOLD_FILE)) -> None:
    """Simpan nilai threshold ke file INI."""
    validate_threshold(value)
    Path(path).write_text(str(value), encoding="utf-8")


# ---------------------------------------------------------------- konversi

def _get_dpi(img: Image.Image) -> tuple[int, int] | None:
    """Ambil DPI gambar; kembalikan None jika metadata tidak tersedia."""
    dpi = img.info.get("dpi")
    if not dpi:
        return None
    try:
        return (round(float(dpi[0])), round(float(dpi[1])))
    except (ValueError, TypeError, IndexError):
        return None


def _apply_threshold(img: Image.Image, threshold: int) -> Image.Image:
    """Grayscale lalu ambang ke mode 1-bit (hitam-putih murni)."""
    gray = img.convert("L")
    return gray.point(lambda p: 255 if p > threshold else 0, mode="1")


def convert_image(
    source: Path,
    output_dir: Path,
    threshold: int,
    log: LogFn = print,
) -> tuple[bool, str]:
    """Konversi satu gambar ke hitam-putih. Kembalikan (sukses, pesan)."""
    validate_threshold(threshold)
    suffix = source.suffix.lower()

    try:
        with Image.open(source) as img:
            dpi = _get_dpi(img)
            compression = img.info.get("compression")  # khas TIFF
            bw = _apply_threshold(img, threshold)
    except Exception as exc:
        return False, f"GAGAL membuka {source.name}: {exc}"

    out_path = output_dir / source.name
    try:
        if suffix in {".tif", ".tiff"}:
            _save_tiff(bw, out_path, dpi, compression, output_dir, log)
        else:
            save_kwargs = {"dpi": dpi} if dpi else {}
            bw.save(out_path, **save_kwargs)
    except Exception as exc:
        return False, f"GAGAL menyimpan {out_path.name}: {exc}"

    return True, f"OK: {source.name} -> {out_path.name}"


def _to_wand_compression(pillow_compression: str | None) -> str | None:
    """Petakan nama kompresi PIL/TIFF ke nama yang dimengerti wand.

    Kembalikan None bila tidak dikenali (wand dipakai dengan default-nya).
    """
    mapping = {
        "tiff_lzw": "lzw",
        "lzw": "lzw",
        "group4": "group4",
        "tiff_ccitt": "group4",
        "group3": "group3",
        "tiff_adobe_deflate": "zip",
        "zip": "zip",
        "deflate": "zip",
        "packbits": "rle",
        "rle": "rle",
        "jpeg": "jpeg",
    }
    if not pillow_compression:
        return None
    return mapping.get(pillow_compression.lower())


def _save_tiff(
    bw: Image.Image,
    out_path: Path,
    dpi: tuple[int, int] | None,
    compression: str | None,
    output_dir: Path,
    log: LogFn,
) -> None:
    """Simpan TIFF.

    Pillow menghasilkan TIFF versi lama, jadi coba naikkan ke TIFF versi 5.0
    dengan ImageMagick (wand); jika tidak tersedia, pakai hasil Pillow.

    Catatan: kompresi *tidak* diberikan ke Pillow, karena encoder LZW bawaan
    Pillow pada sebagian build dapat crash proses. Kompresi dipertahankan
    melalui ImageMagick (wand) bila memungkinkan.
    """
    save_kwargs: dict = {}
    if dpi:
        save_kwargs["dpi"] = dpi

    tmp_path = None
    try:
        # Simpan via file sementara agar file output tidak tertimpa saat re-save.
        with tempfile.NamedTemporaryFile(
            dir=output_dir, prefix="tmp_", suffix=".tif", delete=False
        ) as tmp:
            tmp_path = Path(tmp.name)
        bw.save(tmp_path, **save_kwargs)
    except Exception as exc:
        if tmp_path and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise RuntimeError(f"Pillow gagal menyimpan TIFF: {exc}") from exc

    re_saved = False
    try:
        import wand.image  # impor lambat: hanya perlu untuk TIFF

        with wand.image.Image(filename=str(tmp_path)) as wimg:
            wand_comp = _to_wand_compression(compression)
            if wand_comp is not None:
                wimg.compression = wand_comp
            wimg.save(filename=str(out_path))
        re_saved = True
    except Exception as exc:
        log(f"  Peringatan: ImageMagick/wand tidak dipakai ({exc}); "
            f"hasil disimpan dengan Pillow saja.")
    finally:
        tmp_path.unlink(missing_ok=True)

    if not re_saved:
        bw.save(out_path, **save_kwargs)


def list_images(input_dir: Path) -> list[Path]:
    """Daftar gambar yang didukung di dalam folder, terurut berdasarkan nama."""
    input_dir = Path(input_dir)
    if not input_dir.is_dir():
        return []
    return sorted(
        p for p in input_dir.iterdir()
        if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
    )


def convert_directory(
    input_dir: Path,
    threshold: int,
    output_name: str = OUTPUT_DIR_NAME,
    log: LogFn = print,
    should_stop: Callable[[], bool] | None = None,
    skip_existing: bool = False,
) -> dict:
    """Konversi semua gambar yang didukung di dalam input_dir.

    should_stop: fungsi opsional; bila mengembalikan True, proses dihentikan
    di antara file (file yang sedang diproses tetap diselesaikan).
    skip_existing: bila True, file yang sudah ada di folder output dilewati.

    Kembalikan ringkasan {"ok": n, "failed": n, "skipped": n, "cancelled": bool}.
    """
    validate_threshold(threshold)
    input_dir = Path(input_dir)
    if not input_dir.is_dir():
        raise NotADirectoryError(f"Folder input tidak ditemukan: {input_dir}")

    output_dir = input_dir / output_name
    output_dir.mkdir(parents=True, exist_ok=True)

    files = list_images(input_dir)
    if not files:
        log(f"Tidak ada file {'/'.join(sorted(SUPPORTED_EXTENSIONS))} "
            f"di {input_dir}.")
        return {"ok": 0, "failed": 0, "skipped": 0, "cancelled": False}

    log(f"Memproses {len(files)} file (threshold={threshold}) "
        f"-> {output_dir}\n")
    summary = {"ok": 0, "failed": 0, "skipped": 0, "cancelled": False}
    for i, path in enumerate(files, start=1):
        if should_stop is not None and should_stop():
            summary["skipped"] += len(files) - i + 1
            summary["cancelled"] = True
            log(f"\nDibatalkan. {summary['skipped']} file belum diproses.")
            return summary

        log(f"[{i}/{len(files)}] {path.name}")
        if skip_existing and (output_dir / path.name).exists():
            summary["skipped"] += 1
            log("  LEWATI: file hasil sudah ada.")
            continue
        ok, message = convert_image(path, output_dir, threshold, log)
        summary["ok" if ok else "failed"] += 1
        log(f"  {message}")

    log(f"\nSelesai: {summary['ok']} berhasil, {summary['failed']} gagal, "
        f"{summary['skipped']} dilewati.")
    return summary


# ---------------------------------------------------------------- CLI

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Konversi gambar TIF/TIFF/PNG ke mode Black & White (1-bit)."
    )
    parser.add_argument("input_dir", help="Folder berisi gambar input")
    parser.add_argument(
        "--threshold", type=int, default=None,
        help=f"Nilai ambang 0-{MAX_THRESHOLD} (default: isi value.ini)",
    )
    parser.add_argument(
        "--output", default=OUTPUT_DIR_NAME,
        help=f"Nama folder output di dalam folder input (default: {OUTPUT_DIR_NAME})",
    )
    parser.add_argument(
        "--skip-existing", action="store_true",
        help="Lewati file yang hasil konversinya sudah ada",
    )
    args = parser.parse_args(argv)

    threshold = args.threshold
    if threshold is None:
        threshold = read_threshold()
        if threshold is None:
            print(f"WARNING: {THRESHOLD_FILE} tidak ada/invalid; "
                  f"memakai default {MAX_THRESHOLD // 2}.")
            threshold = MAX_THRESHOLD // 2

    try:
        summary = convert_directory(
            Path(args.input_dir), threshold, args.output,
            skip_existing=args.skip_existing)
    except (NotADirectoryError, ValueError) as exc:
        print(f"ERROR: {exc}")
        return 1
    return 0 if summary["failed"] == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
"""Antarmuka grafis (tkinter) untuk konversi gambar ke Black & White.

Menjalankan:  python gui.py

Fitur: pratinjau gambar asli vs hasil secara langsung mengikuti nilai
threshold, tombol batal, buka folder hasil, simpan log, dan pengaturan
yang diingat antar-sesi (settings.json).
"""

from __future__ import annotations

import json
import os
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from PIL import Image, ImageTk

import main as core

PAD = {"padx": 8, "pady": 4}
SETTINGS_FILE = Path("settings.json")
PREVIEW_MAX = (300, 240)
POLL_MS = 80


def _enable_dpi_awareness() -> None:
    """Buat UI tkinter tajam di layar HiDPI Windows."""
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass  # bukan Windows / API tidak tersedia


def load_settings() -> dict:
    try:
        return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_settings(data: dict) -> None:
    try:
        SETTINGS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except OSError:
        pass  # tidak fatal


class ConverterApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Konversi Gambar ke Black & White")
        self.geometry("900x720")
        self.minsize(780, 620)

        self._events: queue.Queue[tuple] = queue.Queue()
        self._worker: threading.Thread | None = None
        self._cancel = threading.Event()
        self._files: list[Path] = []
        self._preview_index = 0
        self._preview_src: Image.Image | None = None
        self._photo_orig: ImageTk.PhotoImage | None = None
        self._photo_bw: ImageTk.PhotoImage | None = None
        self._closing = False

        self.settings = load_settings()
        self._build_ui()
        self._load_initial_settings()
        self._build_menu()

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind("<Escape>", lambda _e: self._request_cancel())
        self.after(POLL_MS, self._poll_events)

    # ------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        root_frame = ttk.Frame(self, padding=10)
        root_frame.pack(fill="both", expand=True)

        # --- Folder input
        row_path = ttk.Frame(root_frame)
        row_path.pack(fill="x", **PAD)
        ttk.Label(row_path, text="Folder gambar:").pack(side="left")
        self.folder_var = tk.StringVar()
        entry = ttk.Entry(row_path, textvariable=self.folder_var)
        entry.pack(side="left", fill="x", expand=True, padx=6)
        entry.bind("<Return>", lambda _e: self._start())
        ttk.Button(row_path, text="Pilih Folder...",
                   command=self._choose_folder).pack(side="left")

        # --- Panel pratinjau
        preview_frame = ttk.LabelFrame(root_frame, text="Pratinjau")
        preview_frame.pack(fill="both", expand=True, **PAD)

        images_row = ttk.Frame(preview_frame)
        images_row.pack(fill="both", expand=True, padx=6, pady=6)

        left_col = ttk.Frame(images_row)
        left_col.pack(side="left", expand=True)
        ttk.Label(left_col, text="Asli", foreground="gray").pack()
        self.orig_label = ttk.Label(left_col, text="(belum ada gambar)",
                                    anchor="center", relief="sunken",
                                    width=40, padding=4)
        self.orig_label.pack(fill="both", expand=True)

        right_col = ttk.Frame(images_row)
        right_col.pack(side="left", expand=True, padx=(8, 0))
        ttk.Label(right_col, text="Hasil (hitam-putih)",
                  foreground="gray").pack()
        self.bw_label = ttk.Label(right_col, text="(belum ada gambar)",
                                  anchor="center", relief="sunken",
                                  width=40, padding=4)
        self.bw_label.pack(fill="both", expand=True)

        nav_row = ttk.Frame(preview_frame)
        nav_row.pack(fill="x", padx=6, pady=(0, 6))
        self.preview_name_var = tk.StringVar(value="")
        ttk.Label(nav_row, textvariable=self.preview_name_var,
                  foreground="gray").pack(side="left")
        ttk.Button(nav_row, text="Berikutnya >",
                   command=lambda: self._step_preview(1)).pack(side="right")
        ttk.Button(nav_row, text="< Sebelumnya",
                   command=lambda: self._step_preview(-1)).pack(side="right",
                                                                 padx=4)

        # --- Threshold
        row_threshold = ttk.Frame(root_frame)
        row_threshold.pack(fill="x", **PAD)
        ttk.Label(row_threshold, text="Threshold:").pack(side="left")
        self.threshold_var = tk.IntVar(value=core.MAX_THRESHOLD // 2)
        self.threshold_scale = ttk.Scale(
            row_threshold, from_=0, to=core.MAX_THRESHOLD, length=260,
            command=self._on_scale)
        self.threshold_scale.pack(side="left", padx=6)
        self.threshold_spin = ttk.Spinbox(
            row_threshold, from_=0, to=core.MAX_THRESHOLD, width=6,
            textvariable=self.threshold_var,
            command=self._on_spin)
        self.threshold_spin.pack(side="left")
        self.threshold_spin.bind("<Return>", lambda _e: self._apply_threshold_change())
        ttk.Label(
            row_threshold,
            text="(piksel di bawah nilai ini jadi hitam, di atasnya putih)",
            foreground="gray",
        ).pack(side="left", padx=10)

        # --- Opsi
        row_options = ttk.Frame(root_frame)
        row_options.pack(fill="x", **PAD)
        self.skip_existing_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            row_options, text="Lewati file yang hasilnya sudah ada",
            variable=self.skip_existing_var).pack(side="left")
        ttk.Label(
            row_options,
            text="Hasil disimpan di subfolder 'Black-White'.",
            foreground="gray",
        ).pack(side="left", padx=10)

        # --- Tombol aksi
        row_action = ttk.Frame(root_frame)
        row_action.pack(fill="x", **PAD)
        self.start_btn = ttk.Button(row_action, text="Mulai Konversi",
                                    command=self._start)
        self.start_btn.pack(side="left")
        self.cancel_btn = ttk.Button(row_action, text="Batal",
                                     command=self._request_cancel,
                                     state="disabled")
        self.cancel_btn.pack(side="left", padx=6)
        self.open_out_btn = ttk.Button(row_action, text="Buka Folder Hasil",
                                       command=self._open_output,
                                       state="disabled")
        self.open_out_btn.pack(side="left", padx=6)
        ttk.Button(row_action, text="Simpan Log...",
                   command=self._save_log).pack(side="right")

        # --- Progress
        self.progress = ttk.Progressbar(root_frame, mode="determinate")
        self.progress.pack(fill="x", **PAD)

        # --- Log
        log_frame = ttk.LabelFrame(root_frame, text="Log")
        log_frame.pack(fill="both", expand=True, **PAD)
        self.log_text = ScrolledText(log_frame, height=10, state="disabled",
                                     wrap="word")
        self.log_text.pack(fill="both", expand=True, padx=6, pady=6)
        self.log_text.tag_config("ok", foreground="#1b7f37")
        self.log_text.tag_config("error", foreground="#b00020")
        self.log_text.tag_config("warn", foreground="#a15c00")
        self.log_text.tag_config("title", foreground="#1f4e79")

        # --- Status bar
        self.status_var = tk.StringVar(value="Siap. Pilih folder gambar.")
        ttk.Label(self, textvariable=self.status_var, relief="sunken",
                  anchor="w", padding=(6, 3)).pack(fill="x", side="bottom")

    def _build_menu(self) -> None:
        menubar = tk.Menu(self)
        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="Pilih Folder...", accelerator="Ctrl+O",
                              command=self._choose_folder)
        file_menu.add_command(label="Mulai Konversi", accelerator="F5",
                              command=self._start)
        file_menu.add_command(label="Simpan Log...", command=self._save_log)
        file_menu.add_separator()
        file_menu.add_command(label="Keluar", command=self._on_close)
        menubar.add_cascade(label="File", menu=file_menu)

        help_menu = tk.Menu(menubar, tearoff=0)
        help_menu.add_command(label="Tentang", command=self._show_about)
        menubar.add_cascade(label="Bantuan", menu=help_menu)
        self.config(menu=menubar)

        self.bind("<Control-o>", lambda _e: self._choose_folder())
        self.bind("<F5>", lambda _e: self._start())

    def _load_initial_settings(self) -> None:
        threshold = self.settings.get("threshold")
        if not isinstance(threshold, int) or not 0 <= threshold <= core.MAX_THRESHOLD:
            threshold = core.read_threshold()
        if threshold is None:
            threshold = core.MAX_THRESHOLD // 2
        self.threshold_var.set(threshold)
        self.threshold_scale.set(threshold)

        self.skip_existing_var.set(bool(self.settings.get("skip_existing", False)))

        last_dir = self.settings.get("last_dir")
        if last_dir and Path(last_dir).is_dir():
            self.folder_var.set(last_dir)
            self._refresh_files(load_preview=True)

    # ------------------------------------------------------------ preview
    def _choose_folder(self) -> None:
        initial = self.folder_var.get().strip() or None
        chosen = filedialog.askdirectory(
            title="Pilih folder gambar input",
            initialdir=initial if initial and os.path.isdir(initial) else None)
        if chosen:
            self.folder_var.set(chosen)
            self._refresh_files(load_preview=True)

    def _refresh_files(self, load_preview: bool = False) -> None:
        folder = self.folder_var.get().strip()
        self._files = core.list_images(Path(folder)) if folder else []
        self._preview_index = 0
        if not self._files:
            self._clear_preview()
            self.status_var.set("Tidak ada gambar TIF/TIFF/PNG di folder ini.")
            return
        self.status_var.set(f"{len(self._files)} gambar ditemukan.")
        if load_preview:
            self._load_preview()

    def _clear_preview(self) -> None:
        self._preview_src = None
        self._photo_orig = None
        self._photo_bw = None
        self.orig_label.config(image="", text="(belum ada gambar)")
        self.bw_label.config(image="", text="(belum ada gambar)")
        self.preview_name_var.set("")

    def _step_preview(self, delta: int) -> None:
        if not self._files:
            return
        self._preview_index = (self._preview_index + delta) % len(self._files)
        self._load_preview()

    def _load_preview(self) -> None:
        if not self._files:
            return
        path = self._files[self._preview_index]
        try:
            with Image.open(path) as img:
                thumb = img.convert("RGB")
                thumb.thumbnail(PREVIEW_MAX)
                self._preview_src = thumb
        except Exception as exc:
            self._clear_preview()
            self._append_log(f"ERROR: gagal memuat pratinjau {path.name}: {exc}",
                             "error")
            return

        self._photo_orig = ImageTk.PhotoImage(self._preview_src)
        self.orig_label.config(image=self._photo_orig, text="")
        self.preview_name_var.set(
            f"{self._preview_index + 1}/{len(self._files)} — {path.name}")
        self._update_preview()

    def _update_preview(self) -> None:
        if self._preview_src is None:
            return
        try:
            bw = core._apply_threshold(self._preview_src, self._get_threshold())
        except ValueError:
            return
        self._photo_bw = ImageTk.PhotoImage(bw.convert("RGB"))
        self.bw_label.config(image=self._photo_bw, text="")

    # ------------------------------------------------------------ threshold
    def _get_threshold(self) -> int:
        """Ambil threshold dari widget; lempar ValueError bila tidak valid."""
        try:
            raw = self.threshold_var.get()
        except tk.TclError as exc:
            raise ValueError("Threshold harus angka 0-250.") from exc
        return core.validate_threshold(int(raw))

    def _on_scale(self, _value: str) -> None:
        value = int(float(self.threshold_scale.get()))
        if self.threshold_var.get() != value:
            self.threshold_var.set(value)
        self._update_preview()

    def _on_spin(self) -> None:
        self._apply_threshold_change()

    def _apply_threshold_change(self) -> None:
        try:
            value = self._get_threshold()
        except ValueError as exc:
            self._show_error(str(exc))
            return
        if int(float(self.threshold_scale.get())) != value:
            self.threshold_scale.set(value)
        self._update_preview()

    # ------------------------------------------------------------ konversi
    def _start(self) -> None:
        if self._worker and self._worker.is_alive():
            return

        folder = self.folder_var.get().strip()
        if not folder:
            self._show_error("Silakan pilih folder gambar terlebih dahulu.")
            return
        if not Path(folder).is_dir():
            self._show_error(f"Folder tidak ditemukan:\n{folder}")
            return
        try:
            threshold = self._get_threshold()
        except (ValueError, tk.TclError) as exc:
            self._show_error(str(exc))
            return

        # Simpan pengaturan agar jadi default berikutnya.
        self.settings.update({
            "threshold": threshold,
            "last_dir": folder,
            "skip_existing": bool(self.skip_existing_var.get()),
        })
        save_settings(self.settings)
        try:
            core.save_threshold(threshold)
        except OSError:
            pass

        self._cancel.clear()
        self.start_btn.config(state="disabled")
        self.cancel_btn.config(state="normal")
        self.open_out_btn.config(state="disabled")
        self.progress["value"] = 0
        self.progress["maximum"] = 100
        self._set_log("")
        self.status_var.set("Memproses...")
        self._worker = threading.Thread(
            target=self._run_conversion,
            args=(folder, threshold, bool(self.skip_existing_var.get())),
            daemon=True)
        self._worker.start()

    def _run_conversion(self, folder: str, threshold: int,
                        skip_existing: bool) -> None:
        try:
            summary = core.convert_directory(
                Path(folder), threshold, log=self._log,
                should_stop=self._cancel.is_set, skip_existing=skip_existing)
            self._events.put(("done", summary))
        except Exception as exc:
            self._events.put(("text", "error", f"ERROR: {exc}"))
            self._events.put(("done", {"ok": 0, "failed": 1, "skipped": 0,
                                       "cancelled": False, "error": True}))

    def _log(self, message: str) -> None:
        """Callback dari thread worker — hanya menaruh event ke antrean."""
        stripped = message.strip()
        if stripped.startswith(("GAGAL", "ERROR")):
            tag = "error"
        elif stripped.startswith(("Peringatan", "LEWATI", "Dibatalkan")):
            tag = "warn"
        elif stripped.startswith("OK:"):
            tag = "ok"
        elif stripped.startswith(("[", "Memproses", "Selesai")):
            tag = "title"
        else:
            tag = None
        self._events.put(("text", tag, message))
        if stripped.startswith("["):
            try:
                i, total = stripped[1:stripped.index("]")].split("/")
                self._events.put(("progress", int(i), int(total)))
            except ValueError:
                pass

    def _request_cancel(self) -> None:
        if self._worker and self._worker.is_alive():
            self._cancel.set()
            self.cancel_btn.config(state="disabled")
            self.status_var.set("Membatalkan...")

    # ------------------------------------------------------------ event loop
    def _poll_events(self) -> None:
        if self._closing:
            return
        try:
            while True:
                event = self._events.get_nowait()
                kind = event[0]
                if kind == "text":
                    self._append_log(event[2], event[1])
                elif kind == "progress":
                    self.progress["maximum"] = max(event[2], 1)
                    self.progress["value"] = event[1]
                    self.status_var.set(
                        f"Memproses {event[1]}/{event[2]} file...")
                elif kind == "done":
                    self._on_finished(event[1])
        except queue.Empty:
            pass
        self.after(POLL_MS, self._poll_events)

    def _on_finished(self, summary: dict) -> None:
        self.start_btn.config(state="normal")
        self.cancel_btn.config(state="disabled")
        self.open_out_btn.config(state="normal")
        self.progress["value"] = self.progress["maximum"]

        if summary.get("cancelled"):
            text = (f"Dibatalkan. {summary['ok']} berhasil, "
                    f"{summary['skipped']} belum diproses.")
            self.status_var.set(text)
            return
        if summary.get("error"):
            self.status_var.set("Gagal.")
            return
        text = (f"Selesai: {summary['ok']} berhasil, "
                f"{summary['failed']} gagal, {summary['skipped']} dilewati.")
        self.status_var.set(text)
        if summary["ok"] == 0 and summary["failed"] == 0:
            return
        if summary["failed"]:
            messagebox.showwarning("Konversi selesai", text)
        else:
            messagebox.showinfo("Konversi selesai", text)

    # ------------------------------------------------------------ aksi lain
    def _open_output(self) -> None:
        folder = self.folder_var.get().strip()
        out_dir = Path(folder) / core.OUTPUT_DIR_NAME
        if not out_dir.is_dir():
            self._show_error(f"Folder hasil belum ada: {out_dir}")
            return
        try:
            os.startfile(out_dir)  # Windows
        except AttributeError:
            import subprocess
            subprocess.Popen(["xdg-open", str(out_dir)])
        except OSError as exc:
            self._show_error(f"Tidak bisa membuka folder: {exc}")

    def _save_log(self) -> None:
        content = self.log_text.get("1.0", "end").strip()
        if not content:
            self._show_error("Log masih kosong.")
            return
        path = filedialog.asksaveasfilename(
            title="Simpan log", defaultextension=".txt",
            filetypes=[("File teks", "*.txt")], initialfile="log_konversi.txt")
        if not path:
            return
        try:
            Path(path).write_text(content, encoding="utf-8")
            self.status_var.set(f"Log disimpan: {path}")
        except OSError as exc:
            self._show_error(f"Gagal menyimpan log: {exc}")

    def _show_about(self) -> None:
        messagebox.showinfo(
            "Tentang",
            "Konversi Gambar ke Black & White\n\n"
            "Mengubah gambar TIF/TIFF/PNG menjadi hitam-putih 1-bit "
            "berdasarkan nilai threshold.\n"
            f"Threshold: 0-{core.MAX_THRESHOLD}.\n"
            "Hasil disimpan di subfolder 'Black-White'.")

    def _on_close(self) -> None:
        if self._worker and self._worker.is_alive():
            if not messagebox.askokcancel(
                    "Konversi sedang berjalan",
                    "Konversi masih berjalan. Hentikan dan keluar?"):
                return
            self._cancel.set()
            self._worker.join(timeout=3)
        self._closing = True
        self.destroy()

    # ------------------------------------------------------------ log helper
    def _append_log(self, message: str, tag: str | None = None) -> None:
        self.log_text.config(state="normal")
        self.log_text.insert("end", message + "\n", (tag,) if tag else ())
        self.log_text.see("end")
        self.log_text.config(state="disabled")

    def _set_log(self, text: str) -> None:
        self.log_text.config(state="normal")
        self.log_text.delete("1.0", "end")
        if text:
            self.log_text.insert("end", text)
        self.log_text.config(state="disabled")

    def _show_error(self, message: str) -> None:
        self.status_var.set("Error.")
        self._append_log(f"ERROR: {message}", "error")


def main() -> None:
    _enable_dpi_awareness()
    app = ConverterApp()
    app.mainloop()


if __name__ == "__main__":
    main()
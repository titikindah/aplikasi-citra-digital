"""
main.py - Aplikasi Pengolahan Citra Digital (GUI Tkinter, tema gelap modern)
============================================================================
Jalankan :  python main.py
Butuh    :  pip install pillow opencv-python numpy
File     :  image_processing.py harus berada di folder yang sama (tidak berubah).

Fitur UX utama
--------------
* Perbandingan ASLI vs HASIL: mode Berdampingan atau Slider (geser garis pembanding).
* Zoom (scroll mouse) & geser (drag) yang tersinkron di kedua panel; double-click = Fit.
* Dialog parameter dengan slider + PRATINJAU LANGSUNG sebelum diterapkan.
* Riwayat operasi (klik untuk lompat ke langkah mana pun), Undo/Redo/Reset.
* Histogram RGB, info ukuran citra, nilai piksel Asli vs Hasil saat kursor digeser.
* Notifikasi (toast) berwarna, tooltip tombol, shortcut keyboard, konfirmasi sebelum keluar.
"""
import os
import time
import webbrowser
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, font as tkfont

import numpy as np
from PIL import Image, ImageTk, ImageOps, ImageDraw, ImageFont

import image_processing as ip

# ----------------------------------------------------------------------
# Konfigurasi umum
# ----------------------------------------------------------------------
APP_NAME = "Aplikasi Pengolahan Citra Digital"
TEAM = "Nama Tim Kamu"
YEAR = 2025
MEMBERS = ["Nama Anggota 1 - NIM", "Nama Anggota 2 - NIM", "Nama Anggota 3 - NIM"]
GITHUB_URL = "https://github.com/"        # TODO: ganti dengan link tim
YOUTUBE_URL = "https://www.youtube.com/"  # TODO: ganti dengan link tim
FILETYPES = [("Image Files", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.webp"), ("All Files", "*.*")]
MAX_STATES = 30   # batas langkah riwayat (selain citra asli)

# Palet warna (tema gelap, aksen biru)
C = dict(bg="#0b1220", panel="#111a2e", card="#17223b", card2="#1f2d4f", border="#2a3a63",
         text="#e6edf7", muted="#8a9bbd", dim="#4b5878", accent="#3b82f6", accent_h="#2563eb",
         accent_soft="#1e3a8a", ok="#22c55e", warn="#f59e0b", err="#ef4444", canvas="#080d18")
BG_RGB = (8, 13, 24)
FONT = "Segoe UI"   # diganti otomatis oleh pick_font() sesuai OS

# Kompatibilitas konstanta Pillow lama/baru
try:
    LANCZOS, BICUBIC = Image.Resampling.LANCZOS, Image.Resampling.BICUBIC
    BILINEAR, NEAREST = Image.Resampling.BILINEAR, Image.Resampling.NEAREST
    AFFINE = Image.Transform.AFFINE
except AttributeError:  # Pillow < 9.1
    LANCZOS, BICUBIC, BILINEAR, NEAREST = Image.LANCZOS, Image.BICUBIC, Image.BILINEAR, Image.NEAREST
    AFFINE = Image.AFFINE


def pick_font(root):
    """Pilih font terbaik yang tersedia di sistem."""
    fams = set(tkfont.families(root))
    for f in ("Segoe UI", "SF Pro Text", "Helvetica Neue", "Ubuntu", "DejaVu Sans", "Arial"):
        if f in fams:
            return f
    return "TkDefaultFont"


def fmt(v):
    """Format angka ringkas untuk ditampilkan."""
    if v is None:
        return "?"
    if isinstance(v, (int, np.integer)):
        return str(int(v))
    if isinstance(v, (float, np.floating)):
        return (f"{v:.3f}".rstrip("0").rstrip(".")) or "0"
    s = str(v)
    return s if len(s) <= 18 else s[:17] + "…"


# ----------------------------------------------------------------------
# Widget kecil: tombol flat, tooltip
# ----------------------------------------------------------------------
class FlatButton(tk.Label):
    """Tombol datar modern dengan efek hover, status aktif (toggle) & nonaktif."""

    def __init__(self, master, text, command=None, kind="tool", padx=12, pady=6, size=10, bold=False):
        super().__init__(master, text=text, padx=padx, pady=pady,
                         font=(FONT, size, "bold" if bold else "normal"))
        self.kind, self.command, self.active, self.enabled = kind, command, False, True
        self._paint(False)
        self.bind("<Enter>", lambda e: self._paint(True))
        self.bind("<Leave>", lambda e: self._paint(False))
        self.bind("<ButtonRelease-1>", self._click)

    def _colors(self):
        if not self.enabled:
            return C["panel"], C["panel"], C["dim"]
        if self.kind == "accent":
            return C["accent"], C["accent_h"], "white"
        if self.kind == "ghost":
            return C["card"], C["card2"], C["muted"]
        if self.active:
            return C["accent_soft"], C["accent"], "white"
        return C["card2"], C["border"], C["text"]

    def _paint(self, hover):
        bg, hbg, fg = self._colors()
        self.config(bg=hbg if hover and self.enabled else bg, fg=fg,
                    cursor="hand2" if self.enabled else "arrow")

    def _click(self, e):
        if self.enabled and self.command and 0 <= e.x < self.winfo_width() and 0 <= e.y < self.winfo_height():
            self.command()

    def set_enabled(self, v):
        self.enabled = v
        self._paint(False)

    def set_active(self, v):
        self.active = v
        self._paint(False)


class Tooltip:
    """Tooltip sederhana yang muncul saat kursor berhenti di atas widget."""

    def __init__(self, widget, text):
        self.widget, self.text, self.tw, self.job = widget, text, None, None
        widget.bind("<Enter>", self._enter, add="+")
        widget.bind("<Leave>", self._leave, add="+")
        widget.bind("<ButtonPress>", self._leave, add="+")

    def _enter(self, e):
        self.job = self.widget.after(450, self._show)

    def _show(self):
        x = self.widget.winfo_rootx()
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
        self.tw = tw = tk.Toplevel(self.widget)
        tw.overrideredirect(True)
        tw.geometry(f"+{x}+{y}")
        tk.Label(tw, text=self.text, bg="#0f172a", fg=C["text"], font=(FONT, 9), padx=8, pady=4,
                 highlightthickness=1, highlightbackground=C["border"]).pack()

    def _leave(self, e=None):
        if self.job:
            self.widget.after_cancel(self.job)
            self.job = None
        if self.tw:
            self.tw.destroy()
            self.tw = None


# ----------------------------------------------------------------------
# Spesifikasi parameter operasi + dialog parameter dengan pratinjau
# ----------------------------------------------------------------------
class Param:
    """
    Deskripsi satu parameter operasi.
    typ   : int / float / str / "image" (pilih file citra kedua)
    lo/hi : batas (angka atau fungsi(img) -> angka). Jika keduanya ada -> tampil slider.
    choices : daftar pilihan (combobox) | presets : dict nama->teks (combobox + kolom teks)
    """

    def __init__(self, label, default=None, typ=float, lo=None, hi=None, choices=None, presets=None):
        self.label, self.default, self.typ, self.lo, self.hi = label, default, typ, lo, hi
        self.choices, self.presets = choices, presets
        if typ == "image":
            self.kind = "image"
        elif choices:
            self.kind = "choice"
        elif presets:
            self.kind = "preset"
        elif typ is str:
            self.kind = "text"
        else:
            self.kind = "num"

    def resolve(self, img):
        """Hitung batas/default yang bergantung pada ukuran citra."""
        f = lambda v: v(img) if callable(v) else v
        return f(self.lo), f(self.hi), f(self.default)


class ParamDialog(tk.Toplevel):
    """Dialog parameter bertema gelap: slider + entry + pratinjau langsung."""

    def __init__(self, app, title, params, on_preview, on_apply):
        super().__init__(app.root)
        self.app, self.on_preview, self.on_apply = app, on_preview, on_apply
        self.items, self._job, self._sync = [], None, False
        self.configure(bg=C["card"])
        self.title(title)
        self.transient(app.root)
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", self.cancel)

        tk.Label(self, text=title, bg=C["accent"], fg="white", font=(FONT, 12, "bold"),
                 anchor="w", padx=16, pady=10).pack(fill="x")
        body = tk.Frame(self, bg=C["card"], padx=18, pady=12)
        body.pack(fill="both")
        for p in params:
            self._row(body, p)

        foot = tk.Frame(self, bg=C["card"], padx=18)
        foot.pack(fill="x")
        self.live = tk.BooleanVar(value=True)
        tk.Checkbutton(foot, text="Pratinjau langsung", variable=self.live, command=self._toggle_live,
                       bg=C["card"], fg=C["text"], selectcolor=C["card2"], activebackground=C["card"],
                       activeforeground=C["text"], font=(FONT, 9), bd=0, highlightthickness=0
                       ).pack(anchor="w")
        self.msg = tk.Label(foot, text=" ", bg=C["card"], fg=C["err"], font=(FONT, 9),
                            anchor="w", wraplength=360, justify="left")
        self.msg.pack(fill="x", pady=(4, 0))

        btns = tk.Frame(self, bg=C["card"], padx=18, pady=14)
        btns.pack(fill="x")
        FlatButton(btns, "✔  Terapkan", self.ok, kind="accent", padx=18, pady=8, bold=True).pack(side="right")
        FlatButton(btns, "Batal", self.cancel, kind="ghost", padx=16, pady=8).pack(side="right", padx=8)

        self.bind("<Return>", lambda e: self.ok())
        self.bind("<Escape>", lambda e: self.cancel())
        self.update_idletasks()
        rx = app.root.winfo_rootx() + app.root.winfo_width() - self.winfo_width() - 14
        ry = min(app.root.winfo_rooty() + 400, self.winfo_screenheight() - self.winfo_height() - 70)
        self.geometry(f"+{max(rx, 20)}+{max(ry, app.root.winfo_rooty() + 130)}")
        try:
            self.wait_visibility()
            self.grab_set()
        except tk.TclError:
            pass
        self.after(60, self._preview)

    # ---- pembuatan baris input ----
    def _row(self, parent, p):
        lo, hi, default = p.resolve(self.app.current)
        box = tk.Frame(parent, bg=C["card"])
        box.pack(fill="x", pady=(0, 12))
        tk.Label(box, text=p.label, bg=C["card"], fg=C["muted"], font=(FONT, 9), anchor="w").pack(fill="x")
        var = tk.StringVar(value=fmt(default) if p.kind == "num" else str(default))
        entry_kw = dict(textvariable=var, bg=C["card2"], fg=C["text"], insertbackground=C["text"],
                        relief="flat", font=(FONT, 10), highlightthickness=1,
                        highlightbackground=C["border"], highlightcolor=C["accent"])

        if p.kind == "num":
            row = tk.Frame(box, bg=C["card"])
            row.pack(fill="x", pady=(4, 0))
            ent = tk.Entry(row, width=9, justify="center", **entry_kw)
            ent.pack(side="right", ipady=3)
            sv = None
            if lo is not None and hi is not None:
                sv = tk.DoubleVar(value=float(default))

                def on_scale(v, p=p, var=var, sv=sv):
                    if self._sync:
                        return
                    x = float(v)
                    x = round(x) if p.typ is int else x
                    self._sync = True
                    var.set(fmt(x))
                    self._sync = False

                ttk.Scale(row, from_=lo, to=hi, variable=sv, command=on_scale).pack(
                    side="left", fill="x", expand=True, padx=(0, 12))
                tk.Label(box, text=f"rentang {fmt(lo)} … {fmt(hi)}", bg=C["card"], fg=C["dim"],
                         font=(FONT, 8), anchor="w").pack(fill="x")

            def on_var(*_, sv=sv, var=var):
                if sv is not None and not self._sync:
                    try:
                        self._sync = True
                        sv.set(float(var.get()))
                    except ValueError:
                        pass
                    finally:
                        self._sync = False
                self._changed()

            var.trace_add("write", on_var)

        elif p.kind == "choice":
            cb = ttk.Combobox(box, textvariable=var, values=p.choices, state="readonly")
            cb.pack(fill="x", pady=(4, 0))
            cb.bind("<<ComboboxSelected>>", lambda e: self._changed())

        elif p.kind == "preset":
            cb = ttk.Combobox(box, values=list(p.presets), state="readonly")
            cb.set("Preset kernel…")
            cb.pack(fill="x", pady=(4, 6))
            cb.bind("<<ComboboxSelected>>", lambda e, cb=cb, var=var, p=p: var.set(p.presets[cb.get()]))
            tk.Entry(box, width=38, **entry_kw).pack(fill="x", ipady=3)
            var.trace_add("write", lambda *_: self._changed())
            tk.Label(box, text="baris dipisah ';' • elemen dipisah ','", bg=C["card"], fg=C["dim"],
                     font=(FONT, 8), anchor="w").pack(fill="x")
        else:  # text
            tk.Entry(box, width=38, **entry_kw).pack(fill="x", ipady=3, pady=(4, 0))
            var.trace_add("write", lambda *_: self._changed())
        self.items.append((p, var, lo, hi))

    # ---- nilai & validasi ----
    @staticmethod
    def _value(p, var, lo, hi):
        s = var.get().strip()
        if p.kind != "num":
            return s
        try:
            x = float(s)
        except ValueError:
            raise ValueError(f"'{p.label}' harus berupa angka")
        if (lo is not None and x < lo) or (hi is not None and x > hi):
            raise ValueError(f"'{p.label}' harus di antara {fmt(lo)} dan {fmt(hi)}")
        return int(round(x)) if p.typ is int else x

    def values(self):
        return [self._value(*it) for it in self.items]

    # ---- pratinjau ----
    def _toggle_live(self):
        if self.live.get():
            self._changed()
        else:
            self.app.clear_preview()

    def _changed(self):
        if not self.live.get():
            return
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(250, self._preview)

    def _preview(self):
        self._job = None
        if not self.live.get():
            return
        try:
            vals = self.values()
        except ValueError as e:
            self.msg.config(text=f"⚠ {e}")
            return
        err = self.on_preview(vals)
        self.msg.config(text=f"⚠ {err}" if err else " ")

    def ok(self):
        try:
            vals = self.values()
        except ValueError as e:
            self.msg.config(text=f"⚠ {e}")
            return
        if self._job:
            self.after_cancel(self._job)
        self.app.clear_preview(redraw=False)
        self.destroy()
        self.on_apply(vals)

    def cancel(self):
        if self._job:
            self.after_cancel(self._job)
        self.app.clear_preview()
        self.destroy()


# ----------------------------------------------------------------------
# Aplikasi utama
# ----------------------------------------------------------------------
class ImageProcessingApp:
    """Kelas utama: membangun UI, mengelola riwayat citra, dan menggambar perbandingan."""

    def __init__(self, root):
        global FONT
        self.root = root
        FONT = pick_font(root)
        root.title(APP_NAME)
        root.geometry("1320x780")
        root.minsize(1180, 640)
        root.configure(bg=C["bg"])

        # --- state ---
        self.states = []          # [(nama_langkah, ndarray)]; index 0 = citra asli
        self.idx = -1             # posisi langkah aktif
        self.preview = None       # hasil pratinjau sementara
        self.source_path = None
        self.save_path = None
        self.saved_arr = None
        self.zoom, self.pan, self.slider = 1.0, [0.0, 0.0], 0.5
        self.mode = tk.StringVar(value="side")
        self.compare = tk.StringVar(value="Citra asli")
        self._drag = None
        self._draw_job = None
        self._updating = False
        self._photos = {}
        self._cache = {}
        self._toast_job = None

        self._style()
        self._build_header()
        self._build_menubar()
        self._build_toolbar()
        self._build_statusbar()
        self._build_body()
        self._bind_keys()
        self._after_change()
        root.protocol("WM_DELETE_WINDOW", self.exit_app)

    # ==================================================================
    # Properti bantu
    # ==================================================================
    @property
    def current(self):
        return self.states[self.idx][1] if self.states else None

    @property
    def original(self):
        return self.states[0][1] if self.states else None

    def _shown(self):
        """Citra yang tampil di panel HASIL (pratinjau jika ada)."""
        return self.preview if self.preview is not None else self.current

    def _base(self):
        """Citra pembanding (asli atau langkah sebelumnya)."""
        if not self.states:
            return None
        if self.compare.get() == "Citra asli":
            return self.original
        if self.preview is not None:
            return self.current
        return self.states[max(self.idx - 1, 0)][1]

    def _base_name(self):
        return "ASLI" if self.compare.get() == "Citra asli" else "SEBELUMNYA"

    # ==================================================================
    # Pembangunan UI
    # ==================================================================
    def _style(self):
        st = ttk.Style(self.root)
        st.theme_use("clam")
        st.configure("TScale", background=C["accent"], troughcolor=C["border"],
                     bordercolor=C["card"], lightcolor=C["accent"], darkcolor=C["accent"])
        st.configure("TCombobox", fieldbackground=C["card2"], background=C["card2"], foreground=C["text"],
                     arrowcolor=C["text"], bordercolor=C["border"], lightcolor=C["card2"],
                     darkcolor=C["card2"], padding=4)
        st.map("TCombobox", fieldbackground=[("readonly", C["card2"])],
               foreground=[("readonly", C["text"])], selectbackground=[("readonly", C["card2"])],
               selectforeground=[("readonly", C["text"])])
        st.configure("Vertical.TScrollbar", background=C["card2"], troughcolor=C["card"],
                     bordercolor=C["card"], arrowcolor=C["muted"], lightcolor=C["card2"], darkcolor=C["card2"])
        st.map("Vertical.TScrollbar", background=[("active", C["border"]), ("!active", C["card2"])])
        self.root.option_add("*TCombobox*Listbox.background", C["card2"])
        self.root.option_add("*TCombobox*Listbox.foreground", C["text"])
        self.root.option_add("*TCombobox*Listbox.selectBackground", C["accent"])
        self.root.option_add("*TCombobox*Listbox.font", (FONT, 10))

    def _build_header(self):
        """Banner biru sesuai mockup: nama aplikasi + copyright."""
        h = tk.Frame(self.root, bg=C["accent"])
        h.pack(fill="x")
        tk.Label(h, text="🖼  " + APP_NAME, bg=C["accent"], fg="white",
                 font=(FONT, 14, "bold"), padx=16, pady=10).pack(side="left")
        tk.Label(h, text=f"copyright © {TEAM} ({YEAR})", bg=C["accent"], fg="#dbeafe",
                 font=(FONT, 9), padx=16).pack(side="right")

    def _build_menubar(self):
        """Menu bar kustom (agar bisa diberi warna) dengan hierarki sesuai PDF."""
        bar = tk.Frame(self.root, bg=C["panel"])
        bar.pack(fill="x")

        mk = lambda master: tk.Menu(master, tearoff=0, bg=C["card"], fg=C["text"], bd=0, relief="flat",
                                    activebackground=C["accent"], activeforeground="white",
                                    activeborderwidth=0, font=(FONT, 10))

        def top(label):
            mb = tk.Menubutton(bar, text=label, bg=C["panel"], fg=C["text"], activebackground=C["accent"],
                               activeforeground="white", relief="flat", bd=0, padx=16, pady=8,
                               font=(FONT, 10), cursor="hand2")
            mb.pack(side="left")
            m = mk(mb)
            mb.config(menu=m)
            return m

        def sub(parent, label):
            m = mk(parent)
            parent.add_cascade(label=label, menu=m)
            return m

        def add(menu, label, func, *params):
            menu.add_command(label=label, command=self._cmd(label, func, params))

        W, H = (lambda im: im.shape[1]), (lambda im: im.shape[0])
        P = Param

        # ---------- File ----------
        m = top("File")
        m.add_command(label="Open...", accelerator="Ctrl+O", command=self.open_image)
        m.add_command(label="Save", accelerator="Ctrl+S", command=self.save_image)
        m.add_command(label="Save As", accelerator="Ctrl+Shift+S", command=self.save_image_as)
        m.add_separator()
        m.add_command(label="Exit", command=self.exit_app)

        # ---------- Basic Ops ----------
        basic = top("Basic Ops")
        add(basic, "Negative", ip.negative)
        m = sub(basic, "Arithmetic")
        add(m, "Add (+)", ip.arith_add, P("Nilai yang ditambahkan", 50, float, -255, 255))
        add(m, "Substract (-)", ip.arith_subtract, P("Nilai yang dikurangkan", 50, float, 0, 255))
        add(m, "Multiply (*)", ip.arith_multiply, P("Faktor pengali", 1.5, float, 0, 5))
        add(m, "Divide (/)", ip.arith_divide, P("Pembagi", 2.0, float, 0.1, 10))
        m = sub(basic, "Boolean")
        add(m, "NOT", ip.bool_not)
        img2 = P("Pilih citra kedua", typ="image")
        add(m, "AND", ip.bool_and, img2)
        add(m, "OR", ip.bool_or, img2)
        add(m, "XOR", ip.bool_xor, img2)
        m = sub(basic, "Geometrics")
        add(m, "Translation", ip.translation,
            P("Geser horizontal (px)", 50, int, lambda im: -W(im), W),
            P("Geser vertikal (px)", 50, int, lambda im: -H(im), H))
        add(m, "Rotation", ip.rotation, P("Sudut (derajat)", 45, float, -180, 180))
        add(m, "Zooming", ip.zooming, P("Faktor zoom", 1.5, float, 0.1, 5))
        add(m, "Flipping", ip.flipping, P("Arah flip", "horizontal", str,
                                          choices=["horizontal", "vertical", "both"]))
        add(m, "Cropping", ip.cropping,
            P("x1 (kiri)", lambda im: W(im) // 4, int, 0, lambda im: W(im) - 1),
            P("y1 (atas)", lambda im: H(im) // 4, int, 0, lambda im: H(im) - 1),
            P("x2 (kanan)", lambda im: 3 * W(im) // 4, int, 1, W),
            P("y2 (bawah)", lambda im: 3 * H(im) // 4, int, 1, H))
        add(basic, "Thresholding", ip.thresholding, P("Threshold (0 = otomatis Otsu)", 127, int, 0, 255))
        add(basic, "Convolution", ip.convolution, P(
            "Kernel konvolusi", "0,-1,0;-1,5,-1;0,-1,0", str, presets={
                "Sharpen": "0,-1,0;-1,5,-1;0,-1,0",
                "Box blur 3x3": "0.1111,0.1111,0.1111;0.1111,0.1111,0.1111;0.1111,0.1111,0.1111",
                "Edge": "-1,-1,-1;-1,8,-1;-1,-1,-1",
                "Emboss": "-2,-1,0;-1,1,1;0,1,2",
                "Identity": "0,0,0;0,1,0;0,0,0"}))
        add(basic, "Fourier Transform", ip.fourier_transform)
        m = sub(basic, "Colouring")
        add(m, "Binary", ip.colour_binary, P("Threshold (0 = otomatis Otsu)", 127, int, 0, 255))
        for lbl, fn in (("Grayscale", ip.colour_grayscale), ("RGB", ip.colour_rgb), ("HSV", ip.colour_hsv),
                        ("CMY", ip.colour_cmy), ("YUV", ip.colour_yuv), ("YIQ", ip.colour_yiq),
                        ("Pseudo", ip.colour_pseudo)):
            add(m, lbl, fn)

        # ---------- Enhancement ----------
        enh = top("Enhancement")
        add(enh, "Brightness", ip.brightness, P("Kecerahan (offset)", 40, int, -255, 255))
        add(enh, "Contrast", ip.contrast, P("Faktor kontras", 1.5, float, 0.1, 3))
        add(enh, "Hist. Equalization", ip.hist_equalization)
        d0 = lambda dflt: P("Cutoff D0 (frekuensi)", dflt, float, 1, lambda im: max(im.shape[:2]) / 2)
        order = lambda: P("Orde Butterworth (n)", 2, int, 1, 10)
        sm = sub(enh, "Smoothing")
        m = sub(sm, "Spatial Domain")
        add(m, "Lowpass Filtering", ip.lowpass_filter, P("Ukuran kernel", 5, int, 1, 31))
        add(m, "Median Filtering", ip.median_filter, P("Ukuran kernel (ganjil)", 5, int, 1, 31))
        m = sub(sm, "Frequency Domain")
        add(m, "ILPF", ip.ilpf, d0(40))
        add(m, "BLPF", ip.blpf, d0(40), order())
        sh = sub(enh, "Sharpening")
        m = sub(sh, "Spatial Domain")
        add(m, "Highpass Filtering", ip.highpass_filter)
        add(m, "Highboost Filtering", ip.highboost_filter, P("Faktor boost k", 2.0, float, 0, 10))
        m = sub(sh, "Frequency Domain")
        add(m, "IHPF", ip.ihpf, d0(30))
        add(m, "BHPF", ip.bhpf, d0(30), order())
        add(enh, "Geometrics correction", ip.geometric_correction,
            P("Koefisien distorsi k1", 0.2, float, -1, 1))

        # ---------- Noise ----------
        m = top("Noise")
        add(m, "Gaussian Noise", ip.gaussian_noise,
            P("Mean", 0, float, -100, 100), P("Sigma (intensitas)", 25, float, 0, 100))
        add(m, "Rayleigh Noise", ip.rayleigh_noise, P("Skala", 25, float, 1, 100))
        add(m, "Erlang (Gamma) Noise", ip.erlang_noise,
            P("Shape k", 2, int, 1, 10), P("Skala", 15, float, 1, 60))
        add(m, "Exponential Noise", ip.exponential_noise, P("Skala", 25, float, 1, 100))
        add(m, "Uniform Noise", ip.uniform_noise,
            P("Batas bawah", -30, float, -100, 100), P("Batas atas", 30, float, -100, 100))
        add(m, "Impulse Noise", ip.impulse_noise, P("Probabilitas (salt & pepper)", 0.05, float, 0, 1))

        # ---------- Edge Detection ----------
        edge = top("Edge Detection")
        m = sub(edge, "1'st Differential Gradient")
        add(m, "Sobel", ip.sobel)
        add(m, "Prewitt", ip.prewitt)
        add(m, "Robert", ip.roberts)
        m = sub(edge, "2'nd Differential Gradient")
        add(m, "Laplacian", ip.laplacian)
        add(m, "Laplacian of Gaussian (LoG)", ip.log_edge, P("Sigma", 1.4, float, 0.5, 10))
        add(m, "Canny", ip.canny, P("Threshold bawah", 100, int, 0, 500), P("Threshold atas", 200, int, 0, 500))
        add(edge, "Compass", ip.compass)

        # ---------- Segmentation (placeholder) ----------
        m = top("Segmentation")
        add(m, "(Belum diimplementasikan)", ip.segmentation_placeholder)

        # ---------- About ----------
        m = top("About")
        m.add_command(label="Info Tim Developer", command=self.show_about)
        m.add_separator()
        m.add_command(label="Link Github", command=lambda: webbrowser.open(GITHUB_URL))
        m.add_command(label="Link Youtube", command=lambda: webbrowser.open(YOUTUBE_URL))

    def _build_toolbar(self):
        """Toolbar: file, undo/redo, mode perbandingan, zoom, ekspor."""
        tb = tk.Frame(self.root, bg=C["bg"], padx=10, pady=8)
        tb.pack(fill="x")
        b_cmp = FlatButton(tb, "📸  Simpan Banding", self.save_comparison)
        b_cmp.pack(side="right", padx=3)
        Tooltip(b_cmp, "Simpan gambar perbandingan Asli | Hasil")

        def btn(text, cmd, tip, **kw):
            kw.setdefault("padx", 9)
            b = FlatButton(tb, text, cmd, **kw)
            b.pack(side="left", padx=3)
            Tooltip(b, tip)
            return b

        def sep():
            tk.Frame(tb, bg=C["border"], width=1).pack(side="left", fill="y", padx=6, pady=2)

        self.b_open = btn("📂  Open", self.open_image, "Buka gambar (Ctrl+O)", kind="accent", bold=True)
        self.b_save = btn("💾 Save", self.save_image, "Simpan hasil (Ctrl+S)")
        sep()
        self.b_undo = btn("↶ Undo", self.undo, "Batalkan langkah terakhir (Ctrl+Z)")
        self.b_redo = btn("↷ Redo", self.redo, "Ulangi langkah (Ctrl+Y)")
        self.b_reset = btn("⟲ Reset", self.reset, "Kembali ke citra asli")
        sep()
        self.b_side = btn("◫ Berdampingan", lambda: self.set_mode("side"), "Tampilkan Asli & Hasil berdampingan (F2)")
        self.b_slider = btn("◨ Slider", lambda: self.set_mode("slider"),
                            "Geser garis untuk membandingkan Asli vs Hasil (F2)")
        tk.Label(tb, text="Banding:", bg=C["bg"], fg=C["muted"], font=(FONT, 9)).pack(side="left", padx=(10, 4))
        cb = ttk.Combobox(tb, textvariable=self.compare, values=["Citra asli", "Langkah sebelumnya"],
                          state="readonly", width=17)
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda e: self._refresh_view())
        sep()
        btn("➖", lambda: self.zoom_by(1 / 1.25), "Zoom out (Ctrl+-)", padx=9)
        self.lbl_zoom = tk.Label(tb, text="100%", width=6, bg=C["bg"], fg=C["text"], font=(FONT, 10, "bold"))
        self.lbl_zoom.pack(side="left")
        btn("➕", lambda: self.zoom_by(1.25), "Zoom in (Ctrl++ / scroll mouse)", padx=9)
        btn("Fit", self.fit, "Sesuaikan ke panel (Ctrl+0 / double-click)", padx=10)
        self.set_mode("side", redraw=False)

    def _build_statusbar(self):
        sb = tk.Frame(self.root, bg=C["panel"])
        sb.pack(side="bottom", fill="x")
        self.status_dot = tk.Label(sb, text="●", bg=C["panel"], fg=C["ok"], font=(FONT, 9), padx=10)
        self.status_dot.pack(side="left")
        self.status_var = tk.StringVar(value="Siap. Buka gambar lewat 📂 Open (Ctrl+O).")
        tk.Label(sb, textvariable=self.status_var, bg=C["panel"], fg=C["text"], font=(FONT, 9),
                 anchor="w", pady=5).pack(side="left")
        self.pix_var = tk.StringVar(value="")
        tk.Label(sb, textvariable=self.pix_var, bg=C["panel"], fg=C["muted"], font=("Consolas", 9),
                 padx=12).pack(side="right")

    def _build_body(self):
        body = tk.Frame(self.root, bg=C["bg"])
        body.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        # ----- sidebar kanan -----
        side = tk.Frame(body, bg=C["bg"], width=280)
        side.pack(side="right", fill="y", padx=(10, 0))
        side.pack_propagate(False)

        def card(title, expand=False):
            f = tk.Frame(side, bg=C["card"], padx=12, pady=10)
            f.pack(fill="both" if expand else "x", expand=expand, pady=(0, 10))
            tk.Label(f, text=title, bg=C["card"], fg=C["muted"], font=(FONT, 9, "bold"), anchor="w").pack(fill="x")
            return f

        info = card("INFO CITRA")
        self.info_vars = {}
        for key in ("File", "Ukuran asli", "Ukuran hasil", "Langkah"):
            r = tk.Frame(info, bg=C["card"])
            r.pack(fill="x", pady=1)
            tk.Label(r, text=key, bg=C["card"], fg=C["muted"], font=(FONT, 9), width=11, anchor="w").pack(side="left")
            v = tk.StringVar(value="-")
            tk.Label(r, textvariable=v, bg=C["card"], fg=C["text"], font=(FONT, 9), anchor="w").pack(side="left")
            self.info_vars[key] = v

        hc = card("HISTOGRAM HASIL (RGB)")
        self.cv_hist = tk.Canvas(hc, height=96, bg=C["canvas"], highlightthickness=0)
        self.cv_hist.pack(fill="x", pady=(6, 0))
        self.cv_hist.bind("<Configure>", lambda e: self._draw_hist())

        hist = card("RIWAYAT  (klik untuk lompat)", expand=True)
        wrap = tk.Frame(hist, bg=C["card"])
        wrap.pack(fill="both", expand=True, pady=(6, 0))
        sbar = ttk.Scrollbar(wrap, orient="vertical")
        self.hist = tk.Listbox(wrap, bg=C["card"], fg=C["text"], bd=0, highlightthickness=0,
                               selectbackground=C["accent"], selectforeground="white", activestyle="none",
                               font=(FONT, 10), exportselection=False, yscrollcommand=sbar.set)
        sbar.config(command=self.hist.yview)
        sbar.pack(side="right", fill="y")
        self.hist.pack(side="left", fill="both", expand=True)
        self.hist.bind("<<ListboxSelect>>", self._on_hist_select)

        # ----- area tampilan -----
        self.view = tk.Frame(body, bg=C["bg"])
        self.view.pack(side="left", fill="both", expand=True)

        # mode berdampingan
        self.side_frame = tk.Frame(self.view, bg=C["bg"])
        self.side_frame.columnconfigure((0, 1), weight=1, uniform="p")
        self.side_frame.rowconfigure(1, weight=1)
        self.lbl_a = tk.Label(self.side_frame, text="ASLI", bg=C["card2"], fg=C["text"],
                              font=(FONT, 9, "bold"), pady=5)
        self.lbl_b = tk.Label(self.side_frame, text="HASIL", bg=C["accent"], fg="white",
                              font=(FONT, 9, "bold"), pady=5)
        self.lbl_a.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.lbl_b.grid(row=0, column=1, sticky="ew", padx=(4, 0))
        mkcv = lambda p: tk.Canvas(p, bg=C["canvas"], highlightthickness=1, highlightbackground=C["border"])
        self.cv_a, self.cv_b = mkcv(self.side_frame), mkcv(self.side_frame)
        self.cv_a.grid(row=1, column=0, sticky="nsew", padx=(0, 4))
        self.cv_b.grid(row=1, column=1, sticky="nsew", padx=(4, 0))

        # mode slider
        self.slider_frame = tk.Frame(self.view, bg=C["bg"])
        self.cv_s = mkcv(self.slider_frame)
        self.cv_s.pack(fill="both", expand=True)

        for cv in (self.cv_a, self.cv_b, self.cv_s):
            self._bind_view(cv)
        self._show_mode()

    def _bind_view(self, cv):
        """Pasang interaksi mouse: zoom, pan, handle slider, info piksel."""
        cv.bind("<Configure>", lambda e: self.request_draw())
        cv.bind("<MouseWheel>", self._on_wheel)
        cv.bind("<Button-4>", self._on_wheel)
        cv.bind("<Button-5>", self._on_wheel)
        cv.bind("<ButtonPress-1>", self._press)
        cv.bind("<B1-Motion>", self._motion_drag)
        cv.bind("<ButtonRelease-1>", lambda e: (setattr(self, "_drag", None), e.widget.config(cursor="")))
        cv.bind("<Motion>", self._on_hover)
        cv.bind("<Leave>", lambda e: self.pix_var.set(""))
        cv.bind("<Double-Button-1>", lambda e: self.fit())

    def _bind_keys(self):
        r = self.root
        r.bind("<Control-o>", lambda e: self.open_image())
        r.bind("<Control-s>", lambda e: self.save_image())
        r.bind("<Control-S>", lambda e: self.save_image_as())
        r.bind("<Control-z>", lambda e: self.undo())
        r.bind("<Control-y>", lambda e: self.redo())
        r.bind("<Control-0>", lambda e: self.fit())
        r.bind("<Control-equal>", lambda e: self.zoom_by(1.25))
        r.bind("<Control-plus>", lambda e: self.zoom_by(1.25))
        r.bind("<Control-minus>", lambda e: self.zoom_by(1 / 1.25))
        r.bind("<F2>", lambda e: self.set_mode("slider" if self.mode.get() == "side" else "side"))

    # ==================================================================
    # Notifikasi & status
    # ==================================================================
    def toast(self, text, kind="info", ms=3000):
        """Notifikasi singkat melayang di atas area tampilan + status bar."""
        color = {"info": C["accent"], "ok": C["ok"], "warn": C["warn"], "err": C["err"]}[kind]
        icon = {"info": "ℹ", "ok": "✔", "warn": "⚠", "err": "✖"}[kind]
        if not hasattr(self, "_toast"):
            self._toast = tk.Label(self.view, font=(FONT, 10, "bold"), padx=16, pady=8, fg="white")
        self._toast.config(text=f"{icon}  {text}", bg=color)
        self._toast.place(relx=0.5, y=40, anchor="n")
        self._toast.lift()
        self.status_var.set(text)
        self.status_dot.config(fg=color)
        if self._toast_job:
            self.root.after_cancel(self._toast_job)
        self._toast_job = self.root.after(ms, self._toast.place_forget)

    def _need_image(self):
        """Pastikan ada citra; jika belum, beri petunjuk jelas dan sorot tombol Open."""
        if self.current is None:
            self.toast("Belum ada gambar. Klik 📂 Open (Ctrl+O) untuk membuka gambar dulu.", "warn", 4000)
            self._flash(self.b_open)
            return False
        return True

    def _flash(self, btn, n=4):
        if n <= 0:
            btn._paint(False)
            return
        btn.config(bg=C["warn"] if n % 2 == 0 else C["accent"])
        self.root.after(160, lambda: self._flash(btn, n - 1))

    # ==================================================================
    # Operasi file
    # ==================================================================
    def _confirm_discard(self):
        """Jika ada hasil belum disimpan, tanyakan dulu. True = lanjut."""
        if self.current is not None and self.current is not self.saved_arr and self.idx > 0:
            ans = messagebox.askyesnocancel("Simpan perubahan?", "Hasil pengolahan belum disimpan.\n"
                                            "Simpan sebelum melanjutkan?")
            if ans is None:
                return False
            if ans:
                self.save_image()
                return self.current is self.saved_arr
        return True

    def open_image(self):
        """Buka citra dari direktori (riwayat direset)."""
        if not self._confirm_discard():
            return
        path = filedialog.askopenfilename(title="Open Image", filetypes=FILETYPES)
        if not path:
            return
        try:
            img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
            arr = np.array(img)
        except Exception as e:
            messagebox.showerror("Gagal membuka citra", f"File tidak dapat dibuka:\n{e}")
            return
        self.states = [("Citra asli", arr)]
        self.idx, self.preview = 0, None
        self.source_path, self.save_path, self.saved_arr = path, None, arr
        self.zoom, self.pan = 1.0, [0.0, 0.0]
        self._cache.clear()
        self._after_change()
        self.toast(f"{os.path.basename(path)} dibuka ({arr.shape[1]}×{arr.shape[0]} px). Pilih menu untuk mulai mengolah.", "ok")

    def save_image(self):
        """Simpan hasil ke file hasil sebelumnya (atau minta nama bila belum ada)."""
        if not self._need_image():
            return
        if self.save_path is None:
            return self.save_image_as()
        self._write(self.save_path)

    def save_image_as(self):
        """Simpan hasil ke lokasi/nama baru."""
        if not self._need_image():
            return
        stem = os.path.splitext(os.path.basename(self.source_path or "citra"))[0]
        path = filedialog.asksaveasfilename(
            title="Save As", defaultextension=".png", initialfile=f"{stem}_hasil.png",
            filetypes=[("PNG", "*.png"), ("JPEG", "*.jpg *.jpeg"), ("BMP", "*.bmp")])
        if path:
            self._write(path)

    def _write(self, path):
        try:
            Image.fromarray(self.current).save(path)
        except Exception as e:
            messagebox.showerror("Gagal menyimpan", f"Citra tidak dapat disimpan:\n{e}")
            return
        self.save_path, self.saved_arr = path, self.current
        self._update_title()
        self.toast(f"Tersimpan: {path}", "ok")

    def save_comparison(self):
        """Simpan gambar perbandingan (Asli | Hasil) lengkap dengan label."""
        if not self._need_image():
            return
        base, res = self._base(), self.current
        bh = base.shape[0]
        rimg = Image.fromarray(res)
        rimg = rimg.resize((max(1, round(res.shape[1] * bh / res.shape[0])), bh), BILINEAR)
        bimg = Image.fromarray(base)
        gap, head = 24, 56
        out = Image.new("RGB", (bimg.width + rimg.width + gap, bh + head), (17, 26, 46))
        out.paste(bimg, (0, head))
        out.paste(rimg, (bimg.width + gap, head))
        d = ImageDraw.Draw(out)
        try:
            f = ImageFont.truetype("arial.ttf", 30)
        except Exception:
            f = ImageFont.load_default()
        d.text((12, 10), self._base_name(), fill=(138, 155, 189), font=f)
        d.text((bimg.width + gap + 12, 10), "HASIL: " + self.states[self.idx][0], fill=(59, 130, 246), font=f)
        path = filedialog.asksaveasfilename(title="Simpan Perbandingan", defaultextension=".png",
                                            initialfile="perbandingan.png",
                                            filetypes=[("PNG", "*.png"), ("JPEG", "*.jpg")])
        if path:
            try:
                out.save(path)
                self.toast(f"Perbandingan tersimpan: {path}", "ok")
            except Exception as e:
                messagebox.showerror("Gagal menyimpan", str(e))

    def exit_app(self):
        if self._confirm_discard():
            self.root.destroy()

    # ==================================================================
    # Menjalankan operasi
    # ==================================================================
    def _cmd(self, name, func, params):
        """Buat callback menu untuk satu operasi."""
        def handler():
            if self._need_image():
                self.run_op(name, func, list(params))
        return handler

    def run_op(self, name, func, params):
        """Kumpulkan parameter (dialog + pratinjau) lalu terapkan operasi."""
        fixed, dparams = {}, []
        for i, p in enumerate(params):
            if p.kind == "image":
                arr = self._ask_image(p.label)
                if arr is None:
                    return
                fixed[i] = arr
            else:
                dparams.append((i, p))

        def merge(vals):
            out = [None] * len(params)
            for i, v in fixed.items():
                out[i] = v
            for (i, _), v in zip(dparams, vals):
                out[i] = v
            return out

        if not dparams:
            self.apply(name, func, merge([]))
            return
        ParamDialog(self, name, [p for _, p in dparams],
                    on_preview=lambda vals: self.preview_op(func, merge(vals)),
                    on_apply=lambda vals: self.apply(name, func, merge(vals), vals))

    def _ask_image(self, prompt):
        path = filedialog.askopenfilename(title=prompt, filetypes=FILETYPES)
        if not path:
            return None
        try:
            return np.array(ImageOps.exif_transpose(Image.open(path)).convert("RGB"))
        except Exception as e:
            messagebox.showerror("Gagal membuka citra kedua", str(e))
            return None

    def preview_op(self, func, args):
        """Hitung pratinjau sementara. Mengembalikan teks error atau None."""
        try:
            res = func(self.current, *args)
        except NotImplementedError:
            return "Fitur ini belum diimplementasikan"
        except Exception as e:
            return str(e)
        self.preview = np.ascontiguousarray(res)
        self._refresh_view()
        return None

    def clear_preview(self, redraw=True):
        if self.preview is not None:
            self.preview = None
            if redraw:
                self._refresh_view()

    def apply(self, name, func, args, summary=None):
        """Terapkan operasi pada citra aktif dan tambahkan ke riwayat."""
        self.root.config(cursor="watch")
        self.status_var.set(f"Memproses {name}…")
        self.root.update_idletasks()
        t0 = time.perf_counter()
        try:
            res = np.ascontiguousarray(func(self.current, *args))
        except NotImplementedError:
            self.root.config(cursor="")
            self.toast("Fitur Segmentation belum diimplementasikan (placeholder).", "info")
            return
        except Exception as e:
            self.root.config(cursor="")
            self.toast(f"{name} gagal", "err")
            messagebox.showerror("Gagal memproses citra", f"{name}:\n{e}")
            return
        self.root.config(cursor="")
        dt = (time.perf_counter() - t0) * 1000
        label = name + (f" ({', '.join(fmt(v) for v in summary)})" if summary else "")
        self.preview = None
        del self.states[self.idx + 1:]
        self.states.append((label, res))
        if len(self.states) > MAX_STATES + 1:
            del self.states[1]
        self.idx = len(self.states) - 1
        self._cache.clear()
        self._after_change()
        self.toast(f"{label} diterapkan • {dt:.0f} ms • bandingkan Asli vs Hasil di panel", "ok")

    # ---- riwayat ----
    def undo(self):
        if self.idx > 0:
            self.goto(self.idx - 1, f"Undo: {self.states[self.idx][0]}")
        elif self.states:
            self.toast("Sudah di langkah paling awal.", "info")

    def redo(self):
        if 0 <= self.idx < len(self.states) - 1:
            self.goto(self.idx + 1, f"Redo: {self.states[self.idx + 1][0]}")
        elif self.states:
            self.toast("Tidak ada langkah untuk diulang.", "info")

    def reset(self):
        if self._need_image() and self.idx > 0:
            self.goto(0, "Kembali ke citra asli (Redo masih bisa dipakai)")

    def goto(self, i, msg=None):
        self.preview, self.idx = None, i
        self._after_change()
        if msg:
            self.toast(msg, "info", 2000)

    def _on_hist_select(self, e):
        if self._updating:
            return
        sel = self.hist.curselection()
        if sel and sel[0] != self.idx:
            self.goto(sel[0], f"Lompat ke langkah {sel[0]}: {self.states[sel[0]][0]}")

    # ==================================================================
    # Pembaruan tampilan
    # ==================================================================
    def _after_change(self):
        """Perbarui riwayat, tombol, info, judul, histogram, dan kanvas."""
        self._updating = True
        self.hist.delete(0, "end")
        for i, (name, _) in enumerate(self.states):
            self.hist.insert("end", f"  {i}.  {name}")
            self.hist.itemconfig(i, fg=C["text"] if i <= self.idx else C["dim"])
        if self.idx >= 0:
            self.hist.selection_set(self.idx)
            self.hist.see(self.idx)
        self._updating = False
        has = self.current is not None
        self.b_undo.set_enabled(has and self.idx > 0)
        self.b_redo.set_enabled(has and self.idx < len(self.states) - 1)
        self.b_reset.set_enabled(has and self.idx > 0)
        self._update_title()
        self._refresh_view()

    def _update_title(self):
        name = os.path.basename(self.source_path) if self.source_path else "tanpa gambar"
        dirty = "*" if self.current is not None and self.current is not self.saved_arr else ""
        self.root.title(f"{APP_NAME} — {name}{dirty}")

    def _refresh_view(self):
        """Perbarui label panel, info, histogram, lalu gambar ulang."""
        base, res = self._base(), self._shown()
        if base is not None:
            self.lbl_a.config(text=f"{self._base_name()}  •  {base.shape[1]}×{base.shape[0]}")
            tail = "  •  PRATINJAU (belum diterapkan)" if self.preview is not None else ""
            self.lbl_b.config(text=f"HASIL  •  {res.shape[1]}×{res.shape[0]}{tail}",
                              bg=C["warn"] if self.preview is not None else C["accent"],
                              fg="black" if self.preview is not None else "white")
            name = os.path.basename(self.source_path) if self.source_path else "-"
            self.info_vars["File"].set(name if len(name) < 22 else name[:20] + "…")
            o = self.original
            self.info_vars["Ukuran asli"].set(f"{o.shape[1]} × {o.shape[0]} px")
            self.info_vars["Ukuran hasil"].set(f"{res.shape[1]} × {res.shape[0]} px")
            self.info_vars["Langkah"].set(f"{self.idx} dari {len(self.states) - 1}")
        else:
            self.lbl_a.config(text="ASLI")
            self.lbl_b.config(text="HASIL", bg=C["accent"], fg="white")
            for v in self.info_vars.values():
                v.set("-")
        self.lbl_zoom.config(text=f"{round(self.zoom * 100)}%")
        self._draw_hist()
        self.request_draw()

    def set_mode(self, mode, redraw=True):
        self.mode.set(mode)
        self.b_side.set_active(mode == "side")
        self.b_slider.set_active(mode == "slider")
        if hasattr(self, "side_frame"):
            self._show_mode()
        if redraw:
            self.request_draw()

    def _show_mode(self):
        if self.mode.get() == "side":
            self.slider_frame.pack_forget()
            self.side_frame.pack(fill="both", expand=True)
        else:
            self.side_frame.pack_forget()
            self.slider_frame.pack(fill="both", expand=True)

    # ==================================================================
    # Zoom / pan
    # ==================================================================
    def fit(self):
        self.zoom, self.pan = 1.0, [0.0, 0.0]
        self.lbl_zoom.config(text="100%")
        self.request_draw()

    def zoom_by(self, f, event=None):
        new = min(max(self.zoom * f, 1.0), 40.0)
        if new == self.zoom:
            return
        cv = event.widget if event is not None else (self.cv_s if self.mode.get() == "slider" else self.cv_a)
        cw, ch = max(cv.winfo_width(), 1), max(cv.winfo_height(), 1)
        vx, vy = (event.x - cw / 2, event.y - ch / 2) if event is not None else (0.0, 0.0)
        r = new / self.zoom
        self.pan = [vx - r * (vx - self.pan[0]), vy - r * (vy - self.pan[1])]
        self.zoom = new
        if new <= 1.0001:
            self.pan = [0.0, 0.0]
        self._clamp_pan(cw, ch)
        self.lbl_zoom.config(text=f"{round(self.zoom * 100)}%")
        self.request_draw()

    def _clamp_pan(self, cw, ch):
        lx, ly = cw * self.zoom / 2, ch * self.zoom / 2
        self.pan = [min(max(self.pan[0], -lx), lx), min(max(self.pan[1], -ly), ly)]

    def _on_wheel(self, e):
        if self.current is None:
            return
        up = e.num == 4 or getattr(e, "delta", 0) > 0
        self.zoom_by(1.2 if up else 1 / 1.2, e)

    def _press(self, e):
        if self.current is None:
            self.open_image()
            return
        cw = max(e.widget.winfo_width(), 1)
        if e.widget is self.cv_s and (abs(e.x - self.slider * cw) < 18 or self.zoom <= 1.0001):
            self._drag = ("handle",)
            self._move_handle(e)
            return
        self._drag = ("pan", e.x, e.y, self.pan[:])
        if self.zoom > 1.0001:
            e.widget.config(cursor="fleur")

    def _motion_drag(self, e):
        if not self._drag:
            return
        if self._drag[0] == "handle":
            self._move_handle(e)
        elif self.zoom > 1.0001:
            _, x0, y0, p0 = self._drag
            self.pan = [p0[0] + e.x - x0, p0[1] + e.y - y0]
            self._clamp_pan(e.widget.winfo_width(), e.widget.winfo_height())
            self.request_draw()
        self._on_hover(e)

    def _move_handle(self, e):
        self.slider = min(max(e.x / max(e.widget.winfo_width(), 1), 0.0), 1.0)
        self.request_draw()

    # ==================================================================
    # Penggambaran
    # ==================================================================
    def _geom(self, shape, cw, ch):
        """Skala & koordinat kiri-atas tampilan (dalam koordinat citra)."""
        h, w = shape[:2]
        sc = min(cw / w, ch / h) * self.zoom
        x0 = w / 2 - (cw / 2 + self.pan[0]) / sc
        y0 = h / 2 - (ch / 2 + self.pan[1]) / sc
        return sc, x0, y0

    def _view_pil(self, arr, cw, ch):
        """Render bagian citra yang terlihat ke gambar PIL seukuran kanvas."""
        h, w = arr.shape[:2]
        sc, x0, y0 = self._geom(arr.shape, cw, ch)
        if self.zoom <= 1.0001:   # jalur cepat berkualitas tinggi (fit)
            nw, nh = max(1, round(w * sc)), max(1, round(h * sc))
            key = (id(arr), nw, nh)
            hit = self._cache.get(key)
            if hit is None:
                if len(self._cache) > 16:
                    self._cache.clear()
                small = Image.fromarray(arr).resize((nw, nh), LANCZOS if sc < 1 else BICUBIC)
                hit = self._cache[key] = (arr, small)
            canvas = Image.new("RGB", (cw, ch), BG_RGB)
            canvas.paste(hit[1], ((cw - nw) // 2, (ch - nh) // 2))
            return canvas
        res = NEAREST if sc >= 8 else BILINEAR   # piksel terlihat jelas saat zoom besar
        return Image.fromarray(arr).transform((cw, ch), AFFINE, (1 / sc, 0, x0, 0, 1 / sc, y0), res,
                                              fillcolor=BG_RGB)

    def request_draw(self):
        if self._draw_job is None:
            self._draw_job = self.root.after_idle(self._draw)

    def _res_for_slider(self, res, base):
        """Samakan ukuran hasil dengan pembanding (untuk mode slider)."""
        if res.shape == base.shape:
            return res
        key = ("rs", id(res), base.shape)
        hit = self._cache.get(key)
        if hit is None:
            im = Image.fromarray(res).resize((base.shape[1], base.shape[0]), BILINEAR)
            hit = self._cache[key] = (res, np.asarray(im))
        return hit[1]

    def _draw(self):
        self._draw_job = None
        base, res = self._base(), self._shown()
        if self.mode.get() == "side":
            self._draw_panel(self.cv_a, base)
            self._draw_panel(self.cv_b, res)
        else:
            self._draw_slider(base, res)

    def _put(self, cv, pil):
        photo = ImageTk.PhotoImage(pil)
        self._photos[cv] = photo
        cv.delete("img")
        cv.create_image(0, 0, anchor="nw", image=photo, tags="img")
        cv.tag_lower("img")

    def _draw_empty(self, cv):
        cv.delete("all")
        w, h = max(cv.winfo_width(), 2), max(cv.winfo_height(), 2)
        cv.create_text(w / 2, h / 2 - 34, text="🖼", font=(FONT, 40), fill=C["dim"], tags="ov")
        cv.create_text(w / 2, h / 2 + 18, text="Belum ada gambar", font=(FONT, 13, "bold"),
                       fill=C["muted"], tags="ov")
        cv.create_text(w / 2, h / 2 + 44, text="Klik di sini atau tekan Ctrl+O untuk membuka gambar",
                       font=(FONT, 10), fill=C["dim"], tags="ov")

    def _draw_panel(self, cv, arr):
        cw, ch = cv.winfo_width(), cv.winfo_height()
        if cw < 4 or ch < 4:
            return
        if arr is None:
            self._draw_empty(cv)
            return
        self._put(cv, self._view_pil(arr, cw, ch))
        cv.delete("ov")

    def _chip(self, cv, x, y, text, bg, fg="white", anchor="nw"):
        t = cv.create_text(x, y, text=text, fill=fg, font=(FONT, 9, "bold"), anchor=anchor, tags="ov")
        x1, y1, x2, y2 = cv.bbox(t)
        r = cv.create_rectangle(x1 - 8, y1 - 4, x2 + 8, y2 + 4, fill=bg, outline="", tags="ov")
        cv.tag_lower(r, t)

    def _draw_slider(self, base, res):
        cv = self.cv_s
        cw, ch = cv.winfo_width(), cv.winfo_height()
        if cw < 4 or ch < 4:
            return
        if base is None:
            self._draw_empty(cv)
            return
        res = self._res_for_slider(res, base)
        cv.delete("ov")
        va, vb = self._view_pil(base, cw, ch), self._view_pil(res, cw, ch)
        sx = int(self.slider * cw)
        out = vb.copy()
        if sx > 0:
            out.paste(va.crop((0, 0, sx, ch)), (0, 0))
        self._put(cv, out)
        cv.delete("ov")
        cv.create_line(sx, 0, sx, ch, fill="white", width=2, tags="ov")
        cv.create_oval(sx - 17, ch / 2 - 17, sx + 17, ch / 2 + 17, fill=C["accent"], outline="white", width=2, tags="ov")
        cv.create_text(sx, ch / 2, text="◀▶", fill="white", font=(FONT, 9, "bold"), tags="ov")
        self._chip(cv, 16, 14, self._base_name(), C["card2"])
        pv = self.preview is not None
        self._chip(cv, cw - 16, 14, "HASIL • PRATINJAU" if pv else "HASIL",
                   C["warn"] if pv else C["accent"], "black" if pv else "white", anchor="ne")

    def _draw_hist(self):
        cv = self.cv_hist
        cv.delete("all")
        w, h = max(cv.winfo_width(), 10), max(cv.winfo_height(), 10)
        res = self._shown()
        if res is None:
            cv.create_text(w / 2, h / 2, text="(belum ada citra)", fill=C["dim"], font=(FONT, 9))
            return
        flat = res.reshape(-1, 3)
        if flat.shape[0] > 400_000:
            flat = flat[:: flat.shape[0] // 400_000]
        hs = [np.bincount(flat[:, c], minlength=256).astype(float) for c in range(3)]
        top = max(np.percentile(np.concatenate(hs), 99.5), 1.0)
        for g in range(1, 4):
            cv.create_line(0, h * g / 4, w, h * g / 4, fill=C["border"])
        for hist, col in zip(hs, ("#ef4444", "#22c55e", "#3b82f6")):
            pts = []
            for i in range(256):
                pts += [i / 255 * (w - 2) + 1, h - 2 - min(hist[i] / top, 1.0) * (h - 6)]
            cv.create_line(*pts, fill=col, width=1)

    # ==================================================================
    # Info piksel saat hover
    # ==================================================================
    def _on_hover(self, e):
        base = self._base()
        if base is None:
            return
        res = self._shown()
        if self.mode.get() == "slider":
            res = self._res_for_slider(res, base)
        cw, ch = max(e.widget.winfo_width(), 1), max(e.widget.winfo_height(), 1)
        parts = []
        for name, arr in (self._base_name().title(), base), ("Hasil", res):
            sc, x0, y0 = self._geom(arr.shape, cw, ch)
            ix, iy = int(x0 + e.x / sc), int(y0 + e.y / sc)
            if 0 <= ix < arr.shape[1] and 0 <= iy < arr.shape[0]:
                r, g, b = arr[iy, ix]
                parts.append(f"{name} ({ix},{iy}) RGB[{r:3d},{g:3d},{b:3d}]")
            else:
                parts.append(f"{name} —")
        self.pix_var.set("    ".join(parts))

    # ==================================================================
    # About
    # ==================================================================
    def show_about(self):
        """Jendela Info Tim Developer bertema gelap."""
        w = tk.Toplevel(self.root)
        w.title("Info Tim Developer")
        w.configure(bg=C["card"])
        w.transient(self.root)
        w.resizable(False, False)
        tk.Label(w, text="ℹ  Info Tim Developer", bg=C["accent"], fg="white", font=(FONT, 12, "bold"),
                 anchor="w", padx=18, pady=10).pack(fill="x")
        body = tk.Frame(w, bg=C["card"], padx=24, pady=16)
        body.pack()
        tk.Label(body, text=APP_NAME, bg=C["card"], fg=C["text"], font=(FONT, 13, "bold")).pack(anchor="w")
        tk.Label(body, text=f"copyright © {TEAM} ({YEAR})", bg=C["card"], fg=C["muted"],
                 font=(FONT, 9)).pack(anchor="w", pady=(0, 12))
        tk.Label(body, text="ANGGOTA TIM", bg=C["card"], fg=C["muted"], font=(FONT, 9, "bold")).pack(anchor="w")
        for m in MEMBERS:
            tk.Label(body, text="•  " + m, bg=C["card"], fg=C["text"], font=(FONT, 10)).pack(anchor="w", pady=1)
        row = tk.Frame(w, bg=C["card"], padx=24, pady=14)
        row.pack(fill="x")
        FlatButton(row, "Github", lambda: webbrowser.open(GITHUB_URL)).pack(side="left", padx=(0, 6))
        FlatButton(row, "Youtube", lambda: webbrowser.open(YOUTUBE_URL)).pack(side="left")
        FlatButton(row, "Tutup", w.destroy, kind="accent", padx=18).pack(side="right")
        w.bind("<Escape>", lambda e: w.destroy())


if __name__ == "__main__":
    root = tk.Tk()
    app = ImageProcessingApp(root)
    root.mainloop()

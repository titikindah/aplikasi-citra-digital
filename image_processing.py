"""
image_processing.py
===================
Kumpulan fungsi pengolahan citra digital (modular).

Konvensi:
- Semua fungsi menerima `img` berupa array NumPy uint8 berformat RGB
  (H x W x 3) dan mengembalikan array NumPy uint8 RGB (H x W x 3).
- Fungsi tidak mengubah input asli (selalu mengembalikan array baru).
"""
import cv2
import numpy as np


# ======================================================================
# Utilitas
# ======================================================================
def _clip(arr):
    """Batasi nilai ke rentang 0..255 lalu ubah ke uint8."""
    return np.clip(arr, 0, 255).astype(np.uint8)


def _to_rgb(arr):
    """Pastikan array 3 kanal (gambar 1 kanal diubah menjadi RGB)."""
    if arr.ndim == 2:
        return cv2.cvtColor(arr, cv2.COLOR_GRAY2RGB)
    return arr


def _gray(img):
    """RGB -> grayscale (1 kanal, uint8)."""
    return cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)


def _normalize_uint8(arr):
    """Normalisasi array float apa pun ke 0..255 (untuk hasil gradien dll)."""
    arr = np.abs(arr.astype(np.float64))
    m = arr.max()
    if m > 0:
        arr = arr / m * 255.0
    return arr.astype(np.uint8)


def parse_kernel(text):
    """
    Ubah string kernel menjadi array NumPy.
    Format: baris dipisah ';', elemen dipisah ','.
    Contoh: "0,-1,0;-1,5,-1;0,-1,0"
    """
    rows = [[float(v) for v in r.split(",")] for r in text.strip().split(";")]
    k = np.array(rows, dtype=np.float64)
    if k.ndim != 2 or k.shape[0] != k.shape[1] or k.shape[0] % 2 == 0:
        raise ValueError("Kernel harus persegi dengan ukuran ganjil (3x3, 5x5, ...)")
    return k


# ======================================================================
# BASIC OPS
# ======================================================================
def negative(img):
    """Citra negatif: s = 255 - r."""
    return 255 - img


# ---- Arithmetics ----
def arith_add(img, value):
    """Penjumlahan: tiap piksel + value."""
    return _clip(img.astype(np.float64) + value)


def arith_subtract(img, value):
    """Pengurangan: tiap piksel - value."""
    return _clip(img.astype(np.float64) - value)


def arith_multiply(img, value):
    """Perkalian: tiap piksel * value."""
    return _clip(img.astype(np.float64) * value)


def arith_divide(img, value):
    """Pembagian: tiap piksel / value (value tidak boleh 0)."""
    if value == 0:
        raise ValueError("Pembagi tidak boleh 0")
    return _clip(img.astype(np.float64) / value)


# ---- Boolean ----
def bool_not(img):
    """Operasi NOT (bitwise) pada citra."""
    return cv2.bitwise_not(img)


def _match_size(img, other):
    """Samakan ukuran citra kedua dengan citra pertama."""
    other = _to_rgb(other)
    if other.shape[:2] != img.shape[:2]:
        other = cv2.resize(other, (img.shape[1], img.shape[0]))
    return other


def bool_and(img, other):
    """Operasi AND antara citra aktif dan citra kedua."""
    return cv2.bitwise_and(img, _match_size(img, other))


def bool_or(img, other):
    """Operasi OR antara citra aktif dan citra kedua."""
    return cv2.bitwise_or(img, _match_size(img, other))


def bool_xor(img, other):
    """Operasi XOR antara citra aktif dan citra kedua."""
    return cv2.bitwise_xor(img, _match_size(img, other))


# ---- Geometrics ----
def translation(img, tx, ty):
    """Translasi (geser) sebesar tx (horizontal) dan ty (vertikal) piksel."""
    h, w = img.shape[:2]
    M = np.float32([[1, 0, tx], [0, 1, ty]])
    return cv2.warpAffine(img, M, (w, h))


def rotation(img, angle):
    """Rotasi terhadap pusat citra (derajat, positif = berlawanan jarum jam)."""
    h, w = img.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    return cv2.warpAffine(img, M, (w, h))


def zooming(img, factor):
    """Zoom in/out dengan faktor skala (>1 memperbesar, <1 memperkecil)."""
    if factor <= 0:
        raise ValueError("Faktor zoom harus > 0")
    interp = cv2.INTER_CUBIC if factor > 1 else cv2.INTER_AREA
    return cv2.resize(img, None, fx=factor, fy=factor, interpolation=interp)


def flipping(img, mode):
    """Flip citra. mode: 'horizontal', 'vertical', atau 'both'."""
    mode = mode.strip().lower()
    codes = {"horizontal": 1, "vertical": 0, "both": -1}
    if mode not in codes:
        raise ValueError("Mode harus: horizontal / vertical / both")
    return cv2.flip(img, codes[mode])


def cropping(img, x1, y1, x2, y2):
    """Potong citra pada area (x1,y1) sampai (x2,y2)."""
    h, w = img.shape[:2]
    x1, x2 = sorted((max(0, x1), min(w, x2)))
    y1, y2 = sorted((max(0, y1), min(h, y2)))
    if x2 - x1 < 1 or y2 - y1 < 1:
        raise ValueError("Area crop tidak valid")
    return img[y1:y2, x1:x2].copy()


# ---- Lainnya ----
def thresholding(img, t):
    """Thresholding global. Jika t = 0 dipakai metode Otsu. Hasil: biner (0/255)."""
    g = _gray(img)
    if t == 0:
        _, b = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    else:
        _, b = cv2.threshold(g, t, 255, cv2.THRESH_BINARY)
    return _to_rgb(b)


def convolution(img, kernel_text):
    """Konvolusi spasial dengan kernel buatan pengguna (lihat parse_kernel)."""
    k = parse_kernel(kernel_text)
    return _clip(cv2.filter2D(img.astype(np.float32), -1, k.astype(np.float32)))


def fourier_transform(img):
    """Tampilkan spektrum magnitudo (skala log, terpusat) dari FFT 2D."""
    f = np.fft.fftshift(np.fft.fft2(_gray(img).astype(np.float64)))
    mag = np.log1p(np.abs(f))
    mag = mag / mag.max() * 255
    return _to_rgb(mag.astype(np.uint8))


# ---- Colouring ----
def colour_binary(img, t=127):
    """Konversi ke citra biner (hitam-putih) dengan threshold t."""
    return thresholding(img, t)


def colour_grayscale(img):
    """Konversi ke grayscale (ditampilkan sebagai 3 kanal sama)."""
    return _to_rgb(_gray(img))


def colour_rgb(img):
    """Tampilkan kanal R, G, B terpisah berdampingan (montase)."""
    z = np.zeros_like(img[..., 0])
    r = np.dstack([img[..., 0], z, z])
    g = np.dstack([z, img[..., 1], z])
    b = np.dstack([z, z, img[..., 2]])
    return np.hstack([r, g, b])


def colour_hsv(img):
    """Konversi RGB -> HSV (kanal H,S,V ditampilkan sebagai kanal R,G,B)."""
    return cv2.cvtColor(img, cv2.COLOR_RGB2HSV)


def colour_cmy(img):
    """Konversi RGB -> CMY: C = 255-R, M = 255-G, Y = 255-B."""
    return 255 - img


def colour_yuv(img):
    """Konversi RGB -> YUV (kanal Y,U,V ditampilkan sebagai kanal R,G,B)."""
    return cv2.cvtColor(img, cv2.COLOR_RGB2YUV)


def colour_yiq(img):
    """Konversi RGB -> YIQ memakai matriks transformasi NTSC."""
    m = np.array([[0.299, 0.587, 0.114],
                  [0.596, -0.274, -0.322],
                  [0.211, -0.523, 0.312]])
    yiq = img.astype(np.float64) @ m.T
    yiq[..., 1] += 128   # geser agar I dan Q yang negatif tetap terlihat
    yiq[..., 2] += 128
    return _clip(yiq)


def colour_pseudo(img):
    """Pseudo-colouring: grayscale dipetakan ke colormap JET."""
    c = cv2.applyColorMap(_gray(img), cv2.COLORMAP_JET)
    return cv2.cvtColor(c, cv2.COLOR_BGR2RGB)


# ======================================================================
# ENHANCEMENT
# ======================================================================
def brightness(img, value):
    """Ubah kecerahan: tambah offset `value` (-255..255)."""
    return _clip(img.astype(np.float64) + value)


def contrast(img, factor):
    """Ubah kontras terhadap nilai tengah 128: s = factor*(r-128)+128."""
    return _clip(factor * (img.astype(np.float64) - 128) + 128)


def hist_equalization(img):
    """Ekualisasi histogram pada kanal luminansi (Y) agar warna tetap wajar."""
    yuv = cv2.cvtColor(img, cv2.COLOR_RGB2YUV)
    yuv[..., 0] = cv2.equalizeHist(yuv[..., 0])
    return cv2.cvtColor(yuv, cv2.COLOR_YUV2RGB)


# ---- Smoothing: Spatial ----
def lowpass_filter(img, ksize=5):
    """Lowpass (mean/average filter) dengan kernel ksize x ksize."""
    return cv2.blur(img, (ksize, ksize))


def median_filter(img, ksize=5):
    """Median filter (ksize harus ganjil) - efektif untuk noise impuls."""
    if ksize % 2 == 0:
        ksize += 1
    return cv2.medianBlur(img, ksize)


# ---- Sharpening: Spatial ----
def highpass_filter(img):
    """Highpass: citra asli dikurangi hasil lowpass (+128 agar terlihat)."""
    low = cv2.GaussianBlur(img, (5, 5), 0).astype(np.float64)
    return _clip(img.astype(np.float64) - low + 128)


def highboost_filter(img, k=2.0):
    """Highboost: asli + k * (asli - blur). k>1 = highboost, k=1 = unsharp."""
    blur = cv2.GaussianBlur(img, (5, 5), 0).astype(np.float64)
    f = img.astype(np.float64)
    return _clip(f + k * (f - blur))


# ---- Frequency domain ----
def _distance_grid(shape):
    """Grid jarak D(u,v) dari pusat spektrum."""
    h, w = shape
    u = np.arange(h) - h / 2
    v = np.arange(w) - w / 2
    V, U = np.meshgrid(v, u)
    return np.sqrt(U ** 2 + V ** 2)


def _freq_filter(img, H):
    """Terapkan filter frekuensi H (fungsi dari grid D) pada tiap kanal."""
    h, w = img.shape[:2]
    Hmask = H(_distance_grid((h, w)))
    out = np.zeros(img.shape, np.float64)
    for c in range(3):
        F = np.fft.fftshift(np.fft.fft2(img[..., c].astype(np.float64)))
        out[..., c] = np.real(np.fft.ifft2(np.fft.ifftshift(F * Hmask)))
    return _clip(out)


def ilpf(img, d0):
    """Ideal Lowpass Filter dengan cutoff d0."""
    return _freq_filter(img, lambda D: (D <= d0).astype(np.float64))


def blpf(img, d0, n=2):
    """Butterworth Lowpass Filter: H = 1/(1+(D/d0)^(2n))."""
    return _freq_filter(img, lambda D: 1.0 / (1.0 + (D / d0) ** (2 * n)))


def ihpf(img, d0):
    """Ideal Highpass Filter dengan cutoff d0."""
    return _freq_filter(img, lambda D: (D > d0).astype(np.float64))


def bhpf(img, d0, n=2):
    """Butterworth Highpass Filter: H = 1/(1+(d0/D)^(2n))."""
    return _freq_filter(
        img, lambda D: 1.0 / (1.0 + (d0 / np.maximum(D, 1e-6)) ** (2 * n)))


def geometric_correction(img, k1):
    """
    Koreksi distorsi lensa radial (barrel/pincushion).
    k1 > 0 mengoreksi barrel, k1 < 0 mengoreksi pincushion (rentang -1..1).
    """
    h, w = img.shape[:2]
    cx, cy = w / 2.0, h / 2.0
    ys, xs = np.indices((h, w), dtype=np.float32)
    xn, yn = (xs - cx) / cx, (ys - cy) / cy
    r2 = xn ** 2 + yn ** 2
    scale = 1 + k1 * r2
    map_x = (xn * scale * cx + cx).astype(np.float32)
    map_y = (yn * scale * cy + cy).astype(np.float32)
    return cv2.remap(img, map_x, map_y, cv2.INTER_LINEAR)


# ======================================================================
# NOISE
# ======================================================================
def gaussian_noise(img, mean=0, sigma=25):
    """Noise Gaussian dengan mean dan standar deviasi sigma."""
    return _clip(img + np.random.normal(mean, sigma, img.shape))


def rayleigh_noise(img, scale=25):
    """Noise Rayleigh dengan parameter skala."""
    return _clip(img + np.random.rayleigh(scale, img.shape))


def erlang_noise(img, shape_k=2, scale=15):
    """Noise Erlang (Gamma): shape_k bilangan bulat, scale = 1/rate."""
    return _clip(img + np.random.gamma(int(shape_k), scale, img.shape))


def exponential_noise(img, scale=25):
    """Noise Eksponensial dengan parameter skala (1/lambda)."""
    return _clip(img + np.random.exponential(scale, img.shape))


def uniform_noise(img, low=-30, high=30):
    """Noise Uniform pada rentang [low, high]."""
    return _clip(img + np.random.uniform(low, high, img.shape))


def impulse_noise(img, prob=0.05):
    """Noise impuls (salt & pepper) dengan probabilitas total `prob`."""
    out = img.copy()
    r = np.random.rand(*img.shape[:2])
    out[r < prob / 2] = 0
    out[(r >= prob / 2) & (r < prob)] = 255
    return out


# ======================================================================
# EDGE DETECTION
# ======================================================================
def _kernel_edge(img, kx, ky):
    """Magnitudo gradien dari dua kernel (x dan y) pada citra grayscale."""
    g = _gray(img).astype(np.float32)
    gx = cv2.filter2D(g, -1, np.array(kx, np.float32))
    gy = cv2.filter2D(g, -1, np.array(ky, np.float32))
    return _to_rgb(_normalize_uint8(np.hypot(gx, gy)))


def sobel(img):
    """Deteksi tepi Sobel (gradien orde-1)."""
    return _kernel_edge(img, [[-1, 0, 1], [-2, 0, 2], [-1, 0, 1]],
                        [[-1, -2, -1], [0, 0, 0], [1, 2, 1]])


def prewitt(img):
    """Deteksi tepi Prewitt (gradien orde-1)."""
    return _kernel_edge(img, [[-1, 0, 1], [-1, 0, 1], [-1, 0, 1]],
                        [[-1, -1, -1], [0, 0, 0], [1, 1, 1]])


def roberts(img):
    """Deteksi tepi Roberts Cross (gradien orde-1, kernel 2x2 pada 3x3)."""
    return _kernel_edge(img, [[0, 0, 0], [0, 1, 0], [0, 0, -1]],
                        [[0, 0, 0], [0, 0, 1], [0, -1, 0]])


def laplacian(img):
    """Deteksi tepi Laplacian (gradien orde-2)."""
    g = cv2.GaussianBlur(_gray(img), (3, 3), 0)
    return _to_rgb(_normalize_uint8(cv2.Laplacian(g, cv2.CV_64F, ksize=3)))


def log_edge(img, sigma=1.4):
    """Laplacian of Gaussian (LoG): Gaussian blur lalu Laplacian."""
    ks = int(6 * sigma) | 1   # ukuran kernel ganjil
    g = cv2.GaussianBlur(_gray(img), (ks, ks), sigma)
    return _to_rgb(_normalize_uint8(cv2.Laplacian(g, cv2.CV_64F, ksize=3)))


def canny(img, low=100, high=200):
    """Deteksi tepi Canny dengan dua threshold (low, high)."""
    return _to_rgb(cv2.Canny(_gray(img), int(low), int(high)))


def compass(img):
    """Deteksi tepi Compass (Kirsch): maksimum respons dari 8 arah."""
    base = [[5, 5, 5], [-3, 0, -3], [-3, -3, -3]]
    # kernel diputar 45 derajat dengan menggeser elemen pada tepi 3x3
    ring_idx = [(0, 0), (0, 1), (0, 2), (1, 2), (2, 2), (2, 1), (2, 0), (1, 0)]
    vals = [base[r][c] for r, c in ring_idx]
    g = _gray(img).astype(np.float32)
    best = np.zeros_like(g)
    for s in range(8):
        k = np.zeros((3, 3), np.float32)
        for i, (r, c) in enumerate(ring_idx):
            k[r, c] = vals[(i - s) % 8]
        best = np.maximum(best, cv2.filter2D(g, -1, k))
    return _to_rgb(_normalize_uint8(best))


# ======================================================================
# SEGMENTATION (placeholder)
# ======================================================================
def segmentation_placeholder(img):
    """Placeholder segmentasi - belum diimplementasikan."""
    raise NotImplementedError("Fitur Segmentasi belum diimplementasikan.")

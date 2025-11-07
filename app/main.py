"""
Titik Masuk Utama (Main Entrypoint) untuk Aplikasi FastAPI.

File ini bertanggung jawab untuk:
1. Membuat instance aplikasi FastAPI.
2. Menerapkan pengaturan middleware (seperti CORS).
3. Memuat dan mendaftarkan modul router API (dari app/api/router.py).
4. (Opsional) Mendefinisikan event 'startup' atau 'shutdown'.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api import router as api_router


# Membuat instance aplikasi FastAPI utama
app = FastAPI(
    title="MTF Signal Service",
    description="Layanan API untuk Analisis Multi-Timeframe dan Sinyal Trading.",
    version="0.1.0"
)

# === Pengaturan Middleware ===

# Mengatur CORS (Cross-Origin Resource Sharing)
# Ini PENTING agar frontend Vanilla JS kita (yang berjalan di domain berbeda)
# diizinkan untuk memanggil API ini.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Izinkan semua origin (untuk pengembangan).
    # Nanti kita bisa ganti jadi: ["http://localhost:8080", "https://domain-frontend-anda.com"]
    allow_credentials=True,
    allow_methods=["GET", "POST"], # Hanya izinkan metode yang kita pakai
    allow_headers=["*"], # Izinkan semua header
)


# === Pendaftaran Router API ===
# Di sinilah kita menghubungkan "resepsionis" (main.py) 
# dengan "operator telepon" (router.py)
app.include_router(api_router.router, prefix="/api/v1")


# === Endpoint Health Check Sederhana ===
# Endpoint dasar untuk memeriksa apakah server berjalan.
@app.get("/health", tags=["Monitoring"])
def read_root():
    """
    Endpoint 'Health Check'.
    Mengembalikan status "ok" jika server API hidup dan responsif.
    """
    return {"status": "ok", "message": "MTF Signal Service is running"}
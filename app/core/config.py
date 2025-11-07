"""
Manajemen Konfigurasi Pusat untuk Aplikasi Sinyal MTF.

File ini bertanggung jawab untuk memuat semua variabel lingkungan 
dan pengaturan konfigurasi dari file .env.

Ini menggunakan Pydantic's BaseSettings untuk secara otomatis membaca,
memvalidasi tipe data, dan menyediakan pengaturan ini sebagai 
objek Python tunggal (`settings`) yang dapat diimpor di seluruh aplikasi.

Mengapa:
1.  Sentralisasi: Semua konfigurasi ada di satu tempat.
2.  Keamanan: Memisahkan rahasia (di .env) dari kode.
3.  Validasi: Memastikan variabel yang diperlukan ada (misal, API key) 
    saat aplikasi pertama kali dimulai.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict
from functools import lru_cache

class Settings(BaseSettings):
    """
    Mendefinisikan skema untuk semua pengaturan aplikasi.
    Pydantic akan secara otomatis mencari variabel lingkungan 
    atau variabel di dalam file .env yang sesuai dengan nama atribut ini.
    """
    
    # --- Kunci API Rahasia (Dibaca dari .env) ---

    # Kunci API Binance untuk otentikasi
    # Digunakan di: services/fetcher.py
    BINANCE_API_KEY: str

    # Kunci Rahasia Binance untuk otentikasi
    # Digunakan di: services/fetcher.py
    BINANCE_API_SECRET: str

    # Kunci API untuk Google Gemini
    # Digunakan di: services/ai_analysis.py
    GEMINI_API_KEY: str

    # --- Pengaturan Endpoint (Dibaca dari .env) ---

    # Base URL untuk API Binance Futures
    # Digunakan di: services/fetcher.py
    BINANCE_FUTURES_API_URL: str = "https://fapi.binance.com"

    # --- Pengaturan Logika (Dibaca dari .env) ---

    # Filter volume minimum (dalam USDT) untuk memproses sebuah pair
    # Digunakan di: api/router.py
    MINIMUM_VOLUME_THRESHOLD: int = 30000000

    # --- [TAMBAHAN BARU] Parameter Strategi (Tuning) ---
    
    # RSI
    RSI_LENGTH: int = 14
    RSI_OVERSOLD: int = 30
    RSI_OVERBOUGHT: int = 70
    RSI_MIDLINE: int = 50

    # MACD
    MACD_FAST_PERIOD: int = 12
    MACD_SLOW_PERIOD: int = 26
    MACD_SIGNAL_PERIOD: int = 9

    # Stochastic
    STOCH_K_PERIOD: int = 14
    STOCH_D_PERIOD: int = 3
    STOCH_SMOOTH_K: int = 3
    STOCH_OVERSOLD: int = 20
    STOCH_OVERBOUGHT: int = 80

    # ATR
    ATR_LENGTH: int = 14
    
    # 15M EMA Entry
    EMA_15M_ENTRY_LENGTH: int = 20


    # Konfigurasi Pydantic untuk memberi tahu cara memuat pengaturan
    model_config = SettingsConfigDict(
        env_file=".env",     # Secara eksplisit menunjuk ke file .env
        env_file_encoding='utf-8', # Menentukan encoding file
        extra='ignore'       # Mengabaikan variabel ekstra di .env
    )

@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """
    Fungsi 'getter' yang di-cache untuk mengembalikan instance Settings.
    
    Menggunakan @lru_cache (cache) memastikan bahwa file .env hanya 
    dibaca satu kali saat aplikasi dimulai, bukan setiap kali 
    pengaturan diimpor. Ini sangat efisien.
    
    Returns:
        Settings: Instance objek konfigurasi yang terisi.
    """
    return Settings()


# --- Instance Tunggal ---
# Impor 'settings' ini di modul lain di seluruh aplikasi Anda
# untuk mengakses konfigurasi.
#
# Contoh di file lain:
# from app.core.config import settings
#
# print(settings.BINANCE_API_KEY)
# print(settings.MINIMUM_VOLUME_THRESHOLD)
#
settings = get_settings()
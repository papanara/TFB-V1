"""
Layanan Pengambilan Data (Fetcher Service) - V2 (Refaktor)

Modul ini telah di-refaktor untuk mendukung "Filter Bertingkat"
(Sequential Filtering) yang efisien.

Perubahan:
- Menghapus 'get_all_market_data()'.
- Membuat 2 fungsi baru: 'get_4h_data_batch()' dan 
  'get_remaining_data_batch()'.
- Ini memungkinkan router untuk mengambil HANYA data 4H di Tahap 1, 
  memfilter, lalu mengambil sisa data di Tahap 2.
"""

import httpx
import asyncio
from typing import List, Dict, Any

from app.core.config import settings

# --- Klien HTTP & Semaphore (Tidak Berubah) ---
client = httpx.AsyncClient(
    base_url=settings.BINANCE_FUTURES_API_URL,
    timeout=10.0
)
CONCURRENT_REQUEST_LIMIT = 15
semaphore = asyncio.Semaphore(CONCURRENT_REQUEST_LIMIT)


async def get_eligible_pairs() -> List[str]:
    """
    Mengambil data ticker 24 jam dan memfilter pair berdasarkan volume.
    (Fungsi ini tidak berubah. Ini adalah Filter #1 kita).
    """
    try:
        async with semaphore:
            response = await client.get("/fapi/v1/ticker/24hr")
            response.raise_for_status() 
        
        all_tickers = response.json()
        eligible_pairs = []
        
        for ticker in all_tickers:
            symbol = ticker.get("symbol", "")
            volume_usdt = float(ticker.get("quoteVolume", 0.0))
            
            if (
                symbol.endswith("USDT") and
                volume_usdt >= settings.MINIMUM_VOLUME_THRESHOLD
            ):
                eligible_pairs.append(symbol)
                
        print(f"[Fetcher] Ditemukan {len(eligible_pairs)} pair lolos filter volume.")
        return eligible_pairs

    except Exception as e:
        print(f"[Fetcher] Error di get_eligible_pairs: {e}")
        raise Exception(f"Error filtering eligible pairs: {e}")


# --- FUNGSI BARU (Tahap 1) ---
async def get_4h_data_batch(pairs: List[str]) -> Dict[str, Any]:
    """
    TAHAP 1: Mengambil HANYA data kline 4H (210 candle) 
    untuk semua pair yang diberikan.
    """
    tasks = []
    for pair in pairs:
        # Kita butuh 210 candle untuk menghitung EMA 200
        tasks.append(_get_klines(pair, "4h", 210))

    print(f"[Fetcher-4H] Membuat {len(tasks)} tasks 4H (dibatasi semaphore)...")
    results = await asyncio.gather(*tasks, return_exceptions=True)
    print("[Fetcher-4H] Tasks 4H selesai.")

    # Organisasikan hasil
    organized_data = {}
    for i, pair in enumerate(pairs):
        k_4h_data = results[i]
        
        if isinstance(k_4h_data, Exception):
            print(f"[Fetcher-4H] Gagal fetch 4H untuk {pair}. Melompati.")
            continue # Abaikan pair ini

        organized_data[pair] = {"k_4h": k_4h_data}
        
    return organized_data


# --- FUNGSI BARU (Tahap 2) ---
async def get_remaining_data_batch(pairs: List[str]) -> Dict[str, Any]:
    """
    TAHAP 2: Mengambil sisa data (1H, 15M, Funding Rate)
    untuk pair yang telah lolos filter 4H.
    """
    tasks = []
    # Buat 3 task untuk setiap pair
    for pair in pairs:
        tasks.append(_get_klines(pair, "1h", 100))
        tasks.append(_get_klines(pair, "15m", 100))
        tasks.append(_get_funding_rate(pair))

    print(f"[Fetcher-Sisa] Membuat {len(tasks)} tasks sisa (dibatasi semaphore)...")
    results = await asyncio.gather(*tasks, return_exceptions=True)
    print("[Fetcher-Sisa] Tasks sisa selesai.")

    # Organisasikan hasil
    organized_data = {}
    task_index = 0
    for pair in pairs:
        # Ambil 3 hasil berikutnya
        k_1h_data = results[task_index]
        k_15m_data = results[task_index + 1]
        funding_rate_data = results[task_index + 2]
        
        if (
            isinstance(k_1h_data, Exception) or
            isinstance(k_15m_data, Exception) or
            isinstance(funding_rate_data, Exception)
        ):
            print(f"[Fetcher-Sisa] Gagal fetch sisa data untuk {pair}. Melompati.")
            task_index += 3
            continue # Abaikan pair ini

        organized_data[pair] = {
            "k_1h": k_1h_data,
            "k_15m": k_15m_data,
            "funding_rate": funding_rate_data
        }
        task_index += 3
        
    return organized_data


# --- Fungsi Helper Internal (Tidak Berubah) ---

async def _get_klines(symbol: str, interval: str, limit: int) -> List[list]:
    """
    Helper internal (rate-limited) untuk mengambil data klines.
    """
    params = {"symbol": symbol, "interval": interval, "limit": limit}
    try:
        async with semaphore:
            response = await client.get("/fapi/v1/klines", params=params)
            response.raise_for_status()
        return response.json() 
    except Exception as e:
        print(f"[Fetcher-Helper] Error klines {symbol} {interval}: {e}")
        return e 

async def _get_funding_rate(symbol: str) -> float:
    """
    Helper internal (rate-limited) untuk mengambil data funding rate.
    """
    params = {"symbol": symbol, "limit": 1}
    try:
        async with semaphore:
            response = await client.get("/fapi/v1/fundingRate", params=params)
            response.raise_for_status()
        data = response.json()
        if data and len(data) > 0:
            return float(data[-1].get("fundingRate", 0.0))
        return 0.0
    except Exception as e:
        print(f"[Fetcher-Helper] Error funding rate {symbol}: {e}")
        return e
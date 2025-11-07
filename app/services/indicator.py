"""
Layanan Kalkulator Indikator (Indicator Service) - V2 (Refaktor)

Modul ini telah di-refaktor untuk mendukung "Filter Bertingkat"
(Sequential Filtering) yang efisien.

Perubahan:
- Menghapus 'process_all_data()'.
- Membuat 2 fungsi publik baru:
  1. 'process_4h_batch()': Hanya memproses data 4H untuk 
     filter tren (EMA 50/200).
  2. 'process_remaining_batch()': Memproses data 1H, 15M, 
     dan menghitung S/R (menggunakan data 4H yang sudah diproses).
"""

import pandas as pd
import pandas_ta as ta
from typing import Dict, Any, List, Tuple

# Impor 'settings' untuk mengakses parameter strategi
from app.core.config import Settings 

# --- Fungsi Helper Internal (Tidak Berubah) ---

def _create_dataframe(raw_klines: List[list]) -> pd.DataFrame:
    """
    Mengonversi data kline mentah dari Binance (list of lists) 
    menjadi DataFrame Pandas yang bersih. (Tidak berubah)
    """
    columns = [
        "timestamp", "open", "high", "low", "close", "volume",
        "close_time", "quote_asset_volume", "number_of_trades",
        "taker_buy_base_asset_volume", "taker_buy_quote_asset_volume", "ignore"
    ]
    df = pd.DataFrame(raw_klines, columns=columns)
    numeric_cols = ["open", "high", "low", "close", "volume"]
    df[numeric_cols] = df[numeric_cols].apply(pd.to_numeric)
    df = df[["open", "high", "low", "close", "volume"]]
    df.ffill(inplace=True) # Menggunakan ffill (cara modern)
    return df

def _calculate_support_resistance(df: pd.DataFrame, n_levels: int = 3) -> Tuple[List[float], List[float]]:
    """
    Menghitung level Support & Resistance berdasarkan logika 
    Swing High/Low. (Tidak berubah)
    """
    support_mask = (df['low'] < df['low'].shift(1)) & (df['low'] < df['low'].shift(-1))
    resistance_mask = (df['high'] > df['high'].shift(1)) & (df['high'] > df['high'].shift(-1))
    support_levels_raw = df[support_mask]['low'].to_list()
    resistance_levels_raw = df[resistance_mask]['high'].to_list()
    support_levels_raw.sort()
    resistance_levels_raw.sort(reverse=True)
    current_price = df['close'].iloc[-1]
    supports = sorted(list(set([s for s in support_levels_raw if s < current_price])), reverse=True)
    resistances = sorted(list(set([r for r in resistance_levels_raw if r > current_price])))
    return supports[:n_levels], resistances[:n_levels]

def _calculate_technical_indicators(
    df: pd.DataFrame, 
    timeframe: str, 
    settings: Settings
) -> pd.DataFrame:
    """
    Helper internal untuk menambahkan semua indikator teknikal (menggunakan settings).
    
    PERBAIKAN: Sekarang menghitung RSI/MACD/STOCH untuk 4H juga, 
    tanpa merusak filter tren EMA 50/200.
    """
    # Guard untuk data yang kurang
    if len(df) < 50 and timeframe != "4h": 
        return df

    try:
        # --- Indikator Universal (DIHITUNG UNTUK SEMUA TIMEFRAME) ---
        # Logika lama 'if timeframe in ["1h", "15m"]' DIHAPUS
        
        # RSI
        df.ta.rsi(length=settings.RSI_LENGTH, append=True)
        df.rename(columns={f"RSI_{settings.RSI_LENGTH}": "RSI"}, inplace=True)
        
        # MACD
        df.ta.macd(fast=settings.MACD_FAST_PERIOD, slow=settings.MACD_SLOW_PERIOD, signal=settings.MACD_SIGNAL_PERIOD, append=True)
        df.rename(columns={
            f"MACD_{settings.MACD_FAST_PERIOD}_{settings.MACD_SLOW_PERIOD}_{settings.MACD_SIGNAL_PERIOD}": "MACD_Line",
            f"MACDh_{settings.MACD_FAST_PERIOD}_{settings.MACD_SLOW_PERIOD}_{settings.MACD_SIGNAL_PERIOD}": "MACD_Hist",
            f"MACDs_{settings.MACD_FAST_PERIOD}_{settings.MACD_SLOW_PERIOD}_{settings.MACD_SIGNAL_PERIOD}": "MACD_Signal"
        }, inplace=True)
        
        # STOCHASTIC
        df.ta.stoch(k=settings.STOCH_K_PERIOD, d=settings.STOCH_D_PERIOD, smooth_k=settings.STOCH_SMOOTH_K, append=True)
        df.rename(columns={
            f"STOCHk_{settings.STOCH_K_PERIOD}_{settings.STOCH_D_PERIOD}_{settings.STOCH_SMOOTH_K}": "STOCH_K",
            f"STOCHd_{settings.STOCH_K_PERIOD}_{settings.STOCH_D_PERIOD}_{settings.STOCH_SMOOTH_K}": "STOCH_D"
        }, inplace=True)

        # --- Indikator Spesifik Timeframe ---
        if timeframe == "4h":
            # EMA 50/200 tetap dihitung di sini
            if len(df) >= 50:
                df.ta.ema(length=50, append=True)
            if len(df) >= 200:
                df.ta.ema(length=200, append=True)
        
        if timeframe == "15m":
            # ATR dan EMA Entry tetap dihitung di sini
            df.ta.atr(length=settings.ATR_LENGTH, append=True)
            df.rename(columns={f"ATRr_{settings.ATR_LENGTH}": "ATR"}, inplace=True)
            df.ta.ema(length=settings.EMA_15M_ENTRY_LENGTH, append=True)
            df.rename(columns={f"EMA_{settings.EMA_15M_ENTRY_LENGTH}": "EMA_Entry"}, inplace=True)
    
    except Exception as e:
        print(f"[Indicator] Error saat kalkulasi TA untuk {timeframe}: {e}")
    
    return df


# --- FUNGSI PUBLIK BARU (Tahap 1) ---

def process_4h_batch(
    raw_4h_data: List[list], 
    settings: Settings
) -> pd.DataFrame:
    """
    TAHAP 1: Hanya memproses data 4H untuk filter tren.
    """
    try:
        df_4h = _create_dataframe(raw_4h_data)
        # Panggil helper HANYA untuk "4h"
        df_4h = _calculate_technical_indicators(df_4h, "4h", settings)
        return df_4h
    except Exception as e:
        print(f"[Indicator-4H] Gagal memproses data 4H: {e}")
        return pd.DataFrame() # Kembalikan DataFrame kosong jika gagal


# --- FUNGSI PUBLIK BARU (Tahap 2) ---

def process_remaining_batch(
    raw_remaining_data: Dict[str, Any], 
    processed_df_4h: pd.DataFrame, 
    settings: Settings
) -> Dict[str, Any]:
    """
    TAHAP 2: Memproses 1H, 15M, dan menghitung S/R.
    
    Args:
        raw_remaining_data: Dict dari fetcher (k_1h, k_15m, funding_rate)
        processed_df_4h: DataFrame 4H yang sudah jadi dari Tahap 1.
        settings: Objek settings.
    
    Returns:
        Dict lengkap berisi semua data yang diproses.
    """
    try:
        # 1. Proses 1H
        df_1h = _create_dataframe(raw_remaining_data['k_1h'])
        df_1h = _calculate_technical_indicators(df_1h, "1h", settings)
        
        # 2. Proses 15M
        df_15m = _create_dataframe(raw_remaining_data['k_15m'])
        df_15m = _calculate_technical_indicators(df_15m, "15m", settings)
        
        # 3. Hitung S/R (menggunakan df_4h yang sudah diproses)
        supports, resistances = _calculate_support_resistance(processed_df_4h)
        
        # 4. Kembalikan paket data lengkap
        return {
            "df_4h": processed_df_4h, # Teruskan data 4H
            "df_1h": df_1h,
            "df_15m": df_15m,
            "support_levels": supports,
            "resistance_levels": resistances,
            "funding_rate": raw_remaining_data['funding_rate']
        }

    except Exception as e:
        print(f"[Indicator-Sisa] Gagal memproses sisa data: {e}")
        return None # None akan menandakan kegagalan
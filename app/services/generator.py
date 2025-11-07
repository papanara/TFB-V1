"""
Layanan Generator Sinyal (Generator Service) - V2 (Refaktor)

Modul ini telah di-refaktor untuk mendukung "Filter Bertingkat"
(Sequential Filtering) yang efisien.

Perubahan:
- Logika dibagi menjadi 2 fungsi publik untuk alur 2 tahap:
  1. 'filter_4h_trend()': (Tahap 1) Menerapkan filter tren 
     EMA 50/200 4H.
  2. 'generate_1h_signal_package()': (Tahap 2) Menerapkan 
     pemicu 1H, menghitung risiko 15M, dan mengemas data.
- Menghapus '_check_4h_trend()' yang lama.
- Fungsi helper (pemicu 1H, risiko 15M, package data) 
  sekarang bersifat internal untuk Tahap 2.
"""

import pandas as pd
import math
from typing import Dict, Any, Tuple, Optional

from app.schemas import output_models as schemas
from app.core.config import Settings 

# --- FUNGSI PUBLIK BARU (Tahap 1) ---

def filter_4h_trend(df_4h: pd.DataFrame) -> str:
    """
    TAHAP 1: Menerapkan filter tren 4H (EMA 50 vs 200) 
    yang ketat.
    
    Args:
        df_4h: DataFrame 4H yang sudah diproses (dari indicator.py)
    
    Returns:
        str: Label tren ("LONG", "SHORT", atau "DISCARD")
    """
    # Cek 1: Apakah data cukup untuk menghitung EMA 200?
    if 'EMA_50' not in df_4h.columns or 'EMA_200' not in df_4h.columns:
        return "DISCARD" # Data tidak cukup (<200 candle)

    # Ambil nilai EMA terbaru
    last_bar = df_4h.iloc[-1]
    ema_50 = last_bar['EMA_50']
    ema_200 = last_bar['EMA_200']

    # Cek 2: Apakah kalkulasi EMA valid (bukan NaN)?
    if math.isnan(ema_50) or math.isnan(ema_200):
        return "DISCARD" # Kalkulasi NaN (biasanya di awal data)

    # Cek 3: Logika Filter Utama (EMA 50 vs 200)
    if ema_50 > ema_200:
        return "LONG"
    elif ema_50 < ema_200:
        return "SHORT"
    else:
        # ema_50 == ema_200 (Sangat langka, tapi kita buang)
        return "DISCARD"

# --- FUNGSI PUBLIK BARU (Tahap 2) ---

def generate_1h_signal_package(
    symbol: str,
    trend_direction: str, # Label "LONG" / "SHORT" dari Tahap 1
    processed_data: Dict[str, Any], # Output dari indicator.process_remaining_batch
    config: Dict[str, Any],
    settings: Settings
) -> Optional[schemas.SignalResponse]:
    """
    TAHAP 2: Menerapkan pemicu 1H, risiko 15M, dan 
    mengemas 'SignalResponse' akhir.
    """
    
    # === 1. Buat Paket Data Analisis (Untuk JSON Output) ===
    # Kita panggil helper pengemas data kita (dulu _package_analysis_data)
    analysis_data_model = _package_full_analysis_data(symbol, processed_data, settings)
    
    if analysis_data_model is None:
        print(f"[Generator-S2] Gagal mengemas data Pydantic untuk {symbol}.")
        return None # Gagal mengemas data dasar

    # === 2. Jalankan Logika Pemicu Sinyal 1H ===
    df_1h = processed_data['df_1h']
    df_15m = processed_data['df_15m']
    
    if df_1h.empty or df_15m.empty:
        print(f"[Generator-S2] Data 1H/15M kosong untuk {symbol}.")
        # Kita tetap kembalikan data, tapi tanpa sinyal
        trend_direction = "NEUTRAL" # Paksa jadi netral jika data sisa hilang
        is_valid_trigger = False
        trigger_desc = "Missing 1H/15M data"
    else:
        # Panggil helper pemicu 1H (dulu _check_1h_trigger)
        trigger_type = config.get('trigger_type', 'RSI')
        is_valid_trigger, trigger_desc = _check_1h_trigger_logic(
            df_1h, 
            trend_direction, # Ini adalah label dari Tahap 1
            trigger_type,
            settings 
        )

    # === 3. Buat Paket Sinyal Output ===
    signal_output_model = schemas.SignalOutput(
        pair=symbol,
        direction=trend_direction, # Arah dari Tahap 1
        status="NO_SIGNAL", # Default
        trigger_indicator=config.get('trigger_type', 'RSI')
    )

    if is_valid_trigger:
        # Sinyal Ditemukan!
        print(f"[Generator-S2] SINYAL VALID DITEMUKAN untuk {symbol}: {trend_direction} ({trigger_desc})")
        
        # Panggil helper risiko 15M (dulu _calculate_15m_entry_risk)
        signal_price_1h = df_1h.iloc[-1]['close']
        risk_params = _calculate_15m_risk_logic(
            df_15m,
            signal_price_1h,
            trend_direction,
            config.get('sl_multiplier', 1.5),
            config.get('tp_multiplier', 2.0)
        )
        
        # Perbarui model 'signal_output'
        signal_output_model.status = "VALID"
        signal_output_model.trigger_indicator = trigger_desc
        signal_output_model.entry_zone_start = risk_params['entry_zone_start']
        signal_output_model.entry_zone_end = risk_params['entry_zone_end']
        signal_output_model.stop_loss = risk_params['sl']
        signal_output_model.take_profit_1 = risk_params['tp']
    
    # === 4. Kembalikan Paket Final ===
    # Kita selalu kembalikan paket, baik ada sinyal atau tidak
    return schemas.SignalResponse(
        signal_output=signal_output_model,
        analysis_data=analysis_data_model
    )


# --- Helper Internal (Tahap 2) ---

def _check_1h_trigger_logic(
    df_1h: pd.DataFrame, 
    trend_direction: str, 
    trigger_type: str,
    settings: Settings
) -> Tuple[bool, str]:
    """
    Helper internal - Logika Pemicu 1H.
    (Tidak berubah dari v2, hanya ganti nama)
    """
    if df_1h.empty or len(df_1h) < 2:
        return False, "Data 1H tidak cukup"
    last_bar = df_1h.iloc[-1]
    prev_bar = df_1h.iloc[-2]

    try:
        if trend_direction == "LONG":
            if trigger_type == "RSI":
                if prev_bar['RSI'] < settings.RSI_OVERSOLD and last_bar['RSI'] >= settings.RSI_OVERSOLD:
                    return True, f"RSI cross up {settings.RSI_OVERSOLD}"
                if prev_bar['RSI'] < settings.RSI_MIDLINE and last_bar['RSI'] >= settings.RSI_MIDLINE:
                    return True, f"RSI cross up {settings.RSI_MIDLINE}"
            elif trigger_type == "MACD":
                if prev_bar['MACD_Line'] < prev_bar['MACD_Signal'] and \
                   last_bar['MACD_Line'] >= last_bar['MACD_Signal']:
                    return True, "MACD Golden Cross"
            elif trigger_type == "STOCHASTIC":
                if (prev_bar['STOCH_K'] < prev_bar['STOCH_D'] and \
                    last_bar['STOCH_K'] >= last_bar['STOCH_D']) and \
                    last_bar['STOCH_K'] < settings.STOCH_OVERBOUGHT:
                    return True, "Stochastic Golden Cross"
        elif trend_direction == "SHORT":
            if trigger_type == "RSI":
                if prev_bar['RSI'] > settings.RSI_OVERBOUGHT and last_bar['RSI'] <= settings.RSI_OVERBOUGHT:
                    return True, f"RSI cross down {settings.RSI_OVERBOUGHT}"
                if prev_bar['RSI'] > settings.RSI_MIDLINE and last_bar['RSI'] <= settings.RSI_MIDLINE:
                    return True, f"RSI cross down {settings.RSI_MIDLINE}"
            elif trigger_type == "MACD":
                if prev_bar['MACD_Line'] > prev_bar['MACD_Signal'] and \
                   last_bar['MACD_Line'] <= last_bar['MACD_Signal']:
                    return True, "MACD Death Cross"
            elif trigger_type == "STOCHASTIC":
                if (prev_bar['STOCH_K'] > prev_bar['STOCH_D'] and \
                    last_bar['STOCH_K'] <= last_bar['STOCH_D']) and \
                    last_bar['STOCH_K'] > settings.STOCH_OVERSOLD:
                    return True, "Stochastic Death Cross"
    except KeyError as e:
        print(f"[Generator-Helper] Kolom generik hilang: {e}")
        return False, f"Missing {e}"
    except Exception as e:
        print(f"[Generator-Helper] Error di _check_1h_trigger: {e}")
        return False, str(e)
    return False, "No trigger"

def _calculate_15m_risk_logic(
    df_15m: pd.DataFrame, 
    signal_price_1h: float,
    direction: str,
    sl_multiplier: float,
    tp_multiplier: float
) -> Dict[str, Any]:
    """
    Helper internal - Logika Risiko 15M.
    (Tidak berubah dari v2, hanya ganti nama)
    """
    if 'ATR' not in df_15m.columns or 'EMA_Entry' not in df_15m.columns:
        print("[Generator-Helper] Gagal menghitung zona 15M: Kolom 'ATR' / 'EMA_Entry' hilang.")
        return {"entry_zone_start": signal_price_1h, "entry_zone_end": signal_price_1h, "sl": 0.0, "tp": 0.0}
    last_bar_15m = df_15m.iloc[-1]
    try:
        atr = float(last_bar_15m['ATR'])
        ema_entry = float(last_bar_15m['EMA_Entry'])
        sl_distance = atr * sl_multiplier
        if direction == "LONG":
            entry_zone_start, entry_zone_end = signal_price_1h, ema_entry
            stop_loss = entry_zone_end - sl_distance
            take_profit = entry_zone_end + (sl_distance * tp_multiplier)
        else: # SHORT
            entry_zone_start, entry_zone_end = signal_price_1h, ema_entry
            stop_loss = entry_zone_end + sl_distance
            take_profit = entry_zone_end - (sl_distance * tp_multiplier)
        return {"entry_zone_start": round(entry_zone_start, 6), "entry_zone_end": round(entry_zone_end, 6), "sl": round(stop_loss, 6), "tp": round(take_profit, 6)}
    except Exception as e:
        print(f"[Generator-Helper] Error di _calculate_15m_risk: {e}")
        return { "entry_zone_start": 0.0, "entry_zone_end": 0.0, "sl": 0.0, "tp": 0.0 }

def _package_full_analysis_data(
    symbol: str,
    processed_data: Dict[str, Any],
    settings: Settings
) -> schemas.AnalysisData:
    """
    Helper internal - Mengemas data Pydantic 'AnalysisData'.
    
    PERBAIKAN: Memastikan field RSI, MACD, dan Stoch 4H diisi 
    dengan data yang baru dihitung.
    """
    
    df_4h = processed_data['df_4h']
    df_1h = processed_data['df_1h']
    df_15m = processed_data['df_15m']
    
    b_4h = df_4h.iloc[-1] if not df_4h.empty else {}
    b_1h = df_1h.iloc[-1] if not df_1h.empty else {}
    b_15m = df_15m.iloc[-1] if not df_15m.empty else {}
    
    def get_val(bar, key):
        # ... (Logika get_val tetap sama seperti sebelumnya) ...
        val = bar.get(key, None)
        if val is None or val == '' or (isinstance(val, (float)) and (math.isnan(val) or pd.isna(val))):
            return None
        try: return float(val)
        except (ValueError, TypeError): return None

    try:
        # Menghasilkan konten detail yang terstruktur
        data = schemas.AnalysisData(
            symbol=symbol,
            timeframes=schemas.TimeframesData(
                h4=schemas.Data4H(
                    trend="BULLISH" if b_4h.get('EMA_50', 0) > b_4h.get('EMA_200', 0) else "BEARISH",
                    # --- PERBAIKAN DI SINI ---
                    ema_50=get_val(b_4h, 'EMA_50'),
                    ema_200=get_val(b_4h, 'EMA_200'),
                    rsi=get_val(b_4h, 'RSI'),                 # <-- DATA BARU
                    stochastic_k=get_val(b_4h, 'STOCH_K'),     # <-- DATA BARU
                    stochastic_d=get_val(b_4h, 'STOCH_D'),     # <-- DATA BARU
                    macd=schemas.MACDData(
                        macd_line=get_val(b_4h, 'MACD_Line'),  # <-- DATA BARU
                        signal_line=get_val(b_4h, 'MACD_Signal'), # <-- DATA BARU
                        histogram=get_val(b_4h, 'MACD_Hist') # <-- DATA BARU
                    )
                    # -------------------------
                ),
                h1=schemas.Data1H(
                    rsi=get_val(b_1h, 'RSI'),
                    stochastic_k=get_val(b_1h, 'STOCH_K'),
                    stochastic_d=get_val(b_1h, 'STOCH_D'),
                    macd=schemas.MACDData(
                        macd_line=get_val(b_1h, 'MACD_Line'),
                        signal_line=get_val(b_1h, 'MACD_Signal'),
                        histogram=get_val(b_1h, 'MACD_Hist')
                    )
                ),
                m15=schemas.Data15M(
                    rsi=get_val(b_15m, 'RSI'),
                    stochastic_k=get_val(b_15m, 'STOCH_K'),
                    stochastic_d=get_val(b_15m, 'STOCH_D'),
                    atr=get_val(b_15m, 'ATR'),
                    macd=schemas.MACDData(
                        macd_line=get_val(b_15m, 'MACD_Line'),
                        signal_line=get_val(b_15m, 'MACD_Signal'),
                        histogram=get_val(b_15m, 'MACD_Hist')
                    )
                )
            ),
            price_data=schemas.PriceData(
                current_price=get_val(b_1h, 'close')
            ),
            volume=schemas.VolumeData(),
            context=schemas.ContextData(
                support_levels=processed_data.get('support_levels', []),
                resistance_levels=processed_data.get('resistance_levels', []),
                market_sentiment=processed_data.get('funding_rate', 0.0)
            )
        )
        return data
    except Exception as e:
        print(f"[Generator] KRITIS: Error saat mengemas Pydantic: {e}")
        return None
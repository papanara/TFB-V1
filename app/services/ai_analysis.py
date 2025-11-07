"""
Layanan Analisis AI (ai_analysis.py) - Versi Uji Coba DUMMY

Kode ini mengaktifkan ekstraksi SEMUA variabel dari objek AnalysisData 
untuk tujuan debugging dan pemilihan prompt oleh pengguna.
"""

import asyncio
import google.generativeai as genai
import re
import math
import pandas as pd
from typing import Dict, Any, List, Union

from app.schemas.output_models import AnalysisData
from app.core.config import Settings


def _create_prompt_from_dict(data: Dict[str, Any]) -> str:
    """
    Mengubah dictionary input (data mentah) menjadi prompt teks yang kaya konteks.
    """
    
    # Helper untuk mengakses data dengan aman (Dipertahankan untuk struktur)
    def get_val(path: str, default: Union[str, float, list] = "N/A"):
        keys = path.split('.')
        val = data
        try:
            for key in keys:
                if isinstance(val, dict):
                    val = val.get(key)
                elif isinstance(val, list):
                    return val
                else:
                    return default
            
            if val is None or val == '' or (isinstance(val, (float)) and (math.isnan(val) or pd.isna(val))):
                return default
            if isinstance(val, (int, float)):
                return round(val, 4)
            return val if val != '' else default
        except (KeyError, TypeError, IndexError):
            return default
    
    # === EKSTRAKSI SEMUA DATA KE VARIABEL v_... ===
    
    # 1. Data Identitas & Harga (Level Puncak)
    v_symbol = get_val('symbol')
    v_current_price = get_val('price_data.current_price')
    v_open_price = get_val('price_data.open')
    v_high_price = get_val('price_data.high')
    v_low_price = get_val('price_data.low')
    v_market_sentiment = get_val('context.market_sentiment')
    v_support_levels = get_val('context.support_levels', [])
    v_resistance_levels = get_val('context.resistance_levels', [])
    v_volume_current = get_val('volume.current')
    v_volume_avg = get_val('volume.average_20')

    # 2. Data Timeframe 4 Jam (Menggunakan alias '4h')
    v_h4_trend = get_val('timeframes.4h.trend')
    v_h4_ema_50 = get_val('timeframes.4h.ema_50')
    v_h4_ema_200 = get_val('timeframes.4h.ema_200')
    v_h4_rsi = get_val('timeframes.4h.rsi')
    v_h4_macd_hist = get_val('timeframes.4h.macd.histogram')
    v_h4_macd_line = get_val('timeframes.4h.macd.macd_line')
    v_h4_macd_signal = get_val('timeframes.4h.macd.signal_line')

    # 3. Data Timeframe 1 Jam (Menggunakan alias '1h')
    v_h1_rsi = get_val('timeframes.1h.rsi')
    v_h1_stoch_k = get_val('timeframes.1h.stochastic_k')
    v_h1_stoch_d = get_val('timeframes.1h.stoch_d')
    v_h1_macd_hist = get_val('timeframes.1h.macd.histogram')
    v_h1_macd_line = get_val('timeframes.1h.macd.macd_line')
    v_h1_macd_signal = get_val('timeframes.1h.macd.signal_line')
    
    # 4. Data Timeframe 15 Menit (Menggunakan alias '15m')
    v_m15_rsi = get_val('timeframes.15m.rsi')
    v_m15_atr = get_val('timeframes.15m.atr')
    
    # === PEMBANGUNAN DEBUG PROMPT DENGAN SEMUA VARIABEL ===
    
    sentiment_str = "Bullish" if float(v_market_sentiment) > 0 else "Bearish"
    
    # Konteks (S/R)
    support_level_1 = v_support_levels[0] if v_support_levels and len(v_support_levels) > 0 else 'N/A'
    resistance_level_1 = v_resistance_levels[0] if v_resistance_levels and len(v_resistance_levels) > 0 else 'N/A' 
    
    risk_context_lines = []
    risk_context_lines.append(f"- ATR 15M (Volatilitas): {v_m15_atr}")
    if support_level_1 != 'N/A':
        risk_context_lines.append(f"- Support Kunci: {support_level_1}")
    if resistance_level_1 != 'N/A':
        risk_context_lines.append(f"- Resistance Kunci: {resistance_level_1}")

    risk_context_string = "\n".join(risk_context_lines)

    prompt = f"""Buat kesimpulan dari data yang saya paparkan dibawah ini. Langsung masuk ke kesimpulan dengan kalimat ringkas, jangan melewati 200 kata.

DATA TEKNIKAL
RINGKASAN
- SYMBOL : {v_symbol}
- Harga saat ini : {v_current_price}
{risk_context_string}

**TIME FRAME 4H**
- EMA 50 4H : {v_h4_ema_50}
- EMA 200 4H : {v_h4_ema_200}
- RSI 4H : {v_h4_rsi}
- MACD HISTOGRAM 4H : {v_h4_macd_hist}
- MACD LINE 4H : {v_h4_macd_line}
- MACD SIGNAL LINE 4H : {v_h4_macd_signal}

**TIME FRAME 1H**
- RSI 1H : {v_h1_rsi}
- STOCHASTIC K : {v_h1_stoch_k}
- STOCHASTIC D : {v_h1_stoch_d}
- MACD HISTOGRAM : {v_h1_macd_hist}
- MACD LINE : {v_h1_macd_line}
- MACD SIGNAL LINE : {v_h1_macd_signal}

**TIME FRAME 15M**
-  RSI 15M : {v_m15_rsi}"""
    
    return prompt

# --- Fungsi Publik (Async) ---

async def get_narrative_analysis(
    analysis_data: AnalysisData,
    settings: Settings
) -> str:
    """
    Fungsi UTAMA yang memanggil Gemini API secara async.
    
    PERBAIKAN: Menghapus get_val dari global scope pada debug print.
    """
    
    api_key = settings.GEMINI_API_KEY
    if not api_key or api_key == "MASUKKAN_KUNCI_API_GEMINI_ANDA_DI_SINI":
        return "Analisis AI tidak tersedia: Kunci API belum dikonfigurasi."

    try:
        genai.configure(api_key=api_key)
        
        generation_config = {
            "temperature": 0.7,
            "top_p": 1,
            "top_k": 1,
            "max_output_tokens": 400,
        }
        
        safety_settings = [
            {"category": "HARM_CATEGORY_HARASSMENT", "threshold": "BLOCK_NONE"},
            {"category": "HARM_CATEGORY_HATE_SPEECH", "threshold": "BLOCK_NONE"},
            {"category": "HARM_CATEGORY_SEXUALLY_EXPLICIT", "threshold": "BLOCK_NONE"},
            {"category": "HARM_CATEGORY_DANGEROUS_CONTENT", "threshold": "BLOCK_NONE"},
        ]
        
        model = genai.GenerativeModel(
            model_name="models/gemini-flash-latest", 
            generation_config=generation_config,
            safety_settings=safety_settings
        )
        
        # 1. Buat Prompt
        analysis_dict = analysis_data.model_dump(by_alias=True)
        prompt = _create_prompt_from_dict(analysis_dict)
        
        # --- PERBAIKAN: MENGAMBIL SYMBOL DARI DICT ---
        symbol_for_logging = analysis_dict.get('symbol', 'N/A')
        
        print("\n" + "=" * 50)
        print(f"DEBUG PROMPT AKTIF UNTUK {symbol_for_logging}:") # Menggunakan symbol dari dict
        print(prompt)
        print("=" * 50 + "\n")
        # -----------------------------------------------

        # 2. Panggil API secara async
        response = await model.generate_content_async(prompt)
        
        # 3. Kembalikan teks hasil
        if response.candidates and response.candidates[0].finish_reason.name == 'SAFETY':
             return "Analisis AI Gagal: Respons diblokir oleh filter keamanan (Konten Finansial Sensitif)."

        if response and response.text:
            clean_text = response.text.strip()
            clean_text = re.sub(r'\*\*|#', '', clean_text)
            return clean_text
        else:
            return "Analisis AI gagal: Tidak ada respons teks valid yang dikembalikan."

    except Exception as e:
        print(f"Error dalam AI Module: {e}")
        return f"Analisis AI Gagal: Terjadi error pada API. Detail: {e.__class__.__name__}"
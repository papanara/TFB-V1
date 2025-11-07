"""
Router API Utama (V2 - Refaktor Efisien)

File ini mendefinisikan semua endpoint API yang berhubungan dengan 
layanan sinyal. Endpoint '/scan' menggunakan alur "Filter Bertingkat" 2 Tahap.

Alur: Filter Volume -> Fetch 4H -> Filter Tren 4H -> Fetch Sisa Data -> Generate Sinyal.
"""

from fastapi import APIRouter, Depends, HTTPException, status, Body
from typing import List, Dict, Any

# Impor 'settings' kita
from app.core.config import Settings, get_settings

# Impor skema Pydantic kita
from app.schemas.output_models import SignalResponse, AnalysisData, AnalysisResponse

# Impor SEMUA layanan V2 kita
from app.services import fetcher, indicator, generator, ai_analysis

# Impor Pydantic BaseModel untuk model input
from pydantic import BaseModel

# --- Membuat Instance Router ---
router = APIRouter()


# --- Model Input untuk Konfigurasi Sinyal ---
class SignalConfig(BaseModel):
    """
    Model Pydantic untuk memvalidasi input konfigurasi
    yang dikirim oleh user saat memanggil /scan.
    """
    trigger_type: str = "RSI"
    sl_multiplier: float = 1.5
    tp_multiplier: float = 2.0

    @classmethod
    def validate_trigger_type(cls, v):
        if v.upper() not in ["RSI", "MACD", "STOCHASTIC"]:
            raise ValueError("trigger_type must be RSI, MACD, or STOCHASTIC")
        return v.upper()


# === Endpoint Inti Pemindaian Sinyal (VERSI REFAKTOR) ===

@router.post(
    "/scan",
    response_model=List[SignalResponse],
    tags=["Sinyal MTF"],
    summary="Menjalankan pemindaian pasar 2-tahap yang efisien"
)
async def run_market_scan_v2(
    config: SignalConfig = Body(...), 
    settings: Settings = Depends(get_settings)
) -> List[SignalResponse]:
    """
    Menjalankan pemindaian pasar MTF 2-tahap yang efisien.
    """
    
    print(f"[Router-V2] Memulai /scan dengan config: {config.model_dump_json()}")
    
    try:
        # ==========================================================
        # TAHAP 1: FILTER TREN 4H (FILTER KASAR - Hemat API Calls)
        # ==========================================================

        # 1. Filter Volume
        eligible_pairs = await fetcher.get_eligible_pairs()
        if not eligible_pairs:
            print("[Router-S1] Tidak ada pair lolos filter volume.")
            return []
        
        print(f"[Router-S1] Lolos Volume: {len(eligible_pairs)} pair.")

        # 2. Fetch HANYA Data 4H
        raw_4h_dict = await fetcher.get_4h_data_batch(eligible_pairs)

        # 3. Proses & Filter 4H (Loop Cepat)
        print(f"[Router-S1] Memproses {len(raw_4h_dict)} pair untuk tren 4H...")
        
        # Format: { "BTCUSDT": {"trend": "LONG", "df_4h": <df>}, ... }
        passed_4h_filter = {} 

        for symbol, data_4h in raw_4h_dict.items():
            # Panggil Indicator (Tahap 1)
            processed_df_4h = indicator.process_4h_batch(data_4h['k_4h'], settings)
            
            # Panggil Generator (Tahap 1)
            trend_label = generator.filter_4h_trend(processed_df_4h)
            
            if trend_label != "DISCARD":
                # SIMPAN pair ini untuk Tahap 2
                passed_4h_filter[symbol] = {
                    "trend": trend_label,
                    "df_4h": processed_df_4h 
                }

        print(f"[Router-S1] Selesai. {len(passed_4h_filter)} pair lolos filter 4H.")
        
        if not passed_4h_filter:
            print("[Router-S2] Tidak ada pair yang lolos. Berhenti.")
            return []

        # ==========================================================
        # TAHAP 2: GENERASI SINYAL 1H (FILTER HALUS)
        # ==========================================================
        print(f"[Router-S2] Memulai TAHAP 2: Generate Sinyal untuk {len(passed_4h_filter)} pair...")

        # 1. Fetch Sisa Data (HANYA untuk pair yang lolos)
        pairs_to_fetch = list(passed_4h_filter.keys())
        raw_remaining_dict = await fetcher.get_remaining_data_batch(pairs_to_fetch)
        
        # 2. Proses & Generate Sinyal (Loop Akhir)
        final_signal_packages = []
        config_dict = config.model_dump()

        for symbol, data_t1 in passed_4h_filter.items():
            
            if symbol not in raw_remaining_dict:
                print(f"[Router-S2] Gagal ambil data sisa untuk {symbol}. Melompati.")
                continue

            # Ambil data dari kedua tahap
            raw_remaining_data = raw_remaining_dict[symbol]
            processed_df_4h = data_t1['df_4h']
            trend_label_4h = data_t1['trend']
            
            # 3. Panggil Indicator (Tahap 2)
            processed_data_full = indicator.process_remaining_batch(
                raw_remaining_data,
                processed_df_4h,
                settings
            )
            
            if processed_data_full is None:
                print(f"[Router-S2] Gagal proses sisa data untuk {symbol}. Melompati.")
                continue
            
            # 4. Panggil Generator (Tahap 2)
            signal_package = generator.generate_1h_signal_package(
                symbol=symbol,
                trend_direction=trend_label_4h,
                processed_data=processed_data_full,
                config=config_dict,
                settings=settings
            )
            
            if signal_package:
                final_signal_packages.append(signal_package)

        print(f"[Router-V2] Selesai. Total {len(final_signal_packages)} paket sinyal dihasilkan.")
        return final_signal_packages

    except Exception as e:
        print(f"[Router-V2] Error KRITIS saat /scan: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Terjadi error internal saat pemindaian: {e}"
        )


# === Endpoint Analisis AI ===

@router.post(
    "/analyze",
    response_model=AnalysisResponse,
    tags=["Analisis AI"],
    summary="Meminta analisis naratif AI untuk satu sinyal"
)
async def get_ai_narrative(
    analysis_input: AnalysisData = Body(...), 
    settings: Settings = Depends(get_settings)
) -> AnalysisResponse:
    """
    Menerima data analisis sinyal dan memintakan narasi dari AI.
    """
    
    print(f"[Router] Memulai /analyze untuk {analysis_input.symbol}...")
    
    try:
        # Panggil layanan 'ai_analysis' (modul yang benar sesuai struktur)
        narrative = await ai_analysis.get_narrative_analysis(
            analysis_input, 
            settings
        )
        
        # Kembalikan respons yang sudah jadi
        return AnalysisResponse(
            pair=analysis_input.symbol,
            narrative=narrative
        )

    except Exception as e:
        print(f"[Router] Error saat /analyze: {e}")
        # Kita kembalikan error yang ramah user
        return AnalysisResponse(
            pair=analysis_input.symbol,
            narrative=f"Analisis AI Gagal Total. Cek log server. Error: {e.__class__.__name__}"
        )
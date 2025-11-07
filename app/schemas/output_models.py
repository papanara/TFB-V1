"""
Skema Pydantic (Model Data) untuk Validasi Output JSON.

File ini mendefinisikan "cetak biru" untuk semua struktur data kompleks 
yang kita gunakan sebagai respons API.

Pydantic memastikan bahwa data yang kita kirimkan sesuai 
dengan skema ini, memberikan validasi tipe data dan 
konsistensi yang kuat.
"""

from pydantic import BaseModel, Field
from typing import List, Optional

# =======================================================================
#  Level 4: Model Terdalam (Sub-objek)
# =======================================================================

class MACDData(BaseModel):
    """Skema untuk data output MACD."""
    macd_line: Optional[float] = None
    signal_line: Optional[float] = None
    histogram: Optional[float] = None


# =======================================================================
#  Level 3: Model Data per Timeframe
# =======================================================================

class BaseTimeframeData(BaseModel):
    """
    Data indikator dasar yang ada di SEMUA timeframe.
    Kita menggunakan 'Optional[float] = None' untuk menangani kasus 
    di mana indikator gagal dihitung (misal, data tidak cukup).
    """
    trend: Optional[str] = None
    rsi: Optional[float] = None
    stochastic_k: Optional[float] = None
    stochastic_d: Optional[float] = None
    macd: MACDData = Field(default_factory=dict)


class Data4H(BaseTimeframeData):
    """Indikator spesifik untuk timeframe 4 Jam."""
    trend_strength: Optional[float] = None
    ema_50: Optional[float] = None
    ema_200: Optional[float] = None


class Data1H(BaseTimeframeData):
    """Indikator spesifik untuk timeframe 1 Jam."""
    # Saat ini tidak ada field tambahan selain 'Base'
    pass


class Data15M(BaseTimeframeData):
    """Indikator spesifik untuk timeframe 15 Menit."""
    atr: Optional[float] = None
    atr_ratio: Optional[float] = None


# =======================================================================
#  Level 2: Model Kontainer (Pembungkus)
# =======================================================================

class TimeframesData(BaseModel):
    """
    Objek kontainer yang menampung data dari ketiga timeframe.
    
    CATATAN PENTING:
    Nama field Python tidak bisa dimulai dengan angka (seperti '4h').
    Kita gunakan 'h4' sebagai nama field, tapi kita beri tahu Pydantic 
    bahwa di JSON, namanya adalah '4h' menggunakan `alias`.
    """
    h4: Data4H = Field(..., alias="4h")
    h1: Data1H = Field(..., alias="1h")
    m15: Data15M = Field(..., alias="15m")

    class Config:
        # Mengizinkan Pydantic untuk bekerja dengan alias (misal '4h')
        populate_by_name = True 


class PriceData(BaseModel):
    """Skema untuk data harga terbaru."""
    current_price: Optional[float] = None
    open: Optional[float] = None
    high: Optional[float] = None
    low: Optional[float] = None
    close: Optional[float] = None


class VolumeData(BaseModel):
    """Skema untuk data volume."""
    current: Optional[float] = None
    average_20: Optional[float] = None


class ContextData(BaseModel):
    """Skema untuk S/R dan Sentiment (dari Poin 5)."""
    support_levels: List[float] = []
    resistance_levels: List[float] = []
    market_sentiment: Optional[float] = None


# =======================================================================
#  Level 1: Model Analisis Inti
# =======================================================================

class AnalysisData(BaseModel):
    """
    Skema untuk objek 'analysis_data' lengkap.
    Ini adalah JSON komprehensif yang Anda rancang (Poin 4).
    Ini juga akan digunakan sebagai INPUT untuk endpoint AI '/analyze'.
    """
    symbol: str
    timeframes: TimeframesData
    price_data: PriceData = Field(default_factory=dict)
    volume: VolumeData = Field(default_factory=dict)
    context: ContextData = Field(default_factory=dict)


# =======================================================================
#  Level 0: Model Respons API Final
# =======================================================================

class SignalOutput(BaseModel):
    """
    Skema untuk objek 'signal_output' yang dapat ditindaklanjuti.
    Ini berisi sinyal trading yang jelas.
    """
    pair: str
    direction: str  # (misal: "LONG", "SHORT", "NEUTRAL")
    status: str     # (misial: "VALID", "PENDING_ENTRY", "NO_SIGNAL")
    trigger_indicator: Optional[str] = None
    entry_zone_start: Optional[float] = None # Dari logika 'Dynamic Entry' 15M
    entry_zone_end: Optional[float] = None
    stop_loss: Optional[float] = None
    take_profit_1: Optional[float] = None


class SignalResponse(BaseModel):
    """
    Ini adalah model respons AKHIR untuk endpoint '/scan'.
    Ini membungkus sinyal (signal_output) DAN semua data 
    mentah pendukungnya (analysis_data).
    """
    signal_output: SignalOutput
    analysis_data: AnalysisData


# --- Model untuk Endpoint AI ---

class AnalysisResponse(BaseModel):
    """
    Ini adalah model respons AKHIR untuk endpoint '/analyze'.
    """
    pair: str
    narrative: str
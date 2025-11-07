// app.js

const API_BASE_URL = 'http://127.0.0.1:8000/api/v1';



// State to store all analysis data (for detail view)
let allAnalysisData = {};
const analysisCache = {};


// === CORE FUNCTION: MARKET SCAN LOGIC ===

async function scanMarket() {
    // Ambil elemen DOM DI SINI (Memastikan variabel ada)
    const scanButton = document.getElementById('scanButton');
    const loadingMessage = document.getElementById('loadingMessage');
    const tableBody = document.querySelector('#signalTable tbody');
    const validSignalCount = document.getElementById('validSignalCount');
    const pairCount = document.getElementById('pairCount');
    const activeTrigger = document.getElementById('activeTrigger');
    const triggerSelect = document.getElementById('triggerSelect');


    // 1. Setup UI and Config Data
    scanButton.disabled = true;
    loadingMessage.style.display = 'inline';
    tableBody.innerHTML = '';
    validSignalCount.textContent = '0';
    pairCount.textContent = '0/0';
    activeTrigger.textContent = 'Running...'; 
    allAnalysisData = {};

    const selectedTrigger = triggerSelect.value;
    const config = {
        trigger_type: selectedTrigger,
        sl_multiplier: 1.5,
        tp_multiplier: 2.0 
    };
    
    try {
        const response = await fetch(`${API_BASE_URL}/scan`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(config)
        });

        if (!response.ok) {
            const errorData = await response.json();
            throw new Error(`API Error ${response.status}: ${errorData.detail || response.statusText}`);
        }

        const signals = await response.json();
        
        // 2. Render Results
        renderSignals(signals, selectedTrigger);

    } catch (error) {
        console.error('Fetch error:', error);
        alert('Failed to run market scan. Check console for details and ensure FastAPI server is running.');
        tableBody.innerHTML = `<tr><td colspan="9" class="SHORT" style="text-align: center;">Error: ${error.message}</td></tr>`;
        activeTrigger.textContent = 'Failed';
    } finally {
        // 3. Clean up UI
        scanButton.disabled = false;
        loadingMessage.style.display = 'none';
        document.getElementById('scanTime').textContent = new Date().toLocaleTimeString('en-US');
    }
}

// === HELPER FUNCTION: RENDERING RESULTS TO THE TABLE ===

function renderSignals(signals, currentTrigger) {
    // Ambil elemen DOM DI SINI
    const tableBody = document.querySelector('#signalTable tbody');
    const validSignalCount = document.getElementById('validSignalCount');
    const pairCount = document.getElementById('pairCount');
    const activeTrigger = document.getElementById('activeTrigger');


    let validCount = 0;
    tableBody.innerHTML = '';
    
    const totalPairsProcessed = signals.length; 
    const pairsPassed4H = signals.length > 0 ? (signals.filter(s => s.signal_output.status !== 'NO_DATA')).length : 0;
    
    const validSignals = signals.filter(s => s.signal_output.status === 'VALID');
    validCount = validSignals.length;
    
    // Update summary
    pairCount.textContent = pairsPassed4H; 
    validSignalCount.textContent = validCount; 
    activeTrigger.textContent = currentTrigger;
    
    let rowCount = 0;

    if (validSignals.length === 0) {
        tableBody.innerHTML = `<tr><td colspan="9" class="NO_SIGNAL" style="text-align: center; color: gray;">No VALID signals found. Check trend analysis.</td></tr>`;
        return;
    }

    validSignals.forEach(signalPackage => {
        const output = signalPackage.signal_output;
        const analysis = signalPackage.analysis_data;
        
        allAnalysisData[output.pair] = analysis;
        rowCount++;
        
        // Definisikan objek data dengan perlindungan Optional Chaining
        const h4Data = analysis.timeframes?.['4h'];
        
        // Perhitungan R/R
        const rrNumerator = (output.direction === 'LONG' ? output.take_profit_1 - output.entry_zone_end : output.entry_zone_end - output.take_profit_1);
        const rrDenominator = (output.direction === 'LONG' ? output.entry_zone_end - output.stop_loss : output.stop_loss - output.entry_zone_end);

        const rrRatio = (rrDenominator > 0 && rrNumerator > 0) 
            ? (rrNumerator / rrDenominator).toFixed(1) 
            : 'N/A';
        
        // Format Entry Zone & SL/TP
        const entryZone = `<span class="LONG">Min: ${output.entry_zone_end?.toFixed(6) ?? 'N/A'}</span><br><span class="SHORT">Max: ${output.entry_zone_start?.toFixed(6) ?? 'N/A'}</span>`;
        
        // Buat baris utama
        const row = tableBody.insertRow();
        row.classList.add(`${output.direction}-ROW`); 

        // Kolom data sinyal (Total 9 kolom)
        row.innerHTML = `
            <td>${rowCount}</td>
            <td>${output.pair}</td>
            <td class="${output.direction}">${output.direction}</td>
            <td>${analysis.price_data?.current_price?.toFixed(4) ?? 'N/A'}</td>
            <td>${entryZone}</td>
            <td>${output.stop_loss?.toFixed(6) ?? 'N/A'}</td>
            <td>${output.take_profit_1?.toFixed(6) ?? 'N/A'} (R/R: ${rrRatio})</td>
            <td>${output.trigger_indicator}</td>
            <td>
                <button class="action-btn detail-btn" data-pair="${output.pair}" data-action="detail">View Details</button>
                <button class="action-btn ai-btn" data-pair="${output.pair}" data-action="ai">AI Analysis</button>
            </td>
        `;

        // Baris untuk detail analisis (tersembunyi secara default)
        const detailRow = tableBody.insertRow();
        detailRow.id = `detail-row-${output.pair}`;
        detailRow.style.display = 'none'; // Sembunyikan default
        
        // Kolom untuk analisis data ( colspan HARUS 9)
        detailRow.innerHTML = `
            <td colspan="9" class="analysis-detail-row">
                <div class="analysis-data" id="analysis-${output.pair}">
                    </div>
            </td>
        `;
        
        // Tambahkan event listener untuk tombol Detail (View Details)
        row.querySelector('.detail-btn').addEventListener('click', (e) => {
            toggleDetailView(output.pair, detailRow, e.target);
        });
        
        // Tambahkan event listener untuk tombol AI Analysis
        row.querySelector('.ai-btn').addEventListener('click', () => {
            fetchAINarrative(analysis, output.pair);
        });
    });
}

// --- FUNGSI LOGIKA DETAIL VIEW ---

function toggleDetailView(pair, detailRow, button) {
    const detailContainer = document.getElementById(`analysis-${pair}`);

    if (detailRow.style.display === 'none') {
        renderDetailContent(pair);
        detailRow.style.display = 'table-row';
        button.textContent = 'Hide Details';
    } else {
        detailRow.style.display = 'none';
        button.textContent = 'View Details';
    }
}

function renderDetailContent(pair) {
    const analysis = allAnalysisData[pair];
    const detailContainer = document.getElementById(`analysis-${pair}`);

    // Dapatkan data dengan perlindungan
    const h4Data = analysis.timeframes?.['4h'];
    const h1Data = analysis.timeframes?.['1h'];
    const m15Data = analysis.timeframes?.['15m'];
    const contextData = analysis.context;

    // Menghasilkan konten detail yang terstruktur
    detailContainer.innerHTML = `
        <div class="detail-section">
            <div class="detail-group">
                <h4>4H Trend Filter</h4>
                <p>Trend: <span class="detail-value ${h4Data?.trend}">${h4Data?.trend ?? 'N/A'}</span></p>
                <p>EMA 50: <span class="detail-value">${h4Data?.ema_50?.toFixed(4) ?? 'N/A'}</span></p>
                <p>EMA 200: <span class="detail-value">${h4Data?.ema_200?.toFixed(4) ?? 'N/A'}</span></p>
                <p>RSI 4H: <span class="detail-value">${h4Data?.rsi?.toFixed(2) ?? 'N/A'}</span></p>
            </div>

            <div class="detail-group">
                <h4>1H Momentum Trigger</h4>
                <p>RSI 1H: <span class="detail-value">${h1Data?.rsi?.toFixed(2) ?? 'N/A'}</span></p>
                <p>MACD Hist: <span class="detail-value">${h1Data?.macd?.histogram?.toFixed(5) ?? 'N/A'}</span></p>
                <p>Stoch K/D: <span class="detail-value">${h1Data?.stochastic_k?.toFixed(2) ?? 'N/A'} / ${h1Data?.stochastic_d?.toFixed(2) ?? 'N/A'}</span></p>
                <p>MACD Line/Signal: <span class="detail-value">${h1Data?.macd?.macd_line?.toFixed(5) ?? 'N/A'} / ${h1Data?.macd?.signal_line?.toFixed(5) ?? 'N/A'}</span></p>
            </div>

            <div class="detail-group">
                <h4>Risk & Context (15M)</h4>
                <p>ATR 15M: <span class="detail-value">${m15Data?.atr?.toFixed(5) ?? 'N/A'}</span></p>
                <p>EMA Entry 15M: <span class="detail-value">${m15Data?.ema_entry?.toFixed(4) ?? 'N/A'}</span></p>
                <p>Support Levels: <span class="detail-value">${contextData?.support_levels?.join(', ') ?? 'N/A'}</span></p>
                <p>Resistance Levels: <span class="detail-value">${contextData?.resistance_levels?.join(', ') ?? 'N/A'}</span></p>
                <p>Sentiment: <span class="detail-value">${(contextData?.market_sentiment ?? 0) > 0 ? 'Bullish' : 'Bearish'}</span></p>
            </div>
        </div>
    `;
}

// === HELPER FUNCTION: CALLING /analyze ENDPOINT ===

async function fetchAINarrative(analysisData, pair) {
    const aiButton = document.querySelector(`.ai-btn[data-pair="${pair}"]`);
    const aiNarrativeContent = document.getElementById('aiNarrativeContent');
    const aiModal = document.getElementById('aiModal');

    // 1. Cek Cache (Caching System)
    if (analysisCache[pair]) {
        console.log(`[AI Cache] Loading narrative from cache for ${pair}.`);
        aiNarrativeContent.textContent = analysisCache[pair];
        aiNarrativeContent.style.color = '#2c3e50';
        aiModal.style.display = 'block';
        return; // Hentikan fungsi, tidak perlu request ke backend
    }
    
    // UI Setup untuk request baru
    aiButton.disabled = true;
    aiNarrativeContent.textContent = 'Loading AI narrative from backend...';
    aiModal.style.display = 'block';

    const analysisInput = {
        symbol: analysisData.symbol,
        timeframes: {
            "4h": analysisData.timeframes['4h'],
            "1h": analysisData.timeframes['1h'],
            "15m": analysisData.timeframes['15m'],
        },
        price_data: analysisData.price_data,
        volume: analysisData.volume,
        context: analysisData.context
    };

    try {
        const response = await fetch(`${API_BASE_URL}/analyze`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(analysisInput)
        });

        if (!response.ok) {
            const errorData = await response.json();
            throw new Error(`[Backend Error] ${errorData.narrative || errorData.detail || response.statusText}`);
        }

        const result = await response.json();
        const narrativeText = result.narrative;
        
        // 2. Simpan ke Cache (Set Cache)
        analysisCache[pair] = narrativeText;
        
        // 3. Tampilkan Hasil
        aiNarrativeContent.textContent = narrativeText;
        aiNarrativeContent.style.color = '#2c3e50';

    } catch (error) {
        console.error('AI Analysis Error:', error);
        aiNarrativeContent.textContent = `Error: ${error.message}`;
        aiNarrativeContent.style.color = 'red';
    } finally {
        aiButton.disabled = false;
    }
}


// --- CORE EVENT LISTENERS ---

const scanButton = document.getElementById('scanButton');
const closeModalBtn = document.querySelector('.close-btn');

// Daftarkan event listener
if (scanButton) {
    scanButton.addEventListener('click', scanMarket);
} 

if (closeModalBtn) {
    closeModalBtn.addEventListener('click', () => {
        document.getElementById('aiModal').style.display = 'none';
    });
}

// Logic untuk menutup modal dengan klik di luar
window.addEventListener('click', (event) => {
    const aiModal = document.getElementById('aiModal');
    if (event.target === aiModal) {
        aiModal.style.display = 'none';
    }
});
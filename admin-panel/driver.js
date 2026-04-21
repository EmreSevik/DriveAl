/**
 * DriverAlert AI — Driver Panel Client
 * Sürüşü başlat/durdur, canlı izleme, uyarılar.
 */

const API_BASE = window.location.origin;
const POLL_INTERVAL = 1000;

let pollTimer = null;
let isRunning = false;
let driverSession = null;

// Sürüş oturum takibi
let driveStartTime = null;
let driveInitialScore = 100;
let driveTimerInterval = null;

// ═══════════════════════════════════
//  SESSION YÖNETİMİ
// ═══════════════════════════════════

function getSession() {
    const raw = sessionStorage.getItem('driveralert_session');
    if (!raw) return null;
    try { return JSON.parse(raw); } catch { return null; }
}

function driverLogout() {
    // Algılama çalışıyorsa durdur
    if (isRunning) {
        fetch(`${API_BASE}/api/detection/stop`, { method: 'POST' }).catch(() => {});
    }
    sessionStorage.removeItem('driveralert_session');
    window.location.href = '/login';
}

// ═══════════════════════════════════
//  SAYFA YÜKLENME
// ═══════════════════════════════════

document.addEventListener('DOMContentLoaded', () => {
    driverSession = getSession();
    if (!driverSession || driverSession.role !== 'driver') {
        window.location.href = '/login';
        return;
    }

    const user = driverSession.user;

    // Header bilgileri
    document.getElementById('driver-header-name').textContent = user.name || 'Sürücü';

    // Karşılama ekranı
    document.getElementById('driver-greeting').textContent = `Hoş geldiniz, ${user.name || 'Sürücü'}`;
    document.getElementById('driver-id-info').textContent = `Personel No: ${user.employee_id || '—'} | Güvenlik Skoru: ${user.safety_score ?? 100}`;

    // Saat
    updateClock();
    setInterval(updateClock, 1000);

    // Uyarı kontrolü
    checkDriverWarnings();
    setInterval(() => checkDriverWarnings(), 10000);

    // Algılama zaten çalışıyor mu kontrol et
    checkExistingDetection();
});


// ═══════════════════════════════════
//  SÜRÜŞÜ BAŞLAT
// ═══════════════════════════════════

async function startDriving() {
    const btn = document.getElementById('btn-start-driving');
    btn.disabled = true;
    btn.innerHTML = '<span class="btn-spinner"></span> Başlatılıyor...';

    try {
        // Sürücüyü aktif olarak ayarla
        const user = driverSession.user;
        await fetch(`${API_BASE}/api/drivers/${user.id}/activate`, { method: 'POST' });

        // Başlamadan önce mevcut sürücü skorunu al
        try {
            const driverStats = await fetch(`${API_BASE}/api/admin/drivers/${user.id}/stats`).then(r => r.json());
            driveInitialScore = driverStats.safety_score ?? 100;
        } catch {
            driveInitialScore = user.safety_score ?? 100;
        }

        // Algılamayı başlat
        const response = await fetch(`${API_BASE}/api/detection/start`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ source: '0', confidence: 0.45, show_window: false }),
        });

        if (!response.ok) {
            const err = await response.json().catch(() => ({ detail: 'Başlatma hatası' }));
            if (!err.detail.includes('zaten')) {
                throw new Error(err.detail);
            }
        }

        // Overlay'i gizle, canlı izlemeyi göster
        document.getElementById('start-overlay').classList.add('hidden');
        document.getElementById('live-content').classList.add('visible');

        isRunning = true;
        setRunningState(true);

        // Sürüş zamanlayıcısını başlat
        driveStartTime = Date.now();
        startDriveTimer();

        // "Sürüşü Bitir" butonunu göster
        document.getElementById('btn-stop-driving').classList.add('visible');

        // Video stream başlat
        setTimeout(startVideoStream, 1500);

        // Polling başlat
        startPolling();

        showToast('Güvenlik sistemi aktif! İyi sürüşler 🚗', 'success');

    } catch (error) {
        showToast(`Hata: ${error.message}`, 'error');
        btn.disabled = false;
        btn.innerHTML = `<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polygon points="5,3 19,12 5,21" fill="currentColor"/></svg> Sürüşü Başlat`;
    }
}

async function checkExistingDetection() {
    try {
        const status = await fetch(`${API_BASE}/api/detection/status`).then(r => r.json());
        if (status.running) {
            // Zaten çalışıyor — doğrudan canlı izlemeye geç
            document.getElementById('start-overlay').classList.add('hidden');
            document.getElementById('live-content').classList.add('visible');
            isRunning = true;
            setRunningState(true);
            startVideoStream();
            startPolling();
        }
    } catch (e) { /* ignore */ }
}


// ═══════════════════════════════════
//  ADMİN UYARILARI
// ═══════════════════════════════════

async function checkDriverWarnings() {
    if (!driverSession || !driverSession.user) return;
    try {
        const data = await fetch(`${API_BASE}/api/admin/drivers/${driverSession.user.id}/warnings`).then(r => r.json());
        const warnings = data.warnings || [];
        const unread = warnings.filter(w => !w.read);

        if (unread.length > 0) {
            const bar = document.getElementById('warnings-bar');
            const textEl = document.getElementById('warnings-bar-text');
            textEl.textContent = `⚠️ Admin'den ${unread.length} yeni uyarınız var: "${unread[0].message}"`;
            bar.classList.add('visible');
        }
    } catch (e) { /* ignore */ }
}

function dismissWarningBar() {
    document.getElementById('warnings-bar').classList.remove('visible');
    // Uyarıları okundu olarak işaretle
    if (driverSession && driverSession.user) {
        fetch(`${API_BASE}/api/admin/drivers/${driverSession.user.id}/warnings`).catch(() => {});
    }
}


// ═══════════════════════════════════
//  VİDEO STREAM
// ═══════════════════════════════════

function startVideoStream() {
    const videoStream = document.getElementById('video-stream');
    const placeholder = document.getElementById('video-placeholder');
    const videoInfo = document.getElementById('video-info');
    if (!videoStream) return;

    videoStream.src = `${API_BASE}/api/detection/stream?t=${Date.now()}`;
    videoStream.style.display = 'block';
    if (placeholder) placeholder.style.display = 'none';
    if (videoInfo) videoInfo.textContent = 'Canlı yayın aktif';

    videoStream.onerror = () => {
        if (isRunning) setTimeout(startVideoStream, 2000);
    };
}

function stopVideoStream() {
    const videoStream = document.getElementById('video-stream');
    const placeholder = document.getElementById('video-placeholder');
    const videoInfo = document.getElementById('video-info');
    if (!videoStream) return;

    videoStream.src = '';
    videoStream.style.display = 'none';
    if (placeholder) placeholder.style.display = 'flex';
    if (videoInfo) videoInfo.textContent = 'Bağlantı bekleniyor...';
}


// ═══════════════════════════════════
//  DURUM POLLING
// ═══════════════════════════════════

function startPolling() {
    if (pollTimer) clearInterval(pollTimer);
    pollTimer = setInterval(async () => {
        try {
            await checkStatus();
            if (isRunning) {
                await fetchAlerts();
                await fetchViolations();
            }
        } catch (e) { /* Sessizce devam et */ }
    }, POLL_INTERVAL);
}

function setRunningState(running) {
    isRunning = running;
    const badge = document.getElementById('system-status-badge');
    const liveDot = document.getElementById('live-dot');

    if (running) {
        badge.className = 'status-badge active';
        badge.querySelector('.status-text').textContent = 'Algılama Aktif';
        if (liveDot) liveDot.classList.add('active');
    } else {
        badge.className = 'status-badge inactive';
        badge.querySelector('.status-text').textContent = 'Durduruldu';
        if (liveDot) liveDot.classList.remove('active');
    }
}

async function checkStatus() {
    try {
        const status = await fetch(`${API_BASE}/api/detection/status`).then(r => r.json());
        updateStatusUI(status);

        if (status.running && !isRunning) {
            setRunningState(true);
            startVideoStream();
        } else if (!status.running && isRunning) {
            setRunningState(false);
            stopVideoStream();
        }
    } catch (error) {
        const badge = document.getElementById('system-status-badge');
        if (badge) {
            badge.className = 'status-badge';
            badge.querySelector('.status-text').textContent = 'Bağlantı yok';
        }
    }
}

function updateStatusUI(status) {
    const setVal = (id, val) => { const el = document.getElementById(id); if (el) el.textContent = val; };

    setVal('stat-fps', status.fps || 0);
    setVal('stat-status', status.running ? 'Aktif' : 'Bekliyor');
    const statusEl = document.getElementById('stat-status');
    if (statusEl) statusEl.style.color = status.running ? 'var(--success)' : 'var(--text-muted)';

    const detCount = (status.current_detections || []).length;
    setVal('stat-detections', detCount);

    updateCurrentDetections(status.current_detections || []);

    const alertStats = status.alert_stats || {};
    setVal('stat-violations', alertStats.total_alerts || 0);

    // Seatbelt
    const seatbeltCard = document.getElementById('card-seatbelt');
    const seatbeltVal = document.getElementById('stat-seatbelt');
    const seatbeltStatus = status.seatbelt_status || 'unknown';
    if (seatbeltCard && seatbeltVal) {
        if (seatbeltStatus === 'fastened') {
            seatbeltCard.className = 'stat-card fastened'; seatbeltVal.textContent = 'Takılı ✅'; seatbeltVal.style.color = 'var(--success)';
        } else if (seatbeltStatus === 'not_fastened') {
            seatbeltCard.className = 'stat-card not-fastened'; seatbeltVal.textContent = 'Takılı Değil!'; seatbeltVal.style.color = 'var(--danger)';
        } else {
            seatbeltCard.className = 'stat-card'; seatbeltVal.textContent = '—'; seatbeltVal.style.color = '';
        }
    }

    // Drowsiness
    const drowsinessCard = document.getElementById('card-drowsiness');
    const drowsinessVal = document.getElementById('stat-drowsiness');
    const drowsiness = status.drowsiness || {};
    const drowsyLevel = drowsiness.drowsy_level || 'unknown';
    const DROWSY_LABELS = { 'FOCUSED': 'Odaklanmış', 'TIRED': 'Yorgun', 'DROWSY': 'Uykulu!', 'SLEEPING': 'UYUYOR!' };
    if (drowsinessVal) drowsinessVal.textContent = DROWSY_LABELS[drowsyLevel] || '—';
    if (drowsinessCard && drowsinessVal) {
        if (drowsyLevel === 'FOCUSED') { drowsinessCard.className = 'stat-card focused'; drowsinessVal.style.color = 'var(--success)'; }
        else if (drowsyLevel === 'TIRED') { drowsinessCard.className = 'stat-card tired'; drowsinessVal.style.color = 'var(--warning)'; }
        else if (['DROWSY', 'SLEEPING'].includes(drowsyLevel)) { drowsinessCard.className = 'stat-card drowsy'; drowsinessVal.style.color = 'var(--danger)'; }
        else { drowsinessCard.className = 'stat-card'; drowsinessVal.style.color = ''; }
    }

    updateDriverStatusBar(status);
}

function updateCurrentDetections(detections) {
    const container = document.getElementById('current-detections-list');
    if (!container) return;
    if (detections.length === 0) { container.innerHTML = '<span class="no-data">Tespit yok</span>'; return; }

    const CLASS_MAP = {
        cell_phone: { label: '📱 Telefon', class: 'phone' },
        cigarette: { label: '🚬 Sigara', class: 'cigarette' },
        seatbelt: { label: '✅ Kemer', class: 'seatbelt' },
        drowsy: { label: '😴 Uykulu', class: 'phone' },
        seatbelt_missing: { label: '⚠️ Kemer Yok', class: 'phone' },
    };

    container.innerHTML = detections.map(det => {
        const info = CLASS_MAP[det.class_name] || { label: det.class_name, class: '' };
        const confText = det.confidence > 0 ? ` ${(det.confidence * 100).toFixed(0)}%` : '';
        return `<span class="detection-chip ${info.class}">${info.label}${confText}</span>`;
    }).join('');
}

function updateDriverStatusBar(status) {
    const drowsiness = status.drowsiness || {};
    const seatbeltStatus = status.seatbelt_status || 'unknown';
    const isActive = status.running;

    setIndicator('ind-camera', isActive ? 'Aktif' : 'Kapalı', isActive ? 'green' : '', isActive ? 'active-green' : '');

    const attention = drowsiness.attention_status || '—';
    const attMap = { 'Focused': 'green', 'Tired': 'yellow', 'Distracted': 'yellow', 'Drowsy': 'red' };
    const attLabel = { 'Focused': 'Odaklı', 'Tired': 'Yorgun', 'Distracted': 'Dikkatsiz', 'Drowsy': 'Uykulu' };
    setIndicator('ind-attention', attLabel[attention] || attention, attMap[attention] || '', attMap[attention] ? `active-${attMap[attention]}` : '');

    const eyeStatus = drowsiness.eye_status || '—';
    const eyeMap = { 'OPEN': 'green', 'CLOSING': 'yellow', 'CLOSED': 'red' };
    const eyeLabel = { 'OPEN': 'Açık', 'CLOSING': 'Kapanıyor', 'CLOSED': 'Kapalı' };
    setIndicator('ind-eyes', eyeLabel[eyeStatus] || eyeStatus, eyeMap[eyeStatus] || '', eyeMap[eyeStatus] ? `active-${eyeMap[eyeStatus]}` : '');

    const beltFastened = seatbeltStatus === 'fastened';
    setIndicator('ind-seatbelt', beltFastened ? 'Takılı' : 'Takılı Değil!', beltFastened ? 'green' : 'red', beltFastened ? 'active-green' : 'active-red');
    const indSeatbelt = document.getElementById('ind-seatbelt');
    if (indSeatbelt) indSeatbelt.className = `status-indicator ${beltFastened ? 'success' : 'danger'}`;

    const level = drowsiness.drowsy_level || '—';
    const lvlMap = { 'FOCUSED': 'green', 'TIRED': 'yellow', 'DROWSY': 'red', 'SLEEPING': 'red' };
    const lvlLabel = { 'FOCUSED': 'İyi', 'TIRED': 'Yorgun', 'DROWSY': 'Uykulu', 'SLEEPING': 'Uyuyor!' };
    setIndicator('ind-condition', lvlLabel[level] || level, lvlMap[level] || '', lvlMap[level] ? `active-${lvlMap[level]}` : '');
}

function setIndicator(id, valueText, valueColor, iconClass) {
    const el = document.getElementById(id);
    if (!el) return;
    const valueEl = el.querySelector('.indicator-value');
    const iconEl = el.querySelector('.indicator-icon');
    if (valueEl) { valueEl.textContent = valueText; valueEl.className = `indicator-value ${valueColor}`; }
    if (iconEl) { iconEl.classList.remove('active-green', 'active-red', 'active-yellow'); if (iconClass) iconEl.classList.add(iconClass); }
}


// ═══════════════════════════════════
//  UYARILAR & İHLALLER
// ═══════════════════════════════════

async function fetchAlerts() {
    try {
        const alerts = await fetch(`${API_BASE}/api/alerts`).then(r => r.json());
        const container = document.getElementById('alerts-list');
        const countBadge = document.getElementById('alert-count');
        if (!container) return;

        if (countBadge) countBadge.textContent = alerts.length;

        if (alerts.length === 0) {
            container.innerHTML = '<div class="empty-state"><p>Henüz uyarı yok</p></div>';
            return;
        }

        const recent = alerts.slice(-20).reverse();
        container.innerHTML = recent.map(alert => {
            const levelClass = alert.level === 'CRITICAL' ? 'critical' : 'warning';
            const icon = alert.level === 'CRITICAL' ? '🔴' : '🟡';
            const time = new Date(alert.timestamp).toLocaleTimeString('tr-TR');
            return `<div class="alert-item ${levelClass}">
                <span class="alert-icon">${icon}</span>
                <div class="alert-content">
                    <div class="alert-message">${escapeHtml(alert.message)}</div>
                    <div class="alert-time">${time}</div>
                </div>
            </div>`;
        }).join('');
    } catch (e) { /* ignore */ }
}

async function fetchViolations() {
    try {
        const data = await fetch(`${API_BASE}/api/violations?limit=50`).then(r => r.json());
        const tbody = document.getElementById('violations-tbody');
        if (!tbody) return;
        const violations = data.violations || [];

        if (violations.length === 0) {
            tbody.innerHTML = '<tr class="empty-row"><td colspan="4">Kayıt yok</td></tr>';
            return;
        }

        const TYPE_MAP = {
            cell_phone: { label: '📱 Telefon', class: 'phone' },
            cigarette: { label: '🚬 Sigara', class: 'cigarette' },
            seatbelt_missing: { label: '⚠️ Kemer', class: 'seatbelt' },
            drowsy: { label: '😴 Uyku', class: 'phone' },
        };

        tbody.innerHTML = violations.map(v => {
            const info = TYPE_MAP[v.violation_type] || { label: v.violation_type, class: '' };
            const time = new Date(v.timestamp).toLocaleTimeString('tr-TR');
            const levelClass = v.level === 'CRITICAL' ? 'critical' : 'warning';
            return `<tr><td>${time}</td><td><span class="violation-type-badge ${info.class}">${info.label}</span></td><td>${(v.confidence * 100).toFixed(0)}%</td><td><span class="level-badge ${levelClass}">${v.level}</span></td></tr>`;
        }).join('');
    } catch (e) { /* ignore */ }
}


// ═══════════════════════════════════
//  TOAST & HELPERS
// ═══════════════════════════════════

function showToast(message, type = 'info', duration = 4000) {
    const container = document.getElementById('toast-container');
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    const icons = { success: '✅', error: '❌', warning: '⚠️', info: 'ℹ️' };
    toast.innerHTML = `<span>${icons[type] || ''}</span><span>${escapeHtml(message)}</span>`;
    container.appendChild(toast);
    setTimeout(() => {
        toast.classList.add('leaving');
        setTimeout(() => toast.remove(), 300);
    }, duration);
}

function updateClock() {
    const el = document.getElementById('header-time');
    if (el) el.textContent = new Date().toLocaleTimeString('tr-TR', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}


// ═══════════════════════════════════
//  SÜRÜŞ ZAMANLAYICISI
// ═══════════════════════════════════

function startDriveTimer() {
    const timerEl = document.getElementById('drive-timer');
    if (driveTimerInterval) clearInterval(driveTimerInterval);

    driveTimerInterval = setInterval(() => {
        if (!driveStartTime) return;
        const elapsed = Math.floor((Date.now() - driveStartTime) / 1000);
        const h = Math.floor(elapsed / 3600);
        const m = Math.floor((elapsed % 3600) / 60);
        const s = elapsed % 60;
        if (timerEl) {
            timerEl.textContent = h > 0
                ? `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
                : `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
        }
    }, 1000);
}

function getElapsedFormatted() {
    if (!driveStartTime) return '00:00';
    const elapsed = Math.floor((Date.now() - driveStartTime) / 1000);
    const h = Math.floor(elapsed / 3600);
    const m = Math.floor((elapsed % 3600) / 60);
    const s = elapsed % 60;
    if (h > 0) return `${h} saat ${m} dk ${s} sn`;
    if (m > 0) return `${m} dk ${s} sn`;
    return `${s} sn`;
}


// ═══════════════════════════════════
//  SÜRÜŞÜ BİTİR
// ═══════════════════════════════════

async function stopDriving() {
    // Zamanlayıcıyı durdur
    if (driveTimerInterval) {
        clearInterval(driveTimerInterval);
        driveTimerInterval = null;
    }

    // Polling durdur
    if (pollTimer) {
        clearInterval(pollTimer);
        pollTimer = null;
    }

    // Sürüş süresi
    const durationText = getElapsedFormatted();

    // Algılamayı durdur
    try {
        await fetch(`${API_BASE}/api/detection/stop`, { method: 'POST' });
    } catch (e) { /* ignore */ }

    isRunning = false;
    setRunningState(false);
    stopVideoStream();

    // "Sürüşü Bitir" butonunu gizle
    document.getElementById('btn-stop-driving').classList.remove('visible');

    // Sürücü istatistiklerini al
    let finalScore = driveInitialScore;
    let totalViolations = 0;
    let violationsList = [];

    try {
        const user = driverSession.user;
        const [stats, violationsData] = await Promise.all([
            fetch(`${API_BASE}/api/admin/drivers/${user.id}/stats`).then(r => r.json()),
            fetch(`${API_BASE}/api/admin/drivers/${user.id}/violations`).then(r => r.json()),
        ]);

        finalScore = stats.safety_score ?? 100;
        totalViolations = stats.total_violations || 0;
        violationsList = (violationsData.violations || []).filter(v => {
            // Sadece bu sürüş oturumundaki ihlalleri göster
            if (!driveStartTime) return true;
            const vTime = new Date(v.timestamp).getTime();
            return vTime >= driveStartTime;
        });
    } catch (e) { /* ignore */ }

    const scoreLoss = Math.max(0, driveInitialScore - finalScore);

    // Özet overlayını doldur
    showSessionSummary(durationText, violationsList, scoreLoss, finalScore);
}

function showSessionSummary(duration, violations, scoreLoss, finalScore) {
    // Süre
    document.getElementById('summary-duration').textContent = duration;

    // İhlal sayısı
    document.getElementById('summary-violations').textContent = violations.length;

    // Kaybedilen puan
    const lossEl = document.getElementById('summary-score-loss');
    lossEl.textContent = scoreLoss > 0 ? `-${scoreLoss}` : '0';
    lossEl.style.color = scoreLoss > 0 ? 'var(--danger)' : 'var(--success)';

    // Güncel puan
    const scoreEl = document.getElementById('summary-final-score');
    scoreEl.textContent = finalScore;
    scoreEl.style.color = finalScore >= 70 ? 'var(--success)' : finalScore >= 40 ? 'var(--warning)' : 'var(--danger)';

    // İkon durumu
    const iconEl = document.getElementById('summary-icon');
    const iconSvg = document.getElementById('summary-icon-svg');
    const titleEl = document.getElementById('summary-title');
    const subtitleEl = document.getElementById('summary-subtitle');

    if (violations.length === 0) {
        iconEl.className = 'summary-icon good';
        iconSvg.style.stroke = 'var(--success)';
        titleEl.textContent = 'Mükemmel Sürüş! 🌟';
        subtitleEl.textContent = 'Hiçbir ihlal yapmadınız. Tebrikler!';
    } else if (scoreLoss <= 2) {
        iconEl.className = 'summary-icon warning';
        iconSvg.style.stroke = 'var(--warning)';
        titleEl.textContent = 'Sürüş Tamamlandı';
        subtitleEl.textContent = 'Birkaç ihlal tespit edildi. Dikkatli olun!';
    } else {
        iconEl.className = 'summary-icon bad';
        iconSvg.style.stroke = 'var(--danger)';
        titleEl.textContent = 'Dikkat Gerekiyor! ⚠️';
        subtitleEl.textContent = 'Çok fazla ihlal tespit edildi. Lütfen daha dikkatli olun.';
    }

    // İhlal detay listesi
    const listEl = document.getElementById('summary-violations-list');
    if (violations.length > 0) {
        const TYPE_MAP = {
            cell_phone: '📱 Telefon',
            cigarette: '🚬 Sigara',
            seatbelt_missing: '⚠️ Kemer',
            drowsy: '😴 Uyku',
        };

        listEl.innerHTML = violations.map(v => {
            const label = TYPE_MAP[v.violation_type] || v.violation_type;
            const time = new Date(v.timestamp).toLocaleTimeString('tr-TR');
            const levelColor = v.level === 'CRITICAL' ? 'var(--danger)' : 'var(--warning)';
            return `<div class="summary-violation-row">
                <span class="summary-violation-type">${label}</span>
                <span style="color: var(--text-muted);">${time}</span>
                <span style="color: ${levelColor}; font-weight: 700; font-size: 0.72rem;">${v.level}</span>
            </div>`;
        }).join('');
        listEl.style.display = 'block';
    } else {
        listEl.style.display = 'none';
    }

    // Overlay'i göster
    document.getElementById('session-summary-overlay').classList.add('visible');
}

function newDriveSession() {
    // Özet overlayını kapat
    document.getElementById('session-summary-overlay').classList.remove('visible');

    // Canlı içeriği gizle
    document.getElementById('live-content').classList.remove('visible');

    // Başlat overlayını tekrar göster
    document.getElementById('start-overlay').classList.remove('hidden');

    // Butonu resetle
    const btn = document.getElementById('btn-start-driving');
    btn.disabled = false;
    btn.innerHTML = `<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polygon points="5,3 19,12 5,21" fill="currentColor"/></svg> Sürüşü Başlat`;

    // Timer reset
    driveStartTime = null;
    document.getElementById('drive-timer').textContent = '00:00';
}

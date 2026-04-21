/**
 * DriverAlert AI — Admin Dashboard Client
 * Session kontrolü, sidebar navigasyon, sürücü yönetimi, uyarı sistemi.
 */

// ═══════════════════════════════════
//  KONFİGÜRASYON
// ═══════════════════════════════════

const API_BASE = window.location.origin;
const POLL_INTERVAL = 1500;

let pollTimer = null;
let isRunning = false;
let currentPage = 'dashboard';
let allDriversData = [];

// ═══════════════════════════════════
//  SESSION YÖNETİMİ
// ═══════════════════════════════════

function getSession() {
    const raw = sessionStorage.getItem('driveralert_session');
    if (!raw) return null;
    try { return JSON.parse(raw); } catch { return null; }
}

function clearSession() {
    sessionStorage.removeItem('driveralert_session');
}

function logout() {
    clearSession();
    window.location.href = '/login';
}

// ═══════════════════════════════════
//  SAYFA YÜKLENME
// ═══════════════════════════════════

document.addEventListener('DOMContentLoaded', () => {
    // Session kontrolü
    const session = getSession();
    if (!session || session.role !== 'admin') {
        window.location.href = '/login';
        return;
    }

    // Admin adını göster
    const nameEl = document.getElementById('admin-name');
    if (nameEl && session.user) {
        nameEl.textContent = session.user.name || 'Admin';
    }

    updateClock();
    setInterval(updateClock, 1000);

    // Confidence slider
    const slider = document.getElementById('confidence-input');
    const valueDisplay = document.getElementById('confidence-value');
    if (slider && valueDisplay) {
        slider.addEventListener('input', () => {
            valueDisplay.textContent = parseFloat(slider.value).toFixed(2);
        });
    }

    // İlk durum kontrolü + veri yükle
    checkStatus();
    fetchDashboardData();
    fetchDrivers();

    // Polling başlat
    startPolling();
});


// ═══════════════════════════════════
//  NAVİGASYON
// ═══════════════════════════════════

function navigateTo(page) {
    currentPage = page;

    // Nav items güncelle
    document.querySelectorAll('.nav-item').forEach(btn => {
        btn.classList.toggle('active', btn.dataset.page === page);
    });

    // Sayfaları güncelle
    document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
    const target = document.getElementById(`page-${page}`);
    if (target) target.classList.add('active');

    // Sayfa başlığı
    const titles = { dashboard: 'Dashboard', live: 'Canlı İzleme', drivers: 'Sürücü Yönetimi', alerts: 'Uyarılar & İhlaller' };
    document.getElementById('page-title').textContent = titles[page] || page;

    // Sayfa geçişinde veri yenile
    if (page === 'dashboard') fetchDashboardData();
    if (page === 'drivers') fetchDrivers();
    if (page === 'alerts') { fetchAlerts(); fetchViolations(); }

    // Mobilde sidebar kapat
    document.getElementById('sidebar').classList.remove('open');
}

function toggleSidebar() {
    document.getElementById('sidebar').classList.toggle('open');
}


// ═══════════════════════════════════
//  API İLETİŞİM
// ═══════════════════════════════════

async function apiRequest(endpoint, method = 'GET', body = null) {
    try {
        const options = { method, headers: { 'Content-Type': 'application/json' } };
        if (body) options.body = JSON.stringify(body);
        const response = await fetch(`${API_BASE}${endpoint}`, options);
        if (!response.ok) {
            const error = await response.json().catch(() => ({ detail: 'Bilinmeyen hata' }));
            throw new Error(error.detail || `HTTP ${response.status}`);
        }
        return await response.json();
    } catch (error) {
        console.error(`API Hatası [${endpoint}]:`, error.message);
        throw error;
    }
}


// ═══════════════════════════════════
//  DASHBOARD VERİLERİ
// ═══════════════════════════════════

async function fetchDashboardData() {
    try {
        const data = await apiRequest('/api/admin/dashboard');
        updateDashboardStats(data.stats);
        updateDashboardDriverList(data.drivers);
        await fetchDashboardCriticalAlerts();
        updateDashboardTimeline(data.drivers);
    } catch (e) {
        console.error('Dashboard verisi yüklenemedi', e);
    }
}

function updateDashboardStats(stats) {
    animateCounter('adm-total-drivers', stats.total_drivers || 0);
    animateCounter('adm-active-drivers', stats.active_drivers || 0);
    animateCounter('adm-total-violations', stats.total_violations || 0);
    animateCounter('adm-safety-score', stats.avg_safety_score || 100);
}

function animateCounter(elementId, targetValue) {
    const el = document.getElementById(elementId);
    if (!el) return;
    const current = parseInt(el.textContent) || 0;
    if (current === targetValue) return;

    const step = targetValue > current ? 1 : -1;
    const diff = Math.abs(targetValue - current);
    const interval = Math.max(20, 300 / diff);

    let value = current;
    const timer = setInterval(() => {
        value += step;
        el.textContent = value;
        if (value === targetValue) clearInterval(timer);
    }, interval);
}

function updateDashboardDriverList(drivers) {
    const container = document.getElementById('dashboard-driver-list');
    if (!container) return;

    if (!drivers || drivers.length === 0) {
        container.innerHTML = '<div class="empty-state"><p>Sürücü yok</p></div>';
        return;
    }

    container.innerHTML = drivers.map(d => {
        const scoreClass = d.safety_score >= 70 ? 'high' : d.safety_score >= 40 ? 'medium' : 'low';
        const statusDot = d.status === 'active' ? '🟢' : '🔴';
        const photoUrl = d.photo_path
            ? `${API_BASE}/photos/${d.photo_path.split('/').pop()}`
            : `data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='36' height='36' viewBox='0 0 24 24' fill='none' stroke='%238888a0' stroke-width='1'><path d='M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2'/><circle cx='12' cy='7' r='4'/></svg>`;

        return `<div class="driver-status-item">
            <img src="${photoUrl}" alt="${d.name}" class="driver-mini-avatar" onerror="this.src='data:image/svg+xml;utf8,<svg xmlns=\\'http://www.w3.org/2000/svg\\' width=\\'36\\' height=\\'36\\' viewBox=\\'0 0 24 24\\' fill=\\'none\\' stroke=\\'%238888a0\\' stroke-width=\\'1\\'><path d=\\'M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2\\'/><circle cx=\\'12\\' cy=\\'7\\' r=\\'4\\'/></svg>'">
            <div class="driver-mini-info">
                <div class="driver-mini-name">${statusDot} ${escapeHtml(d.name)}</div>
                <div class="driver-mini-detail">İhlal: ${d.total_violations} | Uyarı: ${d.total_warnings}</div>
            </div>
            <span class="safety-score-badge ${scoreClass}">${d.safety_score}</span>
        </div>`;
    }).join('');
}

async function fetchDashboardCriticalAlerts() {
    try {
        const data = await apiRequest('/api/admin/alerts/critical');
        const container = document.getElementById('dashboard-critical-list');
        const countEl = document.getElementById('critical-count');
        if (!container) return;

        countEl.textContent = data.total || 0;

        if (!data.critical_alerts || data.critical_alerts.length === 0) {
            container.innerHTML = '<div class="empty-state"><p>Kritik uyarı yok ✅</p></div>';
            return;
        }

        container.innerHTML = data.critical_alerts.slice(-10).reverse().map(alert => {
            const time = new Date(alert.timestamp).toLocaleTimeString('tr-TR');
            return `<div class="critical-item">
                <span class="alert-icon">🔴</span>
                <div class="alert-content">
                    <div class="alert-message">${escapeHtml(alert.message)}</div>
                    <div class="alert-time">${time}</div>
                </div>
            </div>`;
        }).join('');

        // Alert badge güncelle
        const navBadge = document.getElementById('nav-alert-badge');
        if (navBadge && data.total > 0) {
            navBadge.textContent = data.total;
            navBadge.style.display = 'inline';
        }
    } catch (e) { /* ignore */ }
}

function updateDashboardTimeline(drivers) {
    const container = document.getElementById('dashboard-timeline');
    if (!container) return;

    const events = [];

    drivers.forEach(d => {
        if (d.last_violation) {
            events.push({
                time: new Date(d.last_violation),
                text: `${d.name} — İhlal`,
                type: 'danger',
            });
        }
        if (d.total_warnings > 0) {
            events.push({
                time: new Date(),
                text: `${d.name} — ${d.total_warnings} uyarı`,
                type: 'warning',
            });
        }
    });

    events.sort((a, b) => b.time - a.time);

    if (events.length === 0) {
        container.innerHTML = '<div class="empty-state"><p>Henüz aktivite yok</p></div>';
        return;
    }

    container.innerHTML = events.slice(0, 15).map(e => {
        const time = e.time.toLocaleTimeString('tr-TR', { hour: '2-digit', minute: '2-digit' });
        return `<div class="timeline-item">
            <span class="timeline-dot ${e.type}"></span>
            <span>${time} — ${escapeHtml(e.text)}</span>
        </div>`;
    }).join('');
}


// ═══════════════════════════════════
//  ALGILAMA KONTROL
// ═══════════════════════════════════

async function startDetection() {
    const source = document.getElementById('source-input').value;
    const confidence = parseFloat(document.getElementById('confidence-input').value);
    const btnStart = document.getElementById('btn-start');
    btnStart.disabled = true;
    btnStart.innerHTML = `<svg class="spin" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10" opacity="0.3"/><path d="M12 2a10 10 0 019.95 9"/></svg> Başlatılıyor...`;

    try {
        await apiRequest('/api/detection/start', 'POST', { source, confidence, show_window: false });
        showToast('Algılama başlatıldı!', 'success');
        setRunningState(true);
        setTimeout(startVideoStream, 1500);
    } catch (error) {
        showToast(`Hata: ${error.message}`, 'error');
        btnStart.disabled = false;
        btnStart.innerHTML = `<svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><polygon points="5,3 19,12 5,21"/></svg> Başlat`;
    }
}

async function stopDetection() {
    try {
        await apiRequest('/api/detection/stop', 'POST');
        showToast('Algılama durduruldu', 'info');
        setRunningState(false);
        stopVideoStream();
    } catch (error) {
        showToast(`Hata: ${error.message}`, 'error');
    }
}

function setRunningState(running) {
    isRunning = running;
    const btnStart = document.getElementById('btn-start');
    const btnStop = document.getElementById('btn-stop');
    const badge = document.getElementById('system-status-badge');
    const liveDot = document.getElementById('live-dot');

    if (!btnStart) return;

    btnStart.disabled = running;
    btnStop.disabled = !running;

    if (running) {
        btnStart.innerHTML = `<svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><polygon points="5,3 19,12 5,21"/></svg> Çalışıyor`;
        badge.className = 'status-badge active';
        badge.querySelector('.status-text').textContent = 'Algılama Aktif';
        if (liveDot) liveDot.classList.add('active');
    } else {
        btnStart.innerHTML = `<svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><polygon points="5,3 19,12 5,21"/></svg> Başlat`;
        badge.className = 'status-badge inactive';
        badge.querySelector('.status-text').textContent = 'Durduruldu';
        if (liveDot) liveDot.classList.remove('active');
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

async function checkStatus() {
    try {
        const status = await apiRequest('/api/detection/status');
        updateStatusUI(status);
        if (status.running && !isRunning) { setRunningState(true); startVideoStream(); }
        else if (!status.running && isRunning) { setRunningState(false); stopVideoStream(); }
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
//  UYARILAR
// ═══════════════════════════════════

async function fetchAlerts() {
    try {
        const alerts = await apiRequest('/api/alerts');
        updateAlertsUI(alerts);

        // Full alerts page
        if (currentPage === 'alerts') {
            updateFullAlertsUI(alerts);
        }
    } catch (e) { /* ignore */ }
}

function updateAlertsUI(alerts) {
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
}

function updateFullAlertsUI(alerts) {
    const container = document.getElementById('full-alerts-list');
    if (!container) return;

    if (alerts.length === 0) {
        container.innerHTML = '<div class="empty-state"><p>Henüz uyarı yok</p></div>';
        return;
    }

    const recent = alerts.slice(-50).reverse();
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
}


// ═══════════════════════════════════
//  İHLALLER
// ═══════════════════════════════════

async function fetchViolations() {
    try {
        const data = await apiRequest('/api/violations?limit=50');
        updateViolationsUI(data);
        if (currentPage === 'alerts') updateFullViolationsUI(data);
    } catch (e) { /* ignore */ }
}

function updateViolationsUI(data) {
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
}

function updateFullViolationsUI(data) {
    const tbody = document.getElementById('full-violations-tbody');
    if (!tbody) return;
    const violations = data.violations || [];

    if (violations.length === 0) {
        tbody.innerHTML = '<tr class="empty-row"><td colspan="5">Kayıt yok</td></tr>';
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
        return `<tr><td>${time}</td><td>${escapeHtml(v.driver_name || '—')}</td><td><span class="violation-type-badge ${info.class}">${info.label}</span></td><td>${(v.confidence * 100).toFixed(0)}%</td><td><span class="level-badge ${levelClass}">${v.level}</span></td></tr>`;
    }).join('');
}

async function clearViolations() {
    if (!confirm('Tüm ihlal geçmişi silinecek. Emin misiniz?')) return;
    try {
        await apiRequest('/api/violations', 'DELETE');
        showToast('İhlal geçmişi temizlendi', 'info');
        await fetchViolations();
    } catch (error) { showToast(`Hata: ${error.message}`, 'error'); }
}


// ═══════════════════════════════════
//  SÜRÜCÜ YÖNETİMİ
// ═══════════════════════════════════

let activeDriverId = null;

async function fetchDrivers() {
    try {
        const data = await apiRequest('/api/drivers');
        activeDriverId = data.stats.current_driver_id;
        allDriversData = data.drivers;
        updateDriversTable(data.drivers);
        updateActiveDriverBadge(data.stats);
    } catch (e) { console.error("Sürücüler yüklenemedi", e); }
}

function updateActiveDriverBadge(stats) {
    const activeNameEl = document.getElementById('active-driver-name');
    const activeBadgeEl = document.getElementById('active-driver-badge');
    if (!activeNameEl || !activeBadgeEl) return;

    if (stats.current_driver_id) {
        activeNameEl.textContent = stats.current_driver;
        activeBadgeEl.style.background = 'rgba(16, 185, 129, 0.1)';
        activeBadgeEl.style.color = 'var(--success)';
        activeBadgeEl.style.borderColor = 'rgba(16, 185, 129, 0.2)';
    } else {
        activeNameEl.textContent = 'Sürücü Seçilmedi';
        activeBadgeEl.style.background = 'rgba(239, 68, 68, 0.1)';
        activeBadgeEl.style.color = 'var(--danger)';
        activeBadgeEl.style.borderColor = 'rgba(239, 68, 68, 0.2)';
    }
}

function updateDriversTable(drivers) {
    const tbody = document.getElementById('drivers-tbody');
    if (!tbody) return;

    if (!drivers || drivers.length === 0) {
        tbody.innerHTML = '<tr class="empty-row"><td colspan="7">Henüz sürücü eklenmedi</td></tr>';
        return;
    }

    tbody.innerHTML = drivers.map(d => {
        const status = d.status || 'active';
        const safetyScore = d.safety_score ?? 100;
        const scoreColor = safetyScore >= 70 ? 'var(--success)' : safetyScore >= 40 ? 'var(--warning)' : 'var(--danger)';
        const isCurrentActive = d.id === activeDriverId;

        const photoUrl = d.photo_path
            ? `${API_BASE}/photos/${d.photo_path.split('/').pop()}`
            : `data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='40' height='40' viewBox='0 0 24 24' fill='none' stroke='%238888a0' stroke-width='1'><path d='M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2'/><circle cx='12' cy='7' r='4'/></svg>`;

        let actionButtons = '';
        if (status === 'active') {
            actionButtons += `<button class="btn-action btn-warn" onclick="openWarnModal('${d.id}', '${escapeHtml(d.first_name)} ${escapeHtml(d.last_name)}')" title="Uyarı Gönder">⚠️</button>`;
            if (!isCurrentActive) {
                actionButtons += `<button class="btn-action btn-activate" onclick="setActiveDriver('${d.id}')" title="Aktif Sürücü Yap">✅</button>`;
            }
            actionButtons += `<button class="btn-action btn-suspend" onclick="suspendDriver('${d.id}')" title="Askıya Al">⏸️</button>`;
        } else {
            actionButtons += `<button class="btn-action btn-activate" onclick="reactivateDriver('${d.id}')" title="Aktifleştir">▶️</button>`;
        }
        actionButtons += `<button class="btn-action btn-delete" onclick="deleteDriver('${d.id}')" title="Sil">🗑️</button>`;

        return `<tr>
            <td>
                <div class="driver-cell">
                    <img src="${photoUrl}" alt="${d.first_name}" class="driver-table-avatar" onerror="this.src='data:image/svg+xml;utf8,<svg xmlns=\\'http://www.w3.org/2000/svg\\' width=\\'40\\' height=\\'40\\' viewBox=\\'0 0 24 24\\' fill=\\'none\\' stroke=\\'%238888a0\\' stroke-width=\\'1\\'><path d=\\'M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2\\'/><circle cx=\\'12\\' cy=\\'7\\' r=\\'4\\'/></svg>'">
                    <span class="driver-table-name" style="cursor: pointer; text-decoration: underline; text-decoration-color: rgba(99,102,241,0.3); text-underline-offset: 2px;" onclick="openDriverDetail('${d.id}')">${escapeHtml(d.first_name)} ${escapeHtml(d.last_name)}${isCurrentActive ? ' 🟢' : ''}</span>
                </div>
            </td>
            <td>${escapeHtml(d.employee_id || '—')}</td>
            <td><span class="status-chip ${status}">${status === 'active' ? 'Aktif' : 'Askıda'}</span></td>
            <td>
                <span class="score-bar"><span class="score-bar-fill" style="width: ${safetyScore}%; background: ${scoreColor};"></span></span>
                <strong style="color: ${scoreColor}">${safetyScore}</strong>
            </td>
            <td><strong style="color: var(--danger)">${d.total_violations || 0}</strong></td>
            <td>${d.total_warnings || 0}</td>
            <td><div class="actions-cell">${actionButtons}</div></td>
        </tr>`;
    }).join('');
}

function filterDrivers() {
    const search = (document.getElementById('driver-search')?.value || '').toLowerCase();
    const statusFilter = document.getElementById('driver-filter')?.value || 'all';

    const filtered = allDriversData.filter(d => {
        const name = `${d.first_name} ${d.last_name}`.toLowerCase();
        const empId = (d.employee_id || '').toLowerCase();
        const matchSearch = name.includes(search) || empId.includes(search);
        const matchStatus = statusFilter === 'all' || d.status === statusFilter;
        return matchSearch && matchStatus;
    });

    updateDriversTable(filtered);
}

async function setActiveDriver(id) {
    try {
        await apiRequest(`/api/drivers/${id}/activate`, 'POST');
        showToast('Aktif sürücü değiştirildi', 'success');
        fetchDrivers();
        fetchDashboardData();
    } catch (e) { showToast('Sürücü aktifleştirilemedi', 'error'); }
}

async function suspendDriver(id) {
    if (!confirm('Sürücüyü askıya almak istediğinize emin misiniz?')) return;
    try {
        await apiRequest(`/api/admin/drivers/${id}/suspend`, 'POST');
        showToast('Sürücü askıya alındı', 'warning');
        fetchDrivers();
        fetchDashboardData();
    } catch (e) { showToast('İşlem başarısız', 'error'); }
}

async function reactivateDriver(id) {
    try {
        await apiRequest(`/api/admin/drivers/${id}/activate`, 'POST');
        showToast('Sürücü aktifleştirildi', 'success');
        fetchDrivers();
        fetchDashboardData();
    } catch (e) { showToast('İşlem başarısız', 'error'); }
}

async function deleteDriver(id) {
    if (!confirm('Sürücüyü silmek istediğinize emin misiniz?')) return;
    try {
        await apiRequest(`/api/drivers/${id}`, 'DELETE');
        showToast('Sürücü silindi', 'info');
        fetchDrivers();
        fetchDashboardData();
    } catch (e) { showToast('Sürücü silinemedi', 'error'); }
}


// ═══════════════════════════════════
//  SÜRÜCÜ EKLEME MODALI
// ═══════════════════════════════════

function openAddDriverModal() {
    document.getElementById('add-driver-form').reset();
    document.getElementById('photo-preview').style.display = 'flex';
    document.getElementById('photo-preview-img').style.display = 'none';
    document.getElementById('add-driver-modal').style.display = 'flex';
}

function closeAddDriverModal() {
    document.getElementById('add-driver-modal').style.display = 'none';
}

function previewPhoto(event) {
    const file = event.target.files[0];
    if (file) {
        const reader = new FileReader();
        reader.onload = function(e) {
            document.getElementById('photo-preview').style.display = 'none';
            const img = document.getElementById('photo-preview-img');
            img.src = e.target.result;
            img.style.display = 'block';
        };
        reader.readAsDataURL(file);
    }
}

async function submitAddDriver(e) {
    e.preventDefault();
    const btn = document.getElementById('btn-add-driver');
    btn.disabled = true;
    btn.innerHTML = 'Yükleniyor...';

    try {
        const formData = new FormData();
        formData.append('first_name', document.getElementById('driver-firstname').value);
        formData.append('last_name', document.getElementById('driver-lastname').value);
        formData.append('employee_id', document.getElementById('driver-empid').value);
        formData.append('phone', document.getElementById('driver-phone').value);

        const photoFile = document.getElementById('driver-photo').files[0];
        if (photoFile) formData.append('photo', photoFile);

        const response = await fetch(`${API_BASE}/api/drivers`, { method: 'POST', body: formData });
        if (!response.ok) throw new Error('Ekleme başarısız');

        showToast('Sürücü başarıyla eklendi', 'success');
        closeAddDriverModal();
        fetchDrivers();
        fetchDashboardData();
    } catch (error) {
        showToast(`Hata: ${error.message}`, 'error');
    } finally {
        btn.disabled = false;
        btn.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="20,6 9,17 4,12"/></svg> Kaydet';
    }
}


// ═══════════════════════════════════
//  UYARI GÖNDERME MODALI
// ═══════════════════════════════════

function openWarnModal(driverId, driverName) {
    document.getElementById('warn-driver-id').value = driverId;
    document.getElementById('warn-driver-info').innerHTML = `⚠️ <strong>${escapeHtml(driverName)}</strong> sürücüsüne uyarı gönderilecek`;
    document.getElementById('warn-message').value = '';
    document.getElementById('warn-driver-modal').style.display = 'flex';
}

function closeWarnModal() {
    document.getElementById('warn-driver-modal').style.display = 'none';
}

function setWarnMessage(msg) {
    document.getElementById('warn-message').value = msg;
}

async function submitWarning(e) {
    e.preventDefault();
    const driverId = document.getElementById('warn-driver-id').value;
    const message = document.getElementById('warn-message').value.trim();

    if (!message) { showToast('Uyarı mesajı boş olamaz', 'warning'); return; }

    const btn = document.getElementById('btn-send-warn');
    btn.disabled = true;
    btn.innerHTML = 'Gönderiliyor...';

    try {
        await apiRequest(`/api/admin/drivers/${driverId}/warn`, 'POST', { message });
        showToast('Uyarı başarıyla gönderildi', 'success');
        closeWarnModal();
        fetchDrivers();
        fetchDashboardData();
    } catch (error) {
        showToast(`Hata: ${error.message}`, 'error');
    } finally {
        btn.disabled = false;
        btn.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="22" y1="2" x2="11" y2="13"/><polygon points="22,2 15,22 11,13 2,9"/></svg> Uyarı Gönder';
    }
}


// ═══════════════════════════════════
//  TOAST BİLDİRİMLER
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


// ═══════════════════════════════════
//  YARDIMCI FONKSİYONLAR
// ═══════════════════════════════════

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
//  SÜRÜCÜ DETAY MODALI
// ═══════════════════════════════════

async function openDriverDetail(driverId) {
    const modal = document.getElementById('driver-detail-modal');
    modal.style.display = 'flex';

    // Sürücü bilgilerini yükle
    try {
        const [stats, violationsData, warningsData] = await Promise.all([
            apiRequest(`/api/admin/drivers/${driverId}/stats`),
            apiRequest(`/api/admin/drivers/${driverId}/violations`),
            apiRequest(`/api/admin/drivers/${driverId}/warnings`),
        ]);

        // Profil bilgileri
        const name = violationsData.driver_name || '—';
        document.getElementById('detail-name').textContent = name;
        document.getElementById('detail-avatar').textContent = name[0]?.toUpperCase() || '?';
        document.getElementById('detail-meta').textContent = `ID: ${driverId} | Personel: ${stats.employee_id || '—'}`;

        // Güvenlik skoru
        const score = stats.safety_score ?? 100;
        const scoreEl = document.getElementById('detail-score');
        scoreEl.textContent = score;
        scoreEl.style.color = score >= 70 ? 'var(--success)' : score >= 40 ? 'var(--warning)' : 'var(--danger)';

        // Mini stat kartları
        document.getElementById('detail-violations-count').textContent = stats.total_violations || 0;
        document.getElementById('detail-warnings-count').textContent = stats.total_warnings || 0;

        const statusEl = document.getElementById('detail-status');
        const status = stats.status || 'active';
        statusEl.textContent = status === 'active' ? 'Aktif' : 'Askıda';
        statusEl.style.color = status === 'active' ? 'var(--success)' : 'var(--danger)';

        // İhlal tablosu
        const tbody = document.getElementById('detail-violations-tbody');
        const violations = violationsData.violations || [];

        if (violations.length === 0) {
            tbody.innerHTML = '<tr class="empty-row"><td colspan="4">Bu sürücünün ihlali yok ✅</td></tr>';
        } else {
            const TYPE_MAP = {
                cell_phone: { label: '📱 Telefon', class: 'phone' },
                cigarette: { label: '🚬 Sigara', class: 'cigarette' },
                seatbelt_missing: { label: '⚠️ Kemer', class: 'seatbelt' },
                drowsy: { label: '😴 Uyku', class: 'phone' },
            };

            tbody.innerHTML = violations.map(v => {
                const info = TYPE_MAP[v.violation_type] || { label: v.violation_type, class: '' };
                const time = new Date(v.timestamp).toLocaleString('tr-TR', {
                    day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit'
                });
                const levelClass = v.level === 'CRITICAL' ? 'critical' : 'warning';
                return `<tr>
                    <td>${time}</td>
                    <td><span class="violation-type-badge ${info.class}">${info.label}</span></td>
                    <td>${(v.confidence * 100).toFixed(0)}%</td>
                    <td><span class="level-badge ${levelClass}">${v.level}</span></td>
                </tr>`;
            }).join('');
        }

    } catch (e) {
        console.error('Sürücü detayı yüklenemedi:', e);
        document.getElementById('detail-violations-tbody').innerHTML =
            '<tr class="empty-row"><td colspan="4">Veriler yüklenemedi</td></tr>';
    }
}

function closeDriverDetail() {
    document.getElementById('driver-detail-modal').style.display = 'none';
}

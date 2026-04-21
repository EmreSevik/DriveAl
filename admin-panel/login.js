/**
 * DriverAlert AI — Login Page Logic
 * Admin & sürücü giriş işlemleri, session yönetimi.
 */

const API_BASE = window.location.origin;

// ═══════════════════════════════════
//  SESSION YÖNETİMİ
// ═══════════════════════════════════

function getSession() {
    const raw = sessionStorage.getItem('driveralert_session');
    if (!raw) return null;
    try {
        return JSON.parse(raw);
    } catch {
        return null;
    }
}

function setSession(data) {
    sessionStorage.setItem('driveralert_session', JSON.stringify(data));
}

function clearSession() {
    sessionStorage.removeItem('driveralert_session');
}

// Eğer zaten giriş yapmışsa yönlendir
document.addEventListener('DOMContentLoaded', () => {
    const session = getSession();
    if (session) {
        if (session.role === 'admin') {
            window.location.href = '/dashboard';
        } else if (session.role === 'driver') {
            window.location.href = '/driver-panel';
        }
    }
});


// ═══════════════════════════════════
//  TAB GEÇİŞ
// ═══════════════════════════════════

function switchTab(tab) {
    // Tab butonlarını güncelle
    document.querySelectorAll('.tab-btn').forEach(btn => {
        btn.classList.toggle('active', btn.dataset.tab === tab);
    });

    // Formları güncelle
    document.getElementById('admin-login-form').classList.toggle('active', tab === 'admin');
    document.getElementById('driver-login-form').classList.toggle('active', tab === 'driver');

    // Hata mesajlarını temizle
    hideError('admin-error');
    hideError('driver-error');
}


// ═══════════════════════════════════
//  ADMIN GİRİŞ
// ═══════════════════════════════════

async function handleAdminLogin(e) {
    e.preventDefault();

    const username = document.getElementById('admin-username').value.trim();
    const password = document.getElementById('admin-password').value;
    const btn = document.getElementById('admin-login-btn');

    if (!username || !password) {
        showError('admin-error', 'Kullanıcı adı ve şifre gerekli');
        return;
    }

    setButtonLoading(btn, true);
    hideError('admin-error');

    try {
        const response = await fetch(`${API_BASE}/api/auth/admin/login`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ username, password }),
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.detail || 'Giriş başarısız');
        }

        // Session kaydet
        setSession({
            role: 'admin',
            user: data.user,
            loginTime: new Date().toISOString(),
        });

        // Başarı animasyonu
        btn.innerHTML = '✅ Giriş Başarılı!';
        btn.style.background = 'var(--success)';

        setTimeout(() => {
            window.location.href = '/dashboard';
        }, 800);

    } catch (error) {
        showError('admin-error', error.message);
        setButtonLoading(btn, false);
    }
}


// ═══════════════════════════════════
//  SÜRÜCÜ GİRİŞ
// ═══════════════════════════════════

async function handleDriverLogin(e) {
    e.preventDefault();

    const employeeId = document.getElementById('driver-empid-login').value.trim();
    const phone = document.getElementById('driver-phone-login').value.trim();
    const btn = document.getElementById('driver-login-btn');

    if (!employeeId || !phone) {
        showError('driver-error', 'Personel numarası ve telefon gerekli');
        return;
    }

    setButtonLoading(btn, true);
    hideError('driver-error');

    try {
        const response = await fetch(`${API_BASE}/api/auth/driver/login`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ employee_id: employeeId, phone }),
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.detail || 'Giriş başarısız');
        }

        // Session kaydet
        setSession({
            role: 'driver',
            user: data.user,
            loginTime: new Date().toISOString(),
        });

        // Başarı animasyonu
        btn.innerHTML = '✅ Giriş Başarılı!';
        btn.style.background = 'var(--success)';

        setTimeout(() => {
            window.location.href = '/driver-panel';
        }, 800);

    } catch (error) {
        showError('driver-error', error.message);
        setButtonLoading(btn, false);
    }
}


// ═══════════════════════════════════
//  YARDIMCI FONKSİYONLAR
// ═══════════════════════════════════

function showError(elementId, message) {
    const el = document.getElementById(elementId);
    el.textContent = '❌ ' + message;
    el.style.display = 'block';
}

function hideError(elementId) {
    const el = document.getElementById(elementId);
    el.style.display = 'none';
}

function setButtonLoading(btn, loading) {
    if (loading) {
        btn.disabled = true;
        btn.classList.add('loading');
        btn.innerHTML = '<span class="spinner"></span> Giriş yapılıyor...';
    } else {
        btn.disabled = false;
        btn.classList.remove('loading');
        btn.innerHTML = `
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M15 3h4a2 2 0 012 2v14a2 2 0 01-2 2h-4"/><polyline points="10,17 15,12 10,7"/><line x1="15" y1="12" x2="3" y2="12"/></svg>
            Giriş Yap
        `;
        btn.style.background = '';
    }
}

function togglePassword(inputId, btn) {
    const input = document.getElementById(inputId);
    if (input.type === 'password') {
        input.type = 'text';
        btn.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17.94 17.94A10.07 10.07 0 0112 20c-7 0-11-8-11-8a18.45 18.45 0 015.06-5.94M9.9 4.24A9.12 9.12 0 0112 4c7 0 11 8 11 8a18.5 18.5 0 01-2.16 3.19m-6.72-1.07a3 3 0 11-4.24-4.24"/><line x1="1" y1="1" x2="23" y2="23"/></svg>';
    } else {
        input.type = 'password';
        btn.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>';
    }
}

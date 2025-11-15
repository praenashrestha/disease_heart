document.addEventListener('DOMContentLoaded', async () => {
    const token = localStorage.getItem('access_token');
    const origin = window.location.origin;

    const authLinkEl = document.getElementById('auth-link');
    const predictLinkEl = document.getElementById('predict-link');
    const adminDashboardLinkEl = document.getElementById('admin-dashboard-link');

    if (!token) {
        // If no token, ensure all dynamic links are hidden and auth link is default
        if (authLinkEl) {
            authLinkEl.innerHTML = 'LOGIN / REGISTER';
            authLinkEl.href = '/login.html';
        }
        if (predictLinkEl) predictLinkEl.style.display = 'none';
        if (adminDashboardLinkEl) adminDashboardLinkEl.style.display = 'none';
        return; // Stop execution if no token
    }

    try {
        const res = await fetch('/profile', {
            headers: { 'Authorization': `Bearer ${token}` }
        });

        if (!res.ok) {
            throw new Error('Token invalid or expired');
        }
        
        const user = await res.json();
        
        // Update auth link
        if (authLinkEl) {
            authLinkEl.innerHTML = '👤 My Profile';
            authLinkEl.href = '/profile.html';
        }

        // Always show predict link if logged in
        if (predictLinkEl) {
            predictLinkEl.style.display = 'inline';
        }

        // Show dashboard link ONLY if user is an admin
        if (adminDashboardLinkEl) {
            if (user.role === 'admin') {
                adminDashboardLinkEl.style.display = 'inline';
            } else {
                adminDashboardLinkEl.style.display = 'none';
            }
        }

        // Additional guard for admin-only pages
        // If the current page is an admin page AND the user is NOT admin, redirect
        const path = window.location.pathname;
        if (path.startsWith('/admin_') && user.role !== 'admin') {
             alert('You do not have permission to view this page.');
             window.location.href = origin + '/'; // Redirect non-admin from admin pages
        }


    } catch (e) {
        console.error("Authentication check failed:", e);
        localStorage.removeItem('access_token');
        // Redirect to login if token is invalid, but only if not already on login/register page
        if (!['/login.html', '/register.html'].includes(window.location.pathname)) {
            window.location.href = origin + '/login.html';
        }
    }
});
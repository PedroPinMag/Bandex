/**
 * Gerenciador Universal de Tema Claro / Escuro do Bandex
 * Aplicado sincronamente no <head> para evitar flash de tema incorreto (FOUC).
 */
(function () {
    function getTheme() {
        try {
            return localStorage.getItem('bandex_admin_theme') || 'dark';
        } catch (e) {
            return 'dark';
        }
    }

    function syncToggleButtons(tema) {
        const isDark = tema === 'dark';
        document.querySelectorAll('[data-theme-toggle]').forEach(function (btn) {
            btn.setAttribute('aria-pressed', isDark ? 'true' : 'false');
            const label = btn.querySelector('[data-theme-label]');
            if (label) {
                label.textContent = isDark ? 'Claro' : 'Escuro';
            }
            const icon = btn.querySelector('[data-theme-icon]');
            if (icon) {
                icon.textContent = isDark ? '☀️' : '🌙';
            }
        });
    }

    function applyTheme() {
        const tema = getTheme();
        document.documentElement.classList.toggle('dark', tema === 'dark');
        syncToggleButtons(tema);
        return tema;
    }

    function toggleTheme() {
        const proximoTema = document.documentElement.classList.contains('dark') ? 'light' : 'dark';
        document.documentElement.classList.toggle('dark', proximoTema === 'dark');
        try {
            localStorage.setItem('bandex_admin_theme', proximoTema);
        } catch (e) {}
        syncToggleButtons(proximoTema);
        window.dispatchEvent(new CustomEvent('bandex_theme_changed', {
            detail: { tema: proximoTema }
        }));
        return proximoTema;
    }

    window.BandexTheme = {
        get: getTheme,
        apply: applyTheme,
        toggle: toggleTheme,
    };
    window.alternarTemaAdmin = toggleTheme;

    applyTheme();

    document.addEventListener('DOMContentLoaded', function () {
        syncToggleButtons(getTheme());
        document.querySelectorAll('[data-theme-toggle]').forEach(function (btn) {
            btn.addEventListener('click', toggleTheme);
        });
    });
})();

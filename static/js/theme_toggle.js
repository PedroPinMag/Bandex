/**
 * Gerenciador de Tema Claro / Escuro para a Administração do Bandex
 */
function aplicarTemaSalvo() {
    const tema = localStorage.getItem('bandex_admin_theme') || 'dark';
    if (tema === 'dark') {
        document.documentElement.classList.add('dark');
    } else {
        document.documentElement.classList.remove('dark');
    }
}

function alternarTemaAdmin() {
    if (document.documentElement.classList.contains('dark')) {
        document.documentElement.classList.remove('dark');
        localStorage.setItem('bandex_admin_theme', 'light');
    } else {
        document.documentElement.classList.add('dark');
        localStorage.setItem('bandex_admin_theme', 'dark');
    }
    window.dispatchEvent(new CustomEvent('bandex_theme_changed', {
        detail: { tema: document.documentElement.classList.contains('dark') ? 'dark' : 'light' }
    }));
}

document.addEventListener('DOMContentLoaded', aplicarTemaSalvo);

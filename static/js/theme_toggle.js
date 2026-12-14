/**
 * Gerenciador de Tema Claro / Escuro para a Administração do Bandex
 * Aplicado sincronamente no <head> para evitar flash de tema incorreto (FOUC).
 */
function aplicarTemaSalvo() {
    let tema = 'dark';
    try {
        tema = localStorage.getItem('bandex_admin_theme') || 'dark';
    } catch (e) {}

    if (tema === 'dark') {
        document.documentElement.classList.add('dark');
    } else {
        document.documentElement.classList.remove('dark');
    }
}

function alternarTemaAdmin() {
    const proximoTema = document.documentElement.classList.contains('dark') ? 'light' : 'dark';
    document.documentElement.classList.toggle('dark', proximoTema === 'dark');
    try {
        localStorage.setItem('bandex_admin_theme', proximoTema);
    } catch (e) {}
    window.dispatchEvent(new CustomEvent('bandex_theme_changed', {
        detail: { tema: proximoTema }
    }));
}

aplicarTemaSalvo();

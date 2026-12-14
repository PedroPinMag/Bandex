/**
 * Utilitários globais do Bandex (CSRF, escape HTML seguro contra XSS e helpers HTTP).
 */
(function (global) {
    "use strict";

    function getCookie(name) {
        if (!document.cookie) return "";
        const cookies = document.cookie.split(";");
        for (let i = 0; i < cookies.length; i++) {
            const cookie = cookies[i].trim();
            if (cookie.startsWith(name + "=")) {
                return decodeURIComponent(cookie.substring(name.length + 1));
            }
        }
        return "";
    }

    function getCsrfToken() {
        const fromCookie = getCookie("csrftoken");
        if (fromCookie) return fromCookie;
        const input = document.querySelector("input[name='csrfmiddlewaretoken']");
        return input ? input.value : "";
    }

    const HTML_ESCAPE_MAP = {
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;",
        "`": "&#96;",
    };

    function escapeHtml(value) {
        if (value === null || value === undefined) return "";
        return String(value).replace(/[&<>"'`]/g, (ch) => HTML_ESCAPE_MAP[ch]);
    }

    function safeUrl(url) {
        if (!url) return "";
        const trimmed = String(url).trim();
        if (
            trimmed.startsWith("/") ||
            trimmed.startsWith("https://") ||
            trimmed.startsWith("http://") ||
            trimmed.startsWith("data:image/")
        ) {
            return escapeHtml(trimmed);
        }
        return "";
    }

    function jsonHeaders(extra) {
        return Object.assign(
            {
                "Content-Type": "application/json",
                "X-CSRFToken": getCsrfToken(),
            },
            extra || {}
        );
    }

    global.BandexUtils = {
        getCookie,
        getCsrfToken,
        escapeHtml,
        safeUrl,
        jsonHeaders,
    };
})(window);

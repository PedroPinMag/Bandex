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

    const RASTER_DATA_URL_RE = /^data:image\/(png|jpeg|webp);base64,[A-Za-z0-9+/=]+$/;

    function sanitizeUrl(url) {
        if (!url) return "";
        const trimmed = String(url).trim();
        if (!trimmed) return "";

        if (RASTER_DATA_URL_RE.test(trimmed)) {
            return trimmed;
        }

        if (trimmed.startsWith("/")) {
            if (trimmed.startsWith("//") || trimmed.startsWith("/\\")) {
                return "";
            }
            return trimmed;
        }

        if (trimmed.startsWith("https://")) {
            try {
                const parsed = new URL(trimmed, global.location.origin);
                if (parsed.origin === global.location.origin) {
                    return parsed.href;
                }
            } catch (e) {
                return "";
            }
        }
        return "";
    }

    function safeUrl(url) {
        const sanitized = sanitizeUrl(url);
        return sanitized ? escapeHtml(sanitized) : "";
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

    function postJson(url, payload) {
        const safeEndpoint = sanitizeUrl(url);
        if (!safeEndpoint || !safeEndpoint.startsWith("/")) {
            return Promise.reject(new Error("Endpoint inválido."));
        }
        return fetch(safeEndpoint, {
            method: "POST",
            headers: jsonHeaders(),
            body: JSON.stringify(payload || {}),
        });
    }

    global.BandexUtils = {
        getCookie,
        getCsrfToken,
        escapeHtml,
        sanitizeUrl,
        safeUrl,
        jsonHeaders,
        postJson,
    };
})(window);

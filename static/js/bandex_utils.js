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

    async function requestJson(url, options) {
        const opts = options || {};
        const method = (opts.method || "GET").toUpperCase();
        const safeEndpoint = sanitizeUrl(url);
        if (!safeEndpoint || !safeEndpoint.startsWith("/")) {
            throw new Error("Endpoint inválido.");
        }
        const fetchOpts = {
            method: method,
            headers: method === "GET" ? { "Accept": "application/json" } : jsonHeaders(),
            signal: opts.signal || undefined,
        };
        if (opts.payload !== undefined && opts.payload !== null && method !== "GET") {
            fetchOpts.body = JSON.stringify(opts.payload);
        }
        const resp = await fetch(safeEndpoint, fetchOpts);
        let data = null;
        try {
            data = await resp.json();
        } catch (e) {
            data = null;
        }
        if (!resp.ok) {
            const msg = (data && (data.error || data.mensagem || data.detail)) || ("Erro HTTP " + resp.status);
            const err = new Error(msg);
            err.status = resp.status;
            err.data = data;
            throw err;
        }
        return data;
    }

    function formatLocalISO(dateObj) {
        const d = dateObj instanceof Date ? dateObj : new Date();
        const y = d.getFullYear();
        const m = String(d.getMonth() + 1).padStart(2, "0");
        const day = String(d.getDate()).padStart(2, "0");
        return `${y}-${m}-${day}`;
    }

    function addDays(dateObj, days) {
        const d = dateObj instanceof Date ? new Date(dateObj.getTime()) : new Date();
        d.setDate(d.getDate() + Number(days || 0));
        return d;
    }

    global.BandexUtils = {
        getCookie,
        getCsrfToken,
        escapeHtml,
        sanitizeUrl,
        safeUrl,
        jsonHeaders,
        postJson,
        requestJson,
        formatLocalISO,
        addDays,
    };
})(window);

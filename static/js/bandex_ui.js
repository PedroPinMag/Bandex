/**
 * Design System de Feedback Global do Bandex (Toasts + Modal de Confirmação Acessível).
 * Expõe window.BandexUI e Alpine.store('ui').
 */
(function (global) {
    "use strict";

    let nextToastId = 1;
    let confirmResolver = null;
    let lastFocusedElement = null;

    function createStoreState() {
        return {
            toasts: [],
            modal: {
                open: false,
                title: "Confirmar ação",
                message: "",
                confirmLabel: "Confirmar",
                cancelLabel: "Cancelar",
                variant: "primary",
            },
            toast(message, type = "info", duration = 4500) {
                const id = nextToastId++;
                const item = {
                    id,
                    message: String(message || ""),
                    type: ["success", "error", "warning", "info"].includes(type) ? type : "info",
                    paused: false,
                };
                this.toasts.push(item);
                if (duration > 0) {
                    setTimeout(() => {
                        const current = this.toasts.find((t) => t.id === id);
                        if (current && !current.paused) {
                            this.dismissToast(id);
                        } else if (current) {
                            const retry = setInterval(() => {
                                const c = this.toasts.find((t) => t.id === id);
                                if (!c) {
                                    clearInterval(retry);
                                } else if (!c.paused) {
                                    clearInterval(retry);
                                    this.dismissToast(id);
                                }
                            }, 500);
                        }
                    }, duration);
                }
                return id;
            },
            dismissToast(id) {
                this.toasts = this.toasts.filter((t) => t.id !== id);
            },
            confirm(options) {
                const opts = typeof options === "string" ? { message: options } : (options || {});
                if (confirmResolver) {
                    confirmResolver(false);
                    confirmResolver = null;
                }
                lastFocusedElement = document.activeElement;
                this.modal.title = opts.title || "Confirmar ação";
                this.modal.message = opts.message || "Deseja continuar com esta operação?";
                this.modal.confirmLabel = opts.confirmLabel || "Confirmar";
                this.modal.cancelLabel = opts.cancelLabel || "Cancelar";
                this.modal.variant = ["primary", "warning", "danger"].includes(opts.variant) ? opts.variant : "primary";
                this.modal.open = true;

                setTimeout(() => {
                    const cancelBtn = document.getElementById("bandex-confirm-cancel-btn");
                    if (cancelBtn) cancelBtn.focus();
                }, 20);

                return new Promise((resolve) => {
                    confirmResolver = resolve;
                });
            },
            resolveConfirm(result) {
                this.modal.open = false;
                const resolver = confirmResolver;
                confirmResolver = null;
                if (lastFocusedElement && typeof lastFocusedElement.focus === "function") {
                    lastFocusedElement.focus();
                    lastFocusedElement = null;
                }
                if (resolver) {
                    resolver(Boolean(result));
                }
            },
        };
    }

    let fallbackState = createStoreState();

    document.addEventListener("alpine:init", function () {
        if (global.Alpine) {
            const state = createStoreState();
            global.Alpine.store("ui", state);
            fallbackState = state;
        }
    });

    function getStore() {
        if (global.Alpine && global.Alpine.store("ui")) {
            return global.Alpine.store("ui");
        }
        return fallbackState;
    }

    global.BandexUI = {
        toast(message, type, duration) {
            return getStore().toast(message, type, duration);
        },
        confirm(options) {
            return getStore().confirm(options);
        },
    };
})(window);

/**
 * Gate Operator Logic (Tela 1 - Operador da Catraca) - Design Minimalista e Funcional
 */
document.addEventListener("DOMContentLoaded", () => {
    const pontoCodigo = window.BANDEX_PONTO_CODIGO;
    const channel = new BroadcastChannel(`bandex_gate_${pontoCodigo}`);

    const qrInput = document.getElementById("qr-input");
    const resultContainer = document.getElementById("operator-result");
    const historyList = document.getElementById("history-list");
    const monitorStatus = document.getElementById("monitor-status");

    // Ping / Pong para verificar se o monitor do aluno está conectado
    let ultimoPongEm = 0;
    const pingInterval = setInterval(() => {
        channel.postMessage({ tipo: "PING" });
        if (monitorStatus && (ultimoPongEm === 0 || Date.now() - ultimoPongEm > 6000)) {
            monitorStatus.textContent = "Desconectado";
            monitorStatus.className = "text-zinc-400 font-semibold";
        }
    }, 2000);

    channel.onmessage = (event) => {
        if (event.data && event.data.tipo === "PONG") {
            ultimoPongEm = Date.now();
            if (monitorStatus) {
                monitorStatus.textContent = "Conectado";
                monitorStatus.className = "text-emerald-700 font-bold";
            }
        }
    };

    window.addEventListener("beforeunload", () => {
        clearInterval(pingInterval);
        channel.close();
    });

    // Mantém o input de leitura focado permanentemente
    function focarInput() {
        if (qrInput && document.activeElement !== qrInput) {
            qrInput.focus();
        }
    }
    focarInput();
    document.addEventListener("click", (e) => {
        // Não rouba foco se o clique foi em elementos interativos ou controles da tela
        if (e.target && e.target.closest("button, a, input, select, textarea, header, [role='button']")) return;
        focarInput();
    });

    document.addEventListener("keydown", (e) => {
        if (document.activeElement !== qrInput && /^[0-9]$/.test(e.key)) {
            qrInput.focus();
        }
    });

    function resetarPainelOperador() {
        if (!resultContainer) return;
        resultContainer.innerHTML = `
            <div class="p-12 sm:p-16 text-center bg-zinc-50 dark:bg-slate-900 border-2 border-dashed border-zinc-200 dark:border-slate-700 rounded-3xl text-zinc-400 dark:text-slate-400">
                <div class="w-16 h-16 rounded-full bg-zinc-100 dark:bg-slate-800 mx-auto flex items-center justify-center text-2xl mb-3">
                    📷
                </div>
                <p class="font-bold text-base text-zinc-600 dark:text-slate-300">Aguardando leitura do cartão...</p>
            </div>
        `;
        focarInput();
    }

    // Função central de validação de acesso
    async function enviarValidacao(matricula, autorizadoOperador = false) {
        if (!matricula) return;

        qrInput.value = "";
        qrInput.disabled = true;

        try {
            const response = await fetch("/api/v1/portaria/validar/", {
                method: "POST",
                headers: window.BandexUtils ? window.BandexUtils.jsonHeaders() : { "Content-Type": "application/json" },
                body: JSON.stringify({
                    matricula: matricula,
                    ponto_codigo: pontoCodigo,
                    autorizado_operador: autorizadoOperador,
                }),
            });

            const data = await response.json();

            // Transmite apenas o subconjunto mínimo sanitizado para a 2ª tela (LGPD)
            channel.postMessage({
                tipo: "LEITURA_RESULTADO",
                payload: {
                    evento_id: data.evento_id,
                    acesso_liberado: Boolean(data.acesso_liberado),
                    requer_confirmacao_operador: Boolean(data.requer_confirmacao_operador),
                    foi_refeicao_troca: Boolean(data.foi_refeicao_troca),
                    mensagem: data.mensagem_visor || data.mensagem || "",
                    estudante: data.estudante ? {
                        nome_completo: data.estudante.nome_completo || null,
                        foto_url: data.estudante.foto_url || null,
                    } : null,
                    financeiro: data.financeiro ? {
                        isento: Boolean(data.financeiro.isento),
                        saldo_atual: data.financeiro.saldo_atual ?? null,
                    } : null,
                },
            });

            renderizarResultadoOperador(data);
            adicionarAoHistorico(data);

        } catch (err) {
            console.error("Erro na validação:", err);
            const erroData = {
                acesso_liberado: false,
                requer_confirmacao_operador: false,
                mensagem: "Erro de comunicação com o servidor da portaria.",
                codigo_decisao: "ERRO_COMUNICACAO",
                estudante: null,
                horario_formatado: new Date().toLocaleTimeString(),
            };
            renderizarResultadoOperador(erroData);
        } finally {
            qrInput.disabled = false;
            qrInput.focus();
        }
    }

    // Submissão da leitura via teclado/scanner
    const form = document.getElementById("qr-form");
    if (form) {
        form.addEventListener("submit", async (e) => {
            e.preventDefault();
            const matricula = qrInput.value.trim();
            if (matricula) {
                await enviarValidacao(matricula, false);
            }
        });
    }

    const _fallbackEsc = (v) => (window.BandexUtils ? window.BandexUtils.escapeHtml(v) : String(v || ""));
    const _fallbackSafeUrl = (v) => (window.BandexUtils ? window.BandexUtils.safeUrl(v) : "");

    function renderizarResultadoOperador(data) {
        if (!resultContainer) return;

        const liberado = data.acesso_liberado;
        const pendente = data.requer_confirmacao_operador;

        const esc = window.BandexUtils ? window.BandexUtils.escapeHtml : _fallbackEsc;
        const safeUrl = window.BandexUtils ? window.BandexUtils.safeUrl : _fallbackSafeUrl;

        let fotoHtml = `<div class="w-24 h-24 rounded-2xl bg-zinc-100 dark:bg-slate-800 flex items-center justify-center text-zinc-400 dark:text-slate-500 text-2xl font-bold border border-zinc-200 dark:border-slate-700 shrink-0">?</div>`;
        if (data.estudante && data.estudante.foto_url) {
            const urlSegura = safeUrl(data.estudante.foto_url);
            if (urlSegura) {
                fotoHtml = `<img src="${urlSegura}" alt="Foto do estudante" class="w-24 h-24 object-cover rounded-2xl border-2 border-zinc-200 dark:border-slate-700 shadow-sm shrink-0">`;
            }
        }

        const nome = esc(data.estudante && data.estudante.nome_completo ? data.estudante.nome_completo : (liberado ? "Estudante" : "Não Identificado"));
        const matricula = esc(data.estudante ? data.estudante.matricula : (data.matricula_lida || "---"));
        const horario = esc(data.horario_formatado || "");
        const mensagem = esc(data.mensagem || "");

        // 1. CASO: REPETIÇÃO PENDENTE (Design ultra-minimalista: foto, nome e BOTÃO GRANDE LIBERAR)
        if (pendente && data.estudante) {
            resultContainer.innerHTML = `
                <div class="p-8 rounded-3xl border-2 border-amber-400 dark:border-amber-700 bg-amber-50/40 dark:bg-amber-950/30 shadow-sm">
                    <div class="flex items-center justify-between mb-4">
                        <span class="px-3 py-1 rounded-full text-xs font-black uppercase tracking-wider bg-amber-200 dark:bg-amber-900 text-amber-900 dark:text-amber-200">
                            Repetição de Refeição
                        </span>
                        <span class="text-xs font-mono font-bold text-zinc-400 dark:text-slate-400">${horario}</span>
                    </div>

                    <div class="flex items-center gap-5">
                        ${fotoHtml}
                        <div class="min-w-0 flex-1">
                            <h3 class="text-2xl font-black text-zinc-950 dark:text-white truncate">${nome}</h3>
                            <p class="font-mono text-sm text-zinc-600 dark:text-slate-400 mt-0.5">Matrícula: <strong class="text-zinc-900 dark:text-white">${matricula}</strong></p>
                            <p class="text-xs text-amber-900 dark:text-amber-300 font-semibold mt-1">Já almoçou/jantou hoje. Deseja liberar a repetição?</p>
                        </div>
                    </div>

                    <div class="mt-6 space-y-3">
                        <button
                            id="btn-confirmar-liberacao"
                            type="button"
                            class="w-full h-20 bg-emerald-600 hover:bg-emerald-500 active:bg-emerald-700 text-white font-black text-2xl tracking-wider uppercase rounded-2xl shadow-md hover:shadow-lg transition-all flex items-center justify-center gap-2"
                        >
                            LIBERAR
                        </button>
                        <div class="text-center">
                            <button
                                id="btn-cancelar-liberacao"
                                type="button"
                                class="text-xs font-bold text-zinc-400 hover:text-zinc-700 uppercase tracking-wider py-1"
                            >
                                Descartar Leitura
                            </button>
                        </div>
                    </div>
                </div>
            `;

            const btnConfirmar = document.getElementById("btn-confirmar-liberacao");
            const btnCancelar = document.getElementById("btn-cancelar-liberacao");

            if (btnConfirmar) {
                btnConfirmar.addEventListener("click", () => {
                    enviarValidacao(data.estudante.matricula, true);
                });
            }

            if (btnCancelar) {
                btnCancelar.addEventListener("click", () => {
                    resetarPainelOperador();
                    channel.postMessage({ tipo: "RESET_MONITOR" });
                });
            }
            return;
        }

        // 2. CASO: ACESSO LIBERADO
        if (liberado) {
            resultContainer.innerHTML = `
                <div class="p-8 rounded-3xl border-2 border-emerald-500 dark:border-emerald-700 bg-emerald-50/40 dark:bg-emerald-950/30 shadow-sm">
                    <div class="flex items-center justify-between mb-4">
                        <span class="px-3 py-1 rounded-full text-xs font-black uppercase tracking-wider bg-emerald-600 text-white">
                            Acesso Liberado
                        </span>
                        <span class="text-xs font-mono font-bold text-zinc-400 dark:text-slate-400">${horario}</span>
                    </div>

                    <div class="flex items-center gap-5">
                        ${fotoHtml}
                        <div class="min-w-0 flex-1">
                            <h3 class="text-2xl font-black text-zinc-950 dark:text-white truncate">${nome}</h3>
                            <p class="font-mono text-sm text-zinc-600 dark:text-slate-400 mt-0.5">Matrícula: <strong class="text-zinc-900 dark:text-white">${matricula}</strong></p>
                            <p class="text-sm font-bold text-emerald-800 dark:text-emerald-300 mt-1">${mensagem}</p>
                        </div>
                    </div>
                </div>
            `;
            return;
        }

        // 3. CASO: ACESSO BLOQUEADO
        resultContainer.innerHTML = `
            <div class="p-8 rounded-3xl border-2 border-red-500 dark:border-red-700 bg-red-50/40 dark:bg-red-950/30 shadow-sm">
                <div class="flex items-center justify-between mb-4">
                    <span class="px-3 py-1 rounded-full text-xs font-black uppercase tracking-wider bg-red-600 text-white">
                        Acesso Bloqueado
                    </span>
                    <span class="text-xs font-mono font-bold text-zinc-400 dark:text-slate-400">${horario}</span>
                </div>

                <div class="flex items-center gap-5">
                    ${fotoHtml}
                    <div class="min-w-0 flex-1">
                        <h3 class="text-2xl font-black text-zinc-950 dark:text-white truncate">${nome}</h3>
                        <p class="font-mono text-sm text-zinc-600 dark:text-slate-400 mt-0.5">Matrícula: <strong class="text-zinc-900 dark:text-white">${matricula}</strong></p>
                        <p class="text-sm font-bold text-red-800 dark:text-red-300 mt-1">${mensagem}</p>
                    </div>
                </div>
            </div>
        `;
    }

    function adicionarAoHistorico(data) {
        if (!historyList) return;
        const esc = window.BandexUtils ? window.BandexUtils.escapeHtml : _fallbackEsc;
        const liberado = data.acesso_liberado;
        const pendente = data.requer_confirmacao_operador;

        let icon = "✗";
        let colorClass = "text-red-700 dark:text-red-300 bg-red-50 dark:bg-red-950/40 border-red-200 dark:border-red-900";

        if (pendente) {
            icon = "⚠️";
            colorClass = "text-amber-800 dark:text-amber-300 bg-amber-50 dark:bg-amber-950/40 border-amber-200 dark:border-amber-900";
        } else if (liberado) {
            icon = "✓";
            colorClass = "text-emerald-700 dark:text-emerald-300 bg-emerald-50 dark:bg-emerald-950/40 border-emerald-200 dark:border-emerald-900";
        }

        const mat = esc((data.estudante && data.estudante.matricula) || data.matricula_lida || "???");
        const horario = esc(data.horario_formatado || data.hora || "");
        const logId = data.log_id || data.id;
        const estornado = Boolean(data.estornado);

        const item = document.createElement("li");
        item.className = `p-3 border ${colorClass} rounded-2xl text-xs flex justify-between items-center font-semibold gap-2`;
        item.innerHTML = `
            <div class="flex items-center gap-2.5 min-w-0">
                <span class="font-black text-sm">${icon}</span>
                <span class="font-mono font-black text-sm text-zinc-900 dark:text-white">${mat}</span>
                ${pendente ? `<span class="text-[10px] uppercase font-bold text-amber-800 dark:text-amber-200 bg-amber-100 dark:bg-amber-900/60 px-1.5 py-0.5 rounded">Pendente</span>` : ""}
                ${estornado ? `<span class="text-[10px] uppercase font-bold text-zinc-600 dark:text-slate-300 bg-zinc-200 dark:bg-slate-700 px-1.5 py-0.5 rounded">Estornado</span>` : ""}
            </div>
            <div class="flex items-center gap-2 shrink-0">
                ${(liberado && !pendente && !estornado && logId) ? `<button type="button" data-estornar-id="${Number(logId)}" class="px-2 py-1 rounded-lg bg-white/80 dark:bg-slate-800 hover:bg-rose-100 dark:hover:bg-rose-900/60 text-rose-700 dark:text-rose-300 text-[10px] font-bold border border-rose-200 dark:border-rose-800 transition-colors">Desfazer</button>` : ""}
                <span class="text-zinc-500 dark:text-slate-400 font-mono text-xs">${horario}</span>
            </div>
        `;
        historyList.prepend(item);

        while (historyList.children.length > 15) {
            historyList.removeChild(historyList.lastChild);
        }
    }

    // Hidrata histórico inicial do servidor
    const histEl = document.getElementById("bandex-gate-history");
    if (histEl) {
        try {
            const histData = JSON.parse(histEl.textContent || "[]");
            histData.slice().reverse().forEach((h) => {
                adicionarAoHistorico({
                    id: h.id,
                    matricula_lida: h.matricula,
                    acesso_liberado: h.liberado,
                    estornado: h.estornado,
                    horario_formatado: h.hora,
                });
            });
        } catch (e) {}
    }

    // Delegação para botão Desfazer (Estorno)
    if (historyList) {
        historyList.addEventListener("click", async (ev) => {
            const btn = ev.target.closest("[data-estornar-id]");
            if (!btn) return;
            const logId = btn.getAttribute("data-estornar-id");
            const ok = window.BandexUI
                ? await window.BandexUI.confirm({
                    title: "Desfazer Entrada?",
                    message: "Isso estornará a cota e devolverá eventual débito ao estudante (registro imutável).",
                    confirmLabel: "Estornar Entrada",
                    variant: "danger",
                })
                : false;
            if (!ok) return;

            try {
                await window.BandexUtils.requestJson(`/api/v1/portaria/estornar/${encodeURIComponent(logId)}/`, {
                    method: "POST",
                    payload: { motivo: "Estorno operacional na portaria" },
                });
                btn.replaceWith(Object.assign(document.createElement("span"), {
                    className: "text-[10px] uppercase font-bold text-zinc-600 dark:text-slate-300 bg-zinc-200 dark:bg-slate-700 px-1.5 py-0.5 rounded",
                    textContent: "Estornado",
                }));
                if (window.BandexUI) window.BandexUI.toast("Entrada estornada com sucesso.", "success");
                sincronizarEstadoTurno();
            } catch (err) {
                if (window.BandexUI) window.BandexUI.toast(err.message || "Erro ao estornar entrada.", "error");
            }
        });
    }

    // Toggle de Som
    const btnSound = document.getElementById("btn-toggle-sound");
    let somAtivo = true;
    try { somAtivo = localStorage.getItem("bandex_gate_sound") !== "0"; } catch (e) {}
    function atualizarBotaoSom() {
        if (btnSound) btnSound.textContent = somAtivo ? "🔊 Som: Ligado" : "🔇 Som: Mudo";
    }
    atualizarBotaoSom();
    if (btnSound) {
        btnSound.addEventListener("click", () => {
            somAtivo = !somAtivo;
            try { localStorage.setItem("bandex_gate_sound", somAtivo ? "1" : "0"); } catch (e) {}
            atualizarBotaoSom();
        });
    }

    // Sincronização ao vivo de turno e contadores (5s)
    async function sincronizarEstadoTurno() {
        if (document.hidden || !pontoCodigo) return;
        try {
            const resp = await fetch(`/api/v1/portaria/estado/${encodeURIComponent(pontoCodigo)}/`);
            if (!resp.ok) return;
            const estado = await resp.json();
            const dot = document.getElementById("turno-dot");
            const txt = document.getElementById("turno-status-text");
            const labels = {
                CAFE: "Café da Manhã (R$ 0,70)",
                ALMOCO: "Almoço (R$ 1,45)",
                JANTAR: "Jantar (R$ 1,45)",
            };
            if (dot) {
                dot.className = `w-4 h-4 rounded-full shrink-0 ${estado.turno_ativo ? "bg-emerald-500 animate-pulse" : "bg-red-500"}`;
            }
            if (txt) {
                const label = estado.turno_ativo ? labels[estado.turno_ativo] : (estado.bloqueio_emergencia ? "Pausado / Emergência" : "Fechado / Bloqueado");
                txt.innerHTML = `Turno: <strong class="${estado.turno_ativo ? "text-emerald-700 dark:text-emerald-400" : "text-red-700 dark:text-red-400"}">${label}</strong>`;
            }
            if (estado.contadores_hoje) {
                const elLib = document.getElementById("cnt-liberadas");
                const elBloq = document.getElementById("cnt-bloqueadas");
                const elTrocas = document.getElementById("cnt-trocas");
                if (elLib) elLib.textContent = estado.contadores_hoje.liberadas;
                if (elBloq) elBloq.textContent = estado.contadores_hoje.bloqueadas;
                if (elTrocas) elTrocas.textContent = estado.contadores_hoje.trocas;
            }
            if (channel) {
                channel.postMessage({ type: "STATUS_TURNO", turno_ativo: estado.turno_ativo, bloqueio_emergencia: estado.bloqueio_emergencia });
            }
        } catch (e) {}
    }
    setInterval(sincronizarEstadoTurno, 5000);

    // Atalhos de teclado
    document.addEventListener("keydown", (ev) => {
        if (ev.key === "F2") {
            const btnConfirmar = document.getElementById("btn-confirm-repetition");
            if (btnConfirmar) { ev.preventDefault(); btnConfirmar.click(); }
        } else if (ev.key === "Escape") {
            const btnCancelar = document.getElementById("btn-cancel-repetition");
            if (btnCancelar) { ev.preventDefault(); btnCancelar.click(); }
        } else if (ev.key === "F4") {
            ev.preventDefault();
            const btnOpen = document.getElementById("btn-open-monitor");
            if (btnOpen) btnOpen.click();
        } else if (ev.key === "/" && document.activeElement !== qrInput) {
            ev.preventDefault();
            if (qrInput) qrInput.focus();
        }
    });

    // Câmera QR opcional (BarcodeDetector)
    const btnCam = document.getElementById("btn-camera-qr");
    const camBox = document.getElementById("qr-camera-box");
    const camVideo = document.getElementById("qr-camera-video");
    const btnCloseCam = document.getElementById("btn-close-qr-camera");
    let camStream = null;
    let camTimer = null;

    function fecharCamQR() {
        if (camTimer) { clearInterval(camTimer); camTimer = null; }
        if (camStream) { camStream.getTracks().forEach((t) => t.stop()); camStream = null; }
        if (camBox) camBox.classList.add("hidden");
    }

    if (btnCloseCam) btnCloseCam.addEventListener("click", fecharCamQR);
    if (btnCam) {
        btnCam.addEventListener("click", async () => {
            if (!("BarcodeDetector" in window)) {
                if (window.BandexUI) window.BandexUI.toast("Seu navegador não suporta leitura nativa de QR por câmera. Use o leitor USB.", "warning");
                return;
            }
            if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
                if (window.BandexUI) window.BandexUI.toast("Câmera indisponível neste contexto.", "error");
                return;
            }
            try {
                camStream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
                camVideo.srcObject = camStream;
                camBox.classList.remove("hidden");
                const detector = new BarcodeDetector({ formats: ["qr_code"] });
                camTimer = setInterval(async () => {
                    if (!camStream || camVideo.readyState < 2) return;
                    try {
                        const codes = await detector.detect(camVideo);
                        if (codes && codes.length > 0 && codes[0].rawValue) {
                            const val = codes[0].rawValue.trim();
                            if (/^\d{1,11}$/.test(val)) {
                                qrInput.value = val;
                                fecharCamQR();
                                qrForm.dispatchEvent(new Event("submit", { cancelable: true }));
                            }
                        }
                    } catch (e) {}
                }, 350);
            } catch (e) {
                if (window.BandexUI) window.BandexUI.toast("Não foi possível abrir a câmera.", "error");
            }
        });
    }

    const btnOpenMonitor = document.getElementById("btn-open-monitor");
    if (btnOpenMonitor) {
        btnOpenMonitor.addEventListener("click", () => {
            const codigoCodificado = encodeURIComponent(pontoCodigo || "");
            window.open(
                `/portaria/visor/${codigoCodificado}/`,
                `BandexMonitor_${codigoCodificado}`,
                "popup,width=1280,height=720,left=1920,top=0,noopener,noreferrer"
            );
        });
    }
});

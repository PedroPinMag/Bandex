/**
 * Gate Monitor Logic (Tela 2 - Monitor do Estudante na Catraca) - Alto Contraste & Minimalismo
 */
document.addEventListener("DOMContentLoaded", () => {
    const pontoCodigo = window.BANDEX_PONTO_CODIGO;
    const channel = new BroadcastChannel(`bandex_gate_${pontoCodigo}`);

    const idleScreen = document.getElementById("screen-idle");
    const activeScreen = document.getElementById("screen-active");
    let resetTimer = null;
    let ultimoEventoId = window.BANDEX_ULTIMO_EVENTO_ID || 0;

    let ultimoBroadcastEm = 0;
    let pollTimer = null;
    let pollEmAndamento = false;
    let pollController = null;
    let pollFalhasConsecutivas = 0;
    const POLL_BASE_MS = 1200;
    const POLL_MAX_MS = 10000;
    const BROADCAST_GRACE_MS = 5000;

    channel.onmessage = (event) => {
        if (!event.data) return;
        ultimoBroadcastEm = Date.now();

        if (event.data.tipo === "PING") {
            channel.postMessage({ tipo: "PONG" });
        } else if (event.data.tipo === "LEITURA_RESULTADO") {
            if (event.data.payload && event.data.payload.evento_id > ultimoEventoId) {
                ultimoEventoId = event.data.payload.evento_id;
            }
            renderizarResultadoEstudante(event.data.payload);
        } else if (event.data.tipo === "RESET_MONITOR") {
            if (resetTimer) clearTimeout(resetTimer);
            if (activeScreen && idleScreen) {
                activeScreen.classList.add("hidden");
                idleScreen.classList.remove("hidden");
            }
        }
    };

    function agendarProximoPoll() {
        if (pollTimer) clearTimeout(pollTimer);
        const atraso = Math.min(POLL_MAX_MS, POLL_BASE_MS * Math.pow(2, pollFalhasConsecutivas));
        pollTimer = setTimeout(executarPollFallback, atraso);
    }

    async function executarPollFallback() {
        // Pausa polling quando a aba está oculta ou quando BroadcastChannel está ativo
        const canalAtivo = (Date.now() - ultimoBroadcastEm) < BROADCAST_GRACE_MS;
        if (document.visibilityState === "hidden" || canalAtivo || pollEmAndamento) {
            agendarProximoPoll();
            return;
        }

        pollEmAndamento = true;
        pollController = new AbortController();
        try {
            const resp = await fetch(`/api/v1/portaria/estado/${encodeURIComponent(pontoCodigo)}/`, {
                signal: pollController.signal,
            });
            if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
            const data = await resp.json();
            pollFalhasConsecutivas = 0;
            if (data.ponto && data.ponto.ultimo_evento_id > ultimoEventoId) {
                ultimoEventoId = data.ponto.ultimo_evento_id;
                if (data.ponto.ultimo_evento_payload) {
                    renderizarResultadoEstudante(data.ponto.ultimo_evento_payload);
                }
            }
        } catch (e) {
            if (e.name !== "AbortError") {
                pollFalhasConsecutivas = Math.min(pollFalhasConsecutivas + 1, 4);
            }
        } finally {
            pollEmAndamento = false;
            pollController = null;
            agendarProximoPoll();
        }
    }

    document.addEventListener("visibilitychange", () => {
        if (document.visibilityState === "visible") {
            pollFalhasConsecutivas = 0;
            agendarProximoPoll();
        }
    });

    window.addEventListener("beforeunload", () => {
        if (pollTimer) clearTimeout(pollTimer);
        if (resetTimer) clearTimeout(resetTimer);
        if (pollController) pollController.abort();
        channel.close();
    });

    agendarProximoPoll();

    // Síntese de áudio (Web Audio API)
    const AudioContextClass = window.AudioContext || window.webkitAudioContext;
    let audioCtx = null;

    function getAudioCtx() {
        if (!audioCtx) {
            audioCtx = new AudioContextClass();
        }
        if (audioCtx.state === "suspended") {
            audioCtx.resume();
        }
        return audioCtx;
    }

    function emitirBeepSucesso() {
        try {
            const ctx = getAudioCtx();
            const osc = ctx.createOscillator();
            const gain = ctx.createGain();
            osc.type = "sine";
            osc.frequency.setValueAtTime(880, ctx.currentTime);
            gain.gain.setValueAtTime(0.3, ctx.currentTime);
            gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.25);
            osc.connect(gain);
            gain.connect(ctx.destination);
            osc.start();
            osc.stop(ctx.currentTime + 0.25);
        } catch (e) {}
    }

    function emitirBeepAviso() {
        try {
            const ctx = getAudioCtx();
            const osc = ctx.createOscillator();
            const gain = ctx.createGain();
            osc.type = "sine";
            osc.frequency.setValueAtTime(580, ctx.currentTime);
            gain.gain.setValueAtTime(0.3, ctx.currentTime);
            gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.35);
            osc.connect(gain);
            gain.connect(ctx.destination);
            osc.start();
            osc.stop(ctx.currentTime + 0.35);
        } catch (e) {}
    }

    function emitirBeepErro() {
        try {
            const ctx = getAudioCtx();
            const osc1 = ctx.createOscillator();
            const gain1 = ctx.createGain();
            osc1.type = "sawtooth";
            osc1.frequency.setValueAtTime(220, ctx.currentTime);
            gain1.gain.setValueAtTime(0.35, ctx.currentTime);
            gain1.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.18);
            osc1.connect(gain1);
            gain1.connect(ctx.destination);
            osc1.start();
            osc1.stop(ctx.currentTime + 0.18);

            setTimeout(() => {
                const osc2 = ctx.createOscillator();
                const gain2 = ctx.createGain();
                osc2.type = "sawtooth";
                osc2.frequency.setValueAtTime(180, ctx.currentTime);
                gain2.gain.setValueAtTime(0.35, ctx.currentTime);
                gain2.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.22);
                osc2.connect(gain2);
                gain2.connect(ctx.destination);
                osc2.start();
                osc2.stop(ctx.currentTime + 0.22);
            }, 120);
        } catch (e) {}
    }

    const _fallbackEsc = (v) => (window.BandexUtils ? window.BandexUtils.escapeHtml(v) : String(v || ""));
    const _fallbackSafeUrl = (v) => (window.BandexUtils ? window.BandexUtils.safeUrl(v) : "");

    function renderizarResultadoEstudante(data) {
        if (!idleScreen || !activeScreen || !data || typeof data !== "object") return;

        if (resetTimer) {
            clearTimeout(resetTimer);
        }

        const liberado = data.acesso_liberado;
        const pendente = data.requer_confirmacao_operador;

        let bgCor, titulo;
        if (pendente) {
            emitirBeepAviso();
            bgCor = "bg-amber-400 text-zinc-950";
            titulo = "AGUARDE O OPERADOR";
        } else if (liberado) {
            emitirBeepSucesso();
            bgCor = "bg-emerald-600 text-white";
            titulo = "ACESSO LIBERADO";
        } else {
            emitirBeepErro();
            bgCor = "bg-red-600 text-white";
            titulo = "ACESSO BLOQUEADO";
        }

        const esc = window.BandexUtils ? window.BandexUtils.escapeHtml : _fallbackEsc;
        const safeUrl = window.BandexUtils ? window.BandexUtils.safeUrl : _fallbackSafeUrl;

        let fotoHtml = `<div class="w-56 h-56 rounded-3xl bg-black/20 flex items-center justify-center text-white/50 text-7xl font-bold shadow-2xl border-4 border-white/30">?</div>`;
        if (data.estudante && data.estudante.foto_url) {
            const urlSegura = safeUrl(data.estudante.foto_url);
            if (urlSegura) {
                fotoHtml = `<img src="${urlSegura}" alt="Foto do estudante" class="w-56 h-56 object-cover rounded-3xl shadow-2xl border-4 ${pendente ? 'border-zinc-900' : 'border-white'}">`;
            }
        }

        const alunoNome = esc(data.estudante && data.estudante.nome_completo ? data.estudante.nome_completo : "ESTUDANTE NÃO IDENTIFICADO");
        const mensagem = esc(data.mensagem_visor || data.mensagem || "");
        let subInfo = "";

        if (pendente) {
            subInfo = `
                <div class="mt-6 px-8 py-3.5 rounded-2xl bg-zinc-950 text-amber-300 font-black text-2xl md:text-3xl tracking-wide uppercase shadow-xl flex items-center justify-center gap-3">
                    <span>⚠️</span> REPETIÇÃO DETECTADA &bull; AGUARDANDO LIBERAÇÃO DO OPERADOR
                </div>
            `;
        } else if (liberado) {
            if (data.foi_refeicao_troca) {
                subInfo = `
                    <div class="mt-6 px-8 py-3.5 rounded-2xl bg-amber-400 text-zinc-950 font-black text-2xl md:text-3xl tracking-wide uppercase shadow-xl">
                        ⚠️ 2ª REFEIÇÃO RETIRADA (TROCA CONFIRMADA)
                    </div>
                `;
            }
        }

        let saldoInfo = "";
        if (data.financeiro) {
            if (data.financeiro.isento) {
                saldoInfo = `<p class="text-3xl font-black ${pendente ? 'text-zinc-900' : 'text-white/95'}">BENEFÍCIO: ISENTO</p>`;
            } else if (data.financeiro.saldo_atual !== undefined && data.financeiro.saldo_atual !== null) {
                saldoInfo = `<p class="text-4xl font-black ${pendente ? 'text-zinc-950' : 'text-white'}">SALDO ATUAL: R$ ${esc(data.financeiro.saldo_atual)}</p>`;
            }
        }

        activeScreen.className = `fixed inset-0 flex flex-col items-center justify-center p-8 z-50 ${bgCor} transition-colors duration-150`;
        activeScreen.innerHTML = `
            <div class="flex flex-col items-center text-center max-w-5xl">
                <div class="mb-8 transform scale-105">
                    ${fotoHtml}
                </div>

                <h1 class="text-6xl md:text-9xl font-black tracking-tight mb-3 drop-shadow-md">
                    ${titulo}
                </h1>

                <h2 class="text-3xl md:text-5xl font-black ${pendente ? 'text-zinc-950' : 'text-white/95'} uppercase tracking-wide mb-4">
                    ${alunoNome}
                </h2>

                <div class="mt-2 text-2xl md:text-4xl font-bold ${pendente ? 'text-zinc-950 bg-black/10' : 'text-white bg-black/25'} px-10 py-4 rounded-3xl max-w-4xl shadow-inner">
                    ${mensagem}
                </div>

                ${subInfo}

                <div class="mt-10 pt-8 border-t-4 ${pendente ? 'border-zinc-900/30' : 'border-white/30'} w-full">
                    ${saldoInfo}
                </div>
            </div>
        `;

        idleScreen.classList.add("hidden");
        activeScreen.classList.remove("hidden");

        // Retorna ao estado de espera
        resetTimer = setTimeout(() => {
            activeScreen.classList.add("hidden");
            idleScreen.classList.remove("hidden");
        }, pendente ? 8000 : 4500);
    }

    const btnUnlockAudio = document.getElementById("btn-unlock-audio");
    if (btnUnlockAudio && audioCtx && audioCtx.state === "suspended") {
        btnUnlockAudio.classList.remove("hidden");
        btnUnlockAudio.addEventListener("click", async () => {
            try {
                await audioCtx.resume();
                btnUnlockAudio.classList.add("hidden");
            } catch (e) {}
        });
    }

    if (channel) {
        channel.addEventListener("message", (ev) => {
            if (ev.data && ev.data.type === "STATUS_TURNO") {
                const titleEl = document.getElementById("monitor-turno-title");
                if (!titleEl) return;
                const map = {
                    CAFE: "CAFÉ DA MANHÃ (R$ 0,70)",
                    ALMOCO: "ALMOÇO (R$ 1,45)",
                    JANTAR: "JANTAR (R$ 1,45)",
                };
                if (ev.data.turno_ativo && map[ev.data.turno_ativo]) {
                    titleEl.textContent = map[ev.data.turno_ativo];
                } else {
                    titleEl.innerHTML = `<span class="text-red-600 dark:text-red-400">CATRACA BLOQUEADA / FECHADO</span>`;
                }
            }
        });
    }
});

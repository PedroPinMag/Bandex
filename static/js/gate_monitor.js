/**
 * Gate Monitor Logic (Tela 2 - Monitor do Estudante na Catraca)
 */
document.addEventListener("DOMContentLoaded", () => {
    const pontoCodigo = window.BANDEX_PONTO_CODIGO;
    const channel = new BroadcastChannel(`bandex_gate_${pontoCodigo}`);

    const idleScreen = document.getElementById("screen-idle");
    const activeScreen = document.getElementById("screen-active");
    let resetTimer = null;
    let ultimoEventoId = window.BANDEX_ULTIMO_EVENTO_ID || 0;

    // Responde ao PING do operador
    channel.onmessage = (event) => {
        if (!event.data) return;

        if (event.data.tipo === "PING") {
            channel.postMessage({ tipo: "PONG" });
        } else if (event.data.tipo === "LEITURA_RESULTADO") {
            renderizarResultadoEstudante(event.data.payload);
        }
    };

    // Polling de fallback caso o BroadcastChannel não esteja na mesma origem/janela
    setInterval(async () => {
        try {
            const resp = await fetch(`/api/v1/portaria/estado/${pontoCodigo}/`);
            const data = await resp.json();
            if (data.ponto && data.ponto.ultimo_evento_id > ultimoEventoId) {
                ultimoEventoId = data.ponto.ultimo_evento_id;
                if (data.ponto.ultimo_evento_payload) {
                    renderizarResultadoEstudante(data.ponto.ultimo_evento_payload);
                }
            }
        } catch (e) {
            // Silencioso em caso de oscilação momentânea
        }
    }, 800);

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
            osc.frequency.setValueAtTime(880, ctx.currentTime); // Lá 5
            gain.gain.setValueAtTime(0.2, ctx.currentTime);
            gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.22);
            osc.connect(gain);
            gain.connect(ctx.destination);
            osc.start();
            osc.stop(ctx.currentTime + 0.22);
        } catch (e) {
            console.log("Audio WebAPI bloqueado ou não suportado:", e);
        }
    }

    function emitirBeepErro() {
        try {
            const ctx = getAudioCtx();
            const osc1 = ctx.createOscillator();
            const gain1 = ctx.createGain();
            osc1.type = "sawtooth";
            osc1.frequency.setValueAtTime(220, ctx.currentTime);
            gain1.gain.setValueAtTime(0.25, ctx.currentTime);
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
                gain2.gain.setValueAtTime(0.25, ctx.currentTime);
                gain2.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.22);
                osc2.connect(gain2);
                gain2.connect(ctx.destination);
                osc2.start();
                osc2.stop(ctx.currentTime + 0.22);
            }, 120);
        } catch (e) {
            console.log("Audio WebAPI bloqueado ou não suportado:", e);
        }
    }

    function renderizarResultadoEstudante(data) {
        if (!idleScreen || !activeScreen) return;

        if (resetTimer) {
            clearTimeout(resetTimer);
        }

        const liberado = data.acesso_liberado;
        if (liberado) {
            emitirBeepSucesso();
        } else {
            emitirBeepErro();
        }

        const bgCor = liberado ? "bg-emerald-600 text-white" : "bg-red-600 text-white";
        const titulo = liberado ? "ACESSO LIBERADO" : "ACESSO BLOQUEADO";

        let fotoHtml = `<div class="w-48 h-48 rounded-3xl bg-black/20 flex items-center justify-center text-white/50 text-6xl font-bold shadow-2xl border-4 border-white/20">?</div>`;
        if (data.estudante && data.estudante.foto_url) {
            fotoHtml = `<img src="${data.estudante.foto_url}" class="w-48 h-48 object-cover rounded-3xl shadow-2xl border-4 border-white/40">`;
        }

        let alunoNome = data.estudante && data.estudante.nome_completo ? data.estudante.nome_completo : "ESTUDANTE NÃO IDENTIFICADO";
        let subInfo = "";

        if (liberado) {
            if (data.foi_refeicao_troca) {
                subInfo = `
                    <div class="mt-4 px-6 py-2.5 rounded-2xl bg-amber-400 text-slate-950 font-black text-2xl tracking-wide uppercase shadow-lg">
                        ⚠️ 2ª REFEIÇÃO RETIRADA (TROCA CONFIRMADA)
                    </div>
                `;
            }
        }

        let saldoInfo = "";
        if (data.financeiro) {
            if (data.financeiro.isento) {
                saldoInfo = `<p class="text-2xl font-bold text-white/90">CATEGORIA: BOLSISTA / ALOJADO (ISENTO)</p>`;
            } else if (data.financeiro.saldo_atual) {
                saldoInfo = `<p class="text-3xl font-black text-white/95">SALDO RESTANTE: R$ ${data.financeiro.saldo_atual}</p>`;
            }
        }

        activeScreen.className = `fixed inset-0 flex flex-col items-center justify-center p-8 z-50 ${bgCor} transition-colors duration-200`;
        activeScreen.innerHTML = `
            <div class="flex flex-col items-center text-center max-w-4xl">
                <div class="mb-6 transform scale-110">
                    ${fotoHtml}
                </div>

                <h1 class="text-6xl md:text-8xl font-black tracking-tight mb-2 drop-shadow-md">
                    ${titulo}
                </h1>

                <h2 class="text-3xl md:text-4xl font-extrabold text-white/95 uppercase tracking-wide mb-3">
                    ${alunoNome}
                </h2>

                <div class="mt-2 text-2xl md:text-3xl font-medium text-white/90 px-8 py-3 bg-black/20 rounded-2xl">
                    ${data.mensagem}
                </div>

                ${subInfo}

                <div class="mt-8 pt-6 border-t-2 border-white/20 w-full">
                    ${saldoInfo}
                </div>
            </div>
        `;

        idleScreen.classList.add("hidden");
        activeScreen.classList.remove("hidden");

        // Retorna ao estado de espera após 4.5 segundos
        resetTimer = setTimeout(() => {
            activeScreen.classList.add("hidden");
            idleScreen.classList.remove("hidden");
        }, 4500);
    }
});

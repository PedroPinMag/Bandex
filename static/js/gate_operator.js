/**
 * Gate Operator Logic (Tela 1 - Operador da Catraca) - Tema Claro Minimalista
 */
document.addEventListener("DOMContentLoaded", () => {
    const pontoCodigo = window.BANDEX_PONTO_CODIGO;
    const channel = new BroadcastChannel(`bandex_gate_${pontoCodigo}`);

    const qrInput = document.getElementById("qr-input");
    const resultContainer = document.getElementById("operator-result");
    const historyList = document.getElementById("history-list");
    const monitorStatus = document.getElementById("monitor-status");

    // Ping / Pong para verificar se o monitor do aluno está conectado
    setInterval(() => {
        channel.postMessage({ tipo: "PING" });
    }, 2000);

    channel.onmessage = (event) => {
        if (event.data && event.data.tipo === "PONG") {
            if (monitorStatus) {
                monitorStatus.textContent = "Conectado";
                monitorStatus.className = "text-emerald-700 font-bold";
            }
        }
    };

    // Mantém o input de leitura focado permanentemente
    function focarInput() {
        if (qrInput && document.activeElement !== qrInput) {
            qrInput.focus();
        }
    }
    focarInput();
    document.addEventListener("click", focarInput);
    document.addEventListener("keydown", (e) => {
        if (document.activeElement !== qrInput && /^[0-9]$/.test(e.key)) {
            qrInput.focus();
        }
    });

    // Submissão da leitura
    const form = document.getElementById("qr-form");
    if (form) {
        form.addEventListener("submit", async (e) => {
            e.preventDefault();
            const matricula = qrInput.value.trim();
            if (!matricula) return;

            qrInput.value = "";
            qrInput.disabled = true;

            try {
                const response = await fetch("/api/v1/portaria/validar/", {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                    },
                    body: JSON.stringify({
                        matricula: matricula,
                        ponto_codigo: pontoCodigo,
                    }),
                });

                const data = await response.json();

                // Transmite imediatamente para a 2ª tela via BroadcastChannel (<2ms)
                channel.postMessage({
                    tipo: "LEITURA_RESULTADO",
                    payload: data,
                });

                renderizarResultadoOperador(data);
                adicionarAoHistorico(data);

            } catch (err) {
                console.error("Erro na validação:", err);
                const erroData = {
                    acesso_liberado: false,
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
        });
    }

    function renderizarResultadoOperador(data) {
        if (!resultContainer) return;

        const liberado = data.acesso_liberado;
        const molduraCor = liberado ? "border-emerald-600 bg-emerald-50/40" : "border-red-600 bg-red-50/40";
        const badgeCor = liberado ? "bg-emerald-600 text-white" : "bg-red-600 text-white";
        const badgeTexto = liberado ? "ACESSO LIBERADO" : "ACESSO BLOQUEADO";

        let fotoHtml = `<div class="w-32 h-32 rounded-2xl bg-zinc-200 flex items-center justify-center text-zinc-500 text-3xl font-bold border border-zinc-300 shrink-0">?</div>`;
        if (data.estudante && data.estudante.foto_url) {
            fotoHtml = `<img src="${data.estudante.foto_url}" class="w-32 h-32 object-cover rounded-2xl border-2 border-zinc-300 shadow-md shrink-0">`;
        }

        let alunoInfo = `<p class="text-zinc-600 font-bold text-lg">Estudante não identificado</p>`;
        if (data.estudante && data.estudante.nome_completo) {
            alunoInfo = `
                <h3 class="text-2xl font-black text-zinc-950">${data.estudante.nome_completo} <span class="text-sm font-normal text-zinc-500">(${data.estudante.pronome || "Não informado"})</span></h3>
                <p class="font-mono text-zinc-900 text-lg mt-1">Matrícula: <strong class="font-black text-emerald-800 text-xl">${data.estudante.matricula}</strong></p>
                <div class="flex gap-2 mt-2">
                    <span class="px-3 py-1 text-xs rounded-lg bg-white border border-zinc-300 font-bold text-zinc-800">${data.estudante.categoria_display || data.estudante.categoria}</span>
                    <span class="px-3 py-1 text-xs rounded-lg bg-white border border-zinc-300 font-bold text-zinc-800">${data.estudante.status_elegibilidade_display || data.estudante.status_elegibilidade}</span>
                </div>
            `;
        }

        let financeiroInfo = "";
        if (data.financeiro) {
            const deb = data.financeiro.isento ? "ISENTO (R$ 0,00)" : `R$ ${data.financeiro.valor_debitado}`;
            financeiroInfo = `
                <div class="grid grid-cols-2 gap-4 mt-6 pt-4 border-t-2 border-zinc-200 text-sm">
                    <div class="bg-white p-3 rounded-xl border border-zinc-200 shadow-sm">
                        <span class="text-zinc-500 block text-xs font-bold uppercase">Valor Cobrado</span>
                        <span class="font-black text-zinc-950 text-xl">${deb}</span>
                    </div>
                    <div class="bg-white p-3 rounded-xl border border-zinc-200 shadow-sm">
                        <span class="text-zinc-500 block text-xs font-bold uppercase">Saldo Atualizado</span>
                        <span class="font-black ${data.financeiro.isento ? "text-zinc-500" : "text-emerald-700"} text-xl">
                            ${data.financeiro.saldo_atual ? `R$ ${data.financeiro.saldo_atual}` : "N/A"}
                        </span>
                    </div>
                </div>
            `;
        }

        resultContainer.innerHTML = `
            <div class="p-8 rounded-3xl border-4 ${molduraCor} transition-all duration-200 shadow-lg">
                <div class="flex items-center justify-between mb-6">
                    <span class="px-5 py-2 rounded-xl text-base font-black tracking-wide ${badgeCor}">${badgeTexto}</span>
                    <span class="text-sm font-mono font-bold text-zinc-500">${data.horario_formatado || ""}</span>
                </div>
                <div class="flex flex-col sm:flex-row gap-6 items-start">
                    ${fotoHtml}
                    <div class="flex-1">
                        ${alunoInfo}
                    </div>
                </div>
                <div class="mt-6 p-4 rounded-2xl bg-white border border-zinc-200 shadow-sm text-base">
                    <p class="font-black ${liberado ? "text-emerald-800" : "text-red-800"}">${data.mensagem}</p>
                    ${data.foi_refeicao_troca ? `<p class="text-xs text-amber-800 mt-2 font-black uppercase">⚠️ REFEIÇÃO DE TROCA REGISTRADA (2ª ENTRADA NO TURNO)</p>` : ""}
                </div>
                ${financeiroInfo}
            </div>
        `;
    }

    function adicionarAoHistorico(data) {
        if (!historyList) return;
        const liberado = data.acesso_liberado;
        const icon = liberado ? "✓" : "✗";
        const colorClass = liberado ? "text-emerald-700 bg-emerald-50 border-emerald-300" : "text-red-700 bg-red-50 border-red-300";
        const mat = (data.estudante && data.estudante.matricula) || data.matricula_lida || "???";

        const item = document.createElement("li");
        item.className = `p-3.5 border-2 ${colorClass} rounded-2xl text-xs flex justify-between items-center font-semibold`;
        item.innerHTML = `
            <div class="flex items-center gap-2.5">
                <span class="font-black text-base">${icon}</span>
                <span class="font-mono font-black text-sm text-zinc-900">${mat}</span>
            </div>
            <span class="text-zinc-600 font-mono text-xs">${data.horario_formatado || ""}</span>
        `;
        historyList.prepend(item);

        while (historyList.children.length > 10) {
            historyList.removeChild(historyList.lastChild);
        }
    }

    const btnOpenMonitor = document.getElementById("btn-open-monitor");
    if (btnOpenMonitor) {
        btnOpenMonitor.addEventListener("click", () => {
            window.open(
                `/portaria/visor/${pontoCodigo}/`,
                `BandexMonitor_${pontoCodigo}`,
                "popup,width=1280,height=720,left=1920,top=0"
            );
        });
    }
});

/**
 * Gate Operator Logic (Tela 1 - Operador da Catraca)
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
                monitorStatus.className = "px-2.5 py-1 text-xs font-semibold rounded-full bg-emerald-950 text-emerald-400 border border-emerald-800";
            }
        }
    };

    // Mantém o input de leitura de QR Code focado permanentemente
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
        const bgCor = liberado ? "bg-emerald-950/80 border-emerald-600" : "bg-red-950/80 border-red-600";
        const badgeCor = liberado ? "bg-emerald-500 text-slate-950" : "bg-red-500 text-white";
        const badgeTexto = liberado ? "LIBERAR CATRACA" : "ACESSO IMPEDIDO";

        let fotoHtml = `<div class="w-28 h-28 rounded-xl bg-slate-800 flex items-center justify-center text-slate-500 text-3xl font-bold border border-slate-700">?</div>`;
        if (data.estudante && data.estudante.foto_url) {
            fotoHtml = `<img src="${data.estudante.foto_url}" class="w-28 h-28 object-cover rounded-xl border border-slate-700 shadow-md">`;
        }

        let alunoInfo = `<p class="text-slate-400">Estudante não identificado</p>`;
        if (data.estudante && data.estudante.nome_completo) {
            alunoInfo = `
                <h3 class="text-xl font-bold text-white">${data.estudante.nome_completo} <span class="text-sm font-normal text-slate-400">(${data.estudante.pronome || "Não informado"})</span></h3>
                <p class="font-mono text-emerald-400 text-base mt-0.5">Matrícula: <strong>${data.estudante.matricula}</strong></p>
                <div class="flex gap-2 mt-2">
                    <span class="px-2 py-0.5 text-xs rounded bg-slate-800 text-slate-300 font-medium">${data.estudante.categoria_display || data.estudante.categoria}</span>
                    <span class="px-2 py-0.5 text-xs rounded bg-slate-800 text-slate-300 font-medium">${data.estudante.status_elegibilidade_display || data.estudante.status_elegibilidade}</span>
                </div>
            `;
        }

        let financeiroInfo = "";
        if (data.financeiro) {
            const deb = data.financeiro.isento ? "ISENTO (R$ 0,00)" : `R$ ${data.financeiro.valor_debitado}`;
            financeiroInfo = `
                <div class="grid grid-cols-2 gap-3 mt-4 pt-3 border-t border-slate-800 text-sm">
                    <div>
                        <span class="text-slate-400 block text-xs">Valor Cobrado</span>
                        <span class="font-bold text-white text-base">${deb}</span>
                    </div>
                    <div>
                        <span class="text-slate-400 block text-xs">Saldo Restante</span>
                        <span class="font-bold ${data.financeiro.isento ? "text-slate-400" : "text-emerald-400"} text-base">
                            ${data.financeiro.saldo_atual ? `R$ ${data.financeiro.saldo_atual}` : "N/A"}
                        </span>
                    </div>
                </div>
            `;
        }

        resultContainer.innerHTML = `
            <div class="p-6 rounded-2xl border-2 ${bgCor} transition-all duration-200">
                <div class="flex items-center justify-between mb-4">
                    <span class="px-4 py-1.5 rounded-lg text-sm font-black tracking-wide ${badgeCor}">${badgeTexto}</span>
                    <span class="text-xs font-mono text-slate-400">${data.horario_formatado || ""}</span>
                </div>
                <div class="flex gap-4 items-start">
                    ${fotoHtml}
                    <div class="flex-1">
                        ${alunoInfo}
                    </div>
                </div>
                <div class="mt-4 p-3 rounded-lg bg-slate-900/90 text-sm">
                    <p class="font-medium ${liberado ? "text-emerald-300" : "text-red-300"}">${data.mensagem}</p>
                    ${data.foi_refeicao_troca ? `<p class="text-xs text-amber-300 mt-1 font-semibold">⚠️ REFEIÇÃO DE TROCA REGISTRADA (2ª ENTRADA)</p>` : ""}
                </div>
                ${financeiroInfo}
            </div>
        `;
    }

    function adicionarAoHistorico(data) {
        if (!historyList) return;
        const liberado = data.acesso_liberado;
        const icon = liberado ? "✓" : "✗";
        const colorClass = liberado ? "text-emerald-400 border-emerald-900" : "text-red-400 border-red-900";
        const mat = (data.estudante && data.estudante.matricula) || data.matricula_lida || "???";

        const item = document.createElement("li");
        item.className = `p-3 bg-slate-900/60 border ${colorClass} rounded-xl text-xs flex justify-between items-center`;
        item.innerHTML = `
            <div class="flex items-center gap-2">
                <span class="font-bold text-sm">${icon}</span>
                <span class="font-mono font-bold text-white">${mat}</span>
            </div>
            <span class="text-slate-400 font-mono">${data.horario_formatado || ""}</span>
        `;
        historyList.prepend(item);

        // Limita a 10 itens
        while (historyList.children.length > 10) {
            historyList.removeChild(historyList.lastChild);
        }
    }

    // Botão para abrir o monitor do aluno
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

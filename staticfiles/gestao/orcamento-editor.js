/* ArtSkala · Gestão — o editor do orçamento (itens, totais, calculadora de m²).
 * Inicia em qualquer raiz que tenha o <form data-editor-orcamento>: a tela do
 * orçamento e a janela grande (evento "janela:pronta" do app.js).
 * O endereço/distância e a escolha do cliente moram em endereco.js e
 * cliente-escolha.js, que iniciam do mesmo jeito. */
(function () {
    "use strict";
    function iniciar(raiz) {
        const form = (raiz || document).querySelector("form[data-editor-orcamento]");
        if (!form || form.dataset.editorIniciado) return;
        form.dataset.editorIniciado = "1";
        const q = sel => form.querySelector(sel);
        (function () {
    const corpo = q("#corpo-itens");
    const template = q("#template-linha-item");
    const btnAdd = q("#btn-add-item");
    const descontoInput = q("[name=desconto_percentual]");
    const maoInput = q("[name=mao_de_obra]");
    const freteInput = q("[name=frete]");
    const custoExtraInput = q("[name=custo_extra]");
    const totalEl = q("#total-estimado");
    const escrever = (sel, texto) => { const el = q(sel); if (el) el.textContent = texto; };
    const totalBrutoEl = q("#total-bruto");
    const totalCustoEl = q("#total-custo");
    const totalLucroEl = q("#total-lucro");

    function numero(valor) { return window.Gestao ? Gestao.lerNumero(valor) : (parseFloat(String(valor || "0").replace(",", ".")) || 0); }
    function formatarMoeda(valor) { return window.Gestao ? Gestao.formatarBRL(valor) : "R$ " + valor.toFixed(2).replace(".", ","); }
    function definir(input, valor) { if (window.Gestao && input.dataset.mascara === "ok") Gestao.definirValor(input, Number(valor) || 0); else input.value = valor; }

    function recalcularTotais() {
        let bruto = 0, custoTotal = 0;
        corpo.querySelectorAll(".linha-item").forEach((linha) => {
            const qtd = numero(linha.querySelector(".campo-quantidade").value);
            const valor = numero(linha.querySelector(".campo-valor").value);
            const custo = numero(linha.querySelector(".campo-custo").value);
            const subtotal = qtd * valor;
            const custoLinha = qtd * custo;
            linha.querySelector(".campo-subtotal").textContent = formatarMoeda(subtotal);
            linha.querySelector(".campo-lucro").textContent = formatarMoeda(subtotal - custoLinha);
            bruto += subtotal;
            custoTotal += custoLinha;
        });
        // A mesma conta de Orcamento.valor_total: itens + mão de obra + frete − desconto.
        const itens = bruto;
        const mao = maoInput ? numero(maoInput.value) : 0;
        const frete = freteInput ? numero(freteInput.value) : 0;
        const antes = itens + mao + frete;
        const pct = Math.min(Math.max(numero(descontoInput.value), 0), 100);
        const desconto = Math.round(antes * pct) / 100;
        const final = Math.max(antes - desconto, 0);
        const custo = custoTotal + (custoExtraInput ? numero(custoExtraInput.value) : 0);
        escrever("#total-itens", formatarMoeda(itens));
        escrever("#total-mao", formatarMoeda(mao));
        escrever("#total-frete", formatarMoeda(frete));
        escrever("#total-desconto", (desconto ? "− " : "") + formatarMoeda(desconto) + (pct ? ` (${String(pct).replace(".", ",")}%)` : ""));
        totalBrutoEl.textContent = formatarMoeda(antes);
        totalCustoEl.textContent = formatarMoeda(custo);
        totalLucroEl.textContent = formatarMoeda(final - custo);
        totalEl.textContent = formatarMoeda(final);
    }

    function configurarLinha(linha) {
        const origem = linha.querySelector(".campo-origem");
        const produtoSelect = linha.querySelector(".campo-produto");
        const projetoSelect = linha.querySelector(".campo-projeto");
        const descricaoInput = linha.querySelector(".campo-descricao");
        const produtoHidden = linha.querySelector(".campo-produto-hidden");
        const projetoHidden = linha.querySelector(".campo-projeto-hidden");
        const valorInput = linha.querySelector(".campo-valor");
        const custoInput = linha.querySelector(".campo-custo");

        function atualizarVisibilidade() {
            const tipo = origem.value;
            produtoSelect.style.display = tipo === "PRODUTO" ? "block" : "none";
            projetoSelect.style.display = tipo === "PROJETO" ? "block" : "none";
            descricaoInput.style.display = tipo === "AVULSO" ? "block" : "none";
            produtoHidden.value = tipo === "PRODUTO" ? produtoSelect.value : "";
            projetoHidden.value = tipo === "PROJETO" ? projetoSelect.value : "";
        }

        origem.addEventListener("change", atualizarVisibilidade);
        produtoSelect.addEventListener("change", () => {
            produtoHidden.value = produtoSelect.value;
            const opcao = produtoSelect.selectedOptions[0];
            if (opcao && opcao.dataset.preco) definir(valorInput, opcao.dataset.preco);
            if (opcao && opcao.dataset.custo) definir(custoInput, opcao.dataset.custo);
            recalcularTotais();
        });
        projetoSelect.addEventListener("change", () => {
            projetoHidden.value = projetoSelect.value;
            const opcao = projetoSelect.selectedOptions[0];
            if (opcao && Number(opcao.dataset.preco) > 0 && !numero(valorInput.value)) definir(valorInput, opcao.dataset.preco);
            if (opcao && Number(opcao.dataset.custo) > 0 && !numero(custoInput.value)) definir(custoInput, opcao.dataset.custo);
            recalcularTotais();
        });
        linha.querySelectorAll("input, select").forEach((el) => el.addEventListener("input", recalcularTotais));
        linha.querySelector(".btn-remover-item").addEventListener("click", () => { linha.remove(); recalcularTotais(); });
        linha.querySelector(".btn-m2").addEventListener("click", (e) => abrirM2(linha, e.currentTarget));
        atualizarVisibilidade();
    }

    function adicionarLinha(dados) {
        const fragmento = template.content.cloneNode(true);
        const linha = fragmento.querySelector(".linha-item");
        corpo.appendChild(linha);
        configurarLinha(linha);

        if (dados) {
            const origem = linha.querySelector(".campo-origem");
            origem.value = dados.origem || "AVULSO";
            origem.dispatchEvent(new Event("change"));
            if (dados.origem === "PRODUTO") {
                linha.querySelector(".campo-produto").value = dados.produto_id;
                linha.querySelector(".campo-produto-hidden").value = dados.produto_id;
            }
            if (dados.origem === "PROJETO") {
                linha.querySelector(".campo-projeto").value = dados.projeto_id;
                linha.querySelector(".campo-projeto-hidden").value = dados.projeto_id;
            }
            linha.querySelector(".campo-descricao").value = dados.descricao || "";
            linha.querySelector(".campo-data").value = dados.data_referencia || "";
            linha.querySelector(".campo-quantidade").value = dados.quantidade || 1;
            linha.querySelector(".campo-valor").value = dados.valor_unitario || 0;
            linha.querySelector(".campo-custo").value = dados.custo_unitario || 0;
        }
        recalcularTotais();
    }

    btnAdd.addEventListener("click", () => adicionarLinha());
    form._adicionarItem = window.adicionarItemOrcamento = (dados) => { adicionarLinha(dados); corpo.lastElementChild.scrollIntoView({ block: "center", inline: "nearest", behavior: "smooth" }); };

    // Calculadora de m²: largura × altura × preço do m² vira o valor unitário.
    let pop = null;
    function abrirM2(linha, botao) {
        if (pop) pop.remove();
        pop = document.createElement("div");
        pop.className = "m2-pop";
        pop.innerHTML = `<div class="linha-campos">
            <div class="campo"><label>Largura</label><input type="text" data-campo="medida" data-m2="l" value="1"></div>
            <div class="campo"><label>Altura</label><input type="text" data-campo="medida" data-m2="a" value="1"></div>
            <div class="campo"><label>Preço do m²</label><input type="text" data-campo="dinheiro" data-m2="p" value="0"></div></div>
            <div class="m2-total" data-m2-total>1,00 m² · R$ 0,00</div>
            <div class="acoes-linha"><button type="button" class="btn btn-primario btn-mini" data-m2-ok>Usar no item</button><button type="button" class="btn btn-secundario btn-mini" data-m2-fechar>Fechar</button></div>`;
        document.body.appendChild(pop);
        const r = botao.getBoundingClientRect();
        pop.style.top = (window.scrollY + r.bottom + 6) + "px";
        pop.style.left = Math.max(8, Math.min(window.scrollX + r.left, window.scrollX + document.documentElement.clientWidth - 296)) + "px";
        if (window.Gestao) Gestao.aplicar(pop);
        const ler = k => numero(pop.querySelector(`[data-m2="${k}"]`).value);
        const fmt = n => n.toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
        const conta = () => { const area = ler("l") * ler("a"); pop.querySelector("[data-m2-total]").textContent = `${fmt(area)} m² · ${formatarMoeda(area * ler("p"))}`; return area; };
        pop.addEventListener("input", conta);
        pop.querySelector("[data-m2-fechar]").addEventListener("click", () => { pop.remove(); pop = null; });
        pop.querySelector("[data-m2-ok]").addEventListener("click", () => {
            const area = conta();
            definir(linha.querySelector(".campo-valor"), Math.round(area * ler("p") * 100) / 100);
            const desc = linha.querySelector(".campo-descricao");
            const medida = `(${fmt(ler("l"))} × ${fmt(ler("a"))} m = ${fmt(area)} m²)`;
            desc.value = (desc.value.replace(/\s*\([\d.,]+ × [\d.,]+ m = [\d.,]+ m²\)$/, "") + " " + medida).trim().slice(0, 200);
            recalcularTotais();
            pop.remove(); pop = null;
        });
        setTimeout(() => pop && pop.querySelector("input").focus(), 0);
    }
    [descontoInput, maoInput, freteInput, custoExtraInput].forEach(el => el && el.addEventListener("input", recalcularTotais));
    form._recalcular = recalcularTotais;

    // Data com ano de 2 dígitos ("10/12/26" vira 0026 no campo de data): vira 2026
    // na hora, para a proposta não nascer vencida. O servidor faz o mesmo.
    form.addEventListener("change", (e) => {
        const el = e.target;
        if (!(el instanceof HTMLInputElement) || el.type !== "date" || !el.value) return;
        const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(el.value);
        if (m && Number(m[1]) < 100) el.value = `${2000 + Number(m[1])}-${m[2]}-${m[3]}`;
    });

    const itensExistentes = JSON.parse((q("#itens-orcamento") || {}).textContent || "[]");

    if (itensExistentes.length > 0) itensExistentes.forEach((item) => adicionarLinha(item)); else adicionarLinha();
        })();
    }
    window.AkOrcamento = { iniciar };
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => iniciar(document)); else iniciar(document);
    document.addEventListener("janela:pronta", e => iniciar(e.target));
})();

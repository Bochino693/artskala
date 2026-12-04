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

    // Mão de obra / instalação escrita como item: o item tem de ser o objeto.
    const semAcento = t => String(t || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
    const ehMaoDeObra = t => /^\s*(mao\s*de\s*obra|instalacao|montagem|servico de instalacao)\b/.test(semAcento(t));
    const tituloDoOrcamento = () => ((q("[name=titulo]") || {}).value || "").trim();
    let contadorChave = 0;

    function configurarLinha(linha) {
        const origem = linha.querySelector(".campo-origem");
        const produtoSelect = linha.querySelector(".campo-produto");
        const projetoSelect = linha.querySelector(".campo-projeto");
        const descricaoInput = linha.querySelector(".campo-descricao");
        const produtoHidden = linha.querySelector(".campo-produto-hidden");
        const projetoHidden = linha.querySelector(".campo-projeto-hidden");
        const valorInput = linha.querySelector(".campo-valor");
        const custoInput = linha.querySelector(".campo-custo");
        const fotoInput = linha.querySelector(".campo-foto");
        const fotoAtual = linha.querySelector(".campo-foto-atual");
        const fotoImg = linha.querySelector(".item-foto-img");
        const fotoVazia = linha.querySelector(".item-foto-vazia");
        const fotoTirar = linha.querySelector(".item-foto-tirar");
        const dicaMao = linha.querySelector(".item-dica-mao");
        const chave = "k" + (++contadorChave);
        linha.querySelector(".campo-chave").value = chave;
        fotoInput.name = "item_foto_" + chave;
        let previa = "";

        // A foto da linha: a escolhida agora > a que o item já tinha > a do cadastro.
        function mostrarFoto() {
            const arquivo = fotoInput.files && fotoInput.files[0];
            if (previa) { URL.revokeObjectURL(previa); previa = ""; }
            if (arquivo) previa = URL.createObjectURL(arquivo);
            const lista = origem.value === "PRODUTO" ? produtoSelect : (origem.value === "PROJETO" ? projetoSelect : null);
            const opcao = lista && lista.selectedOptions[0];
            const url = previa || (fotoAtual.value && linha.dataset.fotoPropria) || (opcao && opcao.dataset.foto) || linha.dataset.fotoInicial || "";
            if (url) fotoImg.src = url; else fotoImg.removeAttribute("src");
            fotoImg.hidden = !url;
            fotoVazia.hidden = !!url;
            fotoTirar.hidden = !(arquivo || fotoAtual.value);
            linha.classList.toggle("sem-foto", !url);
        }
        function conferirMaoDeObra() {
            const mostrar = origem.value === "AVULSO" && ehMaoDeObra(descricaoInput.value);
            dicaMao.hidden = !mostrar;
            if (mostrar) {
                const t = tituloDoOrcamento();
                dicaMao.querySelector("[data-virar-objeto]").textContent = t && !ehMaoDeObra(t) ? `Usar “${t.slice(0, 40)}” como objeto` : "Escrever o objeto";
                const valor = numero(linha.querySelector(".campo-quantidade").value) * numero(valorInput.value);
                dicaMao.querySelector("[data-mover-mao]").textContent = `Passar ${formatarMoeda(valor)} para Mão de obra`;
            }
        }
        fotoInput.addEventListener("change", () => { fotoAtual.value = fotoAtual.value && !fotoInput.files.length ? fotoAtual.value : ""; linha.classList.remove("pede-foto"); mostrarFoto(); });
        fotoTirar.addEventListener("click", () => { fotoInput.value = ""; fotoAtual.value = ""; delete linha.dataset.fotoPropria; delete linha.dataset.fotoInicial; mostrarFoto(); });
        descricaoInput.addEventListener("input", conferirMaoDeObra);
        dicaMao.querySelector("[data-virar-objeto]").addEventListener("click", () => {
            const t = tituloDoOrcamento();
            descricaoInput.value = t && !ehMaoDeObra(t) ? t.slice(0, 200) : "";
            conferirMaoDeObra();
            linha.classList.add("pede-foto");
            descricaoInput.focus();
            descricaoInput.select();
            if (window.Gestao && Gestao.aviso) Gestao.aviso("Agora o item é o objeto: confira o nome e toque em Foto para pôr a imagem.", "info", 5000);
        });
        dicaMao.querySelector("[data-mover-mao]").addEventListener("click", () => {
            const valor = numero(linha.querySelector(".campo-quantidade").value) * numero(valorInput.value);
            if (maoInput) definir(maoInput, Math.round((numero(maoInput.value) + valor) * 100) / 100);
            linha.remove();
            if (!corpo.querySelector(".linha-item")) {
                const t = tituloDoOrcamento();
                adicionarLinha({ origem: "AVULSO", descricao: t && !ehMaoDeObra(t) ? t : "" });
                corpo.lastElementChild.classList.add("pede-foto");
                corpo.lastElementChild.querySelector(".campo-descricao").focus();
            }
            recalcularTotais();
            if (maoInput) { maoInput.closest(".campo").classList.add("acabou-de-mudar"); }
            if (window.Gestao && Gestao.aviso) Gestao.aviso(`${formatarMoeda(valor)} foi para Mão de obra. Coloque o objeto com foto e o valor dele.`, "ok", 6000);
        });

        function atualizarVisibilidade() {
            const tipo = origem.value;
            produtoSelect.style.display = tipo === "PRODUTO" ? "block" : "none";
            projetoSelect.style.display = tipo === "PROJETO" ? "block" : "none";
            descricaoInput.style.display = tipo === "AVULSO" ? "block" : "none";
            produtoHidden.value = tipo === "PRODUTO" ? produtoSelect.value : "";
            projetoHidden.value = tipo === "PROJETO" ? projetoSelect.value : "";
            mostrarFoto();
            conferirMaoDeObra();
        }

        origem.addEventListener("change", () => { delete linha.dataset.fotoInicial; atualizarVisibilidade(); });
        produtoSelect.addEventListener("change", () => { delete linha.dataset.fotoInicial; mostrarFoto(); });
        projetoSelect.addEventListener("change", () => { delete linha.dataset.fotoInicial; mostrarFoto(); });
        linha._conferir = () => { mostrarFoto(); conferirMaoDeObra(); };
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
            if (dados.foto_atual) { linha.querySelector(".campo-foto-atual").value = dados.foto_atual; linha.dataset.fotoPropria = dados.foto_url || ""; }
            else if (dados.foto_url) linha.dataset.fotoInicial = dados.foto_url;
            if (linha._conferir) linha._conferir();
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

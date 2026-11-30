/* ArtSkala · Gestão — escolher o cliente cadastrado na tela do orçamento.
 *
 * Busca enquanto digita (nome, CPF/CNPJ, telefone ou e-mail), setas + Enter
 * escolhem, e o cadastro preenche os dados do cliente e o endereço vazio do
 * orçamento. "Trocar" volta para a busca. Sem escolher ninguém, o servidor
 * acha ou cria o cliente pelos dados digitados (core/clientes.py).
 */
(function () {
    "use strict";
    function iniciar(raiz) {
    const caixa = (raiz || document).querySelector("[data-cliente-escolha]");
    if (!caixa || caixa.dataset.iniciado) return;
    caixa.dataset.iniciado = "1";
    const form = caixa.closest("form");
    const $ = sel => caixa.querySelector(sel);
    const campoId = $("[data-cliente-id]");
    const busca = $("[data-cliente-busca]");
    const lista = $("[data-cliente-resultados]");
    const escolhido = $("[data-cliente-escolhido]");
    const caixaBusca = $("[data-cliente-busca-caixa]");
    const urlCliente = caixa.dataset.urlCliente || "";
    let itens = [], atual = 0, relogio = null, controle = null;

    function definir(nome, valor, sobrescrever) {
        const campo = form.elements[nome];
        if (!campo || valor == null || valor === "") return;
        if (!sobrescrever && campo.value.trim()) return;
        campo.value = valor;
        campo.dispatchEvent(new Event("input", { bubbles: true }));
    }

    function mostrarEscolhido(c) {
        $("[data-cliente-nome]").textContent = c.nome;
        $("[data-cliente-resumo]").textContent = [c.tipo, c.resumo].filter(Boolean).join(" · ");
        $("[data-cliente-iniciais]").textContent = (c.nome || "?").split(/\s+/).filter(Boolean).slice(0, 2).map(p => p[0]).join("").toUpperCase();
        const abrir = $("[data-cliente-abrir]");
        if (urlCliente && c.id) { abrir.href = urlCliente + c.id + "/"; abrir.hidden = false; } else { abrir.hidden = true; }
        escolhido.hidden = false;
        caixaBusca.hidden = true;
        fechar();
    }

    function escolher(c, preencher) {
        campoId.value = c.id;
        if (preencher) {
            definir("cliente_nome", c.nome, true);
            definir("cliente_documento", c.documento, true);
            definir("cliente_telefone", c.telefone, true);
            definir("cliente_email", c.email, true);
            // endereço do cadastro só onde o orçamento ainda está em branco
            ["cep", "endereco", "numero", "complemento", "bairro", "cidade", "uf"].forEach(k => definir(k, c[k], false));
            form.dataset.alterado = "1";
            if (window.Gestao) Gestao.aviso("Cliente escolhido: " + c.nome, "ok", 2600);
        }
        mostrarEscolhido(c);
    }

    function fechar() { lista.hidden = true; busca.setAttribute("aria-expanded", "false"); }

    function desenhar() {
        lista.textContent = "";
        if (!busca.value.trim() && !itens.length) { fechar(); return; }
        itens.forEach((c, i) => {
            const li = document.createElement("li");
            const b = document.createElement("button");
            b.type = "button";
            b.className = i === atual ? "ativo" : "";
            const forte = document.createElement("strong");
            forte.textContent = c.nome;
            const sub = document.createElement("small");
            sub.textContent = [c.tipo, c.resumo].filter(Boolean).join(" · ");
            const texto = document.createElement("span");
            texto.append(forte, sub);
            b.append(texto);
            b.addEventListener("click", () => escolher(c, true));
            li.appendChild(b);
            lista.appendChild(li);
        });
        const li = document.createElement("li");
        const novo = document.createElement("button");
        novo.type = "button";
        novo.className = "novo";
        novo.textContent = itens.length ? "Nenhum destes: é um cliente novo (preencha abaixo)" : "Nenhum cliente encontrado: preencha os dados abaixo para cadastrar";
        novo.addEventListener("click", () => {
            fechar();
            definir("cliente_nome", busca.value.trim(), false);
            const nome = form.elements.cliente_nome;
            if (nome) nome.focus();
        });
        li.appendChild(novo);
        lista.appendChild(li);
        lista.hidden = false;
        busca.setAttribute("aria-expanded", "true");
    }

    function buscar() {
        clearTimeout(relogio);
        relogio = setTimeout(() => {
            if (controle) controle.abort();
            controle = new AbortController();
            fetch(caixa.dataset.urlBusca + "?q=" + encodeURIComponent(busca.value.trim()), { signal: controle.signal, headers: { Accept: "application/json" }, credentials: "same-origin" })
                .then(r => (r.ok ? r.json() : Promise.reject(r.status)))
                .then(d => { itens = d.clientes || []; atual = 0; desenhar(); })
                .catch(erro => { if (erro && erro.name === "AbortError") return; itens = []; desenhar(); });
        }, 180);
    }

    busca.addEventListener("input", buscar);
    busca.addEventListener("focus", () => { if (busca.value.trim()) buscar(); });
    busca.addEventListener("keydown", e => {
        if (e.key === "ArrowDown") { e.preventDefault(); atual = Math.min(itens.length - 1, atual + 1); desenhar(); }
        else if (e.key === "ArrowUp") { e.preventDefault(); atual = Math.max(0, atual - 1); desenhar(); }
        else if (e.key === "Enter") { e.preventDefault(); if (itens[atual]) escolher(itens[atual], true); }
        else if (e.key === "Escape") fechar();
    });
    document.addEventListener("click", e => { if (!caixa.contains(e.target)) fechar(); });
    $("[data-cliente-trocar]").addEventListener("click", () => {
        campoId.value = "";
        escolhido.hidden = true;
        caixaBusca.hidden = false;
        busca.value = "";
        form.dataset.alterado = "1";
        busca.focus();
    });

    const inicial = JSON.parse((caixa.querySelector("#cliente-inicial") || {}).textContent || "null");
    if (inicial && inicial.id) escolher(inicial, !form.elements.cliente_nome.value.trim());
    }
    window.AkClienteEscolha = { iniciar };
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => iniciar(document)); else iniciar(document);
    document.addEventListener("janela:pronta", e => iniciar(e.target));
})();

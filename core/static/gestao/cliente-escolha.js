/* ArtSkala · Gestão — o cliente na tela do orçamento.
 *
 * Os próprios campos do cliente (nome, CPF/CNPJ, celular, e-mail) procuram
 * nos clientes salvos enquanto se digita: a lista aparece embaixo do campo,
 * setas + Enter escolhem, e o cadastro preenche os dados do cliente e o
 * endereço do orçamento. "Trocar cliente" volta para a procura. Sem escolher
 * ninguém, o servidor acha (CPF/CNPJ, celular ou e-mail) ou cria o cliente
 * ao salvar (core/clientes.py) — a faixa embaixo dos campos avisa qual vai ser.
 * Com o cliente escolhido, o que for mudado nestes campos atualiza o cadastro.
 */
(function () {
    "use strict";
    const ENDERECO = ["cep", "endereco", "numero", "complemento", "bairro", "cidade", "uf"];

    function iniciar(raiz) {
    const caixa = (raiz || document).querySelector("[data-cliente-escolha]");
    if (!caixa || caixa.dataset.iniciado) return;
    caixa.dataset.iniciado = "1";
    const form = caixa.closest("form");
    const $ = sel => caixa.querySelector(sel);
    const campoId = $("[data-cliente-id]");
    const lista = $("[data-cliente-resultados]");
    const escolhido = $("[data-cliente-escolhido]");
    const situacao = $("[data-cliente-situacao]");
    const campos = Array.from(caixa.querySelectorAll("[data-cliente-procura]"));
    const urlCliente = caixa.dataset.urlCliente || "";
    let itens = [], atual = 0, relogio = null, controle = null, ativo = null, cliente = null, mexeu = false;

    const digitos = v => String(v || "").replace(/\D/g, "");
    const valor = nome => ((form.elements[nome] || {}).value || "").trim();

    function definir(nome, v, sobrescrever) {
        const campo = form.elements[nome];
        if (!campo || v == null || v === "") return;
        if (!sobrescrever && campo.value.trim()) return;
        campo.value = v;          // o cadastro já vem formatado (CPF, celular, CEP)
        campo.dispatchEvent(new Event("input", { bubbles: true }));
        campo.dispatchEvent(new Event("change", { bubbles: true }));
    }

    function iniciais(nome) {
        return (nome || "?").split(/\s+/).filter(Boolean).slice(0, 2).map(p => p[0]).join("").toUpperCase();
    }

    function mostrarEscolhido(c) {
        cliente = c;
        $("[data-cliente-nome]").textContent = c.nome;
        $("[data-cliente-resumo]").textContent = [c.tipo, c.resumo].filter(Boolean).join(" · ") || "Cliente salvo";
        $("[data-cliente-iniciais]").textContent = iniciais(c.nome);
        const abrir = $("[data-cliente-abrir]");
        if (urlCliente && c.id) { abrir.href = urlCliente + c.id + "/"; abrir.hidden = false; } else { abrir.hidden = true; }
        escolhido.hidden = false;
        fechar();
        pintarSituacao();
    }

    function escolher(c, preencher) {
        campoId.value = c.id;
        mexeu = false;
        if (preencher) {
            definir("cliente_nome", c.nome, true);
            definir("cliente_documento", c.documento, true);
            definir("cliente_telefone", c.telefone, true);
            definir("cliente_email", c.email, true);
            // endereço: o do cadastro entra inteiro quando o orçamento ainda não tem rua
            // (cidade e UF já vêm "São Paulo/SP" no orçamento novo)
            const semRua = !valor("endereco");
            if (semRua && (c.endereco || c.cidade)) ENDERECO.forEach(k => { if (c[k]) definir(k, c[k], true); });
            else ENDERECO.forEach(k => definir(k, c[k], false));
            form.dataset.alterado = "1";
            if (window.Gestao) Gestao.aviso("Cliente escolhido: " + c.nome, "ok", 2600);
        }
        mostrarEscolhido(c);
    }

    function fechar() {
        lista.hidden = true;
        campos.forEach(c => c.setAttribute("aria-expanded", "false"));
    }

    function pintarSituacao() {
        let html = "";
        if (campoId.value && cliente) {
            if (mexeu) html = `<strong>Cadastro de ${esc(cliente.nome)}:</strong> o que você mudou aqui atualiza o cadastro ao salvar.`;
        } else if (campos.some(c => c.value.trim())) {
            const nome = valor("cliente_nome");
            html = nome
                ? `<strong>Cliente novo:</strong> ${esc(nome)} entra em Clientes ao salvar o orçamento.`
                : "Escreva o nome do cliente: ele entra em Clientes ao salvar o orçamento.";
        }
        situacao.innerHTML = html;
        situacao.hidden = !html;
        situacao.classList.toggle("novo", !campoId.value);
    }

    function esc(t) {
        return String(t).replace(/[&<>"']/g, ch => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]));
    }

    // o mesmo CPF/CNPJ, celular ou e-mail já salvo vem primeiro na lista
    function mesmo(c) {
        const doc = digitos(valor("cliente_documento")), tel = digitos(valor("cliente_telefone"));
        const mail = valor("cliente_email").toLowerCase();
        if (doc.length >= 11 && digitos(c.documento) === doc) return "Mesmo CPF/CNPJ";
        if (tel.length >= 10 && digitos(c.telefone).endsWith(tel.slice(-10))) return "Mesmo celular";
        if (mail.includes("@") && (c.email || "").toLowerCase() === mail) return "Mesmo e-mail";
        return "";
    }

    function desenhar() {
        lista.textContent = "";
        if (!ativo || campoId.value) { fechar(); return; }
        const casa = ativo.closest(".campo");
        if (casa && lista.parentNode !== casa) casa.appendChild(lista);
        itens = itens.map(c => Object.assign(c, { _mesmo: mesmo(c) }))
            .sort((a, b) => (b._mesmo ? 1 : 0) - (a._mesmo ? 1 : 0));
        if (!itens.length) { fechar(); return; }
        const cab = document.createElement("li");
        cab.className = "cabeca";
        cab.textContent = itens.length === 1 ? "Já está salvo:" : "Clientes salvos:";
        lista.appendChild(cab);
        itens.forEach((c, i) => {
            const li = document.createElement("li");
            const b = document.createElement("button");
            b.type = "button";
            b.setAttribute("role", "option");
            b.className = i === atual ? "ativo" : "";
            const av = document.createElement("span");
            av.className = "avatar-inicial cliente";
            av.textContent = iniciais(c.nome);
            const texto = document.createElement("span");
            const forte = document.createElement("strong");
            forte.textContent = c.nome;
            const sub = document.createElement("small");
            sub.textContent = [c._mesmo, c.tipo, c.resumo].filter(Boolean).join(" · ");
            texto.append(forte, sub);
            const usar = document.createElement("span");
            usar.className = "usar";
            usar.textContent = "Usar";
            b.append(av, texto, usar);
            b.addEventListener("mousedown", e => e.preventDefault());     // não tira o foco do campo
            b.addEventListener("click", () => escolher(c, true));
            li.appendChild(b);
            lista.appendChild(li);
        });
        const li = document.createElement("li");
        const novo = document.createElement("button");
        novo.type = "button";
        novo.className = "novo";
        const nome = valor("cliente_nome");
        novo.textContent = nome ? `Nenhum destes: “${nome}” é cliente novo` : "Nenhum destes: é um cliente novo";
        novo.addEventListener("mousedown", e => e.preventDefault());
        novo.addEventListener("click", () => { fechar(); pintarSituacao(); });
        li.appendChild(novo);
        lista.appendChild(li);
        lista.hidden = false;
        ativo.setAttribute("aria-expanded", "true");
    }

    function termo(campo) {
        const v = campo.value.trim();
        const tipo = campo.dataset.clienteProcura;
        if (tipo === "documento" || tipo === "telefone") { const d = digitos(v); return d.length >= 3 ? d : ""; }
        return v.length >= 2 ? v : "";
    }

    function buscar(campo) {
        clearTimeout(relogio);
        const t = termo(campo);
        if (!t) { itens = []; fechar(); return; }
        relogio = setTimeout(() => {
            if (controle) controle.abort();
            controle = new AbortController();
            fetch(caixa.dataset.urlBusca + "?q=" + encodeURIComponent(t), { signal: controle.signal, headers: { Accept: "application/json" }, credentials: "same-origin" })
                .then(r => (r.ok ? r.json() : Promise.reject(r.status)))
                .then(d => { if (ativo !== campo || campoId.value) return; itens = d.clientes || []; atual = 0; desenhar(); })
                .catch(erro => { if (erro && erro.name === "AbortError") return; itens = []; fechar(); });
        }, 200);
    }

    campos.forEach(campo => {
        campo.setAttribute("aria-expanded", "false");
        campo.addEventListener("input", e => {
            if (campoId.value) { if (e.isTrusted) { mexeu = true; pintarSituacao(); } return; }
            ativo = campo;
            if (e.isTrusted) buscar(campo);
            pintarSituacao();
        });
        campo.addEventListener("focus", () => { if (!campoId.value && termo(campo)) { ativo = campo; buscar(campo); } });
        campo.addEventListener("keydown", e => {
            if (lista.hidden || ativo !== campo) return;
            if (e.key === "ArrowDown") { e.preventDefault(); atual = Math.min(itens.length - 1, atual + 1); desenhar(); }
            else if (e.key === "ArrowUp") { e.preventDefault(); atual = Math.max(0, atual - 1); desenhar(); }
            else if (e.key === "Enter") { e.preventDefault(); if (itens[atual]) escolher(itens[atual], true); }
            else if (e.key === "Escape") { e.preventDefault(); fechar(); }
            else if (e.key === "Tab") fechar();
        });
    });
    document.addEventListener("click", e => { if (!caixa.contains(e.target)) fechar(); });
    $("[data-cliente-trocar]").addEventListener("click", () => {
        campoId.value = "";
        cliente = null;
        mexeu = false;
        escolhido.hidden = true;
        ["cliente_nome", "cliente_documento", "cliente_telefone", "cliente_email"].forEach(n => { if (form.elements[n]) form.elements[n].value = ""; });
        form.dataset.alterado = "1";
        pintarSituacao();
        const nome = form.elements.cliente_nome;
        if (nome) nome.focus();
    });

    const inicial = JSON.parse((caixa.querySelector("#cliente-inicial") || {}).textContent || "null");
    if (inicial && inicial.id) escolher(inicial, !form.elements.cliente_nome.value.trim());
    else pintarSituacao();
    }
    window.AkClienteEscolha = { iniciar };
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => iniciar(document)); else iniciar(document);
    document.addEventListener("janela:pronta", e => iniciar(e.target));
})();

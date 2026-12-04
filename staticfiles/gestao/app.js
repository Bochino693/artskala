/* ArtSkala · Gestão — o "jeito de app": janela (modal no PC, folha de baixo no
 * celular), formulários enviados sem recarregar, listas que se atualizam e a
 * navegação que pré-carrega a próxima tela.
 *
 * <a data-janela="/interno/clientes/novo/" data-janela-titulo="Novo cliente">
 *     abre a URL na janela (o servidor devolve só o pedaço, cabeçalho X-Janela).
 * <button data-janela-local="#template-id">   abre o conteúdo de um <template>.
 * Dentro da janela, um <form> é enviado por fetch:
 *     - resposta JSON {ok, msg, redirect, atualizar: "#lista"} fecha a janela,
 *       mostra o aviso e atualiza só aquele pedaço da tela (ou navega);
 *     - resposta HTML (erro de validação) troca o conteúdo da janela.
 * Esc, o X, tocar fora, arrastar a folha para baixo e o "voltar" do celular
 * fecham. O foco fica preso na janela (<dialog> com showModal).
 * Sem JavaScript, os links levam às páginas normais (o formulário de sempre).
 */
(function () {
    "use strict";
    const $ = (s, r = document) => r.querySelector(s);
    const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
    const G = () => window.Gestao || {};
    const csrf = () => { const c = document.cookie.split("; ").find(l => l.startsWith("csrftoken=")); return c ? decodeURIComponent(c.split("=")[1]) : ""; };
    const ICONES = () => { const u = $("link[rel=preload][as=image]"); return u ? u.getAttribute("href") : ""; };
    const icone = nome => `<svg class="ic" aria-hidden="true"><use href="${ICONES()}#${nome}"></use></svg>`;

    let dialogo = null, origem = null, comHistorico = false;

    function criar() {
        if (dialogo) return dialogo;
        dialogo = document.createElement("dialog");
        dialogo.className = "janela";
        dialogo.setAttribute("aria-labelledby", "janela-titulo");
        dialogo.innerHTML = `<header class="janela-topo"><span class="janela-alca" aria-hidden="true"></span><h2 id="janela-titulo">…</h2>
            <button type="button" class="btn-icone" data-janela-fechar aria-label="Fechar">${icone("x-lg")}</button></header>
            <div class="janela-corpo" data-janela-corpo></div>`;
        document.body.appendChild(dialogo);
        dialogo.addEventListener("click", e => {
            if (e.target === dialogo || e.target.closest("[data-janela-fechar]")) { e.preventDefault(); fechar(); }
        });
        dialogo.addEventListener("cancel", e => { e.preventDefault(); fechar(); });
        dialogo.addEventListener("submit", enviar);
        arrastarParaFechar(dialogo);
        return dialogo;
    }

    function corpo() { return $("[data-janela-corpo]", criar()); }

    function preparar(raiz) {
        if (G().aplicar) G().aplicar(raiz);
        $$("form", raiz).forEach(f => { f.noValidate = true; });
        $$("[data-ficha-fechar]", raiz).forEach(b => b.setAttribute("data-janela-fechar", ""));
        if (G().ligarStatus) G().ligarStatus(raiz);
        const foco = $("[autofocus], input:not([type=hidden]):not([readonly]), select, textarea", raiz);
        if (foco && window.matchMedia("(min-width: 861px)").matches) setTimeout(() => foco.focus({ preventScroll: true }), 60);
        raiz.dispatchEvent(new CustomEvent("janela:pronta", { bubbles: true }));
    }

    function mostrar(titulo, larga) {
        const d = criar();
        $("#janela-titulo", d).textContent = titulo || "";
        d.classList.toggle("larga", Boolean(larga));
        if (!d.open) {
            origem = document.activeElement;
            d.showModal();
            try { history.pushState({ janela: true }, ""); comHistorico = true; } catch (e) { comHistorico = false; }
        }
    }

    async function abrir({ url, html, titulo, larga } = {}) {
        mostrar(titulo, larga);
        const c = corpo();
        if (html != null) { c.innerHTML = html; preparar(c); return; }
        c.innerHTML = `<div class="janela-carregando"><span class="giro-app" aria-hidden="true"></span>Carregando…</div>`;
        try {
            const r = await fetch(url, { headers: { "X-Janela": "1" }, credentials: "same-origin" });
            if (r.redirected && !r.url.includes(new URL(url, location.href).pathname)) { location.href = r.url; return; }
            if (!r.ok) throw new Error(r.status);
            c.innerHTML = await r.text();
            const t = $("[data-janela-titulo-pagina]", c);
            if (t) $("#janela-titulo", dialogo).textContent = t.dataset.janelaTituloPagina;
            preparar(c);
        } catch (erro) {
            c.innerHTML = `<div class="janela-carregando">Não foi possível abrir agora. <button type="button" class="btn btn-secundario" data-janela-fechar>Fechar</button></div>`;
        }
    }

    function fechar(semHistorico) {
        if (!dialogo || !dialogo.open) return;
        dialogo.close();
        corpo().innerHTML = "";
        if (comHistorico && !semHistorico) { comHistorico = false; history.back(); }
        comHistorico = false;
        if (origem && origem.focus) try { origem.focus({ preventScroll: true }); } catch (e) { /* */ }
    }
    window.addEventListener("popstate", () => { if (dialogo && dialogo.open) { comHistorico = false; fechar(true); } });

    async function atualizar(seletores) {
        const lista = String(seletores || "").split(",").map(s => s.trim()).filter(Boolean);
        if (!lista.length) return;
        try {
            const r = await fetch(location.href, { credentials: "same-origin", headers: { "X-Trecho": "1" } });
            const doc = new DOMParser().parseFromString(await r.text(), "text/html");
            // um pedaço que só agora existe (ex.: o cartão de pagamento ao aprovar) pede a tela inteira
            if (lista.some(sel => $(sel, doc) && !$(sel))) { location.reload(); return; }
            lista.forEach(sel => {
                const novo = $(sel, doc), atual = $(sel);
                if (novo && atual) { atual.replaceWith(novo); novo.classList.add("acabou-de-mudar"); if (G().aplicar) G().aplicar(novo); }
            });
        } catch (e) { location.reload(); }
    }

    async function enviar(e) {
        const form = e.target;
        if (!(form instanceof HTMLFormElement) || form.dataset.janelaNormal !== undefined) return;
        e.preventDefault();
        if (form.dataset.enviando) return;
        // a validação do campo (sistema.js) já parou o envio se havia erro
        const botao = form.querySelector("button[type=submit]");
        form.dataset.enviando = "1";
        if (botao) { botao.disabled = true; botao.dataset.texto = botao.innerHTML; botao.innerHTML = `<span class="giro-app" style="width:16px;height:16px;border-width:2px"></span> Salvando…`; }
        $$("input", form).forEach(i => i._finalizar && i._finalizar());
        try {
            const r = await fetch(form.action || location.href, {
                method: (form.method || "post").toUpperCase(), body: new FormData(form), credentials: "same-origin",
                headers: { "X-Janela": "1", "X-CSRFToken": csrf(), Accept: "application/json, text/html" },
            });
            const tipo = r.headers.get("Content-Type") || "";
            if (tipo.includes("application/json")) {
                const d = await r.json();
                if (!d.ok) { if (G().aviso) G().aviso(d.erro || d.msg || "Não foi salvo.", "erro"); return; }
                fechar();
                if (d.msg && G().aviso) G().aviso(d.msg, "ok");
                if (d.redirect) { location.href = d.redirect; return; }
                const temTrecho = d.atualizar && String(d.atualizar).split(",").some(sel => $(sel.trim()));
                if (temTrecho) atualizar(d.atualizar);
                else if (d.ir) { location.href = d.ir; return; }
                document.dispatchEvent(new CustomEvent("janela:salvo", { detail: d }));
                return;
            }
            const c = corpo();
            c.innerHTML = await r.text();
            preparar(c);
            const erro = $(".com-erro, [aria-invalid=true]", c);
            if (erro) {
                erro.scrollIntoView({ block: "center", behavior: "smooth" });
                const msg = $(".erro-campo", c);
                if (msg && G().aviso) G().aviso(msg.textContent, "erro");
            }
        } catch (erro) {
            if (G().aviso) G().aviso("Sem conexão: nada foi salvo. Tente de novo.", "erro");
        } finally {
            delete form.dataset.enviando;
            if (botao && botao.isConnected) { botao.disabled = false; botao.innerHTML = botao.dataset.texto; }
        }
    }

    function arrastarParaFechar(d) {
        let y0 = null, dy = 0;
        d.addEventListener("touchstart", e => {
            if (!e.target.closest(".janela-topo") || window.matchMedia("(min-width: 861px)").matches) return;
            y0 = e.touches[0].clientY; dy = 0;
        }, { passive: true });
        d.addEventListener("touchmove", e => {
            if (y0 == null) return;
            dy = Math.max(0, e.touches[0].clientY - y0);
            d.style.transform = `translateY(${dy}px)`;
        }, { passive: true });
        d.addEventListener("touchend", () => {
            if (y0 == null) return;
            d.style.transform = "";
            if (dy > 90) fechar();
            y0 = null;
        });
    }

    document.addEventListener("click", e => {
        if (e.defaultPrevented || e.button > 0 || e.ctrlKey || e.metaKey || e.shiftKey) return;
        const local = e.target.closest("[data-janela-local]");
        if (local) {
            e.preventDefault();
            const t = $(local.dataset.janelaLocal);
            abrir({ html: t ? t.innerHTML : "", titulo: local.dataset.janelaTitulo });
            return;
        }
        const el = e.target.closest("[data-janela]");
        if (el) {
            e.preventDefault();
            if (dialogo && dialogo.open && dialogo.contains(el)) { /* troca o conteúdo */ }
            abrir({ url: el.dataset.janela, titulo: el.dataset.janelaTitulo || el.textContent.trim(), larga: el.dataset.janelaLarga !== undefined });
            return;
        }
        if (dialogo && dialogo.open && e.target.closest("[data-janela-fechar]") && !dialogo.contains(e.target)) fechar();
    });
    // os botões de "Criar" que abrem a busca fecham a folha antes
    document.addEventListener("click", e => {
        const b = e.target.closest("[data-abrir-busca][data-janela-fechar]");
        if (b) fechar();
    }, true);

    /* ------------------------------------- listas e filtros sem recarregar
       <nav data-trocar="#lista-clientes"> (chips) e <form method=get
       data-trocar="..."> (busca): busca a tela filtrada e troca só a lista;
       o endereço da barra acompanha (dá para recarregar e compartilhar). A
       paginação dentro de um bloco #lista-... faz o mesmo. */
    async function trocar(url, seletores) {
        const lista = String(seletores).split(",").map(s => s.trim()).filter(Boolean);
        const alvoPrincipal = $(lista[0]);
        if (alvoPrincipal) alvoPrincipal.classList.add("carregando-trecho");
        try {
            const r = await fetch(url, { credentials: "same-origin", headers: { "X-Trecho": "1" } });
            if (!r.ok) throw new Error(r.status);
            const doc = new DOMParser().parseFromString(await r.text(), "text/html");
            lista.forEach(sel => {
                const novo = $(sel, doc), atual = $(sel);
                if (novo && atual) { atual.replaceWith(novo); if (G().aplicar) G().aplicar(novo); }
            });
            history.replaceState(history.state, "", url);
        } catch (e) { location.href = url; }
        finally { const a = $(lista[0]); if (a) a.classList.remove("carregando-trecho"); }
    }
    document.addEventListener("click", e => {
        if (e.defaultPrevented || e.button > 0 || e.ctrlKey || e.metaKey || e.shiftKey) return;
        const a = e.target.closest("a[href]");
        if (!a) return;
        const caixa = a.closest("[data-trocar]");
        let seletores = caixa && caixa.dataset.trocar;
        if (!seletores) {
            const pag = a.closest(".ak-pagination");
            const lista = pag && pag.closest("[id^=lista-]");
            if (lista) seletores = "#" + lista.id;
        }
        if (!seletores) return;
        e.preventDefault();
        trocar(new URL(a.getAttribute("href"), location.href).href, seletores);
    });
    document.addEventListener("submit", e => {
        const form = e.target;
        if (!(form instanceof HTMLFormElement) || (form.method || "get").toLowerCase() !== "get" || !form.dataset.trocar) return;
        e.preventDefault();
        const url = new URL(form.getAttribute("action") || location.pathname, location.href);
        url.search = new URLSearchParams(new FormData(form)).toString();
        trocar(url.href, form.dataset.trocar);
    });

    // o que se refaz depois de mexer num orçamento: serve na lista e na tela dele
    const TELA_ORCAMENTO = "#lista-orcamentos, .ak-pipeline, .conteudo > .cabecalho-pagina, .fases-orcamento, .acoes-orcamento";

    /* --------------------------- mudar o status do orçamento (folha de chips e o
       "Marcar como aprovado" do faseamento, que pede confirmação antes) */
    async function mudarStatus(b) {
        b.disabled = true;
        try {
            const r = await fetch(b.dataset.url, { method: "PUT", credentials: "same-origin",
                headers: { "Content-Type": "application/json", "X-CSRFToken": csrf() }, body: JSON.stringify({ status: b.dataset.mudarStatus }) });
            const d = await r.json();
            if (!d.success) throw new Error(d.erro || "");
            fechar();
            if (G().aviso) G().aviso(d.mensagem || ("Status: " + d.status_display), "ok", d.mensagem ? 5000 : 2800);
            atualizar(TELA_ORCAMENTO);
        } catch (erro) {
            if (G().aviso) G().aviso(erro.message || "Não foi possível mudar o status. Tente de novo.", "erro");
            b.disabled = false;
        }
    }
    document.addEventListener("click", e => {
        const b = e.target.closest("[data-mudar-status]");
        if (b && b.dataset.confirmar === undefined) mudarStatus(b);
    });
    document.addEventListener("confirmado", e => {
        const b = e.target.closest("[data-mudar-status]");
        if (b) mudarStatus(b);
    });

    /* --------------------------- excluir o orçamento (lista, cartão do celular e tela dele)
       <button data-excluir-orcamento="/interno/orcamentos/12/" data-nome="..." data-protegido="aviso"> */
    document.addEventListener("click", async e => {
        const b = e.target.closest("[data-excluir-orcamento]");
        if (!b || !G().confirmar) return;
        e.preventDefault();
        const sim = await G().confirmar({ titulo: `Excluir “${b.dataset.nome || "este orçamento"}”?`,
            texto: b.dataset.protegido || "Ele sai da lista e dos relatórios.", ok: "Excluir", perigo: true });
        if (!sim) return;
        b.disabled = true;
        try {
            const r = await fetch(b.dataset.excluirOrcamento, { method: "DELETE", credentials: "same-origin", headers: { "X-CSRFToken": csrf() } });
            const d = await r.json().catch(() => ({}));
            if (!r.ok || !d.success) throw new Error(d.erro || "");
            fechar();
            if (G().aviso) G().aviso("Orçamento excluído.", "ok");
            const naTelaDele = new URL(b.dataset.excluirOrcamento, location.href).pathname === location.pathname;
            if (naTelaDele || !$("#lista-orcamentos")) { location.href = d.redirect || "/interno/orcamentos/"; return; }
            atualizar(TELA_ORCAMENTO);
        } catch (erro) {
            if (G().aviso) G().aviso(erro.message || "Não foi possível excluir. Tente de novo.", "erro");
            b.disabled = false;
        }
    });

    /* --------------------------- pagamento: atalhos de valor e estorno
       <button data-pg-valor="1500.00"> põe o valor no campo; <button
       data-estornar="/interno/pagamentos/3/estornar/" data-valor="R$ 1.500,00"> tira o lançamento. */
    document.addEventListener("click", e => {
        const b = e.target.closest("[data-pg-valor]");
        if (!b) return;
        e.preventDefault();
        const form = b.closest("form"), campo = form && form.querySelector("[name=valor]");
        if (!campo) return;
        const n = Number(b.dataset.pgValor);
        if (G().definirValor) G().definirValor(campo, n); else campo.value = b.dataset.pgValor;
        campo.dispatchEvent(new Event("input", { bubbles: true }));
        $$("[data-pg-valor]", form).forEach(o => o.setAttribute("aria-pressed", String(o === b)));
        campo.focus();
    });
    document.addEventListener("click", async e => {
        const b = e.target.closest("[data-estornar]");
        if (!b || !G().confirmar) return;
        e.preventDefault();
        const sim = await G().confirmar({ titulo: `Estornar ${b.dataset.valor || "este recebimento"}?`,
            texto: "O lançamento sai do orçamento e o valor volta a faltar. Use quando ele foi registrado por engano.", ok: "Estornar", perigo: true });
        if (!sim) return;
        b.disabled = true;
        try {
            const r = await fetch(b.dataset.estornar, { method: "POST", credentials: "same-origin", headers: { "X-CSRFToken": csrf(), "X-Janela": "1" } });
            const d = await r.json().catch(() => ({}));
            if (!r.ok || !d.ok) throw new Error(d.erro || "");
            fechar();
            if (G().aviso) G().aviso(d.msg || "Recebimento estornado.", "ok");
            atualizar(d.atualizar || TELA_ORCAMENTO);
        } catch (erro) {
            if (G().aviso) G().aviso(erro.message || "Não foi possível estornar. Tente de novo.", "erro");
            b.disabled = false;
        }
    });

    /* --------------------------- atalho: <button data-atalho="[data-gerar-link]"> aperta o botão do cartão */
    document.addEventListener("click", e => {
        const a = e.target.closest("[data-atalho]");
        if (!a) return;
        const alvo = document.querySelector(a.dataset.atalho);
        if (!alvo) return;
        alvo.scrollIntoView({ block: "center", behavior: "smooth" });
        alvo.click();
    });

    /* ------------------------------------------------ navegação rápida
       Pré-carrega a tela ao passar o mouse (ou tocar) num link do menu: quando
       o clique chega, o navegador já tem a página. Só links internos simples. */
    const pedidos = new Set();
    function preCarregar(a) {
        if (!a || !a.href || pedidos.has(a.href) || a.target || a.hasAttribute("download") || a.dataset.janela !== undefined) return;
        const u = new URL(a.href, location.href);
        if (u.origin !== location.origin || u.hash && u.pathname === location.pathname || !/^\/(interno|gestao)?\/?/.test(u.pathname)) return;
        if (navigator.connection && (navigator.connection.saveData || /2g/.test(navigator.connection.effectiveType || ""))) return;
        pedidos.add(a.href);
        const l = document.createElement("link");
        l.rel = "prefetch"; l.href = a.href; l.as = "document";
        document.head.appendChild(l);
    }
    const alvo = e => e.target.closest && e.target.closest(".nav-item, .barra-app a, [data-pre]");
    document.addEventListener("mouseover", e => { const a = alvo(e); if (a) setTimeout(() => a.matches(":hover") && preCarregar(a), 65); });
    document.addEventListener("touchstart", e => preCarregar(alvo(e)), { passive: true });

    /* ------------------------------------------------------------ tema
       "claro" (padrão), "escuro" ou "auto" (segue o aparelho). Guardado no
       aparelho (localStorage "ak-tema"); o <head> aplica antes de desenhar. */
    const escuroDoAparelho = window.matchMedia("(prefers-color-scheme: dark)");
    function temaSalvo() { try { return localStorage.getItem("ak-tema") || "claro"; } catch (e) { return "claro"; } }
    function aplicarTema(tema) {
        const escuro = tema === "escuro" || (tema === "auto" && escuroDoAparelho.matches);
        if (escuro) document.documentElement.setAttribute("data-tema", "escuro");
        else document.documentElement.removeAttribute("data-tema");
        const cor = document.querySelector('meta[name="theme-color"]');
        if (cor) cor.setAttribute("content", escuro ? "#0f1520" : "#c9233c");
        document.querySelectorAll("[data-tema-escolher]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.temaEscolher === tema)));
    }
    document.addEventListener("click", e => {
        const b = e.target.closest("[data-tema-escolher]");
        if (!b) return;
        try { localStorage.setItem("ak-tema", b.dataset.temaEscolher); } catch (erro) { /* sem armazenamento */ }
        aplicarTema(b.dataset.temaEscolher);
        if (G().aviso) G().aviso({ claro: "Tema claro.", escuro: "Tema escuro.", auto: "O tema segue o aparelho." }[b.dataset.temaEscolher], "ok", 2200);
    });
    document.addEventListener("janela:pronta", () => aplicarTema(temaSalvo()));
    if (escuroDoAparelho.addEventListener) escuroDoAparelho.addEventListener("change", () => { if (temaSalvo() === "auto") aplicarTema("auto"); });
    aplicarTema(temaSalvo());

    window.Gestao = Object.assign(window.Gestao || {}, { janela: { abrir, fechar, atualizar }, icone });
    // as fichas antigas (data-ficha) abrem na mesma janela
    if (window.Gestao) window.Gestao.abrirFicha = (url, titulo) => abrir({ url: url + (url.includes("?") ? "&" : "?") + "modal=1", titulo, larga: true });
})();

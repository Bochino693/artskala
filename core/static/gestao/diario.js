/* Diário de bordo: o sino ao vivo (core/diario.py, core/views_diario.py).

   - Pergunta ao servidor (o "pulso") a cada 15 s com a aba à vista e a
     pessoa mexendo, 45 s parada, 60 s com a aba escondida.
   - Chegou aviso novo: o sino chacoalha, toca o som (sintetizado, sem
     arquivo), aparece um cartão com "Ver", o número entra no sino e no
     título da aba. Com a aba escondida e a permissão dada, avisa no aparelho.
   - O som só toca depois do primeiro toque ou tecla na página (regra dos
     navegadores); o que chegar antes fica guardado 90 s e toca no toque.
   - Som e aviso no aparelho ligam e desligam neste aparelho ("ak-som").
   - Com várias abas abertas, o som toca uma vez só.
   - Na lista ou na tela do orçamento que mudou, os blocos se refazem sozinhos
     (menos se tiver janela aberta, campo em edição ou formulário alterado).
*/
(function () {
    "use strict";
    // os scripts da gestão carregam no <head>: o <body> só existe no iniciar()
    let URL_PULSO = "", USUARIO = "", CHAVE_ANUNCIADO = "", CHAVE_SOM = "", tituloBase = document.title;
    const $ = (s, r = document) => r.querySelector(s);
    const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
    const ler = k => { try { return localStorage.getItem(k); } catch (e) { return null; } };
    const guardar = (k, v) => { try { localStorage.setItem(k, v); } catch (e) { /* sem armazenamento */ } };
    const ICONES = () => { const u = $("link[rel=preload][as=image]"); return u ? u.getAttribute("href") : ""; };
    const icone = nome => `<svg class="ic" aria-hidden="true" focusable="false"><use href="${ICONES()}#${nome}"></use></svg>`;

    /* ------------------------------------------------------------ o som */
    // notas (Hz), atraso (s), duração (s). Boa notícia sobe; atenção desce; o resto é um toque leve.
    const SONS = {
        sucesso: [[659.25, 0, 0.26], [830.61, 0.1, 0.26], [987.77, 0.2, 0.3], [1318.51, 0.32, 0.6]],
        alerta: [[880, 0, 0.24], [698.46, 0.19, 0.42]],
        info: [[987.77, 0, 0.14], [1318.51, 0.09, 0.28]],
    };
    let ctx = null, guardado = null, ultimoSom = 0;

    function somLigado() { return ler("ak-som") !== "off"; }

    function voz(c, freq, ini, dur, forca, tipo) {
        const o = c.createOscillator(), g = c.createGain();
        o.type = tipo;
        o.frequency.value = freq;
        g.gain.setValueAtTime(0.0001, ini);
        g.gain.exponentialRampToValueAtTime(Math.max(0.0002, 0.28 * forca), ini + 0.014);
        g.gain.exponentialRampToValueAtTime(0.0001, ini + dur);
        o.connect(g);
        g.connect(c.destination);
        o.start(ini);
        o.stop(ini + dur + 0.05);
    }

    function tocarAgora(tipo) {
        if (!ctx || ctx.state !== "running") return false;
        const t0 = ctx.currentTime + 0.02;
        (SONS[tipo] || SONS.info).forEach(([f, atraso, dur]) => {
            voz(ctx, f, t0 + atraso, dur, 1, "sine");
            voz(ctx, f * 2, t0 + atraso, dur * 0.8, 0.4, "triangle");
        });
        return true;
    }

    function tocar(tipo, forcar) {
        if (!forcar && !somLigado()) return;
        const agora = Date.now();
        if (!forcar && agora - ultimoSom < 1800) return;
        ultimoSom = agora;
        if (tocarAgora(tipo)) return;
        guardado = { tipo, ate: agora + 90000 };
        if (ctx && ctx.state === "suspended") ctx.resume().then(soltarGuardado).catch(() => {});
    }

    function soltarGuardado() {
        if (guardado && Date.now() < guardado.ate && tocarAgora(guardado.tipo)) guardado = null;
        else if (guardado && Date.now() >= guardado.ate) guardado = null;
    }

    // o navegador só deixa tocar depois de um gesto: o primeiro toque liga o som
    function destravar() {
        const A = window.AudioContext || window.webkitAudioContext;
        if (!A) return;
        if (!ctx) { try { ctx = new A(); } catch (e) { return; } }
        if (ctx.state === "suspended") ctx.resume().then(soltarGuardado).catch(() => {});
        else soltarGuardado();
    }
    ["pointerdown", "keydown", "touchend"].forEach(ev => document.addEventListener(ev, destravar, { passive: true, capture: true }));

    /* ---------------------------------------------- som e aviso: botões */
    function podePedirAviso() { return "Notification" in window && Notification.permission === "default"; }

    function pintarControles() {
        const ligado = somLigado();
        $$("[data-som-alternar]").forEach(b => {
            b.setAttribute("aria-pressed", String(ligado));
            b.classList.toggle("desligado", !ligado);
            const r = $("[data-som-rotulo]", b);
            if (r) r.textContent = ligado ? "Som ligado" : "Som desligado";
        });
        $$("[data-notificacao-pedir]").forEach(b => { b.hidden = !podePedirAviso(); });
    }

    /* ------------------------------------------------------------- o sino */
    // CHAVE_ANUNCIADO: o último aviso que este aparelho já viu; CHAVE_SOM: o último que já
    // tocou (uma vez só entre as abas). As duas são por pessoa.
    let conhecido = null;
    let estado = { nao_lidos: 0, urgentes: 0, criticos: 0 };

    function rotulo(d) {
        const partes = [];
        if (d.nao_lidos) partes.push(`${d.nao_lidos} novidade${d.nao_lidos > 1 ? "s" : ""}`);
        if (d.urgentes) partes.push(`${d.urgentes} pede${d.urgentes > 1 ? "m" : ""} você`);
        return "Diário de bordo: " + (partes.length ? partes.join(", ") : "tudo em dia");
    }

    function pintar(d) {
        estado = Object.assign({}, estado, d);
        const n = estado.nao_lidos || 0;
        const texto = n > 99 ? "99+" : String(n);
        $$("[data-sino-num]").forEach(el => { el.hidden = !n; el.textContent = n ? texto : ""; });
        $$("[data-sino]").forEach(b => {
            b.classList.toggle("tem-urgente", estado.urgentes > 0);
            b.classList.toggle("tem-critico", estado.criticos > 0);
            b.setAttribute("aria-label", rotulo(estado));
            b.title = rotulo(estado);
        });
        $$("[data-diario-pendencias]").forEach(el => {
            el.hidden = !estado.urgentes;
            el.textContent = estado.urgentes || "";
            el.classList.toggle("critico", estado.criticos > 0);
        });
        document.title = (n ? `(${texto}) ` : "") + tituloBase;
    }

    function chacoalhar() {
        $$("[data-sino]").forEach(b => { b.classList.remove("chacoalha"); void b.offsetWidth; b.classList.add("chacoalha"); });
    }

    function sumir(el) {
        if (!el.isConnected || el.classList.contains("saindo")) return;
        el.classList.add("saindo");
        setTimeout(() => el.remove(), 260);
    }

    function cartao(a) {
        let caixa = $(".diario-cartoes");
        if (!caixa) {
            caixa = document.createElement("div");
            caixa.className = "diario-cartoes";
            caixa.setAttribute("aria-live", "polite");
            document.body.appendChild(caixa);
        }
        const el = document.createElement("div");
        el.className = "diario-cartao " + (a.nivel || "info");
        el.setAttribute("role", "status");
        el.innerHTML = `<span class="diario-icone">${icone(a.icone || "bell")}</span>
            <div class="diario-miolo"><strong></strong><small></small></div>
            <div class="diario-cartao-acoes">${a.url ? '<a class="btn btn-mini btn-primario" href="">Ver</a>' : ""}
            <button type="button" class="btn-icone" aria-label="Fechar">${icone("x-lg")}</button></div>`;
        $("strong", el).textContent = a.titulo;
        $("small", el).textContent = a.texto || "";
        if (a.url) $("a", el).href = a.url;
        $("button", el).addEventListener("click", () => sumir(el));
        caixa.appendChild(el);
        while (caixa.children.length > 3) caixa.firstElementChild.remove();
        setTimeout(() => sumir(el), a.nivel === "sucesso" ? 16000 : 11000);
    }

    function notificar(a) {
        if (!("Notification" in window) || Notification.permission !== "granted" || !document.hidden) return;
        // com o aviso no celular ligado neste aparelho, quem avisa é o push (sem repetir)
        if (window.Gestao && Gestao.aparelho && Gestao.aparelho.ligado()) return;
        try {
            const marca = $("link[rel=apple-touch-icon]");
            const n = new Notification(a.titulo, { body: a.texto || "", tag: "ak-diario-" + a.id, icon: marca ? marca.href : undefined });
            n.onclick = () => { window.focus(); if (a.url) location.href = a.url; n.close(); };
        } catch (e) { /* no Android o aviso do aparelho pede app instalado: ficam o som e o cartão */ }
    }

    const TELA_ORCAMENTO = "#lista-orcamentos, .ak-pipeline, .conteudo > .cabecalho-pagina, .fases-orcamento, .acoes-orcamento";

    function refazerTela(avisos) {
        const J = window.Gestao && window.Gestao.janela;
        if (!J || !J.atualizar) return;
        if ($("dialog[open]") || $$("form[data-alterado]").length) return;
        const foco = document.activeElement;
        if (foco && foco.matches && foco.matches("input, textarea, select, [contenteditable=true]")) return;
        const m = location.pathname.match(/\/orcamentos\/(\d+)\/?$/);
        if (m && avisos.some(a => String(a.orcamento) === m[1])) J.atualizar(TELA_ORCAMENTO);
        else if ($("#lista-orcamentos") && avisos.some(a => a.orcamento)) J.atualizar("#lista-orcamentos, .ak-pipeline");
        else if ($(".diario-grade")) J.atualizar(".diario-grade");
    }

    /* --------------------------------------- o cliente lendo, ao vivo */
    // d.ao_vivo: quem está com a proposta ou o contrato aberto agora (core/ao_vivo.py)
    let aoVivo = [], timerAcomp = null, acompEmVoo = false;
    const esc = t => String(t == null ? "" : t).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

    function detalhe(v) {
        return [v.referencia, `${v.progresso}% lido`, v.trecho, v.tempo, v.aparelho].filter(Boolean).join(" · ");
    }

    function pintarAoVivo(lista) {
        aoVivo = Array.isArray(lista) ? lista : [];
        const n = aoVivo.length;
        $$("[data-ao-vivo-pilula]").forEach(p => {
            if (!p.dataset.padrao) p.dataset.padrao = p.getAttribute("href") || "";
            p.hidden = !n;
            if (!n) return;
            const um = n === 1 ? aoVivo[0] : null;
            const texto = um ? `${um.frase.replace(/ está /, " ")} · ${um.progresso}%` : `${n} clientes agora`;
            const t = $("[data-ao-vivo-texto]", p);
            if (t) t.textContent = p.classList.contains("compacta") ? String(n) : texto;
            p.title = aoVivo.map(v => `${v.frase} (${detalhe(v)})`).join("\n");
            p.setAttribute("aria-label", "Ao vivo: " + aoVivo.map(v => v.frase).join("; "));
            p.href = um ? um.url : p.dataset.padrao;
            p.classList.toggle("preenchendo", aoVivo.some(v => v.estado === "preenchendo"));
        });
        $$("[data-ao-vivo-lista]").forEach(caixa => {
            caixa.hidden = !n;
            caixa.innerHTML = n ? `<div class="ao-vivo-cabeca"><i class="ponto-vivo" aria-hidden="true"></i>Agora</div>` + aoVivo.map(v => `
                <a class="ao-vivo-item${v.estado === "preenchendo" ? " preenchendo" : ""}${v.estado === "parado" || v.estado === "oculto" ? " parado" : ""}" href="${esc(v.url)}">
                    <span class="diario-icone">${icone(v.tipo === "proposta" ? "file-earmark-text" : "pen")}</span>
                    <span class="ao-vivo-miolo"><strong>${esc(v.frase)}</strong><small>${esc(detalhe(v))}</small>
                    <span class="acomp-barra"><span style="width:${Number(v.progresso) || 0}%"></span></span></span>
                </a>`).join("") : "";
        });
        // um ponto na linha da lista de orçamentos
        const porOrc = {};
        aoVivo.forEach(v => { if (!porOrc[v.orcamento]) porOrc[v.orcamento] = v; });
        $$("[data-orcamento-linha]").forEach(linha => {
            const v = porOrc[linha.dataset.orcamentoLinha];
            linha.classList.toggle("ao-vivo", !!v);
            let selo = $(".ao-vivo-selo", linha);
            if (v && !selo) {
                const onde = $(".linha-titulo, .mobile-card-titulo", linha);
                if (!onde) return;
                selo = document.createElement("span");
                selo.className = "ao-vivo-selo";
                onde.insertAdjacentElement("afterend", selo);
            }
            if (selo && !v) { selo.remove(); return; }
            if (selo) {
                const pct = Number(v.progresso) || 0;
                const verbo = v.estado === "preenchendo" ? (v.tipo === "proposta" ? "respondendo" : "assinando") : pct ? "lendo" : "abriu";
                selo.innerHTML = `<i class="ponto-vivo" aria-hidden="true"></i>${verbo} ${pct ? pct + "%" : "agora"}`;
                selo.title = v.frase;
            }
        });
        // a tela do orçamento que está sendo lido se atualiza sozinha
        const card = $("#acompanhamento[data-acompanhamento]");
        if (card) {
            const m = location.pathname.match(/\/orcamentos\/(\d+)\/?$/);
            const lendoEste = m && aoVivo.some(v => String(v.orcamento) === m[1]);
            if (lendoEste || card.dataset.vivo === "1") agendarAcomp(lendoEste && card.dataset.vivo !== "1" ? 150 : null);
        }
    }

    function agendarAcomp(ms) {
        clearTimeout(timerAcomp);
        const card = $("#acompanhamento[data-acompanhamento]");
        if (!card) return;
        const vivo = card.dataset.vivo === "1";
        timerAcomp = setTimeout(atualizarAcomp, ms != null ? ms : (document.hidden ? 60000 : vivo ? 5000 : 20000));
    }

    async function atualizarAcomp() {
        const card = $("#acompanhamento[data-acompanhamento]");
        if (!card || acompEmVoo) return;
        if (document.hidden) { agendarAcomp(); return; }
        acompEmVoo = true;
        try {
            const r = await fetch(card.dataset.acompanhamento, { credentials: "same-origin", cache: "no-store" });
            if (r.ok) {
                const doc = new DOMParser().parseFromString(await r.text(), "text/html");
                const novo = $("#acompanhamento", doc);
                const atual = $("#acompanhamento");
                if (novo && atual) {
                    const aberto = $("details[open]", atual);
                    if (aberto) { const d = $("details", novo); if (d) d.open = true; }
                    atual.replaceWith(novo);
                }
            }
        } catch (e) { /* tenta de novo no próximo */ }
        finally {
            acompEmVoo = false;
            agendarAcomp();
        }
    }

    function receber(d) {
        conhecido = d.ultimo;
        pintarAoVivo(d.ao_vivo || []);
        const novos = d.novos || [];
        const recentes = novos.filter(a => a.recente);
        if (novos.length) chacoalhar();
        if (recentes.length) {
            if (!document.hidden) recentes.slice(-3).forEach(cartao);
            const maior = Math.max.apply(null, recentes.map(a => a.id));
            if (Number(ler(CHAVE_SOM) || 0) < maior) {
                guardar(CHAVE_SOM, String(maior));
                const nivel = recentes.some(a => a.nivel === "sucesso") ? "sucesso"
                    : recentes.some(a => a.nivel === "alerta") ? "alerta" : "info";
                tocar(nivel);
                recentes.slice(-3).forEach(notificar);
            }
            refazerTela(recentes);
        }
        if (Number(ler(CHAVE_ANUNCIADO) || 0) < d.ultimo) guardar(CHAVE_ANUNCIADO, String(d.ultimo));
        pintar(d);
    }

    /* --------------------------------------------------------- o pulso */
    let timer = null, falhas = 0, ativoEm = Date.now(), parado = false, emVoo = false;

    function intervalo() {
        if (document.hidden) return 60000;
        if (aoVivo.length) return 5000;          // alguém lendo agora: acompanha de perto
        return Date.now() - ativoEm > 75000 ? 45000 : 15000;
    }

    function agendar(ms) {
        clearTimeout(timer);
        if (!parado && URL_PULSO) timer = setTimeout(perguntar, ms == null ? intervalo() : ms);
    }

    async function perguntar() {
        if (emVoo || parado || !URL_PULSO) return;
        emVoo = true;
        const desde = conhecido != null ? conhecido : ler(CHAVE_ANUNCIADO);
        const url = URL_PULSO + (desde != null && desde !== "" ? "?desde=" + encodeURIComponent(desde) : "");
        const ctrl = "AbortController" in window ? new AbortController() : null;
        const corte = ctrl ? setTimeout(() => ctrl.abort(), 12000) : null;
        try {
            const r = await fetch(url, { credentials: "same-origin", cache: "no-store",
                headers: { Accept: "application/json" }, signal: ctrl ? ctrl.signal : undefined });
            if (r.status === 401 || r.status === 403) { parado = true; return; }
            if (!r.ok) throw new Error(String(r.status));
            const d = await r.json();
            falhas = 0;
            receber(d);
        } catch (e) {
            falhas += 1;
        } finally {
            emVoo = false;
            if (corte) clearTimeout(corte);
            agendar(falhas ? Math.min(60000, 5000 * Math.pow(2, falhas)) : null);
        }
    }

    ["pointerdown", "keydown", "scroll", "touchstart"].forEach(ev => window.addEventListener(ev, () => {
        const estavaParado = Date.now() - ativoEm > 75000;
        ativoEm = Date.now();
        if (estavaParado) agendar(300);
    }, { passive: true }));
    document.addEventListener("visibilitychange", () => { if (!document.hidden) agendar(250); });
    window.addEventListener("online", () => agendar(250));
    document.addEventListener("janela:salvo", () => agendar(1500));
    document.addEventListener("janela:pronta", () => { pintarControles(); pintarAoVivo(aoVivo); });

    /* ------------------------------------------------- cliques do diário */
    document.addEventListener("click", e => {
        const aba = e.target.closest("[data-diario-aba]");
        if (aba) {
            const raiz = aba.closest(".diario-janela") || document;
            $$("[data-diario-aba]", raiz).forEach(b => b.setAttribute("aria-selected", String(b === aba)));
            $$("[data-diario-secao]", raiz).forEach(s => { s.hidden = s.dataset.diarioSecao !== aba.dataset.diarioAba; });
            return;
        }
        if (e.target.closest("[data-sino]")) pintar({ nao_lidos: 0 });    // abrir o sino já marca como lido

        const alternar = e.target.closest("[data-som-alternar]");
        if (alternar) {
            const ligar = !somLigado();
            guardar("ak-som", ligar ? "on" : "off");
            pintarControles();
            if (ligar) tocar("info", true);
            if (window.Gestao && Gestao.aviso) Gestao.aviso(ligar ? "Som ligado neste aparelho." : "Som desligado neste aparelho.", "ok", 2500);
            return;
        }
        if (e.target.closest("[data-som-testar]")) { tocar("sucesso", true); return; }

        const pedir = e.target.closest("[data-notificacao-pedir]");
        if (pedir && "Notification" in window) {
            Notification.requestPermission().then(p => {
                pintarControles();
                if (window.Gestao && Gestao.aviso) Gestao.aviso(p === "granted"
                    ? "Pronto: com a aba escondida, o aviso aparece no aparelho."
                    : "Sem permissão: os avisos ficam no sino e no som.", p === "granted" ? "ok" : "erro", 4000);
            }).catch(() => {});
            return;
        }

        const mais = e.target.closest("[data-diario-mais]");
        if (mais) {
            e.preventDefault();
            mais.disabled = true;
            fetch(mais.dataset.diarioMais, { credentials: "same-origin", headers: { "X-Mais": "1" } })
                .then(r => r.text())
                .then(html => {
                    const doc = new DOMParser().parseFromString(html, "text/html");
                    const lista = $("[data-diario-linha]");
                    $$("[data-diario-linha] > li", doc).forEach(li => lista.appendChild(li));
                    const outro = $("[data-diario-mais]", doc);
                    if (outro) mais.replaceWith(outro); else mais.remove();
                })
                .catch(() => { mais.disabled = false; });
            return;
        }

        // um link do painel do sino leva a outro lugar: a janela fecha antes
        const link = e.target.closest(".diario-janela a[href]:not([data-janela])");
        if (link && window.Gestao && Gestao.janela && !(e.ctrlKey || e.metaKey || e.shiftKey)) Gestao.janela.fechar(true);
    });

    function iniciar() {
        const corpo = document.body;
        URL_PULSO = (corpo && corpo.dataset.diarioPulso) || "";
        USUARIO = (corpo && corpo.dataset.diarioUsuario) || "";
        CHAVE_ANUNCIADO = "ak-diario-anunciado-" + USUARIO;
        CHAVE_SOM = "ak-diario-som-" + USUARIO;
        tituloBase = document.title.replace(/^\(\d+\+?\)\s*/, "");
        window.Gestao = Object.assign(window.Gestao || {}, { diario: { tocar, perguntar: () => agendar(0), estado: () => estado } });
        pintarControles();
        agendar(700);
        const card = $("#acompanhamento[data-acompanhamento]");
        if (card) agendarAcomp();
    }
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", iniciar); else iniciar();
})();

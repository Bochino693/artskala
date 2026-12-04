/* Aviso no celular: o diário de bordo tocando no telefone com o sistema
   fechado (core/push.py, core/views_push.py).

   - Registra o service worker da gestão (/interno/sw.js), que recebe o aviso
     cifrado e mostra a notificação; o toque abre o orçamento certo.
   - O botão "Avisar no meu celular" pede a permissão, inscreve ESTE aparelho
     e guarda a inscrição no servidor (presa a quem está logado). Tocar de
     novo desliga só neste aparelho. "Testar no celular" manda um aviso.
   - iPhone: a Apple só entrega com a gestão adicionada à Tela de Início; o
     botão explica o caminho em vez de não fazer nada.
   - Se a chave do servidor mudar ou a inscrição sumir do banco, o aparelho
     se inscreve de novo sozinho na próxima vez que a gestão abrir.
   - Com o aviso ligado, a gestão aberta pergunta o pulso na hora em que o
     celular recebe (o sino e o som chegam junto).
*/
(function () {
    "use strict";
    let URL_APARELHO = "", URL_SW = "", BASE = "/";
    let chaveServidor = "", inscricao = null, nivel = "importante", suportado = false, ocupado = false, iniciado = false;
    let explicacao = "";        // o recado que fica embaixo do botão (iPhone sem a Tela de Início)
    const $ = (s, r = document) => r.querySelector(s);
    const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
    const csrf = () => { const c = document.cookie.split("; ").find(l => l.startsWith("csrftoken=")); return c ? decodeURIComponent(c.split("=")[1]) : ""; };
    const avisar = (texto, tipo, ms) => { if (window.Gestao && Gestao.aviso) Gestao.aviso(texto, tipo || "ok", ms || 4500); };

    const ehApple = () => /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
    const instalado = () => (window.matchMedia && window.matchMedia("(display-mode: standalone)").matches) || navigator.standalone === true;
    const temSuporte = () => "serviceWorker" in navigator && "PushManager" in window && "Notification" in window && window.isSecureContext;

    function bytesDaChave(base64) {
        const normal = (base64 + "===".slice((base64.length + 3) % 4)).replace(/-/g, "+").replace(/_/g, "/");
        const cru = atob(normal);
        const saida = new Uint8Array(cru.length);
        for (let i = 0; i < cru.length; i += 1) saida[i] = cru.charCodeAt(i);
        return saida;
    }

    function emTexto(buffer) {
        if (!buffer) return "";
        const bytes = new Uint8Array(buffer);
        let texto = "";
        for (let i = 0; i < bytes.length; i += 1) texto += String.fromCharCode(bytes[i]);
        return btoa(texto).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
    }

    function descricao() {
        const ua = navigator.userAgent;
        const aparelho = /iPhone/.test(ua) ? "iPhone" : /iPad/.test(ua) ? "iPad" : /Android/.test(ua) ? "Android"
            : /Windows/.test(ua) ? "Windows" : /Mac/.test(ua) ? "Mac" : /Linux/.test(ua) ? "Linux" : "Aparelho";
        const nav = /SamsungBrowser/.test(ua) ? "Samsung" : /Edg\//.test(ua) ? "Edge" : /Firefox|FxiOS/.test(ua) ? "Firefox"
            : /Chrome|CriOS/.test(ua) ? "Chrome" : /Safari/.test(ua) ? "Safari" : "navegador";
        return `${aparelho} · ${nav}${instalado() ? " (app)" : ""}`;
    }

    async function pedir(metodo, dados) {
        const opcoes = { method: metodo, credentials: "same-origin", cache: "no-store", headers: { Accept: "application/json" } };
        let url = URL_APARELHO;
        if (metodo === "GET") {
            if (dados && dados.endpoint) url += "?endpoint=" + encodeURIComponent(dados.endpoint);
        } else {
            opcoes.headers["Content-Type"] = "application/json";
            opcoes.headers["X-CSRFToken"] = csrf();
            opcoes.body = JSON.stringify(dados || {});
        }
        const r = await fetch(url, opcoes);
        let corpo = {};
        try { corpo = await r.json(); } catch (e) { /* sem corpo */ }
        if (!r.ok) throw new Error(corpo.msg || String(r.status));
        return corpo;
    }

    function prontoOuNada(ms) {
        return Promise.race([navigator.serviceWorker.ready, new Promise(res => setTimeout(() => res(null), ms || 6000))]);
    }

    /* ------------------------------------------------------------ a tela */
    function nota(caixa, texto) {
        const n = $("[data-push-nota]", caixa);
        if (!n) return;
        n.textContent = texto || "";
        n.hidden = !texto;
    }

    function pintar() {
        $$("[data-push]").forEach(caixa => {
            const botao = $("[data-push-alternar]", caixa);
            const rotulo = $("[data-push-rotulo]", caixa);
            const testar = $("[data-push-testar]", caixa);
            const caixaNivel = $("[data-push-nivel-caixa]", caixa);
            const marcar = $("[data-push-nivel]", caixa);
            if (!URL_APARELHO || !botao) { caixa.hidden = true; return; }
            const appleSemApp = ehApple() && !instalado();
            if (!suportado && !appleSemApp) { caixa.hidden = true; return; }
            caixa.hidden = false;
            const ligado = !!inscricao;
            botao.setAttribute("aria-pressed", String(ligado));
            botao.classList.toggle("ligado", ligado);
            botao.disabled = ocupado;
            if (rotulo) rotulo.textContent = ligado ? "Celular avisando" : "Avisar no meu celular";
            botao.title = ligado ? "Este aparelho recebe os avisos mesmo com o sistema fechado. Toque para desligar."
                : "Receber os avisos do diário neste aparelho, mesmo com o sistema fechado";
            if (testar) testar.hidden = !ligado;
            if (caixaNivel) caixaNivel.hidden = !ligado;
            if (marcar) marcar.checked = nivel === "tudo";
            if (suportado && Notification.permission === "denied" && !ligado) {
                nota(caixa, "Os avisos deste site estão bloqueados no navegador. Libere em Configurações do site → Notificações e toque de novo.");
            } else {
                nota(caixa, ligado ? "" : explicacao);
            }
        });
        // com o push ligado, o aviso "da aba escondida" fica redundante
        $$("[data-notificacao-pedir]").forEach(b => { if (suportado) b.hidden = true; });
    }

    function explicarIphone() {
        explicacao = "No iPhone o aviso só chega com a gestão na Tela de Início: toque em Compartilhar, "
            + "depois em “Adicionar à Tela de Início”. Abra o ArtSkala pelo ícone e toque aqui de novo.";
        avisar("Adicione a gestão à Tela de Início para receber avisos no iPhone.", "info", 6000);
    }

    /* ------------------------------------------------------------- ações */
    async function inscrever(registro) {
        if (!chaveServidor) chaveServidor = (await pedir("GET")).chave || "";
        if (!chaveServidor) throw new Error("O servidor não deu a chave do aviso.");
        // sem resposta do serviço do fabricante em 25 s, desiste (o botão não fica travado)
        const nova = await Promise.race([
            registro.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: bytesDaChave(chaveServidor) }),
            new Promise((_, falhar) => setTimeout(() => falhar(new Error("push service: sem resposta")), 25000)),
        ]);
        const d = await pedir("POST", {
            endpoint: nova.endpoint, p256dh: emTexto(nova.getKey("p256dh")), auth: emTexto(nova.getKey("auth")),
            chave: chaveServidor, aparelho: descricao(), nivel,
        });
        inscricao = nova;
        nivel = d.nivel || nivel;
        return d;
    }

    async function ligar() {
        if (ehApple() && !instalado()) { explicarIphone(); return; }
        if (!suportado) { avisar("Este navegador não recebe avisos. Use o Chrome no Android ou o app no iPhone.", "erro"); return; }
        const permissao = await Notification.requestPermission();
        if (permissao !== "granted") {
            avisar(permissao === "denied" ? "O navegador bloqueou os avisos deste site. Libere nas configurações do site."
                : "Sem permissão: os avisos ficam no sino e no som.", "erro", 6000);
            return;
        }
        const registro = await prontoOuNada(8000);
        if (!registro) throw new Error("O serviço de avisos não carregou. Recarregue a página e tente de novo.");
        await inscrever(registro);
        avisar("Pronto! Este aparelho vai tocar quando o cliente abrir, ler, aprovar ou assinar. Toque em “Testar no celular”.", "ok", 7000);
    }

    async function desligar() {
        const atual = inscricao;
        if (!atual) return;
        try { await pedir("POST", { acao: "cancelar", endpoint: atual.endpoint }); } catch (e) { /* desliga no aparelho mesmo assim */ }
        try { await atual.unsubscribe(); } catch (e) { /* já não existia */ }
        inscricao = null;
        avisar("Aviso no celular desligado neste aparelho.", "ok", 3500);
    }

    function traduzir(e) {
        const msg = String((e && (e.message || e.name)) || "");
        if (/incognito|anônim|private/i.test(msg) || /permission denied/i.test(msg))
            return "Este navegador não deixou ligar o aviso (janela anônima ou permissão bloqueada). Abra a gestão numa janela normal e tente de novo.";
        if (/push service|registration failed|AbortError/i.test(msg))
            return "O serviço de avisos do navegador não respondeu. Confira a internet e tente de novo em alguns minutos.";
        if (/NotSupported|not supported/i.test(msg))
            return "Este navegador não recebe avisos. Use o Chrome no Android ou a gestão na Tela de Início do iPhone.";
        return msg && msg.length < 160 ? msg : "Não consegui ligar o aviso neste aparelho. Tente de novo.";
    }

    async function alternar() {
        if (ocupado) return;
        ocupado = true;
        pintar();
        try {
            if (inscricao) await desligar(); else await ligar();
        } catch (e) {
            avisar(traduzir(e), "erro", 8000);
        } finally {
            ocupado = false;
            pintar();
        }
    }

    async function testar(botao) {
        botao.disabled = true;
        try {
            const d = await pedir("POST", { acao: "testar" });
            avisar(d.msg || "Aviso de teste enviado.", "ok", 5000);
        } catch (e) {
            avisar(e.message || "O teste não saiu.", "erro", 5000);
        } finally {
            setTimeout(() => { botao.disabled = false; }, 2500);
        }
    }

    async function trocarNivel(marcar) {
        if (!inscricao) return;
        nivel = marcar.checked ? "tudo" : "importante";
        try {
            await pedir("POST", { acao: "nivel", endpoint: inscricao.endpoint, nivel });
            avisar(nivel === "tudo" ? "O celular avisa tudo, inclusive o que a equipe faz." : "O celular avisa o que vem do cliente, os prazos e os pagamentos.", "ok", 3500);
        } catch (e) {
            avisar("Não consegui salvar a escolha.", "erro");
        }
    }

    document.addEventListener("click", e => {
        const b = e.target.closest("[data-push-alternar]");
        if (b) { e.preventDefault(); alternar(); return; }
        const t = e.target.closest("[data-push-testar]");
        if (t) { e.preventDefault(); testar(t); }
    });
    document.addEventListener("change", e => {
        if (e.target.matches && e.target.matches("[data-push-nivel]")) trocarNivel(e.target);
    });
    document.addEventListener("janela:pronta", pintar);

    /* ------------------------------------------------------------ início */
    async function conferir() {
        // a inscrição deste aparelho ainda vale? (chave igual, servidor sabe dela)
        const registro = await prontoOuNada(6000);
        if (!registro) return;
        inscricao = await registro.pushManager.getSubscription();
        pintar();
        if (!inscricao) return;
        const d = await pedir("GET", { endpoint: inscricao.endpoint });
        chaveServidor = d.chave || "";
        nivel = d.nivel || nivel;
        const chaveDele = inscricao.options && inscricao.options.applicationServerKey ? emTexto(inscricao.options.applicationServerKey) : "";
        if (chaveServidor && chaveDele && chaveDele !== chaveServidor) {
            // a chave do servidor mudou: inscreve de novo com a nova
            try { await inscricao.unsubscribe(); } catch (e) { /* segue */ }
            inscricao = null;
            if (Notification.permission === "granted") await inscrever(registro);
        } else if (!d.conhecido) {
            // o servidor perdeu (ou trocou de dono): guarda de novo
            await pedir("POST", { endpoint: inscricao.endpoint, p256dh: emTexto(inscricao.getKey("p256dh")),
                auth: emTexto(inscricao.getKey("auth")), chave: chaveServidor, aparelho: descricao(), nivel });
        }
        pintar();
    }

    function iniciar() {
        if (iniciado) return;
        iniciado = true;
        const corpo = document.body;
        URL_APARELHO = (corpo && corpo.dataset.aparelho) || "";
        URL_SW = (corpo && corpo.dataset.sw) || "";
        BASE = (corpo && corpo.dataset.appBase) || "/";
        suportado = temSuporte();
        window.Gestao = Object.assign(window.Gestao || {}, { aparelho: { ligado: () => !!inscricao, descricao } });
        if (!URL_SW || !("serviceWorker" in navigator) || !window.isSecureContext) { pintar(); return; }
        navigator.serviceWorker.register(URL_SW, { scope: BASE }).catch(() => {});
        navigator.serviceWorker.addEventListener("message", e => {
            // o celular recebeu um aviso: a gestão aberta pergunta o pulso na hora
            if (e.data && e.data.tipo === "ak-push" && window.Gestao && Gestao.diario) Gestao.diario.perguntar();
        });
        pintar();
        if (suportado && URL_APARELHO) conferir().catch(() => pintar());
    }
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", iniciar); else iniciar();
})();

/* Quadro "Proposta para o cliente": WhatsApp, e-mail ou copiar o link.
   O link abre na hora (o navegador não bloqueia) e o envio é registrado no
   servidor em paralelo (rascunho -> enviado). */
(function () {
    "use strict";
    const quadro = document.getElementById("envio-proposta");
    if (!quadro) return;
    const csrf = () => { const c = document.cookie.split("; ").find(l => l.startsWith("csrftoken=")); return c ? decodeURIComponent(c.split("=")[1]) : ""; };

    function registrar(canal) {
        return fetch(quadro.dataset.urlEnviar, { method: "POST", headers: { "X-CSRFToken": csrf(), Accept: "application/json" }, body: new URLSearchParams({ canal }), credentials: "same-origin", keepalive: true })
            .then(r => r.json())
            .then(d => {
                if (!d.ok) { Gestao.aviso(d.erro || "Não deu para registrar o envio.", "erro"); return; }
                if (d.mudou && d.status === "ENVIADO") Gestao.aviso("Proposta marcada como Enviada.", "ok", 3000);
            })
            .catch(() => Gestao.aviso("Sem conexão: o envio não foi registrado. Tente de novo.", "erro"));
    }

    async function copiar(texto) {
        try { await navigator.clipboard.writeText(texto); return true; } catch (erro) {
            const campo = quadro.querySelector("[data-link-campo]");
            if (!campo) return false;
            campo.select();
            try { return document.execCommand("copy"); } catch (e) { return false; }
        }
    }

    quadro.addEventListener("click", async e => {
        const el = e.target.closest("[data-enviar-canal]");
        if (!el) return;
        const canal = el.dataset.enviarCanal;
        if (canal === "copiar") {
            e.preventDefault();
            const ok = await copiar(el.dataset.link);
            Gestao.aviso(ok ? "Link copiado. Cole na conversa com o cliente." : "Não deu para copiar: segure no link e copie.", ok ? "ok" : "erro", 3200);
        }
        registrar(canal);
    });
    const campo = quadro.querySelector("[data-link-campo]");
    if (campo) campo.addEventListener("focus", () => campo.select());
})();

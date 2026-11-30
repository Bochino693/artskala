/* Cartão do contrato: gerar o link de 24 h (QR + link + WhatsApp) e copiar links. */
(function () {
    "use strict";
    const csrf = () => { const c = document.cookie.split("; ").find(l => l.startsWith("csrftoken=")); return c ? decodeURIComponent(c.split("=")[1]) : ""; };
    async function copiar(texto) {
        try { await navigator.clipboard.writeText(texto); return true; } catch (e) { return false; }
    }
    document.addEventListener("click", async e => {
        const copia = e.target.closest("[data-copiar]");
        if (copia) {
            const ok = await copiar(copia.dataset.copiar);
            Gestao.aviso(ok ? "Link copiado." : "Não deu para copiar: " + copia.dataset.copiar, ok ? "ok" : "erro", 4000);
            return;
        }
        const caixa = e.target.closest("[data-contrato-link]");
        if (!caixa) return;
        if (e.target.closest("[data-copiar-link]")) {
            const ok = await copiar(caixa.querySelector("[data-qr-link]").value);
            Gestao.aviso(ok ? "Link copiado. Cole na conversa com o cliente." : "Não deu para copiar: segure no link e copie.", ok ? "ok" : "erro", 3200);
            return;
        }
        const botao = e.target.closest("[data-gerar-link]");
        if (!botao) return;
        botao.disabled = true;
        try {
            const r = await fetch(caixa.dataset.url, { method: "POST", headers: { "X-CSRFToken": csrf(), Accept: "application/json" }, credentials: "same-origin" });
            const d = await r.json();
            if (!d.ok) { Gestao.aviso(d.erro || "Não deu para gerar o link.", "erro"); return; }
            caixa.querySelector("[data-qr]").innerHTML = d.qr;       // SVG gerado no servidor
            caixa.querySelector("[data-qr-link]").value = d.link;
            caixa.querySelector("[data-qr-whatsapp]").href = d.whatsapp;
            caixa.querySelector("[data-qr-expira]").textContent = "Vale até " + d.expira + " (24 horas). Link nº " + d.links_gerados + ".";
            caixa.querySelector("[data-qr-caixa]").hidden = false;
            botao.textContent = "Gerar outro link";
            Gestao.aviso("Link de assinatura pronto.", "ok", 2600);
        } catch (erro) {
            Gestao.aviso("Sem conexão: tente de novo.", "erro");
        } finally {
            botao.disabled = false;
        }
    });
})();

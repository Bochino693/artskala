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
        const naJanela = e.target.closest(".qr-janela");
        if (naJanela && e.target.closest("[data-copiar-link]")) {
            const ok = await copiar(naJanela.querySelector("[data-qr-link]").value);
            Gestao.aviso(ok ? "Link copiado. Cole na conversa com o cliente." : "Não deu para copiar: segure no link e copie.", ok ? "ok" : "erro", 3200);
            return;
        }
        const bt = e.target.closest("[data-link-testemunha]");
        if (bt) {
            bt.disabled = true;
            try {
                const r = await fetch(bt.dataset.linkTestemunha, { method: "POST", headers: { "X-CSRFToken": csrf(), Accept: "application/json" }, credentials: "same-origin" });
                const d = await r.json();
                if (!d.ok) { Gestao.aviso(d.erro || "Não deu para gerar o link.", "erro"); return; }
                const html = `<div class="qr-janela"><div class="qr-cartao"><div class="qr">${d.qr}</div><div class="qr-lado">
                    <strong>Testemunha ${d.ordem}: aponte a câmera ou mande o link</strong><small>Vale 24 horas. Só a pessoa indicada consegue assinar (nome e CPF conferidos).</small>
                    <div class="link-copiar"><input type="text" readonly data-qr-link aria-label="Link da testemunha"><button type="button" class="btn btn-secundario btn-mini" data-copiar-link>Copiar</button></div>
                    <a class="btn btn-whats" target="_blank" rel="noopener" data-qr-whatsapp>Mandar por WhatsApp</a></div></div></div>`;
                Gestao.janela.abrir({ html, titulo: "Link da testemunha " + d.ordem });
                const j = document.querySelector("dialog.janela");
                j.querySelector("[data-qr-link]").value = d.link;
                j.querySelector("[data-qr-whatsapp]").href = d.whatsapp;
            } catch (erro) { Gestao.aviso("Sem conexão: tente de novo.", "erro"); }
            finally { bt.disabled = false; }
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
            botao.lastChild.textContent = "Gerar outro link";
            // no app, o QR abre numa janela (folha de baixo no celular)
            if (Gestao.janela) {
                const html = `<div class="qr-janela">${caixa.querySelector("[data-qr-caixa]").outerHTML.replace(" hidden", "")}</div>`;
                Gestao.janela.abrir({ html, titulo: "Link de assinatura (24 h)" });
                const aberto = document.querySelector("dialog.janela [data-qr-link]");
                if (aberto) aberto.value = d.link;
                caixa.querySelector("[data-qr-caixa]").hidden = true;
            }
            Gestao.aviso("Link de assinatura pronto.", "ok", 2600);
        } catch (erro) {
            Gestao.aviso("Sem conexão: tente de novo.", "erro");
        } finally {
            botao.disabled = false;
        }
    });
})();

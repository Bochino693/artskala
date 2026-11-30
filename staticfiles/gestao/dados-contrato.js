/* Dados do contrato: enviar a foto da assinatura do representante.
   Escolher -> o servidor trata e mostra a prévia (nada gravado) -> Salvar.
   Foto grande é reduzida aqui antes de enviar (limite de envio da Vercel). */
(function () {
    "use strict";
    const caixa = document.getElementById("assinatura-representante");
    if (!caixa) return;
    const q = s => caixa.querySelector(s);
    const arquivo = q("[data-arquivo]");
    const img = q("[data-previa-img]");
    const vazia = q("[data-previa-vazia]");
    const original = img && !img.hidden ? img.src : "";
    let escolhido = null;
    const csrf = () => { const c = document.cookie.split("; ").find(l => l.startsWith("csrftoken=")); return c ? decodeURIComponent(c.split("=")[1]) : ""; };

    async function reduzir(f) {
        if (f.size <= 3.5 * 1048576 || !/^image\/(jpeg|png|webp)$/.test(f.type)) return f;
        const bmp = await createImageBitmap(f);
        const escala = Math.min(1, 2400 / Math.max(bmp.width, bmp.height));
        const c = document.createElement("canvas");
        c.width = Math.round(bmp.width * escala); c.height = Math.round(bmp.height * escala);
        c.getContext("2d").drawImage(bmp, 0, 0, c.width, c.height);
        const blob = await new Promise(ok => c.toBlob(ok, "image/jpeg", 0.9));
        return new File([blob], "assinatura.jpg", { type: "image/jpeg" });
    }
    async function mandar(acao) {
        const dados = new FormData();
        dados.append("acao", acao);
        if (escolhido) dados.append("arquivo", escolhido);
        const r = await fetch(caixa.dataset.url, { method: "POST", body: dados, headers: { "X-CSRFToken": csrf(), Accept: "application/json" }, credentials: "same-origin" });
        return r.json();
    }
    function modoPrevia(ligado) { q("[data-acoes-previa]").hidden = !ligado; q("[data-acoes-normal]").hidden = ligado; }
    function mostrar(src) { img.src = src; img.hidden = !src; if (vazia) vazia.hidden = Boolean(src); }

    caixa.addEventListener("click", async e => {
        if (e.target.closest("[data-escolher]")) { arquivo.value = ""; arquivo.click(); }
        if (e.target.closest("[data-cancelar]")) { escolhido = null; mostrar(original); modoPrevia(false); }
        if (e.target.closest("[data-salvar]")) {
            const d = await mandar("salvar").catch(() => ({ ok: false, erro: "Sem conexão." }));
            if (!d.ok) { Gestao.aviso(d.erro, "erro", 7000); return; }
            Gestao.aviso(d.msg, "ok");
            setTimeout(() => location.reload(), 900);
        }
        if (e.target.closest("[data-remover]")) {
            const sim = await Gestao.confirmar({ titulo: "Remover a assinatura?", texto: "Os contratos assinados passam a sair sem a assinatura do representante.", ok: "Remover" });
            if (!sim) return;
            const d = await mandar("remover").catch(() => ({ ok: false, erro: "Sem conexão." }));
            Gestao.aviso(d.ok ? d.msg : d.erro, d.ok ? "ok" : "erro");
            if (d.ok) setTimeout(() => location.reload(), 900);
        }
    });
    arquivo.addEventListener("change", async () => {
        const f = arquivo.files && arquivo.files[0];
        if (!f) return;
        Gestao.aviso("Tratando a foto…", "info", 2500);
        try { escolhido = await reduzir(f); } catch (erro) { escolhido = f; }
        const d = await mandar("previa").catch(() => ({ ok: false, erro: "Sem conexão." }));
        if (!d.ok) { escolhido = null; Gestao.aviso(d.erro, "erro", 8000); return; }
        mostrar(d.imagem);
        modoPrevia(true);
        Gestao.aviso("Confira o traço. Nada foi gravado ainda.", "info", 4000);
    });
})();

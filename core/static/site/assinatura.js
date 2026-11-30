/* Assinar o contrato no celular (core/views_assinatura.py).

   1. PRAZO sem relógio na tela: o servidor diz quantos segundos faltam e a
      conta é feita contra o relógio deste aparelho; acabou, o botão para e
      a folha "O tempo do link acabou" sobe. O servidor confere de novo.
   2. O QUADRO: eventos de ponteiro (dedo, caneta e mouse), touch-action:none
      para o dedo não rolar a página, cada traço guardado à parte (Desfazer e
      redesenhar ao girar a tela). Vai ao servidor um PNG transparente.
   3. O ENVIO: confere na tela (nome com sobrenome, CPF/CNPJ pelos dígitos,
      "Li e concordo", traço), confirma numa folha que sobe de baixo e manda
      por fetch com o CSRF. Recusa do servidor volta como aviso com o campo
      marcado, e o traço continua no quadro. */
(function () {
  "use strict";
  var P = window.Publico;
  var form = document.getElementById("formAssinatura");
  if (!P || !form) return;

  var folha = P.folha("folhaConfirmar");
  var botaoAssinar = document.getElementById("botaoAssinar");
  var campoNome = document.getElementById("campoNome");
  var campoDocumento = document.getElementById("campoDocumento");
  var campoConcordo = document.getElementById("campoConcordo");
  var acabou = false;
  P.ligarMascara(campoDocumento);

  /* ---------------------------------------------------------- prazo */
  var prazo = document.getElementById("prazoDoLink");
  var fim = Date.now() + (parseInt(prazo ? prazo.getAttribute("data-restante") : "0", 10) || 0) * 1000;
  function conferirPrazo() {
    var resta = Math.max(0, Math.round((fim - Date.now()) / 1000));
    if (resta === 0 && !acabou) {
      acabou = true;
      botaoAssinar.disabled = true;
      botaoAssinar.textContent = "Link expirado";
      folha.abrir("expirou");
    }
    return resta;
  }
  conferirPrazo();
  var tique = setInterval(function () { if (conferirPrazo() === 0) clearInterval(tique); }, 15000);
  document.addEventListener("visibilitychange", function () { if (document.visibilityState === "visible") conferirPrazo(); });

  /* ------------------------------------- o que já foi digitado aqui */
  var chave = "ak-assinatura-" + form.getAttribute("data-documento");
  try {
    var guardado = JSON.parse(sessionStorage.getItem(chave) || "{}");
    if (guardado.nome && !campoNome.value) campoNome.value = guardado.nome;
    if (guardado.documento && !campoDocumento.value) campoDocumento.value = guardado.documento;
  } catch (e) { /* sem armazenamento */ }
  function guardar() {
    try { sessionStorage.setItem(chave, JSON.stringify({ nome: campoNome.value, documento: campoDocumento.value })); } catch (e) { /* */ }
  }
  campoNome.addEventListener("input", function () { P.marcar(form, "nome", false); guardar(); });
  campoDocumento.addEventListener("input", function () { P.marcar(form, "documento", false); guardar(); });
  campoConcordo.addEventListener("change", function () { P.marcar(form, "concordo", false); });

  /* ---------------------------------------------------------- quadro */
  var area = document.getElementById("quadroArea");
  var canvas = document.getElementById("quadroAssinatura");
  var ctx = canvas.getContext("2d");
  var desfazer = document.getElementById("desfazerTraco");
  var limpar = document.getElementById("limparQuadro");
  var tracos = [], atual = null, TINTA = "#14213d";

  function medir() {
    var caixa = area.getBoundingClientRect();
    var escala = window.devicePixelRatio || 1;
    canvas.width = Math.max(1, Math.round(caixa.width * escala));
    canvas.height = Math.max(1, Math.round(caixa.height * escala));
    ctx.setTransform(escala, 0, 0, escala, 0, 0);
    redesenhar(ctx);
  }
  function ponto(e) {
    var caixa = canvas.getBoundingClientRect();
    return { x: (e.clientX - caixa.left) / caixa.width, y: (e.clientY - caixa.top) / caixa.height,
             p: e.pressure && e.pointerType === "pen" ? e.pressure : 0.5 };
  }
  function desenharTraco(c, t, l, a) {
    if (!t.length) return;
    c.strokeStyle = TINTA; c.fillStyle = TINTA; c.lineCap = "round"; c.lineJoin = "round";
    var base = Math.max(2, Math.min(l, a * 2.4) / 160);
    if (t.length === 1) { c.beginPath(); c.arc(t[0].x * l, t[0].y * a, base * 0.7, 0, Math.PI * 2); c.fill(); return; }
    for (var i = 1; i < t.length; i += 1) {
      var p0 = i > 1 ? t[i - 2] : t[i - 1], p1 = t[i - 1], p2 = t[i];
      c.lineWidth = base * (0.75 + p2.p * 0.6);
      c.beginPath();
      c.moveTo(((p0.x + p1.x) / 2) * l, ((p0.y + p1.y) / 2) * a);
      c.quadraticCurveTo(p1.x * l, p1.y * a, ((p1.x + p2.x) / 2) * l, ((p1.y + p2.y) / 2) * a);
      c.stroke();
    }
  }
  function redesenhar(c, l, a) {
    var caixa = area.getBoundingClientRect();
    l = l || caixa.width; a = a || caixa.height;
    c.clearRect(0, 0, l, a);
    tracos.forEach(function (t) { desenharTraco(c, t, l, a); });
    if (atual) desenharTraco(c, atual, l, a);
  }
  function botoes() {
    desfazer.disabled = limpar.disabled = !tracos.length;
    area.classList.toggle("com-traco", tracos.length > 0 || Boolean(atual));
  }
  canvas.addEventListener("pointerdown", function (e) {
    if (acabou || e.button > 0) return;
    e.preventDefault();
    canvas.setPointerCapture(e.pointerId);
    atual = [ponto(e)];
    P.marcar(form, "assinatura", false);
    botoes(); redesenhar(ctx);
  });
  canvas.addEventListener("pointermove", function (e) {
    if (!atual) return;
    e.preventDefault();
    var lista = e.getCoalescedEvents ? e.getCoalescedEvents() : [e];
    (lista.length ? lista : [e]).forEach(function (x) { atual.push(ponto(x)); });
    redesenhar(ctx);
  });
  function terminar() { if (!atual) return; tracos.push(atual); atual = null; botoes(); redesenhar(ctx); }
  canvas.addEventListener("pointerup", terminar);
  canvas.addEventListener("pointercancel", terminar);
  canvas.addEventListener("lostpointercapture", terminar);
  desfazer.addEventListener("click", function () { tracos.pop(); botoes(); redesenhar(ctx); });
  limpar.addEventListener("click", function () { tracos = []; botoes(); redesenhar(ctx); });
  var espera = null;
  window.addEventListener("resize", function () { clearTimeout(espera); espera = setTimeout(medir, 120); });
  medir();

  function comprimento() {
    var caixa = area.getBoundingClientRect(), total = 0;
    tracos.forEach(function (t) {
      for (var i = 1; i < t.length; i += 1) total += Math.hypot((t[i].x - t[i - 1].x) * caixa.width, (t[i].y - t[i - 1].y) * caixa.height);
    });
    return total;
  }
  function imagem() {
    var caixa = area.getBoundingClientRect();
    var escala = Math.min(2, 1000 / Math.max(1, caixa.width));
    var saida = document.createElement("canvas");
    saida.width = Math.round(caixa.width * escala);
    saida.height = Math.round(caixa.height * escala);
    var c = saida.getContext("2d");
    c.setTransform(escala, 0, 0, escala, 0, 0);
    redesenhar(c, caixa.width, caixa.height);
    return saida.toDataURL("image/png");
  }

  /* ----------------------------------------------------------- envio */
  function conferir() {
    var nome = campoNome.value.trim().replace(/\s+/g, " ");
    if (nome.split(" ").filter(function (p) { return p.replace(/\./g, "").length >= 2; }).length < 2) return ["nome", "Escreva o nome completo (nome e sobrenome)."];
    if (!P.documentoValido(campoDocumento.value)) return ["documento", P.tipoDoc(campoDocumento.value) + " inválido. Confira os números."];
    if (!campoConcordo.checked) return ["concordo", "Marque “Li e concordo” para assinar."];
    if (!tracos.length || comprimento() < 40) return ["assinatura", "Assine no quadro com o dedo antes de enviar."];
    return null;
  }
  form.addEventListener("submit", function (e) {
    e.preventDefault();
    if (acabou) { folha.abrir("expirou"); return; }
    var problema = conferir();
    if (problema) { P.mostrarErro(form, problema[0], problema[1]); return; }
    document.getElementById("confirmarNome").textContent = campoNome.value.trim().replace(/\s+/g, " ");
    document.getElementById("confirmarDocumento").textContent = campoDocumento.value.trim();
    document.getElementById("confirmarImagem").src = imagem();
    folha.abrir("confirmar");
  });

  var enviando = false;
  document.getElementById("confirmarEnviar").addEventListener("click", function () {
    if (enviando) return;
    if (acabou) { folha.abrir("expirou"); return; }
    enviando = true;
    var dados = new FormData(form);
    dados.set("nome", campoNome.value.trim().replace(/\s+/g, " "));
    dados.set("concordo", campoConcordo.checked ? "1" : "");
    dados.set("assinatura", imagem());
    folha.el.setAttribute("data-trava", "1");
    folha.abrir("enviando");
    function soltar() { enviando = false; folha.el.removeAttribute("data-trava"); }
    fetch(window.location.href, { method: "POST", body: dados, credentials: "same-origin", headers: { Accept: "application/json" } })
      .then(function (r) { return r.json().catch(function () { return { ok: false, msg: "O servidor não respondeu como esperado. Tente de novo." }; }); })
      .then(function (corpo) {
        soltar();
        if (corpo.ok || corpo.destino) {
          try { sessionStorage.removeItem(chave); } catch (e) { /* */ }
          window.location.replace(corpo.destino);
          return;
        }
        if (corpo.situacao === "expirado") { acabou = true; fim = Date.now(); conferirPrazo(); folha.abrir("expirou"); return; }
        folha.fechar(true);
        if (corpo.campo) P.mostrarErro(form, corpo.campo, corpo.msg);
        else P.aviso(corpo.msg || "Não deu para assinar agora. Tente de novo.", "erro");
      })
      .catch(function () {
        soltar();
        folha.fechar(true);
        P.aviso("Sem conexão. Confira a internet e toque em Assinar de novo.", "erro");
      });
  });
})();

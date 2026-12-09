/* Acompanhamento ao vivo da proposta e do contrato (core/ao_vivo.py).

   O que esta página conta para a ArtSkala, e só isto:
   - que a página está aberta (e se está à vista ou em outra aba);
   - QUANTO do texto já passou pela tela com tempo de ser lido (cada trecho
     precisa ficar uns segundos à vista: rolar direto para o fim não conta
     como "leu");
   - em que parte do texto a pessoa está agora;
   - quanto tempo leu de verdade (só com a tela à vista e mexendo nela);
   - se está preenchendo a resposta ou a assinatura.
   Nada do que é digitado sai daqui; nada de cookie novo.

   <script src=".../leitura.js" defer data-leitura="URL" data-alvo="seletor"
           data-titulos="seletor dos títulos"></script>
*/
(function () {
  "use strict";
  var eu = document.currentScript;
  if (!eu || !eu.getAttribute("data-leitura") || !window.URLSearchParams) return;

  var URL_BATIDA = eu.getAttribute("data-leitura");
  var SEL_ALVO = eu.getAttribute("data-alvo") || "main";
  var SEL_TITULOS = eu.getAttribute("data-titulos") || "h2";
  var SEL_SUBTITULOS = eu.getAttribute("data-subtitulos") || "";

  var PEDACOS = 40;           // o texto é dividido em 40 faixas
  var PARA_CONTAR = 2;        // uma faixa conta como lida depois de 2 s à vista
  var PARADO_EM = 90;         // sem mexer há 90 s = "parado"
  var BATIDA = 10;            // uma batida a cada 10 s com a tela à vista
  var BATIDA_PARADO = 30;     // e a cada 30 s se a pessoa está parada há muito tempo

  function novaSessao() {
    var bytes = new Uint8Array(16);
    if (window.crypto && window.crypto.getRandomValues) window.crypto.getRandomValues(bytes);
    else for (var i = 0; i < 16; i += 1) bytes[i] = Math.floor(Math.random() * 256);
    var texto = "";
    for (var j = 0; j < bytes.length; j += 1) texto += ("0" + bytes[j].toString(16)).slice(-2);
    return texto.slice(0, 24);
  }

  var sessao = novaSessao();
  var vistos = [];
  for (var k = 0; k < PEDACOS; k += 1) vistos.push(0);
  var segundos = 0;
  var ultimoMovimento = Date.now();
  var preenchendoAte = 0;
  var ultimaBatida = 0;
  var ultimoEstado = "";
  var progressoEnviado = -1;
  var fimAvisado = false;
  var saiu = false;

  function alvo() { return document.querySelector(SEL_ALVO) || document.body; }

  function progresso() {
    var lidos = 0;
    for (var i = 0; i < PEDACOS; i += 1) if (vistos[i] >= PARA_CONTAR) lidos += 1;
    return Math.round((lidos * 100) / PEDACOS);
  }

  function estado() {
    if (document.hidden) return "oculto";
    if (Date.now() < preenchendoAte) return "preenchendo";
    var ativo = document.activeElement;
    if (ativo && /^(INPUT|TEXTAREA|SELECT)$/.test(ativo.tagName) && ativo.form) return "preenchendo";
    if (Date.now() - ultimoMovimento > PARADO_EM * 1000) return "parado";
    return "lendo";
  }

  function textoDe(el) {
    var t = el ? (el.textContent || "").replace(/\s+/g, " ").trim().slice(0, 70) : "";
    /* título em CAIXA ALTA vira "Do preço e da forma de pagamento" */
    if (t.length > 3 && t === t.toUpperCase() && t !== t.toLowerCase()) t = t.charAt(0) + t.slice(1).toLowerCase();
    return t;
  }

  /* em que parte do texto a pessoa está: o último título acima do meio da tela */
  function trecho() {
    var meio = window.innerHeight * 0.45;
    var raiz = alvo();
    function ultimoAcima(seletor) {
      if (!seletor) return null;
      var achado = null;
      var lista = raiz.querySelectorAll(seletor);
      for (var i = 0; i < lista.length; i += 1) {
        if (lista[i].getBoundingClientRect().top < meio) achado = lista[i];
        else break;
      }
      return achado;
    }
    var titulo = ultimoAcima(SEL_TITULOS);
    var sub = ultimoAcima(SEL_SUBTITULOS);
    var texto = textoDe(titulo);
    var detalhe = textoDe(sub).replace(/[.:—–-]+$/, "");
    if (detalhe && detalhe.length <= 24 && texto) texto += " · " + detalhe;
    if (!texto) {
      var form = document.querySelector("form");
      if (form && form.getBoundingClientRect().top < meio) texto = "Formulário";
    }
    return texto.slice(0, 110);
  }

  /* marca as faixas do texto que estão na tela agora */
  function contar() {
    var el = alvo();
    var caixa = el.getBoundingClientRect();
    var altura = Math.max(caixa.height, 1);
    var de = Math.max(0, -caixa.top);
    var ate = Math.min(altura, window.innerHeight - caixa.top);
    if (ate <= de) return;
    for (var i = 0; i < PEDACOS; i += 1) {
      var centro = ((i + 0.5) * altura) / PEDACOS;
      if (centro >= de && centro <= ate) vistos[i] += 1;
    }
  }

  function dados(evento) {
    var corpo = new URLSearchParams();
    corpo.set("sessao", sessao);
    corpo.set("evento", evento || "batida");
    corpo.set("estado", evento === "saiu" ? "saiu" : estado());
    corpo.set("progresso", String(progresso()));
    corpo.set("segundos", String(segundos));
    corpo.set("trecho", trecho());
    return corpo;
  }

  function bater(evento, comBeacon) {
    if (saiu && evento !== "saiu") return;
    var corpo = dados(evento);
    ultimaBatida = Date.now();
    ultimoEstado = corpo.get("estado");
    progressoEnviado = Number(corpo.get("progresso"));
    if (comBeacon && navigator.sendBeacon) {
      try { if (navigator.sendBeacon(URL_BATIDA, corpo)) return; } catch (e) { /* vai pelo fetch */ }
    }
    try {
      fetch(URL_BATIDA, { method: "POST", body: corpo, credentials: "same-origin", keepalive: true,
                          headers: { "X-Requested-With": "leitura" } }).catch(function () {});
    } catch (e) { /* sem rede: a próxima batida leva tudo */ }
  }

  /* o relógio: 1 vez por segundo, só com a tela à vista */
  setInterval(function () {
    if (document.hidden || saiu) return;
    var agora = estado();
    if (agora !== "parado") {
      segundos += 1;
      contar();
    }
    var p = progresso();
    if (!fimAvisado && p >= 95) { fimAvisado = true; bater("fim"); return; }
    var intervalo = (agora === "parado" && Date.now() - ultimoMovimento > 5 * 60 * 1000) ? BATIDA_PARADO : BATIDA;
    var mudou = agora !== ultimoEstado && Date.now() - ultimaBatida > 2000;
    var andou = p - progressoEnviado >= 10 && Date.now() - ultimaBatida > 4000;
    if (mudou || andou || Date.now() - ultimaBatida >= intervalo * 1000) bater(mudou ? agora : "batida");
  }, 1000);

  function mexeu() { ultimoMovimento = Date.now(); }
  ["scroll", "touchstart", "touchmove", "pointermove", "keydown", "wheel"].forEach(function (nome) {
    window.addEventListener(nome, mexeu, { passive: true });
  });
  /* tocou no quadro da assinatura ou num campo: está preenchendo */
  document.addEventListener("pointerdown", function (e) {
    mexeu();
    if (e.target && e.target.closest && e.target.closest("canvas, form")) preenchendoAte = Date.now() + 20000;
  }, { passive: true });
  document.addEventListener("focusin", function (e) {
    if (e.target && e.target.form) { preenchendoAte = Date.now() + 20000; bater("preenchendo"); }
  });

  document.addEventListener("visibilitychange", function () {
    if (document.hidden) bater("oculto", true);
    else { mexeu(); bater("voltou"); }
  });
  window.addEventListener("pagehide", function () { saiu = true; bater("saiu", true); });
  window.addEventListener("pageshow", function (e) {
    if (e.persisted) { saiu = false; sessao = novaSessao(); mexeu(); bater("abriu"); }
  });

  /* a primeira batida: "abriu" */
  setTimeout(function () { if (!document.hidden) contar(); bater("abriu"); }, 600);
})();

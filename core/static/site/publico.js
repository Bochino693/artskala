/* ArtSkala — peças comuns das páginas abertas pelo link (proposta e assinatura):
   aviso que aparece e some, máscara e conferência de CPF/CNPJ, folha que sobe
   de baixo e o botão de imprimir. Sem biblioteca. */
(function () {
  "use strict";

  function aviso(texto, tipo) {
    var caixa = document.getElementById("avisosApp");
    if (!caixa || !texto) return;
    var item = document.createElement("div");
    item.className = "aviso-app" + (tipo ? " " + tipo : "");
    item.setAttribute("role", tipo === "erro" ? "alert" : "status");
    item.textContent = texto;
    caixa.appendChild(item);
    requestAnimationFrame(function () { item.classList.add("aparece"); });
    setTimeout(function () {
      item.classList.remove("aparece");
      setTimeout(function () { if (item.parentNode) item.parentNode.removeChild(item); }, 300);
    }, 4600);
  }

  function digitos(t) { return String(t || "").replace(/\D/g, ""); }
  function mascarar(t) {
    var d = digitos(t).slice(0, 14);
    if (d.length <= 11) {
      return d.replace(/^(\d{3})(\d)/, "$1.$2").replace(/^(\d{3})\.(\d{3})(\d)/, "$1.$2.$3").replace(/\.(\d{3})(\d{1,2})$/, ".$1-$2");
    }
    return d.replace(/^(\d{2})(\d)/, "$1.$2").replace(/^(\d{2})\.(\d{3})(\d)/, "$1.$2.$3")
      .replace(/\.(\d{3})(\d)/, ".$1/$2").replace(/(\d{4})(\d{1,2})$/, "$1-$2");
  }
  function dv(n, pesos) {
    var soma = 0;
    for (var i = 0; i < pesos.length; i += 1) soma += n[i] * pesos[i];
    var r = soma % 11;
    return r < 2 ? 0 : 11 - r;
  }
  function documentoValido(t) {
    var d = digitos(t);
    if (!/^(\d{11}|\d{14})$/.test(d) || /^(\d)\1+$/.test(d)) return false;
    var n = d.split("").map(Number);
    if (d.length === 11) {
      var a = dv(n, [10, 9, 8, 7, 6, 5, 4, 3, 2]);
      return n[9] === a && n[10] === dv(n.slice(0, 9).concat(a), [11, 10, 9, 8, 7, 6, 5, 4, 3, 2]);
    }
    var b = dv(n, [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]);
    return n[12] === b && n[13] === dv(n.slice(0, 12).concat(b), [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]);
  }
  function tipoDoc(t) { var d = digitos(t); return d.length === 14 ? "CNPJ" : d.length === 11 ? "CPF" : "CPF ou CNPJ"; }

  function ligarMascara(input) {
    if (!input) return;
    input.addEventListener("input", function () { input.value = mascarar(input.value); });
    if (input.value) input.value = mascarar(input.value);
  }

  function folha(id) {
    var el = document.getElementById(id);
    if (!el) return null;
    function abrir(passo) {
      el.hidden = false;
      if (passo) el.querySelectorAll("[data-passo]").forEach(function (p) { p.hidden = p.getAttribute("data-passo") !== passo; });
      document.body.style.overflow = "hidden";
      var foco = el.querySelector((passo ? "[data-passo='" + passo + "'] " : "") + ".botao-principal");
      if (foco) setTimeout(function () { foco.focus({ preventScroll: true }); }, 60);
    }
    function fechar(forcar) {
      if (!forcar && el.getAttribute("data-trava") === "1") return;
      el.hidden = true;
      document.body.style.overflow = "";
    }
    el.addEventListener("click", function (e) { if (e.target.closest("[data-fechar]")) fechar(); });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !el.hidden) fechar(); });
    return { el: el, abrir: abrir, fechar: fechar };
  }

  function marcar(form, campo, erro) {
    var alvo = form.querySelector("[data-campo='" + campo + "']");
    if (alvo) alvo.classList.toggle("com-erro", Boolean(erro));
    return alvo;
  }
  function mostrarErro(form, campo, msg) {
    var alvo = marcar(form, campo, true);
    aviso(msg, "erro");
    if (alvo) {
      alvo.scrollIntoView({ behavior: "smooth", block: "center" });
      var input = alvo.querySelector("input:not([type=checkbox]), textarea");
      if (input) setTimeout(function () { input.focus({ preventScroll: true }); }, 280);
    }
  }

  document.addEventListener("click", function (e) {
    if (e.target.closest("[data-imprimir]")) window.print();
  });

  window.Publico = { aviso: aviso, mascarar: mascarar, documentoValido: documentoValido, tipoDoc: tipoDoc,
    ligarMascara: ligarMascara, folha: folha, marcar: marcar, mostrarErro: mostrarErro, digitos: digitos };
})();

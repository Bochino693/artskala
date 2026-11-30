/* A proposta pelo link: aprovar, pedir ajuste ou recusar (core/proposta.py).
   Mostra só os campos da escolha, confere na tela e confirma numa folha que
   sobe de baixo. O servidor confere tudo de novo. */
(function () {
  "use strict";
  var P = window.Publico;
  var form = document.getElementById("formDecisao");
  if (!P || !form) return;
  var documento = form.elements.documento;
  P.ligarMascara(documento);
  var rotuloMensagem = form.querySelector("[data-rotulo-mensagem]");
  var botao = form.querySelector("[data-enviar]");
  var folha = P.folha("folhaConfirmar");
  var confirmado = false;

  function escolha() { var r = form.querySelector("input[name=decisao]:checked"); return r ? r.value : ""; }
  function atualizar() {
    var d = escolha();
    form.querySelectorAll("[data-so]").forEach(function (el) {
      el.hidden = el.getAttribute("data-so").split(" ").indexOf(d) < 0;
    });
    if (rotuloMensagem) rotuloMensagem.textContent = d === "recusar" ? "Quer contar o motivo? (opcional)" : "O que precisa mudar?";
    botao.textContent = d === "aprovar" ? "Aprovar proposta" : d === "recusar" ? "Recusar proposta" : "Pedir ajuste";
  }
  form.addEventListener("change", function (e) {
    if (e.target.name === "decisao") atualizar();
    var caixa = e.target.closest("[data-campo]");
    if (caixa) caixa.classList.remove("com-erro");
  });
  form.addEventListener("input", function (e) {
    var caixa = e.target.closest("[data-campo]");
    if (caixa) caixa.classList.remove("com-erro");
  });
  atualizar();

  function conferir() {
    var d = escolha();
    var nome = form.elements.nome.value.trim().replace(/\s+/g, " ");
    if (nome.split(" ").filter(function (p) { return p.length >= 2; }).length < 2) return ["nome", "Escreva seu nome completo (nome e sobrenome)."];
    if (d === "aprovar") {
      if (!P.documentoValido(documento.value)) return ["documento", P.tipoDoc(documento.value) + " inválido: confira os números."];
      if (!form.elements.concordo.checked) return ["concordo", "Marque “Li e aprovo” para aprovar."];
    }
    if (d === "ajuste" && form.elements.mensagem.value.trim().length < 3) return ["mensagem", "Conte o que precisa mudar."];
    return null;
  }

  form.addEventListener("submit", function (e) {
    if (confirmado) return;
    e.preventDefault();
    var problema = conferir();
    if (problema) { P.mostrarErro(form, problema[0], problema[1]); return; }
    var d = escolha();
    document.getElementById("confirmarTitulo").textContent = d === "aprovar" ? "Aprovar a proposta?" : d === "recusar" ? "Recusar a proposta?" : "Pedir um ajuste?";
    document.getElementById("confirmarTexto").textContent = d === "aprovar"
      ? "A ArtSkala recebe a aprovação na hora e entra em contato para a arte, o contrato e a instalação."
      : d === "recusar" ? "A proposta fica registrada como recusada." : "A ArtSkala recebe o seu pedido e manda uma nova versão.";
    var ok = document.getElementById("confirmarOk");
    ok.textContent = d === "aprovar" ? "Sim, aprovar" : d === "recusar" ? "Sim, recusar" : "Enviar pedido";
    folha.abrir();
  });
  document.getElementById("confirmarOk").addEventListener("click", function () {
    confirmado = true;
    this.disabled = true;
    this.textContent = "Enviando…";
    folha.el.setAttribute("data-trava", "1");
    form.submit();
  });
})();

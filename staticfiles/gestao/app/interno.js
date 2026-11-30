/* ArtSkala · Gestão — pacote gerado por `python manage.py montar_interno`. Não edite: edite os arquivos de gestao/. */
/* ---- sistema.js ---- */
/* ArtSkala · Gestão — campos com máscara, dinheiro em R$, atalhos e busca rápida.
 *
 * Campos (detectados pelo nome ou por data-campo="..."):
 *   dinheiro   preço, custo, valor...      como maquininha: 1 -> 0,01 · 10 -> 0,10 · 15000 -> 150,00
 *   pct        desconto, percentual        "12,5"           (sufixo %)
 *   medida     largura/altura em metros    "1,20"           (sufixo m)
 *   inteiro    estoque, quantidade         só números, com botões − e +
 *   telefone   (11) 96082-7853 / (11) 2235-3589
 *   documento  CPF 000.000.000-00 ou CNPJ 00.000.000/0000-00 (confere os dígitos)
 *   cep        00000-000 e preenche endereço, cidade e UF (ViaCEP)
 *   uf         2 letras maiúsculas
 *   email      sem espaços, minúsculo
 * O servidor entende "R$ 1.500,50" (core/dinheiro.py).
 *
 * window.Gestao: lerNumero, formatarBRL, formatarNumero, definirValor, aplicar.
 */
(function () {
    "use strict";

    const $ = (sel, raiz = document) => raiz.querySelector(sel);
    const $$ = (sel, raiz = document) => Array.from(raiz.querySelectorAll(sel));
    const BRL = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });

    function lerNumero(valor) {
        if (typeof valor === "number") return Number.isFinite(valor) ? valor : 0;
        let t = String(valor == null ? "" : valor).replace(/[^\d,.\-]/g, "");
        if (!t) return 0;
        const negativo = t.startsWith("-");
        t = t.replace(/-/g, "");
        if (t.includes(",") && t.includes(".")) {
            t = t.lastIndexOf(",") > t.lastIndexOf(".") ? t.replace(/\./g, "").replace(",", ".") : t.replace(/,/g, "");
        } else if (t.includes(",")) {
            t = t.replace(/\./g, "").replace(",", ".");
        } else if ((t.match(/\./g) || []).length > 1) {
            t = t.replace(/\./g, "");
        }
        const n = parseFloat(t) || 0;
        return negativo ? -n : n;
    }

    function formatarNumero(n, casas = 2) {
        return new Intl.NumberFormat("pt-BR", { minimumFractionDigits: casas, maximumFractionDigits: casas }).format(lerNumero(n));
    }
    const formatarBRL = n => BRL.format(lerNumero(n));

    /* ------------------------------------------------------------ tipos */
    const REGRAS = [
        ["inteiro", /(^|_)(estoque|quantidade)(\[\])?$/],
        ["pct", /percentual|porcentagem/],
        ["medida", /(^|_)(largura|altura|comprimento)(_m)?$/],
        ["dinheiro", /(^|_)(preco|custo|valor|minimo|frete|preco_m2)(_\w+)?(\[\])?$/],
        ["telefone", /telefone|celular|whats/],
        ["documento", /(^|_)(cpf|cnpj|documento)$/],
        ["cep", /(^|_)cep$/],
        ["uf", /(^|_)(uf|estado)$/],
    ];

    function tipoDoCampo(input) {
        if (input.dataset.campo) return input.dataset.campo;
        if (input.type === "email") return "email";
        if (["hidden", "file", "checkbox", "radio", "date", "submit", "button", "search"].includes(input.type)) return "";
        const nome = (input.name || input.id || "").toLowerCase();
        if (nome === "avaliacao") return "";
        for (const [tipo, regra] of REGRAS) if (regra.test(nome)) return tipo;
        return "";
    }

    /* ------------------------------------------- dinheiro, % e medidas */
    // Digita do jeito natural: "1500" -> 1.500 | "1500,5" -> 1.500,5 | ao sair: 1.500,50.
    function formatarDigitando(texto, casas) {
        let limpo = String(texto).replace(/[^\d,]/g, "");
        const virgula = limpo.indexOf(",");
        let inteiro = virgula >= 0 ? limpo.slice(0, virgula) : limpo;
        let fracao = virgula >= 0 ? limpo.slice(virgula + 1).replace(/,/g, "").slice(0, casas) : null;
        inteiro = inteiro.replace(/^0+(?=\d)/, "");
        const agrupado = inteiro.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
        if (fracao === null) return agrupado;
        return (agrupado || "0") + "," + fracao;
    }

    function manterCursor(input, novo) {
        // recoloca o cursor depois do mesmo número de dígitos/vírgula
        const pos = input.selectionStart == null ? input.value.length : input.selectionStart;
        const contar = s => s.replace(/[^\d,]/g, "").length;
        const alvo = contar(input.value.slice(0, pos));
        input.value = novo;
        let i = 0, vistos = 0;
        while (i < novo.length && vistos < alvo) { if (/[\d,]/.test(novo[i])) vistos++; i++; }
        try { input.setSelectionRange(i, i); } catch (erro) { /* tipo sem seleção */ }
    }

    function campoDecimal(input, tipo) {
        const casas = Number(input.dataset.casas || (tipo === "pct" ? 2 : 2));
        const maximo = input.max !== "" && input.max != null ? lerNumero(input.max) : (tipo === "pct" ? 100 : null);
        const inicial = input.value;
        if (input.type === "number") input.type = "text";
        input.setAttribute("inputmode", "decimal");
        input.autocomplete = "off";
        input.removeAttribute("step");
        input.removeAttribute("min");
        input.removeAttribute("max");
        input.classList.add("campo-num");

        const embrulho = document.createElement("span");
        embrulho.className = "campo-afixo campo-afixo--" + tipo;
        input.parentNode.insertBefore(embrulho, input);
        embrulho.appendChild(input);
        const afixo = document.createElement("span");
        afixo.className = "afixo";
        afixo.setAttribute("aria-hidden", "true");
        afixo.textContent = tipo === "dinheiro" ? "R$" : tipo === "pct" ? "%" : "m";
        embrulho.appendChild(afixo);

        const finalizar = () => {
            if (input.value.trim() === "" && input.dataset.vazio === "sim") return;
            let n = lerNumero(input.value);
            if (n < 0) n = 0;
            if (maximo != null && n > maximo) n = maximo;
            input.value = formatarNumero(n, casas);
        };

        if (tipo === "dinheiro") {
            // Dinheiro como maquininha: os números entram pela direita (centavos).
            const centavos = () => String(input.value).replace(/\D/g, "").replace(/^0+/, "").slice(0, 13);
            const mostrar = digitos => {
                const n = (parseInt(digitos || "0", 10) || 0) / 100;
                input.value = formatarNumero(maximo != null ? Math.min(n, maximo) : n, 2);
                try { input.setSelectionRange(input.value.length, input.value.length); } catch (erro) { /* */ }
            };
            input.addEventListener("keydown", e => {
                if (e.ctrlKey || e.metaKey || e.altKey) return;
                if (/^\d$/.test(e.key)) {
                    e.preventDefault();
                    const tudo = input.selectionStart === 0 && input.selectionEnd === input.value.length && input.value !== "";
                    mostrar((tudo ? "" : centavos()) + e.key);
                    input.dispatchEvent(new Event("input", { bubbles: true }));
                } else if (e.key === "Backspace" || e.key === "Delete") {
                    e.preventDefault();
                    const tudo = input.selectionStart === 0 && input.selectionEnd === input.value.length;
                    mostrar(tudo ? "" : centavos().slice(0, -1));
                    input.dispatchEvent(new Event("input", { bubbles: true }));
                } else if (e.key.length === 1) {
                    e.preventDefault();          // letras, vírgula e ponto: o valor já tem vírgula
                }
            });
            // colar "R$ 1.234,56" / "1234.5" ou digitar no celular (sem keydown confiável)
            input.addEventListener("input", e => {
                if (!e.isTrusted) return;
                const colou = /^insertFrom(Paste|Drop)/.test(e.inputType || "");
                if (colou) mostrar(String(Math.round(Math.abs(lerNumero(input.value)) * 100)));
                else if (!/^[\d.]*,\d{2}$/.test(input.value) || /^delete/.test(e.inputType || "")) mostrar(centavos());
            });
            input.addEventListener("focus", () => setTimeout(() => { try { input.setSelectionRange(input.value.length, input.value.length); } catch (erro) { /* */ } }, 0));
            input.addEventListener("blur", () => { finalizar(); input.dispatchEvent(new Event("change", { bubbles: true })); });
            input.value = inicial === "" && input.dataset.vazio === "sim" ? "" : formatarNumero(lerNumero(inicial), casas);
            input._finalizar = finalizar;
            return;
        }

        input.addEventListener("keydown", e => {
            // ponto do teclado numérico vira vírgula
            if ((e.key === "." || e.key === "Decimal") && !e.ctrlKey && !e.metaKey) {
                e.preventDefault();
                if (!input.value.includes(",")) {
                    const ini = input.selectionStart, fim = input.selectionEnd;
                    input.setRangeText(",", ini, fim, "end");
                    input.dispatchEvent(new Event("input", { bubbles: true }));
                }
            }
        });
        input.addEventListener("input", () => manterCursor(input, formatarDigitando(input.value, casas)));
        input.addEventListener("focus", () => { if (lerNumero(input.value) === 0) setTimeout(() => input.select(), 0); });
        input.addEventListener("blur", () => { finalizar(); input.dispatchEvent(new Event("change", { bubbles: true })); });

        input.value = inicial === "" && input.dataset.vazio === "sim" ? "" : formatarNumero(lerNumero(inicial), casas);
        input._finalizar = finalizar;
    }

    /* ------------------------------------------------------- inteiros */
    function campoInteiro(input) {
        const minimo = input.min !== "" ? Number(input.min) : 0;
        if (input.type === "number") input.type = "text";
        input.setAttribute("inputmode", "numeric");
        input.removeAttribute("step");
        input.classList.add("campo-num");
        const embrulho = document.createElement("span");
        embrulho.className = "campo-passos";
        input.parentNode.insertBefore(embrulho, input);
        const menos = Object.assign(document.createElement("button"), { type: "button", className: "passo", textContent: "−" });
        const mais = Object.assign(document.createElement("button"), { type: "button", className: "passo", textContent: "+" });
        menos.setAttribute("aria-label", "Diminuir");
        mais.setAttribute("aria-label", "Aumentar");
        embrulho.append(menos, input, mais);
        const valor = () => parseInt(String(input.value).replace(/\D/g, ""), 10) || 0;
        const definir = n => {
            input.value = String(Math.max(minimo, n));
            input.dispatchEvent(new Event("input", { bubbles: true }));
            input.dispatchEvent(new Event("change", { bubbles: true }));
        };
        menos.addEventListener("click", () => definir(valor() - 1));
        mais.addEventListener("click", () => definir(valor() + 1));
        input.addEventListener("input", () => {
            const limpo = String(input.value).replace(/\D/g, "");
            if (limpo !== input.value) input.value = limpo;
        });
        input.addEventListener("blur", () => { if (valor() < minimo) input.value = String(minimo); });
        input.addEventListener("keydown", e => {
            if (e.key === "ArrowUp") { e.preventDefault(); definir(valor() + 1); }
            if (e.key === "ArrowDown") { e.preventDefault(); definir(valor() - 1); }
        });
    }

    /* --------------------------------------- telefone, documento, CEP */
    function mascara(digitos, modelo) {
        let i = 0, saida = "";
        for (const c of modelo) {
            if (i >= digitos.length) break;
            if (c === "0") saida += digitos[i++]; else saida += c;
        }
        return saida;
    }

    const telefone = d => d.length > 10 ? mascara(d, "(00) 00000-0000") : mascara(d, "(00) 0000-0000");
    const documento = d => d.length > 11 ? mascara(d, "00.000.000/0000-00") : mascara(d, "000.000.000-00");

    function cpfValido(d) {
        if (d.length !== 11 || /^(\d)\1+$/.test(d)) return false;
        for (let t = 9; t < 11; t++) {
            let soma = 0;
            for (let i = 0; i < t; i++) soma += Number(d[i]) * (t + 1 - i);
            if (((soma * 10) % 11) % 10 !== Number(d[t])) return false;
        }
        return true;
    }
    function cnpjValido(d) {
        if (d.length !== 14 || /^(\d)\1+$/.test(d)) return false;
        const calc = n => {
            const pesos = n === 12 ? [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2] : [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2];
            const soma = pesos.reduce((s, p, i) => s + Number(d[i]) * p, 0);
            const r = soma % 11;
            return r < 2 ? 0 : 11 - r;
        };
        return calc(12) === Number(d[12]) && calc(13) === Number(d[13]);
    }

    function dica(input, texto) {
        let el = input._dica;
        if (!el) {
            el = document.createElement("small");
            el.className = "dica-campo";
            el.setAttribute("role", "status");
            (input.closest(".campo") || input.parentNode).appendChild(el);
            input._dica = el;
        }
        el.textContent = texto || "";
        el.hidden = !texto;
    }

    function campoMascara(input, formatar, maxDigitos, aoCompletar) {
        input.setAttribute("inputmode", "numeric");
        input.autocomplete = input.autocomplete || "off";
        const aplicarMascara = () => {
            const d = input.value.replace(/\D/g, "").slice(0, maxDigitos);
            const novo = formatar(d);
            if (novo !== input.value) {
                const noFim = input.selectionStart >= input.value.length;
                input.value = novo;
                if (noFim) try { input.setSelectionRange(novo.length, novo.length); } catch (erro) { /* */ }
            }
            return d;
        };
        input.addEventListener("input", () => { const d = aplicarMascara(); if (aoCompletar) aoCompletar(d, false); });
        input.addEventListener("blur", () => { const d = aplicarMascara(); if (aoCompletar) aoCompletar(d, true); });
        aplicarMascara();
    }

    function preencherPorCep(input, cep) {
        const form = input.form;
        if (!form || input._cepBuscado === cep) return;
        input._cepBuscado = cep;
        dica(input, "Buscando endereço…");
        fetch(`https://viacep.com.br/ws/${cep}/json/`)
            .then(r => (r.ok ? r.json() : Promise.reject()))
            .then(dados => {
                if (dados.erro) { dica(input, "CEP não encontrado. Confira os números."); return; }
                const pegar = nomes => nomes.map(n => form.elements[n]).find(Boolean);
                const colocar = (campo, valor) => {
                    if (campo && valor && !campo.value.trim()) {
                        campo.value = valor;
                        campo.dispatchEvent(new Event("input", { bubbles: true }));
                    }
                };
                // com campo de bairro no formulário, a rua leva só o logradouro
                const temBairro = Boolean(pegar(["bairro"]));
                colocar(pegar(["endereco", "logradouro", "rua"]), temBairro ? dados.logradouro : [dados.logradouro, dados.bairro].filter(Boolean).join(", "));
                colocar(pegar(["bairro"]), dados.bairro);
                colocar(pegar(["cidade", "municipio"]), dados.localidade);
                colocar(pegar(["estado", "uf"]), dados.uf);
                dica(input, `${dados.localidade || ""}${dados.uf ? " / " + dados.uf : ""}`);
            })
            .catch(() => dica(input, ""));
    }

    /* ------------------------------------------------------- aplicar */
    function prepararCampo(input) {
        if (input.dataset.mascara === "ok" || input.readOnly) return;
        const tipo = tipoDoCampo(input);
        if (!tipo) return;
        input.dataset.mascara = "ok";
        switch (tipo) {
            case "dinheiro": case "pct": case "medida": campoDecimal(input, tipo); break;
            case "inteiro": campoInteiro(input); break;
            case "telefone":
                input.type = "tel";
                input.setAttribute("autocomplete", input.getAttribute("autocomplete") || "off");
                campoMascara(input, telefone, 11, (d, saiu) => {
                    const erro = saiu && d && d.length < 10 ? "Telefone incompleto: DDD + número." : "";
                    if (saiu || !erro) { input.setCustomValidity(erro); input.setAttribute("aria-invalid", erro ? "true" : "false"); }
                    dica(input, erro);
                });
                break;
            case "documento":
                campoMascara(input, documento, 14, (d, saiu) => {
                    let erro = "";
                    if (saiu && d) {
                        if (d.length === 11) erro = cpfValido(d) ? "" : "CPF inválido: confira os números.";
                        else if (d.length === 14) erro = cnpjValido(d) ? "" : "CNPJ inválido: confira os números.";
                        else erro = "Digite os 11 números do CPF ou os 14 do CNPJ.";
                    }
                    input.setCustomValidity(erro);
                    input.setAttribute("aria-invalid", erro ? "true" : "false");
                    dica(input, erro);
                });
                break;
            case "cep":
                campoMascara(input, d => mascara(d, "00000-000"), 8, d => {
                    if (d.length === 8 && input.dataset.semAutopreencher === undefined) preencherPorCep(input, d);
                });
                break;
            case "uf":
                input.maxLength = 2;
                input.addEventListener("input", () => { input.value = input.value.replace(/[^a-z]/gi, "").toUpperCase().slice(0, 2); });
                break;
            case "email":
                input.setAttribute("inputmode", "email");
                input.setAttribute("autocapitalize", "off");
                input.spellcheck = false;
                input.addEventListener("blur", () => { input.value = input.value.trim().toLowerCase(); });
                break;
        }
    }

    function aplicar(raiz = document) {
        $$("input", raiz).forEach(prepararCampo);
        $$("[data-brl]", raiz).forEach(el => { el.textContent = formatarBRL(el.dataset.brl); });
    }

    function definirValor(input, numero) {
        const tipo = tipoDoCampo(input);
        if (tipo === "dinheiro" || tipo === "pct" || tipo === "medida") input.value = formatarNumero(numero, Number(input.dataset.casas || 2));
        else input.value = numero;
        input.dispatchEvent(new Event("input", { bubbles: true }));
    }

    /* ------------------------------------- validação estilo app (campos) */
    // Ao salvar: o campo com problema fica marcado em vermelho, a tela rola até
    // ele e o motivo aparece num aviso (nada de balão do navegador nem alert()).
    function rotuloDo(campo) {
        const porId = campo.id && document.querySelector(`label[for="${CSS.escape(campo.id)}"]`);
        const caixa = campo.closest(".campo, fieldset");
        const el = porId || (caixa && $("label, legend", caixa));
        return el ? el.textContent.replace(/\s+/g, " ").trim() : "";
    }
    function motivoDo(campo) {
        const v = campo.validity;
        if (v.customError) return campo.validationMessage;
        if (v.valueMissing) return campo.type === "checkbox" ? "marque para continuar." : "preencha este campo.";
        if (v.typeMismatch && campo.type === "email") return "e-mail inválido (falta o @ ou o domínio).";
        if (v.tooShort) return `escreva pelo menos ${campo.minLength} caracteres.`;
        if (v.patternMismatch) return campo.title || "formato inválido.";
        return "confira este campo.";
    }
    function marcarErro(campo, erro) {
        const caixa = campo.closest(".campo, fieldset, .campo-check") || campo.parentNode;
        if (caixa) caixa.classList.toggle("com-erro", erro);
        campo.setAttribute("aria-invalid", erro ? "true" : "false");
    }
    function ligarValidacao() {
        document.addEventListener("submit", e => {
            const form = e.target;
            if (!(form instanceof HTMLFormElement) || (form.method || "").toLowerCase() !== "post" || !form.closest(".conteudo, dialog.janela")) return;
            const campos = $$("input, select, textarea", form).filter(c => !c.disabled && c.willValidate);
            const invalidos = campos.filter(c => !c.checkValidity());
            if (!invalidos.length) return;
            e.preventDefault();
            e.stopImmediatePropagation();
            invalidos.forEach(c => marcarErro(c, true));
            const primeiro = invalidos[0];
            const rotulo = rotuloDo(primeiro);
            aviso((rotulo ? rotulo + ": " : "") + motivoDo(primeiro), "erro", 6500);
            const caixa = primeiro.closest(".campo, fieldset") || primeiro;
            caixa.scrollIntoView({ block: "center", behavior: "smooth" });
            caixa.classList.remove("campo-tremer");
            void caixa.offsetWidth;
            caixa.classList.add("campo-tremer");
            setTimeout(() => { try { primeiro.focus({ preventScroll: true }); } catch (erro) { /* */ } }, 260);
        }, true);
        const limpar = e => {
            const campo = e.target;
            if (!campo || !campo.closest || !campo.closest(".com-erro")) return;
            if (campo.validity && !campo.validity.customError && campo.checkValidity()) {
                marcarErro(campo, false);
                const caixa = campo.closest(".campo");
                const extra = caixa && $(".erro-campo", caixa);
                if (extra) extra.hidden = true;
            }
        };
        document.addEventListener("input", limpar);
        document.addEventListener("change", limpar);
    }

    /* ------------------------------------------------ avisos flutuantes */
    // Gestao.aviso("Salvo!", "ok" | "erro" | "info"). As mensagens do Django viram avisos também.
    function pilhaDeAvisos() {
        let pilha = $("#gestao-avisos");
        if (!pilha) {
            pilha = document.createElement("div");
            pilha.id = "gestao-avisos";
            pilha.className = "avisos";
            pilha.setAttribute("aria-live", "polite");
            document.body.appendChild(pilha);
        }
        return pilha;
    }
    function aviso(texto, tipo = "ok", ms = 5200) {
        const caixa = document.createElement("div");
        caixa.className = "aviso aviso--" + tipo;
        caixa.setAttribute("role", tipo === "erro" ? "alert" : "status");
        const icone = document.createElement("span");
        icone.className = "aviso-icone";
        icone.setAttribute("aria-hidden", "true");
        icone.textContent = tipo === "erro" ? "!" : tipo === "info" ? "i" : "✓";
        const msg = document.createElement("span");
        msg.className = "aviso-texto";
        msg.textContent = texto;
        const x = document.createElement("button");
        x.type = "button";
        x.className = "aviso-x";
        x.setAttribute("aria-label", "Fechar aviso");
        x.textContent = "×";
        caixa.append(icone, msg, x);
        const sair = () => { caixa.classList.add("saindo"); setTimeout(() => caixa.remove(), 260); };
        x.addEventListener("click", sair);
        pilhaDeAvisos().appendChild(caixa);
        requestAnimationFrame(() => caixa.classList.add("entrou"));
        if (ms) setTimeout(sair, ms);
        return caixa;
    }
    function mensagensDoDjango() {
        $$(".mensagens .mensagem").forEach(m => {
            const tags = m.className;
            aviso(m.textContent.trim(), /error|danger/.test(tags) ? "erro" : /info|warning/.test(tags) ? "info" : "ok", 6500);
        });
        $$(".mensagens").forEach(m => m.remove());
    }

    /* -------------------------------------------- confirmação (modal) */
    // await Gestao.confirmar({ titulo, texto, ok, perigo }) -> true | false
    function dialogoConfirmar() {
        let d = $("#gestao-confirmar");
        if (d) return d;
        d = document.createElement("dialog");
        d.id = "gestao-confirmar";
        d.className = "modal";
        d.setAttribute("aria-labelledby", "gc-titulo");
        d.innerHTML = `<form method="dialog" class="modal-caixa modal-caixa--pequena">
            <div class="modal-icone" data-gc-icone aria-hidden="true">!</div>
            <h2 id="gc-titulo" data-gc-titulo>Confirmar</h2>
            <p data-gc-texto></p>
            <div class="modal-acoes"><button type="submit" value="nao" class="btn btn-secundario" data-gc-cancelar>Cancelar</button><button type="submit" value="sim" class="btn btn-perigo" data-gc-ok>Confirmar</button></div>
        </form>`;
        document.body.appendChild(d);
        d.addEventListener("click", e => { if (e.target === d) d.close("nao"); });
        return d;
    }
    function confirmar({ titulo = "Tem certeza?", texto = "", ok = "Confirmar", cancelar = "Cancelar", perigo = true } = {}) {
        const d = dialogoConfirmar();
        if (typeof d.showModal !== "function") return Promise.resolve(window.confirm(texto || titulo));
        $("[data-gc-titulo]", d).textContent = titulo;
        $("[data-gc-texto]", d).textContent = texto;
        const botao = $("[data-gc-ok]", d);
        botao.textContent = ok;
        botao.className = "btn " + (perigo ? "btn-perigo" : "btn-primario");
        $("[data-gc-cancelar]", d).textContent = cancelar;
        d.classList.toggle("modal--perigo", perigo);
        $("[data-gc-icone]", d).textContent = perigo ? "!" : "?";
        return new Promise(resolver => {
            const fim = () => { d.removeEventListener("close", fim); resolver(d.returnValue === "sim"); };
            d.addEventListener("close", fim);
            d.returnValue = "nao";
            d.showModal();
            setTimeout(() => botao.focus(), 30);
        });
    }
    // data-confirmar="texto" em <form> (envio), <button> ou <a> (clique)
    function ligarConfirmacoes() {
        document.addEventListener("submit", async e => {
            const form = e.target.closest("form[data-confirmar]");
            if (!form || form.dataset.confirmado) return;
            e.preventDefault();
            const sim = await confirmar({ titulo: form.dataset.confirmarTitulo || "Tem certeza?", texto: form.dataset.confirmar, ok: form.dataset.confirmarOk || "Confirmar", perigo: form.dataset.confirmarPerigo !== "nao" });
            if (sim) { form.dataset.confirmado = "1"; form.requestSubmit ? form.requestSubmit(e.submitter || undefined) : form.submit(); }
        }, true);
        document.addEventListener("click", async e => {
            const el = e.target.closest("button[data-confirmar]:not(form button), a[data-confirmar]");
            if (!el || el.closest("form[data-confirmar]")) return;
            e.preventDefault();
            const sim = await confirmar({ titulo: el.dataset.confirmarTitulo || "Tem certeza?", texto: el.dataset.confirmar, ok: el.dataset.confirmarOk || "Confirmar", perigo: el.dataset.confirmarPerigo !== "nao" });
            if (!sim) return;
            if (el.tagName === "A") window.location.href = el.href;
            else el.dispatchEvent(new CustomEvent("confirmado", { bubbles: true }));
        });
    }

    /* ------------------------------------------- ficha em modal (HTML) */
    // <a data-ficha="/interno/clientes/3/ficha/" data-ficha-titulo="Cliente">: busca o pedaço de HTML e mostra num modal.
    function dialogoFicha() {
        let d = $("#gestao-ficha");
        if (d) return d;
        d = document.createElement("dialog");
        d.id = "gestao-ficha";
        d.className = "modal";
        d.setAttribute("aria-labelledby", "gf-titulo");
        d.innerHTML = `<div class="modal-caixa modal-caixa--grande">
            <header class="modal-topo"><h2 id="gf-titulo" data-gf-titulo>Detalhes</h2><button type="button" class="modal-x" data-gf-fechar aria-label="Fechar">×</button></header>
            <div class="modal-corpo" data-gf-corpo></div></div>`;
        document.body.appendChild(d);
        $("[data-gf-fechar]", d).addEventListener("click", () => d.close());
        d.addEventListener("click", e => { if (e.target === d) d.close(); });
        return d;
    }
    function abrirFicha(url, titulo = "Detalhes") {
        const d = dialogoFicha();
        const corpo = $("[data-gf-corpo]", d);
        $("[data-gf-titulo]", d).textContent = titulo;
        corpo.innerHTML = '<div class="modal-carregando"><span class="giro" aria-hidden="true"></span>Carregando…</div>';
        if (!d.open) d.showModal();
        const alvo = url + (url.includes("?") ? "&" : "?") + "modal=1";
        return fetch(alvo, { headers: { "X-Requested-With": "fetch" }, credentials: "same-origin" })
            .then(r => { if (!r.ok) throw new Error(r.status); return r.text(); })
            .then(html => {
                const t = document.createElement("template");
                t.innerHTML = html.trim();
                corpo.replaceChildren(t.content);
                const h = $("[data-ficha-titulo]", corpo);
                if (h) { $("[data-gf-titulo]", d).textContent = h.dataset.fichaTitulo; }
                aplicar(corpo);
                ligarStatus(corpo);
                $("[data-ficha-fechar]", corpo) && $$("[data-ficha-fechar]", corpo).forEach(b => b.addEventListener("click", () => d.close()));
            })
            .catch(() => { corpo.innerHTML = '<div class="modal-carregando erro">Não foi possível abrir agora. Tente de novo.</div>'; });
    }
    function ligarFichas() {
        document.addEventListener("click", e => {
            const el = e.target.closest("[data-ficha]");
            if (!el || e.ctrlKey || e.metaKey || e.shiftKey) return;
            e.preventDefault();
            (window.Gestao && window.Gestao.abrirFicha || abrirFicha)(el.dataset.ficha, el.dataset.fichaTitulo || "Detalhes");
        });
    }

    /* ---------------------------- status por <select data-status-url> */
    function csrf() { const c = document.cookie.split("; ").find(l => l.startsWith("csrftoken=")); return c ? decodeURIComponent(c.split("=")[1]) : ""; }
    function ligarStatus(raiz = document) {
        $$("select[data-status-url]", raiz).forEach(sel => {
            if (sel.dataset.statusLigado) return;
            sel.dataset.statusLigado = "1";
            let anterior = sel.value;
            sel.addEventListener("change", () => {
                sel.disabled = true;
                fetch(sel.dataset.statusUrl, { method: "PUT", headers: { "Content-Type": "application/json", "X-CSRFToken": csrf() }, body: JSON.stringify({ status: sel.value }) })
                    .then(r => r.json())
                    .then(d => {
                        if (!d.success) throw new Error(d.erro || "erro");
                        const base = sel.dataset.statusClasse, prefixo = sel.dataset.statusPrefixo || "";
                        if (base) sel.className = base + " " + prefixo + d.status;
                        else sel.className = sel.className.replace(/PEDIDO_\w+/, "PEDIDO_" + d.status);
                        anterior = sel.value;
                        aviso("Status: " + (d.status_display || sel.options[sel.selectedIndex].text), "ok", 2800);
                    })
                    .catch(() => { sel.value = anterior; aviso("Não foi possível mudar o status. Tente de novo.", "erro"); })
                    .finally(() => { sel.disabled = false; });
            });
        });
    }

    /* ------------------------------------------- linhas que abrem */
    // <button data-linha-alternar> na linha; a linha seguinte (.linha-detalhe) guarda os detalhes.
    function ligarLinhas() {
        const alternar = (linha, forcar) => {
            const detalhe = linha.nextElementSibling;
            if (!detalhe || !detalhe.classList.contains("linha-detalhe")) return;
            const abrir = forcar === undefined ? detalhe.hidden : forcar;
            detalhe.hidden = !abrir;
            linha.classList.toggle("aberta", abrir);
            const b = $("[data-linha-alternar]", linha);
            if (b) b.setAttribute("aria-expanded", String(abrir));
        };
        document.addEventListener("click", e => {
            const botao = e.target.closest("[data-linha-alternar]");
            if (botao) { alternar(botao.closest("tr"), undefined); return; }
            const linha = e.target.closest("tr[data-expansivel]");
            if (!linha || e.target.closest("a, button, select, input, label, textarea, summary")) return;
            alternar(linha, undefined);
        });
        $$("[data-todas-linhas]").forEach(b => b.addEventListener("click", () => {
            const tabela = $(b.dataset.todasLinhas) || document;
            const abrir = b.dataset.estado !== "aberto";
            $$("tr[data-expansivel]", tabela).forEach(l => alternar(l, abrir));
            b.dataset.estado = abrir ? "aberto" : "fechado";
            b.textContent = abrir ? "Fechar todos" : "Abrir todos";
        }));
    }

    window.Gestao = { lerNumero, formatarBRL, formatarNumero, definirValor, aplicar, aviso, confirmar, abrirFicha, marcarErro, ligarStatus };

    /* ------------------------- alterações não salvas e Ctrl+S salva */
    function prepararFormularios() {
        $$(".conteudo form[method=post], .conteudo form[method=POST]").forEach(form => {
            form.noValidate = true;   // a validação é a nossa (ligarValidacao), não o balão do navegador
            if (form.dataset.semAviso !== undefined || form.dataset.vigiado) return;
            form.dataset.vigiado = "1";
            form.addEventListener("input", e => { if (e.isTrusted) form.dataset.alterado = "1"; });
            form.addEventListener("submit", () => {
                $$("input", form).forEach(i => i._finalizar && i._finalizar());
                delete form.dataset.alterado;
                form.dataset.enviando = "1";
                const botao = $("button[type=submit], .btn-primario[type=submit]", form);
                if (botao && !botao.dataset.textoOriginal) {
                    botao.dataset.textoOriginal = botao.textContent;
                    setTimeout(() => { botao.disabled = true; botao.textContent = "Salvando…"; }, 0);
                    setTimeout(() => { botao.disabled = false; botao.textContent = botao.dataset.textoOriginal; delete botao.dataset.textoOriginal; }, 8000);
                }
            });
        });
    }
    window.addEventListener("beforeunload", e => {
        if ($$("form[data-alterado]").some(f => !f.dataset.enviando)) { e.preventDefault(); e.returnValue = ""; }
    });

    document.addEventListener("keydown", e => {
        if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
            const form = $$(".conteudo form[method=post], .conteudo form[method=POST]").find(f => f.offsetParent !== null && $(".btn-primario", f));
            if (form) { e.preventDefault(); form.requestSubmit ? form.requestSubmit() : form.submit(); }
        }
    });

    /* --------------------------------------------------- busca rápida */
    function buscaRapida() {
        const dialogo = $("#busca-rapida");
        if (!dialogo || typeof dialogo.showModal !== "function") return;
        const campo = $("input", dialogo);
        const lista = $("[data-resultados]", dialogo);
        const url = dialogo.dataset.url;
        let itens = [], atual = 0, relogio = null, controle = null;

        const desenhar = () => {
            lista.innerHTML = "";
            if (!itens.length) {
                const vazio = document.createElement("li");
                vazio.className = "busca-vazio";
                vazio.textContent = campo.value.trim() ? "Nada encontrado. Tente o nome, o cliente ou o código da etiqueta (ex.: PRD-000012)." : "Digite o nome, o cliente ou bipe o código da etiqueta.";
                lista.appendChild(vazio);
                return;
            }
            itens.forEach((item, i) => {
                const li = document.createElement("li");
                const a = document.createElement("a");
                a.href = item.url;
                a.className = "busca-item" + (i === atual ? " ativo" : "");
                a.setAttribute("role", "option");
                a.setAttribute("aria-selected", String(i === atual));
                const tipo = document.createElement("span");
                tipo.className = "busca-tipo";
                tipo.textContent = item.tipo;
                const texto = document.createElement("span");
                texto.className = "busca-texto";
                const forte = document.createElement("strong");
                forte.textContent = item.titulo;
                const sub = document.createElement("small");
                sub.textContent = item.detalhe || "";
                texto.append(forte, sub);
                a.append(tipo, texto);
                if (item.codigo) {
                    const cod = document.createElement("code");
                    cod.textContent = item.codigo;
                    a.appendChild(cod);
                }
                li.appendChild(a);
                lista.appendChild(li);
            });
            const ativo = $(".busca-item.ativo", lista);
            if (ativo) ativo.scrollIntoView({ block: "nearest" });
        };

        const buscar = (imediato) => {
            clearTimeout(relogio);
            relogio = setTimeout(() => {
                if (controle) controle.abort();
                controle = new AbortController();
                fetch(`${url}?q=${encodeURIComponent(campo.value.trim())}`, { signal: controle.signal, headers: { Accept: "application/json" } })
                    .then(r => r.json())
                    .then(dados => {
                        itens = dados.resultados || [];
                        atual = 0;
                        desenhar();
                        if (imediato && dados.exato && itens[0]) window.location.href = itens[0].url;
                    })
                    .catch(() => {});
            }, imediato ? 0 : 160);
        };

        const abrir = () => {
            if (dialogo.open) return;
            dialogo.showModal();
            campo.value = "";
            itens = [];
            buscar(false);
            setTimeout(() => campo.focus(), 0);
        };
        campo.addEventListener("input", () => buscar(false));
        campo.addEventListener("keydown", e => {
            if (e.key === "ArrowDown") { e.preventDefault(); atual = Math.min(itens.length - 1, atual + 1); desenhar(); }
            else if (e.key === "ArrowUp") { e.preventDefault(); atual = Math.max(0, atual - 1); desenhar(); }
            else if (e.key === "Enter") {
                e.preventDefault();
                // leitor de código de barras/QR manda o código e Enter de uma vez
                if (/^(PRD|PED|ORC|PRJ|CLI)/i.test(campo.value.trim())) buscar(true);
                else if (itens[atual]) window.location.href = itens[atual].url;
            }
        });
        dialogo.addEventListener("click", e => { if (e.target === dialogo) dialogo.close(); });
        $$("[data-abrir-busca]").forEach(b => b.addEventListener("click", abrir));
        document.addEventListener("keydown", e => {
            const digitando = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName) || document.activeElement.isContentEditable;
            if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); abrir(); }
            else if (e.key === "/" && !digitando) { e.preventDefault(); abrir(); }
        });
    }

    /* ----------------------------------------------------------- menu */
    // Computador: o menu vira um trilho de ícones e a escolha fica guardada.
    // Celular: gaveta por cima da tela. Esc, o fundo escuro e qualquer item fecham.
    function menuLateral() {
        const html = document.documentElement;
        const botoes = $$("[data-menu-alternar]");
        if (!botoes.length) return;
        const celular = window.matchMedia("(max-width: 860px)");
        const aberto = () => (celular.matches ? html.classList.contains("menu-aberto") : !html.classList.contains("menu-recolhido"));
        const sincronizar = () => botoes.forEach(b => {
            b.setAttribute("aria-expanded", String(aberto()));
            b.setAttribute("aria-label", aberto() ? "Fechar o menu" : "Abrir o menu");
        });
        const alternar = () => {
            if (celular.matches) {
                html.classList.toggle("menu-aberto");
            } else {
                html.classList.toggle("menu-recolhido");
                try { localStorage.setItem("ak-menu", html.classList.contains("menu-recolhido") ? "recolhido" : "aberto"); } catch (e) { /* */ }
            }
            sincronizar();
        };
        const fecharGaveta = () => { if (html.classList.contains("menu-aberto")) { html.classList.remove("menu-aberto"); sincronizar(); } };
        botoes.forEach(b => b.addEventListener("click", alternar));
        $$("[data-menu-fechar]").forEach(el => el.addEventListener("click", fecharGaveta));
        $$("#menu-lateral a").forEach(a => a.addEventListener("click", () => { if (celular.matches) html.classList.remove("menu-aberto"); }));
        document.addEventListener("keydown", e => {
            if (e.key === "Escape") fecharGaveta();
            const digitando = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName) || document.activeElement.isContentEditable;
            if (e.key === "[" && !digitando && !e.ctrlKey && !e.metaKey) alternar();
        });
        (celular.addEventListener ? celular.addEventListener.bind(celular, "change") : celular.addListener.bind(celular))(() => { html.classList.remove("menu-aberto"); sincronizar(); });
        sincronizar();
    }

    /* ------------------------------------------------------- início */
    function iniciar() {
        menuLateral();
        ligarValidacao();
        ligarConfirmacoes();
        ligarFichas();
        ligarStatus();
        ligarLinhas();
        mensagensDoDjango();
        aplicar(document);
        prepararFormularios();
        buscaRapida();
        // linhas criadas depois (itens do orçamento) também ganham máscara
        new MutationObserver(registros => {
            registros.forEach(r => r.addedNodes.forEach(no => { if (no.nodeType === 1) aplicar(no); }));
            prepararFormularios();
        }).observe(document.body, { childList: true, subtree: true });
    }
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", iniciar); else iniciar();
})();
;
/* ---- envio-fotos.js ---- */
/* ArtSkala — gestão: fotos menores antes de enviar.

   A Vercel recusa qualquer envio acima de ~4,5 MB (o site nem chega a ver o
   pedido). Fotos de celular passam disso fácil. Aqui, ao escolher as fotos
   num campo de imagem da gestão, as grandes são reduzidas no próprio
   navegador para até 2000 px (o mesmo tamanho que o site guarda), sem perder
   a nitidez que aparece no site. Se mesmo assim o envio ficar grande, avisa
   antes de salvar. window.akReduzirFoto(arquivo, limite) é usado também pela
   tela Restaurar fotos. */
(function () {
    "use strict";

    const LADO = 2000;
    const LIMITE_ENVIO = 4.3 * 1024 * 1024;     // folga sob os ~4,5 MB da Vercel
    const REDUZIR_ACIMA = 1.2 * 1024 * 1024;

    function paraBlob(canvas, tipo, qualidade) {
        return new Promise(function (ok) { canvas.toBlob(ok, tipo, qualidade); });
    }

    function trocarExtensao(nome, tipo) {
        const ext = tipo === "image/webp" ? ".webp" : ".jpg";
        return (nome.replace(/\.[^./\\]+$/, "") || "foto") + ext;
    }

    async function reduzirFoto(arquivo, limite) {
        limite = limite || REDUZIR_ACIMA;
        if (!arquivo || arquivo.size <= limite || !/^image\/(jpeg|png|webp|bmp|tiff?)$/i.test(arquivo.type || "")) return arquivo;
        if (!window.createImageBitmap) return arquivo;
        let bitmap;
        try {
            bitmap = await createImageBitmap(arquivo, { imageOrientation: "from-image" });
        } catch (erro) {
            return arquivo;                                    // o navegador não abre: vai como está
        }
        const escala = Math.min(1, LADO / Math.max(bitmap.width, bitmap.height));
        const canvas = document.createElement("canvas");
        canvas.width = Math.max(1, Math.round(bitmap.width * escala));
        canvas.height = Math.max(1, Math.round(bitmap.height * escala));
        canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
        if (bitmap.close) bitmap.close();
        let melhor = null;
        for (const [tipo, qualidade] of [["image/webp", 0.88], ["image/webp", 0.8], ["image/jpeg", 0.86], ["image/jpeg", 0.75]]) {
            const blob = await paraBlob(canvas, tipo, qualidade);
            if (!blob || blob.type !== tipo) continue;          // Safari antigo não gera WebP
            if (!melhor || blob.size < melhor.size) melhor = blob;
            if (blob.size <= limite) break;
        }
        if (!melhor || melhor.size >= arquivo.size) return arquivo;
        return new File([melhor], trocarExtensao(arquivo.name, melhor.type), { type: melhor.type, lastModified: Date.now() });
    }
    window.akReduzirFoto = reduzirFoto;

    function megas(bytes) { return (bytes / 1048576).toFixed(1).replace(".", ","); }

    function aviso(texto, tipo) {
        if (window.Gestao && window.Gestao.aviso) window.Gestao.aviso(texto, tipo || "info", 7000);
    }

    async function prepararCampo(campo) {
        const form = campo.form;
        const arquivos = Array.from(campo.files || []);
        if (!arquivos.length || typeof DataTransfer === "undefined") return;
        const grandes = arquivos.filter(function (a) { return a.size > REDUZIR_ACIMA; });
        if (!grandes.length) return verificarTotal(form);
        if (form) form.dataset.preparandoFotos = "1";
        const botoes = form ? Array.from(form.querySelectorAll("button[type=submit], input[type=submit]")) : [];
        botoes.forEach(function (b) { b.disabled = true; });
        aviso(grandes.length === 1 ? "Preparando a foto para enviar…" : "Preparando " + grandes.length + " fotos para enviar…");
        try {
            const novos = new DataTransfer();
            for (const arquivo of arquivos) novos.items.add(await reduzirFoto(arquivo));
            campo.files = novos.files;
        } catch (erro) {
            /* fica com os arquivos originais */
        } finally {
            if (form) delete form.dataset.preparandoFotos;
            botoes.forEach(function (b) { b.disabled = false; });
        }
        verificarTotal(form);
    }

    function totalDoFormulario(form) {
        let total = 0;
        if (!form) return 0;
        form.querySelectorAll("input[type=file]").forEach(function (c) {
            Array.from(c.files || []).forEach(function (a) { total += a.size; });
        });
        return total;
    }

    function verificarTotal(form) {
        const total = totalDoFormulario(form);
        if (total > LIMITE_ENVIO) {
            aviso("As fotos somam " + megas(total) + " MB e cada envio aceita até 4,5 MB. Salve com menos fotos e adicione o resto depois.", "erro");
            return false;
        }
        return true;
    }

    document.addEventListener("change", function (evento) {
        const campo = evento.target;
        if (!campo || campo.type !== "file" || campo.hasAttribute("data-sem-reduzir")) return;
        if (!/image/.test(campo.accept || "") || !campo.closest(".conteudo form")) return;
        prepararCampo(campo);
    });

    // Antes de enviar: espera as fotos ficarem prontas e não deixa passar do limite.
    document.addEventListener("submit", function (evento) {
        const form = evento.target;
        if (!form || !form.querySelector || !form.querySelector("input[type=file]")) return;
        if (form.dataset.preparandoFotos) {
            evento.preventDefault();
            evento.stopImmediatePropagation();
            aviso("Espere as fotos ficarem prontas e salve de novo.");
        } else if (!verificarTotal(form)) {
            evento.preventDefault();
            evento.stopImmediatePropagation();
        }
    }, true);
})();
;
/* ---- app.js ---- */
/* ArtSkala · Gestão — o "jeito de app": janela (modal no PC, folha de baixo no
 * celular), formulários enviados sem recarregar, listas que se atualizam e a
 * navegação que pré-carrega a próxima tela.
 *
 * <a data-janela="/interno/clientes/novo/" data-janela-titulo="Novo cliente">
 *     abre a URL na janela (o servidor devolve só o pedaço, cabeçalho X-Janela).
 * <button data-janela-local="#template-id">   abre o conteúdo de um <template>.
 * Dentro da janela, um <form> é enviado por fetch:
 *     - resposta JSON {ok, msg, redirect, atualizar: "#lista"} fecha a janela,
 *       mostra o aviso e atualiza só aquele pedaço da tela (ou navega);
 *     - resposta HTML (erro de validação) troca o conteúdo da janela.
 * Esc, o X, tocar fora, arrastar a folha para baixo e o "voltar" do celular
 * fecham. O foco fica preso na janela (<dialog> com showModal).
 * Sem JavaScript, os links levam às páginas normais (o formulário de sempre).
 */
(function () {
    "use strict";
    const $ = (s, r = document) => r.querySelector(s);
    const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
    const G = () => window.Gestao || {};
    const csrf = () => { const c = document.cookie.split("; ").find(l => l.startsWith("csrftoken=")); return c ? decodeURIComponent(c.split("=")[1]) : ""; };
    const ICONES = () => { const u = $("link[rel=preload][as=image]"); return u ? u.getAttribute("href") : ""; };
    const icone = nome => `<svg class="ic" aria-hidden="true"><use href="${ICONES()}#${nome}"></use></svg>`;

    let dialogo = null, origem = null, comHistorico = false;

    function criar() {
        if (dialogo) return dialogo;
        dialogo = document.createElement("dialog");
        dialogo.className = "janela";
        dialogo.setAttribute("aria-labelledby", "janela-titulo");
        dialogo.innerHTML = `<header class="janela-topo"><span class="janela-alca" aria-hidden="true"></span><h2 id="janela-titulo">…</h2>
            <button type="button" class="btn-icone" data-janela-fechar aria-label="Fechar">${icone("x-lg")}</button></header>
            <div class="janela-corpo" data-janela-corpo></div>`;
        document.body.appendChild(dialogo);
        dialogo.addEventListener("click", e => {
            if (e.target === dialogo || e.target.closest("[data-janela-fechar]")) { e.preventDefault(); fechar(); }
        });
        dialogo.addEventListener("cancel", e => { e.preventDefault(); fechar(); });
        dialogo.addEventListener("submit", enviar);
        arrastarParaFechar(dialogo);
        return dialogo;
    }

    function corpo() { return $("[data-janela-corpo]", criar()); }

    function preparar(raiz) {
        if (G().aplicar) G().aplicar(raiz);
        $$("form", raiz).forEach(f => { f.noValidate = true; });
        $$("[data-ficha-fechar]", raiz).forEach(b => b.setAttribute("data-janela-fechar", ""));
        if (G().ligarStatus) G().ligarStatus(raiz);
        const foco = $("[autofocus], input:not([type=hidden]):not([readonly]), select, textarea", raiz);
        if (foco && window.matchMedia("(min-width: 861px)").matches) setTimeout(() => foco.focus({ preventScroll: true }), 60);
        raiz.dispatchEvent(new CustomEvent("janela:pronta", { bubbles: true }));
    }

    function mostrar(titulo, larga) {
        const d = criar();
        $("#janela-titulo", d).textContent = titulo || "";
        d.classList.toggle("larga", Boolean(larga));
        if (!d.open) {
            origem = document.activeElement;
            d.showModal();
            try { history.pushState({ janela: true }, ""); comHistorico = true; } catch (e) { comHistorico = false; }
        }
    }

    async function abrir({ url, html, titulo, larga } = {}) {
        mostrar(titulo, larga);
        const c = corpo();
        if (html != null) { c.innerHTML = html; preparar(c); return; }
        c.innerHTML = `<div class="janela-carregando"><span class="giro-app" aria-hidden="true"></span>Carregando…</div>`;
        try {
            const r = await fetch(url, { headers: { "X-Janela": "1" }, credentials: "same-origin" });
            if (r.redirected && !r.url.includes(new URL(url, location.href).pathname)) { location.href = r.url; return; }
            if (!r.ok) throw new Error(r.status);
            c.innerHTML = await r.text();
            const t = $("[data-janela-titulo-pagina]", c);
            if (t) $("#janela-titulo", dialogo).textContent = t.dataset.janelaTituloPagina;
            preparar(c);
        } catch (erro) {
            c.innerHTML = `<div class="janela-carregando">Não foi possível abrir agora. <button type="button" class="btn btn-secundario" data-janela-fechar>Fechar</button></div>`;
        }
    }

    function fechar(semHistorico) {
        if (!dialogo || !dialogo.open) return;
        dialogo.close();
        corpo().innerHTML = "";
        if (comHistorico && !semHistorico) { comHistorico = false; history.back(); }
        comHistorico = false;
        if (origem && origem.focus) try { origem.focus({ preventScroll: true }); } catch (e) { /* */ }
    }
    window.addEventListener("popstate", () => { if (dialogo && dialogo.open) { comHistorico = false; fechar(true); } });

    async function atualizar(seletores) {
        const lista = String(seletores || "").split(",").map(s => s.trim()).filter(Boolean);
        if (!lista.length) return;
        try {
            const r = await fetch(location.href, { credentials: "same-origin", headers: { "X-Trecho": "1" } });
            const doc = new DOMParser().parseFromString(await r.text(), "text/html");
            lista.forEach(sel => {
                const novo = $(sel, doc), atual = $(sel);
                if (novo && atual) { atual.replaceWith(novo); novo.classList.add("acabou-de-mudar"); if (G().aplicar) G().aplicar(novo); }
            });
        } catch (e) { location.reload(); }
    }

    async function enviar(e) {
        const form = e.target;
        if (!(form instanceof HTMLFormElement) || form.dataset.janelaNormal !== undefined) return;
        e.preventDefault();
        if (form.dataset.enviando) return;
        // a validação do campo (sistema.js) já parou o envio se havia erro
        const botao = form.querySelector("button[type=submit]");
        form.dataset.enviando = "1";
        if (botao) { botao.disabled = true; botao.dataset.texto = botao.innerHTML; botao.innerHTML = `<span class="giro-app" style="width:16px;height:16px;border-width:2px"></span> Salvando…`; }
        $$("input", form).forEach(i => i._finalizar && i._finalizar());
        try {
            const r = await fetch(form.action || location.href, {
                method: (form.method || "post").toUpperCase(), body: new FormData(form), credentials: "same-origin",
                headers: { "X-Janela": "1", "X-CSRFToken": csrf(), Accept: "application/json, text/html" },
            });
            const tipo = r.headers.get("Content-Type") || "";
            if (tipo.includes("application/json")) {
                const d = await r.json();
                if (!d.ok) { if (G().aviso) G().aviso(d.erro || d.msg || "Não foi salvo.", "erro"); return; }
                fechar();
                if (d.msg && G().aviso) G().aviso(d.msg, "ok");
                if (d.redirect) { location.href = d.redirect; return; }
                const temTrecho = d.atualizar && String(d.atualizar).split(",").some(sel => $(sel.trim()));
                if (temTrecho) atualizar(d.atualizar);
                else if (d.ir) { location.href = d.ir; return; }
                document.dispatchEvent(new CustomEvent("janela:salvo", { detail: d }));
                return;
            }
            const c = corpo();
            c.innerHTML = await r.text();
            preparar(c);
            const erro = $(".com-erro, [aria-invalid=true]", c);
            if (erro) {
                erro.scrollIntoView({ block: "center", behavior: "smooth" });
                const msg = $(".erro-campo", c);
                if (msg && G().aviso) G().aviso(msg.textContent, "erro");
            }
        } catch (erro) {
            if (G().aviso) G().aviso("Sem conexão: nada foi salvo. Tente de novo.", "erro");
        } finally {
            delete form.dataset.enviando;
            if (botao && botao.isConnected) { botao.disabled = false; botao.innerHTML = botao.dataset.texto; }
        }
    }

    function arrastarParaFechar(d) {
        let y0 = null, dy = 0;
        d.addEventListener("touchstart", e => {
            if (!e.target.closest(".janela-topo") || window.matchMedia("(min-width: 861px)").matches) return;
            y0 = e.touches[0].clientY; dy = 0;
        }, { passive: true });
        d.addEventListener("touchmove", e => {
            if (y0 == null) return;
            dy = Math.max(0, e.touches[0].clientY - y0);
            d.style.transform = `translateY(${dy}px)`;
        }, { passive: true });
        d.addEventListener("touchend", () => {
            if (y0 == null) return;
            d.style.transform = "";
            if (dy > 90) fechar();
            y0 = null;
        });
    }

    document.addEventListener("click", e => {
        if (e.defaultPrevented || e.button > 0 || e.ctrlKey || e.metaKey || e.shiftKey) return;
        const local = e.target.closest("[data-janela-local]");
        if (local) {
            e.preventDefault();
            const t = $(local.dataset.janelaLocal);
            abrir({ html: t ? t.innerHTML : "", titulo: local.dataset.janelaTitulo });
            return;
        }
        const el = e.target.closest("[data-janela]");
        if (el) {
            e.preventDefault();
            if (dialogo && dialogo.open && dialogo.contains(el)) { /* troca o conteúdo */ }
            abrir({ url: el.dataset.janela, titulo: el.dataset.janelaTitulo || el.textContent.trim(), larga: el.dataset.janelaLarga !== undefined });
            return;
        }
        if (dialogo && dialogo.open && e.target.closest("[data-janela-fechar]") && !dialogo.contains(e.target)) fechar();
    });
    // os botões de "Criar" que abrem a busca fecham a folha antes
    document.addEventListener("click", e => {
        const b = e.target.closest("[data-abrir-busca][data-janela-fechar]");
        if (b) fechar();
    }, true);

    /* ------------------------------------- listas e filtros sem recarregar
       <nav data-trocar="#lista-clientes"> (chips) e <form method=get
       data-trocar="..."> (busca): busca a tela filtrada e troca só a lista;
       o endereço da barra acompanha (dá para recarregar e compartilhar). A
       paginação dentro de um bloco #lista-... faz o mesmo. */
    async function trocar(url, seletores) {
        const lista = String(seletores).split(",").map(s => s.trim()).filter(Boolean);
        const alvoPrincipal = $(lista[0]);
        if (alvoPrincipal) alvoPrincipal.classList.add("carregando-trecho");
        try {
            const r = await fetch(url, { credentials: "same-origin", headers: { "X-Trecho": "1" } });
            if (!r.ok) throw new Error(r.status);
            const doc = new DOMParser().parseFromString(await r.text(), "text/html");
            lista.forEach(sel => {
                const novo = $(sel, doc), atual = $(sel);
                if (novo && atual) { atual.replaceWith(novo); if (G().aplicar) G().aplicar(novo); }
            });
            history.replaceState(history.state, "", url);
        } catch (e) { location.href = url; }
        finally { const a = $(lista[0]); if (a) a.classList.remove("carregando-trecho"); }
    }
    document.addEventListener("click", e => {
        if (e.defaultPrevented || e.button > 0 || e.ctrlKey || e.metaKey || e.shiftKey) return;
        const a = e.target.closest("a[href]");
        if (!a) return;
        const caixa = a.closest("[data-trocar]");
        let seletores = caixa && caixa.dataset.trocar;
        if (!seletores) {
            const pag = a.closest(".ak-pagination");
            const lista = pag && pag.closest("[id^=lista-]");
            if (lista) seletores = "#" + lista.id;
        }
        if (!seletores) return;
        e.preventDefault();
        trocar(new URL(a.getAttribute("href"), location.href).href, seletores);
    });
    document.addEventListener("submit", e => {
        const form = e.target;
        if (!(form instanceof HTMLFormElement) || (form.method || "get").toLowerCase() !== "get" || !form.dataset.trocar) return;
        e.preventDefault();
        const url = new URL(form.getAttribute("action") || location.pathname, location.href);
        url.search = new URLSearchParams(new FormData(form)).toString();
        trocar(url.href, form.dataset.trocar);
    });

    /* --------------------------- mudar o status do orçamento (folha de chips) */
    document.addEventListener("click", async e => {
        const b = e.target.closest("[data-mudar-status]");
        if (!b) return;
        b.disabled = true;
        try {
            const r = await fetch(b.dataset.url, { method: "PUT", credentials: "same-origin",
                headers: { "Content-Type": "application/json", "X-CSRFToken": csrf() }, body: JSON.stringify({ status: b.dataset.mudarStatus }) });
            const d = await r.json();
            if (!d.success) throw new Error(d.erro || "erro");
            fechar();
            if (G().aviso) G().aviso("Status: " + d.status_display, "ok", 2800);
            atualizar(".conteudo > .cabecalho-pagina, .acoes-orcamento");
        } catch (erro) {
            if (G().aviso) G().aviso("Não foi possível mudar o status. Tente de novo.", "erro");
            b.disabled = false;
        }
    });

    /* ------------------------------------------------ navegação rápida
       Pré-carrega a tela ao passar o mouse (ou tocar) num link do menu: quando
       o clique chega, o navegador já tem a página. Só links internos simples. */
    const pedidos = new Set();
    function preCarregar(a) {
        if (!a || !a.href || pedidos.has(a.href) || a.target || a.hasAttribute("download") || a.dataset.janela !== undefined) return;
        const u = new URL(a.href, location.href);
        if (u.origin !== location.origin || u.hash && u.pathname === location.pathname || !/^\/(interno|gestao)?\/?/.test(u.pathname)) return;
        if (navigator.connection && (navigator.connection.saveData || /2g/.test(navigator.connection.effectiveType || ""))) return;
        pedidos.add(a.href);
        const l = document.createElement("link");
        l.rel = "prefetch"; l.href = a.href; l.as = "document";
        document.head.appendChild(l);
    }
    const alvo = e => e.target.closest && e.target.closest(".nav-item, .barra-app a, [data-pre]");
    document.addEventListener("mouseover", e => { const a = alvo(e); if (a) setTimeout(() => a.matches(":hover") && preCarregar(a), 65); });
    document.addEventListener("touchstart", e => preCarregar(alvo(e)), { passive: true });

    /* ------------------------------------------------------------ tema
       "claro" (padrão), "escuro" ou "auto" (segue o aparelho). Guardado no
       aparelho (localStorage "ak-tema"); o <head> aplica antes de desenhar. */
    const escuroDoAparelho = window.matchMedia("(prefers-color-scheme: dark)");
    function temaSalvo() { try { return localStorage.getItem("ak-tema") || "claro"; } catch (e) { return "claro"; } }
    function aplicarTema(tema) {
        const escuro = tema === "escuro" || (tema === "auto" && escuroDoAparelho.matches);
        if (escuro) document.documentElement.setAttribute("data-tema", "escuro");
        else document.documentElement.removeAttribute("data-tema");
        const cor = document.querySelector('meta[name="theme-color"]');
        if (cor) cor.setAttribute("content", escuro ? "#0f1520" : "#c9233c");
        document.querySelectorAll("[data-tema-escolher]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.temaEscolher === tema)));
    }
    document.addEventListener("click", e => {
        const b = e.target.closest("[data-tema-escolher]");
        if (!b) return;
        try { localStorage.setItem("ak-tema", b.dataset.temaEscolher); } catch (erro) { /* sem armazenamento */ }
        aplicarTema(b.dataset.temaEscolher);
        if (G().aviso) G().aviso({ claro: "Tema claro.", escuro: "Tema escuro.", auto: "O tema segue o aparelho." }[b.dataset.temaEscolher], "ok", 2200);
    });
    document.addEventListener("janela:pronta", () => aplicarTema(temaSalvo()));
    if (escuroDoAparelho.addEventListener) escuroDoAparelho.addEventListener("change", () => { if (temaSalvo() === "auto") aplicarTema("auto"); });
    aplicarTema(temaSalvo());

    window.Gestao = Object.assign(window.Gestao || {}, { janela: { abrir, fechar, atualizar }, icone });
    // as fichas antigas (data-ficha) abrem na mesma janela
    if (window.Gestao) window.Gestao.abrirFicha = (url, titulo) => abrir({ url: url + (url.includes("?") ? "&" : "?") + "modal=1", titulo, larga: true });
})();
;

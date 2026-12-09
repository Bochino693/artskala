/* ArtSkala · Gestão — campos com máscara, dinheiro em R$, atalhos e busca rápida.
 *
 * Campos (detectados pelo nome ou por data-campo="..."):
 *   dinheiro   preço, custo, valor...      do jeito que se fala: 1500 -> 1.500,00 · 1500,5 -> 1.500,50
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
        } else if ((t.match(/\./g) || []).length > 1 || /^\d{1,3}\.\d{3}$/.test(t)) {
            t = t.replace(/\./g, "");      // "1.500" e "1.500.000" (milhar, como aparece na tela)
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

    // O que foi colado num campo de dinheiro: "R$ 1.234,56", "1.500" (milhar) ou "1234.56".
    function numeroColado(texto) {
        const t = String(texto || "").replace(/[^\d,.\-]/g, "");
        if (/^\d{1,3}(\.\d{3})+$/.test(t)) return Number(t.replace(/\./g, ""));
        return Math.abs(lerNumero(t));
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
            // Dinheiro do jeito que se fala: "1500" é R$ 1.500,00 e "1500,5" é
            // R$ 1.500,50. (Era "maquininha", com os números entrando pelos
            // centavos: quem digitava 1500 gravava R$ 15,00 sem perceber.)
            // O ponto do teclado é milhar e é ignorado (o milhar entra sozinho);
            // o ponto do teclado numérico e o do celular viram vírgula.
            input.addEventListener("keydown", e => {
                if (e.ctrlKey || e.metaKey || e.altKey) return;
                if (e.code === "NumpadDecimal" || e.key === "Decimal") {
                    e.preventDefault();
                    virgula();
                } else if (e.key === ".") {
                    e.preventDefault();
                } else if (e.key === ",") {
                    e.preventDefault();
                    virgula();
                }
            });
            let anterior = input.value;
            input.addEventListener("beforeinput", () => { anterior = input.value; });
            input.addEventListener("input", e => {
                if (!e.isTrusted) return;          // valor posto pelo sistema já vem formatado
                // o primeiro número digitado sobre "0,00" começa do zero (sem depender de selecionar)
                if (/^\d$/.test(e.data || "") && /^0(,0*)?$/.test(anterior.trim()) && input.value.replace(/\D/g, "").length > 1) {
                    input.value = e.data;
                    try { input.setSelectionRange(1, 1); } catch (erro) { /* */ }
                }
                const colou = /^insertFrom(Paste|Drop)/.test(e.inputType || "");
                if (colou) { input.value = formatarNumero(numeroColado(input.value), casas); return; }
                if (e.data === "." && !input.value.slice(0, input.selectionStart - 1).includes(",")) {
                    // celular (sem keydown confiável): o ponto digitado é a vírgula dos centavos
                    const pos = input.selectionStart;
                    input.value = input.value.slice(0, pos - 1) + "," + input.value.slice(pos);
                    try { input.setSelectionRange(pos, pos); } catch (erro) { /* */ }
                }
                manterCursor(input, formatarDigitando(input.value, casas));
            });
            input.addEventListener("focus", () => {
                // seleciona o "0,00" para o primeiro número substituir; se já digitaram, não mexe
                if (lerNumero(input.value) === 0) setTimeout(() => { if (document.activeElement === input && lerNumero(input.value) === 0) input.select(); }, 0);
            });
            input.addEventListener("blur", () => { finalizar(); input.dispatchEvent(new Event("change", { bubbles: true })); });
            input.value = inicial === "" && input.dataset.vazio === "sim" ? "" : formatarNumero(lerNumero(inicial), casas);
            input._finalizar = finalizar;
            return;

            function virgula() {
                if (input.value.slice(0, input.selectionStart).includes(",") ||
                    input.value.slice(input.selectionEnd).includes(",")) return;
                input.setRangeText(input.value.slice(0, input.selectionStart) === "" ? "0," : ",",
                                   input.selectionStart, input.selectionEnd, "end");
                input.dispatchEvent(new Event("input", { bubbles: true }));
            }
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
        input.addEventListener("focus", () => {
                // seleciona o "0,00" para o primeiro número substituir; se já digitaram, não mexe
                if (lerNumero(input.value) === 0) setTimeout(() => { if (document.activeElement === input && lerNumero(input.value) === 0) input.select(); }, 0);
            });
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
    // "+55 11 98765-4321" (copiado do WhatsApp) e "011 98765-4321": sai o 55 do país e o 0 da operadora
    function digitosDoTelefone(texto) {
        let d = String(texto || "").replace(/\D/g, "");
        if (d.length > 11 && d.startsWith("55")) d = d.slice(2);
        return d.replace(/^0+/, "").slice(0, 11);
    }

    /* ------------------------------------------- e-mail: erro comum */
    const DOMINIOS = ["gmail.com", "hotmail.com", "hotmail.com.br", "outlook.com", "outlook.com.br", "live.com",
        "yahoo.com", "yahoo.com.br", "icloud.com", "me.com", "uol.com.br", "bol.com.br", "terra.com.br", "ig.com.br", "globo.com"];
    function distancia(a, b) {
        const linha = Array.from({ length: b.length + 1 }, (_, i) => i);
        for (let i = 1; i <= a.length; i++) {
            let anterior = linha[0]; linha[0] = i;
            for (let j = 1; j <= b.length; j++) {
                const guardado = linha[j];
                linha[j] = Math.min(linha[j] + 1, linha[j - 1] + 1, anterior + (a[i - 1] === b[j - 1] ? 0 : 1));
                anterior = guardado;
            }
        }
        return linha[b.length];
    }
    // "fulano@gmial.com" -> "fulano@gmail.com" | "fulano@hotmail" -> "fulano@hotmail.com" | "" se não parece erro
    function emailSugerido(email) {
        const m = /^([^@\s]+)@([^@\s]+)$/.exec(email || "");
        if (!m) return "";
        const dominio = m[2];
        if (DOMINIOS.includes(dominio)) return "";
        const semPonto = DOMINIOS.find(d => d.split(".")[0] === dominio);
        if (semPonto) return `${m[1]}@${semPonto}`;
        let melhor = "", menor = 3;
        DOMINIOS.forEach(d => { const n = distancia(dominio, d); if (n < menor) { menor = n; melhor = d; } });
        return melhor ? `${m[1]}@${melhor}` : "";
    }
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

    // Uma dica com botão embaixo do campo: "Quis dizer …? [Corrigir]"
    function dicaComBotao(input, texto, rotulo, acao) {
        dica(input, texto);
        const el = input._dica;
        const botao = document.createElement("button");
        botao.type = "button";
        botao.className = "dica-acao";
        botao.textContent = rotulo;
        botao.addEventListener("mousedown", e => e.preventDefault());
        botao.addEventListener("click", () => { acao(); dica(input, ""); });
        el.append(" ", botao);
    }

    function campoMascara(input, formatar, maxDigitos, aoCompletar, limpar) {
        input.setAttribute("inputmode", "numeric");
        // a máscara já limita o tamanho; o maxlength cortava o que é colado
        // ("+55 11 98765-4321" tem 17 letras e perdia o último dígito)
        input.removeAttribute("maxlength");
        input.autocomplete = input.autocomplete || "off";
        const aplicarMascara = () => {
            const d = limpar ? limpar(input.value) : input.value.replace(/\D/g, "").slice(0, maxDigitos);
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
                // com campo de bairro no formulário, a rua leva só o logradouro
                const temBairro = Boolean(pegar(["bairro"]));
                const novos = [
                    [pegar(["endereco", "logradouro", "rua"]), temBairro ? dados.logradouro : [dados.logradouro, dados.bairro].filter(Boolean).join(", ")],
                    [pegar(["bairro"]), dados.bairro],
                    [pegar(["cidade", "municipio"]), dados.localidade],
                    [pegar(["estado", "uf"]), dados.uf],
                ].filter(([campo, valor]) => campo && valor);
                const colocar = (campo, valor) => {
                    campo.value = valor;
                    campo._doCep = valor;
                    campo.dispatchEvent(new Event("input", { bubbles: true }));
                };
                // em branco ou vindo do CEP anterior: troca; digitado à mão: pergunta antes
                const digitados = novos.filter(([campo, valor]) => {
                    const atual = campo.value.trim();
                    return atual && atual !== campo._doCep && atual.toLowerCase() !== valor.toLowerCase();
                });
                novos.filter(par => !digitados.includes(par)).forEach(([campo, valor]) => colocar(campo, valor));
                const resumo = [dados.logradouro, dados.bairro, `${dados.localidade || ""}${dados.uf ? "/" + dados.uf : ""}`].filter(Boolean).join(", ");
                if (digitados.length) dicaComBotao(input, `Este CEP é de ${resumo}.`, "Usar este endereço", () => digitados.forEach(([campo, valor]) => colocar(campo, valor)));
                else dica(input, `${dados.localidade || ""}${dados.uf ? " / " + dados.uf : ""}`);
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
                }, digitosDoTelefone);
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
                input.addEventListener("input", () => { input.setCustomValidity(""); input.setAttribute("aria-invalid", "false"); if (input._dica && !input._dica.hidden) dica(input, ""); });
                input.addEventListener("blur", () => {
                    input.value = input.value.replace(/\s+/g, "").toLowerCase();
                    const v = input.value;
                    const dominio = v.split("@")[1] || "";
                    const sugestao = emailSugerido(v);
                    // "fulano@gmail" passa no navegador, mas o e-mail não chega: falta o final
                    const erro = v && v.includes("@") && dominio && !/\.[a-z]{2,}$/.test(dominio) ? "E-mail incompleto: falta o final (ex.: .com ou .com.br)." : "";
                    input.setCustomValidity(erro);
                    input.setAttribute("aria-invalid", erro ? "true" : "false");
                    if (sugestao) dicaComBotao(input, erro ? `E-mail incompleto: é ${sugestao}?` : `Quis dizer ${sugestao}?`, "Corrigir", () => {
                        input.value = sugestao;
                        input.setCustomValidity("");
                        input.dispatchEvent(new Event("input", { bubbles: true }));
                        input.dispatchEvent(new Event("change", { bubbles: true }));
                    });
                    else dica(input, erro);
                });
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
    // Data com ano de 2 dígitos ("10/12/26" vira 0026 no campo de data): vira 2026 na hora,
    // em toda data da gestão (orçamento, pagamento, projeto, relatório). O servidor faz o mesmo.
    function ligarDatas() {
        document.addEventListener("change", e => {
            const el = e.target;
            if (!(el instanceof HTMLInputElement) || el.type !== "date" || !el.value) return;
            const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(el.value);
            if (m && Number(m[1]) < 100) el.value = `${2000 + Number(m[1])}-${m[2]}-${m[3]}`;
        }, true);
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
            form.addEventListener("submit", e => {
                // a confirmação ("Tem certeza?") segurou o envio: nada de "Salvando…" se a pessoa cancelar
                if (e.defaultPrevented) return;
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
        ligarDatas();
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

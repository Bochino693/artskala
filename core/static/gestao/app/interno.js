/* ArtSkala · Gestão — pacote gerado por `python manage.py montar_interno`. Não edite: edite os arquivos de gestao/. */
/* ---- sistema.js ---- */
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
        if (!/image/.test(campo.accept || "") || !campo.closest(".conteudo form, dialog.janela form")) return;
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
            // um pedaço que só agora existe (ex.: o cartão de pagamento ao aprovar) pede a tela inteira
            if (lista.some(sel => $(sel, doc) && !$(sel))) { location.reload(); return; }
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

    // o que se refaz depois de mexer num orçamento: serve na lista e na tela dele
    const TELA_ORCAMENTO = "#lista-orcamentos, .ak-pipeline, .conteudo > .cabecalho-pagina, .fases-orcamento, .acoes-orcamento";

    /* --------------------------- mudar o status do orçamento (folha de chips e o
       "Marcar como aprovado" do faseamento, que pede confirmação antes) */
    async function mudarStatus(b) {
        b.disabled = true;
        try {
            const r = await fetch(b.dataset.url, { method: "PUT", credentials: "same-origin",
                headers: { "Content-Type": "application/json", "X-CSRFToken": csrf() }, body: JSON.stringify({ status: b.dataset.mudarStatus }) });
            const d = await r.json();
            if (!d.success) throw new Error(d.erro || "");
            fechar();
            if (G().aviso) G().aviso(d.mensagem || ("Status: " + d.status_display), "ok", d.mensagem ? 5000 : 2800);
            atualizar(TELA_ORCAMENTO);
        } catch (erro) {
            if (G().aviso) G().aviso(erro.message || "Não foi possível mudar o status. Tente de novo.", "erro");
            b.disabled = false;
        }
    }
    document.addEventListener("click", e => {
        const b = e.target.closest("[data-mudar-status]");
        if (b && b.dataset.confirmar === undefined) mudarStatus(b);
    });
    document.addEventListener("confirmado", e => {
        const b = e.target.closest("[data-mudar-status]");
        if (b) mudarStatus(b);
    });

    /* --------------------------- excluir o orçamento (lista, cartão do celular e tela dele)
       <button data-excluir-orcamento="/interno/orcamentos/12/" data-nome="..." data-protegido="aviso"> */
    document.addEventListener("click", async e => {
        const b = e.target.closest("[data-excluir-orcamento]");
        if (!b || !G().confirmar) return;
        e.preventDefault();
        const sim = await G().confirmar({ titulo: `Excluir “${b.dataset.nome || "este orçamento"}”?`,
            texto: b.dataset.protegido || "Ele sai da lista e dos relatórios.", ok: "Excluir", perigo: true });
        if (!sim) return;
        b.disabled = true;
        try {
            const r = await fetch(b.dataset.excluirOrcamento, { method: "DELETE", credentials: "same-origin", headers: { "X-CSRFToken": csrf() } });
            const d = await r.json().catch(() => ({}));
            if (!r.ok || !d.success) throw new Error(d.erro || "");
            fechar();
            if (G().aviso) G().aviso("Orçamento excluído.", "ok");
            const naTelaDele = new URL(b.dataset.excluirOrcamento, location.href).pathname === location.pathname;
            if (naTelaDele || !$("#lista-orcamentos")) { location.href = d.redirect || "/interno/orcamentos/"; return; }
            atualizar(TELA_ORCAMENTO);
        } catch (erro) {
            if (G().aviso) G().aviso(erro.message || "Não foi possível excluir. Tente de novo.", "erro");
            b.disabled = false;
        }
    });

    /* --------------------------- pagamento: atalhos de valor e estorno
       <button data-pg-valor="1500.00"> põe o valor no campo; <button
       data-estornar="/interno/pagamentos/3/estornar/" data-valor="R$ 1.500,00"> tira o lançamento. */
    document.addEventListener("click", e => {
        const b = e.target.closest("[data-pg-valor]");
        if (!b) return;
        e.preventDefault();
        const form = b.closest("form"), campo = form && form.querySelector("[name=valor]");
        if (!campo) return;
        const n = Number(b.dataset.pgValor);
        if (G().definirValor) G().definirValor(campo, n); else campo.value = b.dataset.pgValor;
        campo.dispatchEvent(new Event("input", { bubbles: true }));
        $$("[data-pg-valor]", form).forEach(o => o.setAttribute("aria-pressed", String(o === b)));
        campo.focus();
    });
    document.addEventListener("click", async e => {
        const b = e.target.closest("[data-estornar]");
        if (!b || !G().confirmar) return;
        e.preventDefault();
        const sim = await G().confirmar({ titulo: `Estornar ${b.dataset.valor || "este recebimento"}?`,
            texto: "O lançamento sai do orçamento e o valor volta a faltar. Use quando ele foi registrado por engano.", ok: "Estornar", perigo: true });
        if (!sim) return;
        b.disabled = true;
        try {
            const r = await fetch(b.dataset.estornar, { method: "POST", credentials: "same-origin", headers: { "X-CSRFToken": csrf(), "X-Janela": "1" } });
            const d = await r.json().catch(() => ({}));
            if (!r.ok || !d.ok) throw new Error(d.erro || "");
            fechar();
            if (G().aviso) G().aviso(d.msg || "Recebimento estornado.", "ok");
            atualizar(d.atualizar || TELA_ORCAMENTO);
        } catch (erro) {
            if (G().aviso) G().aviso(erro.message || "Não foi possível estornar. Tente de novo.", "erro");
            b.disabled = false;
        }
    });

    /* --------------------------- atalho: <button data-atalho="[data-gerar-link]"> aperta o botão do cartão */
    document.addEventListener("click", e => {
        const a = e.target.closest("[data-atalho]");
        if (!a) return;
        const alvo = document.querySelector(a.dataset.atalho);
        if (!alvo) return;
        alvo.scrollIntoView({ block: "center", behavior: "smooth" });
        alvo.click();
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
/* ---- orcamento-editor.js ---- */
/* ArtSkala · Gestão — o editor do orçamento (itens, totais, calculadora de m²).
 * Inicia em qualquer raiz que tenha o <form data-editor-orcamento>: a tela do
 * orçamento e a janela grande (evento "janela:pronta" do app.js).
 * O endereço/distância e a escolha do cliente moram em endereco.js e
 * cliente-escolha.js, que iniciam do mesmo jeito. */
(function () {
    "use strict";
    function iniciar(raiz) {
        const form = (raiz || document).querySelector("form[data-editor-orcamento]");
        if (!form || form.dataset.editorIniciado) return;
        form.dataset.editorIniciado = "1";
        const q = sel => form.querySelector(sel);
        (function () {
    const corpo = q("#corpo-itens");
    const template = q("#template-linha-item");
    const btnAdd = q("#btn-add-item");
    const descontoInput = q("[name=desconto_percentual]");
    const maoInput = q("[name=mao_de_obra]");
    const freteInput = q("[name=frete]");
    const custoExtraInput = q("[name=custo_extra]");
    const totalEl = q("#total-estimado");
    const escrever = (sel, texto) => { const el = q(sel); if (el) el.textContent = texto; };
    const totalBrutoEl = q("#total-bruto");
    const totalCustoEl = q("#total-custo");
    const totalLucroEl = q("#total-lucro");

    function numero(valor) { return window.Gestao ? Gestao.lerNumero(valor) : (parseFloat(String(valor || "0").replace(",", ".")) || 0); }
    function formatarMoeda(valor) { return window.Gestao ? Gestao.formatarBRL(valor) : "R$ " + valor.toFixed(2).replace(".", ","); }
    function definir(input, valor) { if (window.Gestao && input.dataset.mascara === "ok") Gestao.definirValor(input, Number(valor) || 0); else input.value = valor; }

    function recalcularTotais() {
        let bruto = 0, custoTotal = 0;
        corpo.querySelectorAll(".linha-item").forEach((linha) => {
            const qtd = numero(linha.querySelector(".campo-quantidade").value);
            const valor = numero(linha.querySelector(".campo-valor").value);
            const custo = numero(linha.querySelector(".campo-custo").value);
            const subtotal = qtd * valor;
            const custoLinha = qtd * custo;
            linha.querySelector(".campo-subtotal").textContent = formatarMoeda(subtotal);
            linha.querySelector(".campo-lucro").textContent = formatarMoeda(subtotal - custoLinha);
            bruto += subtotal;
            custoTotal += custoLinha;
        });
        // A mesma conta de Orcamento.valor_total: itens + mão de obra + frete − desconto.
        const itens = bruto;
        const mao = maoInput ? numero(maoInput.value) : 0;
        const frete = freteInput ? numero(freteInput.value) : 0;
        const antes = itens + mao + frete;
        const pct = Math.min(Math.max(numero(descontoInput.value), 0), 100);
        const desconto = Math.round(antes * pct) / 100;
        const final = Math.max(antes - desconto, 0);
        const custo = custoTotal + (custoExtraInput ? numero(custoExtraInput.value) : 0);
        escrever("#total-itens", formatarMoeda(itens));
        escrever("#total-mao", formatarMoeda(mao));
        escrever("#total-frete", formatarMoeda(frete));
        escrever("#total-desconto", (desconto ? "− " : "") + formatarMoeda(desconto) + (pct ? ` (${String(pct).replace(".", ",")}%)` : ""));
        totalBrutoEl.textContent = formatarMoeda(antes);
        totalCustoEl.textContent = formatarMoeda(custo);
        totalLucroEl.textContent = formatarMoeda(final - custo);
        totalEl.textContent = formatarMoeda(final);
    }

    // Mão de obra / instalação escrita como item: o item tem de ser o objeto.
    const semAcento = t => String(t || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
    const ehMaoDeObra = t => /^\s*(mao\s*de\s*obra|instalacao|montagem|servico de instalacao)\b/.test(semAcento(t));
    const tituloDoOrcamento = () => ((q("[name=titulo]") || {}).value || "").trim();
    let contadorChave = 0;

    function configurarLinha(linha) {
        const origem = linha.querySelector(".campo-origem");
        const produtoSelect = linha.querySelector(".campo-produto");
        const projetoSelect = linha.querySelector(".campo-projeto");
        const descricaoInput = linha.querySelector(".campo-descricao");
        const produtoHidden = linha.querySelector(".campo-produto-hidden");
        const projetoHidden = linha.querySelector(".campo-projeto-hidden");
        const valorInput = linha.querySelector(".campo-valor");
        const custoInput = linha.querySelector(".campo-custo");
        const fotoInput = linha.querySelector(".campo-foto");
        const fotoAtual = linha.querySelector(".campo-foto-atual");
        const fotoImg = linha.querySelector(".item-foto-img");
        const fotoVazia = linha.querySelector(".item-foto-vazia");
        const fotoTirar = linha.querySelector(".item-foto-tirar");
        const dicaMao = linha.querySelector(".item-dica-mao");
        const chave = "k" + (++contadorChave);
        linha.querySelector(".campo-chave").value = chave;
        fotoInput.name = "item_foto_" + chave;
        let previa = "";

        // A foto da linha: a escolhida agora > a que o item já tinha > a do cadastro.
        function mostrarFoto() {
            const arquivo = fotoInput.files && fotoInput.files[0];
            if (previa) { URL.revokeObjectURL(previa); previa = ""; }
            if (arquivo) previa = URL.createObjectURL(arquivo);
            const lista = origem.value === "PRODUTO" ? produtoSelect : (origem.value === "PROJETO" ? projetoSelect : null);
            const opcao = lista && lista.selectedOptions[0];
            const url = previa || (fotoAtual.value && linha.dataset.fotoPropria) || (opcao && opcao.dataset.foto) || linha.dataset.fotoInicial || "";
            if (url) fotoImg.src = url; else fotoImg.removeAttribute("src");
            fotoImg.hidden = !url;
            fotoVazia.hidden = !!url;
            fotoTirar.hidden = !(arquivo || fotoAtual.value);
            linha.classList.toggle("sem-foto", !url);
        }
        function conferirMaoDeObra() {
            const mostrar = origem.value === "AVULSO" && ehMaoDeObra(descricaoInput.value);
            dicaMao.hidden = !mostrar;
            if (mostrar) {
                const t = tituloDoOrcamento();
                dicaMao.querySelector("[data-virar-objeto]").textContent = t && !ehMaoDeObra(t) ? `Usar “${t.slice(0, 40)}” como objeto` : "Escrever o objeto";
                const valor = numero(linha.querySelector(".campo-quantidade").value) * numero(valorInput.value);
                dicaMao.querySelector("[data-mover-mao]").textContent = `Passar ${formatarMoeda(valor)} para Mão de obra`;
            }
        }
        fotoInput.addEventListener("change", () => { fotoAtual.value = fotoAtual.value && !fotoInput.files.length ? fotoAtual.value : ""; linha.classList.remove("pede-foto"); mostrarFoto(); });
        fotoTirar.addEventListener("click", () => { fotoInput.value = ""; fotoAtual.value = ""; delete linha.dataset.fotoPropria; delete linha.dataset.fotoInicial; mostrarFoto(); });
        descricaoInput.addEventListener("input", conferirMaoDeObra);
        dicaMao.querySelector("[data-virar-objeto]").addEventListener("click", () => {
            const t = tituloDoOrcamento();
            descricaoInput.value = t && !ehMaoDeObra(t) ? t.slice(0, 200) : "";
            conferirMaoDeObra();
            linha.classList.add("pede-foto");
            descricaoInput.focus();
            descricaoInput.select();
            if (window.Gestao && Gestao.aviso) Gestao.aviso("Agora o item é o objeto: confira o nome e toque em Foto para pôr a imagem.", "info", 5000);
        });
        dicaMao.querySelector("[data-mover-mao]").addEventListener("click", () => {
            const valor = numero(linha.querySelector(".campo-quantidade").value) * numero(valorInput.value);
            if (maoInput) definir(maoInput, Math.round((numero(maoInput.value) + valor) * 100) / 100);
            linha.remove();
            if (!corpo.querySelector(".linha-item")) {
                const t = tituloDoOrcamento();
                adicionarLinha({ origem: "AVULSO", descricao: t && !ehMaoDeObra(t) ? t : "" });
                corpo.lastElementChild.classList.add("pede-foto");
                corpo.lastElementChild.querySelector(".campo-descricao").focus();
            }
            recalcularTotais();
            if (maoInput) { maoInput.closest(".campo").classList.add("acabou-de-mudar"); }
            if (window.Gestao && Gestao.aviso) Gestao.aviso(`${formatarMoeda(valor)} foi para Mão de obra. Coloque o objeto com foto e o valor dele.`, "ok", 6000);
        });

        function atualizarVisibilidade() {
            const tipo = origem.value;
            produtoSelect.style.display = tipo === "PRODUTO" ? "block" : "none";
            projetoSelect.style.display = tipo === "PROJETO" ? "block" : "none";
            descricaoInput.style.display = tipo === "AVULSO" ? "block" : "none";
            produtoHidden.value = tipo === "PRODUTO" ? produtoSelect.value : "";
            projetoHidden.value = tipo === "PROJETO" ? projetoSelect.value : "";
            mostrarFoto();
            conferirMaoDeObra();
        }

        origem.addEventListener("change", () => { delete linha.dataset.fotoInicial; atualizarVisibilidade(); });
        produtoSelect.addEventListener("change", () => { delete linha.dataset.fotoInicial; mostrarFoto(); });
        projetoSelect.addEventListener("change", () => { delete linha.dataset.fotoInicial; mostrarFoto(); });
        linha._conferir = () => { mostrarFoto(); conferirMaoDeObra(); };
        produtoSelect.addEventListener("change", () => {
            produtoHidden.value = produtoSelect.value;
            const opcao = produtoSelect.selectedOptions[0];
            if (opcao && opcao.dataset.preco) definir(valorInput, opcao.dataset.preco);
            if (opcao && opcao.dataset.custo) definir(custoInput, opcao.dataset.custo);
            recalcularTotais();
        });
        projetoSelect.addEventListener("change", () => {
            projetoHidden.value = projetoSelect.value;
            const opcao = projetoSelect.selectedOptions[0];
            if (opcao && Number(opcao.dataset.preco) > 0 && !numero(valorInput.value)) definir(valorInput, opcao.dataset.preco);
            if (opcao && Number(opcao.dataset.custo) > 0 && !numero(custoInput.value)) definir(custoInput, opcao.dataset.custo);
            recalcularTotais();
        });
        linha.querySelectorAll("input, select").forEach((el) => el.addEventListener("input", recalcularTotais));
        linha.querySelector(".btn-remover-item").addEventListener("click", () => { linha.remove(); recalcularTotais(); });
        linha.querySelector(".btn-m2").addEventListener("click", (e) => abrirM2(linha, e.currentTarget));
        atualizarVisibilidade();
    }

    function adicionarLinha(dados) {
        const fragmento = template.content.cloneNode(true);
        const linha = fragmento.querySelector(".linha-item");
        corpo.appendChild(linha);
        configurarLinha(linha);

        if (dados) {
            const origem = linha.querySelector(".campo-origem");
            origem.value = dados.origem || "AVULSO";
            origem.dispatchEvent(new Event("change"));
            if (dados.origem === "PRODUTO") {
                linha.querySelector(".campo-produto").value = dados.produto_id;
                linha.querySelector(".campo-produto-hidden").value = dados.produto_id;
            }
            if (dados.origem === "PROJETO") {
                linha.querySelector(".campo-projeto").value = dados.projeto_id;
                linha.querySelector(".campo-projeto-hidden").value = dados.projeto_id;
            }
            linha.querySelector(".campo-descricao").value = dados.descricao || "";
            linha.querySelector(".campo-data").value = dados.data_referencia || "";
            linha.querySelector(".campo-quantidade").value = dados.quantidade || 1;
            linha.querySelector(".campo-valor").value = dados.valor_unitario || 0;
            linha.querySelector(".campo-custo").value = dados.custo_unitario || 0;
            if (dados.foto_atual) { linha.querySelector(".campo-foto-atual").value = dados.foto_atual; linha.dataset.fotoPropria = dados.foto_url || ""; }
            else if (dados.foto_url) linha.dataset.fotoInicial = dados.foto_url;
            if (linha._conferir) linha._conferir();
        }
        recalcularTotais();
    }

    btnAdd.addEventListener("click", () => adicionarLinha());
    form._adicionarItem = window.adicionarItemOrcamento = (dados) => { adicionarLinha(dados); corpo.lastElementChild.scrollIntoView({ block: "center", inline: "nearest", behavior: "smooth" }); };

    // Calculadora de m²: largura × altura × preço do m² vira o valor unitário.
    let pop = null;
    function abrirM2(linha, botao) {
        if (pop) pop.remove();
        pop = document.createElement("div");
        pop.className = "m2-pop";
        pop.innerHTML = `<div class="linha-campos">
            <div class="campo"><label>Largura</label><input type="text" data-campo="medida" data-m2="l" value="1"></div>
            <div class="campo"><label>Altura</label><input type="text" data-campo="medida" data-m2="a" value="1"></div>
            <div class="campo"><label>Preço do m²</label><input type="text" data-campo="dinheiro" data-m2="p" value="0"></div></div>
            <div class="m2-total" data-m2-total>1,00 m² · R$ 0,00</div>
            <div class="acoes-linha"><button type="button" class="btn btn-primario btn-mini" data-m2-ok>Usar no item</button><button type="button" class="btn btn-secundario btn-mini" data-m2-fechar>Fechar</button></div>`;
        document.body.appendChild(pop);
        const r = botao.getBoundingClientRect();
        pop.style.top = (window.scrollY + r.bottom + 6) + "px";
        pop.style.left = Math.max(8, Math.min(window.scrollX + r.left, window.scrollX + document.documentElement.clientWidth - 296)) + "px";
        if (window.Gestao) Gestao.aplicar(pop);
        const ler = k => numero(pop.querySelector(`[data-m2="${k}"]`).value);
        const fmt = n => n.toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
        const conta = () => { const area = ler("l") * ler("a"); pop.querySelector("[data-m2-total]").textContent = `${fmt(area)} m² · ${formatarMoeda(area * ler("p"))}`; return area; };
        pop.addEventListener("input", conta);
        pop.querySelector("[data-m2-fechar]").addEventListener("click", () => { pop.remove(); pop = null; });
        pop.querySelector("[data-m2-ok]").addEventListener("click", () => {
            const area = conta();
            definir(linha.querySelector(".campo-valor"), Math.round(area * ler("p") * 100) / 100);
            const desc = linha.querySelector(".campo-descricao");
            const medida = `(${fmt(ler("l"))} × ${fmt(ler("a"))} m = ${fmt(area)} m²)`;
            desc.value = (desc.value.replace(/\s*\([\d.,]+ × [\d.,]+ m = [\d.,]+ m²\)$/, "") + " " + medida).trim().slice(0, 200);
            recalcularTotais();
            pop.remove(); pop = null;
        });
        setTimeout(() => pop && pop.querySelector("input").focus(), 0);
    }
    [descontoInput, maoInput, freteInput, custoExtraInput].forEach(el => el && el.addEventListener("input", recalcularTotais));
    form._recalcular = recalcularTotais;

    // Data com ano de 2 dígitos (26 → 2026): sistema.js cuida de toda data da gestão.

    const itensExistentes = JSON.parse((q("#itens-orcamento") || {}).textContent || "[]");

    if (itensExistentes.length > 0) itensExistentes.forEach((item) => adicionarLinha(item)); else adicionarLinha();
        })();
    }
    window.AkOrcamento = { iniciar };
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => iniciar(document)); else iniciar(document);
    document.addEventListener("janela:pronta", e => iniciar(e.target));
})();
;
/* ---- endereco.js ---- */
/* Endereço do orçamento: CEP -> endereço (ViaCEP), rua -> CEP (ViaCEP),
   endereço -> ponto no mapa (OpenStreetMap/Nominatim) e distância de carro
   até a ArtSkala (OSRM). Tudo direto do navegador, sem chave de API.
   Se a rota falhar, mostra a distância em linha reta (aproximada). */
(function () {
    "use strict";
    function iniciar(raiz) {
    const caixa = (raiz || document).querySelector("[data-endereco]");
    if (!caixa || caixa.dataset.iniciado) return;
    caixa.dataset.iniciado = "1";
    const form = caixa.closest("form");
    const $ = s => caixa.querySelector(s);
    const campo = nome => form.elements[nome];
    const G = window.Gestao;
    const esc = t => String(t == null ? "" : t).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
    const km = n => (Math.round(n * 10) / 10).toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
    const memoria = {
        ler(k, p) { try { const v = localStorage.getItem(k); return v == null ? p : JSON.parse(v); } catch (e) { return p; } },
        gravar(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* */ } },
    };
    const caixaDistancia = $("[data-distancia]");
    const linkRota = $("[data-link-rota]");

    function definir(nome, valor, sobrescrever = true) {
        const el = campo(nome);
        if (!el || valor == null || valor === "") return;
        if (!sobrescrever && el.value.trim()) return;
        el.value = valor;
        el.dispatchEvent(new Event("input", { bubbles: true }));
    }
    function aviso(html, classe = "distancia-vazia") { caixaDistancia.innerHTML = `<div class="${classe}">${html}</div>`; }

    /* ------------------------------------------------- CEP -> endereço */
    let ultimoCep = (campo("cep").value || "").replace(/\D/g, "");
    function buscarCep() {
        const cep = campo("cep").value.replace(/\D/g, "");
        if (cep.length !== 8 || cep === ultimoCep) return;
        ultimoCep = cep;
        aviso("Buscando o endereço do CEP…");
        fetch(`https://viacep.com.br/ws/${cep}/json/`)
            .then(r => r.json())
            .then(d => {
                if (d.erro) { aviso("CEP não encontrado. Confira os números ou procure pela rua."); return; }
                definir("endereco", d.logradouro);
                definir("bairro", d.bairro);
                definir("cidade", d.localidade);
                definir("uf", d.uf);
                if (d.complemento && !campo("complemento").value) campo("complemento").placeholder = d.complemento;
                const numero = campo("numero");
                if (!numero.value) { aviso("Endereço encontrado. Coloque o <b>número</b> para calcular a distância exata."); numero.focus(); }
                else calcular();
            })
            .catch(() => aviso("Não deu para consultar o CEP agora (sem internet?). Preencha à mão."));
    }
    campo("cep").addEventListener("input", buscarCep);
    campo("numero").addEventListener("change", () => calcular());

    /* --------------------------------------------------- rua -> CEP */
    const resultadoRuas = $("[data-resultado-ruas]");
    $("[data-procurar-rua]").addEventListener("click", () => {
        const rua = campo("endereco").value.trim().replace(/^(rua|r\.|avenida|av\.?)\s+/i, "");
        const cidade = campo("cidade").value.trim() || "São Paulo";
        const uf = (campo("uf").value.trim() || "SP").toUpperCase();
        resultadoRuas.hidden = false;
        if (rua.length < 3) {
            resultadoRuas.innerHTML = '<p class="dica-campo">Escreva pelo menos 3 letras do nome da rua no campo "Rua / avenida" e a cidade.</p>';
            campo("endereco").focus();
            return;
        }
        resultadoRuas.innerHTML = '<p class="dica-campo">Procurando…</p>';
        fetch(`https://viacep.com.br/ws/${encodeURIComponent(uf)}/${encodeURIComponent(cidade)}/${encodeURIComponent(rua)}/json/`)
            .then(r => r.json())
            .then(lista => {
                if (!Array.isArray(lista) || !lista.length) {
                    resultadoRuas.innerHTML = `<p class="dica-campo">Nenhuma rua "${esc(rua)}" em ${esc(cidade)}/${esc(uf)}. Confira o nome e a cidade.</p>`;
                    return;
                }
                resultadoRuas.innerHTML = `<p class="dica-campo">${lista.length} resultado${lista.length > 1 ? "s" : ""}: escolha o certo (a faixa de números aparece ao lado).</p>` +
                    '<ul class="ruas">' + lista.slice(0, 30).map((d, i) =>
                        `<li><button type="button" data-rua="${i}"><strong>${esc(d.logradouro)}</strong><span>${esc([d.complemento, d.bairro, d.localidade + "/" + d.uf].filter(Boolean).join(" · "))}</span><code>${esc(d.cep)}</code></button></li>`
                    ).join("") + "</ul>";
                resultadoRuas.querySelectorAll("[data-rua]").forEach(b => b.addEventListener("click", () => {
                    const d = lista[Number(b.dataset.rua)];
                    ultimoCep = d.cep.replace(/\D/g, "");
                    definir("cep", d.cep);
                    definir("endereco", d.logradouro);
                    definir("bairro", d.bairro);
                    definir("cidade", d.localidade);
                    definir("uf", d.uf);
                    resultadoRuas.hidden = true;
                    if (!campo("numero").value) { aviso("Rua escolhida. Coloque o <b>número</b> para calcular a distância."); campo("numero").focus(); }
                    else calcular();
                }));
            })
            .catch(() => { resultadoRuas.innerHTML = '<p class="dica-campo">Não deu para procurar agora. Tente de novo em instantes.</p>'; });
    });

    /* ------------------------------------------- endereço -> mapa */
    const textoEndereco = () => [
        [campo("endereco").value, campo("numero").value].filter(Boolean).join(", "),
        campo("bairro").value, [campo("cidade").value, campo("uf").value].filter(Boolean).join(" - "), "Brasil",
    ].filter(Boolean).join(", ");

    function geocodificar(parametros) {
        const url = "https://nominatim.openstreetmap.org/search?format=jsonv2&limit=1&countrycodes=br&accept-language=pt-BR&" + new URLSearchParams(parametros);
        return fetch(url, { headers: { Accept: "application/json" } })
            .then(r => r.json())
            .then(l => (l && l[0] ? { lat: parseFloat(l[0].lat), lng: parseFloat(l[0].lon), nome: l[0].display_name } : null));
    }
    function pontoDoCliente() {
        const rua = [campo("numero").value, campo("endereco").value].filter(Boolean).join(" ");
        const cidade = campo("cidade").value, uf = campo("uf").value, cep = campo("cep").value;
        const tentativas = [];
        if (campo("endereco").value) tentativas.push({ street: rua, city: cidade, state: uf, country: "Brasil" });
        if (campo("endereco").value) tentativas.push({ q: textoEndereco() });
        if (cep.replace(/\D/g, "").length === 8) tentativas.push({ postalcode: cep, country: "Brasil" });
        if (campo("bairro").value) tentativas.push({ q: [campo("bairro").value, cidade, uf, "Brasil"].join(", ") });
        const proxima = i => (i >= tentativas.length ? Promise.resolve(null)
            : geocodificar(tentativas[i]).then(p => p || proxima(i + 1)).catch(() => proxima(i + 1)));
        return proxima(0);
    }
    function pontoDaLoja() {
        const lat = parseFloat(caixa.dataset.origemLat), lng = parseFloat(caixa.dataset.origemLng);
        if (Number.isFinite(lat) && Number.isFinite(lng)) return Promise.resolve({ lat, lng });
        const guardado = memoria.ler("ak-origem", null);
        if (guardado && guardado.endereco === caixa.dataset.origemEndereco) return Promise.resolve(guardado);
        return geocodificar({ q: caixa.dataset.origemEndereco + ", Brasil" }).then(p => {
            if (p) memoria.gravar("ak-origem", { ...p, endereco: caixa.dataset.origemEndereco });
            return p;
        });
    }
    function linhaReta(a, b) {
        const R = 6371, rad = x => x * Math.PI / 180;
        const dLat = rad(b.lat - a.lat), dLng = rad(b.lng - a.lng);
        const h = Math.sin(dLat / 2) ** 2 + Math.cos(rad(a.lat)) * Math.cos(rad(b.lat)) * Math.sin(dLng / 2) ** 2;
        return 2 * R * Math.asin(Math.sqrt(h));
    }
    function rota(a, b) {
        return fetch(`https://router.project-osrm.org/route/v1/driving/${a.lng},${a.lat};${b.lng},${b.lat}?overview=false`)
            .then(r => r.json())
            .then(d => (d.code === "Ok" && d.routes && d.routes[0] ? { km: d.routes[0].distance / 1000, min: Math.round(d.routes[0].duration / 60) } : null));
    }

    let calculando = false;
    function calcular() {
        if (calculando) return;
        if (!campo("endereco").value && campo("cep").value.replace(/\D/g, "").length !== 8) {
            aviso("Preencha o CEP ou a rua para calcular a distância.");
            return;
        }
        calculando = true;
        aviso("Calculando a distância até a ArtSkala…");
        Promise.all([pontoDaLoja(), pontoDoCliente()])
            .then(([loja, cliente]) => {
                if (!loja || !cliente) { aviso("Não achei esse endereço no mapa. Confira rua, número e cidade."); return; }
                const reta = linhaReta(loja, cliente);
                return rota(loja, cliente).catch(() => null).then(r => {
                    const distancia = r ? r.km : reta * 1.3;
                    salvar(cliente, distancia, r ? r.min : null);
                    caixaDistancia.innerHTML = `<div class="distancia-numero"><strong>${km(distancia)} km</strong>
                        <span>${r ? `de carro até a ArtSkala · ~${r.min} min` : "aproximado (rota indisponível agora)"} · em linha reta ${km(reta)} km</span></div>`;
                });
            })
            .catch(() => aviso("Não deu para calcular agora (sem internet?). Tente de novo."))
            .finally(() => { calculando = false; atualizarLink(); atualizarDeslocamento(); });
    }
    function salvar(ponto, distancia, minutos) {
        $("[data-lat]").value = ponto.lat.toFixed(6);
        $("[data-lng]").value = ponto.lng.toFixed(6);
        $("[data-km]").value = (Math.round(distancia * 10) / 10).toFixed(1);
        $("[data-min]").value = minutos == null ? "" : String(minutos);
        form.dataset.alterado = "1";
    }
    function atualizarLink() {
        const destino = textoEndereco();
        const tem = campo("endereco").value || campo("cep").value;
        linkRota.hidden = !tem;
        if (tem) linkRota.href = "https://www.google.com/maps/dir/?api=1&travelmode=driving&origin=" + encodeURIComponent(caixa.dataset.origemEndereco) + "&destination=" + encodeURIComponent(destino);
    }
    $("[data-calcular-distancia]").addEventListener("click", calcular);
    ["endereco", "numero", "bairro", "cidade", "uf"].forEach(n => campo(n).addEventListener("input", atualizarLink));
    atualizarLink();

    /* --------------------------------------------- deslocamento */
    const valorKm = $("[data-valor-km]"), viagens = $("[data-viagens]"), totalEl = $("[data-total-deslocamento]"), botaoAdd = $("[data-add-deslocamento]");
    const guardadoKm = memoria.ler("ak-valor-km", null);
    if (guardadoKm != null) valorKm.value = String(guardadoKm);
    function contaDeslocamento() {
        const distancia = parseFloat($("[data-km]").value) || 0;
        const idas = Math.max(1, parseInt(String(viagens.value).replace(/\D/g, ""), 10) || 1);
        const preco = G ? G.lerNumero(valorKm.value) : parseFloat(valorKm.value) || 0;
        return { distancia, idas, preco, rodado: distancia * 2 * idas, total: distancia * 2 * idas * preco };
    }
    function atualizarDeslocamento() {
        const c = contaDeslocamento();
        totalEl.textContent = G ? G.formatarBRL(c.total) : "R$ " + c.total.toFixed(2);
        botaoAdd.disabled = !(c.distancia > 0 && c.preco > 0);
        botaoAdd.title = c.distancia ? `${km(c.rodado)} km rodados (${c.idas}× ida e volta)` : "Calcule a distância primeiro";
    }
    [valorKm, viagens].forEach(el => el.addEventListener("input", () => {
        if (el === valorKm && G) memoria.gravar("ak-valor-km", G.lerNumero(valorKm.value));
        atualizarDeslocamento();
    }));
    botaoAdd.addEventListener("click", () => {
        const c = contaDeslocamento();
        if (!(c.total > 0)) return;
        const valor = Math.round(c.total * 100) / 100;
        const frete = form.querySelector("[name=frete]");
        if (frete) {
            // Vai para o campo "Frete / deslocamento" (cobrado no total), não vira item.
            if (G && frete.dataset.mascara === "ok") G.definirValor(frete, valor); else frete.value = valor.toFixed(2);
            frete.dispatchEvent(new Event("input", { bubbles: true }));
            frete.title = `${km(c.rodado)} km rodados (${c.idas}× ida e volta)`;
            botaoAdd.textContent = "✓ No frete";
        } else {
            const adicionar = form._adicionarItem || window.adicionarItemOrcamento;
            if (typeof adicionar !== "function") return;
            adicionar({ origem: "AVULSO", descricao: `Deslocamento — ${km(c.rodado)} km (${c.idas}× ida e volta)`.slice(0, 200),
                        quantidade: 1, valor_unitario: valor, custo_unitario: 0 });
            botaoAdd.textContent = "✓ Colocado nos itens";
        }
        setTimeout(() => { botaoAdd.textContent = "Usar no frete"; }, 2500);
    });
    setTimeout(atualizarDeslocamento, 0);
    }
    window.AkEndereco = { iniciar };
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => iniciar(document)); else iniciar(document);
    document.addEventListener("janela:pronta", e => iniciar(e.target));
})();
;
/* ---- cliente-escolha.js ---- */
/* ArtSkala · Gestão — o cliente na tela do orçamento.
 *
 * Os próprios campos do cliente (nome, CPF/CNPJ, celular, e-mail) procuram
 * nos clientes salvos enquanto se digita: a lista aparece embaixo do campo,
 * setas + Enter escolhem, e o cadastro preenche os dados do cliente e o
 * endereço do orçamento. "Trocar cliente" volta para a procura. Sem escolher
 * ninguém, o servidor acha (CPF/CNPJ, celular ou e-mail) ou cria o cliente
 * ao salvar (core/clientes.py) — a faixa embaixo dos campos avisa qual vai ser.
 * Com o cliente escolhido, o que for mudado nestes campos atualiza o cadastro.
 */
(function () {
    "use strict";
    const ENDERECO = ["cep", "endereco", "numero", "complemento", "bairro", "cidade", "uf"];

    function iniciar(raiz) {
    const caixa = (raiz || document).querySelector("[data-cliente-escolha]");
    if (!caixa || caixa.dataset.iniciado) return;
    caixa.dataset.iniciado = "1";
    const form = caixa.closest("form");
    const $ = sel => caixa.querySelector(sel);
    const campoId = $("[data-cliente-id]");
    const lista = $("[data-cliente-resultados]");
    const escolhido = $("[data-cliente-escolhido]");
    const situacao = $("[data-cliente-situacao]");
    const campos = Array.from(caixa.querySelectorAll("[data-cliente-procura]"));
    const urlCliente = caixa.dataset.urlCliente || "";
    let itens = [], atual = 0, relogio = null, controle = null, ativo = null, cliente = null, mexeu = false;

    const digitos = v => String(v || "").replace(/\D/g, "");
    const valor = nome => ((form.elements[nome] || {}).value || "").trim();

    function definir(nome, v, sobrescrever) {
        const campo = form.elements[nome];
        if (!campo || v == null || v === "") return;
        if (!sobrescrever && campo.value.trim()) return;
        campo.value = v;          // o cadastro já vem formatado (CPF, celular, CEP)
        campo.dispatchEvent(new Event("input", { bubbles: true }));
        campo.dispatchEvent(new Event("change", { bubbles: true }));
    }

    function iniciais(nome) {
        return (nome || "?").split(/\s+/).filter(Boolean).slice(0, 2).map(p => p[0]).join("").toUpperCase();
    }

    function mostrarEscolhido(c) {
        cliente = c;
        $("[data-cliente-nome]").textContent = c.nome;
        $("[data-cliente-resumo]").textContent = [c.tipo, c.resumo].filter(Boolean).join(" · ") || "Cliente salvo";
        $("[data-cliente-iniciais]").textContent = iniciais(c.nome);
        const abrir = $("[data-cliente-abrir]");
        if (urlCliente && c.id) { abrir.href = urlCliente + c.id + "/"; abrir.hidden = false; } else { abrir.hidden = true; }
        escolhido.hidden = false;
        fechar();
        pintarSituacao();
    }

    function escolher(c, preencher) {
        campoId.value = c.id;
        mexeu = false;
        if (preencher) {
            definir("cliente_nome", c.nome, true);
            definir("cliente_documento", c.documento, true);
            definir("cliente_telefone", c.telefone, true);
            definir("cliente_email", c.email, true);
            // endereço: o do cadastro entra inteiro quando o orçamento ainda não tem rua
            // (cidade e UF já vêm "São Paulo/SP" no orçamento novo)
            const semRua = !valor("endereco");
            if (semRua && (c.endereco || c.cidade)) ENDERECO.forEach(k => { if (c[k]) definir(k, c[k], true); });
            else ENDERECO.forEach(k => definir(k, c[k], false));
            form.dataset.alterado = "1";
            if (window.Gestao) Gestao.aviso("Cliente escolhido: " + c.nome, "ok", 2600);
        }
        mostrarEscolhido(c);
    }

    function fechar() {
        lista.hidden = true;
        campos.forEach(c => c.setAttribute("aria-expanded", "false"));
    }

    function pintarSituacao() {
        let html = "";
        if (campoId.value && cliente) {
            if (mexeu) html = `<strong>Cadastro de ${esc(cliente.nome)}:</strong> o que você mudou aqui atualiza o cadastro ao salvar.`;
        } else if (campos.some(c => c.value.trim())) {
            const nome = valor("cliente_nome");
            html = nome
                ? `<strong>Cliente novo:</strong> ${esc(nome)} entra em Clientes ao salvar o orçamento.`
                : "Escreva o nome do cliente: ele entra em Clientes ao salvar o orçamento.";
        }
        situacao.innerHTML = html;
        situacao.hidden = !html;
        situacao.classList.toggle("novo", !campoId.value);
    }

    function esc(t) {
        return String(t).replace(/[&<>"']/g, ch => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]));
    }

    // o mesmo CPF/CNPJ, celular ou e-mail já salvo vem primeiro na lista
    function mesmo(c) {
        const doc = digitos(valor("cliente_documento")), tel = digitos(valor("cliente_telefone"));
        const mail = valor("cliente_email").toLowerCase();
        if (doc.length >= 11 && digitos(c.documento) === doc) return "Mesmo CPF/CNPJ";
        if (tel.length >= 10 && digitos(c.telefone).endsWith(tel.slice(-10))) return "Mesmo celular";
        if (mail.includes("@") && (c.email || "").toLowerCase() === mail) return "Mesmo e-mail";
        return "";
    }

    function desenhar() {
        lista.textContent = "";
        if (!ativo || campoId.value) { fechar(); return; }
        const casa = ativo.closest(".campo");
        if (casa && lista.parentNode !== casa) casa.appendChild(lista);
        itens = itens.map(c => Object.assign(c, { _mesmo: mesmo(c) }))
            .sort((a, b) => (b._mesmo ? 1 : 0) - (a._mesmo ? 1 : 0));
        if (!itens.length) { fechar(); return; }
        const cab = document.createElement("li");
        cab.className = "cabeca";
        cab.textContent = itens.length === 1 ? "Já está salvo:" : "Clientes salvos:";
        lista.appendChild(cab);
        itens.forEach((c, i) => {
            const li = document.createElement("li");
            const b = document.createElement("button");
            b.type = "button";
            b.setAttribute("role", "option");
            b.className = i === atual ? "ativo" : "";
            const av = document.createElement("span");
            av.className = "avatar-inicial cliente";
            av.textContent = iniciais(c.nome);
            const texto = document.createElement("span");
            const forte = document.createElement("strong");
            forte.textContent = c.nome;
            const sub = document.createElement("small");
            sub.textContent = [c._mesmo, c.tipo, c.resumo].filter(Boolean).join(" · ");
            texto.append(forte, sub);
            const usar = document.createElement("span");
            usar.className = "usar";
            usar.textContent = "Usar";
            b.append(av, texto, usar);
            b.addEventListener("mousedown", e => e.preventDefault());     // não tira o foco do campo
            b.addEventListener("click", () => escolher(c, true));
            li.appendChild(b);
            lista.appendChild(li);
        });
        const li = document.createElement("li");
        const novo = document.createElement("button");
        novo.type = "button";
        novo.className = "novo";
        const nome = valor("cliente_nome");
        novo.textContent = nome ? `Nenhum destes: “${nome}” é cliente novo` : "Nenhum destes: é um cliente novo";
        novo.addEventListener("mousedown", e => e.preventDefault());
        novo.addEventListener("click", () => { fechar(); pintarSituacao(); });
        li.appendChild(novo);
        lista.appendChild(li);
        lista.hidden = false;
        ativo.setAttribute("aria-expanded", "true");
    }

    function termo(campo) {
        const v = campo.value.trim();
        const tipo = campo.dataset.clienteProcura;
        if (tipo === "documento" || tipo === "telefone") { const d = digitos(v); return d.length >= 3 ? d : ""; }
        return v.length >= 2 ? v : "";
    }

    function buscar(campo) {
        clearTimeout(relogio);
        const t = termo(campo);
        if (!t) { itens = []; fechar(); return; }
        relogio = setTimeout(() => {
            if (controle) controle.abort();
            controle = new AbortController();
            fetch(caixa.dataset.urlBusca + "?q=" + encodeURIComponent(t), { signal: controle.signal, headers: { Accept: "application/json" }, credentials: "same-origin" })
                .then(r => (r.ok ? r.json() : Promise.reject(r.status)))
                .then(d => { if (ativo !== campo || campoId.value) return; itens = d.clientes || []; atual = 0; desenhar(); })
                .catch(erro => { if (erro && erro.name === "AbortError") return; itens = []; fechar(); });
        }, 200);
    }

    campos.forEach(campo => {
        campo.setAttribute("aria-expanded", "false");
        campo.addEventListener("input", e => {
            if (campoId.value) { if (e.isTrusted) { mexeu = true; pintarSituacao(); } return; }
            ativo = campo;
            if (e.isTrusted) buscar(campo);
            pintarSituacao();
        });
        campo.addEventListener("focus", () => { if (!campoId.value && termo(campo)) { ativo = campo; buscar(campo); } });
        campo.addEventListener("keydown", e => {
            if (lista.hidden || ativo !== campo) return;
            if (e.key === "ArrowDown") { e.preventDefault(); atual = Math.min(itens.length - 1, atual + 1); desenhar(); }
            else if (e.key === "ArrowUp") { e.preventDefault(); atual = Math.max(0, atual - 1); desenhar(); }
            else if (e.key === "Enter") { e.preventDefault(); if (itens[atual]) escolher(itens[atual], true); }
            else if (e.key === "Escape") { e.preventDefault(); fechar(); }
            else if (e.key === "Tab") fechar();
        });
    });
    document.addEventListener("click", e => { if (!caixa.contains(e.target)) fechar(); });
    $("[data-cliente-trocar]").addEventListener("click", () => {
        campoId.value = "";
        cliente = null;
        mexeu = false;
        escolhido.hidden = true;
        ["cliente_nome", "cliente_documento", "cliente_telefone", "cliente_email"].forEach(n => { if (form.elements[n]) form.elements[n].value = ""; });
        form.dataset.alterado = "1";
        pintarSituacao();
        const nome = form.elements.cliente_nome;
        if (nome) nome.focus();
    });

    const inicial = JSON.parse((caixa.querySelector("#cliente-inicial") || {}).textContent || "null");
    if (inicial && inicial.id) escolher(inicial, !form.elements.cliente_nome.value.trim());
    else pintarSituacao();
    }
    window.AkClienteEscolha = { iniciar };
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => iniciar(document)); else iniciar(document);
    document.addEventListener("janela:pronta", e => iniciar(e.target));
})();
;
/* ---- diario.js ---- */
/* Diário de bordo: o sino ao vivo (core/diario.py, core/views_diario.py).

   - Pergunta ao servidor (o "pulso") a cada 15 s com a aba à vista e a
     pessoa mexendo, 45 s parada, 60 s com a aba escondida.
   - Chegou aviso novo: o sino chacoalha, toca o som (sintetizado, sem
     arquivo), aparece um cartão com "Ver", o número entra no sino e no
     título da aba. Com a aba escondida e a permissão dada, avisa no aparelho.
   - O som só toca depois do primeiro toque ou tecla na página (regra dos
     navegadores); o que chegar antes fica guardado 90 s e toca no toque.
   - Som e aviso no aparelho ligam e desligam neste aparelho ("ak-som").
   - Com várias abas abertas, o som toca uma vez só.
   - Na lista ou na tela do orçamento que mudou, os blocos se refazem sozinhos
     (menos se tiver janela aberta, campo em edição ou formulário alterado).
*/
(function () {
    "use strict";
    // os scripts da gestão carregam no <head>: o <body> só existe no iniciar()
    let URL_PULSO = "", USUARIO = "", CHAVE_ANUNCIADO = "", CHAVE_SOM = "", tituloBase = document.title;
    const $ = (s, r = document) => r.querySelector(s);
    const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
    const ler = k => { try { return localStorage.getItem(k); } catch (e) { return null; } };
    const guardar = (k, v) => { try { localStorage.setItem(k, v); } catch (e) { /* sem armazenamento */ } };
    const ICONES = () => { const u = $("link[rel=preload][as=image]"); return u ? u.getAttribute("href") : ""; };
    const icone = nome => `<svg class="ic" aria-hidden="true" focusable="false"><use href="${ICONES()}#${nome}"></use></svg>`;

    /* ------------------------------------------------------------ o som */
    // notas (Hz), atraso (s), duração (s). Boa notícia sobe; atenção desce; o resto é um toque leve.
    const SONS = {
        sucesso: [[659.25, 0, 0.26], [830.61, 0.1, 0.26], [987.77, 0.2, 0.3], [1318.51, 0.32, 0.6]],
        alerta: [[880, 0, 0.24], [698.46, 0.19, 0.42]],
        info: [[987.77, 0, 0.14], [1318.51, 0.09, 0.28]],
    };
    let ctx = null, guardado = null, ultimoSom = 0;

    function somLigado() { return ler("ak-som") !== "off"; }

    function voz(c, freq, ini, dur, forca, tipo) {
        const o = c.createOscillator(), g = c.createGain();
        o.type = tipo;
        o.frequency.value = freq;
        g.gain.setValueAtTime(0.0001, ini);
        g.gain.exponentialRampToValueAtTime(Math.max(0.0002, 0.28 * forca), ini + 0.014);
        g.gain.exponentialRampToValueAtTime(0.0001, ini + dur);
        o.connect(g);
        g.connect(c.destination);
        o.start(ini);
        o.stop(ini + dur + 0.05);
    }

    function tocarAgora(tipo) {
        if (!ctx || ctx.state !== "running") return false;
        const t0 = ctx.currentTime + 0.02;
        (SONS[tipo] || SONS.info).forEach(([f, atraso, dur]) => {
            voz(ctx, f, t0 + atraso, dur, 1, "sine");
            voz(ctx, f * 2, t0 + atraso, dur * 0.8, 0.4, "triangle");
        });
        return true;
    }

    function tocar(tipo, forcar) {
        if (!forcar && !somLigado()) return;
        const agora = Date.now();
        if (!forcar && agora - ultimoSom < 1800) return;
        ultimoSom = agora;
        if (tocarAgora(tipo)) return;
        guardado = { tipo, ate: agora + 90000 };
        if (ctx && ctx.state === "suspended") ctx.resume().then(soltarGuardado).catch(() => {});
    }

    function soltarGuardado() {
        if (guardado && Date.now() < guardado.ate && tocarAgora(guardado.tipo)) guardado = null;
        else if (guardado && Date.now() >= guardado.ate) guardado = null;
    }

    // o navegador só deixa tocar depois de um gesto: o primeiro toque liga o som
    function destravar() {
        const A = window.AudioContext || window.webkitAudioContext;
        if (!A) return;
        if (!ctx) { try { ctx = new A(); } catch (e) { return; } }
        if (ctx.state === "suspended") ctx.resume().then(soltarGuardado).catch(() => {});
        else soltarGuardado();
    }
    ["pointerdown", "keydown", "touchend"].forEach(ev => document.addEventListener(ev, destravar, { passive: true, capture: true }));

    /* ---------------------------------------------- som e aviso: botões */
    function podePedirAviso() { return "Notification" in window && Notification.permission === "default"; }

    function pintarControles() {
        const ligado = somLigado();
        $$("[data-som-alternar]").forEach(b => {
            b.setAttribute("aria-pressed", String(ligado));
            b.classList.toggle("desligado", !ligado);
            const r = $("[data-som-rotulo]", b);
            if (r) r.textContent = ligado ? "Som ligado" : "Som desligado";
        });
        $$("[data-notificacao-pedir]").forEach(b => { b.hidden = !podePedirAviso(); });
    }

    /* ------------------------------------------------------------- o sino */
    // CHAVE_ANUNCIADO: o último aviso que este aparelho já viu; CHAVE_SOM: o último que já
    // tocou (uma vez só entre as abas). As duas são por pessoa.
    let conhecido = null;
    let estado = { nao_lidos: 0, urgentes: 0, criticos: 0 };

    function rotulo(d) {
        const partes = [];
        if (d.nao_lidos) partes.push(`${d.nao_lidos} novidade${d.nao_lidos > 1 ? "s" : ""}`);
        if (d.urgentes) partes.push(`${d.urgentes} pede${d.urgentes > 1 ? "m" : ""} você`);
        return "Diário de bordo: " + (partes.length ? partes.join(", ") : "tudo em dia");
    }

    function pintar(d) {
        estado = Object.assign({}, estado, d);
        const n = estado.nao_lidos || 0;
        const texto = n > 99 ? "99+" : String(n);
        $$("[data-sino-num]").forEach(el => { el.hidden = !n; el.textContent = n ? texto : ""; });
        $$("[data-sino]").forEach(b => {
            b.classList.toggle("tem-urgente", estado.urgentes > 0);
            b.classList.toggle("tem-critico", estado.criticos > 0);
            b.setAttribute("aria-label", rotulo(estado));
            b.title = rotulo(estado);
        });
        $$("[data-diario-pendencias]").forEach(el => {
            el.hidden = !estado.urgentes;
            el.textContent = estado.urgentes || "";
            el.classList.toggle("critico", estado.criticos > 0);
        });
        document.title = (n ? `(${texto}) ` : "") + tituloBase;
    }

    function chacoalhar() {
        $$("[data-sino]").forEach(b => { b.classList.remove("chacoalha"); void b.offsetWidth; b.classList.add("chacoalha"); });
    }

    function sumir(el) {
        if (!el.isConnected || el.classList.contains("saindo")) return;
        el.classList.add("saindo");
        setTimeout(() => el.remove(), 260);
    }

    function cartao(a) {
        let caixa = $(".diario-cartoes");
        if (!caixa) {
            caixa = document.createElement("div");
            caixa.className = "diario-cartoes";
            caixa.setAttribute("aria-live", "polite");
            document.body.appendChild(caixa);
        }
        const el = document.createElement("div");
        el.className = "diario-cartao " + (a.nivel || "info");
        el.setAttribute("role", "status");
        el.innerHTML = `<span class="diario-icone">${icone(a.icone || "bell")}</span>
            <div class="diario-miolo"><strong></strong><small></small></div>
            <div class="diario-cartao-acoes">${a.url ? '<a class="btn btn-mini btn-primario" href="">Ver</a>' : ""}
            <button type="button" class="btn-icone" aria-label="Fechar">${icone("x-lg")}</button></div>`;
        $("strong", el).textContent = a.titulo;
        $("small", el).textContent = a.texto || "";
        if (a.url) $("a", el).href = a.url;
        $("button", el).addEventListener("click", () => sumir(el));
        caixa.appendChild(el);
        while (caixa.children.length > 3) caixa.firstElementChild.remove();
        setTimeout(() => sumir(el), a.nivel === "sucesso" ? 16000 : 11000);
    }

    function notificar(a) {
        if (!("Notification" in window) || Notification.permission !== "granted" || !document.hidden) return;
        // com o aviso no celular ligado neste aparelho, quem avisa é o push (sem repetir)
        if (window.Gestao && Gestao.aparelho && Gestao.aparelho.ligado()) return;
        try {
            const marca = $("link[rel=apple-touch-icon]");
            const n = new Notification(a.titulo, { body: a.texto || "", tag: "ak-diario-" + a.id, icon: marca ? marca.href : undefined });
            n.onclick = () => { window.focus(); if (a.url) location.href = a.url; n.close(); };
        } catch (e) { /* no Android o aviso do aparelho pede app instalado: ficam o som e o cartão */ }
    }

    const TELA_ORCAMENTO = "#lista-orcamentos, .ak-pipeline, .conteudo > .cabecalho-pagina, .fases-orcamento, .acoes-orcamento";

    function refazerTela(avisos) {
        const J = window.Gestao && window.Gestao.janela;
        if (!J || !J.atualizar) return;
        if ($("dialog[open]") || $$("form[data-alterado]").length) return;
        const foco = document.activeElement;
        if (foco && foco.matches && foco.matches("input, textarea, select, [contenteditable=true]")) return;
        const m = location.pathname.match(/\/orcamentos\/(\d+)\/?$/);
        if (m && avisos.some(a => String(a.orcamento) === m[1])) J.atualizar(TELA_ORCAMENTO);
        else if ($("#lista-orcamentos") && avisos.some(a => a.orcamento)) J.atualizar("#lista-orcamentos, .ak-pipeline");
        else if ($(".diario-grade")) J.atualizar(".diario-grade");
    }

    /* --------------------------------------- o cliente lendo, ao vivo */
    // d.ao_vivo: quem está com a proposta ou o contrato aberto agora (core/ao_vivo.py)
    let aoVivo = [], timerAcomp = null, acompEmVoo = false;
    const esc = t => String(t == null ? "" : t).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

    function detalhe(v) {
        return [v.referencia, `${v.progresso}% lido`, v.trecho, v.tempo, v.aparelho].filter(Boolean).join(" · ");
    }

    function pintarAoVivo(lista) {
        aoVivo = Array.isArray(lista) ? lista : [];
        const n = aoVivo.length;
        $$("[data-ao-vivo-pilula]").forEach(p => {
            if (!p.dataset.padrao) p.dataset.padrao = p.getAttribute("href") || "";
            p.hidden = !n;
            if (!n) return;
            const um = n === 1 ? aoVivo[0] : null;
            const texto = um ? `${um.frase.replace(/ está /, " ")} · ${um.progresso}%` : `${n} clientes agora`;
            const t = $("[data-ao-vivo-texto]", p);
            if (t) t.textContent = p.classList.contains("compacta") ? String(n) : texto;
            p.title = aoVivo.map(v => `${v.frase} (${detalhe(v)})`).join("\n");
            p.setAttribute("aria-label", "Ao vivo: " + aoVivo.map(v => v.frase).join("; "));
            p.href = um ? um.url : p.dataset.padrao;
            p.classList.toggle("preenchendo", aoVivo.some(v => v.estado === "preenchendo"));
        });
        $$("[data-ao-vivo-lista]").forEach(caixa => {
            caixa.hidden = !n;
            caixa.innerHTML = n ? `<div class="ao-vivo-cabeca"><i class="ponto-vivo" aria-hidden="true"></i>Agora</div>` + aoVivo.map(v => `
                <a class="ao-vivo-item${v.estado === "preenchendo" ? " preenchendo" : ""}${v.estado === "parado" || v.estado === "oculto" ? " parado" : ""}" href="${esc(v.url)}">
                    <span class="diario-icone">${icone(v.tipo === "proposta" ? "file-earmark-text" : "pen")}</span>
                    <span class="ao-vivo-miolo"><strong>${esc(v.frase)}</strong><small>${esc(detalhe(v))}</small>
                    <span class="acomp-barra"><span style="width:${Number(v.progresso) || 0}%"></span></span></span>
                </a>`).join("") : "";
        });
        // um ponto na linha da lista de orçamentos
        const porOrc = {};
        aoVivo.forEach(v => { if (!porOrc[v.orcamento]) porOrc[v.orcamento] = v; });
        $$("[data-orcamento-linha]").forEach(linha => {
            const v = porOrc[linha.dataset.orcamentoLinha];
            linha.classList.toggle("ao-vivo", !!v);
            let selo = $(".ao-vivo-selo", linha);
            if (v && !selo) {
                const onde = $(".linha-titulo, .mobile-card-titulo", linha);
                if (!onde) return;
                selo = document.createElement("span");
                selo.className = "ao-vivo-selo";
                onde.insertAdjacentElement("afterend", selo);
            }
            if (selo && !v) { selo.remove(); return; }
            if (selo) {
                const pct = Number(v.progresso) || 0;
                const verbo = v.estado === "preenchendo" ? (v.tipo === "proposta" ? "respondendo" : "assinando") : pct ? "lendo" : "abriu";
                selo.innerHTML = `<i class="ponto-vivo" aria-hidden="true"></i>${verbo} ${pct ? pct + "%" : "agora"}`;
                selo.title = v.frase;
            }
        });
        // a tela do orçamento que está sendo lido se atualiza sozinha
        const card = $("#acompanhamento[data-acompanhamento]");
        if (card) {
            const m = location.pathname.match(/\/orcamentos\/(\d+)\/?$/);
            const lendoEste = m && aoVivo.some(v => String(v.orcamento) === m[1]);
            if (lendoEste || card.dataset.vivo === "1") agendarAcomp(lendoEste && card.dataset.vivo !== "1" ? 150 : null);
        }
    }

    function agendarAcomp(ms) {
        clearTimeout(timerAcomp);
        const card = $("#acompanhamento[data-acompanhamento]");
        if (!card) return;
        const vivo = card.dataset.vivo === "1";
        timerAcomp = setTimeout(atualizarAcomp, ms != null ? ms : (document.hidden ? 60000 : vivo ? 5000 : 20000));
    }

    async function atualizarAcomp() {
        const card = $("#acompanhamento[data-acompanhamento]");
        if (!card || acompEmVoo) return;
        if (document.hidden) { agendarAcomp(); return; }
        acompEmVoo = true;
        try {
            const r = await fetch(card.dataset.acompanhamento, { credentials: "same-origin", cache: "no-store" });
            if (r.ok) {
                const doc = new DOMParser().parseFromString(await r.text(), "text/html");
                const novo = $("#acompanhamento", doc);
                const atual = $("#acompanhamento");
                if (novo && atual) {
                    const aberto = $("details[open]", atual);
                    if (aberto) { const d = $("details", novo); if (d) d.open = true; }
                    atual.replaceWith(novo);
                }
            }
        } catch (e) { /* tenta de novo no próximo */ }
        finally {
            acompEmVoo = false;
            agendarAcomp();
        }
    }

    function receber(d) {
        conhecido = d.ultimo;
        pintarAoVivo(d.ao_vivo || []);
        const novos = d.novos || [];
        const recentes = novos.filter(a => a.recente);
        if (novos.length) chacoalhar();
        if (recentes.length) {
            if (!document.hidden) recentes.slice(-3).forEach(cartao);
            const maior = Math.max.apply(null, recentes.map(a => a.id));
            if (Number(ler(CHAVE_SOM) || 0) < maior) {
                guardar(CHAVE_SOM, String(maior));
                const nivel = recentes.some(a => a.nivel === "sucesso") ? "sucesso"
                    : recentes.some(a => a.nivel === "alerta") ? "alerta" : "info";
                tocar(nivel);
                recentes.slice(-3).forEach(notificar);
            }
            refazerTela(recentes);
        }
        if (Number(ler(CHAVE_ANUNCIADO) || 0) < d.ultimo) guardar(CHAVE_ANUNCIADO, String(d.ultimo));
        pintar(d);
    }

    /* --------------------------------------------------------- o pulso */
    let timer = null, falhas = 0, ativoEm = Date.now(), parado = false, emVoo = false;

    function intervalo() {
        if (document.hidden) return 60000;
        if (aoVivo.length) return 5000;          // alguém lendo agora: acompanha de perto
        return Date.now() - ativoEm > 75000 ? 45000 : 15000;
    }

    function agendar(ms) {
        clearTimeout(timer);
        if (!parado && URL_PULSO) timer = setTimeout(perguntar, ms == null ? intervalo() : ms);
    }

    async function perguntar() {
        if (emVoo || parado || !URL_PULSO) return;
        emVoo = true;
        const desde = conhecido != null ? conhecido : ler(CHAVE_ANUNCIADO);
        const url = URL_PULSO + (desde != null && desde !== "" ? "?desde=" + encodeURIComponent(desde) : "");
        const ctrl = "AbortController" in window ? new AbortController() : null;
        const corte = ctrl ? setTimeout(() => ctrl.abort(), 12000) : null;
        try {
            const r = await fetch(url, { credentials: "same-origin", cache: "no-store",
                headers: { Accept: "application/json" }, signal: ctrl ? ctrl.signal : undefined });
            if (r.status === 401 || r.status === 403) { parado = true; return; }
            if (!r.ok) throw new Error(String(r.status));
            const d = await r.json();
            falhas = 0;
            receber(d);
        } catch (e) {
            falhas += 1;
        } finally {
            emVoo = false;
            if (corte) clearTimeout(corte);
            agendar(falhas ? Math.min(60000, 5000 * Math.pow(2, falhas)) : null);
        }
    }

    ["pointerdown", "keydown", "scroll", "touchstart"].forEach(ev => window.addEventListener(ev, () => {
        const estavaParado = Date.now() - ativoEm > 75000;
        ativoEm = Date.now();
        if (estavaParado) agendar(300);
    }, { passive: true }));
    document.addEventListener("visibilitychange", () => { if (!document.hidden) agendar(250); });
    window.addEventListener("online", () => agendar(250));
    document.addEventListener("janela:salvo", () => agendar(1500));
    document.addEventListener("janela:pronta", () => { pintarControles(); pintarAoVivo(aoVivo); });

    /* ------------------------------------------------- cliques do diário */
    document.addEventListener("click", e => {
        const aba = e.target.closest("[data-diario-aba]");
        if (aba) {
            const raiz = aba.closest(".diario-janela") || document;
            $$("[data-diario-aba]", raiz).forEach(b => b.setAttribute("aria-selected", String(b === aba)));
            $$("[data-diario-secao]", raiz).forEach(s => { s.hidden = s.dataset.diarioSecao !== aba.dataset.diarioAba; });
            return;
        }
        if (e.target.closest("[data-sino]")) pintar({ nao_lidos: 0 });    // abrir o sino já marca como lido

        const alternar = e.target.closest("[data-som-alternar]");
        if (alternar) {
            const ligar = !somLigado();
            guardar("ak-som", ligar ? "on" : "off");
            pintarControles();
            if (ligar) tocar("info", true);
            if (window.Gestao && Gestao.aviso) Gestao.aviso(ligar ? "Som ligado neste aparelho." : "Som desligado neste aparelho.", "ok", 2500);
            return;
        }
        if (e.target.closest("[data-som-testar]")) { tocar("sucesso", true); return; }

        const pedir = e.target.closest("[data-notificacao-pedir]");
        if (pedir && "Notification" in window) {
            Notification.requestPermission().then(p => {
                pintarControles();
                if (window.Gestao && Gestao.aviso) Gestao.aviso(p === "granted"
                    ? "Pronto: com a aba escondida, o aviso aparece no aparelho."
                    : "Sem permissão: os avisos ficam no sino e no som.", p === "granted" ? "ok" : "erro", 4000);
            }).catch(() => {});
            return;
        }

        const mais = e.target.closest("[data-diario-mais]");
        if (mais) {
            e.preventDefault();
            mais.disabled = true;
            fetch(mais.dataset.diarioMais, { credentials: "same-origin", headers: { "X-Mais": "1" } })
                .then(r => r.text())
                .then(html => {
                    const doc = new DOMParser().parseFromString(html, "text/html");
                    const lista = $("[data-diario-linha]");
                    $$("[data-diario-linha] > li", doc).forEach(li => lista.appendChild(li));
                    const outro = $("[data-diario-mais]", doc);
                    if (outro) mais.replaceWith(outro); else mais.remove();
                })
                .catch(() => { mais.disabled = false; });
            return;
        }

        // um link do painel do sino leva a outro lugar: a janela fecha antes
        const link = e.target.closest(".diario-janela a[href]:not([data-janela])");
        if (link && window.Gestao && Gestao.janela && !(e.ctrlKey || e.metaKey || e.shiftKey)) Gestao.janela.fechar(true);
    });

    function iniciar() {
        const corpo = document.body;
        URL_PULSO = (corpo && corpo.dataset.diarioPulso) || "";
        USUARIO = (corpo && corpo.dataset.diarioUsuario) || "";
        CHAVE_ANUNCIADO = "ak-diario-anunciado-" + USUARIO;
        CHAVE_SOM = "ak-diario-som-" + USUARIO;
        tituloBase = document.title.replace(/^\(\d+\+?\)\s*/, "");
        window.Gestao = Object.assign(window.Gestao || {}, { diario: { tocar, perguntar: () => agendar(0), estado: () => estado } });
        pintarControles();
        agendar(700);
        const card = $("#acompanhamento[data-acompanhamento]");
        if (card) agendarAcomp();
    }
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", iniciar); else iniciar();
})();
;
/* ---- aparelho.js ---- */
/* Aviso no celular: o diário de bordo tocando no telefone com o sistema
   fechado (core/push.py, core/views_push.py).

   - Registra o service worker da gestão (/interno/sw.js), que recebe o aviso
     cifrado e mostra a notificação; o toque abre o orçamento certo.
   - O botão "Avisar no meu celular" pede a permissão, inscreve ESTE aparelho
     e guarda a inscrição no servidor (presa a quem está logado). Tocar de
     novo desliga só neste aparelho. "Testar no celular" manda um aviso.
   - iPhone: a Apple só entrega com a gestão adicionada à Tela de Início; o
     botão explica o caminho em vez de não fazer nada.
   - Se a chave do servidor mudar ou a inscrição sumir do banco, o aparelho
     se inscreve de novo sozinho na próxima vez que a gestão abrir.
   - Com o aviso ligado, a gestão aberta pergunta o pulso na hora em que o
     celular recebe (o sino e o som chegam junto).
*/
(function () {
    "use strict";
    let URL_APARELHO = "", URL_SW = "", BASE = "/";
    let chaveServidor = "", inscricao = null, nivel = "importante", suportado = false, ocupado = false, iniciado = false;
    let explicacao = "";        // o recado que fica embaixo do botão (iPhone sem a Tela de Início)
    const $ = (s, r = document) => r.querySelector(s);
    const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
    const csrf = () => { const c = document.cookie.split("; ").find(l => l.startsWith("csrftoken=")); return c ? decodeURIComponent(c.split("=")[1]) : ""; };
    const avisar = (texto, tipo, ms) => { if (window.Gestao && Gestao.aviso) Gestao.aviso(texto, tipo || "ok", ms || 4500); };

    const ehApple = () => /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
    const instalado = () => (window.matchMedia && window.matchMedia("(display-mode: standalone)").matches) || navigator.standalone === true;
    const temSuporte = () => "serviceWorker" in navigator && "PushManager" in window && "Notification" in window && window.isSecureContext;

    function bytesDaChave(base64) {
        const normal = (base64 + "===".slice((base64.length + 3) % 4)).replace(/-/g, "+").replace(/_/g, "/");
        const cru = atob(normal);
        const saida = new Uint8Array(cru.length);
        for (let i = 0; i < cru.length; i += 1) saida[i] = cru.charCodeAt(i);
        return saida;
    }

    function emTexto(buffer) {
        if (!buffer) return "";
        const bytes = new Uint8Array(buffer);
        let texto = "";
        for (let i = 0; i < bytes.length; i += 1) texto += String.fromCharCode(bytes[i]);
        return btoa(texto).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
    }

    function descricao() {
        const ua = navigator.userAgent;
        const aparelho = /iPhone/.test(ua) ? "iPhone" : /iPad/.test(ua) ? "iPad" : /Android/.test(ua) ? "Android"
            : /Windows/.test(ua) ? "Windows" : /Mac/.test(ua) ? "Mac" : /Linux/.test(ua) ? "Linux" : "Aparelho";
        const nav = /SamsungBrowser/.test(ua) ? "Samsung" : /Edg\//.test(ua) ? "Edge" : /Firefox|FxiOS/.test(ua) ? "Firefox"
            : /Chrome|CriOS/.test(ua) ? "Chrome" : /Safari/.test(ua) ? "Safari" : "navegador";
        return `${aparelho} · ${nav}${instalado() ? " (app)" : ""}`;
    }

    async function pedir(metodo, dados) {
        const opcoes = { method: metodo, credentials: "same-origin", cache: "no-store", headers: { Accept: "application/json" } };
        let url = URL_APARELHO;
        if (metodo === "GET") {
            if (dados && dados.endpoint) url += "?endpoint=" + encodeURIComponent(dados.endpoint);
        } else {
            opcoes.headers["Content-Type"] = "application/json";
            opcoes.headers["X-CSRFToken"] = csrf();
            opcoes.body = JSON.stringify(dados || {});
        }
        const r = await fetch(url, opcoes);
        let corpo = {};
        try { corpo = await r.json(); } catch (e) { /* sem corpo */ }
        if (!r.ok) throw new Error(corpo.msg || String(r.status));
        return corpo;
    }

    function prontoOuNada(ms) {
        return Promise.race([navigator.serviceWorker.ready, new Promise(res => setTimeout(() => res(null), ms || 6000))]);
    }

    /* ------------------------------------------------------------ a tela */
    function nota(caixa, texto) {
        const n = $("[data-push-nota]", caixa);
        if (!n) return;
        n.textContent = texto || "";
        n.hidden = !texto;
    }

    function pintar() {
        $$("[data-push]").forEach(caixa => {
            const botao = $("[data-push-alternar]", caixa);
            const rotulo = $("[data-push-rotulo]", caixa);
            const testar = $("[data-push-testar]", caixa);
            const caixaNivel = $("[data-push-nivel-caixa]", caixa);
            const marcar = $("[data-push-nivel]", caixa);
            if (!URL_APARELHO || !botao) { caixa.hidden = true; return; }
            const appleSemApp = ehApple() && !instalado();
            if (!suportado && !appleSemApp) { caixa.hidden = true; return; }
            caixa.hidden = false;
            const ligado = !!inscricao;
            botao.setAttribute("aria-pressed", String(ligado));
            botao.classList.toggle("ligado", ligado);
            botao.disabled = ocupado;
            if (rotulo) rotulo.textContent = ligado ? "Celular avisando" : "Avisar no meu celular";
            botao.title = ligado ? "Este aparelho recebe os avisos mesmo com o sistema fechado. Toque para desligar."
                : "Receber os avisos do diário neste aparelho, mesmo com o sistema fechado";
            if (testar) testar.hidden = !ligado;
            if (caixaNivel) caixaNivel.hidden = !ligado;
            if (marcar) marcar.checked = nivel === "tudo";
            if (suportado && Notification.permission === "denied" && !ligado) {
                nota(caixa, "Os avisos deste site estão bloqueados no navegador. Libere em Configurações do site → Notificações e toque de novo.");
            } else {
                nota(caixa, ligado ? "" : explicacao);
            }
        });
        // com o push ligado, o aviso "da aba escondida" fica redundante
        $$("[data-notificacao-pedir]").forEach(b => { if (suportado) b.hidden = true; });
    }

    function explicarIphone() {
        explicacao = "No iPhone o aviso só chega com a gestão na Tela de Início: toque em Compartilhar, "
            + "depois em “Adicionar à Tela de Início”. Abra o ArtSkala pelo ícone e toque aqui de novo.";
        avisar("Adicione a gestão à Tela de Início para receber avisos no iPhone.", "info", 6000);
    }

    /* ------------------------------------------------------------- ações */
    async function inscrever(registro) {
        if (!chaveServidor) chaveServidor = (await pedir("GET")).chave || "";
        if (!chaveServidor) throw new Error("O servidor não deu a chave do aviso.");
        // sem resposta do serviço do fabricante em 25 s, desiste (o botão não fica travado)
        const nova = await Promise.race([
            registro.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: bytesDaChave(chaveServidor) }),
            new Promise((_, falhar) => setTimeout(() => falhar(new Error("push service: sem resposta")), 25000)),
        ]);
        const d = await pedir("POST", {
            endpoint: nova.endpoint, p256dh: emTexto(nova.getKey("p256dh")), auth: emTexto(nova.getKey("auth")),
            chave: chaveServidor, aparelho: descricao(), nivel,
        });
        inscricao = nova;
        nivel = d.nivel || nivel;
        return d;
    }

    async function ligar() {
        if (ehApple() && !instalado()) { explicarIphone(); return; }
        if (!suportado) { avisar("Este navegador não recebe avisos. Use o Chrome no Android ou o app no iPhone.", "erro"); return; }
        const permissao = await Notification.requestPermission();
        if (permissao !== "granted") {
            avisar(permissao === "denied" ? "O navegador bloqueou os avisos deste site. Libere nas configurações do site."
                : "Sem permissão: os avisos ficam no sino e no som.", "erro", 6000);
            return;
        }
        const registro = await prontoOuNada(8000);
        if (!registro) throw new Error("O serviço de avisos não carregou. Recarregue a página e tente de novo.");
        await inscrever(registro);
        avisar("Pronto! Este aparelho vai tocar quando o cliente abrir, ler, aprovar ou assinar. Toque em “Testar no celular”.", "ok", 7000);
    }

    async function desligar() {
        const atual = inscricao;
        if (!atual) return;
        try { await pedir("POST", { acao: "cancelar", endpoint: atual.endpoint }); } catch (e) { /* desliga no aparelho mesmo assim */ }
        try { await atual.unsubscribe(); } catch (e) { /* já não existia */ }
        inscricao = null;
        avisar("Aviso no celular desligado neste aparelho.", "ok", 3500);
    }

    function traduzir(e) {
        const msg = String((e && (e.message || e.name)) || "");
        if (/incognito|anônim|private/i.test(msg) || /permission denied/i.test(msg))
            return "Este navegador não deixou ligar o aviso (janela anônima ou permissão bloqueada). Abra a gestão numa janela normal e tente de novo.";
        if (/push service|registration failed|AbortError/i.test(msg))
            return "O serviço de avisos do navegador não respondeu. Confira a internet e tente de novo em alguns minutos.";
        if (/NotSupported|not supported/i.test(msg))
            return "Este navegador não recebe avisos. Use o Chrome no Android ou a gestão na Tela de Início do iPhone.";
        return msg && msg.length < 160 ? msg : "Não consegui ligar o aviso neste aparelho. Tente de novo.";
    }

    async function alternar() {
        if (ocupado) return;
        ocupado = true;
        pintar();
        try {
            if (inscricao) await desligar(); else await ligar();
        } catch (e) {
            avisar(traduzir(e), "erro", 8000);
        } finally {
            ocupado = false;
            pintar();
        }
    }

    async function testar(botao) {
        botao.disabled = true;
        try {
            const d = await pedir("POST", { acao: "testar" });
            avisar(d.msg || "Aviso de teste enviado.", "ok", 5000);
        } catch (e) {
            avisar(e.message || "O teste não saiu.", "erro", 5000);
        } finally {
            setTimeout(() => { botao.disabled = false; }, 2500);
        }
    }

    async function trocarNivel(marcar) {
        if (!inscricao) return;
        nivel = marcar.checked ? "tudo" : "importante";
        try {
            await pedir("POST", { acao: "nivel", endpoint: inscricao.endpoint, nivel });
            avisar(nivel === "tudo" ? "O celular avisa tudo, inclusive o que a equipe faz." : "O celular avisa o que vem do cliente, os prazos e os pagamentos.", "ok", 3500);
        } catch (e) {
            avisar("Não consegui salvar a escolha.", "erro");
        }
    }

    document.addEventListener("click", e => {
        const b = e.target.closest("[data-push-alternar]");
        if (b) { e.preventDefault(); alternar(); return; }
        const t = e.target.closest("[data-push-testar]");
        if (t) { e.preventDefault(); testar(t); }
    });
    document.addEventListener("change", e => {
        if (e.target.matches && e.target.matches("[data-push-nivel]")) trocarNivel(e.target);
    });
    document.addEventListener("janela:pronta", pintar);

    /* ------------------------------------------------------------ início */
    async function conferir() {
        // a inscrição deste aparelho ainda vale? (chave igual, servidor sabe dela)
        const registro = await prontoOuNada(6000);
        if (!registro) return;
        inscricao = await registro.pushManager.getSubscription();
        pintar();
        if (!inscricao) return;
        const d = await pedir("GET", { endpoint: inscricao.endpoint });
        chaveServidor = d.chave || "";
        nivel = d.nivel || nivel;
        const chaveDele = inscricao.options && inscricao.options.applicationServerKey ? emTexto(inscricao.options.applicationServerKey) : "";
        if (chaveServidor && chaveDele && chaveDele !== chaveServidor) {
            // a chave do servidor mudou: inscreve de novo com a nova
            try { await inscricao.unsubscribe(); } catch (e) { /* segue */ }
            inscricao = null;
            if (Notification.permission === "granted") await inscrever(registro);
        } else if (!d.conhecido) {
            // o servidor perdeu (ou trocou de dono): guarda de novo
            await pedir("POST", { endpoint: inscricao.endpoint, p256dh: emTexto(inscricao.getKey("p256dh")),
                auth: emTexto(inscricao.getKey("auth")), chave: chaveServidor, aparelho: descricao(), nivel });
        }
        pintar();
    }

    function iniciar() {
        if (iniciado) return;
        iniciado = true;
        const corpo = document.body;
        URL_APARELHO = (corpo && corpo.dataset.aparelho) || "";
        URL_SW = (corpo && corpo.dataset.sw) || "";
        BASE = (corpo && corpo.dataset.appBase) || "/";
        suportado = temSuporte();
        window.Gestao = Object.assign(window.Gestao || {}, { aparelho: { ligado: () => !!inscricao, descricao } });
        if (!URL_SW || !("serviceWorker" in navigator) || !window.isSecureContext) { pintar(); return; }
        navigator.serviceWorker.register(URL_SW, { scope: BASE }).catch(() => {});
        navigator.serviceWorker.addEventListener("message", e => {
            // o celular recebeu um aviso: a gestão aberta pergunta o pulso na hora
            if (e.data && e.data.tipo === "ak-push" && window.Gestao && Gestao.diario) Gestao.diario.perguntar();
        });
        pintar();
        if (suportado && URL_APARELHO) conferir().catch(() => pintar());
    }
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", iniciar); else iniciar();
})();
;

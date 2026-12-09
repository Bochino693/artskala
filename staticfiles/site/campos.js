/* Campos do site (cadastro, perfil): máscara enquanto digita, teclado certo no
   celular e aviso claro embaixo do campo. Marque o campo com data-campo:

     telefone  (11) 98765-4321 · cola "+55 11 98765-4321" do WhatsApp e sai certo
     cpf       000.000.000-00, conferido pelos dígitos
     cep       00000-000 · preenche rua, bairro, cidade e estado (ViaCEP)
     uf        SP (só 2 letras, maiúsculas)
     email     sem espaço, minúsculo · "fulano@gmial.com" -> "Quis dizer fulano@gmail.com?"

   O servidor confere tudo de novo (core/views.py, _dados_do_perfil). */
(function () {
    "use strict";

    const digitos = t => String(t || "").replace(/\D/g, "");
    function mascara(d, modelo) {
        let i = 0, saida = "";
        for (const c of modelo) {
            if (i >= d.length) break;
            saida += c === "0" ? d[i++] : c;
        }
        return saida;
    }
    function digitosDoTelefone(texto) {
        let d = digitos(texto);
        if (d.length > 11 && d.startsWith("55")) d = d.slice(2);
        return d.replace(/^0+/, "").slice(0, 11);
    }
    const telefone = d => mascara(d, d.length > 10 ? "(00) 00000-0000" : "(00) 0000-0000");

    function cpfValido(d) {
        if (d.length !== 11 || /^(\d)\1+$/.test(d)) return false;
        for (let t = 9; t < 11; t++) {
            let soma = 0;
            for (let i = 0; i < t; i++) soma += Number(d[i]) * (t + 1 - i);
            if (((soma * 10) % 11) % 10 !== Number(d[t])) return false;
        }
        return true;
    }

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
    function emailSugerido(email) {
        const m = /^([^@\s]+)@([^@\s]+)$/.exec(email || "");
        if (!m || DOMINIOS.includes(m[2])) return "";
        const semPonto = DOMINIOS.find(d => d.split(".")[0] === m[2]);
        if (semPonto) return `${m[1]}@${semPonto}`;
        let melhor = "", menor = 3;
        DOMINIOS.forEach(d => { const n = distancia(m[2], d); if (n < menor) { menor = n; melhor = d; } });
        return melhor ? `${m[1]}@${melhor}` : "";
    }

    /* ------------------------------------------- aviso embaixo do campo */
    // Usa o <small class="ak-aviso-campo"> já ligado ao campo (aria-describedby), se houver:
    // o texto fixo dele ("O CEP preenche o endereço") volta quando o aviso some.
    function aviso(input, texto, tipo, botao) {
        let el = input._aviso;
        if (!el) {
            const ligado = document.getElementById(input.getAttribute("aria-describedby") || "");
            if (ligado && ligado.classList.contains("ak-aviso-campo")) {
                el = ligado;
                el.dataset.padrao = el.textContent;
            } else {
                el = document.createElement("small");
                el.className = "ak-aviso-campo";
                el.id = (input.id || input.name) + "-aviso";
                input.insertAdjacentElement("afterend", el);
            }
            el.setAttribute("role", "status");
            input._aviso = el;
        }
        const mostrar = texto || el.dataset.padrao || "";
        el.textContent = mostrar;
        el.hidden = !mostrar;
        el.classList.toggle("erro", Boolean(texto) && tipo === "erro");
        if (mostrar) input.setAttribute("aria-describedby", el.id); else input.removeAttribute("aria-describedby");
        if (texto && botao) {
            const b = document.createElement("button");
            b.type = "button";
            b.className = "ak-aviso-botao";
            b.textContent = botao.rotulo;
            b.addEventListener("mousedown", e => e.preventDefault());
            b.addEventListener("click", () => { botao.acao(); aviso(input, ""); });
            el.append(" ", b);
        }
    }
    function erro(input, texto) {
        input.setCustomValidity(texto || "");
        input.classList.toggle("is-invalid", Boolean(texto));
        aviso(input, texto, "erro");
    }

    function comMascara(input, limpar, formatar) {
        // a máscara já limita o tamanho; o maxlength cortava o que é colado
        input.removeAttribute("maxlength");
        const aplicar = () => {
            const d = limpar(input.value);
            const novo = formatar(d);
            if (novo !== input.value) {
                const noFim = input.selectionStart >= input.value.length;
                input.value = novo;
                if (noFim) try { input.setSelectionRange(novo.length, novo.length); } catch (e) { /* */ }
            }
            return d;
        };
        input.addEventListener("input", aplicar);
        aplicar();
        return aplicar;
    }

    /* ------------------------------------------------------- CEP */
    function preencherPorCep(input, cep) {
        const form = input.form;
        if (!form || input._cepBuscado === cep) return;
        input._cepBuscado = cep;
        aviso(input, "Buscando o endereço…");
        fetch(`https://viacep.com.br/ws/${cep}/json/`)
            .then(r => (r.ok ? r.json() : Promise.reject()))
            .then(d => {
                if (d.erro) { erro(input, "CEP não encontrado: confira os números."); return; }
                const campo = n => form.elements[n];
                const rua = campo("endereco");
                const local = `${d.localidade || ""}${d.uf ? "/" + d.uf : ""}`;
                const antes = d.logradouro ? `${d.logradouro}, ` : "";
                const textoRua = d.logradouro ? antes + (d.bairro ? ` – ${d.bairro}` : "") : "";
                const novos = [[campo("cidade"), d.localidade], [campo("estado"), d.uf], [rua, textoRua]].filter(([el, v]) => el && v);
                const colocar = (el, valor) => {
                    el.value = valor; el._doCep = valor;
                    el.dispatchEvent(new Event("input", { bubbles: true }));
                };
                const ruaNoNumero = () => {
                    // "Avenida Paulista, | – Bela Vista": o cursor fica onde entra o número
                    if (!rua || !textoRua || rua.value !== textoRua) return false;
                    rua.focus();
                    try { rua.setSelectionRange(antes.length, antes.length); } catch (e) { /* */ }
                    return true;
                };
                // em branco ou vindo do CEP anterior: troca; digitado ou salvo antes: pergunta
                const outros = novos.filter(([el, v]) => {
                    const atual = el.value.trim();
                    return atual && atual !== el._doCep && atual.toLowerCase() !== v.toLowerCase();
                });
                novos.filter(par => !outros.includes(par)).forEach(([el, v]) => colocar(el, v));
                if (outros.length) {
                    aviso(input, `Este CEP é de ${[d.logradouro, d.bairro, local].filter(Boolean).join(", ")}.`, "", {
                        rotulo: "Usar este endereço",
                        acao: () => { outros.forEach(([el, v]) => colocar(el, v)); ruaNoNumero(); },
                    });
                } else aviso(input, ruaNoNumero() ? `${local}: agora é só o número.` : local);
            })
            .catch(() => aviso(input, "Não deu para buscar o CEP agora: preencha o endereço à mão."));
    }

    /* ------------------------------------------------------ campos */
    const TIPOS = {
        telefone(input) {
            input.type = "tel";
            input.setAttribute("inputmode", "tel");
            if (!input.placeholder) input.placeholder = "(11) 98765-4321";
            comMascara(input, digitosDoTelefone, telefone);
            input.addEventListener("input", () => erro(input, ""));
            input.addEventListener("blur", () => {
                const d = digitosDoTelefone(input.value);
                erro(input, d && d.length < 10 ? "Coloque o DDD e o número, ex.: (11) 98765-4321." : "");
            });
        },
        cpf(input) {
            input.setAttribute("inputmode", "numeric");
            comMascara(input, t => digitos(t).slice(0, 11), d => mascara(d, "000.000.000-00"));
            input.addEventListener("input", () => {
                const d = digitos(input.value);
                erro(input, d.length === 11 && !cpfValido(d) ? "CPF inválido: confira os números." : "");
            });
            input.addEventListener("blur", () => {
                const d = digitos(input.value);
                if (d && d.length < 11) erro(input, "O CPF tem 11 números.");
            });
        },
        cep(input) {
            input.setAttribute("inputmode", "numeric");
            comMascara(input, t => digitos(t).slice(0, 8), d => mascara(d, "00000-000"));
            input.addEventListener("input", () => {
                const d = digitos(input.value);
                erro(input, "");
                if (d.length === 8) preencherPorCep(input, d);
            });
            input.addEventListener("blur", () => {
                const d = digitos(input.value);
                if (d && d.length < 8) erro(input, "O CEP tem 8 números, ex.: 01310-100.");
            });
        },
        uf(input) {
            input.maxLength = 2;
            input.setAttribute("autocapitalize", "characters");
            input.addEventListener("input", () => {
                input.value = input.value.replace(/[^a-z]/gi, "").toUpperCase().slice(0, 2);
                erro(input, "");
            });
            input.addEventListener("blur", () => {
                if (input.value && input.value.length < 2) erro(input, "Use a sigla com 2 letras, ex.: SP.");
            });
        },
        email(input) {
            input.setAttribute("inputmode", "email");
            input.setAttribute("autocapitalize", "off");
            input.spellcheck = false;
            input.addEventListener("input", () => erro(input, ""));
            input.addEventListener("blur", () => {
                input.value = input.value.replace(/\s+/g, "").toLowerCase();
                const v = input.value, dominio = v.split("@")[1] || "", sugestao = emailSugerido(v);
                const incompleto = Boolean(v && dominio && !/\.[a-z]{2,}$/.test(dominio));
                erro(input, incompleto ? "E-mail incompleto: falta o final (ex.: .com ou .com.br)." : "");
                if (sugestao) aviso(input, incompleto ? `E-mail incompleto: é ${sugestao}?` : `Quis dizer ${sugestao}?`, incompleto ? "erro" : "", {
                    rotulo: "Corrigir",
                    acao: () => { input.value = sugestao; erro(input, ""); },
                });
            });
        },
    };

    function aplicar(raiz) {
        (raiz || document).querySelectorAll("input[data-campo], textarea[data-campo]").forEach(input => {
            const tipo = TIPOS[input.dataset.campo];
            if (!tipo || input.dataset.campoPronto) return;
            input.dataset.campoPronto = "1";
            tipo(input);
        });
    }

    // Ao enviar com algo errado: cada campo com problema fica vermelho e diz o motivo embaixo
    // (o navegador leva ao primeiro). Corrigiu, o vermelho sai.
    document.addEventListener("invalid", e => {
        const input = e.target;
        if (!(input instanceof HTMLInputElement || input instanceof HTMLTextAreaElement) || !input.closest(".ak-form-campos")) return;
        input.classList.add("is-invalid");
        if (!input._aviso || !input._aviso.classList.contains("erro")) aviso(input, input.validity.valueMissing ? "Preencha este campo." : input.validationMessage, "erro");
    }, true);
    document.addEventListener("input", e => {
        const input = e.target;
        if (input.classList && input.classList.contains("is-invalid") && input.checkValidity()) {
            input.classList.remove("is-invalid");
            if (input._aviso && input._aviso.classList.contains("erro")) aviso(input, "");
        }
    });

    window.AkCampos = { aplicar, digitosDoTelefone, emailSugerido };
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => aplicar()); else aplicar();
})();

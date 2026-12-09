"""Cadastro de clientes do comercial: formulário, busca e a ligação com o orçamento.

A regra para saber se é o MESMO cliente é a da migração 0014: CPF/CNPJ
(só os números); sem ele, o telefone (só os números); sem ele, o e-mail
(minúsculas). Nunca só pelo nome. Telefone e e-mail só juntam a um cliente
que não tenha OUTRO CPF/CNPJ.
"""
from __future__ import annotations

from django import forms
from django.db.models import Q

from .models import Cliente
from .validacoes import (
    documento_valido, email_normalizado, formatar_cep, formatar_documento, formatar_telefone,
    somente_digitos, telefone_nacional, telefone_valido, tipo_documento,
)

CAMPOS_ENDERECO = ("cep", "endereco", "numero", "complemento", "bairro", "cidade", "uf")


def chaves(documento="", telefone="", email=""):
    doc = somente_digitos(documento)
    if len(doc) not in (11, 14):
        doc = ""
    tel = telefone_nacional(telefone)
    if len(tel) not in (10, 11):
        tel = ""
    mail = email_normalizado(email)
    if "@" not in mail:
        mail = ""
    return doc, tel, mail


def _compativel(cliente, documento):
    return not documento or not cliente.documento or cliente.documento == documento


def achar_com_ambiguidade(documento="", telefone="", email=""):
    """(cliente, ambíguo): o cliente com este CPF/CNPJ, telefone ou e-mail (nessa
    ordem). Ambíguo quando o telefone/e-mail é de mais de um cliente."""
    doc, tel, mail = chaves(documento, telefone, email)
    base = Cliente.objects.filter(ativo=True)
    if doc:
        achado = base.filter(documento=doc).order_by("id").first()
        if achado:
            return achado, False
    for campo, valor in (("telefone", tel), ("email", mail)):
        if not valor:
            continue
        candidatos = [c for c in base.filter(**{campo: valor}).order_by("id") if _compativel(c, doc)]
        if len(candidatos) == 1:
            return candidatos[0], False
        if len(candidatos) > 1:
            return None, True
    return None, False


def achar(documento="", telefone="", email=""):
    return achar_com_ambiguidade(documento, telefone, email)[0]


CAMPOS_CLIENTE = ("cliente_nome", "cliente_documento", "cliente_telefone", "cliente_email")


def dados_do_cliente_no_orcamento(orcamento):
    """Os dados do cliente como estão no orçamento (para saber o que a equipe mudou)."""
    return {campo: getattr(orcamento, campo) or "" for campo in CAMPOS_CLIENTE}


def _copiar_endereco(cliente, orcamento, mudou):
    # O endereço do orçamento entra no cadastro que ainda não tem rua (a cidade
    # sozinha não conta: o orçamento novo já nasce com "São Paulo/SP").
    vazio = not (cliente.endereco or cliente.cidade) and (orcamento.endereco or orcamento.cidade)
    if vazio or (not cliente.endereco and orcamento.endereco):
        for campo in CAMPOS_ENDERECO:
            setattr(cliente, campo, getattr(orcamento, campo) or "")
        mudou += [c for c in CAMPOS_ENDERECO if c not in mudou]


def completar_com_orcamento(cliente, orcamento):
    """Preenche o que está em branco no cadastro com o que veio no orçamento."""
    doc, tel, mail = chaves(orcamento.cliente_documento, orcamento.cliente_telefone, orcamento.cliente_email)
    if doc and Cliente.objects.filter(ativo=True, documento=doc).exclude(pk=cliente.pk).exists():
        doc = ""                     # o CPF/CNPJ é de OUTRO cliente: não toma
    mudou = []
    for campo, valor in (("documento", doc), ("telefone", tel), ("email", mail)):
        if valor and not getattr(cliente, campo):
            setattr(cliente, campo, valor)
            mudou.append(campo)
    if doc and len(doc) == 14 and cliente.tipo != "PJ" and "documento" in mudou:
        cliente.tipo = "PJ"
        mudou.append("tipo")
    nome = " ".join((orcamento.cliente_nome or "").split())[:150]
    if nome and cliente.nome == "Cliente sem nome":
        cliente.nome = nome
        mudou.append("nome")
    _copiar_endereco(cliente, orcamento, mudou)
    if mudou:
        cliente.save(update_fields=mudou + ["modificado"])
    return mudou


def atualizar_cadastro(cliente, orcamento, campos=CAMPOS_CLIENTE):
    """A equipe mudou os dados do cliente na tela do orçamento: o cadastro
    acompanha. Vale o que foi digitado em `campos` (nome, CPF/CNPJ, celular,
    e-mail); o CPF/CNPJ só entra se não for de OUTRO cliente. Campo apagado no
    orçamento não apaga o cadastro. Depois completa o que estiver em branco."""
    doc, tel, mail = chaves(orcamento.cliente_documento, orcamento.cliente_telefone, orcamento.cliente_email)
    mudou = []
    nome = " ".join((orcamento.cliente_nome or "").split())[:150]
    if "cliente_nome" in campos and len(nome) >= 2 and nome != cliente.nome:
        cliente.nome = nome
        mudou.append("nome")
    if ("cliente_documento" in campos and doc and doc != cliente.documento
            and not Cliente.objects.filter(ativo=True, documento=doc).exclude(pk=cliente.pk).exists()):
        cliente.documento = doc
        cliente.tipo = "PJ" if len(doc) == 14 else "PF"
        mudou += ["documento", "tipo"]
    if "cliente_telefone" in campos and tel and tel != cliente.telefone:
        cliente.telefone = tel
        mudou.append("telefone")
    if "cliente_email" in campos and mail and mail != cliente.email:
        cliente.email = mail
        mudou.append("email")
    if mudou:
        cliente.save(update_fields=mudou + ["modificado"])
    return mudou + completar_com_orcamento(cliente, orcamento)


def ligar_orcamento(orcamento, usuario=None, cliente_escolhido=None, antes=None):
    """Liga o orçamento a um cliente: o escolhido na tela, o já ligado, o
    achado pelos dados ou um novo (quando o orçamento tem nome ou contato).

    `antes`: os dados do cliente no orçamento antes de salvar (None no
    orçamento novo). Com o cliente escolhido ou já ligado, o que a equipe
    mudou nesses campos atualiza o cadastro.

    Devolve (cliente | None, situação): "criado", "atualizado", "ligado" ou
    "ambiguo" (o telefone/e-mail é de mais de um cliente: não adivinha, a
    equipe escolhe)."""
    anterior = orcamento.cliente_id
    cliente = cliente_escolhido or orcamento.cliente
    if cliente is not None and not cliente.ativo:
        cliente = None
    if cliente is None:
        cliente, ambiguo = achar_com_ambiguidade(orcamento.cliente_documento, orcamento.cliente_telefone,
                                                 orcamento.cliente_email)
        if ambiguo:
            return None, "ambiguo"
        achado = True
    else:
        achado = False
    if cliente is None:
        doc, tel, mail = chaves(orcamento.cliente_documento, orcamento.cliente_telefone, orcamento.cliente_email)
        nome = " ".join((orcamento.cliente_nome or "").split())
        if not (nome or doc or tel or mail):
            return None, ""
        cliente = Cliente.objects.create(
            tipo="PJ" if len(doc) == 14 else "PF", nome=nome[:150] or "Cliente sem nome",
            documento=doc, telefone=tel, email=mail,
            criado_por=usuario if getattr(usuario, "is_authenticated", False) else None,
            **{campo: (getattr(orcamento, campo) or "") for campo in CAMPOS_ENDERECO},
        )
        situacao = "criado"
    elif achado:
        completar_com_orcamento(cliente, orcamento)
        situacao = "ligado"
    else:
        if antes is None or anterior != cliente.pk:
            campos = CAMPOS_CLIENTE           # escolhido agora: o que está na tela é o que vale
        else:
            atual = dados_do_cliente_no_orcamento(orcamento)
            campos = tuple(c for c in CAMPOS_CLIENTE if (antes.get(c) or "") != atual[c])
        mudou = atualizar_cadastro(cliente, orcamento, campos)
        situacao = "atualizado" if mudou else "ligado"
    if orcamento.cliente_id != cliente.pk:
        orcamento.cliente = cliente
        orcamento.save(update_fields=["cliente", "modificado"])
    return cliente, situacao


def dados_para_orcamento(cliente):
    """O que a tela do orçamento copia do cadastro ao escolher o cliente."""
    return {
        "id": cliente.pk,
        "nome": cliente.nome,
        "tipo": cliente.get_tipo_display(),
        "documento": formatar_documento(cliente.documento),
        "telefone": formatar_telefone(cliente.telefone),
        "email": cliente.email,
        "cep": formatar_cep(cliente.cep),
        "endereco": cliente.endereco, "numero": cliente.numero, "complemento": cliente.complemento,
        "bairro": cliente.bairro, "cidade": cliente.cidade, "uf": cliente.uf,
        "resumo": " · ".join(p for p in (formatar_documento(cliente.documento), formatar_telefone(cliente.telefone),
                                          cliente.cidade) if p),
    }


def buscar(termo, limite=8):
    termo = (termo or "").strip()[:80]
    qs = Cliente.objects.filter(ativo=True)
    if termo:
        filtro = Q(nome__icontains=termo) | Q(nome_fantasia__icontains=termo) | Q(email__icontains=termo) \
            | Q(contato__icontains=termo)
        digitos = somente_digitos(termo)
        if len(digitos) >= 3:
            filtro |= Q(documento__contains=digitos) | Q(telefone__contains=digitos)
        qs = qs.filter(filtro)
    return qs.order_by("nome", "id")[:limite]


class ClienteForm(forms.ModelForm):
    # Chegam com máscara ("(11) 90000-0000", "00.000.000/0000-00"): o tamanho
    # do banco (só os números) é conferido depois da limpeza.
    documento = forms.CharField(max_length=24, required=False)
    telefone = forms.CharField(max_length=24, required=False)
    cep = forms.CharField(max_length=12, required=False)

    class Meta:
        model = Cliente
        fields = ("tipo", "nome", "nome_fantasia", "contato", "documento", "telefone", "email",
                  "cep", "endereco", "numero", "complemento", "bairro", "cidade", "uf", "observacoes")

    def clean_nome(self):
        nome = " ".join((self.cleaned_data.get("nome") or "").split())
        if len(nome) < 2:
            raise forms.ValidationError("Escreva o nome do cliente.")
        return nome

    def clean_documento(self):
        bruto = self.cleaned_data.get("documento") or ""
        doc = somente_digitos(bruto)
        if not doc:
            return ""
        if not documento_valido(doc):
            raise forms.ValidationError(f"{tipo_documento(doc)} inválido: confira os números.")
        repetido = Cliente.objects.filter(ativo=True, documento=doc).exclude(pk=self.instance.pk or 0).first()
        if repetido:
            raise forms.ValidationError(f"Já existe um cliente com este {tipo_documento(doc)}: {repetido.nome}.")
        return doc

    def clean_telefone(self):
        bruto = self.cleaned_data.get("telefone") or ""
        if not somente_digitos(bruto):
            return ""
        if not telefone_valido(bruto):
            raise forms.ValidationError("Telefone incompleto: DDD + número.")
        return telefone_nacional(bruto)

    def clean_email(self):
        return email_normalizado(self.cleaned_data.get("email"))

    def clean_cep(self):
        cep = somente_digitos(self.cleaned_data.get("cep"))
        if cep and len(cep) != 8:
            raise forms.ValidationError("O CEP tem 8 números.")
        return formatar_cep(cep) if cep else ""

    def clean_uf(self):
        return (self.cleaned_data.get("uf") or "").strip().upper()[:2]

    def clean(self):
        dados = super().clean()
        doc = dados.get("documento") or ""
        if len(doc) == 14:
            dados["tipo"] = "PJ"
        elif len(doc) == 11:
            dados["tipo"] = "PF"
        return dados

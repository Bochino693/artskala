"""Salva o cliente de todo orçamento que ainda está sem cliente (só dados).

A 0014 fez isso só para orçamento com CPF/CNPJ, telefone ou e-mail: o
orçamento que tinha só o NOME do cliente (e o que foi feito antes de a tela
ligar o cliente ao salvar) ficou fora de Clientes, sem aparecer na busca da
tela do orçamento. Aqui entram todos:

- Com CPF/CNPJ, telefone ou e-mail: a mesma regra da 0014 (acha pelo CPF/
  CNPJ; sem ele, pelo telefone; sem ele, pelo e-mail; cria se não achar; o
  telefone/e-mail de mais de um cliente não liga a ninguém).
- Só com o nome: cria um cliente para ele, com o nome e o endereço do
  orçamento (a regra de sempre vale: nunca junta só pelo nome; dois "João"
  viram dois cadastros, e a equipe completa o certo depois).
- Sem nome e sem contato: fica sem cliente.

Idempotente (só mexe em orçamento ainda sem cliente; procura antes de
criar). Orçamentos excluídos ficam de fora. O código é copiado de propósito:
a migração tem de fazer amanhã o mesmo que faz hoje.
"""
import re

from django.db import migrations


CAMPOS_ENDERECO = ("cep", "endereco", "numero", "complemento", "bairro", "cidade", "uf")


def _digitos(valor):
    return re.sub(r"\D", "", str(valor or ""))


def _nome(valor):
    return " ".join(str(valor or "").split())[:150]


def chaves_do_orcamento(o):
    documento = _digitos(o.cliente_documento)
    if len(documento) not in (11, 14):
        documento = ""
    telefone = _digitos(o.cliente_telefone)
    if telefone.startswith("55") and len(telefone) in (12, 13):
        telefone = telefone[2:]
    if len(telefone) not in (10, 11):
        telefone = ""
    email = str(o.cliente_email or "").strip().lower()
    if "@" not in email:
        email = ""
    return documento, telefone, email


def _compativel(cliente, documento):
    return not documento or not cliente.documento or cliente.documento == documento


def achar_cliente(Cliente, documento, telefone, email):
    """(cliente, ambíguo). Ambíguo: o telefone/e-mail é de mais de um cliente."""
    base = Cliente.objects.filter(ativo=True)
    if documento:
        achado = base.filter(documento=documento).order_by("id").first()
        if achado:
            return achado, False
    for campo, valor in (("telefone", telefone), ("email", email)):
        if not valor:
            continue
        candidatos = [c for c in base.filter(**{campo: valor}).order_by("id") if _compativel(c, documento)]
        if len(candidatos) == 1:
            return candidatos[0], False
        if len(candidatos) > 1:
            return None, True
    return None, False


def _completar(cliente, o, documento, telefone, email):
    mudou = []
    for campo, valor in (("documento", documento), ("telefone", telefone), ("email", email)):
        if valor and not getattr(cliente, campo):
            setattr(cliente, campo, valor)
            mudou.append(campo)
    if (not (cliente.endereco or cliente.cidade) and (o.endereco or o.cidade)) or (not cliente.endereco and o.endereco):
        for campo in CAMPOS_ENDERECO:
            setattr(cliente, campo, getattr(o, campo) or "")
        mudou += list(CAMPOS_ENDERECO)
    nome = _nome(o.cliente_nome)
    if cliente.nome == "Cliente sem nome" and nome:
        cliente.nome = nome
        mudou.append("nome")
    if mudou:
        cliente.save(update_fields=mudou)


def vincular(Cliente, Orcamento):
    """Liga cada orçamento sem cliente a um cliente (achado ou criado). Devolve (criados, ligados)."""
    criados = ligados = 0
    pendentes = []
    for o in Orcamento.objects.filter(cliente__isnull=True, ativo=True).order_by("-criacao", "-id"):
        documento, telefone, email = chaves_do_orcamento(o)
        nome = _nome(o.cliente_nome)
        prioridade = 0 if documento else 1 if telefone else 2 if email else 3 if nome else None
        if prioridade is not None:
            pendentes.append((prioridade, o, documento, telefone, email, nome))
    # CPF/CNPJ, depois telefone, e-mail e só o nome (o mais novo antes, em cada grupo)
    pendentes.sort(key=lambda p: p[0])
    for prioridade, o, documento, telefone, email, nome in pendentes:
        if prioridade == 3:
            cliente = None            # só o nome: cadastro novo (nunca junta só pelo nome)
        else:
            cliente, ambiguo = achar_cliente(Cliente, documento, telefone, email)
            if ambiguo and not documento:
                continue          # não adivinha: fica sem cliente para a equipe escolher
        if cliente is None:
            cliente = Cliente(
                tipo="PJ" if len(documento) == 14 else "PF", nome=nome or "Cliente sem nome",
                documento=documento, telefone=telefone, email=email,
                criado_por_id=o.usuario_id,
                **{campo: (getattr(o, campo) or "") for campo in CAMPOS_ENDERECO},
            )
            cliente.save()
            criados += 1
        else:
            _completar(cliente, o, documento, telefone, email)
        Orcamento.objects.filter(pk=o.pk).update(cliente=cliente)
        ligados += 1
    return criados, ligados


def salvar_clientes(apps, schema_editor):
    vincular(apps.get_model("core", "Cliente"), apps.get_model("core", "Orcamento"))


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0021_push_e_ao_vivo"),
    ]

    operations = [
        migrations.RunPython(salvar_clientes, migrations.RunPython.noop),
    ]

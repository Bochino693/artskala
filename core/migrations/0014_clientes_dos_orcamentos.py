"""Cria os clientes a partir dos orçamentos que já existem (só dados).

Agrupa os orçamentos pelo CPF/CNPJ (só os números); sem ele, pelo telefone
(só os números, sem o 55); sem ele, pelo e-mail (minúsculas). NUNCA só pelo
nome: dois "João" diferentes não viram um cliente só. Orçamento sem nenhum
dos três fica sem cliente (pode ser ligado depois, na tela do orçamento).

Telefone e e-mail só juntam um orçamento a um cliente que não tenha outro
CPF/CNPJ: dois documentos diferentes nunca viram o mesmo cliente. Se o
telefone (ou o e-mail) de um orçamento sem CPF/CNPJ for de mais de um
cliente, ele fica sem cliente: a migração não adivinha.

Idempotente: só mexe em orçamento ainda sem cliente e procura o cliente
antes de criar; rodar de novo não duplica nada. Orçamentos excluídos
(ativo=False) ficam de fora. O código é copiado aqui de propósito (e não
importado de core/clientes.py): a migração tem de fazer amanhã o mesmo
que faz hoje.
"""
import re

from django.db import migrations


def _digitos(valor):
    return re.sub(r"\D", "", str(valor or ""))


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
    if documento:
        achado = Cliente.objects.filter(documento=documento).order_by("id").first()
        if achado:
            return achado, False
    for campo, valor in (("telefone", telefone), ("email", email)):
        if not valor:
            continue
        candidatos = [c for c in Cliente.objects.filter(**{campo: valor}).order_by("id") if _compativel(c, documento)]
        if len(candidatos) == 1:
            return candidatos[0], False
        if len(candidatos) > 1:
            return None, True
    return None, False


CAMPOS_ENDERECO = ("cep", "endereco", "numero", "complemento", "bairro", "cidade", "uf")


def vincular(Cliente, Orcamento):
    """Liga cada orçamento sem cliente a um cliente (achado ou criado). Devolve (criados, ligados)."""
    criados = ligados = 0
    pendentes = []
    for o in Orcamento.objects.filter(cliente__isnull=True, ativo=True).order_by("-criacao", "-id"):
        documento, telefone, email = chaves_do_orcamento(o)
        if documento:
            pendentes.append((0, o, documento, telefone, email))
        elif telefone:
            pendentes.append((1, o, documento, telefone, email))
        elif email:
            pendentes.append((2, o, documento, telefone, email))
    # Primeiro os que têm CPF/CNPJ, depois telefone, depois e-mail (o mais novo antes).
    pendentes.sort(key=lambda p: p[0])
    for _prioridade, o, documento, telefone, email in pendentes:
        cliente, ambiguo = achar_cliente(Cliente, documento, telefone, email)
        if ambiguo and not documento:
            continue          # não adivinha: fica sem cliente para a equipe escolher
        if cliente is None:
            cliente = Cliente(
                tipo="PJ" if len(documento) == 14 else "PF",
                nome=(o.cliente_nome or "").strip()[:150] or "Cliente sem nome",
                documento=documento, telefone=telefone, email=email,
                **{campo: (getattr(o, campo) or "") for campo in CAMPOS_ENDERECO},
            )
            cliente.save()
            criados += 1
        else:
            mudou = []
            for campo, valor in (("documento", documento), ("telefone", telefone), ("email", email)):
                if valor and not getattr(cliente, campo):
                    setattr(cliente, campo, valor)
                    mudou.append(campo)
            if not (cliente.endereco or cliente.cidade) and (o.endereco or o.cidade):
                for campo in CAMPOS_ENDERECO:
                    setattr(cliente, campo, getattr(o, campo) or "")
                mudou += list(CAMPOS_ENDERECO)
            if cliente.nome == "Cliente sem nome" and (o.cliente_nome or "").strip():
                cliente.nome = o.cliente_nome.strip()[:150]
                mudou.append("nome")
            if mudou:
                cliente.save(update_fields=mudou)
        Orcamento.objects.filter(pk=o.pk).update(cliente=cliente)
        ligados += 1
    return criados, ligados


def criar_clientes(apps, schema_editor):
    vincular(apps.get_model("core", "Cliente"), apps.get_model("core", "Orcamento"))


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0013_cliente"),
    ]

    operations = [
        migrations.RunPython(criar_clientes, migrations.RunPython.noop),
    ]

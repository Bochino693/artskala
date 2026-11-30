"""As duas testemunhas do contrato e a verificação pública da via.

COMO AS TESTEMUNHAS ASSINAM
  * A equipe indica as duas testemunhas no cartão do contrato (nome completo
    e CPF; pode escolher das "testemunhas habituais"). O CPF é conferido
    pelos dígitos, as duas têm de ser pessoas diferentes, e nenhuma pode ser
    o contratante (o CPF/CNPJ do contrato ou o de quem assinou) nem o
    representante da ArtSkala (pelo CPF, se cadastrado, e pelo nome).
  * Cada testemunha assina pelo PRÓPRIO link de 24 horas, no próprio
    celular (não no aparelho do cliente): fica um registro separado por
    pessoa, com IP, aparelho, data e hora. Escolhido assim porque duas
    pessoas assinando no mesmo aparelho, em sequência, enfraqueceria a
    prova de que cada uma assinou.
  * O link só abre depois que o cliente assinou: a testemunha vê o contrato
    já assinado. Ela confere o nome e o CPF que a equipe indicou, marca a
    declaração e assina com o dedo.
  * Situação: "aguardando o cliente" -> "assinado pelo cliente" (faltam as
    testemunhas) -> "completo" (cliente + 2 testemunhas). Contrato gerado
    antes das testemunhas existirem fica "assinado (sem testemunhas)": nada
    é inventado.

VERIFICAR DOCUMENTO
  Cada assinatura (cliente e testemunhas) ganha um código de verificação
  (AK-XXXX-XXXX). Em /verificar/ qualquer pessoa digita o código (ou lê o
  QR da folha impressa) e vê: o documento, o SHA-256 dele, a situação e as
  assinaturas com os nomes abreviados e a data. Nada mais.
"""
from __future__ import annotations

import re
import secrets
import time
import unicodedata

from django.core import signing
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import salted_hmac

from .models import AssinaturaTestemunha, DadosContrato, DocumentoAssinatura
from .validacoes import cpf_valido, formatar_documento, somente_digitos

#: Contratos deste modelo em diante têm testemunhas (core/contrato.py VERSAO).
MODELO_COM_TESTEMUNHAS = "2026-12"
VALIDADE_DO_LINK = 24 * 60 * 60
SAL = "core.testemunhas.link"
ALFABETO = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"   # sem 0/O e 1/I/L, que se confundem ao digitar


# ---------------------------------------------------------------- código
def novo_codigo() -> str:
    while True:
        codigo = "AK" + "".join(secrets.choice(ALFABETO) for _ in range(8))
        if not (DocumentoAssinatura.objects.filter(codigo_verificacao=codigo).exists()
                or AssinaturaTestemunha.objects.filter(codigo_verificacao=codigo).exists()):
            return codigo


def codigo_legivel(codigo: str) -> str:
    return f"{codigo[:2]}-{codigo[2:6]}-{codigo[6:10]}" if codigo and len(codigo) == 10 else codigo


def normalizar_codigo(texto: str) -> str:
    return re.sub(r"[^0-9A-Z]", "", (texto or "").upper())[:10]


def nome_abreviado(nome: str) -> str:
    """"Maria Exemplo Souza" -> "Maria E. S." (a página pública não mostra o nome inteiro)."""
    partes = [p for p in (nome or "").split() if p]
    if not partes:
        return ""
    return " ".join([partes[0]] + [p[0].upper() + "." for p in partes[1:] if p[0].isalpha()])


# ------------------------------------------------------------- situação
def exige_testemunhas(documento) -> bool:
    return (documento.conteudo or {}).get("modelo", "") >= MODELO_COM_TESTEMUNHAS


def situacao(documento, testemunhas=None) -> str:
    """"aguardando" | "assinado_cliente" | "completo" | "sem_testemunhas" | "substituido"."""
    if documento.situacao == DocumentoAssinatura.Situacao.SUBSTITUIDO:
        return "substituido"
    if not documento.assinado:
        return "aguardando"
    if not exige_testemunhas(documento):
        return "sem_testemunhas"
    testemunhas = list(documento.testemunhas.all()) if testemunhas is None else testemunhas
    return "completo" if sum(1 for t in testemunhas if t.assinado) >= 2 else "assinado_cliente"


ROTULOS = {
    "aguardando": "Aguardando o cliente",
    "assinado_cliente": "Assinado pelo cliente · faltam testemunhas",
    "completo": "Completo (cliente + 2 testemunhas)",
    "sem_testemunhas": "Assinado (sem testemunhas)",
    "substituido": "Substituído",
}


# ------------------------------------------------------------- indicar
class TestemunhaRecusada(Exception):
    def __init__(self, mensagem, campo=""):
        super().__init__(mensagem)
        self.campo = campo


def _sem_acento(texto):
    texto = unicodedata.normalize("NFD", (texto or "").lower())
    return " ".join("".join(c for c in texto if unicodedata.category(c) != "Mn").split())


def indicar(documento, ordem, *, nome, cpf, telefone="", usuario=None):
    """Grava (ou troca) a testemunha 1 ou 2 do contrato, com as conferências."""
    if documento.situacao == DocumentoAssinatura.Situacao.SUBSTITUIDO:
        raise TestemunhaRecusada("Este contrato foi substituído por outro.")
    if not exige_testemunhas(documento):
        raise TestemunhaRecusada("Este contrato é de antes das testemunhas: gere o contrato de novo para ter testemunhas.")
    if ordem not in (1, 2):
        raise TestemunhaRecusada("Escolha a testemunha 1 ou a 2.")
    nome = " ".join((nome or "").split())[:160]
    if len([p for p in nome.split(" ") if len(p) >= 2]) < 2:
        raise TestemunhaRecusada("Escreva o nome completo da testemunha.", "nome")
    cpf = somente_digitos(cpf)
    if not cpf_valido(cpf):
        raise TestemunhaRecusada("CPF da testemunha inválido: confira os números.", "cpf")
    contratante = somente_digitos(((documento.conteudo or {}).get("contratante") or {}).get("documento", ""))
    if cpf in (contratante, documento.assinante_documento):
        raise TestemunhaRecusada("A testemunha não pode ser o próprio contratante.", "cpf")
    dados = DadosContrato.atual()
    representante = ((documento.conteudo or {}).get("contratada") or {}).get("representante_nome") or dados.representante_nome
    if (dados.representante_cpf and cpf == dados.representante_cpf) or (
            representante and _sem_acento(nome) == _sem_acento(representante)):
        raise TestemunhaRecusada("A testemunha não pode ser o representante da ArtSkala que assina o contrato.", "nome")
    if _sem_acento(nome) == _sem_acento(((documento.conteudo or {}).get("contratante") or {}).get("nome", "")):
        raise TestemunhaRecusada("A testemunha não pode ser o próprio contratante.", "nome")
    with transaction.atomic():
        existentes = {t.ordem: t for t in AssinaturaTestemunha.objects.select_for_update().filter(documento=documento)}
        outra = existentes.get(3 - ordem)
        if outra and outra.cpf == cpf:
            raise TestemunhaRecusada("As duas testemunhas têm de ser pessoas diferentes (mesmo CPF).", "cpf")
        atual = existentes.get(ordem)
        if atual and atual.assinado:
            raise TestemunhaRecusada("Esta testemunha já assinou e não pode ser trocada.")
        if atual:
            atual.nome, atual.cpf, atual.telefone = nome, cpf, somente_digitos(telefone)[:13]
            atual.links_gerados = 0          # a contagem recomeça; os links da anterior morrem pelo CPF (_carga)
            atual.save()
            return atual
        return AssinaturaTestemunha.objects.create(
            documento=documento, ordem=ordem, nome=nome, cpf=cpf, telefone=somente_digitos(telefone)[:13],
            indicada_por=usuario if getattr(usuario, "is_authenticated", False) else None)


# ---------------------------------------------------------------- link
class _Assinador(signing.TimestampSigner):
    def signature(self, value, key=None):
        digest = salted_hmac(self.salt + "signer", value, key or self.key, algorithm=self.algorithm).digest()
        return signing.b62_encode(int.from_bytes(digest, "big"))


def _assinador():
    return _Assinador(salt=SAL, sep=".")


def _carga(t) -> str:
    # o CPF entra no "segredo" do link: trocar a testemunha mata o link da anterior
    return f"{t.pk}.{t.documento.hash_conteudo[:16]}.{salted_hmac('cpf', t.cpf).hexdigest()[:8]}"


def emitir_link(t):
    token = _assinador().sign(_carga(t))
    from django.db.models import F
    AssinaturaTestemunha.objects.filter(pk=t.pk).update(links_gerados=F("links_gerados") + 1)
    from .documento_assinatura import anotar
    anotar(t.documento, "link_testemunha", ordem=t.ordem, nome=t.nome)
    return token


_FORMATO = re.compile(r"^[0-9]+\.[0-9a-f]{16}\.[0-9a-f]{8}\.[0-9A-Za-z]+\.[0-9A-Za-z]+$")


def ler_link(token, *, bloquear=False):
    """(situação, testemunha). Situação: "valido", "expirado", "invalido",
    "assinado", "substituido", "suspenso" ou "falta_cliente"."""
    token = (token or "").strip()
    if len(token) > 220 or not _FORMATO.match(token):
        return "invalido", None
    try:
        carga = _assinador().unsign(token, max_age=VALIDADE_DO_LINK)
        expirado = False
    except signing.SignatureExpired:
        carga = _assinador().unsign(token)
        expirado = True
    except signing.BadSignature:
        return "invalido", None
    pk = carga.split(".", 1)[0]
    qs = AssinaturaTestemunha.objects.select_related("documento", "documento__orcamento")
    if bloquear:
        qs = qs.select_for_update(of=("self",))
    t = qs.filter(pk=pk).first() if pk.isdigit() else None
    if t is None:
        return "invalido", None
    if t.assinado:
        return "assinado", t
    if _carga(t) != carga or t.documento.situacao == DocumentoAssinatura.Situacao.SUBSTITUIDO:
        return "substituido", t
    if not t.documento.assinado:
        if not pode_antes_do_cliente(t.documento):
            return "falta_cliente", t
        from .documento_assinatura import motivo_da_suspensao
        if motivo_da_suspensao(t.documento):
            return "substituido", t
    if expirado:
        return "expirado", t
    return "valido", t


def pode_antes_do_cliente(documento) -> bool:
    """Opção de Dados do contrato (desligada por padrão)."""
    return bool(DadosContrato.atual().testemunhas_antes)


def conferir(t, *, nome, cpf, concordo):
    nome = " ".join((nome or "").split())[:160]
    if len([p for p in nome.split(" ") if len(p) >= 2]) < 2:
        raise TestemunhaRecusada("Escreva o nome completo (nome e sobrenome).", "nome")
    cpf = somente_digitos(cpf)
    if not cpf_valido(cpf):
        raise TestemunhaRecusada("CPF inválido. Confira os números.", "documento")
    if cpf != t.cpf:
        raise TestemunhaRecusada("Este CPF não confere com o da testemunha indicada pela ArtSkala.", "documento")
    if _sem_acento(nome).split(" ")[0] != _sem_acento(t.nome).split(" ")[0]:
        raise TestemunhaRecusada("O nome não confere com o da testemunha indicada. Escreva o nome completo.", "nome")
    if not concordo:
        raise TestemunhaRecusada("Marque a declaração para assinar como testemunha.", "concordo")
    return nome


def assinar(t, *, nome, png, ip, navegador):
    from .documento_assinatura import anotar, hash_do_retrato
    t.situacao = AssinaturaTestemunha.Situacao.ASSINADO
    t.nome = nome
    t.assinado_em = timezone.now()
    t.assinatura_png = png
    t.assinatura_ip = ip or None
    t.assinatura_navegador = (navegador or "")[:400]
    t.hash_assinado = hash_do_retrato(t.documento.conteudo)
    t.codigo_verificacao = novo_codigo()
    t.save()
    anotar(t.documento, "testemunha_assinou", ordem=t.ordem, nome=nome)
    return t


def registrar_abertura(t, navegador):
    from .documento_assinatura import anotar, aparelho_de
    agora = timezone.now()
    primeira = not t.aberto_em or (agora - t.aberto_em).total_seconds() > 1800
    AssinaturaTestemunha.objects.filter(pk=t.pk).update(aberto_em=agora)
    if primeira:
        anotar(t.documento, "testemunha_abriu", ordem=t.ordem, aparelho=aparelho_de(navegador))


def expira_em(token) -> int:
    try:
        return signing.b62_decode(token.rsplit(".", 2)[1]) + VALIDADE_DO_LINK
    except (IndexError, ValueError):
        return int(time.time())


def png_data_url(t) -> str:
    import base64
    return "data:image/png;base64," + base64.b64encode(bytes(t.assinatura_png)).decode() if t.assinatura_png else ""


def para_a_folha(documento) -> dict:
    """O bloco das testemunhas na folha (só os que assinaram aparecem com traço)."""
    testemunhas = {t.ordem: t for t in documento.testemunhas.all()} if documento.pk else {}
    return {
        "exige": exige_testemunhas(documento),
        "lista": [{"ordem": n, "t": testemunhas.get(n), "img": png_data_url(testemunhas[n]) if n in testemunhas and testemunhas[n].assinado else "",
                   "cpf": formatar_documento(testemunhas[n].cpf) if n in testemunhas else ""} for n in (1, 2)],
        "situacao": situacao(documento, list(testemunhas.values())),
    }

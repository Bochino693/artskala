"""O contrato para assinar no celular: retrato congelado, link de 24 horas e a assinatura.

QUATRO PEÇAS (desenho trazido do sistema da Lazer & Sport, código próprio):

  1. O RETRATO (`retrato`). Na hora de gerar, o orçamento aprovado vira um
     JSON com o contrato inteiro já escrito: partes, itens, valores, prazo e
     as cláusulas (core/contrato.py). Esse JSON é o documento e o SHA-256
     dele (`hash_do_retrato`) é a impressão digital. Editar o orçamento
     depois não muda o papel.
  2. O LINK (`emitir_link` / `ler_link`). Um TimestampSigner do Django com
     sal próprio sobre "id.começo-do-hash", em letras e números. Não há
     tabela de tokens: ninguém fabrica um link, não dá para trocar o id por
     outro documento, e o servidor recusa o que tiver mais de 24 horas.
     Gerar de novo muda o hash e mata todos os links velhos.
  3. A ASSINATURA (`conferir_campos`, `png_da_assinatura`, `assinar`). Nome
     completo, CPF/CNPJ conferido com o do contrato, "Li e concordo" e o
     traço do dedo em PNG (conferido e regravado). Grava data, IP, aparelho
     e o hash conferido. Assinado, não se assina de novo.
  4. O DIÁRIO DE BORDO (`anotar`): gerado, links, aberto, recusas e assinado.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import io
import json
import re
import time
import unicodedata
from dataclasses import dataclass
from decimal import Decimal

from django.core import signing
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from django.utils.crypto import salted_hmac

from . import contrato
from .dinheiro import codigo, formatar_brl
from .models import DadosContrato, DocumentoAssinatura, Orcamento
from .validacoes import (
    cnpj_valido, documento_valido, formatar_cep, formatar_documento, formatar_telefone, mascarar_documento,
    somente_digitos, tipo_documento,
)

VALIDADE_DO_LINK = 24 * 60 * 60
#: Quem abriu um link válido tem este tempo, no mesmo navegador, para assinar
#: mesmo que o link vença no meio da leitura.
TEMPO_PARA_ASSINAR = 30 * 60
CHAVE_DA_SESSAO = "contrato_aberto"
SAL_DO_LINK = "core.documento_assinatura.link"
PEDACO_DO_HASH = 16
TAMANHO_DO_DIARIO = 80
TAMANHO_MAXIMO_DA_ASSINATURA = 300 * 1024
LADO_MAXIMO_DA_ASSINATURA = 2400


def prazo_do_link() -> str:
    return "24 horas"


# ======================================================================
# 1. O RETRATO
# ======================================================================
def _limpo(texto):
    return " ".join(str(texto or "").split())


def _endereco(obj) -> str:
    if obj is None:
        return ""
    rua = ", ".join(p for p in (_limpo(obj.endereco), _limpo(obj.numero), _limpo(obj.complemento)) if p)
    cidade = "/".join(p for p in (_limpo(obj.cidade), _limpo(obj.uf)) if p)
    partes = [rua, _limpo(obj.bairro), cidade, f"CEP {formatar_cep(obj.cep)}" if obj.cep else ""]
    return " – ".join(p for p in partes if p)


def _contratada(dados) -> dict:
    """A CONTRATADA no retrato: o que está em Dados do contrato e, em branco, os
    dados públicos da ArtSkala (DadosContrato.PADRAO). Nunca trava."""
    nome_fantasia = dados.valor("nome_fantasia")
    cidade = dados.valor("cidade_foro")
    return {
        "razao_social": _limpo(dados.razao_social) or nome_fantasia,
        "nome_fantasia": nome_fantasia,
        "cnpj": formatar_documento(dados.cnpj) if cnpj_valido(somente_digitos(dados.cnpj)) else "",
        "endereco_sede": dados.valor("endereco_sede"),
        "representante_nome": _limpo(dados.representante_nome),
        "representante_rg": _limpo(dados.representante_rg),
        "representante_endereco": _limpo(dados.representante_endereco),
        "foro": "/".join(p for p in (cidade, dados.valor("uf_foro").upper()) if p),
        "cidade": cidade,
    }


def _contratante(orcamento) -> dict:
    cliente = orcamento.cliente if orcamento.cliente_id else None
    doc = somente_digitos(orcamento.cliente_documento) or (cliente.documento if cliente else "")
    # o endereço mais completo: o do cadastro com rua; senão o do orçamento; senão a cidade do cadastro
    endereco = (_endereco(cliente) if cliente and cliente.endereco else "") or _endereco(orcamento) \
        or (_endereco(cliente) if cliente else "")
    return {
        "nome": _limpo(orcamento.cliente_nome or (cliente.nome if cliente else "")),
        "documento": formatar_documento(doc) if documento_valido(doc) else "",
        "telefone": formatar_telefone(orcamento.cliente_telefone or (cliente.telefone if cliente else "")),
        "email": _limpo(orcamento.cliente_email or (cliente.email if cliente else "")),
        "endereco": endereco,
        "contato": _limpo(cliente.contato) if cliente else "",
    }


def foto_do_item(item, medida="120x120") -> str:
    """O endereço da foto do item, no tamanho pedido ("" sem foto)."""
    if not item.foto:
        return ""
    from .templatetags.artskala import tamanho
    try:
        return tamanho(item.foto.url, medida)
    except Exception:            # nome antigo sem armazenamento: o quadro sai sem a foto
        return ""


def impressao_do_orcamento(orcamento) -> str:
    """Resumo do que o contrato copia do orçamento (para saber se ele mudou depois)."""
    # a foto enviada no item entra (a do cadastro é cópia e não muda o contrato)
    itens = [(i.nome_display(), i.quantidade, str(i.valor_unitario)) + ((i.foto.name,) if i.foto_propria and i.foto else ())
             for i in orcamento.itens.all()]
    chave = [itens, str(orcamento.valor_total()), orcamento.forma_pagamento, orcamento.prazo_execucao,
             str(orcamento.data_prevista_entrega or ""), orcamento.cliente_nome, orcamento.cliente_documento,
             _endereco(orcamento), orcamento.titulo, str(orcamento.mao_de_obra), str(orcamento.frete),
             str(orcamento.desconto_percentual), orcamento.cliente_telefone, orcamento.cliente_email]
    return hashlib.sha256(json.dumps(chave, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:20]


def retrato(orcamento, dados=None) -> dict:
    """O contrato inteiro, como será assinado (só texto e números já escritos)."""
    dados = dados or DadosContrato.atual()
    agora = timezone.localtime()
    contratada = _contratada(dados)
    contratante = _contratante(orcamento)
    total = orcamento.valor_total().quantize(Decimal("0.01"))
    itens = [{
        "descricao": i.nome_display(),
        "quantidade": i.quantidade,
        "unitario": formatar_brl(i.valor_unitario),
        "subtotal": formatar_brl(i.subtotal()),
        "foto": foto_do_item(i, "120x120"),
    } for i in orcamento.itens.all()]
    prazo = _limpo(orcamento.prazo_execucao) or "a ser combinado entre as partes, por escrito"
    data_prevista = (f" A instalação está prevista para {orcamento.data_prevista_entrega:%d/%m/%Y}."
                     if orcamento.data_prevista_entrega else "")
    forma = orcamento.get_forma_pagamento_display()
    forma_texto = "conforme combinado entre as partes, por escrito" if orcamento.forma_pagamento == "A_COMBINAR" else forma
    local = _endereco(orcamento) or "a ser combinado entre as partes"
    valores = {
        "codigo": codigo(orcamento), "titulo_proposta": _limpo(orcamento.titulo), "local_instalacao": local,
        "total": formatar_brl(total), "total_extenso": contrato.reais_por_extenso(total),
        "forma_pagamento": forma_texto, "prazo": prazo, "data_prevista": data_prevista,
        "garantia_meses": f"{dados.garantia_meses:02d}", "garantia_extenso": contrato.numero_por_extenso(dados.garantia_meses),
        "multa": dados.multa_percentual, "multa_extenso": contrato.numero_por_extenso(dados.multa_percentual),
        "foro": contratada["foro"] or "domicílio do CONTRATANTE",
    }
    return {
        "tipo": contrato.TIPO,
        "modelo": contrato.VERSAO,
        "titulo": contrato.TITULO,
        "titulo_curto": contrato.TITULO_CURTO,
        "emitido_em": agora.isoformat(timespec="seconds"),
        "emitido_em_texto": agora.strftime("%d/%m/%Y às %H:%M"),
        "contratada": contratada,
        "contratante": contratante,
        "proposta": {
            "codigo": codigo(orcamento),
            "titulo": _limpo(orcamento.titulo),
            "data": timezone.localtime(orcamento.criacao).strftime("%d/%m/%Y"),
            "aprovada_em": timezone.localtime(orcamento.respondido_em).strftime("%d/%m/%Y")
            if orcamento.respondido_em and orcamento.resposta == "APROVOU" else "",
            "aprovada_por": orcamento.respondido_por if orcamento.resposta == "APROVOU" else "",
        },
        "local_instalacao": local,
        "itens": itens,
        "valores": {
            "itens": formatar_brl(orcamento.valor_itens()),
            "mao_de_obra": formatar_brl(orcamento.mao_de_obra) if orcamento.mao_de_obra else "",
            "frete": formatar_brl(orcamento.frete) if orcamento.frete else "",
            "bruto": formatar_brl(orcamento.valor_bruto()),
            "desconto": formatar_brl(orcamento.valor_desconto()) if orcamento.valor_desconto() else "",
            "desconto_percentual": f"{orcamento.desconto_percentual.normalize():f}".replace(".", ",")
            if orcamento.desconto_percentual else "",
            "total": formatar_brl(total),
            "total_extenso": contrato.reais_por_extenso(total),
        },
        "pagamento": forma,
        "prazo": prazo,
        "garantia_meses": dados.garantia_meses,
        "multa_percentual": dados.multa_percentual,
        "preambulo": contrato.PREAMBULO.format(contratada=contrato.qualificacao_contratada(contratada),
                                               contratante=contrato.qualificacao_contratante(contratante)),
        "secoes": contrato.secoes(valores),
        "fecho": contrato.FECHO,
        "local_data": ", ".join(p for p in (contratada["cidade"], contrato.data_por_extenso(agora.date())) if p),
        "origem": impressao_do_orcamento(orcamento),
    }


def hash_do_retrato(conteudo: dict) -> str:
    """SHA-256 do JSON canônico (chaves ordenadas, sem espaços)."""
    serializado = json.dumps(conteudo, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(serializado).hexdigest()


# ======================================================================
# GERAR
# ======================================================================
class ContratoRecusado(Exception):
    pass


def documento_atual(orcamento):
    return (DocumentoAssinatura.objects.filter(orcamento=orcamento)
            .exclude(situacao=DocumentoAssinatura.Situacao.SUBSTITUIDO).order_by("-id").first())


def motivo_da_suspensao(documento, orcamento=None) -> str:
    orcamento = orcamento or documento.orcamento
    if not orcamento.ativo:
        return "excluido"
    if orcamento.status != "APROVADO":
        return "aprovacao"
    return ""


def situacao_do_cartao(orcamento, documento) -> str:
    """"bloqueado", "gerar", "aguardando", "assinado" ou "suspenso"."""
    if documento is None:
        return "gerar" if orcamento.status == "APROVADO" else "bloqueado"
    if not documento.assinado and motivo_da_suspensao(documento, orcamento):
        return "suspenso"
    return documento.situacao


def gerar(orcamento, usuario, *, por=""):
    with transaction.atomic():
        orcamento = Orcamento.objects.select_for_update().get(pk=orcamento.pk)
        dados = DadosContrato.atual()
        falta = contrato.pendencias(orcamento, dados)
        if falta:
            raise ContratoRecusado("O contrato não saiu: " + "; ".join(falta) + ".")
        anteriores = list(DocumentoAssinatura.objects.select_for_update().filter(orcamento=orcamento)
                          .exclude(situacao=DocumentoAssinatura.Situacao.SUBSTITUIDO))
        if any(d.assinado for d in anteriores):
            raise ContratoRecusado("Este orçamento já tem contrato assinado. Ele é o que vale.")
        for d in anteriores:
            d.situacao = DocumentoAssinatura.Situacao.SUBSTITUIDO
            d.save(update_fields=["situacao", "atualizado"])
        conteudo = retrato(orcamento, dados)
        documento = DocumentoAssinatura.objects.create(
            orcamento=orcamento, conteudo=conteudo, hash_conteudo=hash_do_retrato(conteudo),
            criado_por=usuario if getattr(usuario, "is_authenticated", False) else None,
        )
    if not por:
        por = (usuario.get_full_name() or usuario.username) if getattr(usuario, "is_authenticated", False) else "equipe"
    anotar(documento, "gerado", por=por, refeito=bool(anteriores))
    return documento


def reabrir_para_corrigir(orcamento, usuario, motivo=""):
    """O contrato ASSINADO que precisa de correção (valor, item, dado do cliente).

    Nada se apaga: o assinado vira "substituído" e fica guardado com a
    assinatura, o IP, o hash e o diário (a /verificar/ continua achando a via,
    marcada como substituída). O orçamento volta a ser editável; ao salvar,
    sai um contrato novo para o cliente assinar de novo (links de 24 h).
    Devolve o documento reaberto."""
    with transaction.atomic():
        orcamento = Orcamento.objects.select_for_update().get(pk=orcamento.pk)
        documento = (DocumentoAssinatura.objects.select_for_update()
                     .filter(orcamento=orcamento, situacao=DocumentoAssinatura.Situacao.ASSINADO)
                     .order_by("-id").first())
        if documento is None:
            raise ContratoRecusado("Este orçamento não tem contrato assinado.")
        documento.situacao = DocumentoAssinatura.Situacao.SUBSTITUIDO
        documento.save(update_fields=["situacao", "atualizado"])
    por = (usuario.get_full_name() or usuario.username) if getattr(usuario, "is_authenticated", False) else "equipe"
    anotar(documento, "reaberto", por=por, motivo=" ".join(str(motivo or "").split())[:200])
    return documento


def desatualizado(documento, orcamento) -> bool:
    """O orçamento mudou depois que este contrato (ainda não assinado) saiu?"""
    return bool(documento and not documento.assinado
                and (documento.conteudo or {}).get("origem") != impressao_do_orcamento(orcamento))


def preparar(orcamento, usuario=None, *, por=""):
    """O contrato pronto para o link de 24 h, sem ninguém clicar em "Gerar".

    Chamado quando a proposta é APROVADA (pelo cliente no link ou pela equipe)
    e quando a equipe salva o orçamento aprovado: gera o contrato que falta, ou
    REFAZ o que espera assinatura se o orçamento mudou (os links velhos morrem
    na hora). Assinado não muda. Devolve (documento, "gerado"|"refeito"|""),
    e nunca derruba quem chama: a aprovação e o orçamento ficam gravados.
    """
    import logging
    documento = documento_atual(orcamento)
    if documento is not None and documento.assinado:
        return documento, ""
    if contrato.pendencias(orcamento):
        return documento, ""
    if documento is not None and not desatualizado(documento, orcamento):
        return documento, ""
    try:
        novo = gerar(orcamento, usuario, por=por)
    except Exception:  # noqa: BLE001 -- a aprovação/edição já está gravada; o cartão oferece "Gerar contrato"
        logging.getLogger(__name__).exception("Contrato do orçamento %s não foi preparado", orcamento.pk)
        return documento, ""
    return novo, ("refeito" if documento is not None else "gerado")


# ======================================================================
# 2. O LINK
# ======================================================================
class _Assinador(signing.TimestampSigner):
    """O TimestampSigner do Django com a assinatura em base 62 (sem "_" e "-",
    que o WhatsApp corta) e o ponto como separador."""

    def signature(self, value, key=None):
        digest = salted_hmac(self.salt + "signer", value, key or self.key, algorithm=self.algorithm).digest()
        return signing.b62_encode(int.from_bytes(digest, "big"))


def _assinador():
    return _Assinador(salt=SAL_DO_LINK, sep=".")


def _carga(documento) -> str:
    return f"{documento.pk}.{documento.hash_conteudo[:PEDACO_DO_HASH]}"


def _nasceu_em(token) -> int:
    try:
        return signing.b62_decode(token.rsplit(".", 2)[1])
    except (IndexError, ValueError):
        return 0


CANAIS = {"painel": "QR / link do painel", "whatsapp": "WhatsApp", "proposta": "pela proposta (o cliente)"}


def emitir_link(documento, canal="painel"):
    token = _assinador().sign(_carga(documento))
    DocumentoAssinatura.objects.filter(pk=documento.pk).update(links_gerados=F("links_gerados") + 1,
                                                               ultimo_link_em=timezone.now())
    documento.refresh_from_db(fields=["links_gerados", "ultimo_link_em"])
    anotar(documento, "link", numero=documento.links_gerados, canal=canal)
    return token, _nasceu_em(token) + VALIDADE_DO_LINK


_FORMATO_DO_TOKEN = re.compile(r"^[0-9]+\.[0-9a-f]{%d}\.[0-9A-Za-z]+\.[0-9A-Za-z]+$" % PEDACO_DO_HASH)


@dataclass
class LeituraDoLink:
    """situacao: "valido", "expirado", "substituido", "suspenso", "assinado" ou "invalido"."""
    situacao: str
    documento: DocumentoAssinatura | None = None
    expira_em: int = 0

    @property
    def valido(self):
        return self.situacao == "valido"


def ler_link(token, *, bloquear=False) -> LeituraDoLink:
    """Primeiro a assinatura do link (fabricado ou cortado = inválido, sem ir ao
    banco), depois o documento: assinado vira comprovante mesmo com o link
    vencido; versão trocada = substituído; orçamento que deixou de estar
    aprovado = suspenso; por último o relógio."""
    token = (token or "").strip()
    if len(token) > 200 or not _FORMATO_DO_TOKEN.match(token):
        return LeituraDoLink("invalido")
    assinador = _assinador()
    try:
        carga = assinador.unsign(token, max_age=VALIDADE_DO_LINK)
        expirado = False
    except signing.SignatureExpired:
        carga = assinador.unsign(token)
        expirado = True
    except signing.BadSignature:
        return LeituraDoLink("invalido")
    pk, _, pedaco = carga.partition(".")
    consulta = DocumentoAssinatura.objects.select_related("orcamento")
    if bloquear:
        consulta = consulta.select_for_update()
    documento = consulta.filter(pk=pk).first() if pk.isdigit() else None
    if documento is None:
        return LeituraDoLink("invalido")
    expira_em = _nasceu_em(token) + VALIDADE_DO_LINK
    if documento.assinado:
        return LeituraDoLink("assinado", documento, expira_em)
    if documento.situacao == DocumentoAssinatura.Situacao.SUBSTITUIDO or documento.hash_conteudo[:PEDACO_DO_HASH] != pedaco:
        return LeituraDoLink("substituido", documento, expira_em)
    if motivo_da_suspensao(documento):
        return LeituraDoLink("suspenso", documento, expira_em)
    if expirado:
        return LeituraDoLink("expirado", documento, expira_em)
    return LeituraDoLink("valido", documento, expira_em)


def liberar_aparelho(sessao, documento) -> int:
    marcas = dict(sessao.get(CHAVE_DA_SESSAO) or {})
    agora = int(time.time())
    pedaco = documento.hash_conteudo[:PEDACO_DO_HASH]
    marca = marcas.get(str(documento.pk))
    if marca and marca.get("hash") == pedaco and int(marca.get("ate") or 0) > agora:
        return int(marca["ate"])
    ate = agora + TEMPO_PARA_ASSINAR
    marcas = {k: v for k, v in marcas.items() if int((v or {}).get("ate") or 0) > agora}
    marcas[str(documento.pk)] = {"hash": pedaco, "ate": ate}
    sessao[CHAVE_DA_SESSAO] = marcas
    return ate


def aparelho_liberado(sessao, documento) -> int:
    marca = (sessao.get(CHAVE_DA_SESSAO) or {}).get(str(documento.pk)) if documento else None
    if not marca or marca.get("hash") != documento.hash_conteudo[:PEDACO_DO_HASH]:
        return 0
    ate = int(marca.get("ate") or 0)
    return ate if ate > int(time.time()) else 0


def qr_svg(texto: str) -> str:
    """O QR do link em SVG desenhado aqui (sem rede, sem imagem gravada)."""
    import qrcode
    from qrcode.constants import ERROR_CORRECT_M

    qr = qrcode.QRCode(version=None, error_correction=ERROR_CORRECT_M, border=2)
    qr.add_data(texto)
    qr.make(fit=True)
    matriz = qr.get_matrix()
    lado = len(matriz)
    trechos = []
    for y, linha in enumerate(matriz):
        x = 0
        while x < lado:
            if linha[x]:
                inicio = x
                while x < lado and linha[x]:
                    x += 1
                trechos.append(f"M{inicio} {y}h{x - inicio}v1h-{x - inicio}z")
            else:
                x += 1
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {lado} {lado}" shape-rendering="crispEdges" '
            f'role="img" aria-label="QR Code do link de assinatura"><rect width="{lado}" height="{lado}" fill="#fff"/>'
            f'<path fill="#111" d="{"".join(trechos)}"/></svg>')


def mensagem_whatsapp(documento, link) -> str:
    c = documento.conteudo or {}
    nome = ((c.get("contratante") or {}).get("nome") or "").split(" ")[0]
    proposta = (c.get("proposta") or {}).get("codigo", "")
    return "\n".join([
        f"Olá, {nome}!" if nome else "Olá!",
        "",
        f"Sua proposta {proposta} foi aprovada. Obrigado!",
        "Agora é só assinar o contrato de fabricação e instalação, direto no celular:",
        link,
        "",
        f"O link vale {prazo_do_link()}. Se passar, é só pedir outro.",
        "ArtSkala · Comunicação visual",
    ])


def mensagem_copia(documento, link) -> str:
    c = documento.conteudo or {}
    nome = ((c.get("contratante") or {}).get("nome") or "").split(" ")[0]
    return "\n".join([f"Olá, {nome}!" if nome else "Olá!", "",
                      "Segue a sua via do contrato assinado com a ArtSkala (dá para salvar em PDF):", link, "",
                      "ArtSkala · Comunicação visual"])


# ======================================================================
# 4. O DIÁRIO DE BORDO
# ======================================================================
def anotar(documento, tipo, **dados):
    """Uma linha no diário (nunca derruba quem chama). Links seguidos do mesmo
    canal e recusas seguidas do mesmo campo viram uma linha só."""
    import logging
    try:
        agora = timezone.now().isoformat()
        diario = list(DocumentoAssinatura.objects.filter(pk=documento.pk).values_list("diario", flat=True).first() or [])
        ultimo = diario[-1] if diario else None
        if tipo == "link" and ultimo and ultimo.get("tipo") == "link" and ultimo.get("canal") == dados.get("canal"):
            ultimo["ate"] = dados.get("numero")
            ultimo["fim"] = agora
        elif tipo == "recusa" and ultimo and ultimo.get("tipo") == "recusa" and ultimo.get("campo") == dados.get("campo"):
            ultimo["vezes"] = int(ultimo.get("vezes") or 1) + 1
            ultimo["fim"] = agora
        else:
            diario.append({"quando": agora, "tipo": tipo, **dados})
        diario = diario[-TAMANHO_DO_DIARIO:]
        DocumentoAssinatura.objects.filter(pk=documento.pk).update(diario=diario)
        documento.diario = diario
    except Exception:  # noqa: BLE001
        logging.getLogger(__name__).exception("Diário do contrato %s", getattr(documento, "pk", None))
    try:
        from .diario import do_contrato       # o diário de bordo da equipe (sino)
        do_contrato(documento, tipo, dados)
    except Exception:  # noqa: BLE001
        logging.getLogger(__name__).exception("Diário de bordo do contrato %s", getattr(documento, "pk", None))


def linhas_do_diario(documento) -> list[dict]:
    from datetime import datetime
    linhas = []
    for e in reversed(list(documento.diario or [])):
        try:
            quando = timezone.localtime(datetime.fromisoformat(e.get("fim") or e.get("quando")))
        except (TypeError, ValueError):
            quando = None
        tipo = e.get("tipo")
        if tipo == "gerado":
            texto = ("Contrato refeito" if e.get("refeito") else "Contrato gerado") + f" por {e.get('por') or 'equipe'}"
        elif tipo == "link":
            de, ate = e.get("numero"), e.get("ate")
            numeros = f"Links {de} a {ate}" if ate and ate != de else f"Link {de}"
            texto = f"{numeros} de 24 h · {CANAIS.get(e.get('canal'), 'painel')}"
        elif tipo == "aberto":
            texto = f"O cliente abriu o contrato ({e.get('aparelho') or 'aparelho'})"
        elif tipo == "recusa":
            vezes = int(e.get("vezes") or 1)
            texto = f"Envio recusado: {e.get('motivo') or 'campo a corrigir'}" + (f" ({vezes}x)" if vezes > 1 else "")
        elif tipo == "assinado":
            texto = f"Assinado por {e.get('nome') or 'cliente'}"
        elif tipo == "link_testemunha":
            texto = f"Link de 24 h para a testemunha {e.get('ordem')} ({e.get('nome') or ''})"
        elif tipo == "testemunha_abriu":
            texto = f"A testemunha {e.get('ordem')} abriu o contrato ({e.get('aparelho') or 'aparelho'})"
        elif tipo == "testemunha_assinou":
            texto = f"Testemunha {e.get('ordem')} assinou: {e.get('nome') or ''}"
        elif tipo == "reaberto":
            texto = (f"Reaberto para correção por {e.get('por') or 'equipe'}: esta via assinada foi substituída"
                     + (f" ({e.get('motivo')})" if e.get("motivo") else ""))
        else:
            continue
        linhas.append({"quando": quando, "tipo": tipo, "texto": texto})
    return linhas


def aparelho_de(navegador: str) -> str:
    t = (navegador or "").lower()
    if "iphone" in t or "ipad" in t:
        return "iPhone"
    if "android" in t:
        return "Android"
    if "mobile" in t:
        return "celular"
    return "computador"


def registrar_abertura(documento, navegador):
    agora = timezone.now()
    primeira = not documento.aberto_em or (agora - documento.aberto_em).total_seconds() >= TEMPO_PARA_ASSINAR
    DocumentoAssinatura.objects.filter(pk=documento.pk).update(aberto_em=agora)
    documento.aberto_em = agora
    if primeira:
        anotar(documento, "aberto", aparelho=aparelho_de(navegador))


# ======================================================================
# 3. A ASSINATURA
# ======================================================================
class AssinaturaRecusada(Exception):
    def __init__(self, mensagem, campo=""):
        super().__init__(mensagem)
        self.campo = campo


def _sem_acento(texto):
    texto = unicodedata.normalize("NFD", (texto or "").lower())
    return " ".join("".join(c for c in texto if unicodedata.category(c) != "Mn").split())


def conferir_campos(documento, *, nome, cpf_cnpj, concordo):
    """Nome completo, CPF/CNPJ e "Li e concordo", conferidos com o contrato.

    O CPF/CNPJ, quando o contrato tem um, TEM de ser o dele: é o que impede um
    terceiro com o link de assinar no nome do cliente. Pessoa física: o
    primeiro nome também tem de ser o do contrato. Empresa (CNPJ): quem assina
    é o representante, com o nome dele.
    """
    nome = re.sub(r"\s+", " ", (nome or "").strip())[:160]
    if len([p for p in nome.split(" ") if len(p.strip(".")) >= 2]) < 2:
        raise AssinaturaRecusada("Escreva o nome completo (nome e sobrenome).", "nome")
    doc = somente_digitos(cpf_cnpj)
    if not documento_valido(doc):
        raise AssinaturaRecusada(f"{tipo_documento(doc)} inválido. Confira os números.", "documento")
    contratante = (documento.conteudo or {}).get("contratante") or {}
    do_contrato = somente_digitos(contratante.get("documento", ""))
    if documento_valido(do_contrato) and do_contrato != doc:
        raise AssinaturaRecusada(
            f"Este {tipo_documento(doc)} não confere com o do contrato ({mascarar_documento(do_contrato)}). "
            "Confira os números ou fale com a ArtSkala.", "documento")
    if len(doc) == 11 and contratante.get("nome") and (not do_contrato or len(do_contrato) == 11):
        primeiro_contrato = _sem_acento(contratante["nome"]).split(" ")[0]
        if primeiro_contrato and _sem_acento(nome).split(" ")[0] != primeiro_contrato:
            raise AssinaturaRecusada(
                "O nome não confere com o do contrato. Escreva o seu nome completo como está no contrato.", "nome")
    if not concordo:
        raise AssinaturaRecusada("Marque “Li e concordo” para assinar.", "concordo")
    return nome, doc


def png_da_assinatura(data_url: str) -> bytes:
    """O traço do dedo conferido (PNG de verdade, medidas, tem traço) e regravado."""
    from PIL import Image, ImageChops, UnidentifiedImageError

    texto = (data_url or "").strip()
    prefixo = "data:image/png;base64,"
    if not texto.startswith(prefixo):
        raise AssinaturaRecusada("Assine no quadro com o dedo (ou o mouse).", "assinatura")
    corpo = texto[len(prefixo):]
    if len(corpo) > TAMANHO_MAXIMO_DA_ASSINATURA * 4 // 3 + 8:
        raise AssinaturaRecusada("A imagem da assinatura ficou grande demais. Limpe e assine de novo.", "assinatura")
    try:
        bruto = base64.b64decode(corpo, validate=True)
    except (binascii.Error, ValueError):
        raise AssinaturaRecusada("A assinatura não chegou inteira. Assine de novo.", "assinatura")
    if len(bruto) > TAMANHO_MAXIMO_DA_ASSINATURA or not bruto.startswith(b"\x89PNG\r\n\x1a\n"):
        raise AssinaturaRecusada("A assinatura não chegou inteira. Assine de novo.", "assinatura")
    try:
        imagem = Image.open(io.BytesIO(bruto))
        if imagem.format != "PNG":
            raise AssinaturaRecusada("A assinatura não chegou inteira. Assine de novo.", "assinatura")
        largura, altura = imagem.size
        if not (40 <= largura <= LADO_MAXIMO_DA_ASSINATURA and 20 <= altura <= LADO_MAXIMO_DA_ASSINATURA):
            raise AssinaturaRecusada("A assinatura não chegou inteira. Assine de novo.", "assinatura")
        imagem = imagem.convert("RGBA")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise AssinaturaRecusada("A assinatura não chegou inteira. Assine de novo.", "assinatura")
    cinza = imagem.convert("LA")
    tinta = Image.eval(cinza.getchannel("L"), lambda v: 255 if v < 160 else 0)
    visivel = Image.eval(cinza.getchannel("A"), lambda v: 255 if v > 40 else 0)
    caixa = ImageChops.multiply(tinta, visivel).getbbox()
    if not caixa or ((caixa[2] - caixa[0]) < 12 and (caixa[3] - caixa[1]) < 12):
        raise AssinaturaRecusada("O quadro está em branco. Assine com o dedo antes de enviar.", "assinatura")
    saida = io.BytesIO()
    imagem.save(saida, format="PNG", optimize=True)
    return saida.getvalue()


def assinar(documento, *, nome, cpf_cnpj, png, ip, navegador):
    """Grava a assinatura. Quem chama já travou a linha e conferiu o link."""
    documento.situacao = DocumentoAssinatura.Situacao.ASSINADO
    documento.assinado_em = timezone.now()
    documento.assinante_nome = nome
    documento.assinante_documento = cpf_cnpj
    documento.assinatura_png = png
    documento.assinatura_ip = ip or None
    documento.assinatura_navegador = (navegador or "")[:400]
    documento.hash_assinado = hash_do_retrato(documento.conteudo)
    from .testemunhas import novo_codigo
    documento.codigo_verificacao = novo_codigo()
    documento.save(update_fields=["situacao", "assinado_em", "assinante_nome", "assinante_documento",
                                  "assinatura_png", "assinatura_ip", "assinatura_navegador", "hash_assinado",
                                  "codigo_verificacao", "atualizado"])
    anotar(documento, "assinado", nome=nome)
    return documento


def assinatura_data_url(documento) -> str:
    if not documento.assinatura_png:
        return ""
    return "data:image/png;base64," + base64.b64encode(bytes(documento.assinatura_png)).decode("ascii")


def codigo_do_documento(documento) -> str:
    c = documento.conteudo or {}
    partes = [f"Contrato da proposta {(c.get('proposta') or {}).get('codigo', '')}".strip()]
    if documento.hash_conteudo:
        partes.append(f"integridade {documento.hash_conteudo[:10]}")
    return " · ".join(partes)

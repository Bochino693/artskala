"""A página em que o CLIENTE assina o contrato no celular, e o comprovante.

  /contrato/assinar/<token>/     o link de 24 horas (core/documento_assinatura.py)
  /contrato/assinado/<código>/   a via do cliente (código UUID aleatório), só
                                 para contrato assinado

A página mostra o contrato daquele link e mais nada; o CPF/CNPJ aparece
mascarado; o envio leva o CSRF, passa por um freio por IP e trava a linha do
documento (duas abas assinando juntas: só a primeira grava).
"""
from __future__ import annotations

import time
from datetime import datetime, timezone as dt_timezone

from django.db import transaction
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from . import assinatura_representante
from . import documento_assinatura as svc
from .models import DadosContrato, DocumentoAssinatura
from .proposta import WHATSAPP_EMPRESA, cabecalhos_privados, ip_da_requisicao, tentativas_estouradas
from .validacoes import formatar_documento, mascarar_documento


def _verificacao(documento, request):
    """O código e o QR de "Verificar documento" que vão impressos na folha."""
    if not documento.codigo_verificacao:
        return {}
    from django.conf import settings
    from .testemunhas import codigo_legivel
    caminho = reverse("verificar_documento_codigo", args=[documento.codigo_verificacao], urlconf=settings.ROOT_URLCONF)
    if request is None:
        url = settings.SITE_URL + caminho
    elif getattr(request, "is_interno", False):
        url = settings.SITE_URL + caminho
    else:
        url = request.build_absolute_uri(caminho)
    return {"verificar_codigo": codigo_legivel(documento.codigo_verificacao), "verificar_url": url,
            "verificar_qr": svc.qr_svg(url)}


def contexto_da_folha(documento, *, painel=False, request=None):
    """O que a folha do contrato precisa. CPF/CNPJ inteiro só no painel."""
    conteudo = documento.conteudo or {}
    contratante = conteudo.get("contratante") or {}
    doc_cliente = contratante.get("documento", "")
    imagem = assinatura_representante.para_o_documento(documento)
    contratada = conteudo.get("contratada") or {}
    representante = contratada.get("representante_nome") or ""
    empresa = contratada.get("nome_fantasia") or contratada.get("razao_social") or ""
    if imagem and not representante:
        dados = DadosContrato.atual()
        representante = dados.representante_nome
        empresa = empresa or dados.nome_fantasia or dados.razao_social
    if not painel and doc_cliente:
        # na página do link o número inteiro não aparece (nem no preâmbulo):
        # é o que o cliente digita para assinar. Só a exibição muda; o retrato
        # gravado (e o hash) continuam os mesmos.
        conteudo = dict(conteudo)
        conteudo["preambulo"] = (conteudo.get("preambulo") or "").replace(doc_cliente, mascarar_documento(doc_cliente))
    return {
        "documento": documento,
        "doc": conteudo,
        "resumo_fotos": any(i.get("foto") for i in conteudo.get("itens") or []),
        "painel": painel,
        "cliente_documento": doc_cliente if painel or not doc_cliente else mascarar_documento(doc_cliente),
        "assinatura_img": svc.assinatura_data_url(documento),
        "assinante_documento": (formatar_documento(documento.assinante_documento) if painel
                                else mascarar_documento(documento.assinante_documento)) if documento.assinante_documento else "",
        "representante_img": imagem,
        "representante_nome": representante,
        "representante_empresa": empresa,
        "representante_nota": assinatura_representante.NOTA if imagem else "",
        "codigo_contrato": svc.codigo_do_documento(documento),
        "prazo_do_link": svc.prazo_do_link(),
        "whatsapp_empresa": WHATSAPP_EMPRESA,
        "testemunhas": _testemunhas_da_folha(documento, painel),
        **_verificacao(documento, request),
    }


def _testemunhas_da_folha(documento, painel):
    from .testemunhas import para_a_folha
    from .validacoes import mascarar_documento as mascarar
    bloco = para_a_folha(documento)
    if not painel:
        for item in bloco["lista"]:
            if item["t"]:
                item["cpf"] = mascarar(item["t"].cpf)
    return bloco


STATUS = {"expirado": 410, "substituido": 410, "suspenso": 410, "invalido": 404}
MENSAGENS = {
    "expirado": "O tempo do link acabou antes do envio. Nada foi salvo: peça um link novo à ArtSkala.",
    "substituido": "Este link é de uma versão anterior do contrato. Nada foi salvo: peça o link novo.",
    "suspenso": "Este contrato está suspenso: a proposta mudou depois que ele saiu. Nada foi salvo.",
    "invalido": "Link inválido. Nada foi salvo.",
}


def _aviso(request, situacao, *, status):
    ctx = {"estado": situacao, "prazo_do_link": svc.prazo_do_link(), "whatsapp_empresa": WHATSAPP_EMPRESA}
    return cabecalhos_privados(render(request, "publico/assinatura.html", ctx, status=status))


def _liberado(request, leitura) -> int:
    """Até quando (s) este aparelho assina: o link válido, ou o aparelho que já abriu."""
    if leitura.valido:
        return leitura.expira_em
    if leitura.situacao == "expirado" and leitura.documento is not None:
        return svc.aparelho_liberado(request.session, leitura.documento)
    return 0


def _contexto_de_assinar(request, documento, token, ate, **extra):
    ctx = contexto_da_folha(documento)
    ctx.update({
        "estado": "assinar", "token": token, "segundos_restantes": max(0, ate - int(time.time())),
        "assinar_ate": timezone.localtime(datetime.fromtimestamp(ate, tz=dt_timezone.utc)),
    })
    ctx.update(extra)
    return ctx


def _json(request):
    return request.headers.get("Accept", "").startswith("application/json")


@require_http_methods(["GET", "POST"])
def assinar_contrato(request, token):
    if request.method == "POST":
        return _enviar(request, token)
    leitura = svc.ler_link(token)
    if leitura.situacao == "assinado":
        return redirect("contrato_assinado", codigo=leitura.documento.codigo_publico)
    ate = _liberado(request, leitura)
    if not ate:
        return _aviso(request, leitura.situacao, status=STATUS[leitura.situacao])
    if leitura.valido:
        ate = max(ate, svc.liberar_aparelho(request.session, leitura.documento))
        svc.registrar_abertura(leitura.documento, request.META.get("HTTP_USER_AGENT", ""))
    return cabecalhos_privados(render(request, "publico/assinatura.html",
                                      _contexto_de_assinar(request, leitura.documento, token, ate)))


def _enviar(request, token):
    ip = ip_da_requisicao(request)
    if tentativas_estouradas(ip, "contrato"):
        msg = "Muitas tentativas seguidas. Espere alguns minutos e tente de novo."
        if _json(request):
            return cabecalhos_privados(JsonResponse({"ok": False, "situacao": "limite", "msg": msg}, status=429))
        return _aviso(request, "limite", status=429)
    with transaction.atomic():
        leitura = svc.ler_link(token, bloquear=True)
        documento = leitura.documento
        if leitura.situacao == "assinado":
            destino = reverse("contrato_assinado", args=[documento.codigo_publico])
            if _json(request):
                return cabecalhos_privados(JsonResponse({"ok": False, "situacao": "assinado", "destino": destino,
                                                         "msg": "Este contrato já foi assinado."}, status=409))
            return redirect(destino)
        ate = _liberado(request, leitura)
        if not ate:
            if _json(request):
                return cabecalhos_privados(JsonResponse({"ok": False, "situacao": leitura.situacao,
                                                         "msg": MENSAGENS[leitura.situacao]},
                                                        status=STATUS[leitura.situacao]))
            return _aviso(request, leitura.situacao, status=STATUS[leitura.situacao])
        try:
            nome, doc = svc.conferir_campos(documento, nome=request.POST.get("nome"),
                                            cpf_cnpj=request.POST.get("documento"),
                                            concordo=request.POST.get("concordo") in ("1", "on", "true"))
            png = svc.png_da_assinatura(request.POST.get("assinatura"))
        except svc.AssinaturaRecusada as recusa:
            svc.anotar(documento, "recusa", campo=recusa.campo, motivo=str(recusa)[:120])
            if _json(request):
                return cabecalhos_privados(JsonResponse({"ok": False, "situacao": "campo", "campo": recusa.campo,
                                                         "msg": str(recusa)}, status=400))
            ctx = _contexto_de_assinar(request, documento, token, ate, erro=str(recusa), erro_campo=recusa.campo,
                                       nome_tentado=request.POST.get("nome", "")[:160],
                                       documento_tentado=request.POST.get("documento", "")[:20])
            return cabecalhos_privados(render(request, "publico/assinatura.html", ctx, status=400))
        svc.assinar(documento, nome=nome, cpf_cnpj=doc, png=png, ip=ip,
                    navegador=request.META.get("HTTP_USER_AGENT", ""))
    destino = reverse("contrato_assinado", args=[documento.codigo_publico]) + "?pronto=1"
    if _json(request):
        return cabecalhos_privados(JsonResponse({"ok": True, "destino": destino}))
    return redirect(destino)


@require_http_methods(["GET"])
def contrato_assinado(request, codigo):
    documento = get_object_or_404(DocumentoAssinatura.objects.select_related("orcamento"), codigo_publico=codigo)
    if not documento.assinado:
        raise Http404("Contrato ainda não assinado.")
    ctx = contexto_da_folha(documento, request=request)
    ctx.update({"estado": "assinado", "acabou_de_assinar": request.GET.get("pronto") == "1"})
    return cabecalhos_privados(render(request, "publico/assinatura.html", ctx))


# ======================================================================
# A TESTEMUNHA ASSINA (link próprio de 24 h; core/testemunhas.py)
# ======================================================================
@require_http_methods(["GET", "POST"])
def assinar_como_testemunha(request, token):
    from . import testemunhas as tsv
    if request.method == "POST":
        ip = ip_da_requisicao(request)
        if tentativas_estouradas(ip, "testemunha"):
            return cabecalhos_privados(JsonResponse({"ok": False, "situacao": "limite",
                                                     "msg": "Muitas tentativas seguidas. Espere alguns minutos."}, status=429))
        with transaction.atomic():
            situacao, t = tsv.ler_link(token, bloquear=True)
            if situacao == "assinado":
                return cabecalhos_privados(JsonResponse({"ok": False, "situacao": "assinado",
                                                         "destino": reverse("contrato_testemunha", args=[token]),
                                                         "msg": "Esta testemunha já assinou."}, status=409))
            if situacao != "valido":
                return cabecalhos_privados(JsonResponse({"ok": False, "situacao": situacao,
                                                         "msg": "Este link não vale mais. Peça um novo à ArtSkala."},
                                                        status=410 if situacao != "invalido" else 404))
            try:
                nome = tsv.conferir(t, nome=request.POST.get("nome"), cpf=request.POST.get("documento"),
                                    concordo=request.POST.get("concordo") in ("1", "on", "true"))
                png = svc.png_da_assinatura(request.POST.get("assinatura"))
            except (tsv.TestemunhaRecusada, svc.AssinaturaRecusada) as recusa:
                svc.anotar(t.documento, "recusa", campo=getattr(recusa, "campo", ""), motivo=f"testemunha {t.ordem}: {recusa}"[:120])
                return cabecalhos_privados(JsonResponse({"ok": False, "situacao": "campo", "campo": recusa.campo,
                                                         "msg": str(recusa)}, status=400))
            tsv.assinar(t, nome=nome, png=png, ip=ip, navegador=request.META.get("HTTP_USER_AGENT", ""))
        return cabecalhos_privados(JsonResponse({"ok": True, "destino": reverse("contrato_testemunha", args=[token]) + "?pronto=1"}))

    situacao, t = tsv.ler_link(token)
    if situacao in ("invalido", "substituido", "falta_cliente", "expirado"):
        estado = {"falta_cliente": "falta_cliente"}.get(situacao, situacao)
        ctx = {"estado": estado, "prazo_do_link": svc.prazo_do_link(), "whatsapp_empresa": WHATSAPP_EMPRESA,
               "papel": "testemunha"}
        return cabecalhos_privados(render(request, "publico/assinatura.html", ctx,
                                          status=404 if situacao == "invalido" else 410))
    documento = t.documento
    ctx = contexto_da_folha(documento, request=request)
    if situacao == "assinado":
        ctx.update({"estado": "testemunha_assinou", "testemunha": t, "acabou_de_assinar": request.GET.get("pronto") == "1"})
        return cabecalhos_privados(render(request, "publico/assinatura.html", ctx))
    tsv.registrar_abertura(t, request.META.get("HTTP_USER_AGENT", ""))
    ate = tsv.expira_em(token)
    ctx.update({
        "estado": "assinar", "papel": "testemunha", "testemunha": t, "token": token,
        "segundos_restantes": max(0, ate - int(time.time())),
        "assinar_ate": timezone.localtime(datetime.fromtimestamp(ate, tz=dt_timezone.utc)),
        "texto_concordo": (f"Declaro, como testemunha {t.ordem}, que tomei conhecimento deste contrato e de que ele foi "
                           f"assinado pelas partes."),
        "texto_botao": "Assinar como testemunha", "rotulo_documento": "Seu CPF",
        "documento_esperado": "o CPF que a ArtSkala indicou: " + mascarar_documento(t.cpf),
    })
    return cabecalhos_privados(render(request, "publico/assinatura.html", ctx))


# ======================================================================
# VERIFICAR DOCUMENTO (página pública: código ou QR da folha impressa)
# ======================================================================
@require_http_methods(["GET"])
def verificar_documento(request, codigo=""):
    from .models import AssinaturaTestemunha
    from . import testemunhas as tsv
    codigo = tsv.normalizar_codigo(codigo or request.GET.get("codigo", ""))
    ctx = {"estado": "verificar", "codigo_digitado": tsv.codigo_legivel(codigo) if codigo else ""}
    if codigo:
        if tentativas_estouradas(ip_da_requisicao(request), "verificar"):
            ctx["erro"] = "Muitas consultas seguidas. Espere alguns minutos."
            return cabecalhos_privados(render(request, "publico/verificar.html", ctx, status=429))
        documento = DocumentoAssinatura.objects.filter(codigo_verificacao=codigo).first()
        if documento is None:
            t = AssinaturaTestemunha.objects.select_related("documento").filter(codigo_verificacao=codigo).first()
            documento = t.documento if t else None
        substituido = bool(documento and documento.assinado_em
                           and documento.situacao == DocumentoAssinatura.Situacao.SUBSTITUIDO)
        if documento is None or not (documento.assinado or substituido):
            ctx["nao_achou"] = True
        else:
            conteudo = documento.conteudo or {}
            testemunhas = list(documento.testemunhas.all())
            assinaturas = [{"papel": "Contratante", "nome": tsv.nome_abreviado(documento.assinante_nome),
                            "quando": documento.assinado_em}]
            for t in testemunhas:
                if t.assinado:
                    assinaturas.append({"papel": t.get_ordem_display(), "nome": tsv.nome_abreviado(t.nome), "quando": t.assinado_em})
            ctx.update({
                "documento": documento, "titulo": conteudo.get("titulo_curto", "Contrato"),
                "proposta": (conteudo.get("proposta") or {}).get("codigo", ""),
                "emitido": conteudo.get("emitido_em_texto", ""), "assinaturas": assinaturas,
                "situacao": ("Substituído: reaberto para correção depois desta assinatura; vale o contrato novo"
                             if substituido else tsv.ROTULOS[tsv.situacao(documento, testemunhas)]),
                "integro": svc.hash_do_retrato(conteudo) == documento.hash_conteudo,
            })
    return cabecalhos_privados(render(request, "publico/verificar.html", ctx))

"""Proposta pelo link: a página pública do cliente e o registro do envio no interno."""
from django.db import transaction
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views import View

from . import documento_assinatura as contratos
from . import proposta as svc
from .models import Orcamento
from .validacoes import mascarar_documento
from .views import SuperuserGestaoRequiredMixin


def _contexto(orcamento, **extra):
    itens = list(orcamento.itens.all())
    situacao = svc.situacao_publica(orcamento)
    documento = contratos.documento_atual(orcamento) if situacao == "aprovada" else None
    ctx = {
        "o": orcamento,
        "itens": itens,
        "com_fotos": any(i.foto for i in itens),
        "situacao": situacao,
        "contrato": documento,
        "documento_mascarado": mascarar_documento(orcamento.cliente_documento),
        "whatsapp_empresa": svc.WHATSAPP_EMPRESA,
    }
    ctx.update(extra)
    return ctx


class PropostaPublicaView(View):
    template_name = "publico/proposta.html"

    def get(self, request, token):
        orcamento = svc.achar_pelo_token(token)
        if orcamento is None:
            raise Http404("Proposta não encontrada.")
        resposta = render(request, self.template_name, _contexto(
            orcamento, respondido=request.GET.get("ok") == "1", aviso_contrato=request.GET.get("contrato", "")))
        if not request.user.is_staff and svc.situacao_publica(orcamento) in ("decidir", "vencida"):
            from .diario import da_abertura_da_proposta
            da_abertura_da_proposta(orcamento)
        return svc.cabecalhos_privados(resposta)

    def post(self, request, token):
        ip = svc.ip_da_requisicao(request)
        if svc.tentativas_estouradas(ip):
            orcamento = svc.achar_pelo_token(token)
            if orcamento is None:
                raise Http404
            return svc.cabecalhos_privados(render(request, self.template_name, _contexto(
                orcamento, erro="Muitas tentativas seguidas. Espere alguns minutos e tente de novo."), status=429))
        with transaction.atomic():
            orcamento = svc.achar_pelo_token(token, bloquear=True)
            if orcamento is None:
                raise Http404
            if svc.situacao_publica(orcamento) != "decidir":
                return redirect("proposta_publica", token=token)
            try:
                svc.registrar_resposta(
                    orcamento,
                    decisao=request.POST.get("decisao", ""),
                    nome=request.POST.get("nome", ""),
                    documento=request.POST.get("documento", ""),
                    concordo=request.POST.get("concordo") in ("1", "on"),
                    mensagem=request.POST.get("mensagem", ""),
                    ip=ip,
                    navegador=request.META.get("HTTP_USER_AGENT", ""),
                )
            except svc.RespostaRecusada as recusa:
                ctx = _contexto(orcamento, erro=str(recusa), erro_campo=recusa.campo,
                                decisao_tentada=request.POST.get("decisao", ""),
                                nome_tentado=request.POST.get("nome", "")[:160],
                                documento_tentado=request.POST.get("documento", "")[:20],
                                mensagem_tentada=request.POST.get("mensagem", "")[:2000])
                return svc.cabecalhos_privados(render(request, self.template_name, ctx, status=400))
        if orcamento.status == "APROVADO":
            # Como na Lazer & Sport: aprovou, o contrato sai na hora e o cliente
            # já cai na assinatura (link de 24 h). Se algo falhar, a aprovação
            # está gravada e a página mostra o botão "Assinar o contrato".
            destino = _ir_para_assinatura(orcamento)
            if destino:
                return redirect(destino)
        return redirect(request.path + "?ok=1")


def _ir_para_assinatura(orcamento) -> str:
    """O endereço para o cliente assinar agora: a via (se já assinou) ou um link novo de 24 h."""
    documento, _ = contratos.preparar(orcamento, None, por="o cliente, ao aprovar a proposta")
    if documento is None or documento.situacao == "substituido":
        return ""
    if documento.assinado:
        return reverse("contrato_assinado", args=[documento.codigo_publico])
    token, _ate = contratos.emitir_link(documento, canal="proposta")
    return reverse("assinar_contrato", args=[token])


class AssinarPelaPropostaView(View):
    """POST /proposta/<token>/assinar/: o botão "Assinar o contrato" da proposta aprovada.

    O link da proposta não vence depois de aprovada; o de assinatura vence em
    24 h. Este botão emite um link novo sempre que o cliente volta.
    """

    def post(self, request, token):
        if svc.tentativas_estouradas(svc.ip_da_requisicao(request), prefixo="proposta-assinar"):
            return redirect(reverse("proposta_publica", args=[token]) + "?contrato=espera")
        orcamento = svc.achar_pelo_token(token)
        if orcamento is None:
            raise Http404
        if orcamento.status != "APROVADO":
            return redirect("proposta_publica", token=token)
        destino = _ir_para_assinatura(orcamento)
        return redirect(destino or reverse("proposta_publica", args=[token]) + "?contrato=erro")


class RegistrarEnvioView(SuperuserGestaoRequiredMixin, View):
    """POST do quadro "Enviar proposta": marca como enviada (rascunho -> enviado)."""
    secao_gestao = "propostas"

    def post(self, request, pk):
        orcamento = get_object_or_404(Orcamento, pk=pk, ativo=True)
        dados = svc.links_de_envio(request, orcamento)
        if dados["modo"] == "bloqueado":
            return JsonResponse({"ok": False, "erro": dados["motivo"]}, status=409)
        mudou = svc.registrar_envio(orcamento)
        if dados["modo"] == "envio":
            from .diario import avisar
            avisar("proposta_enviada", f"Proposta enviada · {orcamento.referencia}",
                   texto=f"{orcamento.titulo} · {orcamento.cliente_nome or 'sem cliente'}", orcamento=orcamento,
                   secao="propostas")
        return JsonResponse({
            "ok": True, "modo": dados["modo"], "link": dados["link"], "mudou": mudou,
            "status": orcamento.status, "status_display": orcamento.get_status_display(),
        })

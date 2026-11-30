"""Proposta pelo link: a página pública do cliente e o registro do envio no interno."""
from django.db import transaction
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View

from . import proposta as svc
from .models import Orcamento
from .validacoes import mascarar_documento
from .views import SuperuserGestaoRequiredMixin


def _contexto(orcamento, **extra):
    itens = list(orcamento.itens.all())
    ctx = {
        "o": orcamento,
        "itens": itens,
        "situacao": svc.situacao_publica(orcamento),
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
        resposta = render(request, self.template_name, _contexto(orcamento, respondido=request.GET.get("ok") == "1"))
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
        return redirect(request.path + "?ok=1")


class RegistrarEnvioView(SuperuserGestaoRequiredMixin, View):
    """POST do quadro "Enviar proposta": marca como enviada (rascunho -> enviado)."""
    secao_gestao = "propostas"

    def post(self, request, pk):
        orcamento = get_object_or_404(Orcamento, pk=pk, ativo=True)
        dados = svc.links_de_envio(request, orcamento)
        if dados["modo"] == "bloqueado":
            return JsonResponse({"ok": False, "erro": dados["motivo"]}, status=409)
        mudou = svc.registrar_envio(orcamento)
        return JsonResponse({
            "ok": True, "modo": dados["modo"], "link": dados["link"], "mudou": mudou,
            "status": orcamento.status, "status_display": orcamento.get_status_display(),
        })

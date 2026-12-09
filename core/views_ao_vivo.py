"""As batidas da página do cliente e o cartão "Acompanhamento do cliente".

Públicas (o token do link é a credencial; sem CSRF porque o navegador manda
a última batida com sendBeacon, ao fechar a página):
  POST /proposta/<token>/lendo/
  POST /contrato/assinar/<token>/lendo/
  POST /contrato/testemunha/<token>/lendo/
Respondem sempre 204, sem dizer se o token vale (nada para adivinhar).

Da equipe:
  GET /interno/orcamentos/<pk>/acompanhamento/   o cartão (a tela do
      orçamento pede de novo a cada 5 s enquanto o cliente está lendo)
"""
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.views import View
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from . import ao_vivo
from .models import Orcamento
from .views import SuperuserGestaoRequiredMixin


def _vazio():
    resposta = HttpResponse(status=204)
    resposta["Cache-Control"] = "no-store, private"
    resposta["X-Robots-Tag"] = "noindex, nofollow"
    return resposta


def _da_equipe(request):
    """A equipe abrindo o link do cliente para conferir não conta como leitura."""
    user = getattr(request, "user", None)
    if not getattr(user, "is_authenticated", False):
        return False
    from .equipe import eh_equipe
    return bool(user.is_staff or eh_equipe(user))


def _ua(request):
    return request.META.get("HTTP_USER_AGENT", "")


@csrf_exempt
@require_POST
def batida_da_proposta(request, token):
    from .proposta import FORMATO_DO_TOKEN
    if _da_equipe(request) or not FORMATO_DO_TOKEN.match(token or ""):
        return _vazio()
    orcamento = Orcamento.objects.filter(token_publico=token, ativo=True).exclude(status="RASCUNHO").first()
    if orcamento is not None:
        ao_vivo.bater(tipo="proposta", orcamento=orcamento, dados=request.POST, navegador=_ua(request))
    return _vazio()


@csrf_exempt
@require_POST
def batida_do_contrato(request, token):
    from . import documento_assinatura as svc
    if _da_equipe(request):
        return _vazio()
    leitura = svc.ler_link(token)
    documento = leitura.documento
    if documento is not None and leitura.situacao in ("valido", "expirado", "assinado"):
        ao_vivo.bater(tipo="contrato", orcamento=documento.orcamento, documento=documento, dados=request.POST,
                      navegador=_ua(request))
    return _vazio()


@csrf_exempt
@require_POST
def batida_da_testemunha(request, token):
    from . import testemunhas as tsv
    if _da_equipe(request):
        return _vazio()
    situacao, t = tsv.ler_link(token)
    if t is not None and situacao in ("valido", "expirado", "assinado"):
        ao_vivo.bater(tipo="testemunha", orcamento=t.documento.orcamento, documento=t.documento, testemunha=t,
                      dados=request.POST, navegador=_ua(request))
    return _vazio()


class AcompanhamentoView(SuperuserGestaoRequiredMixin, View):
    secao_gestao = "orcamentos"

    def get(self, request, pk):
        orcamento = get_object_or_404(Orcamento, pk=pk)
        resposta = render(request, "gestao/partes/acompanhamento.html",
                          {"orcamento": orcamento, "acomp": ao_vivo.acompanhamento(orcamento)})
        resposta["Cache-Control"] = "no-store, private"
        return resposta

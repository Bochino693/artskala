"""Diário de bordo: o sino do topo, a página /interno/diario/ e o pulso.

- GET  diario/         a página inteira (O que falta + Movimentações). Com
                       X-Janela: 1, o painel do sino (abre por cima da tela).
- GET  diario/pulso/   JSON pequeno que o navegador pede a cada poucos
                       segundos: o último aviso, quantos não lidos, os novos
                       desde `?desde=` (para o som e os cartões) e quantas
                       pendências.
- POST diario/lido/    "li até aqui" (o número do sino zera).
"""
from django.http import JsonResponse
from django.shortcuts import render
from django.views import View

from . import diario
from .views import SuperuserGestaoRequiredMixin

ORIGENS = [("", "Tudo"), ("cliente", "Do cliente"), ("sistema", "Prazos"), ("equipe", "Da equipe")]


def _sem_cache(resposta):
    resposta["Cache-Control"] = "no-store, private"
    return resposta


def _inteiro(texto):
    try:
        return int(texto)
    except (TypeError, ValueError):
        return None


class DiarioView(SuperuserGestaoRequiredMixin, View):
    secao_gestao = "diario"

    def get(self, request):
        user = request.user
        secoes = diario.secoes_do(user)
        visto = diario.visto_ate(user)
        origem = request.GET.get("origem", "")
        antes = _inteiro(request.GET.get("antes"))
        janela = request.headers.get("X-Janela") == "1"
        # o último ANTES de montar a lista: o que chegar no meio continua "não lido"
        ultimo = diario.visiveis(user, secoes).order_by("-id").values_list("id", flat=True).first() or 0
        movimentos = diario.movimentacoes(user, limite=15 if janela else 40, antes=antes, origem=origem,
                                          secoes=secoes, visto=visto)
        falta = diario.pendencias(user, secoes=secoes)
        ctx = {
            "falta": falta, "resumo": diario.resumo(falta), "movimentos": movimentos, "janela": janela,
            "falta_visivel": falta[:10] if janela else falta, "falta_resto": max(len(falta) - 10, 0) if janela else 0,
            "novos": sum(1 for m in movimentos if m["novo"]),
            "ultimo": ultimo,
            "origem": origem, "origens": ORIGENS,
            "mais": movimentos[-1]["id"] if len(movimentos) >= (15 if janela else 40) else None,
            "secao_ativa": "diario",
        }
        if antes and request.headers.get("X-Mais") == "1":
            return _sem_cache(render(request, "gestao/partes/diario_movimentos.html", ctx))
        resposta = render(request, "gestao/partes/diario_janela.html" if janela else "gestao/diario.html", ctx)
        if not antes:
            diario.marcar_lidos(user, ultimo)         # abriu o sino ou a página: está lido
        return _sem_cache(resposta)


class DiarioPulsoView(SuperuserGestaoRequiredMixin, View):
    secao_gestao = "diario"

    def handle_no_permission(self):
        # a sessão acabou: o navegador para de perguntar (sem redirecionar para o login)
        return _sem_cache(JsonResponse({"ok": False, "sair": True}, status=401))

    def get(self, request):
        dados = diario.pulso(request.user, _inteiro(request.GET.get("desde")))
        return _sem_cache(JsonResponse({"ok": True, **dados}))


class DiarioLidoView(SuperuserGestaoRequiredMixin, View):
    secao_gestao = "diario"

    def post(self, request):
        diario.marcar_lidos(request.user, request.POST.get("ate"))
        return _sem_cache(JsonResponse({"ok": True, "nao_lidos": diario.nao_lidos(request.user)}))

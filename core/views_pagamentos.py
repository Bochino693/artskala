"""Pagamentos no interno: parcelas, registrar, excluir (com motivo) e o comprovante.
Gestão e Vendas registram (seção "pagamentos"); excluir pagamento é só da Gestão."""
from django.contrib import messages
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views import View

from . import pagamentos as svc
from .dinheiro import para_decimal
from .equipe import pode
from .models import Orcamento, Pagamento, Parcela
from .views import SuperuserGestaoRequiredMixin, _to_date

ATUALIZAR = "#pagamentos, .conteudo > .cabecalho-pagina"


def _janela(request):
    return request.headers.get("X-Janela") == "1"


def _ok(request, orcamento, msg):
    if _janela(request):
        return JsonResponse({"ok": True, "msg": msg, "atualizar": ATUALIZAR,
                             "ir": reverse("orcamento_detalhe", args=[orcamento.pk]) + "#pagamentos"})
    messages.success(request, msg)
    return redirect(reverse("orcamento_detalhe", args=[orcamento.pk]) + "#pagamentos")


def _orcamento(pk):
    return get_object_or_404(Orcamento.objects.prefetch_related("parcelas", "pagamentos", "itens"), pk=pk, ativo=True)


class ParcelasView(SuperuserGestaoRequiredMixin, View):
    """Gerar (ou refazer) as parcelas e editar cada uma, na janela."""
    secao_gestao = "pagamentos"

    def _render(self, request, o, erro="", status=200):
        return render(request, "gestao/partes/janela_parcelas.html", {
            "o": o, "resumo": svc.resumo(o), "sugestao": svc.sugestao(o), "erro": erro,
            "formas": Orcamento.FORMAS_PAGAMENTO, "tem_pagamento": o.pagamentos.filter(excluido_em__isnull=True).exists(),
        }, status=status)

    def get(self, request, pk):
        o = _orcamento(pk)
        if not _janela(request):
            return redirect(reverse("orcamento_detalhe", args=[pk]) + "#pagamentos")
        return self._render(request, o)

    def post(self, request, pk):
        o = _orcamento(pk)
        try:
            if request.POST.get("acao") == "gerar":
                svc.gerar_parcelas(
                    o, quantidade=int(request.POST.get("quantidade") or 0),
                    entrada=para_decimal(request.POST.get("entrada") or "0"),
                    primeiro=_to_date(request.POST.get("primeiro")) or svc.hoje(),
                    intervalo=int(request.POST.get("intervalo") or 30),
                    forma=request.POST.get("forma") if request.POST.get("forma") in dict(Orcamento.FORMAS_PAGAMENTO) else "PIX")
                msg = "Parcelas geradas."
            else:
                for parcela in o.parcelas.all():
                    valor = para_decimal(request.POST.get(f"valor_{parcela.pk}") or "0")
                    vencimento = _to_date(request.POST.get(f"vencimento_{parcela.pk}"))
                    forma = request.POST.get(f"forma_{parcela.pk}")
                    if valor <= 0 or vencimento is None:
                        raise svc.PagamentoRecusado(f"Parcela {parcela.numero}: informe valor e vencimento.")
                    parcela.valor, parcela.vencimento = valor, vencimento
                    if forma in dict(Orcamento.FORMAS_PAGAMENTO):
                        parcela.forma = forma
                    parcela.save()
                msg = "Parcelas salvas."
        except (svc.PagamentoRecusado, ValueError) as erro:
            texto = str(erro) if isinstance(erro, svc.PagamentoRecusado) else "Confira os números."
            if _janela(request):
                return self._render(request, _orcamento(pk), erro=texto, status=400)
            messages.error(request, texto)
            return redirect(reverse("orcamento_detalhe", args=[pk]) + "#pagamentos")
        return _ok(request, o, msg)


class RegistrarPagamentoView(SuperuserGestaoRequiredMixin, View):
    secao_gestao = "pagamentos"

    def _render(self, request, o, erro="", dados=None, status=200):
        r = svc.resumo(o)
        proxima = r.proxima
        return render(request, "gestao/partes/janela_pagamento.html", {
            "o": o, "resumo": r, "erro": erro, "dados": dados or {}, "hoje": svc.hoje(),
            "valor_sugerido": proxima.saldo if proxima else r.aberto, "proxima": proxima,
            "formas": Orcamento.FORMAS_PAGAMENTO,
        }, status=status)

    def get(self, request, pk):
        o = _orcamento(pk)
        if not _janela(request):
            return redirect(reverse("orcamento_detalhe", args=[pk]) + "#pagamentos")
        return self._render(request, o)

    def post(self, request, pk):
        o = _orcamento(pk)
        parcela = None
        if (request.POST.get("parcela") or "").isdigit():
            parcela = Parcela.objects.filter(pk=int(request.POST["parcela"]), orcamento=o).first()
        try:
            p = svc.registrar(o, data=_to_date(request.POST.get("data")), valor=para_decimal(request.POST.get("valor") or "0"),
                              forma=request.POST.get("forma") if request.POST.get("forma") in dict(Orcamento.FORMAS_PAGAMENTO) else "PIX",
                              parcela=parcela, observacao=request.POST.get("observacao", ""),
                              arquivo=request.FILES.get("comprovante"), usuario=request.user)
        except svc.PagamentoRecusado as erro:
            if _janela(request):
                return self._render(request, o, erro=str(erro), dados=request.POST, status=400)
            messages.error(request, str(erro))
            return redirect(reverse("orcamento_detalhe", args=[pk]) + "#pagamentos")
        from .dinheiro import formatar_brl
        return _ok(request, o, f"Pagamento de {formatar_brl(p.valor)} registrado.")


class ExcluirPagamentoView(SuperuserGestaoRequiredMixin, View):
    """Só a Gestão. Não apaga: marca com motivo, quem e quando."""
    secao_gestao = "excluir"

    def get(self, request, pk):
        p = get_object_or_404(Pagamento.objects.select_related("orcamento"), pk=pk)
        if not _janela(request):
            return redirect(reverse("orcamento_detalhe", args=[p.orcamento_id]) + "#pagamentos")
        return render(request, "gestao/partes/janela_excluir_pagamento.html", {"p": p})

    def post(self, request, pk):
        p = get_object_or_404(Pagamento.objects.select_related("orcamento"), pk=pk)
        try:
            svc.excluir(p, motivo=request.POST.get("motivo", ""), usuario=request.user)
        except svc.PagamentoRecusado as erro:
            if _janela(request):
                return render(request, "gestao/partes/janela_excluir_pagamento.html", {"p": p, "erro": str(erro)}, status=400)
            messages.error(request, str(erro))
            return redirect(reverse("orcamento_detalhe", args=[p.orcamento_id]) + "#pagamentos")
        return _ok(request, p.orcamento, "Pagamento excluído (fica no registro, com o motivo).")


class ComprovanteView(SuperuserGestaoRequiredMixin, View):
    secao_gestao = "pagamentos"

    def get(self, request, pk):
        p = get_object_or_404(Pagamento, pk=pk)
        if not p.comprovante or p.comprovante_tipo not in ("image/jpeg", "application/pdf"):
            raise Http404
        r = HttpResponse(bytes(p.comprovante), content_type=p.comprovante_tipo)
        r["Content-Disposition"] = f'inline; filename="comprovante-{p.pk}.{"pdf" if p.comprovante_tipo == "application/pdf" else "jpg"}"'
        r["X-Content-Type-Options"] = "nosniff"
        r["Content-Security-Policy"] = "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; sandbox"
        r["Cache-Control"] = "private, no-store"
        return r


def contexto_pagamentos(request, orcamento):
    """O bloco "Pagamentos" da tela do orçamento (aprovado ou já com parcelas)."""
    if not pode(request.user, "pagamentos"):
        return None
    if orcamento.status != "APROVADO" and not orcamento.parcelas.exists():
        return None
    r = svc.resumo(orcamento)
    for item in r.parcelas:
        item.lembrete = svc.lembrete_whatsapp(item) if item.situacao != "paga" else ""
    return {"resumo": r, "pode_excluir": pode(request.user, "excluir")}

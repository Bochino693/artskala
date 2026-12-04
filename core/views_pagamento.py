"""Situação e pagamento do orçamento, em janela (como na Lazer & Sport).

- GET  orcamentos/<pk>/situacao/   a janela com as situações (um toque muda).
- GET  orcamentos/<pk>/pagamento/  a janela "Registrar pagamento": quanto
                                    falta, o que já entrou e o formulário.
- POST orcamentos/<pk>/pagamento/  grava um recebimento.
- POST pagamentos/<pk>/estornar/   tira um recebimento lançado errado.

As respostas de gravação são JSON {ok, msg, atualizar}: a janela fecha e a
tela (lista ou orçamento) se refaz sozinha.
"""
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views import View

from .diario import avisar
from .dinheiro import formatar_brl, para_decimal
from .models import Orcamento, PagamentoOrcamento
from .orcamentos import data_certa
from .views import SuperuserGestaoRequiredMixin

# O que se refaz depois de mudar: serve na lista e na tela do orçamento.
ATUALIZAR = "#lista-orcamentos, .ak-pipeline, .conteudo > .cabecalho-pagina, .fases-orcamento, .acoes-orcamento"

DESCRICAO_DA_SITUACAO = {
    "RASCUNHO": "Ainda montando a proposta.",
    "ENVIADO": "A proposta foi para o cliente.",
    "APROVADO": "O cliente fechou: o contrato sai na hora.",
    "RECUSADO": "O cliente não quis seguir.",
    "EXPIRADO": "Passou da validade sem resposta.",
}


def _so_na_janela(request, orcamento):
    return request.headers.get("X-Janela") != "1" and redirect("orcamento_detalhe", pk=orcamento.pk)


class SituacaoView(SuperuserGestaoRequiredMixin, View):
    secao_gestao = "orcamentos"

    def get(self, request, pk):
        orcamento = get_object_or_404(Orcamento, pk=pk, ativo=True)
        fora = _so_na_janela(request, orcamento)
        if fora:
            return fora
        from .views import trava_do_orcamento
        opcoes = [{"chave": chave, "rotulo": rotulo, "texto": DESCRICAO_DA_SITUACAO.get(chave, ""),
                   "atual": chave == orcamento.status} for chave, rotulo in Orcamento.STATUS]
        return render(request, "gestao/partes/situacao_janela.html", {
            "o": orcamento, "opcoes": opcoes, "travado": trava_do_orcamento(orcamento),
            "tem_pagamento": orcamento.pagamentos.exists()})


class PagamentoView(SuperuserGestaoRequiredMixin, View):
    secao_gestao = "pagamentos"

    def _contexto(self, orcamento):
        from . import documento_assinatura as contratos
        documento = contratos.documento_atual(orcamento)
        saldo = orcamento.saldo()
        forma = orcamento.forma_pagamento if orcamento.forma_pagamento in dict(PagamentoOrcamento.FORMAS) else "PIX"
        return {
            "o": orcamento, "pago": orcamento.valor_pago(), "saldo": saldo, "pct": orcamento.percentual_pago(),
            "metade": (saldo / 2).quantize(Decimal("0.01")),
            "lancamentos": list(orcamento.pagamentos.all()),
            "formas": PagamentoOrcamento.FORMAS, "forma_sugerida": forma,
            "assinado": bool(documento and documento.assinado), "hoje": timezone.localdate(),
        }

    def get(self, request, pk):
        orcamento = get_object_or_404(Orcamento.objects.prefetch_related("itens", "pagamentos"), pk=pk, ativo=True)
        fora = _so_na_janela(request, orcamento)
        if fora:
            return fora
        return render(request, "gestao/partes/pagamento_janela.html", self._contexto(orcamento))

    def post(self, request, pk):
        with transaction.atomic():
            orcamento = get_object_or_404(Orcamento.objects.select_for_update(), pk=pk, ativo=True)
            if orcamento.status != "APROVADO":
                return _erro("Pagamento é de proposta aprovada: marque como aprovado antes.", 409)
            try:
                valor = para_decimal(request.POST.get("valor", "")).quantize(Decimal("0.01"))
            except (InvalidOperation, ValueError, TypeError):
                valor = Decimal("0.00")
            saldo = orcamento.saldo()
            if valor <= 0:
                return _erro("Escreva o valor recebido.")
            if valor > saldo:
                return _erro(f"O valor passa do que falta receber ({formatar_brl(saldo)}).")
            forma = request.POST.get("forma", "")
            if forma not in dict(PagamentoOrcamento.FORMAS):
                return _erro("Escolha a forma do pagamento.")
            quando = timezone.localdate()
            if request.POST.get("recebido_em"):
                from datetime import date
                try:
                    quando = data_certa(date.fromisoformat(request.POST["recebido_em"]))
                except ValidationError as erro:
                    return _erro(erro.messages[0])
                except (ValueError, TypeError):
                    return _erro("Data do recebimento inválida.")
                if quando is None or quando > timezone.localdate():
                    return _erro("A data do recebimento não pode ser depois de hoje.")
            PagamentoOrcamento.objects.create(
                orcamento=orcamento, valor=valor, forma=forma, recebido_em=quando,
                observacao=" ".join(request.POST.get("observacao", "").split())[:160], registrado_por=request.user)
            falta = orcamento.saldo()
            avisar("quitado" if falta <= 0 else "pagamento",
                   f"Orçamento quitado · {orcamento.referencia}" if falta <= 0
                   else f"Recebido {formatar_brl(valor)} · {orcamento.referencia}",
                   texto=f"{orcamento.titulo} · {orcamento.cliente_nome or 'sem cliente'} · "
                         + ("tudo recebido" if falta <= 0 else f"faltam {formatar_brl(falta)}"),
                   orcamento=orcamento, nivel="sucesso", secao="pagamentos")
        msg = (f"{formatar_brl(valor)} recebido. Orçamento quitado." if falta <= 0
               else f"{formatar_brl(valor)} recebido. Faltam {formatar_brl(falta)}.")
        return JsonResponse({"ok": True, "msg": msg, "atualizar": ATUALIZAR})


class EstornarPagamentoView(SuperuserGestaoRequiredMixin, View):
    secao_gestao = "pagamentos"

    def post(self, request, pk):
        pagamento = get_object_or_404(PagamentoOrcamento.objects.select_related("orcamento"), pk=pk,
                                      orcamento__ativo=True)
        valor = pagamento.valor
        orcamento = pagamento.orcamento
        pagamento.delete()
        avisar("estorno", f"Estorno de {formatar_brl(valor)} · {orcamento.referencia}",
               texto=f"{orcamento.titulo} · faltam {formatar_brl(orcamento.saldo())}", orcamento=orcamento,
               nivel="alerta", secao="pagamentos")
        return JsonResponse({"ok": True, "msg": f"Recebimento de {formatar_brl(valor)} estornado.",
                             "atualizar": ATUALIZAR})


def _erro(texto, status=400):
    return JsonResponse({"ok": False, "erro": texto}, status=status)

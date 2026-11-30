"""Pagamentos do orçamento aprovado (o contrato): parcelas previstas e pagamentos recebidos.

- PARCELAS: geradas a partir da forma de pagamento combinada (sugestão:
  "A combinar" = 50% de entrada + 50% na entrega; as outras = à vista na
  aprovação) e editáveis (valor, vencimento, forma). Refazer só sem
  pagamento registrado.
- PAGAMENTOS: data, valor, forma, observação e comprovante opcional (foto
  JPEG/PNG/WebP ou PDF, conferido abrindo o arquivo, até 4 MB, guardado no
  banco). Cada pagamento abate a parcela escolhida (por padrão, a mais
  antiga em aberto). Excluir não apaga: marca com motivo, quem e quando.
- SITUAÇÃO da parcela: paga (o que entrou cobre o valor), vencida (passou
  do vencimento sem cobrir) ou em aberto.
- ATRASO: para a parcela vencida mostra o valor original, os dias de atraso
  e, como informação, multa de 2% + juros de 1% ao mês pro rata dia (as
  cláusulas do contrato). A correção pelo IPCA NÃO é calculada: depende do
  índice de cada mês, que o sistema não tem; o advogado ou a calculadora do
  Banco Central fazem essa parte.
"""
from __future__ import annotations

import io
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import DecimalField, ExpressionWrapper, F, OuterRef, Subquery, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from .models import Orcamento, Pagamento, Parcela

CENTAVO = Decimal("0.01")
TETO_DO_COMPROVANTE = 4 * 1024 * 1024
MULTA = Decimal("0.02")
JUROS_MES = Decimal("0.01")


def _q(v) -> Decimal:
    return Decimal(v).quantize(CENTAVO, rounding=ROUND_HALF_UP)


def hoje() -> date:
    return timezone.localdate()


# ------------------------------------------------------------ parcelas
def sugestao(orcamento) -> dict:
    """O que o gerador de parcelas já vem preenchido, pela forma combinada."""
    inicio = timezone.localtime(orcamento.respondido_em).date() if orcamento.respondido_em else hoje()
    if orcamento.forma_pagamento == "A_COMBINAR":
        return {"quantidade": 2, "entrada": Decimal("50"), "primeiro": inicio,
                "intervalo": max(((orcamento.data_prevista_entrega or inicio + timedelta(days=30)) - inicio).days, 1),
                "forma": "PIX"}
    return {"quantidade": 1, "entrada": Decimal("0"), "primeiro": inicio, "intervalo": 30, "forma": orcamento.forma_pagamento}


class PagamentoRecusado(Exception):
    def __init__(self, mensagem, campo=""):
        super().__init__(mensagem)
        self.campo = campo


def gerar_parcelas(orcamento, *, quantidade, entrada, primeiro, intervalo, forma):
    """Divide o total em parcelas (a entrada, em %, é a primeira; a diferença
    de centavos vai na última). Refaz as que existiam se não há pagamento."""
    if not 1 <= quantidade <= 36:
        raise PagamentoRecusado("Escolha de 1 a 36 parcelas.", "quantidade")
    if not Decimal("0") <= entrada < Decimal("100"):
        raise PagamentoRecusado("A entrada vai de 0% a 99%.", "entrada")
    if not 1 <= intervalo <= 365:
        raise PagamentoRecusado("O intervalo entre parcelas vai de 1 a 365 dias.", "intervalo")
    total = _q(orcamento.valor_total())
    if total <= 0:
        raise PagamentoRecusado("O orçamento está sem valor.")
    with transaction.atomic():
        if orcamento.pagamentos.filter(excluido_em__isnull=True).exists():
            raise PagamentoRecusado("Já há pagamento registrado: edite as parcelas uma a uma em vez de refazer.")
        orcamento.parcelas.all().delete()
        valores = []
        if quantidade == 1:
            valores = [total]
        elif entrada > 0:
            primeira = _q(total * entrada / 100)
            resto = total - primeira
            cada = _q(resto / (quantidade - 1))
            valores = [primeira] + [cada] * (quantidade - 2) + [resto - cada * (quantidade - 2)]
        else:
            cada = _q(total / quantidade)
            valores = [cada] * (quantidade - 1) + [total - cada * (quantidade - 1)]
        for n, valor in enumerate(valores, start=1):
            Parcela.objects.create(orcamento=orcamento, numero=n, valor=valor, forma=forma,
                                   vencimento=primeiro + timedelta(days=intervalo * (n - 1)))
    return list(orcamento.parcelas.all())


# ----------------------------------------------------------- situação
@dataclass
class SituacaoParcela:
    parcela: Parcela
    pago: Decimal
    saldo: Decimal
    situacao: str               # "paga" | "vencida" | "aberta"
    dias_atraso: int = 0
    multa: Decimal = Decimal("0")
    juros: Decimal = Decimal("0")

    @property
    def atualizado(self):
        return self.saldo + self.multa + self.juros

    @property
    def rotulo(self):
        return {"paga": "Paga", "vencida": f"Vencida há {self.dias_atraso} dia{'s' if self.dias_atraso != 1 else ''}",
                "aberta": "Em aberto"}[self.situacao]


@dataclass
class Resumo:
    total: Decimal
    pago: Decimal
    parcelas: list = field(default_factory=list)
    pagamentos: list = field(default_factory=list)
    excluidos: list = field(default_factory=list)

    @property
    def aberto(self):
        return max(self.total - self.pago, Decimal("0"))

    @property
    def em_atraso(self):
        return sum((p.saldo for p in self.parcelas if p.situacao == "vencida"), Decimal("0"))

    @property
    def atualizado_atraso(self):
        return sum((p.atualizado for p in self.parcelas if p.situacao == "vencida"), Decimal("0"))

    @property
    def soma_parcelas(self):
        return sum((p.parcela.valor for p in self.parcelas), Decimal("0"))

    @property
    def diferenca(self):
        return self.total - self.soma_parcelas if self.parcelas else Decimal("0")

    @property
    def proxima(self):
        return next((p for p in self.parcelas if p.situacao != "paga"), None)


def resumo(orcamento, referencia=None) -> Resumo:
    """Parcelas com a situação, pagamentos válidos e excluídos, totais."""
    referencia = referencia or hoje()
    todos = list(orcamento.pagamentos.all())
    validos = [p for p in todos if not p.excluido]
    por_parcela = {}
    for p in validos:
        if p.parcela_id:
            por_parcela[p.parcela_id] = por_parcela.get(p.parcela_id, Decimal("0")) + p.valor
    itens = []
    for parcela in orcamento.parcelas.all():
        pago = por_parcela.get(parcela.pk, Decimal("0"))
        saldo = max(parcela.valor - pago, Decimal("0"))
        if saldo <= 0:
            itens.append(SituacaoParcela(parcela, pago, Decimal("0"), "paga"))
        elif parcela.vencimento < referencia:
            dias = (referencia - parcela.vencimento).days
            itens.append(SituacaoParcela(parcela, pago, saldo, "vencida", dias, _q(saldo * MULTA),
                                         _q(saldo * JUROS_MES * dias / 30)))
        else:
            itens.append(SituacaoParcela(parcela, pago, saldo, "aberta"))
    return Resumo(total=_q(orcamento.valor_total()), pago=sum((p.valor for p in validos), Decimal("0")),
                  parcelas=itens, pagamentos=validos, excluidos=[p for p in todos if p.excluido])


# --------------------------------------------------------- comprovante
def ler_comprovante(arquivo) -> tuple[bytes, str, str]:
    """(bytes, tipo, nome). Foto (JPEG/PNG/WebP, regravada sem os dados do
    celular, até 2000 px) ou PDF de verdade; SVG, HTML disfarçado e o resto,
    recusados."""
    if arquivo is None:
        return b"", "", ""
    if arquivo.size > TETO_DO_COMPROVANTE:
        raise PagamentoRecusado("O comprovante é grande demais (limite de 4 MB).", "comprovante")
    dados = arquivo.read(TETO_DO_COMPROVANTE + 1)
    nome = (arquivo.name or "comprovante")[-100:]
    if dados.startswith(b"%PDF-"):
        if b"%%EOF" not in dados[-2048:]:
            raise PagamentoRecusado("O PDF do comprovante parece cortado. Envie de novo.", "comprovante")
        return dados, "application/pdf", nome
    from PIL import Image, ImageOps, UnidentifiedImageError
    try:
        with Image.open(io.BytesIO(dados)) as conferir:
            if (conferir.format or "").upper() not in ("JPEG", "PNG", "WEBP", "MPO"):
                raise PagamentoRecusado("Envie o comprovante em foto (JPEG, PNG, WebP) ou PDF.", "comprovante")
            conferir.verify()
        imagem = ImageOps.exif_transpose(Image.open(io.BytesIO(dados)))
        imagem.load()
    except PagamentoRecusado:
        raise
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise PagamentoRecusado("Não consegui abrir o comprovante. Envie em foto (JPEG, PNG, WebP) ou PDF.", "comprovante")
    imagem = imagem.convert("RGB")
    imagem.thumbnail((2000, 2000))
    saida = io.BytesIO()
    imagem.save(saida, format="JPEG", quality=85, optimize=True)
    return saida.getvalue(), "image/jpeg", nome.rsplit(".", 1)[0][:90] + ".jpg"


# -------------------------------------------------------- registrar
def registrar(orcamento, *, data, valor, forma, parcela=None, observacao="", arquivo=None, usuario=None):
    if valor is None or valor <= 0:
        raise PagamentoRecusado("Informe o valor recebido.", "valor")
    if data is None:
        raise PagamentoRecusado("Informe a data do pagamento.", "data")
    if data > hoje() + timedelta(days=1):
        raise PagamentoRecusado("A data do pagamento está no futuro.", "data")
    if parcela is not None and parcela.orcamento_id != orcamento.pk:
        raise PagamentoRecusado("Parcela de outro orçamento.", "parcela")
    if parcela is None:
        prox = resumo(orcamento).proxima
        parcela = prox.parcela if prox else None
    conteudo, tipo, nome = ler_comprovante(arquivo)
    return Pagamento.objects.create(
        orcamento=orcamento, parcela=parcela, data=data, valor=_q(valor), forma=forma, observacao=(observacao or "")[:240],
        comprovante=conteudo or None, comprovante_tipo=tipo, comprovante_nome=nome, comprovante_tamanho=len(conteudo),
        registrado_por=usuario if getattr(usuario, "is_authenticated", False) else None)


def excluir(pagamento, *, motivo, usuario):
    motivo = " ".join((motivo or "").split())
    if len(motivo) < 5:
        raise PagamentoRecusado("Escreva o motivo da exclusão (fica no registro).", "motivo")
    if pagamento.excluido:
        raise PagamentoRecusado("Este pagamento já foi excluído.")
    pagamento.excluido_em = timezone.now()
    pagamento.excluido_por = usuario
    pagamento.motivo_exclusao = motivo[:240]
    pagamento.save(update_fields=["excluido_em", "excluido_por", "motivo_exclusao"])
    return pagamento


# ------------------------------------------------------ listas e painel
def _pago_da_parcela():
    return Coalesce(Subquery(
        Pagamento.objects.filter(parcela=OuterRef("pk"), excluido_em__isnull=True).values("parcela")
        .annotate(s=Sum("valor")).values("s")[:1]), Value(Decimal("0")), output_field=DecimalField(max_digits=12, decimal_places=2))


def parcelas_em_aberto():
    """Parcelas (de orçamentos ativos) com saldo, com o pago anotado."""
    return (Parcela.objects.filter(orcamento__ativo=True).annotate(pago=_pago_da_parcela())
            .filter(pago__lt=F("valor")))


def orcamentos_em_atraso():
    ids = parcelas_em_aberto().filter(vencimento__lt=hoje()).values("orcamento_id")
    return Orcamento.objects.filter(pk__in=ids)


def totais_a_receber() -> dict:
    """Para o cartão do painel: a receber (tudo em aberto) e em atraso."""
    # Uma consulta só: o painel tem teto de consultas (tests_velocidade).
    receber = atraso = Decimal("0")
    clientes, parcelas = set(), 0
    for valor, pago, vencimento, cliente_id, orcamento_id in parcelas_em_aberto().values_list(
            "valor", "pago", "vencimento", "orcamento__cliente_id", "orcamento_id"):
        saldo = valor - (pago or 0)
        receber += saldo
        if vencimento < hoje():
            atraso += saldo
            parcelas += 1
            clientes.add(cliente_id or f"o{orcamento_id}")
    return {"a_receber": receber, "em_atraso": atraso,
            "clientes_em_atraso": len(clientes), "parcelas_em_atraso": parcelas}


def lembrete_whatsapp(situacao: SituacaoParcela) -> str:
    """Link do WhatsApp com a mensagem pronta (a equipe envia; nada automático)."""
    from urllib.parse import quote
    from .dinheiro import codigo, formatar_brl
    from .validacoes import whatsapp_internacional
    p = situacao.parcela
    o = p.orcamento
    nome = (o.cliente_nome or "").split(" ")[0]
    if situacao.situacao == "vencida":
        texto = (f"Olá{', ' + nome if nome else ''}! Aqui é da ArtSkala. A parcela {p.numero} de {formatar_brl(situacao.saldo)} "
                 f"da proposta {codigo(o)} venceu em {p.vencimento:%d/%m/%Y}. Pode nos enviar o comprovante quando pagar? Obrigado!")
    else:
        texto = (f"Olá{', ' + nome if nome else ''}! Aqui é da ArtSkala. Lembrete: a parcela {p.numero} de {formatar_brl(situacao.saldo)} "
                 f"da proposta {codigo(o)} vence em {p.vencimento:%d/%m/%Y}. Obrigado!")
    numero = whatsapp_internacional(o.cliente_telefone)
    return f"https://wa.me/{numero}?text={quote(texto)}" if numero else f"https://wa.me/?text={quote(texto)}"


def em_aberto_do_cliente(cliente):
    """[(SituacaoParcela)] em aberto ou vencidas de todos os orçamentos do cliente."""
    saida = []
    for o in (Orcamento.objects.filter(cliente=cliente, ativo=True)
              .prefetch_related("parcelas", "pagamentos", "itens").order_by("criacao")):
        if not o.parcelas.all():
            continue
        saida += [p for p in resumo(o).parcelas if p.situacao != "paga"]
    return saida


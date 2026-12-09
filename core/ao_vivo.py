"""Acompanhamento ao vivo: o que o cliente está fazendo com a proposta e o contrato.

A página pública (proposta, contrato, testemunha) carrega site/leitura.js,
que manda uma "batida" pequena:
  - ao abrir; a cada 10 s enquanto a tela está à vista;
  - quando a pessoa troca de aba ou volta; quando chega ao fim; ao sair.
Cada batida diz até onde a pessoa já rolou (`progresso`, 0–100), em que
cláusula está (`trecho`), quanto tempo leu de verdade (`segundos`, só com a
tela à vista e sem ficar parada) e o que está fazendo (`estado`: lendo,
parado, preenchendo a assinatura/resposta, em outra aba, saiu).

A equipe vê isso:
  - no sino e na barra do topo ("● Joana lendo o contrato · 62%"), pelo
    pulso do diário (que pergunta a cada 5 s enquanto alguém está lendo);
  - no cartão "Acompanhamento do cliente" do orçamento (abriu? quantas
    vezes? leu até o fim? quanto tempo? em que aparelho?).

Chegar ao fim do contrato vira uma linha no diário (e toca no celular).
Quem é da equipe abrindo o link para conferir não conta como cliente.
"""
from __future__ import annotations

import re
from datetime import timedelta

from django.core.cache import cache
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

#: sem batida há mais que isto = a pessoa saiu
AO_VIVO = timedelta(seconds=35)
#: a partir de quanto % conta como "leu até o fim"
FIM = 95
#: freio: visitas novas por orçamento por hora (um link vazado não enche o banco)
VISITAS_POR_HORA = 60

ESTADOS = {"lendo", "parado", "preenchendo", "oculto", "saiu"}
_SESSAO = re.compile(r"^[A-Za-z0-9_-]{12,32}$")

FRASE_DO_ESTADO = {
    "lendo": "lendo",
    "parado": "com a página aberta, parado",
    "preenchendo": "preenchendo",
    "oculto": "em outra aba",
    "saiu": "saiu",
}


def _inteiro(valor, minimo=0, maximo=10 ** 7):
    try:
        return max(minimo, min(maximo, int(float(valor))))
    except (TypeError, ValueError):
        return minimo


def _limpo(texto, tamanho):
    texto = " ".join(str(texto or "").split())
    return texto[:tamanho]


def bater(*, tipo, orcamento, dados, navegador="", documento=None, testemunha=None):
    """Registra uma batida. Devolve a LeituraAoVivo (ou None se recusada)."""
    from .documento_assinatura import aparelho_de
    from .models import LeituraAoVivo

    sessao = str(dados.get("sessao") or "")
    if not _SESSAO.match(sessao) or orcamento is None:
        return None
    agora = timezone.now()
    estado = dados.get("estado") if dados.get("estado") in ESTADOS else "lendo"
    if dados.get("evento") == "saiu":
        estado = "saiu"
    progresso = _inteiro(dados.get("progresso"), 0, 100)
    trecho = _limpo(dados.get("trecho"), 120)

    leitura = LeituraAoVivo.objects.filter(sessao=sessao).first()
    if leitura is None:
        if estado == "saiu":
            return None
        chave = f"ak-leitura-novas:{orcamento.pk}:{agora:%Y%m%d%H}"
        cache.add(chave, 0, 3600)
        try:
            novas = cache.incr(chave)
        except ValueError:
            novas = 1
        if novas > VISITAS_POR_HORA:
            return None
        leitura = LeituraAoVivo.objects.create(
            tipo=tipo, orcamento=orcamento, documento=documento, testemunha=testemunha, sessao=sessao,
            aparelho=aparelho_de(navegador)[:40], aberto_em=agora, visto_em=agora, progresso=progresso,
            trecho=trecho, estado=estado)
        anterior_fim = False
    else:
        if leitura.orcamento_id != orcamento.pk or leitura.tipo != tipo:
            return None
        anterior_fim = leitura.chegou_ao_fim
    # o tempo lido nunca passa do tempo desde que a página abriu (+ folga)
    teto = int((agora - leitura.aberto_em).total_seconds()) + 15
    segundos = min(_inteiro(dados.get("segundos")), teto)
    campos = {
        "visto_em": agora,
        "estado": estado,
        "progresso": max(leitura.progresso, progresso),
        "segundos": max(leitura.segundos, segundos),
        "trecho": trecho or leitura.trecho,
    }
    chegou = not anterior_fim and campos["progresso"] >= FIM
    if chegou:
        campos["chegou_ao_fim"] = True
    LeituraAoVivo.objects.filter(pk=leitura.pk).update(**campos)
    for nome, valor in campos.items():
        setattr(leitura, nome, valor)
    if chegou and tipo == "contrato":
        _leu_o_contrato(leitura, documento)
    return leitura


def _leu_o_contrato(leitura, documento):
    from .diario import _primeiro_nome, _ref, avisar
    o = leitura.orcamento
    quem = _primeiro_nome(getattr(o, "cliente_nome", ""))
    avisar("contrato_lido", f"{quem} leu o contrato até o fim",
           texto=f"{_ref(o)} · {duracao(leitura.segundos)} de leitura · {leitura.aparelho or 'aparelho'}",
           orcamento=o, origem="cliente", nivel="info",
           chave=f"leu-contrato:{documento.pk if documento else leitura.orcamento_id}")


# ======================================================================
# PARA A EQUIPE
# ======================================================================
def duracao(segundos):
    segundos = int(segundos or 0)
    if segundos < 60:
        return f"{segundos} s"
    minutos = round(segundos / 60)
    if minutos < 60:
        return f"{minutos} min"
    return f"{minutos // 60} h {minutos % 60:02d}"


def _o_que(leitura):
    if leitura.tipo == "proposta":
        return "a proposta"
    return "o contrato"


def _quem(leitura):
    if leitura.tipo == "testemunha" and leitura.testemunha_id:
        partes = (leitura.testemunha.nome or "").split()
        return (partes[0].title() if partes else "A testemunha") + " (testemunha)"
    partes = (getattr(leitura.orcamento, "cliente_nome", "") or "").split()
    return partes[0].title() if partes else "O cliente"


def frase(leitura):
    """"Joana está lendo o contrato" / "… preenchendo a assinatura"."""
    quem = _quem(leitura)
    if leitura.estado == "preenchendo":
        if leitura.tipo == "proposta":
            return f"{quem} está respondendo a proposta"
        return f"{quem} está assinando o contrato"
    if leitura.estado == "parado":
        return f"{quem} está com {_o_que(leitura)} aberto, parado"
    if leitura.estado == "oculto":
        return f"{quem} deixou {_o_que(leitura)} aberto em outra aba"
    return f"{quem} está lendo {_o_que(leitura)}"


def para_json(leitura):
    return {
        "id": leitura.pk,
        "orcamento": leitura.orcamento_id,
        "referencia": getattr(leitura.orcamento, "referencia", f"#{leitura.orcamento_id}"),
        "tipo": leitura.tipo,
        "estado": leitura.estado,
        "frase": frase(leitura),
        "progresso": leitura.progresso,
        "trecho": leitura.trecho,
        "segundos": leitura.segundos,
        "tempo": duracao(leitura.segundos),
        "aparelho": leitura.aparelho,
        "fim": leitura.chegou_ao_fim,
        "url": reverse("orcamento_detalhe", args=[leitura.orcamento_id]) + "#acompanhamento",
    }


def agora(user=None, *, limite=8, orcamento_id=None):
    """Quem está com a proposta ou o contrato aberto neste instante."""
    from .equipe import pode
    from .models import LeituraAoVivo
    if user is not None and not pode(user, "orcamentos"):
        return []
    qs = (LeituraAoVivo.objects.filter(visto_em__gte=timezone.now() - AO_VIVO).exclude(estado="saiu")
          .select_related("orcamento", "testemunha").order_by("-visto_em"))
    if orcamento_id:
        qs = qs.filter(orcamento_id=orcamento_id)
    # uma linha por orçamento+tipo (duas abas da mesma pessoa = uma só)
    vistos, saida = set(), []
    for leitura in qs[: limite * 3]:
        chave = (leitura.orcamento_id, leitura.tipo, leitura.testemunha_id)
        if chave in vistos:
            continue
        vistos.add(chave)
        saida.append(para_json(leitura))
        if len(saida) >= limite:
            break
    return saida


def _bloco(leituras, agora_):
    if not leituras:
        return None
    from .diario import quando_txt
    vivas = [x for x in leituras if x.visto_em >= agora_ - AO_VIVO and x.estado != "saiu"]
    primeira = min(x.aberto_em for x in leituras)
    ultima = max(x.visto_em for x in leituras)
    return {
        "visitas": len(leituras),
        "primeira": primeira,
        "primeira_txt": quando_txt(primeira),
        "ultima": ultima,
        "ultima_txt": quando_txt(ultima),
        "segundos": sum(x.segundos for x in leituras),
        "tempo": duracao(sum(x.segundos for x in leituras)),
        "progresso": max(x.progresso for x in leituras),
        "fim": any(x.chegou_ao_fim for x in leituras),
        "aparelhos": sorted({x.aparelho for x in leituras if x.aparelho}),
        "agora": vivas[0] if vivas else None,
        "agora_frase": frase(vivas[0]) if vivas else "",
    }


def acompanhamento(orcamento):
    """Tudo o que o cartão "Acompanhamento do cliente" mostra."""
    from .models import DocumentoAssinatura, LeituraAoVivo
    agora_ = timezone.now()
    leituras = list(LeituraAoVivo.objects.filter(orcamento=orcamento).select_related("testemunha", "orcamento")
                    .order_by("-visto_em")[:60])
    documento = (DocumentoAssinatura.objects.filter(orcamento=orcamento)
                 .exclude(situacao=DocumentoAssinatura.Situacao.SUBSTITUIDO).order_by("-criado_em").first())
    proposta = _bloco([x for x in leituras if x.tipo == "proposta"], agora_)
    contrato = _bloco([x for x in leituras if x.tipo == "contrato"
                       and (documento is None or x.documento_id in (None, documento.pk))], agora_)
    testemunhas = []
    if documento is not None:
        for t in documento.testemunhas.all():
            bloco = _bloco([x for x in leituras if x.tipo == "testemunha" and x.testemunha_id == t.pk], agora_)
            testemunhas.append({"t": t, "bloco": bloco})
    vivas = [x for x in leituras if x.visto_em >= agora_ - AO_VIVO and x.estado != "saiu"]
    from .diario import quando_txt
    historico = [{
        "quando": x.aberto_em, "quando_txt": quando_txt(x.aberto_em), "o_que": {"proposta": "Proposta", "contrato": "Contrato"}.get(x.tipo, "Testemunha"),
        "aparelho": x.aparelho, "tempo": duracao(x.segundos), "progresso": x.progresso, "fim": x.chegou_ao_fim,
        "viva": x in vivas,
    } for x in leituras[:8]]
    return {
        "vivo": bool(vivas),
        "vivas": [para_json(x) for x in vivas[:3]],
        "proposta": proposta,
        "contrato": contrato,
        "documento": documento,
        "contrato_aberto_em": documento.aberto_em if documento else None,
        "contrato_aberto_txt": quando_txt(documento.aberto_em) if documento and documento.aberto_em else "",
        "enviada_txt": quando_txt(orcamento.enviado_em) if getattr(orcamento, "enviado_em", None) else "",
        "assinado": bool(documento and documento.assinado),
        "testemunhas": testemunhas,
        "historico": historico,
        "nada": not leituras and not (documento and documento.aberto_em),
    }


def tem_alguem(orcamento_ids):
    """{orcamento_id: frase} de quem está lendo agora (para a lista de orçamentos)."""
    from .models import LeituraAoVivo
    if not orcamento_ids:
        return {}
    qs = (LeituraAoVivo.objects.filter(orcamento_id__in=list(orcamento_ids),
                                       visto_em__gte=timezone.now() - AO_VIVO)
          .exclude(estado="saiu").select_related("orcamento", "testemunha").order_by("-visto_em"))
    saida = {}
    for leitura in qs:
        saida.setdefault(leitura.orcamento_id, frase(leitura))
    return saida


def limpar(dias=120):
    """Visitas velhas saem (o resumo do orçamento fica pelas linhas do diário)."""
    from .models import LeituraAoVivo
    return LeituraAoVivo.objects.filter(Q(visto_em__lt=timezone.now() - timedelta(days=dias))).delete()[0]

"""O FASEAMENTO do orçamento: em que pé está e qual é o próximo passo.

    Proposta -> Enviada -> Aprovada -> Contrato -> Assinado -> Testemunhas

Uma régua só, lida do que já está gravado (nada novo no banco): o status do
orçamento, o envio, a resposta do cliente, o contrato e as testemunhas. A
tela do orçamento mostra a régua e UM próximo passo com o botão que resolve.

A APROVAÇÃO TEM DUAS PORTAS, COMO NA LAZER & SPORT: o cliente aprova no link
da proposta, ou a equipe marca "Aprovado" (o cliente aprovou por telefone ou
WhatsApp). Nas duas, o contrato sai na hora (documento_assinatura.preparar)
e o link de assinatura vale 24 horas.
"""
from __future__ import annotations

from django.utils import timezone

ETAPAS = (
    ("proposta", "Proposta"),
    ("enviada", "Enviada"),
    ("aprovada", "Aprovada"),
    ("contrato", "Contrato"),
    ("assinado", "Assinado"),
    ("testemunhas", "Testemunhas"),
)


def _data(quando) -> str:
    return timezone.localtime(quando).strftime("%d/%m %H:%M") if quando else ""


def fases_do_orcamento(orcamento) -> dict:
    """{"etapas": [...], "atual": chave, "passo": {...}, "desvio": "" | "vencida" | "recusada"}."""
    from . import documento_assinatura as svc
    from . import testemunhas as tsv

    documento = svc.documento_atual(orcamento)
    testemunhas = list(documento.testemunhas.all()) if documento else []
    tem_itens = orcamento.itens.exists()
    aprovada = orcamento.status == "APROVADO"
    enviada = bool(orcamento.enviado_em) or orcamento.status in ("ENVIADO", "APROVADO", "RECUSADO", "EXPIRADO")
    assinado = bool(documento and documento.assinado)
    exige = bool(documento and tsv.exige_testemunhas(documento))
    t_assinadas = sum(1 for t in testemunhas if t.assinado)

    feito = {
        "proposta": tem_itens,
        "enviada": enviada or aprovada,
        "aprovada": aprovada,
        "contrato": bool(documento) and aprovada or assinado,
        "assinado": assinado,
        "testemunhas": assinado and (not exige or t_assinadas >= 2),
    }
    detalhe = {
        "proposta": f"{orcamento.itens.count()} ite{'m' if orcamento.itens.count() == 1 else 'ns'}" if tem_itens else "sem itens",
        "enviada": _data(orcamento.enviado_em) or ("pela equipe" if enviada else ""),
        "aprovada": ((f"pelo cliente · {_data(orcamento.respondido_em)}" if orcamento.resposta == "APROVOU"
                      else "pela equipe") if aprovada else ""),
        "contrato": (f"{documento.links_gerados} link{'s' if documento.links_gerados != 1 else ''} de 24 h"
                     if documento and not assinado else ("congelado" if assinado else "")),
        "assinado": f"{documento.assinante_nome.split(' ')[0]} · {_data(documento.assinado_em)}" if assinado else "",
        "testemunhas": (f"{t_assinadas} de 2" if exige else ("dispensadas" if assinado else "")),
    }

    atual = next((chave for chave, _ in ETAPAS if not feito[chave]), "")
    desvio = ""
    if not aprovada and not assinado:
        if orcamento.status == "RECUSADO":
            desvio = "recusada"
        elif orcamento.status == "EXPIRADO" or orcamento.esta_expirado():
            desvio = "vencida"

    etapas = []
    for chave, rotulo in ETAPAS:
        estado = "feito" if feito[chave] else ("atual" if chave == atual else "depois")
        if chave == atual and desvio:
            estado = "desvio"
        etapas.append({"chave": chave, "rotulo": rotulo, "estado": estado, "detalhe": detalhe[chave]})

    return {"etapas": etapas, "atual": atual, "desvio": desvio,
            "passo": _proximo_passo(orcamento, atual, desvio, documento),
            "concluido": atual == ""}


def _proximo_passo(orcamento, atual, desvio, documento) -> dict:
    """Uma frase e (quando há) a ação: {"texto", "acao": "aprovar"|"enviar"|"gerar"|"link"|"testemunhas"|"dossie"}."""
    if desvio == "recusada":
        return {"texto": "O cliente recusou. Se ele mudou de ideia, marque como aprovado.", "acao": "aprovar"}
    if desvio == "vencida":
        quando = f" em {orcamento.data_validade:%d/%m/%Y}" if orcamento.data_validade else ""
        return {"texto": f"A proposta venceu{quando}. Atualize “Válido até” para reenviar — ou, se o cliente "
                         "já aprovou por telefone/WhatsApp, marque como aprovado.", "acao": "aprovar"}
    if atual == "proposta":
        return {"texto": "Adicione os itens e salve para mandar a proposta.", "acao": ""}
    if atual == "enviada":
        return {"texto": "Mande a proposta pelo WhatsApp, e-mail ou link. O cliente aprovou por telefone? "
                         "Marque como aprovado.", "acao": "aprovar"}
    if atual == "aprovada":
        return {"texto": "Esperando o cliente aprovar no link. Aprovou por telefone/WhatsApp? Marque como aprovado: "
                         "o contrato sai na hora.", "acao": "aprovar"}
    if atual == "contrato":
        return {"texto": "Aprovado. Gere o contrato para mandar o link de assinatura.", "acao": "gerar"}
    if atual == "assinado":
        return {"texto": "Contrato pronto. Mande o link de assinatura (vale 24 h): QR Code, WhatsApp ou copiar. "
                         "O cliente também assina pelo link da proposta.", "acao": "link"}
    if atual == "testemunhas":
        return {"texto": "O cliente assinou. Indique as duas testemunhas e mande o link de 24 h a cada uma.",
                "acao": "testemunhas"}
    return {"texto": "Contrato completo: cliente e testemunhas assinaram.", "acao": "dossie"}

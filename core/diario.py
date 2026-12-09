"""Diário de bordo da equipe: o que aconteceu e o que falta.

Duas coisas, numa tela só (o sino do topo e /interno/diario/):

- MOVIMENTAÇÕES (`Aviso`): cada coisa que acontece vira uma linha, na hora
  em que acontece. O cliente abriu a proposta, aprovou, pediu ajuste, abriu
  ou assinou o contrato; a testemunha assinou; entrou um pagamento; alguém
  da equipe mudou a situação. Os prazos que o sistema impõe (o link de 24 h
  venceu, a proposta venceu, a entrega é amanhã) entram pela varredura, com
  `chave` para não repetir. O navegador pergunta pelo `pulso` a cada
  poucos segundos: aviso novo toca o som, mostra o cartão e conta no sino.

- O QUE FALTA (`pendencias`): calculado na hora, a partir do estado de cada
  orçamento, pedido e dos dados do contrato. Cada linha diz o que está
  parado, uma sugestão do que fazer e o botão que resolve. Não se "lê": some
  quando a coisa é resolvida.

`avisar` nunca derruba quem chama (o cliente assinando não pode falhar
porque o diário falhou).
"""
import logging
from contextvars import ContextVar
from datetime import datetime, time, timedelta

from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.db.models import Max, Prefetch
from django.urls import reverse
from django.utils import timezone

from .dinheiro import formatar_brl

log = logging.getLogger(__name__)

#: quem está fazendo a requisição (o middleware QuemFazMiddleware preenche)
quem_faz: ContextVar = ContextVar("ak_quem_faz", default=None)

#: só conta como "não lido" o que tem até tantos dias (quem chega agora não vê 300 avisos)
JANELA_DE_LEITURA = timedelta(days=14)
#: aviso mais velho que isto não toca som nem aparece como cartão (só conta no sino)
RECENTE = timedelta(minutes=30)
#: de quanto em quanto tempo a varredura de prazos roda (por processo)
INTERVALO_DA_VARREDURA = 90
#: a lista "o que falta" fica guardada por este tempo (segundos)
CACHE_DAS_PENDENCIAS = 60

ICONES = {
    "proposta_aberta": "eye", "proposta_enviada": "send", "aprovou": "patch-check-fill",
    "ajuste": "pencil-square", "recusou": "x-lg", "contrato_gerado": "file-earmark-check",
    "link": "link-45deg", "link_cliente": "link-45deg", "contrato_aberto": "eye", "recusa": "exclamation-triangle-fill",
    "assinou": "pen", "link_testemunha": "link-45deg", "testemunha_abriu": "eye", "testemunha_assinou": "pen",
    "contrato_completo": "shield-check", "pagamento": "cash-coin", "quitado": "cash-coin", "estorno": "arrow-repeat",
    "situacao": "arrow-repeat", "excluido": "trash3", "orcamento_novo": "file-earmark-text",
    "link_venceu": "hourglass-split", "proposta_venceu": "hourglass-split", "proposta_vence": "calendar3",
    "entrega": "calendar3", "pedido_novo": "bag-check", "pedido_situacao": "bag-check", "contrato_lido": "book", "contrato_reaberto": "pencil-square",
}


# ======================================================================
# REGISTRAR
# ======================================================================
def _curto(texto, tamanho):
    texto = " ".join(str(texto or "").split())
    return texto if len(texto) <= tamanho else texto[: tamanho - 1].rstrip() + "…"


def _mexeu():
    """Algo mudou: a lista "o que falta" guardada fica velha."""
    try:
        cache.set("ak-diario-geracao", timezone.now().timestamp(), None)
    except Exception:  # noqa: BLE001
        pass


def avisar(tipo, titulo, *, texto="", orcamento=None, url="", por=None, chave=None, nivel="info",
           origem="equipe", secao="orcamentos", quando=None):
    """Uma linha no diário. Devolve o Aviso (ou None se já existia / falhou)."""
    from .models import Aviso
    try:
        if por is None and origem == "equipe":
            por = quem_faz.get()
        if not getattr(por, "is_authenticated", False):
            por = None
        if orcamento is not None and not getattr(orcamento, "pk", None):
            orcamento = None
        if not url and orcamento is not None:
            url = reverse("orcamento_detalhe", args=[orcamento.pk])
        with transaction.atomic():      # ponto de salvamento: chave repetida não derruba quem chama
            aviso = Aviso.objects.create(
                tipo=tipo[:40], nivel=nivel, origem=origem, secao=secao, titulo=_curto(titulo, 160),
                texto=_curto(texto, 300), url=(url or "")[:300], orcamento=orcamento, por=por,
                chave=(chave or None) and chave[:120], criado=quando or timezone.now())
        _mexeu()
        try:
            from . import push
            push.ao_confirmar(aviso)     # o celular de quem pode ver toca (core/push.py)
        except Exception:  # noqa: BLE001
            log.exception("Aviso no celular: %s", tipo)
        return aviso
    except IntegrityError:
        return None
    except Exception:  # noqa: BLE001
        log.exception("Diário de bordo: %s", tipo)
        return None


def _cliente(orcamento):
    return (getattr(orcamento, "cliente_nome", "") or "").strip() or "O cliente"


def _primeiro_nome(nome):
    partes = (nome or "").split()
    return partes[0].title() if partes else "O cliente"


def _ref(orcamento):
    return f"{orcamento.referencia} · {orcamento.titulo}"


# ---------------------------------------------------------- do contrato
def do_contrato(documento, tipo, dados):
    """Chamado por documento_assinatura.anotar: cada linha do diário do contrato vira aviso."""
    try:
        o = documento.orcamento
    except Exception:  # noqa: BLE001
        return
    url = reverse("orcamento_detalhe", args=[o.pk]) + "#contrato"
    quem = _cliente(o)
    if tipo == "gerado":
        por = str(dados.get("por") or "")
        if por.startswith("o cliente"):
            return          # saiu sozinho na aprovação: o aviso "aprovou" já conta
        avisar("contrato_gerado", "Contrato refeito" if dados.get("refeito") else "Contrato gerado",
               texto=f"{_ref(o)} · pronto para o link de 24 h", orcamento=o, url=url, secao="assinaturas")
    elif tipo == "link":
        if dados.get("canal") == "proposta":
            recente = o.respondido_em and (timezone.now() - o.respondido_em) < timedelta(minutes=10)
            if recente:
                return      # é o link que sai junto com a aprovação
            avisar("link_cliente", f"{_primeiro_nome(quem)} voltou para assinar",
                   texto=f"{_ref(o)} · pediu um link novo pela proposta (vale 24 h)", orcamento=o, url=url,
                   origem="cliente", secao="assinaturas")
        else:
            avisar("link", f"Link de assinatura nº {dados.get('numero')} gerado",
                   texto=f"{_ref(o)} · vale 24 h", orcamento=o, url=url, secao="assinaturas")
    elif tipo == "aberto":
        avisar("contrato_aberto", f"{_primeiro_nome(quem)} abriu o contrato",
               texto=f"{_ref(o)} · no {dados.get('aparelho') or 'aparelho'}", orcamento=o, url=url,
               origem="cliente", secao="assinaturas")
    elif tipo == "recusa":
        hoje = timezone.localdate().isoformat()
        avisar("recusa", f"{_primeiro_nome(quem)} travou ao assinar",
               texto=f"{_ref(o)} · {dados.get('motivo') or 'campo a corrigir'}", orcamento=o, url=url,
               origem="cliente", nivel="alerta", secao="assinaturas",
               chave=f"recusa:{documento.pk}:{dados.get('campo') or ''}:{hoje}")
    elif tipo == "assinado":
        from .testemunhas import exige_testemunhas
        proximo = "Agora: as testemunhas e a entrada." if exige_testemunhas(documento) else "Agora: registre a entrada."
        avisar("assinou", f"{dados.get('nome') or quem} assinou o contrato",
               texto=f"{_ref(o)} · {formatar_brl(o.valor_total())}. {proximo}", orcamento=o, url=url,
               origem="cliente", nivel="sucesso", secao="assinaturas", chave=f"assinou:{documento.pk}")
    elif tipo == "reaberto":
        avisar("contrato_reaberto", "Contrato assinado reaberto para correção",
               texto=f"{_ref(o)} · por {dados.get('por') or 'equipe'}"
                     + (f": {dados.get('motivo')}" if dados.get("motivo") else "")
                     + ". Corrija o orçamento e mande o contrato novo para assinar.",
               orcamento=o, url=reverse("orcamento_detalhe", args=[o.pk]), nivel="alerta", secao="assinaturas")
    elif tipo == "link_testemunha":
        avisar("link_testemunha", f"Link enviado à testemunha {dados.get('ordem')}",
               texto=f"{_ref(o)} · {dados.get('nome') or ''}", orcamento=o, url=url, secao="assinaturas")
    elif tipo == "testemunha_abriu":
        avisar("testemunha_abriu", f"A testemunha {dados.get('ordem')} abriu o contrato",
               texto=f"{_ref(o)} · no {dados.get('aparelho') or 'aparelho'}", orcamento=o, url=url,
               origem="cliente", secao="assinaturas")
    elif tipo == "testemunha_assinou":
        avisar("testemunha_assinou", f"Testemunha {dados.get('ordem')} assinou",
               texto=f"{_ref(o)} · {dados.get('nome') or ''}", orcamento=o, url=url, origem="cliente",
               nivel="sucesso", secao="assinaturas")
        from .testemunhas import situacao
        if situacao(documento) == "completo":
            avisar("contrato_completo", "Contrato completo: cliente e 2 testemunhas",
                   texto=f"{_ref(o)} · a via final já pode ir para o cliente", orcamento=o, url=url,
                   origem="sistema", nivel="sucesso", secao="assinaturas", chave=f"completo:{documento.pk}")


# ---------------------------------------------------------- da proposta
def da_resposta(orcamento):
    """O cliente respondeu pelo link da proposta."""
    o = orcamento
    nome = _primeiro_nome(o.respondido_por or o.cliente_nome)
    mensagem = (o.resposta_mensagem or "").strip()
    if o.resposta == "APROVOU":
        avisar("aprovou", f"{nome} aprovou a proposta",
               texto=f"{_ref(o)} · {formatar_brl(o.valor_total())}. O contrato já saiu para assinatura.",
               orcamento=o, origem="cliente", nivel="sucesso")
    elif o.resposta == "AJUSTE":
        avisar("ajuste", f"{nome} pediu ajuste na proposta", texto=f"{_ref(o)} · “{mensagem}”",
               orcamento=o, origem="cliente", nivel="alerta")
    elif o.resposta == "RECUSOU":
        avisar("recusou", f"{nome} recusou a proposta",
               texto=f"{_ref(o)} · " + (f"“{mensagem}”" if mensagem else "sem motivo escrito"),
               orcamento=o, origem="cliente", nivel="alerta")


def da_abertura_da_proposta(orcamento):
    """O cliente abriu o link da proposta (uma linha por dia)."""
    hoje = timezone.localdate().isoformat()
    avisar("proposta_aberta", f"{_primeiro_nome(orcamento.cliente_nome)} abriu a proposta",
           texto=f"{_ref(orcamento)} · {formatar_brl(orcamento.valor_total())}", orcamento=orcamento,
           origem="cliente", chave=f"proposta-aberta:{orcamento.pk}:{hoje}")


# ======================================================================
# QUEM VÊ O QUÊ
# ======================================================================
def secoes_do(user):
    """As telas que a pessoa abre (None = todas)."""
    from .equipe import ACESSO, funcoes_do_usuario
    funcoes = funcoes_do_usuario(user)
    if "gestao" in funcoes:
        return None
    return [secao for secao, quem in ACESSO.items() if funcoes & quem]


def visiveis(user, secoes=False):
    from .models import Aviso
    secoes = secoes_do(user) if secoes is False else secoes
    qs = Aviso.objects.all()
    return qs if secoes is None else qs.filter(secao__in=secoes)


def visto_ate(user) -> int:
    from .models import LeituraDoDiario
    return LeituraDoDiario.objects.filter(usuario=user).values_list("visto_ate", flat=True).first() or 0


def nao_lidos(user, secoes=False, visto=None) -> int:
    visto = visto_ate(user) if visto is None else visto
    return (visiveis(user, secoes).filter(id__gt=visto, criado__gte=timezone.now() - JANELA_DE_LEITURA)
            .exclude(por=user).count())


def marcar_lidos(user, ate):
    from .models import LeituraDoDiario
    try:
        ate = int(ate)
    except (TypeError, ValueError):
        return
    maior = visiveis(user).aggregate(m=Max("id"))["m"] or 0
    ate = max(0, min(ate, maior))
    leitura, _ = LeituraDoDiario.objects.get_or_create(usuario=user)
    if ate > leitura.visto_ate:
        leitura.visto_ate = ate
        leitura.save(update_fields=["visto_ate", "atualizado"])


def quando_txt(momento) -> str:
    agora = timezone.now()
    segundos = (agora - momento).total_seconds()
    if segundos < 60:
        return "agora"
    if segundos < 3600:
        return f"há {int(segundos // 60)} min"
    local = timezone.localtime(momento)
    hoje = timezone.localdate()
    if local.date() == hoje:
        return f"hoje, {local:%H:%M}"
    if local.date() == hoje - timedelta(days=1):
        return f"ontem, {local:%H:%M}"
    return f"{local:%d/%m}, {local:%H:%M}"


def para_json(aviso, visto=0, user=None) -> dict:
    por = aviso.por
    return {
        "id": aviso.id, "tipo": aviso.tipo, "nivel": aviso.nivel, "origem": aviso.origem,
        "titulo": aviso.titulo, "texto": aviso.texto, "url": aviso.url, "orcamento": aviso.orcamento_id,
        "quando": timezone.localtime(aviso.criado).isoformat(), "quando_txt": quando_txt(aviso.criado),
        "por": (por.get_full_name() or por.username) if por else "",
        "icone": ICONES.get(aviso.tipo, "bell"),
        "recente": aviso.criado >= timezone.now() - RECENTE,
        "novo": aviso.id > visto and (user is None or aviso.por_id != user.pk),
    }


def movimentacoes(user, *, limite=20, antes=None, origem="", secoes=False, visto=None):
    visto = visto_ate(user) if visto is None else visto
    qs = visiveis(user, secoes).select_related("por")
    if antes:
        qs = qs.filter(id__lt=antes)
    if origem in ("cliente", "sistema", "equipe"):
        qs = qs.filter(origem=origem)
    return [para_json(a, visto, user) for a in qs.order_by("-id")[:limite]]


# ======================================================================
# PRAZOS QUE O SISTEMA IMPÕE (varredura)
# ======================================================================
def _meia_noite(dia):
    return timezone.make_aware(datetime.combine(dia, time(0, 0)))


def varrer_prazos(forcar=False):
    """Vira aviso o que venceu sozinho: link de 24 h, validade da proposta,
    entrega chegando. Roda no pulso, no máximo a cada 90 s por processo; a
    `chave` impede repetir entre processos. Só olha os últimos dias (quem
    liga o sistema hoje não recebe uma enxurrada de coisas antigas)."""
    if not forcar and not cache.add("ak-diario-varredura", 1, INTERVALO_DA_VARREDURA):
        return
    if cache.add("ak-leituras-faxina", 1, 24 * 3600):
        try:
            from .ao_vivo import limpar
            limpar()                     # visitas de mais de 120 dias saem (uma vez por dia)
        except Exception:  # noqa: BLE001
            log.exception("Diário de bordo: faxina das leituras")
    from .documento_assinatura import VALIDADE_DO_LINK
    from .models import DocumentoAssinatura, Orcamento
    agora = timezone.now()
    hoje = timezone.localdate()
    try:
        # 1) link de assinatura que venceu sem o cliente assinar
        validade = timedelta(seconds=VALIDADE_DO_LINK)
        docs = (DocumentoAssinatura.objects.filter(
            situacao=DocumentoAssinatura.Situacao.AGUARDANDO, orcamento__ativo=True, orcamento__status="APROVADO",
            ultimo_link_em__lte=agora - validade, ultimo_link_em__gte=agora - validade - timedelta(days=4))
            .select_related("orcamento"))
        for d in docs:
            o = d.orcamento
            venceu = d.ultimo_link_em + validade
            avisar("link_venceu", f"Link de assinatura venceu · {o.referencia}",
                   texto=f"{_cliente(o)} não assinou em 24 h. Gere um link novo e avise pelo WhatsApp.",
                   orcamento=o, url=reverse("orcamento_detalhe", args=[o.pk]) + "#contrato", origem="sistema",
                   nivel="alerta", secao="assinaturas", chave=f"link-venceu:{d.pk}:{d.links_gerados}", quando=venceu)
        # 2) proposta que passou da validade sem resposta
        for o in Orcamento.objects.filter(ativo=True, status="ENVIADO", data_validade__lt=hoje,
                                          data_validade__gte=hoje - timedelta(days=4)):
            avisar("proposta_venceu", f"Proposta venceu sem resposta · {o.referencia}",
                   texto=f"{_cliente(o)} não respondeu até {o.data_validade:%d/%m}. Ligue, ou mude a validade e reenvie.",
                   orcamento=o, origem="sistema", nivel="alerta",
                   chave=f"proposta-venceu:{o.pk}:{o.data_validade}", quando=_meia_noite(o.data_validade + timedelta(days=1)))
        # 3) proposta que vence amanhã
        for o in Orcamento.objects.filter(ativo=True, status="ENVIADO", data_validade=hoje + timedelta(days=1)):
            avisar("proposta_vence", f"Proposta vence amanhã · {o.referencia}",
                   texto=f"{_cliente(o)} ainda não respondeu. Um lembrete pelo WhatsApp agora ajuda a fechar.",
                   orcamento=o, origem="sistema", nivel="alerta", chave=f"proposta-vence:{o.pk}:{o.data_validade}",
                   quando=max(_meia_noite(hoje), agora - timedelta(hours=1)))
        # 4) entrega hoje ou amanhã
        for o in Orcamento.objects.filter(ativo=True, status="APROVADO",
                                          data_prevista_entrega__range=(hoje, hoje + timedelta(days=1))):
            quando = "hoje" if o.data_prevista_entrega == hoje else "amanhã"
            avisar("entrega", f"Entrega {quando} · {o.referencia}",
                   texto=f"{o.titulo} · {_cliente(o)}. Confirme a produção e combine a instalação.",
                   orcamento=o, origem="sistema", nivel="alerta",
                   chave=f"entrega:{o.pk}:{o.data_prevista_entrega}:{quando}",
                   quando=max(_meia_noite(hoje), agora - timedelta(hours=1)))
    except Exception:  # noqa: BLE001
        log.exception("Diário de bordo: varredura dos prazos")


# ======================================================================
# O QUE FALTA
# ======================================================================
ORDEM = {"critico": 0, "atencao": 1, "info": 2}


def _item(nivel, secao, titulo, detalhe, sugestao, acao, url, *, icone="info-circle-fill", janela=False,
          janela_titulo="", orcamento=None, chave=""):
    return {"nivel": nivel, "secao": secao, "titulo": titulo, "detalhe": detalhe, "sugestao": sugestao,
            "acao": acao, "url": url, "icone": icone, "janela": janela, "janela_titulo": janela_titulo,
            "orcamento": orcamento, "chave": chave}


def _dias(n):
    return "1 dia" if n == 1 else f"{n} dias"


def _pendencias_de_orcamentos(hoje, agora):
    from . import documento_assinatura as contratos
    from .models import DocumentoAssinatura, Orcamento
    from .testemunhas import exige_testemunhas

    vivos = Prefetch("documentos_assinatura", to_attr="docs_vivos",
                     queryset=DocumentoAssinatura.objects.exclude(situacao=DocumentoAssinatura.Situacao.SUBSTITUIDO)
                     .prefetch_related("testemunhas").order_by("-id"))
    orcs = (Orcamento.objects.filter(ativo=True, status__in=["RASCUNHO", "ENVIADO", "APROVADO"])
            .exclude(status="RASCUNHO", modificado__lt=agora - timedelta(days=45))
            .exclude(status="ENVIADO", data_validade__lt=hoje - timedelta(days=30))
            .prefetch_related("itens__produto", "itens__projeto", "pagamentos", vivos)
            .order_by("-modificado")[:300])
    validade_do_link = timedelta(seconds=contratos.VALIDADE_DO_LINK)
    itens = []
    for o in orcs:
        detalhe_url = reverse("orcamento_detalhe", args=[o.pk])
        ref = f"{o.referencia} · {o.titulo} · {o.cliente_nome or 'sem cliente'}"
        lista = list(o.itens.all())
        so_mao = bool(lista) and all(i.eh_mao_de_obra() for i in lista)

        if o.status in ("RASCUNHO", "ENVIADO") and so_mao:
            itens.append(_item("atencao", "orcamentos", "O item é só “mão de obra”", ref,
                               "O cliente precisa ver o objeto: troque pelo item do cadastro (ou um novo, com foto) "
                               "e deixe a mão de obra no campo dela, em Valores.",
                               "Arrumar os itens", detalhe_url + "#tabela-itens", icone="exclamation-triangle-fill",
                               orcamento=o.pk, chave=f"mao:{o.pk}"))

        if o.status == "RASCUNHO":
            if not lista or so_mao:
                continue
            sem_contato = not (o.cliente_telefone or o.cliente_email)
            itens.append(_item(
                "info", "propostas", "Proposta pronta para enviar", ref,
                "Complete o WhatsApp do cliente e mande o link: ele aprova e assina pelo celular." if sem_contato
                else "Mande o link pelo WhatsApp: o cliente aprova e assina pelo celular, sem papel.",
                "Enviar a proposta", detalhe_url + "#envio-proposta", icone="send", orcamento=o.pk,
                chave=f"enviar:{o.pk}"))
            continue

        if o.status == "ENVIADO":
            ajuste = o.resposta == "AJUSTE" and o.respondido_em and (not o.enviado_em or o.respondido_em > o.enviado_em)
            if ajuste:
                itens.append(_item("critico", "orcamentos", "O cliente pediu ajuste",
                                   f"{ref} · “{_curto(o.resposta_mensagem, 140)}”",
                                   "Mude o que ele pediu e reenvie o link: a proposta volta para ele decidir.",
                                   "Fazer o ajuste", detalhe_url + "#tabela-itens", icone="pencil-square",
                                   orcamento=o.pk, chave=f"ajuste:{o.pk}"))
            elif o.data_validade and o.data_validade < hoje:
                itens.append(_item("critico", "orcamentos", "Proposta vencida sem resposta",
                                   f"{ref} · venceu em {o.data_validade:%d/%m}",
                                   "Ligue para o cliente. Se ainda quiser, mude a validade e reenvie; se não, "
                                   "marque como Expirado para limpar a lista.",
                                   "Mudar a situação", reverse("orcamento_situacao", args=[o.pk]),
                                   icone="hourglass-split", janela=True, janela_titulo=f"Situação · {o.referencia}",
                                   orcamento=o.pk, chave=f"vencida:{o.pk}"))
            elif o.data_validade and o.data_validade <= hoje + timedelta(days=3):
                dias = (o.data_validade - hoje).days
                quando = "hoje" if dias == 0 else ("amanhã" if dias == 1 else f"em {_dias(dias)}")
                itens.append(_item("atencao", "orcamentos", f"Proposta vence {quando}", ref,
                                   "Lembre o cliente agora pelo WhatsApp: um toque no link e ele aprova.",
                                   "Lembrar o cliente", detalhe_url + "#envio-proposta", icone="calendar3",
                                   orcamento=o.pk, chave=f"vence:{o.pk}"))
            elif o.enviado_em and (agora - o.enviado_em) >= timedelta(days=3):
                dias = (agora - o.enviado_em).days
                itens.append(_item("info", "orcamentos", f"Sem resposta há {_dias(dias)}", ref,
                                   "Mande uma mensagem curta perguntando se ficou alguma dúvida.",
                                   "Falar com o cliente", detalhe_url + "#envio-proposta", icone="clock-history",
                                   orcamento=o.pk, chave=f"silencio:{o.pk}"))
            continue

        # ------------------------------------------------ APROVADO
        doc = o.docs_vivos[0] if o.docs_vivos else None
        contrato_url = detalhe_url + "#contrato"
        if doc is None:
            itens.append(_item("critico", "assinaturas", "Aprovado, mas sem contrato", ref,
                               "Gere o contrato: ele sai pronto, com os dados da proposta, e você manda o link de 24 h.",
                               "Gerar o contrato", contrato_url, icone="file-earmark-check", orcamento=o.pk,
                               chave=f"sem-contrato:{o.pk}"))
        elif not doc.assinado:
            if contratos.desatualizado(doc, o):
                itens.append(_item("atencao", "assinaturas", "O orçamento mudou depois do contrato", ref,
                                   "Refaça o contrato antes de mandar o link: o cliente assina a versão certa.",
                                   "Refazer o contrato", contrato_url, icone="arrow-repeat", orcamento=o.pk,
                                   chave=f"desatualizado:{o.pk}"))
            elif not doc.links_gerados or not doc.ultimo_link_em:
                itens.append(_item("critico", "assinaturas", "Contrato pronto: falta mandar o link", ref,
                                   "Mande o link de 24 h pelo WhatsApp: o cliente assina com o dedo, no celular.",
                                   "Mandar o link", contrato_url, icone="link-45deg", orcamento=o.pk,
                                   chave=f"sem-link:{o.pk}"))
            elif doc.ultimo_link_em + validade_do_link < agora:
                venceu = timezone.localtime(doc.ultimo_link_em + validade_do_link)
                itens.append(_item("atencao", "assinaturas", "O link de assinatura venceu",
                                   f"{ref} · venceu {venceu:%d/%m às %H:%M}",
                                   "Gere um link novo (vale mais 24 h) e avise o cliente pelo WhatsApp.",
                                   "Gerar link novo", contrato_url, icone="hourglass-split", orcamento=o.pk,
                                   chave=f"link-vencido:{o.pk}"))
            else:
                vale = timezone.localtime(doc.ultimo_link_em + validade_do_link)
                abriu = doc.aberto_em and doc.aberto_em >= doc.ultimo_link_em
                itens.append(_item("info", "assinaturas", "Esperando o cliente assinar",
                                   f"{ref} · link vale até {vale:%d/%m %H:%M}" + (" · já abriu" if abriu else ""),
                                   "Ele já abriu: pergunte se ficou alguma dúvida." if abriu
                                   else "Se demorar, mande uma mensagem lembrando do link.",
                                   "Ver o contrato", contrato_url, icone="hourglass-split", orcamento=o.pk,
                                   chave=f"esperando:{o.pk}"))
        elif exige_testemunhas(doc):
            assinaram = sum(1 for t in doc.testemunhas.all() if t.assinado)
            if assinaram < 2:
                itens.append(_item("atencao", "assinaturas", "Faltam as testemunhas",
                                   f"{ref} · {assinaram} de 2 assinaram",
                                   "Indique as 2 testemunhas (ou use as habituais) e mande o link para cada uma.",
                                   "Indicar testemunhas", contrato_url, icone="people", orcamento=o.pk,
                                   chave=f"testemunhas:{o.pk}"))

        total = o.valor_total()
        pago = o.valor_pago()
        if total > 0 and pago < total:
            falta = total - pago
            itens.append(_item(
                "atencao" if doc is not None and doc.assinado else "info", "pagamentos",
                f"Falta receber {formatar_brl(falta)}",
                f"{ref} · recebido {formatar_brl(pago)} de {formatar_brl(total)}",
                "Registre a entrada assim que cair: o saldo e o relatório se acertam sozinhos." if pago <= 0
                else "Quando o restante entrar, registre aqui para quitar o orçamento.",
                "Registrar pagamento", reverse("orcamento_pagamento", args=[o.pk]), icone="cash-coin", janela=True,
                janela_titulo=f"Pagamento · {o.referencia}", orcamento=o.pk, chave=f"receber:{o.pk}"))

        if o.data_prevista_entrega and o.data_prevista_entrega <= hoje + timedelta(days=3):
            atrasada = o.data_prevista_entrega < hoje
            itens.append(_item("critico" if atrasada else "atencao", "orcamentos",
                               "Entrega atrasada" if atrasada else f"Entrega em {o.data_prevista_entrega:%d/%m}",
                               ref + (f" · {o.distancia_km} km" if o.distancia_km else ""),
                               "Combine uma nova data com o cliente e atualize a previsão." if atrasada
                               else "Confirme a produção e combine o horário da instalação.",
                               "Abrir o orçamento", detalhe_url, icone="calendar3", orcamento=o.pk,
                               chave=f"entrega:{o.pk}"))
    return itens


def _pendencias_gerais(agora):
    from .models import AssinaturaRepresentante, DadosContrato, Pedido
    itens = []
    for p in Pedido.objects.filter(status="PAGO").select_related("usuario").order_by("criacao")[:10]:
        itens.append(_item("critico", "pedidos", "Pedido pago aguardando envio",
                           f"#{p.pk} · {p.usuario.get_full_name() or p.usuario.username} · {formatar_brl(p.valor_total)}",
                           "Separe, embale e mude para Enviado: o cliente acompanha pelo site.",
                           "Despachar", reverse("gestao_pedido_detalhe", args=[p.pk]), icone="bag-check",
                           chave=f"pedido-pago:{p.pk}"))
    for p in (Pedido.objects.filter(status="PENDENTE", criacao__lt=agora - timedelta(days=2))
              .select_related("usuario").order_by("criacao")[:5]):
        itens.append(_item("info", "pedidos", "Pedido pendente há mais de 2 dias",
                           f"#{p.pk} · {p.usuario.get_full_name() or p.usuario.username} · {formatar_brl(p.valor_total)}",
                           "Fale com o cliente para combinar o pagamento, ou cancele o pedido.",
                           "Abrir o pedido", reverse("gestao_pedido_detalhe", args=[p.pk]), icone="bag-check",
                           chave=f"pedido-pendente:{p.pk}"))
    dados = DadosContrato.objects.order_by("id").first()
    falta = dados.faltando_recomendado() if dados else ["razão social", "CNPJ", "nome do representante"]
    if falta:
        itens.append(_item("info", "dados_contrato", "Dados do contrato incompletos", "Falta: " + ", ".join(falta),
                           "Complete uma vez e todos os contratos saem certos, com os dados da empresa.",
                           "Completar", reverse("gestao_dados_contrato"), icone="briefcase", chave="dados-contrato"))
    if not AssinaturaRepresentante.objects.exists():
        itens.append(_item("info", "dados_contrato", "Falta a assinatura do representante",
                           "O contrato sai com a linha da ArtSkala em branco",
                           "Mande uma foto da assinatura em papel branco: o sistema recorta e põe em todos os contratos.",
                           "Enviar a assinatura", reverse("gestao_dados_contrato"), icone="pen",
                           chave="assinatura-representante"))
    return itens


def pendencias(user, *, hoje=None, secoes=False):
    """O que falta, para esta pessoa (só das telas que ela abre), do mais urgente ao menos."""
    secoes = secoes_do(user) if secoes is False else secoes
    agora = timezone.now()
    hoje = hoje or timezone.localdate()
    chave = f"ak-diario-pendencias:{cache.get('ak-diario-geracao', 0)}:{hoje}"
    todas = cache.get(chave)
    if todas is None:
        try:
            todas = _pendencias_de_orcamentos(hoje, agora) + _pendencias_gerais(agora)
        except Exception:  # noqa: BLE001
            log.exception("Diário de bordo: o que falta")
            todas = []
        todas.sort(key=lambda i: ORDEM[i["nivel"]])
        cache.set(chave, todas, CACHE_DAS_PENDENCIAS)
    if secoes is None:
        return list(todas)
    return [i for i in todas if i["secao"] in secoes]


def resumo(itens) -> dict:
    urgentes = sum(1 for i in itens if i["nivel"] in ("critico", "atencao"))
    return {"total": len(itens), "urgentes": urgentes,
            "criticos": sum(1 for i in itens if i["nivel"] == "critico")}


# ======================================================================
# PULSO (o navegador pergunta a cada poucos segundos)
# ======================================================================
def pulso(user, desde=None) -> dict:
    varrer_prazos()
    secoes = secoes_do(user)
    qs = visiveis(user, secoes)
    ultimo = qs.aggregate(m=Max("id"))["m"] or 0
    visto = visto_ate(user)
    novos = []
    if desde is not None and desde < ultimo:
        recentes = list(qs.filter(id__gt=desde).exclude(por=user).select_related("por").order_by("-id")[:6])
        novos = [para_json(a, visto, user) for a in reversed(recentes)]
    falta = resumo(pendencias(user, secoes=secoes))
    try:
        from . import ao_vivo
        vivo = ao_vivo.agora(user)          # quem está lendo a proposta ou o contrato agora
    except Exception:  # noqa: BLE001
        log.exception("Diário de bordo: acompanhamento ao vivo")
        vivo = []
    return {"ultimo": ultimo, "nao_lidos": nao_lidos(user, secoes, visto), "novos": novos,
            "pendencias": falta["total"], "urgentes": falta["urgentes"], "criticos": falta["criticos"],
            "ao_vivo": vivo}


def ligar_sinais():
    """Salvar/apagar o que pesa no "o que falta" invalida a lista guardada."""
    from django.db.models.signals import post_delete, post_save

    from .models import (AssinaturaRepresentante, AssinaturaTestemunha, DadosContrato, DocumentoAssinatura,
                         ItemOrcamento, Orcamento, PagamentoOrcamento, Pedido)

    def mexeu(**_kwargs):
        _mexeu()

    for modelo in (Orcamento, ItemOrcamento, DocumentoAssinatura, AssinaturaTestemunha, PagamentoOrcamento,
                   Pedido, DadosContrato, AssinaturaRepresentante):
        post_save.connect(mexeu, sender=modelo, weak=False, dispatch_uid=f"diario-{modelo.__name__}-salvo")
        post_delete.connect(mexeu, sender=modelo, weak=False, dispatch_uid=f"diario-{modelo.__name__}-apagado")

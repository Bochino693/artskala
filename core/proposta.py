"""A proposta que o cliente abre pelo link, sem login: /proposta/<token>/.

COMO FUNCIONA
  * O link nasce quando a proposta pode sair (tela do orçamento, quadro
    "Enviar proposta ao cliente"): token aleatório de 32 letras e números
    (~190 bits), sem "_" nem "-" para o WhatsApp não cortar o endereço.
    Não tem relação com o número do orçamento: não dá para chutar outro.
  * Enviar (WhatsApp, e-mail ou copiar o link) marca a proposta como
    ENVIADA. Rascunho não abre para ninguém (404).
  * O cliente aprova (nome, CPF/CNPJ que confere com o da proposta e "Li e
    aprovo"), recusa (com o motivo, se quiser) ou pede ajuste (dizendo o
    quê). Fica gravado quem, quando, IP e navegador.
  * Proposta vencida não sai: o quadro do interno pede para atualizar a
    validade e a página do cliente mostra "venceu", sem botões.
  * Aprovada (ou recusada) continua podendo ser enviada SÓ PARA CONSULTA:
    a página abre sem os botões de decidir e o status não muda.
  * A página não mostra custo, margem, lucro nem nada interno, e o CPF/CNPJ
    aparece mascarado.
"""
from __future__ import annotations

import hashlib
import re
import secrets
import string
from urllib.parse import quote

from django.conf import settings
from django.core.cache import cache
from django.urls import reverse
from django.utils import timezone

from .dinheiro import codigo, formatar_brl
from .validacoes import documento_valido, mascarar_documento, somente_digitos, tipo_documento

ALFABETO = string.ascii_letters + string.digits
TAMANHO_DO_TOKEN = 32
FORMATO_DO_TOKEN = re.compile(r"^[A-Za-z0-9]{%d}$" % TAMANHO_DO_TOKEN)

#: WhatsApp da ArtSkala (o mesmo do botão "Orçamento" do site).
WHATSAPP_EMPRESA = getattr(settings, "WHATSAPP_EMPRESA", "5511960827853")

TENTATIVAS_POR_JANELA = 12
JANELA_DAS_TENTATIVAS = 10 * 60


def novo_token() -> str:
    return "".join(secrets.choice(ALFABETO) for _ in range(TAMANHO_DO_TOKEN))


def garantir_token(orcamento) -> str:
    if not orcamento.token_publico:
        from .models import Orcamento
        while True:
            token = novo_token()
            if not Orcamento.objects.filter(token_publico=token).exists():
                break
        Orcamento.objects.filter(pk=orcamento.pk, token_publico__isnull=True).update(token_publico=token)
        orcamento.refresh_from_db(fields=["token_publico"])
    return orcamento.token_publico


def vencida(orcamento) -> bool:
    return orcamento.status == "EXPIRADO" or orcamento.esta_expirado()


def modo_de_envio(orcamento) -> tuple[str, str]:
    """("envio" | "consulta" | "bloqueado", motivo)."""
    if orcamento.status in ("APROVADO", "RECUSADO"):
        return "consulta", ""
    if vencida(orcamento):
        quando = orcamento.data_validade.strftime("%d/%m/%Y") if orcamento.data_validade else ""
        return "bloqueado", (f"A proposta venceu em {quando}. " if quando else "A proposta está vencida. ") + \
            "Atualize “Válido até” e salve para poder enviar de novo."
    if not orcamento.itens.exists():
        return "bloqueado", "A proposta não tem itens."
    return "envio", ""


def endereco_publico(request, orcamento) -> str:
    caminho = reverse("proposta_publica", args=[orcamento.token_publico], urlconf=settings.ROOT_URLCONF)
    if getattr(request, "is_interno", False):
        return settings.SITE_URL + caminho
    return request.build_absolute_uri(caminho)


def _primeiro_nome(nome):
    return (nome or "").strip().split(" ")[0]


def texto_whatsapp(orcamento, link, consulta=False) -> str:
    ola = f"Olá, {_primeiro_nome(orcamento.cliente_nome)}!" if orcamento.cliente_nome else "Olá!"
    if consulta:
        return "\n".join([ola, "", f"Segue a proposta {codigo(orcamento)} da ArtSkala ({orcamento.titulo}) para consulta:",
                          link, "", "ArtSkala · Comunicação visual"])
    linhas = [ola, "", f"Segue a proposta {codigo(orcamento)} da ArtSkala: {orcamento.titulo}.",
              f"Total: {formatar_brl(orcamento.valor_total())}."]
    if orcamento.data_validade:
        linhas.append(f"Válida até {orcamento.data_validade:%d/%m/%Y}.")
    linhas += ["", "Veja os detalhes e aprove (ou peça um ajuste) por aqui:", link, "", "ArtSkala · Comunicação visual"]
    return "\n".join(linhas)


def links_de_envio(request, orcamento) -> dict:
    """O que o quadro "Enviar proposta" precisa (cria o token quando pode sair)."""
    modo, motivo = modo_de_envio(orcamento)
    if modo == "bloqueado":
        return {"modo": modo, "motivo": motivo}
    garantir_token(orcamento)
    link = endereco_publico(request, orcamento)
    consulta = modo == "consulta"
    texto = texto_whatsapp(orcamento, link, consulta)
    from .validacoes import whatsapp_internacional
    numero = whatsapp_internacional(orcamento.cliente_telefone)
    assunto = f"Proposta {codigo(orcamento)} · ArtSkala · {orcamento.titulo}"
    return {
        "modo": modo,
        "motivo": "",
        "link": link,
        "whatsapp": f"https://wa.me/{numero}?text={quote(texto)}" if numero else f"https://wa.me/?text={quote(texto)}",
        "whatsapp_numero": numero,
        "email": f"mailto:{quote(orcamento.cliente_email or '')}?subject={quote(assunto)}&body={quote(texto)}",
    }


def registrar_envio(orcamento) -> bool:
    """Envio pelo interno: rascunho vira ENVIADO. Consulta não muda nada. Devolve se mudou."""
    from .models import Orcamento
    modo, _motivo = modo_de_envio(orcamento)
    if modo != "envio":
        return False
    agora = timezone.now()
    campos = {"enviado_em": agora, "modificado": agora}
    if orcamento.status == "RASCUNHO":
        campos["status"] = "ENVIADO"
    Orcamento.objects.filter(pk=orcamento.pk).update(**campos)
    orcamento.refresh_from_db(fields=["status", "enviado_em"])
    return True


# ---------------------------------------------------------- página pública
def situacao_publica(orcamento) -> str:
    """"decidir", "vencida", "aprovada", "recusada" ou "consulta"."""
    if orcamento.status == "APROVADO":
        return "aprovada"
    if orcamento.status == "RECUSADO":
        return "recusada"
    if vencida(orcamento):
        return "vencida"
    if orcamento.status == "ENVIADO":
        return "decidir"
    return "consulta"


def achar_pelo_token(token, *, bloquear=False):
    from .models import Orcamento
    if not FORMATO_DO_TOKEN.match(token or ""):
        return None
    qs = Orcamento.objects.filter(token_publico=token, ativo=True).exclude(status="RASCUNHO")
    if bloquear:
        qs = qs.select_for_update()
    return qs.prefetch_related("itens__produto", "itens__projeto").first()


class RespostaRecusada(Exception):
    def __init__(self, mensagem, campo=""):
        super().__init__(mensagem)
        self.campo = campo


def registrar_resposta(orcamento, *, decisao, nome, documento, concordo, mensagem, ip, navegador):
    """Grava a decisão do cliente (quem chama já travou a linha e conferiu a situação)."""
    nome = " ".join((nome or "").split())[:160]
    mensagem = (mensagem or "").strip()[:2000]
    if decisao not in ("aprovar", "recusar", "ajuste"):
        raise RespostaRecusada("Escolha aprovar, pedir ajuste ou recusar.", "decisao")
    if len([p for p in nome.split(" ") if len(p) >= 2]) < 2:
        raise RespostaRecusada("Escreva seu nome completo (nome e sobrenome).", "nome")
    doc = somente_digitos(documento)
    if decisao == "aprovar":
        if not documento_valido(doc):
            raise RespostaRecusada(f"{tipo_documento(doc)} inválido: confira os números.", "documento")
        da_proposta = somente_digitos(orcamento.cliente_documento)
        if documento_valido(da_proposta) and da_proposta != doc:
            raise RespostaRecusada(
                f"Este {tipo_documento(doc)} não confere com o da proposta ({mascarar_documento(da_proposta)}).",
                "documento")
        if not concordo:
            raise RespostaRecusada("Marque “Li e aprovo” para aprovar.", "concordo")
    if decisao == "ajuste" and len(mensagem) < 3:
        raise RespostaRecusada("Conte o que precisa mudar para prepararmos outra versão.", "mensagem")

    orcamento.resposta = {"aprovar": "APROVOU", "recusar": "RECUSOU", "ajuste": "AJUSTE"}[decisao]
    if decisao == "aprovar":
        orcamento.status = "APROVADO"
    elif decisao == "recusar":
        orcamento.status = "RECUSADO"
    orcamento.respondido_em = timezone.now()
    orcamento.respondido_por = nome
    orcamento.resposta_documento = doc if documento_valido(doc) else ""
    orcamento.resposta_mensagem = mensagem
    orcamento.resposta_ip = ip or None
    orcamento.resposta_navegador = (navegador or "")[:400]
    orcamento.save(update_fields=["resposta", "status", "respondido_em", "respondido_por", "resposta_documento",
                                  "resposta_mensagem", "resposta_ip", "resposta_navegador", "modificado"])
    from .diario import da_resposta
    da_resposta(orcamento)
    return orcamento


def ip_da_requisicao(request) -> str:
    """O IP de quem respondeu (na Vercel vem no X-Forwarded-For)."""
    encaminhado = request.META.get("HTTP_X_FORWARDED_FOR", "")
    ip = (encaminhado.split(",")[0] if encaminhado else request.META.get("REMOTE_ADDR", "")).strip()
    from django.core.validators import validate_ipv46_address
    try:
        validate_ipv46_address(ip)
        return ip
    except Exception:  # noqa: BLE001
        return ""


def tentativas_estouradas(ip, prefixo="proposta") -> bool:
    """Freio curto por IP (no cache). Sem cache que funcione, não freia."""
    chave = f"{prefixo}:envios:" + hashlib.sha256((ip or "sem-ip").encode()).hexdigest()[:24]
    try:
        if cache.add(chave, 1, JANELA_DAS_TENTATIVAS):
            return False
        return cache.incr(chave) > TENTATIVAS_POR_JANELA
    except Exception:  # noqa: BLE001
        return False


def cabecalhos_privados(resposta):
    """Página de link pessoal: fora do cache e do Google, sem vazar o link no Referer."""
    resposta["Cache-Control"] = "no-store"
    resposta["X-Robots-Tag"] = "noindex, nofollow"
    # "same-origin", NÃO "no-referrer": com no-referrer o navegador manda
    # "Origin: null" em todo POST e o CSRF do Django recusa (403) a aprovação
    # e a assinatura. same-origin não vaza o link para fora do site.
    resposta["Referrer-Policy"] = "same-origin"
    return resposta

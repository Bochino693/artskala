"""Aviso no celular: o diário de bordo tocando no telefone com o sistema fechado.

O QUE RESOLVE. O sino do topo avisa quem está com a gestão aberta. Quem está
na rua, instalando uma fachada, não está: para essa pessoa o aviso só existe
se o telefone tocar. "Joana assinou o contrato", "entrou um pedido no site",
"o link de 24 h venceu sem assinatura".

COMO FUNCIONA. O navegador de cada aparelho ganha um endereço próprio
(`endpoint`) no serviço do fabricante: Google no Android e no Chrome, Apple
no iPhone, Mozilla no Firefox. Mandar um aviso é um POST nesse endereço, com o
texto CIFRADO de ponta a ponta (RFC 8291): o serviço entrega, mas não lê.
A ArtSkala se identifica com um JWT ES256 (RFC 8292, "VAPID").

POR QUE ESCRITO AQUI. O que o padrão pede (ECDH P-256, HKDF-SHA256,
AES-128-GCM e um JWT ES256) já está em `cryptography` e `PyJWT`. O vetor de
teste do próprio RFC está na suíte (core/tests_push.py): se um dia isto parar
de cifrar certo, o teste avisa antes de um celular ficar mudo.

AS CHAVES. Valem PUSH_VAPID_PRIVADA / PUSH_VAPID_PUBLICA da hospedagem, se
existirem. Sem elas, o par nasce sozinho na primeira vez e fica no banco
(`ChavesDoPush`): o recurso funciona sem configurar nada. Trocar a chave
depois não quebra nada: o navegador percebe e se inscreve de novo.

NO IPHONE. A Apple só entrega notificação para site adicionado à Tela de
Início (iOS 16.4+). A tela explica isso em vez de mostrar um botão morto.

NA VERCEL. A função para quando a resposta sai. Por isso os envios rodam em
paralelo, começam assim que o banco confirma a mudança e o middleware espera
por eles (no máximo ESPERA_TOTAL) antes de devolver a resposta.
"""
from __future__ import annotations

import base64
import contextvars
import json
import logging
import os
import threading
import time
from urllib.parse import urlsplit

from django.conf import settings
from django.utils import timezone

log = logging.getLogger(__name__)

#: validade do JWT que identifica a ArtSkala (o padrão recusa acima de 24 h)
VALIDADE_DO_JWT = 12 * 60 * 60
#: um registro só por mensagem: um aviso não chega perto de 4 KB
TAMANHO_DE_REGISTRO = 4096
#: espera por aparelho, e a espera total de uma requisição por todos os envios
ESPERA = 6
ESPERA_TOTAL = 4.0
#: quantas falhas seguidas (sem ser 404/410) até desistir do aparelho
FALHAS_ATE_DESISTIR = 15

#: avisos da equipe que também vão para o celular de quem escolheu "Só o importante"
DA_EQUIPE_IMPORTANTES = {"pagamento", "quitado", "estorno"}
#: o que vibra e reaparece mesmo com a notificação anterior na tela
URGENTES = {"aprovou", "assinou", "contrato_completo", "quitado", "pedido_novo", "ajuste", "recusou"}


# ======================================================================
# base64url sem "=", que é como o padrão inteiro conversa
# ======================================================================
def b64(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).rstrip(b"=").decode("ascii")


def deb64(texto: str) -> bytes:
    texto = (texto or "").strip()
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


# ======================================================================
# AS CHAVES (VAPID)
# ======================================================================
def _bytes_publicos(publica) -> bytes:
    from cryptography.hazmat.primitives import serialization
    return publica.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def _privada_de(texto):
    from cryptography.hazmat.primitives.asymmetric import ec
    return ec.derive_private_key(int.from_bytes(deb64(texto), "big"), ec.SECP256R1())


def gerar_par():
    """(privada, pública) novas, em base64url."""
    from cryptography.hazmat.primitives.asymmetric import ec
    privada = ec.generate_private_key(ec.SECP256R1())
    segredo = privada.private_numbers().private_value.to_bytes(32, "big")
    return b64(segredo), b64(_bytes_publicos(privada.public_key()))


def _par(criar=False):
    """(privada em base64url, pública em base64url) ou ("", "")."""
    privada = (getattr(settings, "PUSH_VAPID_PRIVADA", "") or "").strip()
    if privada:
        publica = (getattr(settings, "PUSH_VAPID_PUBLICA", "") or "").strip()
        try:
            publica = publica or b64(_bytes_publicos(_privada_de(privada).public_key()))
        except Exception:  # noqa: BLE001
            log.exception("PUSH_VAPID_PRIVADA não é uma chave P-256 válida")
            return "", ""
        return privada, publica
    from django.db import IntegrityError

    from .models import ChavesDoPush
    try:
        linha = ChavesDoPush.objects.filter(pk=1).first()
        if linha is None and criar:
            novo_privada, novo_publica = gerar_par()
            try:
                linha, _ = ChavesDoPush.objects.get_or_create(pk=1, defaults={"privada": novo_privada,
                                                                             "publica": novo_publica})
            except IntegrityError:      # outro processo criou ao mesmo tempo: vale a dele
                linha = ChavesDoPush.objects.filter(pk=1).first()
    except Exception:  # noqa: BLE001
        log.exception("Não consegui ler as chaves do aviso no celular")
        return "", ""
    return (linha.privada, linha.publica) if linha else ("", "")


def chave_publica(criar=True) -> str:
    """A chave que o navegador precisa para se inscrever."""
    return _par(criar=criar)[1]


def configurado() -> bool:
    return bool(_par()[0])


def cabecalho_vapid(endpoint: str, par=None) -> dict:
    import jwt
    privada, publica = par or _par()
    if not privada:
        return {}
    partes = urlsplit(endpoint)
    contato = (getattr(settings, "PUSH_CONTATO", "") or "").strip()
    if not contato:
        contato = "mailto:" + (getattr(settings, "EMAIL_CONTATO", "") or "contato@artskala.com.br")
    token = jwt.encode({"aud": f"{partes.scheme}://{partes.netloc}", "exp": int(time.time()) + VALIDADE_DO_JWT,
                        "sub": contato}, _privada_de(privada), algorithm="ES256")
    return {"Authorization": f"vapid t={token}, k={publica}"}


# ======================================================================
# O CORPO CIFRADO (RFC 8291, aes128gcm)
# ======================================================================
def cifrar(mensagem: bytes, p256dh: str, auth: str, efemera=None) -> bytes:
    """Cifra para UM aparelho, com a chave que o navegador dele deu."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF

    bytes_destino = deb64(p256dh)
    destino = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), bytes_destino)
    efemera = efemera or ec.generate_private_key(ec.SECP256R1())
    compartilhado = efemera.exchange(ec.ECDH(), destino)
    bytes_efemera = _bytes_publicos(efemera.public_key())

    # 1) do segredo ECDH e do "auth" do navegador sai a chave-mãe; o rótulo
    #    leva as duas chaves públicas e amarra o pacote a este par
    prk = HKDF(algorithm=hashes.SHA256(), length=32, salt=deb64(auth),
               info=b"WebPush: info\x00" + bytes_destino + bytes_efemera).derive(compartilhado)
    # 2) dela saem a chave do conteúdo e o nonce, cada um com seu rótulo
    sal = os.urandom(16)
    chave = HKDF(algorithm=hashes.SHA256(), length=16, salt=sal, info=b"Content-Encoding: aes128gcm\x00").derive(prk)
    nonce = HKDF(algorithm=hashes.SHA256(), length=12, salt=sal, info=b"Content-Encoding: nonce\x00").derive(prk)
    # 0x02 = "último registro"; sem ele o navegador descarta em silêncio
    corpo = AESGCM(chave).encrypt(nonce, mensagem + b"\x02", None)
    cabecalho = sal + TAMANHO_DE_REGISTRO.to_bytes(4, "big") + bytes([len(bytes_efemera)]) + bytes_efemera
    return cabecalho + corpo


# ======================================================================
# O ENVIO
# ======================================================================
class InscricaoMorta(Exception):
    """O navegador do outro lado não existe mais (app desinstalado, dados
    limpos, telefone trocado): quem chama apaga a inscrição."""


def enviar(endpoint: str, p256dh: str, auth: str, dados: dict, *, urgente=False, par=None) -> bool:
    """Entrega um aviso a um aparelho. Devolve se saiu. Nunca levanta por
    falha de rede (só InscricaoMorta, para a inscrição ser apagada).
    `par` = as chaves já lidas (as threads de envio não tocam no banco)."""
    import requests
    par = par or _par()
    if not par[0]:
        return False
    corpo = cifrar(json.dumps(dados, ensure_ascii=False).encode("utf-8"), p256dh, auth)
    cabecalhos = {
        "Content-Encoding": "aes128gcm",
        "Content-Type": "application/octet-stream",
        # "high" atravessa a economia de bateria: só para decisão do cliente
        "Urgency": "high" if urgente else "normal",
        # se o aparelho estiver desligado, o serviço guarda por 12 h
        "TTL": "43200",
    }
    cabecalhos.update(cabecalho_vapid(endpoint, par))
    try:
        resposta = requests.post(endpoint, data=corpo, headers=cabecalhos, timeout=ESPERA)
    except requests.RequestException:
        log.warning("Aviso no celular não saiu (rede) para %s", endpoint[:60])
        return False
    if resposta.status_code in (404, 410):
        raise InscricaoMorta(endpoint)
    if resposta.status_code >= 400:
        log.warning("Aviso no celular recusado (%s) por %s: %s", resposta.status_code, endpoint[:60],
                    resposta.text[:200])
        return False
    return True


def endpoint_aceito(endpoint: str) -> bool:
    """Só https, e nunca para dentro da nossa própria rede (o servidor faz o POST)."""
    partes = urlsplit(endpoint or "")
    if partes.scheme != "https" or not partes.hostname:
        return False
    host = partes.hostname.lower()
    if host in ("localhost",) or host.endswith((".local", ".internal", ".localhost")):
        return False
    import ipaddress
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return "." in host
    return ip.is_global


# ======================================================================
# QUEM RECEBE O QUÊ (chamado pelo diário de bordo)
# ======================================================================
def vai_para_o_celular(aviso, nivel_do_aparelho="importante") -> bool:
    if aviso.origem in ("cliente", "sistema"):
        return True
    if nivel_do_aparelho == "tudo":
        return True
    return aviso.tipo in DA_EQUIPE_IMPORTANTES


def conteudo(aviso) -> dict:
    from django.templatetags.static import static
    titulo = aviso.titulo
    corpo = aviso.texto or ""
    return {
        "titulo": titulo,
        "corpo": corpo,
        "url": aviso.url or "",
        # mesma marca = a notificação nova substitui a anterior do mesmo orçamento
        "marca": f"orc-{aviso.orcamento_id}" if aviso.orcamento_id else f"ak-{aviso.tipo}",
        "urgente": aviso.tipo in URGENTES,
        "icone": static("images/icone-192.png"),
        "nivel": aviso.nivel,
        "id": aviso.pk,
    }


def destinatarios(aviso):
    """As inscrições de quem pode ver a seção do aviso (menos quem fez)."""
    from .equipe import pode
    from .models import InscricaoPush
    inscricoes = (InscricaoPush.objects.select_related("usuario")
                  .filter(usuario__is_active=True)
                  .exclude(usuario_id=aviso.por_id or 0))
    saida = []
    for i in inscricoes:
        if not pode(i.usuario, aviso.secao):
            continue
        if not vai_para_o_celular(aviso, i.nivel):
            continue
        saida.append(i)
    return saida


# ---------------------------------------------------------- em paralelo
#: os envios em andamento nesta requisição (o middleware espera por eles)
_pendentes: contextvars.ContextVar = contextvars.ContextVar("ak_push_pendentes", default=None)


def comecar_requisicao():
    return _pendentes.set([])


def terminar_requisicao(marca):
    try:
        concluir_pendentes()
    finally:
        _pendentes.reset(marca)


def concluir_pendentes(prazo=ESPERA_TOTAL):
    """Espera os envios desta requisição (até `prazo` segundos ao todo) e
    anota o resultado: aparelho morto sai da lista, o que saiu ganha a hora."""
    lista = _pendentes.get()
    if not lista:
        return
    pacotes = list(lista)
    lista.clear()
    limite = time.monotonic() + prazo
    for pacote in pacotes:
        _fechar(pacote, max(0.05, limite - time.monotonic()))


def _fechar(pacote, espera):
    from django.db.models import F

    from .models import InscricaoPush
    threads, resultados = pacote
    for t in threads:
        t.join(max(0.0, espera))
    try:
        mortas = [pk for pk, r in resultados.items() if r == "morta"]
        ok = [pk for pk, r in resultados.items() if r == "ok"]
        falhou = [pk for pk, r in resultados.items() if r == "falhou"]
        if mortas:
            InscricaoPush.objects.filter(pk__in=mortas).delete()
        if ok:
            InscricaoPush.objects.filter(pk__in=ok).update(ultimo_envio=timezone.now(), falhas=0)
        if falhou:
            InscricaoPush.objects.filter(pk__in=falhou).update(falhas=F("falhas") + 1)
            InscricaoPush.objects.filter(pk__in=falhou, falhas__gte=FALHAS_ATE_DESISTIR).delete()
    except Exception:  # noqa: BLE001
        log.exception("Aviso no celular: não consegui anotar o resultado")


def _um(inscricao, dados, urgente, par, resultados):
    try:
        resultados[inscricao.pk] = "ok" if enviar(inscricao.endpoint, inscricao.p256dh, inscricao.auth, dados,
                                                  urgente=urgente, par=par) else "falhou"
    except InscricaoMorta:
        resultados[inscricao.pk] = "morta"
    except Exception:  # noqa: BLE001
        log.exception("Aviso no celular: erro ao enviar")
        resultados[inscricao.pk] = "falhou"


def _em_paralelo(alvos, dados):
    par = _par()
    if not par[0]:
        return 0
    resultados = {}
    urgente = bool(dados.get("urgente"))
    threads = [threading.Thread(target=_um, args=(i, dados, urgente, par, resultados), daemon=True)
               for i in alvos]
    for t in threads:
        t.start()
    lista = _pendentes.get()
    if lista is None:
        _fechar((threads, resultados), ESPERA_TOTAL)
    else:
        lista.append((threads, resultados))
    return len(threads)


def disparar(aviso, alvos=None):
    """Manda o aviso para os aparelhos (em paralelo). Dentro de uma
    requisição, quem espera é o middleware; fora (comando, varredura), espera
    aqui mesmo."""
    try:
        alvos = destinatarios(aviso) if alvos is None else alvos
        if not alvos or not configurado():
            return 0
        return _em_paralelo(alvos, conteudo(aviso))
    except Exception:  # noqa: BLE001
        log.exception("Aviso no celular: %s", getattr(aviso, "tipo", "?"))
        return 0


def testar(usuario):
    """O botão "Testar": um aviso para todos os aparelhos desta pessoa."""
    from django.templatetags.static import static
    from django.urls import reverse

    from .models import InscricaoPush
    alvos = list(InscricaoPush.objects.filter(usuario=usuario))
    if not alvos or not configurado():
        return 0
    return _em_paralelo(alvos, {
        "titulo": "ArtSkala · aviso de teste",
        "corpo": "Funcionou! É assim que o celular avisa quando o cliente abrir, ler ou assinar.",
        "url": reverse("gestao_diario"), "marca": "ak-teste", "urgente": True, "teste": True,
        "icone": static("images/icone-192.png"), "nivel": "sucesso",
    })


def ao_confirmar(aviso):
    """Chamado pelo diário de bordo: o envio sai depois que o banco confirma
    (um aviso de algo que foi desfeito não pode tocar no celular)."""
    from django.db import transaction
    try:
        from .models import InscricaoPush
        if not InscricaoPush.objects.exists():
            return
    except Exception:  # noqa: BLE001
        return
    transaction.on_commit(lambda: disparar(aviso))

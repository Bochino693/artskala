"""A assinatura de quem assina pela ArtSkala, aplicada no lado da empresa dos
contratos que o cliente JÁ assinou.

COMO FUNCIONA
  * Em Gestão > Dados do contrato, a foto da assinatura (caneta escura em
    papel branco) é enviada. O servidor tira o papel e deixa só o traço em
    PNG transparente (`tratar`); a tela mostra antes de salvar.
  * O PNG fica no banco (`AssinaturaRepresentante`), NUNCA no repositório,
    em static ou em endereço público: só sai DENTRO de um contrato (um
    `data:` na página), para quem pode abrir aquele contrato.
  * É desenhada NA HORA DE MOSTRAR, só em contrato já assinado pelo cliente,
    inclusive os assinados antes de a foto existir. O retrato, o hash e o
    traço do cliente não mudam: nada é regravado. Por isso a folha diz
    "Assinatura do representante aplicada pela ArtSkala".

A FOTO É DADO NÃO CONFIÁVEL: o tipo é conferido abrindo o arquivo (JPEG,
PNG ou WebP de verdade; SVG, PDF, HTML disfarçado e o resto são recusados),
há teto de tamanho e de pontos, e o que se guarda é sempre o PNG gerado aqui.
"""
from __future__ import annotations

import base64
import hashlib
import io

TETO_DO_ENVIO = 6 * 1024 * 1024
TETO_DE_PIXELS = 40_000_000
MINIMO = (120, 60)
FORMATOS = {"JPEG", "PNG", "WEBP", "MPO"}
LARGURA_DE_TRABALHO = 1600
SAIDA_MAXIMA = (900, 380)
TETO_DO_PNG = 400 * 1024
INICIO_DO_TRACO = 30
TRACO_CHEIO = 78
NOTA = "Assinatura do representante aplicada pela ArtSkala"


class ImagemRecusada(Exception):
    pass


def _abrir(dados: bytes):
    from PIL import Image, ImageOps, UnidentifiedImageError

    if not dados:
        raise ImagemRecusada("Escolha a foto da assinatura (JPEG, PNG ou WebP).")
    if len(dados) > TETO_DO_ENVIO:
        raise ImagemRecusada("A foto é grande demais (limite de 6 MB). Tire outra ou reduza o tamanho.")
    try:
        with Image.open(io.BytesIO(dados)) as conferencia:
            formato = (conferencia.format or "").upper()
            largura, altura = conferencia.size
            if formato not in FORMATOS:
                raise ImagemRecusada("Envie a assinatura em JPEG, PNG ou WebP. Outros tipos de arquivo não são aceitos.")
            if getattr(conferencia, "is_animated", False) and getattr(conferencia, "n_frames", 1) > 1:
                raise ImagemRecusada("Envie uma foto parada da assinatura.")
            if largura * altura > TETO_DE_PIXELS or max(largura, altura) > 12000:
                raise ImagemRecusada("A foto tem pontos demais. Tire outra com a câmera normal do celular.")
            if largura < MINIMO[0] or altura < MINIMO[1]:
                raise ImagemRecusada("A foto é pequena demais para ler o traço. Tire outra mais de perto.")
            conferencia.verify()
        imagem = Image.open(io.BytesIO(dados))
        imagem.load()
        imagem = ImageOps.exif_transpose(imagem)
    except ImagemRecusada:
        raise
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise ImagemRecusada("Não consegui abrir este arquivo como imagem. Envie a foto em JPEG, PNG ou WebP.")
    if imagem.mode in ("RGBA", "LA", "P"):
        imagem = imagem.convert("RGBA")
        papel = Image.new("RGBA", imagem.size, (255, 255, 255, 255))
        papel.alpha_composite(imagem)
        imagem = papel
    return imagem.convert("RGB")


def tratar(dados: bytes) -> tuple[bytes, int, int]:
    """Foto -> (PNG transparente só com o traço, largura, altura).

    O traço é o que fica MAIS ESCURO QUE O PAPEL EM VOLTA: o papel de cada
    região é estimado apagando o traço (o mais claro da vizinhança, borrado),
    e a diferença vira a opacidade. Assim sombra e papel amarelado somem.
    """
    from PIL import Image, ImageChops, ImageFilter, ImageStat

    foto = _abrir(dados)
    if foto.width > LARGURA_DE_TRABALHO:
        foto = foto.resize((LARGURA_DE_TRABALHO, max(round(foto.height * LARGURA_DE_TRABALHO / foto.width), 1)),
                           Image.LANCZOS)
    largura, altura = foto.size
    pequena = foto.resize((max(largura // 8, 16), max(altura // 8, 16)), Image.BILINEAR)
    papel = pequena.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(6)).resize((largura, altura), Image.BILINEAR)
    if ImageStat.Stat(papel.convert("L")).mean[0] < 120:
        raise ImagemRecusada("A foto está escura demais. Assine num papel branco, num lugar claro, e fotografe de novo.")
    diferenca = ImageChops.subtract(papel, foto)
    r, g, b = diferenca.split()
    escuro = ImageChops.lighter(ImageChops.lighter(r, g), b)
    faixa = max(TRACO_CHEIO - INICIO_DO_TRACO, 1)
    opacidade = escuro.point([0 if v <= INICIO_DO_TRACO else min(round((v - INICIO_DO_TRACO) * 255 / faixa), 255)
                              for v in range(256)]).filter(ImageFilter.MedianFilter(3))
    cheio = opacidade.point([255 if v >= 200 else 0 for v in range(256)])
    pontos = ImageStat.Stat(cheio).sum[0] / 255
    total = largura * altura
    if pontos < max(total * 0.0004, 60):
        raise ImagemRecusada("Não achei o traço da assinatura nesta foto. Assine com caneta escura num papel branco "
                             "e fotografe de perto.")
    if pontos > total * 0.30:
        raise ImagemRecusada("A foto não parece uma assinatura em papel claro. Fotografe só a assinatura, num papel branco.")
    caixa = opacidade.point([255 if v >= 48 else 0 for v in range(256)]).getbbox()
    if caixa is None:
        raise ImagemRecusada("Não achei o traço da assinatura nesta foto.")
    media = ImageStat.Stat(foto, cheio).mean
    cor = tuple(max(min(round(c * 0.92), 255), 0) for c in media[:3])
    margem = max(round(min(largura, altura) * 0.015), 4)
    caixa = (max(caixa[0] - margem, 0), max(caixa[1] - margem, 0), min(caixa[2] + margem, largura),
             min(caixa[3] + margem, altura))
    opacidade = opacidade.crop(caixa)
    if opacidade.width < 40 or opacidade.height < 16:
        raise ImagemRecusada("O traço achado é pequeno demais. Fotografe a assinatura mais de perto.")
    escala = min(SAIDA_MAXIMA[0] / opacidade.width, SAIDA_MAXIMA[1] / opacidade.height, 1)
    while True:
        tamanho = (max(round(opacidade.width * escala), 1), max(round(opacidade.height * escala), 1))
        alfa = opacidade.resize(tamanho, Image.LANCZOS) if escala < 1 else opacidade
        traco = Image.new("RGBA", tamanho, cor + (0,))
        traco.putalpha(alfa)
        memoria = io.BytesIO()
        traco.save(memoria, format="PNG", optimize=True)
        saida = memoria.getvalue()
        if len(saida) <= TETO_DO_PNG or escala < 0.2:
            break
        escala *= 0.8
    if len(saida) > TETO_DO_PNG:
        raise ImagemRecusada("A assinatura tratada ficou grande demais. Fotografe só a assinatura.")
    return saida, traco.width, traco.height


def data_url(png) -> str:
    return "data:image/png;base64," + base64.b64encode(bytes(png)).decode("ascii") if png else ""


def atual():
    from .models import AssinaturaRepresentante
    return AssinaturaRepresentante.objects.order_by("id").first()


def imagem_atual() -> str:
    from .models import AssinaturaRepresentante
    png = AssinaturaRepresentante.objects.order_by("id").values_list("png", flat=True).first()
    return data_url(png) if png else ""


def para_o_documento(documento) -> str:
    """A imagem que entra no lado da empresa DESTE contrato: só se o cliente já assinou."""
    if documento is None or not getattr(documento, "assinado", False):
        return ""
    return imagem_atual()


def salvar(dados: bytes, usuario=None):
    from django.db import transaction
    from .models import AssinaturaRepresentante
    png, largura, altura = tratar(dados)
    with transaction.atomic():
        AssinaturaRepresentante.objects.all().delete()
        return AssinaturaRepresentante.objects.create(
            png=png, largura=largura, altura=altura, sha256=hashlib.sha256(png).hexdigest(),
            enviada_por=usuario if getattr(usuario, "is_authenticated", False) else None)


def remover() -> bool:
    from .models import AssinaturaRepresentante
    apagadas, _ = AssinaturaRepresentante.objects.all().delete()
    return bool(apagadas)

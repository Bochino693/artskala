"""Endereço dos arquivos estáticos com a "versão" do conteúdo (?v=<hash>).

{% estatico 'gestao/app/interno.css' %} -> /static/gestao/app/interno.css?v=3f2a9c1b0e

O hash muda quando o arquivo muda: o navegador baixa de novo na hora certa,
sem ninguém precisar lembrar de trocar o "?v=" à mão. Os arquivos de
gestao/app/ são servidos com cache de um ano (WHITENOISE_IMMUTABLE_FILE_TEST
em settings.py): só podem ser referenciados por aqui.
"""
from functools import lru_cache
import hashlib

from django.contrib.staticfiles import finders
from django.templatetags.static import static


@lru_cache(maxsize=256)
def _versao(caminho: str) -> str:
    achado = finders.find(caminho)
    if not achado:
        from django.conf import settings
        import os
        achado = os.path.join(settings.STATIC_ROOT, caminho)
        if not os.path.exists(achado):
            return ""
    with open(achado, "rb") as arquivo:
        return hashlib.sha1(arquivo.read()).hexdigest()[:10]


def url_estatica(caminho: str) -> str:
    versao = _versao(caminho)
    return static(caminho) + (f"?v={versao}" if versao else "")

"""O pacote da gestão: um CSS e um JS só (gestao/app/interno.css e .js).

Menos pedidos ao abrir cada tela e cache de um ano (os arquivos de
gestao/app/ são "imutáveis" para o WhiteNoise: o endereço muda com o hash do
conteúdo, ver core/estaticos.py). Quem muda um CSS/JS da gestão roda:

    python manage.py montar_interno

O teste core.tests_velocidade falha se o pacote estiver desatualizado. Com
DEBUG (no computador) as telas usam os arquivos separados, para editar e ver.
"""
import hashlib
import re
from pathlib import Path

PASTA = Path(__file__).resolve().parent / "static" / "gestao"
CSS = ["base.css", "modern.css", "sistema.css", "comercial.css", "app.css"]
JS = ["sistema.js", "envio-fotos.js", "app.js", "orcamento-editor.js", "endereco.js", "cliente-escolha.js",
      "diario.js", "aparelho.js"]
SAIDA_CSS = PASTA / "app" / "interno.css"
SAIDA_JS = PASTA / "app" / "interno.js"


def _versao(nome):
    return hashlib.sha1((PASTA / "app" / nome).read_bytes()).hexdigest()[:10]


def _minificar_css(texto: str) -> str:
    texto = re.sub(r"/\*.*?\*/", "", texto, flags=re.S)
    texto = re.sub(r"\s+", " ", texto)
    texto = re.sub(r"\s*([{};])\s*", r"\1", texto)
    texto = re.sub(r";}", "}", texto)
    return texto.strip()


def montar_css() -> str:
    partes = []
    for nome in CSS:
        texto = (PASTA / nome).read_text(encoding="utf-8")
        # no pacote (que mora em gestao/app/) o caminho das imagens muda e ganha a versão
        texto = re.sub(r'url\("app/([\w.-]+)"\)', lambda m: f'url("{m.group(1)}?v={_versao(m.group(1))}")', texto)
        partes.append(_minificar_css(texto))
    return "/* ArtSkala · Gestão — pacote gerado por `python manage.py montar_interno`. Não edite: edite os arquivos de gestao/. */\n" + "\n".join(partes) + "\n"


def montar_js() -> str:
    partes = ["/* ArtSkala · Gestão — pacote gerado por `python manage.py montar_interno`. Não edite: edite os arquivos de gestao/. */"]
    for nome in JS:
        partes.append(f"/* ---- {nome} ---- */\n" + (PASTA / nome).read_text(encoding="utf-8").strip() + "\n;")
    return "\n".join(partes) + "\n"


def gravar():
    SAIDA_CSS.write_text(montar_css(), encoding="utf-8")
    SAIDA_JS.write_text(montar_js(), encoding="utf-8")
    return SAIDA_CSS.stat().st_size, SAIDA_JS.stat().st_size


def atualizado() -> bool:
    return (SAIDA_CSS.exists() and SAIDA_JS.exists()
            and SAIDA_CSS.read_text(encoding="utf-8") == montar_css()
            and SAIDA_JS.read_text(encoding="utf-8") == montar_js())

"""Contrato, assinatura no celular, tela Assinaturas, Dados do contrato e assinatura do representante.

Só dados sintéticos: CPF/CNPJ gerados pelo cálculo dos dígitos, empresa
fictícia e assinaturas desenhadas aqui em código.
"""
import base64
import io
import re
from datetime import date, timedelta
from decimal import Decimal
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from . import documento_assinatura as svc
from .models import Cliente, DadosContrato, DocumentoAssinatura, ItemOrcamento, Orcamento
from .tests_clientes import gerar_cnpj, gerar_cpf

CPF = gerar_cpf("555666777")
CNPJ_EMPRESA = gerar_cnpj("998887770001")


def traco_png(largura=600, altura=200):
    """Um rabisco em PNG transparente, como o quadro do celular manda."""
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (largura, altura), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.line([(40, 150), (120, 60), (200, 140), (300, 50), (420, 150), (540, 70)], fill=(20, 33, 61, 255), width=6)
    saida = io.BytesIO()
    img.save(saida, format="PNG")
    return "data:image/png;base64," + base64.b64encode(saida.getvalue()).decode()


def foto_de_assinatura(formato="JPEG"):
    """Foto sintética: caneta azul-escura em papel levemente cinza, com sombra."""
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (900, 500), (236, 234, 228))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 380, 900, 500], fill=(222, 220, 214))
    d.line([(120, 300), (220, 160), (330, 290), (450, 150), (600, 300), (760, 170)], fill=(25, 35, 90), width=9)
    saida = io.BytesIO()
    img.save(saida, format=formato)
    return saida.getvalue()


class BaseContrato(TestCase):
    def setUp(self):
        cache.clear()
        self.gestor = get_user_model().objects.create_superuser("gestor", "g@exemplo.test", "senha-forte-123")
        self.client.force_login(self.gestor)
        self.cliente = Cliente.objects.create(nome="Maria Exemplo Souza", documento=CPF, telefone="11900007777",
                                              endereco="Rua Teste", numero="10", cidade="Cidade Exemplo", uf="SP")
        self.o = Orcamento.objects.create(
            usuario=self.gestor, titulo="Letreiro iluminado", status="APROVADO", cliente=self.cliente,
            cliente_nome="Maria Exemplo Souza", cliente_documento=CPF, cliente_telefone="(11) 90000-7777",
            prazo_execucao="20 dias úteis", forma_pagamento="PIX", data_validade=date.today() + timedelta(days=5),
            endereco="Av. Fictícia", numero="500", cidade="Cidade Exemplo", uf="SP")
        ItemOrcamento.objects.create(orcamento=self.o, descricao="Letra caixa em ACM com LED", quantidade=1,
                                     valor_unitario=Decimal("3850.00"), custo_unitario=Decimal("1234.56"))

    def preencher_empresa(self, **extra):
        dados = DadosContrato.atual()
        dados.razao_social = "Empresa Fictícia de Testes Ltda"
        dados.nome_fantasia = "Fictícia"
        dados.cnpj = CNPJ_EMPRESA
        dados.cidade_foro = "Cidade Exemplo"
        dados.uf_foro = "SP"
        for k, v in extra.items():
            setattr(dados, k, v)
        dados.save()
        return dados

    def gerar(self):
        self.preencher_empresa()
        r = self.client.post(f"/interno/orcamentos/{self.o.pk}/contrato/")
        self.assertEqual(r.status_code, 302)
        return DocumentoAssinatura.objects.get(orcamento=self.o, situacao="aguardando")

    def link(self, documento):
        r = self.client.post(f"/interno/contratos/{documento.pk}/link/")
        self.assertTrue(r.json()["ok"], r.content)
        return r.json()["link"].split("testserver", 1)[1]


class GerarContratoTests(BaseContrato):
    def test_sem_dados_da_empresa_o_contrato_sai_com_os_dados_publicos(self):
        """Como na Lazer & Sport: nada do cadastro da empresa trava o contrato."""
        self.assertEqual(DadosContrato.atual().razao_social, "")
        pagina = self.client.get(f"/interno/orcamentos/{self.o.pk}/")
        self.assertNotContains(pagina, "O contrato ainda não sai")
        self.assertContains(pagina, "Dados do contrato em branco")         # aviso, não trava
        self.client.post(f"/interno/orcamentos/{self.o.pk}/contrato/")
        doc = DocumentoAssinatura.objects.get(orcamento=self.o)
        self.assertIn("ArtSkala", str(doc.conteudo["contratada"]))
        self.assertIn("Comarca de São Paulo/SP", str(doc.conteudo))
        tela = self.client.get("/interno/dados-do-contrato/")
        self.assertNotContains(tela, "O contrato ainda não sai")
        self.assertContains(tela, "nada aqui trava o contrato")
        r = self.client.post("/interno/dados-do-contrato/", {"razao_social": "X Ltda", "cnpj": "11.111.111/1111-11",
                                                              "cidade_foro": "Y", "garantia_meses": "12", "multa_percentual": "20"})
        self.assertContains(r, "CNPJ inválido", status_code=400)
        r = self.client.post("/interno/dados-do-contrato/", {
            "razao_social": "Empresa Fictícia de Testes Ltda", "cnpj": CNPJ_EMPRESA, "cidade_foro": "Cidade Exemplo",
            "uf_foro": "sp", "garantia_meses": "6", "multa_percentual": "15"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(DadosContrato.atual().uf_foro, "SP")

    def test_so_orcamento_aprovado(self):
        self.preencher_empresa()
        self.o.status = "ENVIADO"
        self.o.save()
        self.client.post(f"/interno/orcamentos/{self.o.pk}/contrato/")
        self.assertFalse(DocumentoAssinatura.objects.exists())
        self.assertContains(self.client.get(f"/interno/orcamentos/{self.o.pk}/"), "sai sozinho quando a proposta é <b>aprovada</b>")

    def test_retrato_congelado_com_clausulas(self):
        doc = self.gerar()
        c = doc.conteudo
        self.assertEqual(c["titulo"], "CONTRATO DE PRESTAÇÃO DE SERVIÇOS DE FABRICAÇÃO E INSTALAÇÃO DE COMUNICAÇÃO VISUAL")
        self.assertEqual(doc.hash_conteudo, svc.hash_do_retrato(c))
        texto = " ".join(cl["texto"] + " ".join(p["texto"] for p in cl["paragrafos"])
                         for s in c["secoes"] for cl in s["clausulas"])
        for trecho in ("R$ 3.850,00 (três mil oitocentos e cinquenta reais)", "20 dias úteis", "aprovação da arte",
                       "alvarás", "energia elétrica", "12 (doze) meses", "intempéries extremas", "terceiros",
                       "desgaste natural", "20% (vinte por cento)", "juros de 1%", "rescindido",
                       "Comarca de Cidade Exemplo/SP", "Pix"):
            self.assertIn(trecho, texto)
        self.assertNotIn("1.234,56", str(c))                       # custo fica de fora
        # mudar o orçamento não muda o contrato, e o cartão avisa
        ItemOrcamento.objects.filter(orcamento=self.o).update(valor_unitario=Decimal("9999"))
        doc.refresh_from_db()
        self.assertEqual(doc.hash_conteudo, svc.hash_do_retrato(doc.conteudo))
        self.assertContains(self.client.get(f"/interno/orcamentos/{self.o.pk}/"), "mudou depois que o contrato")

    def test_por_extenso(self):
        from .contrato import numero_por_extenso, reais_por_extenso
        self.assertEqual(numero_por_extenso(1500), "mil e quinhentos")
        self.assertEqual(reais_por_extenso(Decimal("1.50")), "um real e cinquenta centavos")
        self.assertEqual(reais_por_extenso(2_000_000), "dois milhões de reais")


class AssinarTests(BaseContrato):
    def test_fluxo_completo(self):
        doc = self.gerar()
        url = self.link(doc)
        self.client.logout()
        pagina = self.client.get(url)
        self.assertEqual(pagina.status_code, 200)
        self.assertContains(pagina, "Letra caixa em ACM com LED")
        self.assertNotContains(pagina, CPF)
        self.assertNotContains(pagina, f"{CPF[:3]}.{CPF[3:6]}.{CPF[6:9]}")
        self.assertContains(pagina, f"{CPF[:3]}.***.***-{CPF[-2:]}")
        self.assertNotRegex(pagina.content.decode(), r"\d{1,2}:\d{2}:\d{2}")   # sem relógio na tela
        self.assertEqual(pagina["Cache-Control"], "no-store")
        h = {"HTTP_ACCEPT": "application/json"}
        base = {"nome": "Maria Exemplo Souza", "documento": CPF, "concordo": "1", "assinatura": traco_png()}
        r = self.client.post(url, {**base, "documento": gerar_cpf("123123123")}, **h)
        self.assertEqual((r.status_code, r.json()["campo"]), (400, "documento"))
        r = self.client.post(url, {**base, "nome": "Outra Pessoa"}, **h)
        self.assertEqual(r.json()["campo"], "nome")
        r = self.client.post(url, {**base, "concordo": ""}, **h)
        self.assertEqual(r.json()["campo"], "concordo")
        r = self.client.post(url, {**base, "assinatura": traco_png().replace("image/png", "image/svg+xml")}, **h)
        self.assertEqual(r.json()["campo"], "assinatura")
        from PIL import Image
        vazio = io.BytesIO()
        Image.new("RGBA", (400, 150), (0, 0, 0, 0)).save(vazio, format="PNG")
        r = self.client.post(url, {**base, "assinatura": "data:image/png;base64," + base64.b64encode(vazio.getvalue()).decode()}, **h)
        self.assertIn("em branco", r.json()["msg"])
        r = self.client.post(url, base, HTTP_USER_AGENT="Mozilla/5.0 (Linux; Android 14) Mobile", REMOTE_ADDR="198.51.100.7", **h)
        self.assertTrue(r.json()["ok"])
        doc.refresh_from_db()
        self.assertTrue(doc.assinado)
        self.assertEqual((doc.assinante_documento, str(doc.assinatura_ip)), (CPF, "198.51.100.7"))
        self.assertEqual(doc.hash_assinado, doc.hash_conteudo)
        comprovante = self.client.get(r.json()["destino"])
        self.assertContains(comprovante, "Pronto! Contrato assinado.")
        self.assertContains(comprovante, "Registro da assinatura eletrônica")
        self.assertNotContains(comprovante, CPF)
        # o link volta como comprovante; não assina de novo
        self.assertEqual(self.client.get(url).status_code, 302)
        r = self.client.post(url, base, **h)
        self.assertEqual(r.status_code, 409)
        tipos = [e["tipo"] for e in DocumentoAssinatura.objects.get(pk=doc.pk).diario]
        self.assertEqual(tipos[0], "gerado")
        self.assertIn("aberto", tipos)
        self.assertIn("recusa", tipos)
        self.assertEqual(tipos[-1], "assinado")
        # a via do interno mostra o CPF inteiro
        self.client.force_login(self.gestor)
        via = self.client.get(f"/interno/contratos/{doc.pk}/")
        self.assertContains(via, f"{CPF[:3]}.{CPF[3:6]}.{CPF[6:9]}-{CPF[9:]}")
        self.assertContains(self.client.get(f"/interno/orcamentos/{self.o.pk}/"), "Enviar a via por WhatsApp")

    def test_links_que_nao_valem(self):
        doc = self.gerar()
        url = self.link(doc)
        token = url.rstrip("/").rsplit("/", 1)[1]
        self.client.logout()
        # fabricado, cortado, ou com o id de outro documento
        self.assertEqual(self.client.get("/contrato/assinar/1.abcdef0123456789.abc.def/").status_code, 404)
        self.assertEqual(self.client.get(url[:-6] + "/").status_code, 404)
        outro = token.replace(f"{doc.pk}.", f"{doc.pk + 1}.", 1)
        self.assertEqual(self.client.get(f"/contrato/assinar/{outro}/").status_code, 404)
        # comprovante de contrato não assinado ou código chutado
        self.assertEqual(self.client.get(f"/contrato/assinado/{doc.codigo_publico}/").status_code, 404)
        # vencido (25 horas depois)
        agora = __import__("time").time()
        with mock.patch("django.core.signing.time.time", return_value=agora + 25 * 3600):
            self.assertEqual(self.client.get(url).status_code, 410)
        # suspenso: a proposta deixou de estar aprovada
        Orcamento.objects.filter(pk=self.o.pk).update(status="ENVIADO")
        self.assertContains(self.client.get(url), "Contrato suspenso", status_code=410)
        Orcamento.objects.filter(pk=self.o.pk).update(status="APROVADO")
        # gerar de novo mata o link velho
        self.client.force_login(self.gestor)
        self.client.post(f"/interno/orcamentos/{self.o.pk}/contrato/")
        self.client.logout()
        self.assertContains(self.client.get(url), "Este link foi trocado", status_code=410)
        self.assertEqual(DocumentoAssinatura.objects.filter(orcamento=self.o).count(), 2)

    def test_empresa_assina_pelo_cnpj(self):
        cnpj = gerar_cnpj("445556660001")
        Orcamento.objects.filter(pk=self.o.pk).update(cliente_nome="Loja Exemplo Ltda", cliente_documento=cnpj)
        self.o.refresh_from_db()
        doc = self.gerar()
        url = self.link(doc)
        self.client.logout()
        r = self.client.post(url, {"nome": "José Representante", "documento": cnpj, "concordo": "1",
                                   "assinatura": traco_png()}, HTTP_ACCEPT="application/json")
        self.assertTrue(r.json()["ok"])


class RepresentanteTests(BaseContrato):
    url = "/interno/dados-do-contrato/assinatura/"

    def enviar(self, conteudo, nome="assinatura.jpg", acao="previa", tipo="image/jpeg"):
        return self.client.post(self.url, {"acao": acao, "arquivo": SimpleUploadedFile(nome, conteudo, content_type=tipo)})

    def test_recusa_arquivo_disfarcado(self):
        svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
        self.assertEqual(self.enviar(svg, "a.svg", tipo="image/svg+xml").status_code, 400)
        self.assertEqual(self.enviar(b"%PDF-1.4\n1 0 obj\n", "a.pdf").status_code, 400)
        r = self.enviar(b"<html><body>oi</body></html>", "foto.jpg")
        self.assertEqual(r.status_code, 400)
        self.assertIn("JPEG, PNG ou WebP", r.json()["erro"])
        self.assertEqual(self.enviar(b"0" * (6 * 1024 * 1024 + 10)).status_code, 400)
        from PIL import Image
        gif = io.BytesIO()
        Image.new("RGB", (300, 200), (255, 255, 255)).save(gif, format="GIF")
        self.assertEqual(self.enviar(gif.getvalue(), "a.gif").status_code, 400)
        branco = io.BytesIO()
        Image.new("RGB", (600, 300), (250, 250, 250)).save(branco, format="JPEG")
        self.assertIn("traço", self.enviar(branco.getvalue()).json()["erro"])

    def test_trata_salva_e_aplica_so_depois_de_assinar(self):
        from PIL import Image
        r = self.enviar(foto_de_assinatura())
        self.assertTrue(r.json()["ok"])
        png = base64.b64decode(r.json()["imagem"].split(",", 1)[1])
        imagem = Image.open(io.BytesIO(png))
        self.assertEqual((imagem.format, imagem.mode), ("PNG", "RGBA"))
        self.assertEqual(imagem.getpixel((2, 2))[3], 0)                 # papel virou transparente
        from .models import AssinaturaRepresentante
        self.assertFalse(AssinaturaRepresentante.objects.exists())     # prévia não grava
        self.assertTrue(self.enviar(foto_de_assinatura("PNG"), "a.png", acao="salvar", tipo="image/png").json()["ok"])
        self.assertEqual(AssinaturaRepresentante.objects.count(), 1)

        doc = self.gerar()
        url = self.link(doc)
        via = self.client.get(f"/interno/contratos/{doc.pk}/")
        self.assertNotContains(via, "aplicada pela ArtSkala")          # cliente ainda não assinou
        self.client.logout()
        self.assertNotContains(self.client.get(url), "aplicada pela ArtSkala")
        hash_antes = doc.hash_conteudo
        r = self.client.post(url, {"nome": "Maria Exemplo Souza", "documento": CPF, "concordo": "1",
                                   "assinatura": traco_png()}, HTTP_ACCEPT="application/json")
        comprovante = self.client.get(r.json()["destino"])
        self.assertContains(comprovante, "Assinatura do representante aplicada pela ArtSkala")
        doc.refresh_from_db()
        self.assertEqual((doc.hash_conteudo, doc.hash_assinado), (hash_antes, hash_antes))
        self.client.force_login(self.gestor)
        self.assertTrue(self.client.post(self.url, {"acao": "remover"}).json()["ok"])
        self.client.logout()
        self.assertNotContains(self.client.get(r.json()["destino"]), "aplicada pela ArtSkala")


class TelasTests(BaseContrato):
    def test_assinaturas_filtros_e_cliente(self):
        doc = self.gerar()
        outro = Cliente.objects.create(nome="Cliente Sem Contrato")
        tela = self.client.get("/interno/assinaturas/")
        self.assertContains(tela, "Maria Exemplo Souza")
        self.assertNotContains(self.client.get("/interno/assinaturas/?situacao=assinado"), "Letreiro iluminado")
        self.assertContains(self.client.get("/interno/assinaturas/?situacao=aguardando"), "Letreiro iluminado")
        self.assertContains(self.client.get(f"/interno/assinaturas/?cliente={self.cliente.pk}"), "Letreiro iluminado")
        self.assertNotContains(self.client.get(f"/interno/assinaturas/?cliente={outro.pk}"), "Letreiro iluminado")
        ficha = self.client.get(f"/interno/clientes/{self.cliente.pk}/")
        self.assertContains(ficha, f"/interno/contratos/{doc.pk}/")
        self.assertContains(ficha, f"/interno/assinaturas/?cliente={self.cliente.pk}")
        Orcamento.objects.filter(pk=self.o.pk).update(status="RECUSADO")
        self.assertContains(self.client.get("/interno/assinaturas/?situacao=suspenso"), "Letreiro iluminado")

    def test_so_superusuario(self):
        """Produção não abre nada do contrato; Vendas abre, mas não os Dados do contrato (ver tests_vendas)."""
        doc = self.gerar()
        from .equipe import definir_funcao
        producao = get_user_model().objects.create_user("producao", password="senha-forte-123")
        definir_funcao(producao, "producao")
        self.client.force_login(producao)
        for url in ("/interno/assinaturas/", "/interno/dados-do-contrato/", f"/interno/contratos/{doc.pk}/"):
            self.assertEqual(self.client.get(url).status_code, 302, url)
        self.assertEqual(self.client.post(f"/interno/contratos/{doc.pk}/link/").status_code, 302)
        self.assertEqual(self.client.post("/interno/dados-do-contrato/assinatura/", {"acao": "remover"}).status_code, 302)
        self.assertNotContains(self.client.get(f"/interno/orcamentos/{self.o.pk}/"), "Gerar link de assinatura")
        self.client.logout()
        self.assertEqual(self.client.get("/interno/assinaturas/").status_code, 302)

    def test_cartao_com_qr(self):
        doc = self.gerar()
        pagina = self.client.get(f"/interno/orcamentos/{self.o.pk}/")
        self.assertContains(pagina, "Gerar link de assinatura (24 h)")
        d = self.client.post(f"/interno/contratos/{doc.pk}/link/").json()
        self.assertTrue(d["qr"].startswith("<svg"))
        self.assertTrue(d["whatsapp"].startswith("https://wa.me/5511900007777?text="))
        self.assertTrue(re.match(r"^http://testserver/contrato/assinar/[0-9A-Za-z.]+/$", d["link"]))


class DocumentoCompletoTests(BaseContrato):
    """A tela de assinatura mostra o serviço inteiro: itens, instalação, frete, desconto e total."""

    def test_resumo_do_servico_na_assinatura(self):
        ItemOrcamento.objects.create(orcamento=self.o, descricao="Totem em ACM", quantidade=2,
                                     valor_unitario=Decimal("1500.00"))
        self.o.mao_de_obra = Decimal("400.00")
        self.o.frete = Decimal("120.00")
        self.o.desconto_percentual = Decimal("5")
        self.o.save()
        doc = self.gerar()
        url = self.link(doc)
        self.client.logout()
        pagina = self.client.get(url).content.decode()
        resumo = pagina.split('id="resumo-servico"', 1)[1].split("</section>", 1)[0]
        for texto in ("O que você está contratando", "Letra caixa em ACM com LED", "Totem em ACM",
                      "2<span class=\"so-celular\"> × R$ 1.500,00", "R$ 3.000,00",          # 2 × 1.500 = 3.000
                      "Itens", "R$ 6.850,00", "Mão de obra / instalação", "R$ 400,00",
                      "Frete / deslocamento", "R$ 120,00", "Subtotal", "R$ 7.370,00",
                      "Desconto (5%)", "R$ 368,50", "Total", "R$ 7.001,50", "Pix", "20 dias úteis",
                      "Av. Fictícia, 500"):
            self.assertIn(texto, resumo)
        # o quadro do contrato traz "2 × R$ 1.500,00" na linha (é o que aparece no celular)
        self.assertIn('<small class="ct-conta">2 × R$ 1.500,00</small>', pagina)
        self.assertIn("o total de <strong>R$ 7.001,50</strong>", pagina)

    def test_endereco_do_contratante_com_rua(self):
        # cadastro só com a cidade: o contrato usa o endereço do orçamento, com a rua
        self.cliente.endereco = ""
        self.cliente.numero = ""
        self.cliente.save()
        doc = self.gerar()
        self.assertIn("Av. Fictícia, 500", doc.conteudo["contratante"]["endereco"])
        self.assertIn("com endereço em Av. Fictícia", doc.conteudo["preambulo"])


class ReabrirParaCorrigirTests(BaseContrato):
    """Contrato assinado com erro: a Gestão reabre, corrige e o cliente assina o contrato novo."""

    def assinar(self, doc):
        url = self.link(doc)
        self.client.logout()
        r = self.client.post(url, {"nome": "Maria Exemplo Souza", "documento": CPF, "concordo": "1",
                                   "assinatura": traco_png()}, HTTP_ACCEPT="application/json")
        self.assertTrue(r.json()["ok"], r.content)
        self.client.force_login(self.gestor)
        doc.refresh_from_db()
        return doc

    def test_reabre_corrige_e_sai_contrato_novo(self):
        doc = self.assinar(self.gerar())
        pagina = self.client.get(f"/interno/orcamentos/{self.o.pk}/")
        self.assertContains(pagina, "Reabrir para corrigir")
        # travado: salvar não muda
        dados = {"titulo": "Letreiro iluminado", "tipo": "MISTO", "desconto_percentual": "0", "forma_pagamento": "PIX",
                 "cliente_nome": "Maria Exemplo Souza", "cliente_documento": CPF,
                 "item_produto[]": [""], "item_projeto[]": [""], "item_descricao[]": ["Letra caixa em ACM com LED"],
                 "item_data[]": [""], "item_quantidade[]": ["1"], "item_valor[]": ["4.200,00"], "item_custo[]": ["0"]}
        self.client.post(f"/interno/orcamentos/{self.o.pk}/", dados)
        self.assertEqual(self.o.itens.get().valor_unitario, Decimal("3850.00"))

        r = self.client.post(f"/interno/orcamentos/{self.o.pk}/reabrir/", {"motivo": "valor errado"})
        self.assertEqual(r.status_code, 302)
        doc.refresh_from_db()
        self.assertEqual(doc.situacao, "substituido")
        self.assertTrue(doc.assinatura_png)                       # a assinatura continua guardada
        self.assertEqual(doc.diario[-1]["tipo"], "reaberto")
        from .models import Aviso
        self.assertTrue(Aviso.objects.filter(tipo="contrato_reaberto", orcamento=self.o).exists())

        # agora salva, e sai um contrato novo aguardando assinatura com o valor certo
        self.client.post(f"/interno/orcamentos/{self.o.pk}/", dados)
        self.assertEqual(self.o.itens.get().valor_unitario, Decimal("4200.00"))
        novo = DocumentoAssinatura.objects.get(orcamento=self.o, situacao="aguardando")
        self.assertEqual(novo.conteudo["valores"]["total"], "R$ 4.200,00")

        # a via antiga continua verificável, marcada como substituída
        self.client.logout()
        v = self.client.get(f"/verificar/{doc.codigo_verificacao}/")
        self.assertContains(v, "Substituído")

    def test_so_a_gestao_reabre(self):
        doc = self.assinar(self.gerar())
        from .equipe import pode
        vendedor = get_user_model().objects.create_user("vendedor", password="senha-forte-123")
        if pode(vendedor, "excluir"):
            self.skipTest("perfil padrão já pode excluir")
        self.client.force_login(vendedor)
        self.client.post(f"/interno/orcamentos/{self.o.pk}/reabrir/")
        doc.refresh_from_db()
        self.assertEqual(doc.situacao, "assinado")

    def test_sem_contrato_assinado_nao_reabre(self):
        self.gerar()
        r = self.client.post(f"/interno/orcamentos/{self.o.pk}/reabrir/", follow=True)
        self.assertContains(r, "não tem contrato assinado")

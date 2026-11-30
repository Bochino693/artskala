"""Velocidade da gestão: consultas que não crescem com o número de registros, o
pacote único de CSS/JS atualizado e o cache longo dos arquivos versionados.
Dados sintéticos."""
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext

from .models import Cliente, ItemOrcamento, Orcamento, Produto, CategoriaProdutos, Promocao
from .tests_clientes import gerar_cpf

#: teto de consultas por tela (folga pequena sobre o medido; ver LEIA-ME-APP.txt)
TETO = {
    "/interno/": 19,  # +1: cartão "A receber / em atraso" (uma consulta)
    "/interno/orcamentos/": 11,
    "/interno/clientes/": 10,
    "/interno/assinaturas/": 12,
    "/interno/etiquetas/": 11,
    "/interno/produtos/": 11,
    "/interno/pedidos/": 10,
}


class ConsultasTests(TestCase):
    def setUp(self):
        self.gestor = get_user_model().objects.create_superuser("gestor", "g@exemplo.test", "senha-forte-123")
        self.client.force_login(self.gestor)
        self.cat = CategoriaProdutos.objects.create(nome_categoria="Placas")
        self.n = 0

    def semear(self, quantos):
        from django.utils import timezone
        from datetime import timedelta
        for _ in range(quantos):
            self.n += 1
            c = Cliente.objects.create(nome=f"Cliente {self.n}", documento=gerar_cpf(f"{300000000 + self.n * 7:09d}"))
            o = Orcamento.objects.create(usuario=self.gestor, titulo=f"Placa {self.n}", cliente=c, cliente_nome=c.nome,
                                         status="APROVADO")
            for j in range(3):
                ItemOrcamento.objects.create(orcamento=o, descricao=f"Item {j}", quantidade=1, valor_unitario=Decimal("10"))
            p = Produto.objects.create(categoria=self.cat, nome_produto=f"Produto {self.n}", preco=100, custo=40, estoque=1)
            Promocao.objects.create(titulo="Promo", produto=p, percentual=10, inicio=timezone.now() - timedelta(days=1),
                                    fim=timezone.now() + timedelta(days=1))

    def contar(self, url):
        with CaptureQueriesContext(connection) as q:
            r = self.client.get(url)
        self.assertEqual(r.status_code, 200, url)
        return len(q.captured_queries)

    def test_consultas_nao_crescem_com_os_registros(self):
        self.semear(3)
        poucos = {url: self.contar(url) for url in TETO}
        self.semear(12)
        muitos = {url: self.contar(url) for url in TETO}
        for url, teto in TETO.items():
            self.assertEqual(poucos[url], muitos[url], f"{url}: {poucos[url]} -> {muitos[url]} consultas (N+1)")
            self.assertLessEqual(muitos[url], teto, url)

    def test_preco_com_promocao_sem_consulta_extra(self):
        self.semear(5)
        from .views_gestao import _etiquetas_produtos
        from django.test import RequestFactory
        pedido = RequestFactory().get("/interno/etiquetas/")
        with CaptureQueriesContext(connection) as q:
            dados = _etiquetas_produtos(pedido)
        self.assertEqual(len(dados), 5)
        self.assertEqual(dados[0]["preco"], "R$ 90,00")            # a promoção de 10% foi aplicada
        self.assertLessEqual(len(q.captured_queries), 2)


class PacoteTests(TestCase):
    def setUp(self):
        self.gestor = get_user_model().objects.create_superuser("gestor", "g@exemplo.test", "senha-forte-123")
        self.client.force_login(self.gestor)

    def test_pacote_atualizado(self):
        from .pacote_interno import atualizado
        self.assertTrue(atualizado(), "Rode: python manage.py montar_interno (e collectstatic)")

    @override_settings(INTERNO_PACOTE=True)
    def test_um_css_e_um_js_na_producao(self):
        html = self.client.get("/interno/").content.decode()
        self.assertRegex(html, r"/static/gestao/app/interno\.css\?v=[0-9a-f]{10}")
        self.assertRegex(html, r"/static/gestao/app/interno\.js\?v=[0-9a-f]{10}")
        for separado in ("gestao/base.css", "gestao/sistema.css", "gestao/app.css", "gestao/sistema.js", "gestao/app.js"):
            self.assertNotIn(separado, html)

    def test_cache_longo_so_no_que_tem_versao(self):
        from django.conf import settings
        teste = settings.WHITENOISE_IMMUTABLE_FILE_TEST
        self.assertTrue(teste("", "/static/gestao/app/interno.css"))
        self.assertFalse(teste("", "/static/gestao/sistema.css"))
        self.assertFalse(teste("", "/static/images/artskala-logo.png"))

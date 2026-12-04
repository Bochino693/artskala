"""O que a função Vendas pode e não pode no comercial. Dados sintéticos."""
from django.contrib.auth import get_user_model

from .models import Cliente, Orcamento
from .tests_contrato import BaseContrato
from .tests_clientes import gerar_cpf


class VendasTests(BaseContrato):
    def setUp(self):
        super().setUp()
        from .equipe import definir_funcao
        self.vendas = get_user_model().objects.create_user("vendas", password="senha-forte-123")
        definir_funcao(self.vendas, "vendas")

    def entrar_vendas(self):
        self.client.force_login(self.vendas)

    def test_vendas_ve_e_cadastra_clientes(self):
        self.entrar_vendas()
        self.assertEqual(self.client.get("/interno/clientes/").status_code, 200)
        self.assertEqual(self.client.get(f"/interno/clientes/{self.cliente.pk}/").status_code, 200)
        r = self.client.post("/interno/clientes/novo/", {"tipo": "PF", "nome": "Cliente Da Venda", "documento": gerar_cpf("456456456")},
                             HTTP_X_JANELA="1")
        self.assertTrue(r.json()["ok"])
        menu = self.client.get("/interno/").content.decode()
        self.assertIn('href="/interno/clientes/"', menu)
        self.assertIn('href="/interno/assinaturas/"', menu)
        self.assertNotIn('href="/interno/dados-do-contrato/"', menu)

    def test_vendas_envia_proposta_e_gera_e_manda_contrato(self):
        self.preencher_empresa()
        self.entrar_vendas()
        self.assertEqual(self.client.post(f"/interno/orcamentos/{self.o.pk}/enviar/").status_code, 200)
        self.client.post(f"/interno/orcamentos/{self.o.pk}/contrato/")
        doc = self.o.documentos_assinatura.get()
        self.assertTrue(self.client.post(f"/interno/contratos/{doc.pk}/link/").json()["ok"])
        self.assertEqual(self.client.get(f"/interno/contratos/{doc.pk}/").status_code, 200)
        self.assertEqual(self.client.get(f"/interno/contratos/{doc.pk}/dossie/").status_code, 200)
        self.assertEqual(self.client.get("/interno/assinaturas/").status_code, 200)
        r = self.client.post(f"/interno/contratos/{doc.pk}/testemunha/1/",
                             {"nome": "Testemunha Um Exemplo", "cpf": gerar_cpf("111222000"), "guardar": "1"}, HTTP_X_JANELA="1")
        self.assertTrue(r.json()["ok"])
        from .models import TestemunhaHabitual
        self.assertFalse(TestemunhaHabitual.objects.exists())          # a lista de habituais é da Gestão

    def test_so_gestao_dados_do_contrato_representante_e_excluir(self):
        self.entrar_vendas()
        self.assertEqual(self.client.get("/interno/dados-do-contrato/").status_code, 302)
        self.assertEqual(self.client.post("/interno/dados-do-contrato/", {"razao_social": "X"}).status_code, 302)
        self.assertEqual(self.client.post("/interno/dados-do-contrato/assinatura/", {"acao": "remover"}).status_code, 302)
        pagina = self.client.get(f"/interno/orcamentos/{self.o.pk}/")
        self.assertNotContains(pagina, "data-excluir-orcamento")
        r = self.client.delete(f"/interno/orcamentos/{self.o.pk}/")
        self.assertEqual(r.status_code, 403)
        self.assertTrue(Orcamento.objects.get(pk=self.o.pk).ativo)
        self.client.force_login(self.gestor)
        self.assertContains(self.client.get(f"/interno/orcamentos/{self.o.pk}/"), "data-excluir-orcamento")
        self.assertTrue(self.client.delete(f"/interno/orcamentos/{self.o.pk}/").json()["success"])

    def test_painel_conta_o_cadastro_de_clientes(self):
        Cliente.objects.create(nome="Outro Cliente")
        pagina = self.client.get("/interno/")
        self.assertEqual(pagina.context["kpis"]["clientes"], Cliente.objects.filter(ativo=True).count())
        self.assertEqual(pagina.context["kpis"]["clientes_mes"], 2)
        self.assertContains(pagina, "contas no site")

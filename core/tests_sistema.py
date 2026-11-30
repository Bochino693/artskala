"""O Sistema (Django admin em /system/): todos os modelos, só-leitura no que não pode mudar. Dados sintéticos."""
from decimal import Decimal

from django.apps import apps
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Cliente, DadosContrato, DocumentoAssinatura, ItemOrcamento, Orcamento
from .tests_clientes import gerar_cnpj, gerar_cpf


class SistemaTests(TestCase):
    def setUp(self):
        self.gestor = get_user_model().objects.create_superuser("gestor", "g@exemplo.test", "senha-forte-123")
        self.client.force_login(self.gestor)
        self.cliente = Cliente.objects.create(nome="Cliente Sistema", documento=gerar_cpf("369258147"))
        self.o = Orcamento.objects.create(usuario=self.gestor, titulo="Fachada", status="APROVADO", cliente=self.cliente,
                                          cliente_nome="Cliente Sistema", cliente_documento=self.cliente.documento)
        ItemOrcamento.objects.create(orcamento=self.o, descricao="ACM", quantidade=1, valor_unitario=Decimal("500"))

    def test_todos_os_modelos_registrados_e_abrindo(self):
        faltando = [m.__name__ for m in apps.get_app_config("core").get_models() if m not in admin.site._registry]
        self.assertEqual(faltando, [])
        for modelo in apps.get_app_config("core").get_models():
            url = reverse(f"admin:core_{modelo._meta.model_name}_changelist")
            self.assertEqual(self.client.get(url).status_code, 200, url)
        pagina = self.client.get("/system/")
        self.assertContains(pagina, "ArtSkala")
        self.assertContains(pagina, "Voltar ao app")
        self.assertContains(pagina, "gestao/admin.css")

    def test_orcamento_com_itens_e_acoes(self):
        r = self.client.get(reverse("admin:core_orcamento_change", args=[self.o.pk]))
        self.assertContains(r, "ACM")                                   # itens inline
        self.assertContains(r, "Abrir no app da gestão")
        r = self.client.post(reverse("admin:core_orcamento_changelist"),
                             {"action": "marcar_recusado", "_selected_action": [self.o.pk]})
        self.assertEqual(r.status_code, 302)
        self.o.refresh_from_db()
        self.assertEqual(self.o.status, "RECUSADO")
        ficha = self.client.get(reverse("admin:core_cliente_change", args=[self.cliente.pk]))
        self.assertContains(ficha, "Fachada")                           # orçamentos do cliente inline
        csv = self.client.post(reverse("admin:core_cliente_changelist"),
                               {"action": "exportar_csv", "_selected_action": [self.cliente.pk]})
        self.assertEqual(csv["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn("Cliente Sistema", csv.content.decode("utf-8-sig"))

    def test_contrato_so_leitura(self):
        from . import documento_assinatura as svc
        DadosContrato.objects.create(razao_social="Empresa Fictícia Ltda", cnpj=gerar_cnpj("321321320001"), cidade_foro="Cidade Exemplo")
        doc = svc.gerar(self.o, self.gestor)
        url = reverse("admin:core_documentoassinatura_change", args=[doc.pk])
        r = self.client.get(url)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, doc.hash_conteudo)
        self.assertNotContains(r, 'name="_save"')                       # sem botão de salvar
        self.assertEqual(self.client.post(url, {"situacao": "assinado"}).status_code, 403)
        doc.refresh_from_db()
        self.assertEqual(doc.situacao, "aguardando")
        self.assertEqual(self.client.get(reverse("admin:core_documentoassinatura_add")).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin:core_documentoassinatura_delete", args=[doc.pk])).status_code, 403)
        # dados do contrato: uma linha só, sem apagar
        self.assertEqual(self.client.get(reverse("admin:core_dadoscontrato_add")).status_code, 403)
        dados = DadosContrato.objects.get()
        self.assertEqual(self.client.get(reverse("admin:core_dadoscontrato_delete", args=[dados.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin:core_assinaturarepresentante_add")).status_code, 403)

    def test_quem_nao_e_gestao_nao_entra(self):
        self.client.logout()
        self.assertEqual(self.client.get("/system/").status_code, 302)
        cliente_site = get_user_model().objects.create_user("cliente", password="senha-forte-123")
        self.client.force_login(cliente_site)
        self.assertEqual(self.client.get(reverse("admin:core_cliente_changelist")).status_code, 302)

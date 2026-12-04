"""Ações do orçamento (Situação, Pagamento, Excluir) e o item = o objeto, com foto.

Como na Lazer & Sport: o pagamento é lançado em parcelas (entrada, saldo) e
pode ser estornado; a lista e a tela do orçamento têm os botões à vista.
Só dados sintéticos.
"""
import json
import shutil
import tempfile
from decimal import Decimal
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from .models import CategoriaProdutos, ImagemProduto, ItemOrcamento, Orcamento, PagamentoOrcamento, Produto


def _png(cor=(201, 35, 60)):
    from PIL import Image
    saida = BytesIO()
    Image.new("RGB", (40, 30), cor).save(saida, "PNG")
    return saida.getvalue()


class PagamentoTests(TestCase):
    def setUp(self):
        self.gestor = get_user_model().objects.create_superuser("gestor", "g@exemplo.test", "senha-forte-123")
        self.client.force_login(self.gestor)
        self.o = Orcamento.objects.create(usuario=self.gestor, titulo="Fachada em ACM", status="APROVADO",
                                          cliente_nome="Cliente Exemplo", mao_de_obra=Decimal("500.00"))
        ItemOrcamento.objects.create(orcamento=self.o, descricao="Fachada em ACM", quantidade=1, valor_unitario=Decimal("1000"))

    def pagar(self, valor, forma="PIX", **extra):
        return self.client.post(f"/interno/orcamentos/{self.o.pk}/pagamento/",
                                {"valor": valor, "forma": forma, **extra}, HTTP_X_JANELA="1")

    def test_entrada_e_saldo_ate_quitar(self):
        self.assertEqual((self.o.valor_total(), self.o.situacao_pagamento()), (Decimal("1500.00"), "a_receber"))
        r = self.pagar("500,00", observacao="entrada")
        self.assertTrue(r.json()["ok"], r.content)
        self.assertIn("Faltam R$ 1.000,00", r.json()["msg"])
        self.assertIn("#lista-orcamentos", r.json()["atualizar"])
        self.assertEqual((self.o.valor_pago(), self.o.saldo(), self.o.situacao_pagamento(), self.o.percentual_pago()),
                         (Decimal("500.00"), Decimal("1000.00"), "parcial", 33))
        p = PagamentoOrcamento.objects.get()
        self.assertEqual((p.forma, p.observacao, p.registrado_por), ("PIX", "entrada", self.gestor))
        r = self.pagar("R$ 1.000,00", forma="CARTAO")
        self.assertIn("quitado", r.json()["msg"])
        self.assertEqual((self.o.situacao_pagamento(), self.o.pode_receber_pagamento()), ("pago", False))
        self.assertEqual(self.pagar("1,00").status_code, 400)               # nada mais a receber

    def test_recusa_o_que_nao_faz_sentido(self):
        self.assertIn("passa do que falta", self.pagar("2.000,00").json()["erro"])
        self.assertIn("valor", self.pagar("0").json()["erro"])
        self.assertIn("forma", self.pagar("10,00", forma="CHEQUE").json()["erro"])
        self.assertIn("depois de hoje", self.pagar("10,00", recebido_em="2099-01-01").json()["erro"])
        self.assertIn("confira o ano", self.pagar("10,00", recebido_em="2999-01-01").json()["erro"])
        self.assertFalse(PagamentoOrcamento.objects.exists())
        self.o.status = "ENVIADO"
        self.o.save(update_fields=["status"])
        self.assertEqual(self.pagar("10,00").status_code, 409)              # pagamento é de proposta aprovada

    def test_estorno_e_as_travas_de_status_e_exclusao(self):
        self.pagar("300,00")
        p = PagamentoOrcamento.objects.get()
        r = self.client.put(f"/interno/orcamentos/{self.o.pk}/", data=json.dumps({"status": "ENVIADO"}),
                            content_type="application/json")
        self.assertEqual(r.status_code, 409)
        r = self.client.delete(f"/interno/orcamentos/{self.o.pk}/")
        self.assertEqual(r.status_code, 409)
        self.assertTrue(Orcamento.objects.get(pk=self.o.pk).ativo)
        r = self.client.post(f"/interno/pagamentos/{p.pk}/estornar/", HTTP_X_JANELA="1")
        self.assertTrue(r.json()["ok"])
        self.assertIn("R$ 300,00", r.json()["msg"])
        self.assertFalse(PagamentoOrcamento.objects.exists())
        self.assertTrue(self.client.delete(f"/interno/orcamentos/{self.o.pk}/").json()["success"])
        self.assertFalse(Orcamento.objects.get(pk=self.o.pk).ativo)

    def test_janelas_de_situacao_e_pagamento(self):
        r = self.client.get(f"/interno/orcamentos/{self.o.pk}/situacao/", HTTP_X_JANELA="1")
        self.assertContains(r, 'data-mudar-status="RECUSADO"')
        self.assertContains(r, "situacao-opcao atual")
        self.assertEqual(self.client.get(f"/interno/orcamentos/{self.o.pk}/situacao/").status_code, 302)
        r = self.client.get(f"/interno/orcamentos/{self.o.pk}/pagamento/", HTTP_X_JANELA="1")
        self.assertContains(r, "Registrar pagamento")
        self.assertContains(r, 'data-pg-valor="1500.00"')
        self.assertContains(r, "Entrada 50%")

    def test_lista_e_tela_tem_as_acoes_a_vista(self):
        lista = self.client.get("/interno/orcamentos/").content.decode()
        self.assertIn(f"/interno/orcamentos/{self.o.pk}/situacao/", lista)
        self.assertIn(f"/interno/orcamentos/{self.o.pk}/pagamento/", lista)
        self.assertIn("data-excluir-orcamento", lista)
        self.assertIn("A receber", lista)
        self.pagar("500,00")
        tela = self.client.get(f"/interno/orcamentos/{self.o.pk}/").content.decode()
        self.assertIn("cartao-pagamento", tela)
        self.assertIn("Completar pagamento", tela)
        self.assertIn("data-estornar", tela)
        self.assertIn("Parcial", self.client.get("/interno/orcamentos/").content.decode())

    def test_vendas_registra_pagamento_mas_nao_exclui(self):
        from .equipe import definir_funcao
        vendas = get_user_model().objects.create_user("vendas", password="senha-forte-123")
        definir_funcao(vendas, "vendas")
        self.client.force_login(vendas)
        self.assertTrue(self.pagar("100,00").json()["ok"])
        lista = self.client.get("/interno/orcamentos/").content.decode()
        self.assertNotIn("data-excluir-orcamento", lista)
        self.assertIn(f"/interno/orcamentos/{self.o.pk}/pagamento/", lista)


class ItemComFotoTests(TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.pasta, ignore_errors=True)
        self.media = self.settings(MEDIA_ROOT=self.pasta)
        self.media.enable()
        self.addCleanup(self.media.disable)
        self.gestor = get_user_model().objects.create_superuser("gestor", "g@exemplo.test", "senha-forte-123")
        self.client.force_login(self.gestor)

    def dados(self, **extra):
        base = {"titulo": "Fachada ACM Exemplo", "tipo": "PROJETO", "desconto_percentual": "0",
                "mao_de_obra": "2.000,00", "frete": "0", "custo_extra": "",
                "item_produto[]": [""], "item_projeto[]": [""], "item_descricao[]": ["Fachada em ACM com letra caixa"],
                "item_data[]": [""], "item_quantidade[]": ["1"], "item_valor[]": ["15.613,20"], "item_custo[]": ["0"],
                "item_chave[]": ["k1"], "item_foto_atual[]": [""]}
        base.update(extra)
        return base

    def test_novo_item_com_foto_vai_para_a_proposta_e_o_contrato(self):
        foto = SimpleUploadedFile("fachada.png", _png(), content_type="image/png")
        r = self.client.post("/interno/orcamentos/", {**self.dados(), "item_foto_k1": foto}, HTTP_X_JANELA="1")
        self.assertTrue(r.json()["ok"], r.content)
        o = Orcamento.objects.get()
        item = o.itens.get()
        self.assertTrue(item.foto_propria)
        self.assertTrue(item.foto.name.startswith("orcamentos/"))
        self.assertEqual(o.valor_total(), Decimal("17613.20"))
        self.assertEqual(item.origem_display(), "Novo item")
        # salvar de novo (sem escolher outra foto) mantém a foto do item
        r = self.client.post(f"/interno/orcamentos/{o.pk}/", self.dados(**{"item_foto_atual[]": [item.foto.name]}),
                             HTTP_X_JANELA="1")
        self.assertTrue(r.json()["ok"], r.content)
        novo = Orcamento.objects.get().itens.get()
        self.assertEqual((novo.foto.name, novo.foto_propria), (item.foto.name, True))
        # o cliente vê a foto na proposta; o contrato leva a foto no quadro
        from . import proposta as svc
        Orcamento.objects.filter(pk=o.pk).update(status="ENVIADO")
        o.refresh_from_db()
        pagina = self.client.get(f"/proposta/{svc.garantir_token(o)}/")
        self.assertContains(pagina, 'class="item-thumb"')
        self.assertContains(pagina, "Fachada em ACM com letra caixa")
        from .documento_assinatura import retrato
        self.assertTrue(retrato(o)["itens"][0]["foto"].endswith(".png"))
        editor = self.client.get(f"/interno/orcamentos/{o.pk}/editor/", HTTP_X_JANELA="1").content.decode()
        self.assertIn('enctype="multipart/form-data"', editor)
        self.assertIn(item.foto.name, editor)                                # volta no item_foto_atual

    def test_foto_de_outro_orcamento_ou_arquivo_ruim_nao_entra(self):
        r = self.client.post("/interno/orcamentos/", self.dados(**{"item_foto_atual[]": ["produtos/de-outro.jpg"]}),
                             HTTP_X_JANELA="1")
        self.assertTrue(r.json()["ok"])
        item = Orcamento.objects.get().itens.get()
        self.assertEqual((item.foto.name, item.foto_propria), ("", False))
        ruim = SimpleUploadedFile("nota.png", b"isto nao e uma foto", content_type="image/png")
        r = self.client.post(f"/interno/orcamentos/{item.orcamento_id}/", {**self.dados(), "item_foto_k1": ruim},
                             HTTP_X_JANELA="1")
        self.assertEqual(r.status_code, 400)
        self.assertIn("não é uma foto", r.json()["erro"])

    def test_item_do_cadastro_leva_a_foto_do_produto(self):
        p = Produto.objects.create(categoria=CategoriaProdutos.objects.create(nome_categoria="Placas"),
                                   nome_produto="Placa em ACM", preco=300, estoque=5)
        ImagemProduto.objects.create(produto=p, imagem="produtos/placa.jpg")
        o = Orcamento.objects.create(usuario=self.gestor, titulo="Placa")
        item = ItemOrcamento.objects.create(orcamento=o, produto=p, quantidade=2)
        self.assertEqual((item.foto.name, item.foto_propria, item.valor_unitario), ("produtos/placa.jpg", False, Decimal("300.00")))
        self.assertFalse(item.eh_mao_de_obra())
        dados = self.client.get(f"/interno/orcamentos/{o.pk}/editor/", HTTP_X_JANELA="1").content.decode()
        self.assertIn('data-foto="/media/produtos/placa.jpg"', dados)        # a foto aparece ao escolher o produto

    def test_mao_de_obra_como_item_e_avisada(self):
        o = Orcamento.objects.create(usuario=self.gestor, titulo="Fachada ACM Exemplo")
        item = ItemOrcamento.objects.create(orcamento=o, descricao="Mao de Obra", quantidade=1, valor_unitario=Decimal("17613.20"))
        for texto, esperado in (("Mao de Obra", True), ("Mão de obra e instalação", True), ("Instalação", True),
                                ("Fachada em ACM", False), ("Letreiro com montagem", False)):
            item.descricao = texto
            self.assertEqual(item.eh_mao_de_obra(), esperado, texto)
        tela = self.client.get(f"/interno/orcamentos/{o.pk}/").content.decode()
        self.assertIn("aviso-objeto", tela)
        self.assertIn("item-dica-mao", tela)                                   # o editor oferece o conserto
        ItemOrcamento.objects.create(orcamento=o, descricao="Fachada em ACM", quantidade=1, valor_unitario=Decimal("1"))
        self.assertNotIn("aviso-objeto", self.client.get(f"/interno/orcamentos/{o.pk}/").content.decode())

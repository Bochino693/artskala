"""O LOOP COMPLETO, como na Lazer & Sport.

    orçamento (itens + mão de obra + frete - desconto)
      -> proposta pelo link -> APROVADA (pelo cliente no link ou pela equipe)
      -> o contrato sai sozinho -> link de 24 h -> o cliente assina
      -> orçamento travado.

Mais o faseamento da tela do orçamento e as datas com ano de 2 dígitos.
Só dados sintéticos (CPF gerado pelo cálculo dos dígitos).
"""
import json
from datetime import date
from decimal import Decimal

from django.test import TestCase

from . import documento_assinatura as svc
from .fases import fases_do_orcamento
from .models import DocumentoAssinatura, ItemOrcamento, Orcamento
from .orcamentos import data_certa
from .tests_contrato import CPF, BaseContrato, traco_png


def _status(client, orcamento, status):
    return client.put(f"/interno/orcamentos/{orcamento.pk}/", data=json.dumps({"status": status}),
                      content_type="application/json")


class ValoresTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        self.user = get_user_model().objects.create_user("vendedor")

    def test_mao_de_obra_e_frete_entram_no_total_e_o_desconto_vale_sobre_tudo(self):
        o = Orcamento.objects.create(usuario=self.user, titulo="Fachada", mao_de_obra=Decimal("500.00"), frete=Decimal("120.00"),
                                     desconto_percentual=Decimal("10"), custo_extra=Decimal("80.00"))
        ItemOrcamento.objects.create(orcamento=o, descricao="Placa ACM", quantidade=2,
                                     valor_unitario=Decimal("1000.00"), custo_unitario=Decimal("400.00"))
        self.assertEqual(o.valor_itens(), Decimal("2000.00"))
        self.assertEqual(o.valor_bruto(), Decimal("2620.00"))
        self.assertEqual(o.valor_desconto(), Decimal("262.00"))
        self.assertEqual(o.valor_total(), Decimal("2358.00"))
        self.assertEqual(o.custo_total(), Decimal("880.00"))          # custo interno não vai para o cliente
        self.assertEqual(o.lucro_estimado(), Decimal("1478.00"))

    def test_nome_do_item_fica_gravado_e_codigo_do_orcamento(self):
        from .models import CategoriaProdutos, Produto
        o = Orcamento.objects.create(usuario=self.user, titulo="Letreiro")
        categoria = CategoriaProdutos.objects.create(nome_categoria="Letras")
        produto = Produto.objects.create(categoria=categoria, nome_produto="Letra caixa", preco=Decimal("10"))
        item = ItemOrcamento.objects.create(orcamento=o, produto=produto, quantidade=1, valor_unitario=Decimal("10"))
        self.assertEqual(item.descricao, "Letra caixa")
        Produto.objects.filter(pk=produto.pk).update(nome_produto="Outro nome")
        item.refresh_from_db()
        self.assertEqual(item.nome_display(), "Letra caixa")      # a proposta não muda com o cadastro
        self.assertEqual(o.referencia, f"ORC-{o.pk:06d}")
        self.assertEqual(str(o), f"ORC-{o.pk:06d} · Letreiro")

    def test_ano_de_dois_digitos_vira_20xx(self):
        self.assertEqual(data_certa(date(26, 12, 10)), date(2026, 12, 10))
        self.assertEqual(data_certa(date(2026, 12, 10)), date(2026, 12, 10))
        self.assertIsNone(data_certa(None))


class FormularioTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        self.user = get_user_model().objects.create_superuser("gestor", "g@exemplo.test", "senha-forte-123")
        self.client.force_login(self.user)

    def dados(self, **extra):
        base = {"titulo": "Fachada ACM", "tipo": "PROJETO", "desconto_percentual": "0",
                "mao_de_obra": "1.500,00", "frete": "R$ 250,00", "custo_extra": "",
                "data_validade": "0099-12-10",   # "10/12/99" digitado = ano 0099
                "item_produto[]": [""], "item_projeto[]": [""], "item_descricao[]": ["Painel em ACM"],
                "item_data[]": [""], "item_quantidade[]": ["1"], "item_valor[]": ["10000.00"], "item_custo[]": ["4000"]}
        base.update(extra)
        return base

    def test_salva_mao_de_obra_frete_e_conserta_o_ano(self):
        r = self.client.post("/interno/orcamentos/", self.dados())
        self.assertEqual(r.status_code, 302, r.content[:400])
        o = Orcamento.objects.get()
        self.assertEqual((o.mao_de_obra, o.frete, o.custo_extra), (Decimal("1500.00"), Decimal("250.00"), Decimal("0.00")))
        self.assertEqual(o.data_validade, date(2099, 12, 10))
        self.assertEqual(o.valor_total(), Decimal("11750.00"))
        self.assertFalse(o.esta_expirado())
        pagina = self.client.get(f"/interno/orcamentos/{o.pk}/")
        self.assertContains(pagina, "fases-orcamento")
        self.assertContains(pagina, "Marcar como aprovado")
        self.assertContains(pagina, f"ORC-{o.pk:06d}")
        impresso = self.client.get(f"/interno/orcamentos/{o.pk}/imprimir/")
        self.assertContains(impresso, "Mão de obra / instalação")
        self.assertContains(impresso, "Frete / deslocamento")
        self.assertNotContains(impresso, "Desconto <strong>R$ 0,00")


class LoopCompletoTests(BaseContrato):
    def setUp(self):
        super().setUp()
        self.o.status = "ENVIADO"
        self.o.mao_de_obra = Decimal("400.00")
        self.o.frete = Decimal("150.00")
        self.o.save()

    def publico(self):
        from . import proposta
        proposta.garantir_token(self.o)
        self.o.refresh_from_db()
        return f"/proposta/{self.o.token_publico}/"

    def test_cliente_aprova_e_cai_direto_na_assinatura_de_24h(self):
        url = self.publico()
        self.client.logout()
        pagina = self.client.get(url)
        self.assertContains(pagina, "Mão de obra / instalação")
        self.assertContains(pagina, "R$ 4.400,00")                      # 3.850 + 400 + 150
        r = self.client.post(url, {"decisao": "aprovar", "nome": "Maria Exemplo Souza", "documento": CPF, "concordo": "1"})
        self.assertEqual(r.status_code, 302)
        self.assertIn("/contrato/assinar/", r["Location"])
        doc = DocumentoAssinatura.objects.get(orcamento=self.o)
        self.assertIn("4.400,00", json.dumps(doc.conteudo, ensure_ascii=False))
        self.assertEqual(doc.links_gerados, 1)
        assinar = self.client.get(r["Location"])
        self.assertEqual(assinar.status_code, 200)
        # voltou depois (o link de 24 h venceu?): a proposta tem o botão que emite outro
        pagina = self.client.get(url)
        self.assertContains(pagina, "Assinar o contrato")
        r = self.client.post(url + "assinar/")
        self.assertIn("/contrato/assinar/", r["Location"])
        r = self.client.post(r["Location"], {"nome": "Maria Exemplo Souza", "documento": CPF, "concordo": "1",
                                             "assinatura": traco_png()}, HTTP_ACCEPT="application/json")
        self.assertTrue(r.json()["ok"], r.content)
        doc.refresh_from_db()
        self.assertTrue(doc.assinado)
        # assinado: a proposta mostra a via, e o botão leva à via
        pagina = self.client.get(url)
        self.assertContains(pagina, "Ver minha via do contrato")
        r = self.client.post(url + "assinar/")
        self.assertIn("/contrato/assinado/", r["Location"])

    def test_botao_assinar_so_vale_para_proposta_aprovada(self):
        url = self.publico()
        self.client.logout()
        r = self.client.post(url + "assinar/")
        self.assertEqual(r.status_code, 302)
        self.assertFalse(DocumentoAssinatura.objects.exists())
        self.assertEqual(self.client.post("/proposta/" + "A" * 32 + "/assinar/").status_code, 404)

    def test_equipe_marca_aprovado_e_o_contrato_sai_na_hora(self):
        r = _status(self.client, self.o, "APROVADO")
        self.assertTrue(r.json()["success"])
        self.assertIn("Contrato pronto", r.json()["mensagem"])
        doc = DocumentoAssinatura.objects.get(orcamento=self.o)
        self.assertEqual(doc.situacao, "aguardando")
        self.o.refresh_from_db()
        fases = fases_do_orcamento(self.o)
        self.assertEqual(fases["atual"], "assinado")
        self.assertEqual(fases["passo"]["acao"], "link")

    def test_aprovar_sem_itens_nao_passa(self):
        self.o.itens.all().delete()
        r = _status(self.client, self.o, "APROVADO")
        self.assertEqual(r.status_code, 409)
        self.o.refresh_from_db()
        self.assertEqual(self.o.status, "ENVIADO")

    def test_editar_o_aprovado_refaz_o_contrato_e_assinado_trava(self):
        _status(self.client, self.o, "APROVADO")
        velho = DocumentoAssinatura.objects.get(orcamento=self.o)
        velho_link = self.link(velho)
        dados = {"titulo": self.o.titulo, "tipo": "MISTO", "desconto_percentual": "0", "mao_de_obra": "600,00",
                 "frete": "150,00", "forma_pagamento": "PIX", "prazo_execucao": "20 dias úteis",
                 "cliente_nome": self.o.cliente_nome, "cliente_documento": CPF, "cliente": str(self.cliente.pk),
                 "item_produto[]": [""], "item_projeto[]": [""], "item_descricao[]": ["Letra caixa em ACM com LED"],
                 "item_data[]": [""], "item_quantidade[]": ["1"], "item_valor[]": ["3850.00"], "item_custo[]": ["1234.56"]}
        r = self.client.post(f"/interno/orcamentos/{self.o.pk}/", dados)
        self.assertEqual(r.status_code, 302)
        velho.refresh_from_db()
        self.assertEqual(velho.situacao, "substituido")
        novo = svc.documento_atual(self.o)
        self.assertNotEqual(novo.pk, velho.pk)
        self.assertIn("4.600,00", json.dumps(novo.conteudo, ensure_ascii=False))
        self.assertNotEqual(self.client.get(velho_link).status_code, 200)    # link velho morreu
        # o cliente assina o novo
        link = self.link(novo)
        self.client.logout()
        r = self.client.post(link, {"nome": "Maria Exemplo Souza", "documento": CPF, "concordo": "1",
                                    "assinatura": traco_png()}, HTTP_ACCEPT="application/json")
        self.assertTrue(r.json()["ok"])
        self.client.force_login(self.gestor)
        # assinado: não edita e não sai de Aprovado
        dados["mao_de_obra"] = "9.999,00"
        self.client.post(f"/interno/orcamentos/{self.o.pk}/", dados)
        self.o.refresh_from_db()
        self.assertEqual(self.o.mao_de_obra, Decimal("600.00"))
        self.assertEqual(_status(self.client, self.o, "RECUSADO").status_code, 409)
        pagina = self.client.get(f"/interno/orcamentos/{self.o.pk}/")
        self.assertContains(pagina, "Contrato assinado")
        fases = fases_do_orcamento(self.o)
        self.assertTrue(fases["etapas"][4]["estado"] == "feito")


class FasesTests(BaseContrato):
    def test_regua_do_rascunho_ao_vencido(self):
        self.o.status = "RASCUNHO"
        self.o.save()
        f = fases_do_orcamento(self.o)
        self.assertEqual(f["atual"], "enviada")
        self.assertEqual(f["passo"]["acao"], "aprovar")
        self.o.status = "ENVIADO"
        self.o.data_validade = date(2020, 1, 1)
        self.o.save()
        f = fases_do_orcamento(self.o)
        self.assertEqual(f["desvio"], "vencida")
        self.assertIn("venceu", f["passo"]["texto"])
        self.o.status = "RECUSADO"
        self.o.save()
        self.assertEqual(fases_do_orcamento(self.o)["desvio"], "recusada")


class ConsertoDosDadosAntigosTests(TestCase):
    """A migração 0018 conserta o que já está no banco (o orçamento com validade 0026)."""

    def test_validade_com_ano_de_2_digitos_vira_20xx_e_a_empresa_ganha_os_dados_publicos(self):
        from importlib import import_module

        from django.apps import apps
        from django.contrib.auth import get_user_model

        from .models import DadosContrato
        user = get_user_model().objects.create_user("vendedor")
        o = Orcamento.objects.create(usuario=user, titulo="Fachada ACM", status="ENVIADO")
        Orcamento.objects.filter(pk=o.pk).update(data_validade=date(99, 12, 10))
        o.refresh_from_db()
        self.assertTrue(o.esta_expirado())
        DadosContrato.objects.update_or_create(pk=DadosContrato.atual().pk, defaults={"nome_fantasia": "", "cidade_foro": ""})
        import_module("core.migrations.0018_valores_fases_e_contrato_sem_trava").consertar(apps, None)
        o.refresh_from_db()
        self.assertEqual(o.data_validade, date(2099, 12, 10))
        self.assertFalse(o.esta_expirado())
        dados = DadosContrato.atual()
        self.assertEqual((dados.nome_fantasia, dados.cidade_foro), ("ArtSkala Comunicação Visual", "São Paulo"))

"""Pagamentos e parcelas do orçamento aprovado. Só dados sintéticos."""
import io
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from . import pagamentos as svc
from .equipe import definir_funcao
from .models import Pagamento, Parcela
from .tests_contrato import BaseContrato

JANELA = {"HTTP_X_JANELA": "1"}


def foto_jpeg():
    saida = io.BytesIO()
    Image.new("RGB", (40, 30), (200, 30, 30)).save(saida, format="JPEG")
    return SimpleUploadedFile("pix.jpg", saida.getvalue(), content_type="image/jpeg")


def pdf_simples():
    return SimpleUploadedFile("pix.pdf", b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n", content_type="application/pdf")


class BasePagamentos(BaseContrato):
    def gerar_parcelas(self, **dados):
        base = {"acao": "gerar", "quantidade": "2", "entrada": "50", "primeiro": (date.today() - timedelta(days=10)).isoformat(),
                "intervalo": "30", "forma": "PIX"}
        base.update(dados)
        r = self.client.post(f"/interno/orcamentos/{self.o.pk}/parcelas/", base, **JANELA)
        self.assertTrue(r.json()["ok"], r.content)
        return list(self.o.parcelas.all())

    def pagar(self, **dados):
        base = {"data": date.today().isoformat(), "valor": "1.925,00", "forma": "PIX"}
        base.update(dados)
        return self.client.post(f"/interno/orcamentos/{self.o.pk}/pagamentos/novo/", base, **JANELA)


class ParcelasTests(BasePagamentos):
    def test_gerar_soma_o_total_e_edita(self):
        p1, p2, p3 = self.gerar_parcelas(quantidade="3", entrada="40")
        self.assertEqual(sum(p.valor for p in self.o.parcelas.all()), Decimal("3850.00"))
        self.assertEqual((p1.valor, p2.valor, p3.valor), (Decimal("1540.00"), Decimal("1155.00"), Decimal("1155.00")))
        dados = {}
        for p in (p1, p2, p3):
            dados.update({f"valor_{p.pk}": str(p.valor), f"vencimento_{p.pk}": p.vencimento.isoformat(), f"forma_{p.pk}": "PIX"})
        dados.update({f"valor_{p1.pk}": "1.000,00", f"vencimento_{p1.pk}": "2026-01-10", f"forma_{p1.pk}": "BOLETO"})
        r = self.client.post(f"/interno/orcamentos/{self.o.pk}/parcelas/", dados, **JANELA)
        self.assertTrue(r.json()["ok"], r.content)
        p1.refresh_from_db()
        self.assertEqual((p1.valor, p1.vencimento, p1.forma), (Decimal("1000.00"), date(2026, 1, 10), "BOLETO"))
        # a diferença para o total aparece na tela
        self.assertContains(self.client.get(f"/interno/orcamentos/{self.o.pk}/"), "diferen")

    def test_sugestao_a_combinar(self):
        self.o.forma_pagamento = "A_COMBINAR"
        self.o.data_prevista_entrega = date.today() + timedelta(days=20)
        self.o.save()
        s = svc.sugestao(self.o)
        self.assertEqual((s["quantidade"], s["entrada"], s["intervalo"]), (2, Decimal("50"), 20))
        self.o.forma_pagamento = "PIX"
        self.assertEqual(svc.sugestao(self.o)["quantidade"], 1)

    def test_nao_refaz_com_pagamento(self):
        self.gerar_parcelas()
        self.assertTrue(self.pagar().json()["ok"])
        r = self.client.post(f"/interno/orcamentos/{self.o.pk}/parcelas/", {"acao": "gerar", "quantidade": "1"}, **JANELA)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.o.parcelas.count(), 2)


class PagamentosTests(BasePagamentos):
    def test_registrar_com_foto_e_situacao(self):
        p1, p2 = self.gerar_parcelas()
        self.assertEqual(svc.resumo(self.o).parcelas[0].situacao, "vencida")
        r = self.pagar(comprovante=foto_jpeg(), observacao="Pix da entrada")
        self.assertTrue(r.json()["ok"], r.content)
        pg = Pagamento.objects.get()
        self.assertEqual((pg.parcela, pg.comprovante_tipo, pg.registrado_por), (p1, "image/jpeg", self.gestor))
        r = svc.resumo(self.o)
        self.assertEqual([i.situacao for i in r.parcelas], ["paga", "aberta"])
        self.assertEqual((r.pago, r.aberto), (Decimal("1925.00"), Decimal("1925.00")))
        foto = self.client.get(f"/interno/pagamentos/{pg.pk}/comprovante/")
        self.assertEqual(foto["Content-Type"], "image/jpeg")
        self.assertIn("sandbox", foto["Content-Security-Policy"])
        self.assertTrue(self.pagar(comprovante=pdf_simples(), valor="10,00").json()["ok"])

    def test_comprovantes_recusados(self):
        self.gerar_parcelas()
        svg = SimpleUploadedFile("x.svg", b'<svg xmlns="http://www.w3.org/2000/svg"><script>1</script></svg>', "image/svg+xml")
        html = SimpleUploadedFile("x.jpg", b"<html><script>alert(1)</script></html>", "image/jpeg")
        cortado = SimpleUploadedFile("x.pdf", b"%PDF-1.4\n" + b"0" * 5000, "application/pdf")
        grande = SimpleUploadedFile("x.pdf", b"%PDF-1.4\n" + b"0" * (4 * 1024 * 1024) + b"%%EOF", "application/pdf")
        for arquivo in (svg, html, cortado, grande):
            self.assertEqual(self.pagar(comprovante=arquivo).status_code, 400, arquivo.name)
        self.assertEqual(self.pagar(valor="0").status_code, 400)
        self.assertEqual(self.pagar(data=(date.today() + timedelta(days=5)).isoformat()).status_code, 400)
        self.assertFalse(Pagamento.objects.exists())

    def test_excluir_so_gestao_com_motivo_e_rastro(self):
        self.gerar_parcelas()
        self.pagar()
        pg = Pagamento.objects.get()
        vendas = get_user_model().objects.create_user("vendas", password="senha-forte-123")
        definir_funcao(vendas, "vendas")
        self.client.force_login(vendas)
        self.assertTrue(self.pagar(valor="5,00").json()["ok"])           # Vendas registra
        r = self.client.post(f"/interno/pagamentos/{pg.pk}/excluir/", {"motivo": "valor errado"}, **JANELA)
        self.assertIn(r.status_code, (302, 403))
        pg.refresh_from_db()
        self.assertFalse(pg.excluido)
        self.client.force_login(self.gestor)
        self.assertEqual(self.client.post(f"/interno/pagamentos/{pg.pk}/excluir/", {"motivo": "x"}, **JANELA).status_code, 400)
        self.assertTrue(self.client.post(f"/interno/pagamentos/{pg.pk}/excluir/", {"motivo": "Pix devolvido ao cliente"}, **JANELA).json()["ok"])
        pg.refresh_from_db()
        self.assertEqual((pg.excluido_por, pg.motivo_exclusao), (self.gestor, "Pix devolvido ao cliente"))
        self.assertTrue(Pagamento.objects.filter(pk=pg.pk).exists())       # não apaga
        self.assertEqual(svc.resumo(self.o).pago, Decimal("5.00"))
        self.assertContains(self.client.get(f"/interno/orcamentos/{self.o.pk}/"), "Pix devolvido ao cliente")

    def test_comprovante_so_para_equipe(self):
        self.gerar_parcelas()
        self.pagar(comprovante=foto_jpeg())
        pg = Pagamento.objects.get()
        self.client.logout()
        self.assertEqual(self.client.get(f"/interno/pagamentos/{pg.pk}/comprovante/").status_code, 302)


class AtrasoTests(BasePagamentos):
    def test_filtro_painel_ficha_e_dossie(self):
        self.gerar_parcelas()
        self.assertEqual(len(list(svc.orcamentos_em_atraso())), 1)
        lista = self.client.get("/interno/orcamentos/?financeiro=atraso")
        self.assertContains(lista, "Letreiro iluminado")
        totais = svc.totais_a_receber()
        self.assertEqual((totais["a_receber"], totais["em_atraso"], totais["parcelas_em_atraso"], totais["clientes_em_atraso"]),
                         (Decimal("3850.00"), Decimal("1925.00"), 1, 1))
        painel = self.client.get("/interno/")
        self.assertContains(painel, "A receber / em atraso")
        self.assertContains(painel, "1.925,00 em atraso")
        ficha = self.client.get(f"/interno/clientes/{self.cliente.pk}/")
        self.assertContains(ficha, "Pagamentos em aberto")
        self.assertContains(ficha, "Vencida há 10 dias")
        # lembrete por WhatsApp: só o link pronto
        self.assertContains(self.client.get(f"/interno/orcamentos/{self.o.pk}/"), "https://wa.me/5511900007777?text=")
        doc = self.gerar()
        dossie = self.client.get(f"/interno/contratos/{doc.pk}/dossie/")
        self.assertContains(dossie, "multa")
        self.assertContains(dossie, "IPCA não está somada")
        # 1925 + 2% (38,50) + 1% a.m. por 10 dias (6,42) = 1969,92
        self.assertContains(dossie, "1.969,92")
        self.pagar()
        self.assertFalse(svc.orcamentos_em_atraso().exists())
        self.assertNotContains(self.client.get("/interno/orcamentos/?financeiro=atraso"), "Letreiro iluminado")

    def test_sistema_registra_os_modelos(self):
        self.gerar_parcelas()
        self.pagar(comprovante=foto_jpeg())
        self.assertEqual(self.client.get("/system/core/pagamento/").status_code, 200)
        self.assertEqual(self.client.get(f"/system/core/pagamento/{Pagamento.objects.get().pk}/change/").status_code, 200)
        self.assertEqual(self.client.get("/system/core/parcela/").status_code, 200)
        self.assertEqual(self.client.get(f"/system/core/orcamento/{self.o.pk}/change/").status_code, 200)
        self.assertEqual(Parcela.objects.count(), 2)

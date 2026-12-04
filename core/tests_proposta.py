"""Proposta pelo link: envio no interno, página pública e decisão do cliente. Dados sintéticos."""
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase

from .models import ItemOrcamento, Orcamento
from .tests_clientes import gerar_cpf

CPF = gerar_cpf("321654987")


class PropostaTests(TestCase):
    def setUp(self):
        cache.clear()
        self.gestor = get_user_model().objects.create_superuser("gestor", "g@exemplo.test", "senha-forte-123")
        self.client.force_login(self.gestor)
        self.o = Orcamento.objects.create(
            usuario=self.gestor, titulo="Fachada ACM", cliente_nome="Ana Exemplo", cliente_documento=CPF,
            cliente_telefone="(11) 90000-5555", cliente_email="ana@exemplo.test", data_validade=date.today() + timedelta(days=10),
            observacoes="Instalação em horário comercial.")
        ItemOrcamento.objects.create(orcamento=self.o, descricao="Fachada em ACM", quantidade=2,
                                     valor_unitario=Decimal("1500.00"), custo_unitario=Decimal("612.34"))

    def enviar(self):
        r = self.client.post(f"/interno/orcamentos/{self.o.pk}/enviar/", {"canal": "whatsapp"})
        self.o.refresh_from_db()
        return r

    def test_quadro_de_envio_e_registro(self):
        pagina = self.client.get(f"/interno/orcamentos/{self.o.pk}/")
        self.o.refresh_from_db()
        self.assertEqual(len(self.o.token_publico), 32)
        self.assertTrue(self.o.token_publico.isalnum())
        self.assertContains(pagina, "https://wa.me/5511900005555?text=")
        self.assertContains(pagina, "/proposta/" + self.o.token_publico + "/")
        self.assertContains(pagina, "mailto:ana%40exemplo.test")
        # rascunho ainda não abre para o cliente
        self.client.logout()
        self.assertEqual(self.client.get(f"/proposta/{self.o.token_publico}/").status_code, 404)
        self.client.force_login(self.gestor)
        r = self.enviar()
        self.assertTrue(r.json()["ok"])
        self.assertEqual(self.o.status, "ENVIADO")
        self.assertIsNotNone(self.o.enviado_em)

    def test_pagina_publica_sem_dado_interno(self):
        self.client.get(f"/interno/orcamentos/{self.o.pk}/")
        self.enviar()
        self.client.logout()
        r = self.client.get(f"/proposta/{self.o.token_publico}/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Fachada em ACM")
        self.assertContains(r, "R$ 3.000,00")
        self.assertNotContains(r, "612,34")             # custo
        self.assertNotContains(r, "1.224,68")           # custo total
        self.assertNotContains(r, "Lucro")
        self.assertNotContains(r, "argem")
        self.assertNotContains(r, CPF)
        self.assertContains(r, f"{CPF[:3]}.***.***-{CPF[-2:]}")
        self.assertEqual(r["Cache-Control"], "no-store")
        self.assertEqual(r["Referrer-Policy"], "same-origin")   # no-referrer = Origin null = CSRF 403
        self.assertIn("noindex", r["X-Robots-Tag"])
        # token chutado ou de outro formato
        self.assertEqual(self.client.get("/proposta/" + "A" * 32 + "/").status_code, 404)
        self.assertEqual(self.client.get("/proposta/" + str(self.o.pk) + "/").status_code, 404)

    def publico(self):
        self.client.get(f"/interno/orcamentos/{self.o.pk}/")
        self.enviar()
        self.client.logout()
        return f"/proposta/{self.o.token_publico}/"

    def test_aprovar_confere_o_documento(self):
        url = self.publico()
        r = self.client.post(url, {"decisao": "aprovar", "nome": "Ana Exemplo", "documento": gerar_cpf("111222333"), "concordo": "1"})
        self.assertEqual(r.status_code, 400)
        self.assertContains(r, "não confere", status_code=400)
        r = self.client.post(url, {"decisao": "aprovar", "nome": "Ana", "documento": CPF, "concordo": "1"})
        self.assertContains(r, "nome completo", status_code=400)
        r = self.client.post(url, {"decisao": "aprovar", "nome": "Ana Exemplo", "documento": CPF})
        self.assertContains(r, "Li e aprovo", status_code=400)
        r = self.client.post(url, {"decisao": "aprovar", "nome": "Ana Exemplo", "documento": CPF, "concordo": "1"},
                             HTTP_USER_AGENT="Teste/1.0", REMOTE_ADDR="203.0.113.9")
        self.assertEqual(r.status_code, 302)
        self.o.refresh_from_db()
        self.assertEqual((self.o.status, self.o.resposta, self.o.respondido_por, self.o.resposta_documento),
                         ("APROVADO", "APROVOU", "Ana Exemplo", CPF))
        self.assertEqual(self.o.resposta_ip, "203.0.113.9")
        # aprovada: só consulta (sem botões) e não decide de novo
        pagina = self.client.get(url)
        self.assertNotContains(pagina, 'name="decisao"')
        self.client.post(url, {"decisao": "recusar", "nome": "Outra Pessoa"})
        self.o.refresh_from_db()
        self.assertEqual(self.o.status, "APROVADO")

    def test_ajuste_e_recusa(self):
        url = self.publico()
        r = self.client.post(url, {"decisao": "ajuste", "nome": "Ana Exemplo", "mensagem": ""})
        self.assertEqual(r.status_code, 400)
        self.client.post(url, {"decisao": "ajuste", "nome": "Ana Exemplo", "mensagem": "Trocar a cor para azul"})
        self.o.refresh_from_db()
        self.assertEqual((self.o.status, self.o.resposta), ("ENVIADO", "AJUSTE"))
        self.client.force_login(self.gestor)
        self.assertContains(self.client.get(f"/interno/orcamentos/{self.o.pk}/"), "Trocar a cor para azul")
        self.assertContains(self.client.get("/interno/orcamentos/"), "Ajuste pedido")
        self.client.logout()
        self.client.post(url, {"decisao": "recusar", "nome": "Ana Exemplo"})
        self.o.refresh_from_db()
        self.assertEqual(self.o.status, "RECUSADO")

    def test_vencida_nao_sai_e_aprovada_vai_so_para_consulta(self):
        self.o.data_validade = date.today() - timedelta(days=1)
        self.o.save()
        pagina = self.client.get(f"/interno/orcamentos/{self.o.pk}/")
        self.assertContains(pagina, "venceu")
        self.assertNotContains(pagina, "data-enviar-canal")
        r = self.client.post(f"/interno/orcamentos/{self.o.pk}/enviar/")
        self.assertEqual(r.status_code, 409)
        self.o.refresh_from_db()
        self.assertEqual(self.o.status, "RASCUNHO")

        self.o.status = "APROVADO"
        self.o.save()
        pagina = self.client.get(f"/interno/orcamentos/{self.o.pk}/")
        self.assertContains(pagina, "pelo mesmo link o cliente assina o contrato")
        r = self.client.post(f"/interno/orcamentos/{self.o.pk}/enviar/")
        self.assertEqual(r.json()["mudou"], False)
        self.o.refresh_from_db()
        self.assertEqual(self.o.status, "APROVADO")
        self.client.logout()
        publica = self.client.get(f"/proposta/{self.o.token_publico}/")
        self.assertEqual(publica.status_code, 200)
        self.assertNotContains(publica, 'name="decisao"')

    def test_envio_so_para_superusuario(self):
        from .equipe import definir_funcao
        vendas = get_user_model().objects.create_user("producao", password="senha-forte-123")
        definir_funcao(vendas, "producao")
        self.client.force_login(vendas)
        self.assertEqual(self.client.post(f"/interno/orcamentos/{self.o.pk}/enviar/").status_code, 302)
        self.assertNotContains(self.client.get(f"/interno/orcamentos/{self.o.pk}/"), "data-enviar-canal")
        self.o.refresh_from_db()
        self.assertEqual(self.o.status, "RASCUNHO")

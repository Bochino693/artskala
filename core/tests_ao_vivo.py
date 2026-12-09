"""Acompanhamento ao vivo (core/ao_vivo.py, core/views_ao_vivo.py, site/leitura.js).

O cliente abre a proposta ou o contrato e a equipe vê, quase na hora: está
lendo? quanto já leu? em que cláusula? está assinando? Só dados sintéticos.
"""
from datetime import timedelta

from django.core.cache import cache
from django.utils import timezone

from . import ao_vivo
from .models import Aviso, LeituraAoVivo
from .tests_contrato import CPF, BaseContrato, traco_png
from .tests_diario import membro

JSON = {"HTTP_ACCEPT": "application/json"}
IPHONE = {"HTTP_USER_AGENT": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X)"}


class LeituraDaPropostaTests(BaseContrato):
    def setUp(self):
        super().setUp()
        self.o.status = "ENVIADO"
        self.o.save()
        from . import proposta
        proposta.garantir_token(self.o)
        self.o.refresh_from_db()
        self.pagina = f"/proposta/{self.o.token_publico}/"
        self.batida = self.pagina + "lendo/"
        self.vendas = membro("vendas", "vendas")
        self.client.logout()

    def bater(self, sessao="sessao-teste-0001", **dados):
        corpo = {"sessao": sessao, "evento": "batida", "estado": "lendo", "progresso": "10", "segundos": "5",
                 "trecho": "O que está incluído"}
        corpo.update({k: str(v) for k, v in dados.items()})
        return self.client.post(self.batida, corpo, **IPHONE)

    def test_a_pagina_do_cliente_carrega_o_acompanhamento(self):
        pagina = self.client.get(self.pagina)
        self.assertContains(pagina, "site/leitura.js")
        self.assertContains(pagina, f'data-leitura="{self.batida}"')

    def test_batidas_viram_uma_visita_que_so_avanca(self):
        r = self.bater(evento="abriu", progresso=5, segundos=0)
        self.assertEqual(r.status_code, 204)
        leitura = LeituraAoVivo.objects.get()
        self.assertEqual((leitura.tipo, leitura.orcamento, leitura.aparelho, leitura.progresso, leitura.estado),
                         ("proposta", self.o, "iPhone", 5, "lendo"))
        # andou: progresso e tempo sobem; rolar para cima não diminui o que já leu
        LeituraAoVivo.objects.filter(pk=leitura.pk).update(aberto_em=timezone.now() - timedelta(seconds=60))
        self.bater(progresso=70, segundos=40, trecho="Condições e observações")
        self.bater(progresso=30, segundos=45, estado="preenchendo", trecho="Sua resposta")
        leitura.refresh_from_db()
        self.assertEqual((leitura.progresso, leitura.segundos, leitura.estado, leitura.trecho),
                         (70, 45, "preenchendo", "Sua resposta"))
        self.assertEqual(LeituraAoVivo.objects.count(), 1)

    def test_o_tempo_lido_nunca_passa_do_tempo_com_a_pagina_aberta(self):
        self.bater(evento="abriu")
        self.bater(segundos=99999)
        self.assertLessEqual(LeituraAoVivo.objects.get().segundos, 20)

    def test_a_equipe_conferindo_o_link_nao_conta(self):
        self.client.force_login(self.vendas)
        self.assertEqual(self.bater().status_code, 204)
        self.assertFalse(LeituraAoVivo.objects.exists())

    def test_token_errado_sessao_estranha_e_get_nao_gravam(self):
        self.assertEqual(self.client.post("/proposta/" + "x" * 32 + "/lendo/", {"sessao": "sessao-teste-0001"}).status_code, 204)
        self.assertEqual(self.bater(sessao="curta").status_code, 204)
        self.assertEqual(self.bater(sessao="<script>alert(1)</script>").status_code, 204)
        self.assertEqual(self.client.get(self.batida).status_code, 405)
        self.assertFalse(LeituraAoVivo.objects.exists())

    def test_freio_de_visitas_novas_por_hora(self):
        cache.clear()
        for n in range(ao_vivo.VISITAS_POR_HORA + 5):
            self.bater(sessao=f"sessao-teste-{n:04d}")
        self.assertEqual(LeituraAoVivo.objects.count(), ao_vivo.VISITAS_POR_HORA)

    def test_a_equipe_ve_ao_vivo_no_pulso_e_para_de_ver_quando_sai(self):
        self.bater(evento="abriu", progresso=62)
        self.client.force_login(self.vendas)
        d = self.client.get("/interno/diario/pulso/").json()
        self.assertEqual(len(d["ao_vivo"]), 1)
        v = d["ao_vivo"][0]
        self.assertEqual((v["orcamento"], v["tipo"], v["estado"], v["progresso"], v["aparelho"]),
                         (self.o.pk, "proposta", "lendo", 62, "iPhone"))
        self.assertEqual(v["frase"], "Maria está lendo a proposta")
        self.assertTrue(v["url"].endswith(f"/orcamentos/{self.o.pk}/#acompanhamento"))
        # produção vê orçamentos: também vê; quem não é da equipe nem chega ao pulso
        self.client.force_login(membro("producao", "producao"))
        self.assertEqual(len(self.client.get("/interno/diario/pulso/").json()["ao_vivo"]), 1)
        # saiu (fechou a página) ou ficou 35 s sem batida: sai do "agora"
        self.client.logout()
        self.bater(evento="saiu")
        self.client.force_login(self.vendas)
        self.assertEqual(self.client.get("/interno/diario/pulso/").json()["ao_vivo"], [])
        self.client.logout()
        self.bater(sessao="sessao-teste-0002")
        LeituraAoVivo.objects.update(visto_em=timezone.now() - timedelta(seconds=40))
        self.client.force_login(self.vendas)
        self.assertEqual(self.client.get("/interno/diario/pulso/").json()["ao_vivo"], [])

    def test_duas_abas_da_mesma_pessoa_contam_uma_vez(self):
        self.bater(sessao="sessao-teste-aba1")
        self.bater(sessao="sessao-teste-aba2")
        self.assertEqual(len(ao_vivo.agora()), 1)

    def test_o_cartao_do_orcamento_conta_a_historia(self):
        self.client.force_login(self.vendas)
        pagina = self.client.get(f"/interno/orcamentos/{self.o.pk}/")
        self.assertContains(pagina, 'id="acompanhamento"')
        self.assertContains(pagina, "Ainda não abriu")
        self.client.logout()
        self.bater(evento="abriu", progresso=40, trecho="O que está incluído")
        self.client.force_login(self.vendas)
        cartao = self.client.get(f"/interno/orcamentos/{self.o.pk}/acompanhamento/")
        self.assertEqual(cartao.status_code, 200)
        self.assertContains(cartao, 'data-vivo="1"')
        self.assertContains(cartao, "Maria está lendo a proposta")
        self.assertContains(cartao, "40% lido")
        self.assertContains(cartao, "O que está incluído")
        self.assertContains(cartao, "Abriu 1 vez")
        self.assertContains(cartao, "iPhone")
        # a lista de orçamentos marca a linha para o ponto "lendo"
        lista = self.client.get("/interno/orcamentos/")
        self.assertContains(lista, f'data-orcamento-linha="{self.o.pk}"')


class LeituraDoContratoTests(BaseContrato):
    def setUp(self):
        super().setUp()
        self.documento = self.gerar()
        self.pagina = self.link(self.documento)
        self.batida = self.pagina + "lendo/"
        self.vendas = membro("vendas", "vendas")
        self.client.logout()

    def bater(self, sessao="sessao-contrato-01", **dados):
        corpo = {"sessao": sessao, "evento": "batida", "estado": "lendo", "progresso": "10", "segundos": "5",
                 "trecho": "Do pagamento · Cláusula 4ª"}
        corpo.update({k: str(v) for k, v in dados.items()})
        return self.client.post(self.batida, corpo, **IPHONE)

    def test_a_pagina_de_assinar_carrega_o_acompanhamento_pelo_contrato(self):
        pagina = self.client.get(self.pagina, **IPHONE)
        self.assertContains(pagina, f'data-leitura="{self.batida}"')
        self.assertContains(pagina, 'data-alvo="article.contrato"')

    def test_ler_ate_o_fim_vira_aviso_uma_vez_e_assinando_aparece(self):
        self.bater(evento="abriu", progresso=0)
        LeituraAoVivo.objects.update(aberto_em=timezone.now() - timedelta(minutes=5))
        self.bater(progresso=96, segundos=250, evento="fim")
        lido = Aviso.objects.get(tipo="contrato_lido")
        self.assertEqual((lido.origem, lido.orcamento), ("cliente", self.o))
        self.assertIn("Maria leu o contrato até o fim", lido.titulo)
        self.assertIn("4 min de leitura", lido.texto)
        self.assertIn("iPhone", lido.texto)
        # outra visita lendo tudo de novo não repete o aviso
        self.bater(sessao="sessao-contrato-02", progresso=100)
        self.assertEqual(Aviso.objects.filter(tipo="contrato_lido").count(), 1)
        self.bater(sessao="sessao-contrato-02", estado="preenchendo", progresso=100)
        v = [x for x in ao_vivo.agora() if x["estado"] == "preenchendo"][0]
        self.assertEqual(v["frase"], "Maria está assinando o contrato")

    def test_o_cartao_mostra_o_contrato_e_depois_assinado(self):
        self.bater(evento="abriu", progresso=55)
        self.client.force_login(self.vendas)
        cartao = self.client.get(f"/interno/orcamentos/{self.o.pk}/acompanhamento/")
        self.assertContains(cartao, "Maria está lendo o contrato")
        self.assertContains(cartao, "Do pagamento · Cláusula 4ª")
        self.client.logout()
        r = self.client.post(self.pagina, {"nome": "Maria Exemplo Souza", "documento": CPF, "concordo": "1",
                                           "assinatura": traco_png()}, **JSON)
        self.assertTrue(r.json()["ok"], r.content)
        self.client.force_login(self.vendas)
        cartao = self.client.get(f"/interno/orcamentos/{self.o.pk}/acompanhamento/")
        self.assertContains(cartao, "Assinado em")

    def test_link_fabricado_nao_grava(self):
        self.assertEqual(self.client.post("/contrato/assinar/abc.def/lendo/", {"sessao": "sessao-contrato-01"}).status_code, 204)
        self.assertEqual(self.client.post("/contrato/testemunha/1.abc/lendo/", {"sessao": "sessao-contrato-01"}).status_code, 204)
        self.assertFalse(LeituraAoVivo.objects.exists())

    def test_a_testemunha_tambem_e_acompanhada(self):
        from . import testemunhas as tsv
        r = self.client.post(self.pagina, {"nome": "Maria Exemplo Souza", "documento": CPF, "concordo": "1",
                                           "assinatura": traco_png()}, **JSON)
        self.assertTrue(r.json()["ok"], r.content)
        from .tests_clientes import gerar_cpf
        t = tsv.indicar(self.documento, 1, nome="Joana Testemunha Exemplo", cpf=gerar_cpf("321654987"))
        token = tsv.emitir_link(t)
        pagina = self.client.get(f"/contrato/testemunha/{token}/")
        self.assertContains(pagina, f'data-leitura="/contrato/testemunha/{token}/lendo/"')
        self.client.post(f"/contrato/testemunha/{token}/lendo/", {"sessao": "sessao-testemunha1", "progresso": "30"})
        leitura = LeituraAoVivo.objects.get(tipo="testemunha")
        self.assertEqual((leitura.testemunha, leitura.orcamento), (t, self.o))
        self.assertEqual(ao_vivo.agora()[0]["frase"], "Joana (testemunha) está lendo o contrato")

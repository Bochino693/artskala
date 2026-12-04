"""Diário de bordo: movimentações, o que falta, prazos do sistema e o pulso do sino.

Só dados sintéticos.
"""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone

from . import diario
from .equipe import definir_funcao
from .models import Aviso, DocumentoAssinatura, ItemOrcamento, Orcamento
from .tests_contrato import CPF, BaseContrato, traco_png

JSON = {"HTTP_ACCEPT": "application/json"}
JANELA = {"HTTP_X_JANELA": "1"}


def membro(nome, funcao):
    user = get_user_model().objects.create_user(nome, f"{nome}@exemplo.test", "senha-forte-123", is_staff=True)
    definir_funcao(user, funcao)
    return user


class CicloDoClienteTests(BaseContrato):
    """O cliente abre, aprova e assina: cada passo vira aviso e o sino toca."""

    def setUp(self):
        super().setUp()
        self.o.status = "ENVIADO"
        self.o.save()
        from . import proposta
        proposta.garantir_token(self.o)
        self.o.refresh_from_db()
        self.url = f"/proposta/{self.o.token_publico}/"
        self.preencher_empresa()

    def tipos(self):
        return list(Aviso.objects.order_by("id").values_list("tipo", flat=True))

    def test_abre_aprova_assina_e_o_pulso_avisa(self):
        self.client.logout()
        self.client.get(self.url)
        self.client.get(self.url)                                            # 2ª vez no dia: não repete
        self.assertEqual(self.tipos(), ["proposta_aberta"])
        r = self.client.post(self.url, {"decisao": "aprovar", "nome": "Maria Exemplo Souza", "documento": CPF,
                                        "concordo": "1"})
        self.assertIn("/contrato/assinar/", r["Location"])
        aprovou = Aviso.objects.get(tipo="aprovou")
        self.assertEqual((aprovou.nivel, aprovou.origem, aprovou.orcamento, aprovou.por),
                         ("sucesso", "cliente", self.o, None))
        self.assertIn("Maria aprovou a proposta", aprovou.titulo)
        # o contrato e o link que saem sozinhos na aprovação não viram avisos repetidos
        self.assertNotIn("contrato_gerado", self.tipos())
        self.assertNotIn("link_cliente", self.tipos())
        self.client.get(r["Location"], HTTP_USER_AGENT="Mozilla/5.0 (iPhone)")
        self.assertIn("contrato_aberto", self.tipos())
        self.assertIn("iPhone", Aviso.objects.get(tipo="contrato_aberto").texto)
        r = self.client.post(r["Location"], {"nome": "Maria Exemplo Souza", "documento": CPF, "concordo": "1",
                                              "assinatura": traco_png()}, **JSON)
        self.assertTrue(r.json()["ok"], r.content)
        assinou = Aviso.objects.get(tipo="assinou")
        self.assertEqual((assinou.nivel, assinou.origem, assinou.secao), ("sucesso", "cliente", "assinaturas"))
        self.assertIn("#contrato", assinou.url)

        # a equipe (Vendas) abre a gestão: o pulso traz o "assinou" para tocar o som
        vendas = membro("vendas", "vendas")
        self.client.force_login(vendas)
        pagina = self.client.get("/interno/")
        self.assertContains(pagina, 'data-diario-pulso="/interno/diario/pulso/"')
        self.assertContains(pagina, "data-sino")
        d = self.client.get("/interno/diario/pulso/", {"desde": aprovou.pk - 1}).json()
        self.assertTrue(d["ok"])
        self.assertEqual(d["ultimo"], assinou.pk)
        self.assertEqual(d["nao_lidos"], 4)
        novo = d["novos"][-1]
        self.assertEqual((novo["tipo"], novo["nivel"], novo["recente"], novo["icone"]), ("assinou", "sucesso", True, "pen"))
        self.assertEqual(self.client.get("/interno/diario/pulso/", {"desde": assinou.pk}).json()["novos"], [])
        # abriu o sino: tudo lido
        painel = self.client.get("/interno/diario/", **JANELA)
        self.assertContains(painel, "Maria Exemplo Souza assinou o contrato")
        self.assertContains(painel, "O que falta")
        self.assertEqual(self.client.get("/interno/diario/pulso/").json()["nao_lidos"], 0)

    def test_ajuste_e_recusa_chegam_como_alerta(self):
        self.client.logout()
        self.client.post(self.url, {"decisao": "ajuste", "nome": "Maria Exemplo Souza",
                                    "mensagem": "Trocar a cor do LED para branco quente"})
        aviso = Aviso.objects.get(tipo="ajuste")
        self.assertEqual(aviso.nivel, "alerta")
        self.assertIn("branco quente", aviso.texto)
        self.client.force_login(self.gestor)
        falta = diario.pendencias(self.gestor)
        ajuste = next(p for p in falta if p["titulo"] == "O cliente pediu ajuste")
        self.assertEqual(ajuste["nivel"], "critico")
        self.assertIn("reenvie o link", ajuste["sugestao"])
        self.assertIn("branco quente", ajuste["detalhe"])

    def test_equipe_olhando_a_proposta_nao_conta_como_cliente(self):
        self.client.get(self.url)                                            # logado como a gestão (staff)
        self.assertFalse(Aviso.objects.filter(tipo="proposta_aberta").exists())


class MovimentacoesDaEquipeTests(TestCase):
    def setUp(self):
        cache.clear()
        self.gestor = get_user_model().objects.create_superuser("gestor", "g@exemplo.test", "senha-forte-123")
        self.vendas = membro("vendas", "vendas")
        self.producao = membro("producao", "producao")
        self.o = Orcamento.objects.create(usuario=self.gestor, titulo="Placa de fachada", status="ENVIADO",
                                          cliente_nome="Cliente Exemplo")
        ItemOrcamento.objects.create(orcamento=self.o, descricao="Placa de fachada", quantidade=1,
                                     valor_unitario=Decimal("1000"))

    def test_quem_fez_nao_recebe_o_proprio_aviso(self):
        self.client.force_login(self.gestor)
        r = self.client.put(f"/interno/orcamentos/{self.o.pk}/", '{"status": "APROVADO"}', content_type="application/json")
        self.assertTrue(r.json()["success"])
        aviso = Aviso.objects.get(tipo="situacao")
        self.assertEqual((aviso.por, aviso.nivel), (self.gestor, "sucesso"))
        self.assertIn("Enviado → Aprovado", aviso.titulo)
        # aprovar pela equipe já gera o contrato: as duas linhas são de quem aprovou
        self.assertEqual(set(Aviso.objects.values_list("tipo", flat=True)), {"situacao", "contrato_gerado"})
        self.assertEqual(set(Aviso.objects.values_list("por", flat=True)), {self.gestor.pk})
        self.assertEqual(diario.nao_lidos(self.gestor), 0)
        self.assertEqual(diario.nao_lidos(self.vendas), 2)
        d = diario.pulso(self.gestor, desde=0)
        self.assertNotIn("situacao", [n["tipo"] for n in d["novos"]])

    def test_pagamento_so_aparece_para_quem_cuida_de_pagamento(self):
        self.o.status = "APROVADO"
        self.o.save()
        self.client.force_login(self.gestor)
        r = self.client.post(f"/interno/orcamentos/{self.o.pk}/pagamento/", {"valor": "400,00", "forma": "PIX"}, **JANELA)
        self.assertTrue(r.json()["ok"])
        r = self.client.post(f"/interno/orcamentos/{self.o.pk}/pagamento/", {"valor": "600,00", "forma": "PIX"}, **JANELA)
        self.assertEqual(list(Aviso.objects.order_by("id").values_list("tipo", flat=True)), ["pagamento", "quitado"])
        pagamento = self.o.pagamentos.first()
        self.client.post(f"/interno/pagamentos/{pagamento.pk}/estornar/")
        self.assertEqual(Aviso.objects.get(tipo="estorno").nivel, "alerta")
        self.assertEqual(diario.nao_lidos(self.vendas), 3)
        self.assertEqual(diario.nao_lidos(self.producao), 0)             # Produção não abre Pagamentos

    def test_pedido_novo_do_site(self):
        diario.avisar("pedido_novo", "Pedido novo no site · #9", origem="cliente", nivel="sucesso", secao="pedidos")
        self.assertEqual(diario.nao_lidos(self.vendas), 1)
        self.assertEqual(diario.nao_lidos(self.producao), 0)

    def test_avisar_nunca_derruba_e_nao_repete_a_chave(self):
        self.assertIsNotNone(diario.avisar("x", "Um", chave="mesma"))
        self.assertIsNone(diario.avisar("x", "Dois", chave="mesma"))
        self.assertEqual(Aviso.objects.filter(chave="mesma").count(), 1)
        tres = diario.avisar("x", "Três", orcamento=Orcamento(titulo="sem salvar"))     # orçamento ainda sem id
        self.assertIsNone(tres.orcamento)

    def test_marcar_lidos_nao_passa_do_ultimo(self):
        a = diario.avisar("x", "Um")
        diario.marcar_lidos(self.vendas, 999999)
        self.assertEqual(diario.visto_ate(self.vendas), a.pk)
        diario.marcar_lidos(self.vendas, "abc")                          # lixo não quebra
        self.assertEqual(diario.visto_ate(self.vendas), a.pk)

    def test_pulso_sem_login_responde_401(self):
        r = self.client.get("/interno/diario/pulso/")
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r["Cache-Control"], "no-store, private")

    def test_pagina_do_diario_com_filtro(self):
        diario.avisar("proposta_aberta", "Cliente abriu a proposta", origem="cliente")
        diario.avisar("link_venceu", "Link venceu", origem="sistema", nivel="alerta", secao="assinaturas")
        self.client.force_login(self.vendas)
        pagina = self.client.get("/interno/diario/")
        self.assertContains(pagina, "Diário de bordo")
        self.assertContains(pagina, "Cliente abriu a proposta")
        self.assertContains(pagina, "Testar o som")
        so_sistema = self.client.get("/interno/diario/", {"origem": "sistema"})
        self.assertContains(so_sistema, "Link venceu")
        self.assertNotContains(so_sistema, "Cliente abriu a proposta")
        self.assertEqual(diario.nao_lidos(self.vendas), 0)               # abriu a página: lido


class OQueFaltaTests(TestCase):
    def setUp(self):
        cache.clear()
        self.gestor = get_user_model().objects.create_superuser("gestor", "g@exemplo.test", "senha-forte-123")
        self.hoje = timezone.localdate()

    def orcamento(self, titulo, status, **extra):
        o = Orcamento.objects.create(usuario=self.gestor, titulo=titulo, status=status, cliente_nome="Cliente Exemplo",
                                     cliente_telefone="(11) 90000-1111", **extra)
        ItemOrcamento.objects.create(orcamento=o, descricao=titulo, quantidade=1, valor_unitario=Decimal("800"))
        return o

    def titulos(self):
        cache.clear()
        return {p["titulo"]: p for p in diario.pendencias(self.gestor)}

    def test_cada_situacao_tem_sugestao_e_botao(self):
        rascunho = self.orcamento("Adesivo de vitrine", "RASCUNHO")
        vencida = self.orcamento("Totem", "ENVIADO", data_validade=self.hoje - timedelta(days=2))
        vencendo = self.orcamento("Placa PVC", "ENVIADO", data_validade=self.hoje + timedelta(days=1))
        aprovado = self.orcamento("Luminoso", "APROVADO")
        falta = self.titulos()
        self.assertEqual(falta["Proposta pronta para enviar"]["orcamento"], rascunho.pk)
        self.assertIn("#envio-proposta", falta["Proposta pronta para enviar"]["url"])
        self.assertEqual(falta["Proposta vencida sem resposta"]["nivel"], "critico")
        self.assertTrue(falta["Proposta vencida sem resposta"]["janela"])                  # abre a Situação na janela
        self.assertEqual(falta["Proposta vencida sem resposta"]["orcamento"], vencida.pk)
        self.assertEqual(falta["Proposta vence amanhã"]["orcamento"], vencendo.pk)
        self.assertEqual(falta["Aprovado, mas sem contrato"]["orcamento"], aprovado.pk)
        receber = falta["Falta receber R$ 800,00"]
        self.assertEqual((receber["janela"], receber["acao"]), (True, "Registrar pagamento"))
        self.assertIn(f"/orcamentos/{aprovado.pk}/pagamento/", receber["url"])
        for p in falta.values():
            self.assertTrue(p["sugestao"] and p["acao"] and p["url"], p)
        # do mais urgente para o menos
        niveis = [p["nivel"] for p in diario.pendencias(self.gestor)]
        self.assertEqual(niveis, sorted(niveis, key=diario.ORDEM.get))
        # o painel do sino mostra a sugestão e o botão
        self.client.force_login(self.gestor)
        painel = self.client.get("/interno/diario/", **JANELA)
        self.assertContains(painel, "Ligue para o cliente")
        self.assertContains(painel, f'data-janela="/interno/orcamentos/{aprovado.pk}/pagamento/"')

    def test_so_mao_de_obra_vira_pendencia(self):
        o = Orcamento.objects.create(usuario=self.gestor, titulo="Serviço", status="RASCUNHO", cliente_nome="Cliente")
        ItemOrcamento.objects.create(orcamento=o, descricao="Mão de obra", quantidade=1, valor_unitario=Decimal("300"))
        falta = self.titulos()
        self.assertIn("O item é só “mão de obra”", falta)
        self.assertNotIn("Proposta pronta para enviar", falta)

    def test_contrato_sem_link_e_link_vencido(self):
        from . import documento_assinatura as contratos
        o = self.orcamento("Fachada", "APROVADO")
        doc, _ = contratos.preparar(o, self.gestor)
        self.assertIn("Contrato pronto: falta mandar o link", self.titulos())
        contratos.emitir_link(doc, canal="whatsapp")
        self.assertIn("Esperando o cliente assinar", self.titulos())
        DocumentoAssinatura.objects.filter(pk=doc.pk).update(ultimo_link_em=timezone.now() - timedelta(hours=25))
        self.assertIn("O link de assinatura venceu", self.titulos())

    def test_quem_nao_abre_a_tela_nao_ve(self):
        self.orcamento("Luminoso", "APROVADO")
        producao = membro("producao", "producao")
        cache.clear()
        titulos = [p["titulo"] for p in diario.pendencias(producao)]
        self.assertNotIn("Falta receber R$ 800,00", titulos)                # pagamentos: gestão e vendas
        self.assertNotIn("Dados do contrato incompletos", titulos)          # só a gestão


class PrazosDoSistemaTests(TestCase):
    def setUp(self):
        cache.clear()
        self.gestor = get_user_model().objects.create_superuser("gestor", "g@exemplo.test", "senha-forte-123")

    def test_link_e_proposta_vencidos_viram_aviso_uma_vez(self):
        from . import documento_assinatura as contratos
        hoje = timezone.localdate()
        o = Orcamento.objects.create(usuario=self.gestor, titulo="Fachada", status="APROVADO", cliente_nome="Cliente Exemplo")
        ItemOrcamento.objects.create(orcamento=o, descricao="Fachada", quantidade=1, valor_unitario=Decimal("900"))
        doc, _ = contratos.preparar(o, self.gestor)
        contratos.emitir_link(doc, canal="whatsapp")
        DocumentoAssinatura.objects.filter(pk=doc.pk).update(ultimo_link_em=timezone.now() - timedelta(hours=26))
        p = Orcamento.objects.create(usuario=self.gestor, titulo="Totem", status="ENVIADO", cliente_nome="Outro Cliente",
                                     data_validade=hoje - timedelta(days=1))
        velha = Orcamento.objects.create(usuario=self.gestor, titulo="Antiga", status="ENVIADO", cliente_nome="Fulano",
                                         data_validade=hoje - timedelta(days=30))
        amanha = Orcamento.objects.create(usuario=self.gestor, titulo="Placa", status="ENVIADO", cliente_nome="Beltrano",
                                          data_validade=hoje + timedelta(days=1))
        diario.varrer_prazos(forcar=True)
        diario.varrer_prazos(forcar=True)
        venceu = Aviso.objects.get(tipo="link_venceu")
        self.assertEqual((venceu.nivel, venceu.origem, venceu.orcamento), ("alerta", "sistema", o))
        self.assertLess(venceu.criado, timezone.now() - timedelta(hours=1))   # na hora em que venceu
        self.assertFalse(diario.para_json(venceu)["recente"])                # antigo: não toca som
        self.assertEqual(Aviso.objects.get(tipo="proposta_venceu").orcamento, p)
        self.assertEqual(Aviso.objects.get(tipo="proposta_vence").orcamento, amanha)
        self.assertFalse(Aviso.objects.filter(orcamento=velha).exists())    # velho demais: não inunda
        prazos = ("link_venceu", "proposta_venceu", "proposta_vence", "entrega")
        self.assertEqual(Aviso.objects.filter(tipo__in=prazos).count(), 3)
        # link novo, venceu de novo: outro aviso
        contratos.emitir_link(doc, canal="whatsapp")
        DocumentoAssinatura.objects.filter(pk=doc.pk).update(ultimo_link_em=timezone.now() - timedelta(hours=25))
        diario.varrer_prazos(forcar=True)
        self.assertEqual(Aviso.objects.filter(tipo="link_venceu").count(), 2)

    def test_varredura_roda_no_pulso_no_maximo_a_cada_90s(self):
        hoje = timezone.localdate()
        Orcamento.objects.create(usuario=self.gestor, titulo="Totem", status="ENVIADO", cliente_nome="Cliente",
                                 data_validade=hoje - timedelta(days=1))
        diario.pulso(self.gestor)
        self.assertEqual(Aviso.objects.filter(tipo="proposta_venceu").count(), 1)
        Orcamento.objects.create(usuario=self.gestor, titulo="Outro", status="ENVIADO", cliente_nome="Cliente",
                                 data_validade=hoje - timedelta(days=1))
        diario.pulso(self.gestor)                                           # dentro dos 90 s: não varre
        self.assertEqual(Aviso.objects.filter(tipo="proposta_venceu").count(), 1)

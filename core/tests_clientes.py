"""Clientes do comercial: validações, migração dos orçamentos, telas e ligação com o orçamento.

Só dados sintéticos: os CPFs/CNPJs são gerados aqui pelo cálculo dos dígitos.
"""
import importlib

from django.contrib.auth import get_user_model
from django.test import TestCase

from .models import Cliente, Orcamento


def _dv(base, pesos):
    resto = sum(int(c) * p for c, p in zip(base, pesos)) % 11
    return "0" if resto < 2 else str(11 - resto)


def gerar_cpf(base9):
    d1 = _dv(base9, range(10, 1, -1))
    return base9 + d1 + _dv(base9 + d1, range(11, 1, -1))


def gerar_cnpj(base12):
    d1 = _dv(base12, (5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2))
    return base12 + d1 + _dv(base12 + d1, (6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2))


CPF_A = gerar_cpf("100200300")
CPF_B = gerar_cpf("400500600")
CNPJ_A = gerar_cnpj("112223330001")


class ValidacoesTests(TestCase):
    def test_documentos(self):
        from .validacoes import (documento_valido, formatar_documento, formatar_telefone, mascarar_documento,
                                 telefone_valido, whatsapp_internacional)
        self.assertTrue(documento_valido(CPF_A))
        self.assertTrue(documento_valido(formatar_documento(CNPJ_A)))
        self.assertFalse(documento_valido(CPF_A[:-1] + str((int(CPF_A[-1]) + 1) % 10)))
        self.assertFalse(documento_valido("111.111.111-11"))
        self.assertFalse(documento_valido("123"))
        self.assertEqual(formatar_documento(CPF_A), f"{CPF_A[:3]}.{CPF_A[3:6]}.{CPF_A[6:9]}-{CPF_A[9:]}")
        self.assertEqual(mascarar_documento(CPF_A), f"{CPF_A[:3]}.***.***-{CPF_A[-2:]}")
        self.assertEqual(mascarar_documento(CNPJ_A), f"{CNPJ_A[:2]}.***.***/****-{CNPJ_A[-2:]}")
        self.assertEqual(formatar_telefone("11900001111"), "(11) 90000-1111")
        self.assertTrue(telefone_valido("(11) 3000-1111"))
        self.assertFalse(telefone_valido("9000-1111"))
        self.assertEqual(whatsapp_internacional("(11) 90000-1111"), "5511900001111")


class MigracaoClientesTests(TestCase):
    """A migração 0014: agrupa por CPF/CNPJ, senão telefone, senão e-mail; nunca só pelo nome."""

    def setUp(self):
        self.user = get_user_model().objects.create_user("autor")
        self.vincular = importlib.import_module("core.migrations.0014_clientes_dos_orcamentos").vincular

    def orc(self, **dados):
        return Orcamento.objects.create(usuario=self.user, titulo="Fachada", **dados)

    def test_agrupa_e_e_idempotente(self):
        a1 = self.orc(cliente_nome="Ana Teste", cliente_documento=CPF_A, cliente_telefone="(11) 90000-1111",
                      cep="01000-000", endereco="Rua Um", cidade="São Paulo", uf="SP")
        a2 = self.orc(cliente_nome="Ana T.", cliente_documento=CPF_A[:3] + "." + CPF_A[3:6] + "." + CPF_A[6:9] + "-" + CPF_A[9:])
        a3 = self.orc(cliente_nome="Ana (sem doc)", cliente_telefone="+55 11 90000-1111")
        b1 = self.orc(cliente_nome="Bruno", cliente_documento=CPF_B, cliente_telefone="11900009999")
        e1 = self.orc(cliente_nome="Carla", cliente_email="Carla@Exemplo.test ")
        e2 = self.orc(cliente_nome="Carla Silva", cliente_email="carla@exemplo.test")
        n1 = self.orc(cliente_nome="João")
        n2 = self.orc(cliente_nome="João")
        apagado = self.orc(cliente_nome="Excluído", cliente_documento=gerar_cpf("700800900"), ativo=False)

        criados, ligados = self.vincular(Cliente, Orcamento)
        self.assertEqual((criados, ligados), (3, 6))
        for o in (a1, a2, a3, b1, e1, e2, n1, n2, apagado):
            o.refresh_from_db()
        # mesmo CPF (com e sem máscara) e o telefone sem documento: um cliente só
        self.assertEqual(a1.cliente_id, a2.cliente_id)
        self.assertEqual(a1.cliente_id, a3.cliente_id)
        # outro CPF com o mesmo telefone: outro cliente
        self.assertNotEqual(b1.cliente_id, a1.cliente_id)
        # e-mail igual sem diferença de maiúsculas
        self.assertEqual(e1.cliente_id, e2.cliente_id)
        # só o nome: fica sem cliente (nunca agrupa por nome)
        self.assertIsNone(n1.cliente_id)
        self.assertIsNone(n2.cliente_id)
        self.assertIsNone(apagado.cliente_id)

        ana = a1.cliente
        self.assertEqual(ana.documento, CPF_A)
        self.assertEqual(ana.telefone, "11900001111")
        self.assertEqual(ana.cidade, "São Paulo")
        self.assertEqual(e1.cliente.email, "carla@exemplo.test")

        # rodar de novo não duplica
        self.assertEqual(self.vincular(Cliente, Orcamento), (0, 0))
        self.assertEqual(Cliente.objects.count(), 3)

    def test_telefone_de_dois_clientes_nao_adivinha(self):
        a = self.orc(cliente_nome="Ana", cliente_documento=CPF_A, cliente_telefone="11900001111")
        b = self.orc(cliente_nome="Bruno", cliente_documento=CPF_B, cliente_telefone="11900001111")
        so_tel = self.orc(cliente_nome="Alguém", cliente_telefone="(11) 90000-1111")
        self.vincular(Cliente, Orcamento)
        for o in (a, b, so_tel):
            o.refresh_from_db()
        self.assertNotEqual(a.cliente_id, b.cliente_id)
        self.assertIsNone(so_tel.cliente_id)
        self.assertEqual(Cliente.objects.count(), 2)

    def test_cnpj_vira_empresa(self):
        o = self.orc(cliente_nome="Loja Exemplo Ltda", cliente_documento=CNPJ_A)
        self.vincular(Cliente, Orcamento)
        o.refresh_from_db()
        self.assertEqual(o.cliente.tipo, "PJ")


class MigracaoClientesSemClienteTests(TestCase):
    """A migração 0022: todo orçamento sem cliente ganha cadastro, inclusive o que só tem o nome."""

    def setUp(self):
        self.user = get_user_model().objects.create_user("autor")
        self.vincular = importlib.import_module("core.migrations.0022_clientes_dos_orcamentos_sem_cliente").vincular

    def orc(self, **dados):
        return Orcamento.objects.create(usuario=self.user, titulo="Fachada", **dados)

    def test_so_o_nome_ganha_cadastro_e_e_idempotente(self):
        real = self.orc(cliente_nome="  Restaurante   Exemplo ", endereco="Rua Dois", numero="20", cidade="Santos", uf="SP")
        joao1 = self.orc(cliente_nome="João")
        joao2 = self.orc(cliente_nome="João")
        com_cpf = self.orc(cliente_nome="Ana", cliente_documento=CPF_A)
        ja_ligado = self.orc(cliente_nome="Bruno", cliente=Cliente.objects.create(nome="Bruno"))
        vazio = self.orc()
        apagado = self.orc(cliente_nome="Excluído", ativo=False)

        criados, ligados = self.vincular(Cliente, Orcamento)
        self.assertEqual((criados, ligados), (4, 4))
        for o in (real, joao1, joao2, com_cpf, ja_ligado, vazio, apagado):
            o.refresh_from_db()
        self.assertEqual(real.cliente.nome, "Restaurante Exemplo")
        self.assertEqual((real.cliente.endereco, real.cliente.numero, real.cliente.cidade), ("Rua Dois", "20", "Santos"))
        self.assertEqual(real.cliente.criado_por, self.user)
        self.assertNotEqual(joao1.cliente_id, joao2.cliente_id)        # nunca junta só pelo nome
        self.assertEqual(com_cpf.cliente.documento, CPF_A)
        self.assertEqual(ja_ligado.cliente.nome, "Bruno")
        self.assertIsNone(vazio.cliente_id)
        self.assertIsNone(apagado.cliente_id)
        self.assertEqual(self.vincular(Cliente, Orcamento), (0, 0))

    def test_acha_o_cadastro_que_ja_existe(self):
        existente = Cliente.objects.create(nome="Ana", telefone="11900001111")
        o = self.orc(cliente_nome="Ana Paula", cliente_telefone="(11) 90000-1111", endereco="Rua Três", cidade="São Paulo")
        self.assertEqual(self.vincular(Cliente, Orcamento), (0, 1))
        o.refresh_from_db()
        existente.refresh_from_db()
        self.assertEqual(o.cliente, existente)
        self.assertEqual(existente.endereco, "Rua Três")      # completa o endereço que faltava


class TelaClientesTests(TestCase):
    def setUp(self):
        self.gestor = get_user_model().objects.create_superuser("gestor", "g@exemplo.test", "senha-forte-123")
        self.client.force_login(self.gestor)

    def test_cadastrar_com_mascara_e_abrir(self):
        r = self.client.post("/interno/clientes/", {
            "tipo": "PF", "nome": "  Maria   Teste ", "documento": CPF_A[:3] + "." + CPF_A[3:6] + "." + CPF_A[6:9] + "-" + CPF_A[9:],
            "telefone": "(11) 90000-2222", "email": "Maria@Exemplo.TEST", "cep": "01000000", "uf": "sp"})
        self.assertEqual(r.status_code, 302)
        c = Cliente.objects.get()
        self.assertEqual((c.nome, c.documento, c.telefone, c.email, c.cep, c.uf),
                         ("Maria Teste", CPF_A, "11900002222", "maria@exemplo.test", "01000-000", "SP"))
        pagina = self.client.get(r["Location"])
        self.assertContains(pagina, "Maria Teste")
        self.assertContains(pagina, "Completar cadastro")      # sem endereço
        lista = self.client.get("/interno/clientes/?q=90000")
        self.assertContains(lista, "Maria Teste")
        self.assertContains(self.client.get("/interno/clientes/?q=" + CPF_A[:5]), "Maria Teste")

    def test_documento_invalido_e_repetido_marcam_o_campo(self):
        r = self.client.post("/interno/clientes/", {"tipo": "PF", "nome": "Teste", "documento": "123.456.789-00"})
        self.assertEqual(r.status_code, 400)
        self.assertContains(r, "com-erro", status_code=400)
        self.assertContains(r, "CPF inválido", status_code=400)
        Cliente.objects.create(nome="Primeiro", documento=CPF_B)
        r = self.client.post("/interno/clientes/", {"tipo": "PF", "nome": "Segundo", "documento": CPF_B})
        self.assertContains(r, "Já existe um cliente", status_code=400)
        self.assertEqual(Cliente.objects.count(), 1)

    def test_cnpj_vira_empresa_e_edicao(self):
        c = Cliente.objects.create(nome="Loja")
        r = self.client.post(f"/interno/clientes/{c.pk}/", {"tipo": "PF", "nome": "Loja Exemplo", "documento": CNPJ_A})
        self.assertEqual(r.status_code, 302)
        c.refresh_from_db()
        self.assertEqual((c.tipo, c.documento), ("PJ", CNPJ_A))

    def test_so_superusuario(self):
        from .equipe import definir_funcao
        vendas = get_user_model().objects.create_user("producao", password="senha-forte-123")
        definir_funcao(vendas, "producao")
        self.client.force_login(vendas)
        self.assertEqual(self.client.get("/interno/clientes/").status_code, 302)
        self.assertNotContains(self.client.get("/interno/"), 'href="/interno/clientes/"')
        self.client.logout()
        self.assertEqual(self.client.get("/interno/clientes/").status_code, 302)
        self.client.force_login(self.gestor)
        self.assertContains(self.client.get("/interno/"), 'href="/interno/clientes/"')

    def test_busca_rapida_acha_cliente(self):
        c = Cliente.objects.create(nome="Padaria Exemplo", telefone="11900003333")
        r = self.client.get("/interno/buscar/?q=Padaria").json()
        self.assertTrue(any(i["tipo"] == "Cliente" for i in r["resultados"]))
        r = self.client.get("/interno/buscar/?q=CLI-%06d" % c.pk).json()
        self.assertTrue(r["exato"])


class OrcamentoComClienteTests(TestCase):
    def setUp(self):
        self.gestor = get_user_model().objects.create_superuser("gestor", "g@exemplo.test", "senha-forte-123")
        self.client.force_login(self.gestor)

    def dados(self, **extra):
        base = {"titulo": "Letreiro", "tipo": "MISTO", "desconto_percentual": "0", "forma_pagamento": "PIX",
                "item_produto[]": [""], "item_projeto[]": [""], "item_descricao[]": ["Letreiro em ACM"],
                "item_data[]": [""], "item_quantidade[]": ["1"], "item_valor[]": ["1.000,00"], "item_custo[]": ["400,00"]}
        base.update(extra)
        return base

    def test_cria_cliente_novo_e_depois_reaproveita(self):
        r = self.client.post("/interno/orcamentos/", self.dados(cliente_nome="Dona Teste", cliente_telefone="11 90000-4444"))
        self.assertEqual(r.status_code, 302)
        o = Orcamento.objects.get()
        self.assertEqual(o.cliente.nome, "Dona Teste")
        self.assertEqual(o.cliente_telefone, "(11) 90000-4444")
        self.client.post("/interno/orcamentos/", self.dados(titulo="Toldo", cliente_nome="D. Teste", cliente_telefone="(11) 90000-4444"))
        self.assertEqual(Cliente.objects.count(), 1)
        self.assertEqual(Orcamento.objects.filter(cliente=o.cliente).count(), 2)

    def test_escolhe_cliente_existente(self):
        c = Cliente.objects.create(nome="Cliente Escolhido", documento=CPF_B)
        r = self.client.post("/interno/orcamentos/", self.dados(cliente=str(c.pk), cliente_nome="Cliente Escolhido",
                                                                cliente_documento=CPF_B, cep="01000-000", cidade="São Paulo"))
        self.assertEqual(r.status_code, 302)
        o = Orcamento.objects.get()
        self.assertEqual(o.cliente_id, c.pk)
        c.refresh_from_db()
        self.assertEqual(c.cidade, "São Paulo")       # cadastro completado com o orçamento
        pagina = self.client.get(f"/interno/orcamentos/?novo=1&cliente={c.pk}")
        self.assertContains(pagina, "Cliente Escolhido")
        self.assertContains(self.client.get(f"/interno/clientes/{c.pk}/"), "Letreiro")

    def test_editar_no_orcamento_atualiza_o_cadastro(self):
        c = Cliente.objects.create(nome="Cliente Antigo", telefone="11900005555", email="antigo@exemplo.test")
        outro = Cliente.objects.create(nome="Outra Pessoa", documento=CPF_A)
        # escolhido agora: o que está na tela vale (nome, celular e e-mail novos)
        self.client.post("/interno/orcamentos/", self.dados(cliente=str(c.pk), cliente_nome="Cliente Novo Nome",
                                                            cliente_telefone="(11) 90000-6666",
                                                            cliente_email="novo@exemplo.test"))
        o = Orcamento.objects.get()
        c.refresh_from_db()
        self.assertEqual((c.nome, c.telefone, c.email), ("Cliente Novo Nome", "11900006666", "novo@exemplo.test"))
        # o cadastro muda por fora; editar o orçamento SEM mexer no celular não volta o número antigo
        Cliente.objects.filter(pk=c.pk).update(telefone="11900007777")
        r = self.client.post(f"/interno/orcamentos/{o.pk}/", self.dados(
            cliente=str(c.pk), cliente_nome="Cliente Novo Nome", cliente_telefone="(11) 90000-6666",
            cliente_email="trocado@exemplo.test"), follow=True)
        c.refresh_from_db()
        self.assertEqual(c.telefone, "11900007777")
        self.assertEqual(c.email, "trocado@exemplo.test")
        self.assertContains(r, "Cadastro do cliente atualizado")
        # o CPF de OUTRO cliente não é tomado
        self.client.post(f"/interno/orcamentos/{o.pk}/", self.dados(
            cliente=str(c.pk), cliente_nome="Cliente Novo Nome", cliente_documento=CPF_A))
        c.refresh_from_db()
        self.assertEqual(c.documento, "")
        self.assertEqual(Cliente.objects.get(pk=outro.pk).documento, CPF_A)

    def test_so_o_nome_cria_cliente_e_mostra_o_nome_na_mensagem(self):
        r = self.client.post("/interno/orcamentos/", self.dados(cliente_nome="Bolos e Vinhos Exemplo"), follow=True)
        o = Orcamento.objects.get()
        self.assertEqual(o.cliente.nome, "Bolos e Vinhos Exemplo")
        self.assertContains(r, "Cliente novo salvo em Clientes: Bolos e Vinhos Exemplo")
        # na tela do orçamento o nome leva ao cadastro (para editar)
        self.assertContains(r, f'href="/interno/clientes/{o.cliente_id}/"')

    def test_novo_pela_janela_abre_o_orcamento(self):
        r = self.client.post("/interno/orcamentos/", self.dados(cliente_nome="Pela Janela"), HTTP_X_JANELA="1")
        o = Orcamento.objects.get()
        self.assertEqual(r.json(), {"ok": True, "redirect": f"/interno/orcamentos/{o.pk}/"})

    def test_documento_invalido_nao_salva(self):
        r = self.client.post("/interno/orcamentos/", self.dados(cliente_nome="X", cliente_documento="111.111.111-11"))
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Orcamento.objects.count(), 0)

    def test_sem_dados_de_cliente_nao_cria(self):
        self.client.post("/interno/orcamentos/", self.dados())
        self.assertIsNone(Orcamento.objects.get().cliente_id)
        self.assertEqual(Cliente.objects.count(), 0)

    def test_busca_de_clientes_para_o_orcamento(self):
        Cliente.objects.create(nome="Oficina Exemplo", documento=CNPJ_A, telefone="1130001111")
        dados = self.client.get("/interno/clientes/buscar/?q=oficina").json()["clientes"]
        self.assertEqual(dados[0]["nome"], "Oficina Exemplo")
        self.assertEqual(dados[0]["telefone"], "(11) 3000-1111")
        self.assertIn("/", dados[0]["documento"])

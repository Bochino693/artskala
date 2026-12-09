"""O "jeito de app" da gestão: ícones, navegação, janelas (modais) e o Sistema. Dados sintéticos."""
from django.contrib.auth import get_user_model
from django.test import TestCase

from .models import Cliente
from .tests_clientes import gerar_cpf


class BaseAppTests(TestCase):
    def setUp(self):
        self.gestor = get_user_model().objects.create_superuser("gestor", "g@exemplo.test", "senha-forte-123")
        self.client.force_login(self.gestor)

    def test_estrutura_de_app(self):
        r = self.client.get("/interno/")
        html = r.content.decode()
        self.assertIn('class="barra-app"', html)                    # barra de baixo do celular
        self.assertIn("gestao/app/icones.svg?v=", html)             # ícones SVG com versão do conteúdo
        self.assertIn('<use href="/static/gestao/app/icones.svg?v=', html)
        self.assertNotIn("--tinta: #11161b", html)                  # o CSS base não vem mais dentro de cada página
        self.assertRegex(html, r'gestao/app\.css\?v=[0-9a-f]{10}|gestao/app/interno\.css\?v=[0-9a-f]{10}')
        self.assertIn('href="/system/"', html)                      # o Sistema no menu (só Gestão)

    def test_icone_e_estatico(self):
        from django.template import Context, Template
        saida = Template('{% load artskala %}{% icone "people" "x" "Clientes" %}{% estatico "gestao/app.css" %}').render(Context())
        self.assertIn('aria-label="Clientes"', saida)
        self.assertIn("#people", saida)
        self.assertRegex(saida, r"/static/gestao/app\.css\?v=[0-9a-f]{10}")

    def test_sistema_pelo_interno(self):
        r = self.client.get("/interno/system/")
        self.assertEqual((r.status_code, r["Location"]), (302, "/system/"))

    def test_login_da_equipe_leve(self):
        self.client.logout()
        r = self.client.get("/interno/login/")
        self.assertContains(r, "ondas.webp")
        self.assertNotContains(r, "back-art.png")                   # a imagem de 1,5 MB saiu do login


class JanelaClienteTests(TestCase):
    def setUp(self):
        self.gestor = get_user_model().objects.create_superuser("gestor", "g@exemplo.test", "senha-forte-123")
        self.client.force_login(self.gestor)
        self.janela = {"HTTP_X_JANELA": "1"}

    def test_novo_cliente_na_janela(self):
        r = self.client.get("/interno/clientes/novo/", **self.janela)
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, "<html")                          # só o pedaço do formulário
        self.assertContains(r, 'name="documento"')
        r = self.client.post("/interno/clientes/novo/", {"tipo": "PF", "nome": "Nova Pessoa", "documento": "111.111.111-11"}, **self.janela)
        self.assertEqual(r.status_code, 400)
        self.assertContains(r, "com-erro", status_code=400)
        cpf = gerar_cpf("147258369")
        r = self.client.post("/interno/clientes/novo/", {"tipo": "PF", "nome": "Nova Pessoa", "documento": cpf}, **self.janela)
        d = r.json()
        self.assertTrue(d["ok"])
        self.assertIn("#lista-clientes", d["atualizar"])
        c = Cliente.objects.get()
        self.assertEqual((c.documento, c.criado_por), (cpf, self.gestor))

    def test_editar_e_sem_javascript(self):
        c = Cliente.objects.create(nome="Antiga")
        r = self.client.post(f"/interno/clientes/{c.pk}/editar/", {"tipo": "PF", "nome": "Nome Novo"}, **self.janela)
        self.assertTrue(r.json()["ok"])
        c.refresh_from_db()
        self.assertEqual(c.nome, "Nome Novo")
        # sem a janela (sem JS) o link leva às páginas de sempre
        self.assertEqual(self.client.get(f"/interno/clientes/{c.pk}/editar/")["Location"], f"/interno/clientes/{c.pk}/")
        self.assertEqual(self.client.get("/interno/clientes/novo/")["Location"], "/interno/clientes/?novo=1")
        r = self.client.post("/interno/clientes/novo/", {"tipo": "PF", "nome": "Sem Js"})
        self.assertEqual(r.status_code, 302)

    def test_so_gestao(self):
        from .equipe import definir_funcao
        vendas = get_user_model().objects.create_user("producao", password="senha-forte-123")
        definir_funcao(vendas, "producao")
        self.client.force_login(vendas)
        self.assertEqual(self.client.get("/interno/clientes/novo/", **self.janela).status_code, 302)
        self.assertEqual(self.client.post("/interno/clientes/novo/", {"nome": "X"}, **self.janela).status_code, 302)
        self.assertFalse(Cliente.objects.exists())
        self.assertNotContains(self.client.get("/interno/"), 'href="/system/"')


class TelasDeAppTests(TestCase):
    """As ações frequentes abrem em janela/folha e as listas se atualizam sem recarregar."""

    def setUp(self):
        from decimal import Decimal
        from .models import ItemOrcamento, Orcamento
        self.gestor = get_user_model().objects.create_superuser("gestor", "g@exemplo.test", "senha-forte-123")
        self.client.force_login(self.gestor)
        self.o = Orcamento.objects.create(usuario=self.gestor, titulo="Toldo", status="APROVADO", cliente_nome="Fulano Teste")
        ItemOrcamento.objects.create(orcamento=self.o, descricao="Toldo", quantidade=1, valor_unitario=Decimal("900"))

    def test_status_em_folha_de_chips(self):
        pagina = self.client.get(f"/interno/orcamentos/{self.o.pk}/")
        self.assertContains(pagina, f"/interno/orcamentos/{self.o.pk}/situacao/")    # o botão Situação abre a janela
        janela = self.client.get(f"/interno/orcamentos/{self.o.pk}/situacao/", HTTP_X_JANELA="1")
        self.assertContains(janela, 'data-mudar-status="RECUSADO"')
        self.assertNotContains(pagina, 'id="seletor-status"')
        r = self.client.put(f"/interno/orcamentos/{self.o.pk}/", data='{"status": "ENVIADO"}', content_type="application/json")
        self.assertTrue(r.json()["success"])
        self.o.refresh_from_db()
        self.assertEqual(self.o.status, "ENVIADO")

    def test_gerar_contrato_vai_pelo_post_normal(self):
        from .models import DadosContrato
        from .tests_clientes import gerar_cnpj
        DadosContrato.objects.create(razao_social="Empresa Fictícia Ltda", cnpj=gerar_cnpj("123123120001"), cidade_foro="Cidade Exemplo")
        pagina = self.client.get(f"/interno/orcamentos/{self.o.pk}/").content.decode()
        self.assertIn("data-janela-normal", pagina)            # confirmação + POST normal (não vai por fetch)

    def test_listas_com_trecho_trocavel(self):
        Cliente.objects.create(nome="Cliente Lista")
        for url, trecho in (("/interno/clientes/", "lista-clientes"), ("/interno/orcamentos/", "lista-orcamentos"),
                            ("/interno/assinaturas/", "lista-assinaturas")):
            html = self.client.get(url, HTTP_X_TRECHO="1").content.decode()
            self.assertIn(f'id="{trecho}"', html, url)
            self.assertIn("data-trocar=", html, url)
        filtrado = self.client.get("/interno/orcamentos/?status=RECUSADO").content.decode()
        self.assertNotIn("Toldo", filtrado.split('id="lista-orcamentos"')[1])


class ModoEscuroTests(TestCase):
    def setUp(self):
        self.gestor = get_user_model().objects.create_superuser("gestor", "g@exemplo.test", "senha-forte-123")
        self.client.force_login(self.gestor)

    def test_troca_no_menu_e_no_perfil(self):
        html = self.client.get("/interno/").content.decode()
        self.assertIn('id="folha-tema"', html)
        self.assertIn('data-tema-escolher="escuro"', html)
        self.assertIn('localStorage.getItem("ak-tema")', html)            # aplicado antes de desenhar
        self.assertContains(self.client.get("/interno/perfil/"), 'id="aparencia"')

    def test_cores_fixas_viraram_variaveis(self):
        import re
        from pathlib import Path
        pasta = Path(__file__).resolve().parent / "static" / "gestao"
        for nome in ("modern.css", "sistema.css", "comercial.css", "graficos.css"):
            texto = (pasta / nome).read_text(encoding="utf-8")
            soltas = re.findall(r"(?<![-\w])background(?:-color)?\s*:\s*#fff(?:fff)?\b", texto)
            self.assertEqual(soltas, [], f"{nome}: fundo branco fixo (use var(--ak-c-sup, #fff))")
        app = (pasta / "app.css").read_text(encoding="utf-8")
        for var in ("--ak-c-sup", "--ak-c-texto", "--ak-c-borda", "--ak-c-fraco"):
            self.assertIn(f'{var}:', app.split('html[data-tema="escuro"] {', 1)[1])


class EditorNaJanelaTests(TestCase):
    def setUp(self):
        from decimal import Decimal
        from .models import ItemOrcamento, Orcamento
        self.gestor = get_user_model().objects.create_superuser("gestor", "g@exemplo.test", "senha-forte-123")
        self.client.force_login(self.gestor)
        self.o = Orcamento.objects.create(usuario=self.gestor, titulo="Letreiro", cliente_nome="Fulano Teste")
        ItemOrcamento.objects.create(orcamento=self.o, descricao="Letra caixa", quantidade=2, valor_unitario=Decimal("300"))
        self.janela = {"HTTP_X_JANELA": "1"}

    def dados(self, **extra):
        base = {"titulo": "Totem", "tipo": "MISTO", "desconto_percentual": "0", "forma_pagamento": "PIX",
                "item_produto[]": [""], "item_projeto[]": [""], "item_descricao[]": ["Totem"], "item_data[]": [""],
                "item_quantidade[]": ["1"], "item_valor[]": ["2.500,00"], "item_custo[]": ["900,00"]}
        base.update(extra)
        return base

    def test_editor_abre_na_janela(self):
        r = self.client.get(f"/interno/orcamentos/{self.o.pk}/editor/", **self.janela)
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, "<html")
        self.assertContains(r, "data-editor-orcamento")
        self.assertContains(r, "Letra caixa")                       # itens vêm no JSON do pedaço
        self.assertContains(r, 'id="template-linha-item"')
        self.assertContains(r, "data-endereco")
        c = Cliente.objects.create(nome="Cliente Da Janela")
        self.assertContains(self.client.get(f"/interno/orcamentos/novo/editor/?cliente={c.pk}", **self.janela), "Cliente Da Janela")
        # sem a janela (sem JS) leva à tela inteira de sempre
        self.assertEqual(self.client.get(f"/interno/orcamentos/{self.o.pk}/editor/")["Location"], f"/interno/orcamentos/{self.o.pk}/")
        self.assertEqual(self.client.get("/interno/orcamentos/novo/editor/")["Location"], "/interno/orcamentos/?novo=1")

    def test_salva_pela_janela_e_atualiza_a_lista(self):
        from .models import Orcamento
        r = self.client.post("/interno/orcamentos/", self.dados(cliente_nome="Nova Pessoa"), **self.janela)
        d = r.json()
        self.assertTrue(d["ok"])
        novo = Orcamento.objects.get(titulo="Totem")
        # orçamento novo: abre a tela dele (o próximo passo é mandar a proposta)
        self.assertEqual(d["redirect"], f"/interno/orcamentos/{novo.pk}/")
        self.assertEqual(novo.valor_total(), 2500)
        r = self.client.post(f"/interno/orcamentos/{self.o.pk}/", self.dados(titulo="Letreiro editado"), **self.janela)
        self.assertTrue(r.json()["ok"])
        self.assertIn("#lista-orcamentos", r.json()["atualizar"])
        self.o.refresh_from_db()
        self.assertEqual(self.o.titulo, "Letreiro editado")
        r = self.client.post("/interno/orcamentos/", self.dados(**{"item_quantidade[]": ["-1"]}), **self.janela)
        self.assertEqual(r.status_code, 400)
        self.assertFalse(r.json()["ok"])

    def test_entradas_da_janela(self):
        html = self.client.get("/interno/orcamentos/").content.decode()
        self.assertIn('data-janela="/interno/orcamentos/novo/editor/"', html)
        self.assertIn(f'data-janela="/interno/orcamentos/{self.o.pk}/editor/"', html)
        from .pacote_interno import JS
        self.assertIn("orcamento-editor.js", JS)
        # a tela inteira continua existindo, com o mesmo editor
        self.assertContains(self.client.get(f"/interno/orcamentos/{self.o.pk}/"), "data-editor-orcamento")

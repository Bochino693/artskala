"""Formulários sem dor de cabeça: o que a pessoa digita (do jeito que vier) é
conferido, formatado e, se tiver erro, volta para a tela sem perder nada."""
import datetime

from django.contrib.auth.models import User
from django.test import TestCase

from .models import PerfilUsuario
from .validacoes import uf_valida
from .views import _dados_do_perfil, _to_date


CADASTRO_BAGUNCADO = {
    "nome": " Ana ", "sobrenome": "Souza", "username": "anasouza", "email": " Ana.Souza@Gmail.COM ",
    "password": "Placa#2026", "password_confirm": "Placa#2026",
    "telefone": "+55 11 98765-4321", "cpf": "529 982 247 25", "cep": "01310100",
    "endereco": "Avenida Paulista, 1578 – Bela Vista", "cidade": "São Paulo", "estado": "sp",
}


class DatasTests(TestCase):
    def test_ano_de_dois_digitos_vira_20xx(self):
        self.assertEqual(_to_date("0026-12-10"), datetime.date(2026, 12, 10))
        self.assertEqual(_to_date("2026-12-10"), datetime.date(2026, 12, 10))

    def test_data_impossivel_ou_texto_nao_derruba(self):
        self.assertIsNone(_to_date("2026-02-30"))
        self.assertIsNone(_to_date("abc"))
        self.assertIsNone(_to_date(""))

    def test_relatorio_com_data_invalida_no_endereco_abre(self):
        User.objects.create_superuser("chefe", "chefe@exemplo.com", "senha-forte-123")
        self.client.login(username="chefe", password="senha-forte-123")
        resposta = self.client.get("/interno/relatorio/?inicio=abc&fim=2026-02-30")
        self.assertEqual(resposta.status_code, 200)
        resposta = self.client.get("/interno/relatorio/?inicio=0026-01-01")
        self.assertContains(resposta, 'value="2026-01-01"')


class ConferenciaDoPerfilTests(TestCase):
    def test_formata_o_que_veio_baguncado(self):
        dados, erros = _dados_do_perfil(CADASTRO_BAGUNCADO, exigir_contato=True)
        self.assertEqual(erros, [])
        self.assertEqual(dados["telefone"], "(11) 98765-4321")
        self.assertEqual(dados["cpf"], "529.982.247-25")
        self.assertEqual(dados["cep"], "01310-100")
        self.assertEqual(dados["estado"], "SP")
        self.assertEqual(dados["email"], "ana.souza@gmail.com")
        self.assertEqual(dados["nome"], "Ana")

    def test_todos_os_erros_de_uma_vez(self):
        errado = dict(CADASTRO_BAGUNCADO, telefone="98765", cpf="111.111.111-12", cep="0131", estado="XX",
                      email="ana@", username="ana souza")
        _dados, erros = _dados_do_perfil(errado, exigir_contato=True)
        texto = " ".join(erros)
        for pedaco in ("Celular", "CPF inválido", "CEP", "Estado", "E-mail inválido", "Usuário"):
            self.assertIn(pedaco, texto)

    def test_uf(self):
        self.assertTrue(uf_valida("sp"))
        self.assertFalse(uf_valida("XX"))


class CadastroDoSiteTests(TestCase):
    def test_cadastro_baguncado_salva_formatado(self):
        resposta = self.client.post("/register/", CADASTRO_BAGUNCADO)
        self.assertRedirects(resposta, "/profile/", fetch_redirect_response=False)
        perfil = PerfilUsuario.objects.get(usuario__username="anasouza")
        self.assertEqual((perfil.telefone, perfil.cpf, perfil.cep, perfil.estado),
                         ("(11) 98765-4321", "529.982.247-25", "01310-100", "SP"))
        self.assertEqual(perfil.usuario.email, "ana.souza@gmail.com")

    def test_erro_nao_cria_conta_e_mantem_o_que_foi_digitado(self):
        resposta = self.client.post("/register/", dict(CADASTRO_BAGUNCADO, cpf="111.111.111-12", cep="123"))
        self.assertEqual(resposta.status_code, 200)
        self.assertFalse(User.objects.filter(username="anasouza").exists())
        self.assertContains(resposta, "CPF inválido")
        self.assertContains(resposta, "CEP: são 8 números")
        self.assertContains(resposta, 'value="Avenida Paulista, 1578 – Bela Vista"')

    def test_tela_tem_mascaras_e_preenchimento_automatico(self):
        resposta = self.client.get("/register/")
        for trecho in ('data-campo="telefone"', 'data-campo="cpf"', 'data-campo="cep"', 'data-campo="uf"',
                       'autocomplete="postal-code"', 'autocomplete="tel-national"', "site/campos.js"):
            self.assertContains(resposta, trecho)
        html = resposta.content.decode()
        self.assertLess(html.index('name="cep"'), html.index('name="endereco"'), "o CEP vem antes do endereço")


class PerfilDoSiteTests(TestCase):
    def setUp(self):
        self.usuario = User.objects.create_user("bruno", "bruno@exemplo.com", "Senha#Antiga1", first_name="Bruno", last_name="Lima")
        self.client.login(username="bruno", password="Senha#Antiga1")

    def dados(self, **mudar):
        base = {"nome": "Bruno", "sobrenome": "Lima", "username": "bruno", "email": "bruno@exemplo.com",
                "telefone": "", "cpf": "", "cep": "", "endereco": "", "cidade": "", "estado": ""}
        base.update(mudar)
        return base

    def test_salva_formatado(self):
        self.client.post("/profile/", self.dados(telefone="11 3333 4444", cep="09010-000", estado="sp"))
        perfil = PerfilUsuario.objects.get(usuario=self.usuario)
        self.assertEqual((perfil.telefone, perfil.cep, perfil.estado), ("(11) 3333-4444", "09010-000", "SP"))

    def test_erro_nao_salva_nada_e_volta_com_o_digitado(self):
        resposta = self.client.post("/profile/", self.dados(cpf="123.456.789-00", cidade="Santo André", estado="São Paulo"))
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, "CPF inválido")
        self.assertContains(resposta, "Estado: use a sigla")
        self.assertContains(resposta, 'value="Santo André"')
        self.assertEqual(PerfilUsuario.objects.get(usuario=self.usuario).cidade, "")

    def test_usuario_e_email_de_outra_conta(self):
        User.objects.create_user("carla", "carla@exemplo.com", "x")
        resposta = self.client.post("/profile/", self.dados(username="Carla", email="CARLA@exemplo.com"))
        self.assertContains(resposta, "nome de usuário já está em uso")
        self.assertContains(resposta, "e-mail já é de outra conta")
        self.usuario.refresh_from_db()
        self.assertEqual(self.usuario.username, "bruno")

    def test_troca_a_senha(self):
        resposta = self.client.post("/profile/", {"acao": "senha", "senha_atual": "Senha#Antiga1",
                                                  "senha_nova": "Letreiro#77", "senha_confirmar": "Letreiro#77"})
        self.assertRedirects(resposta, "/profile/", fetch_redirect_response=False)
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.check_password("Letreiro#77"))
        # continua logado depois de trocar
        self.assertEqual(self.client.get("/profile/").status_code, 200)

    def test_senha_atual_errada_nao_troca(self):
        resposta = self.client.post("/profile/", {"acao": "senha", "senha_atual": "errada",
                                                  "senha_nova": "Letreiro#77", "senha_confirmar": "Letreiro#77"})
        self.assertContains(resposta, "Senha atual incorreta")
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.check_password("Senha#Antiga1"))

    def test_quem_entra_pelo_google_cria_a_senha(self):
        self.usuario.set_unusable_password()
        self.usuario.save()
        self.client.force_login(self.usuario)
        self.assertContains(self.client.get("/profile/"), "Criar a senha")
        self.client.post("/profile/", {"acao": "senha", "senha_nova": "Letreiro#77", "senha_confirmar": "Letreiro#77"})
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.check_password("Letreiro#77"))


class EntrarNoSiteTests(TestCase):
    def setUp(self):
        User.objects.create_user("dani", "Dani@Exemplo.com", "Senha#Boa123")

    def test_entra_com_o_email(self):
        resposta = self.client.post("/login/", {"username": "dani@exemplo.com", "password": "Senha#Boa123"})
        self.assertEqual(resposta.status_code, 302)

    def test_senha_errada_mantem_o_usuario_no_campo(self):
        resposta = self.client.post("/login/", {"username": "dani@exemplo.com", "password": "errada"})
        self.assertContains(resposta, "senha inválidos")
        self.assertContains(resposta, 'value="dani@exemplo.com"')

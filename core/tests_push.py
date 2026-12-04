"""Aviso no celular (core/push.py, core/views_push.py).

O teste que mais importa é o do VETOR DO RFC 8291: a criptografia é escrita
neste projeto, e um erro nela não aparece como exceção, aparece como um
celular que nunca toca. Com o vetor oficial na suíte, a regressão aparece
na hora. Só dados sintéticos; nenhum envio sai de verdade (enviar é trocado).
"""
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings

from . import push
from .equipe import definir_funcao
from .models import Aviso, ChavesDoPush, InscricaoPush

ENDPOINT = "https://fcm.googleapis.com/fcm/send/aparelho-de-teste"


def membro(nome, funcao):
    user = get_user_model().objects.create_user(nome, f"{nome}@exemplo.test", "senha-forte-123", is_staff=True)
    definir_funcao(user, funcao)
    return user


class CriptografiaTests(TestCase):
    # o exemplo do RFC 8291, seção 5
    TEXTO = b"When I grow up, I want to be a watermelon"
    DESTINO_PUBLICO = ("BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcx"
                       "aOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4")
    AUTH = "BTBZMqHH6r4Tts7J_aSIgg"
    EFEMERA_PRIVADA = "yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"
    SAL = "DGv6ra1nlYgDCS1FRnbzlw"
    ESPERADO = ("DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27ml"
                "mlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPT"
                "pK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN")

    def test_cifra_byte_a_byte_como_o_rfc_8291(self):
        from cryptography.hazmat.primitives.asymmetric import ec
        efemera = ec.derive_private_key(int.from_bytes(push.deb64(self.EFEMERA_PRIVADA), "big"), ec.SECP256R1())
        with patch.object(push.os, "urandom", return_value=push.deb64(self.SAL)):
            saida = push.cifrar(self.TEXTO, self.DESTINO_PUBLICO, self.AUTH, efemera=efemera)
        self.assertEqual(push.b64(saida), self.ESPERADO)

    def test_cada_envio_usa_sal_e_chave_novos(self):
        self.assertNotEqual(push.cifrar(b"oi", self.DESTINO_PUBLICO, self.AUTH),
                            push.cifrar(b"oi", self.DESTINO_PUBLICO, self.AUTH))

    @override_settings(PUSH_VAPID_PRIVADA="", PUSH_VAPID_PUBLICA="")
    def test_sem_configurar_nada_o_par_nasce_sozinho_e_nao_muda(self):
        self.assertFalse(push.configurado())
        publica = push.chave_publica(criar=True)
        self.assertTrue(push.configurado())
        self.assertEqual(ChavesDoPush.objects.count(), 1)
        self.assertEqual(push.chave_publica(), publica)                 # a segunda vez lê a mesma
        self.assertEqual(len(push.deb64(publica)), 65)                   # ponto P-256 não comprimido
        cab = push.cabecalho_vapid("https://fcm.googleapis.com/fcm/send/x")
        self.assertIn(f"k={publica}", cab["Authorization"])

    def test_a_chave_da_hospedagem_vale_no_lugar_da_do_banco(self):
        privada, publica = push.gerar_par()
        with override_settings(PUSH_VAPID_PRIVADA=privada, PUSH_VAPID_PUBLICA=""):
            self.assertEqual(push.chave_publica(), publica)              # deriva a pública da privada
            self.assertFalse(ChavesDoPush.objects.exists())

    def test_o_jwt_se_identifica_para_o_servico_certo(self):
        import jwt
        privada, publica = push.gerar_par()
        with override_settings(PUSH_VAPID_PRIVADA=privada, PUSH_VAPID_PUBLICA=publica):
            cab = push.cabecalho_vapid("https://updates.push.services.mozilla.com/wpush/v2/abc")
        token = cab["Authorization"].split("t=", 1)[1].split(",", 1)[0]
        dados = jwt.decode(token, options={"verify_signature": False})
        self.assertEqual(dados["aud"], "https://updates.push.services.mozilla.com")
        self.assertTrue(dados["sub"].startswith("mailto:"))

    def test_endereco_morto_pede_para_ser_apagado_e_rede_fora_nao_levanta(self):
        privada, publica = push.gerar_par()

        class Resposta:
            def __init__(self, status):
                self.status_code, self.text = status, ""

        with override_settings(PUSH_VAPID_PRIVADA=privada, PUSH_VAPID_PUBLICA=publica):
            with patch("requests.post", return_value=Resposta(410)):
                with self.assertRaises(push.InscricaoMorta):
                    push.enviar(ENDPOINT, self.DESTINO_PUBLICO, self.AUTH, {"titulo": "oi"})
            import requests
            with patch("requests.post", side_effect=requests.RequestException("caiu")):
                self.assertFalse(push.enviar(ENDPOINT, self.DESTINO_PUBLICO, self.AUTH, {"titulo": "oi"}))
            with patch("requests.post", return_value=Resposta(201)) as post:
                self.assertTrue(push.enviar(ENDPOINT, self.DESTINO_PUBLICO, self.AUTH, {"titulo": "oi"}, urgente=True))
            cabecalhos = post.call_args.kwargs["headers"]
            self.assertEqual((cabecalhos["Content-Encoding"], cabecalhos["Urgency"]), ("aes128gcm", "high"))

    def test_so_endereco_https_publico(self):
        self.assertTrue(push.endpoint_aceito(ENDPOINT))
        self.assertTrue(push.endpoint_aceito("https://web.push.apple.com/QGuQyavXut"))
        for ruim in ("http://fcm.googleapis.com/x", "https://localhost/x", "https://127.0.0.1/x",
                     "https://10.0.0.5/x", "https://169.254.169.254/latest", "https://servidor.internal/x", "ftp://x"):
            self.assertFalse(push.endpoint_aceito(ruim), ruim)


class AparelhoTests(TestCase):
    URL = "/interno/diario/aparelho/"
    P256DH = CriptografiaTests.DESTINO_PUBLICO
    AUTH = CriptografiaTests.AUTH

    def setUp(self):
        cache.clear()
        self.vendas = membro("vendas", "vendas")
        self.client.force_login(self.vendas)

    def ligar(self, endpoint=ENDPOINT, **extra):
        dados = {"endpoint": endpoint, "p256dh": self.P256DH, "auth": self.AUTH, "aparelho": "Android · Chrome"}
        dados.update(extra)
        return self.client.post(self.URL, dados, content_type="application/json")

    def test_a_tela_recebe_a_chave_e_o_aparelho_se_inscreve(self):
        d = self.client.get(self.URL).json()
        self.assertTrue(d["configurado"])
        self.assertTrue(d["chave"])
        self.assertEqual(d["inscritos"], 0)
        r = self.ligar(chave=d["chave"])
        self.assertTrue(r.json()["ok"], r.content)
        i = InscricaoPush.objects.get()
        self.assertEqual((i.usuario, i.p256dh, i.aparelho, i.nivel, i.chave),
                         (self.vendas, self.P256DH, "Android · Chrome", "importante", d["chave"]))
        d = self.client.get(self.URL, {"endpoint": ENDPOINT}).json()
        self.assertTrue(d["conhecido"])

    def test_o_mesmo_aparelho_com_outra_conta_troca_de_dono(self):
        self.ligar()
        outra = membro("producao", "producao")
        self.client.force_login(outra)
        self.ligar()
        self.assertEqual(InscricaoPush.objects.count(), 1)
        self.assertEqual(InscricaoPush.objects.get().usuario, outra)

    def test_desligar_apaga_so_este_aparelho_e_o_nivel_muda(self):
        self.ligar(ENDPOINT + "-celular")
        self.ligar(ENDPOINT + "-tablet")
        self.client.post(self.URL, {"endpoint": ENDPOINT + "-tablet", "acao": "nivel", "nivel": "tudo"},
                         content_type="application/json")
        self.assertEqual(InscricaoPush.objects.get(endpoint=ENDPOINT + "-tablet").nivel, "tudo")
        r = self.client.post(self.URL, {"endpoint": ENDPOINT + "-celular", "acao": "cancelar"},
                             content_type="application/json")
        self.assertFalse(r.json()["inscrito"])
        self.assertEqual(list(InscricaoPush.objects.values_list("endpoint", flat=True)), [ENDPOINT + "-tablet"])

    def test_recusa_endereco_estranho_e_inscricao_sem_chaves(self):
        self.assertEqual(self.ligar("https://127.0.0.1/roubo").status_code, 400)
        self.assertEqual(self.client.post(self.URL, {"endpoint": ENDPOINT}, content_type="application/json").status_code, 400)
        self.assertFalse(InscricaoPush.objects.exists())

    def test_quem_nao_e_da_equipe_nao_se_inscreve(self):
        de_fora = get_user_model().objects.create_user("cliente", "c@exemplo.test", "senha-forte-123")
        self.client.force_login(de_fora)
        r = self.ligar()
        self.assertNotEqual(r.status_code, 200)
        self.assertFalse(InscricaoPush.objects.exists())
        self.client.logout()
        self.assertNotEqual(self.client.get(self.URL).status_code, 200)

    def test_testar_manda_para_os_aparelhos_desta_pessoa(self):
        self.client.get(self.URL)                       # cria as chaves
        r = self.client.post(self.URL, {"acao": "testar"}, content_type="application/json")
        self.assertEqual(r.status_code, 400)            # ainda sem aparelho
        self.ligar()
        enviados = []
        with patch.object(push, "enviar", side_effect=lambda e, p, a, d, **k: enviados.append((e, d)) or True):
            r = self.client.post(self.URL, {"acao": "testar"}, content_type="application/json")
        self.assertTrue(r.json()["ok"])
        self.assertEqual(enviados[0][0], ENDPOINT)
        self.assertTrue(enviados[0][1]["teste"])
        self.assertIsNotNone(InscricaoPush.objects.get().ultimo_envio)   # o middleware esperou e anotou

    def test_manifesto_e_service_worker_na_raiz_da_gestao(self):
        self.client.logout()                            # o navegador busca os dois sem depender do login
        m = self.client.get("/interno/manifest.webmanifest")
        self.assertEqual(m.status_code, 200)
        self.assertEqual(m["Content-Type"], "application/manifest+json")
        dados = m.json()
        self.assertEqual((dados["start_url"], dados["scope"], dados["display"]), ("/interno/", "/interno/", "standalone"))
        self.assertTrue(any(i["sizes"] == "512x512" for i in dados["icons"]))
        sw = self.client.get("/interno/sw.js")
        self.assertEqual(sw.status_code, 200)
        self.assertIn("javascript", sw["Content-Type"])
        corpo = sw.content.decode()
        self.assertIn('addEventListener("push"', corpo)
        self.assertIn('addEventListener("notificationclick"', corpo)
        self.client.force_login(self.vendas)
        pagina = self.client.get("/interno/")
        self.assertContains(pagina, 'rel="manifest" href="/interno/manifest.webmanifest"')
        self.assertContains(pagina, 'data-sw="/interno/sw.js"')
        self.assertContains(pagina, 'data-aparelho="/interno/diario/aparelho/"')


class QuemRecebeTests(TestCase):
    """O cliente fez algo: toca no celular de quem pode ver (menos de quem fez)."""

    def setUp(self):
        cache.clear()
        self.gestor = get_user_model().objects.create_superuser("gestor", "g@exemplo.test", "senha-forte-123")
        self.vendas = membro("vendas", "vendas")
        self.producao = membro("producao", "producao")
        push.chave_publica(criar=True)
        for user in (self.gestor, self.vendas, self.producao):
            InscricaoPush.objects.create(usuario=user, endpoint=f"{ENDPOINT}-{user.username}",
                                         p256dh=CriptografiaTests.DESTINO_PUBLICO, auth=CriptografiaTests.AUTH)

    def disparar(self, **kwargs):
        from .diario import avisar
        enviados = []
        with patch.object(push, "enviar", side_effect=lambda e, p, a, d, **k: enviados.append((e.rsplit("-", 1)[1], d)) or True):
            with self.captureOnCommitCallbacks(execute=True):
                aviso = avisar(**kwargs)
        return aviso, dict(enviados)

    def test_o_que_vem_do_cliente_vai_para_quem_ve_a_secao(self):
        aviso, enviados = self.disparar(tipo="assinou", titulo="Maria assinou o contrato", texto="ORC-1 · Letreiro",
                                        origem="cliente", nivel="sucesso", secao="assinaturas")
        self.assertEqual(set(enviados), {"gestor", "vendas"})          # produção não vê assinaturas
        d = enviados["vendas"]
        self.assertEqual((d["titulo"], d["corpo"], d["urgente"]), ("Maria assinou o contrato", "ORC-1 · Letreiro", True))
        self.assertEqual(d["id"], aviso.pk)
        self.assertTrue(InscricaoPush.objects.get(usuario=self.vendas).ultimo_envio)

    def test_o_que_a_equipe_faz_so_vai_para_quem_pediu_tudo_e_nunca_para_quem_fez(self):
        _, enviados = self.disparar(tipo="situacao", titulo="ORC-1: Rascunho → Enviado", origem="equipe",
                                    por=self.vendas)
        self.assertEqual(enviados, {})
        InscricaoPush.objects.filter(usuario__in=[self.gestor, self.vendas]).update(nivel="tudo")
        _, enviados = self.disparar(tipo="situacao", titulo="ORC-1: Enviado → Aprovado", origem="equipe",
                                    por=self.vendas)
        self.assertEqual(set(enviados), {"gestor"})
        self.assertFalse(enviados["gestor"]["urgente"])
        # pagamento da equipe é importante: vai mesmo no "só o importante"
        InscricaoPush.objects.update(nivel="importante")
        _, enviados = self.disparar(tipo="quitado", titulo="Pagamento quitado", origem="equipe", por=self.gestor,
                                    secao="pagamentos")
        self.assertEqual(set(enviados), {"vendas"})

    def test_aparelho_morto_sai_da_lista_e_falha_conta(self):
        with patch.object(push, "enviar", side_effect=push.InscricaoMorta("x")):
            with self.captureOnCommitCallbacks(execute=True):
                from .diario import avisar
                avisar("aprovou", "Maria aprovou a proposta", origem="cliente", nivel="sucesso")
        self.assertFalse(InscricaoPush.objects.exists())

    def test_push_quebrado_nao_derruba_quem_avisa(self):
        with patch.object(push, "enviar", side_effect=RuntimeError("boom")), self.assertLogs("core.push", "ERROR"):
            with self.captureOnCommitCallbacks(execute=True):
                from .diario import avisar
                aviso = avisar("aprovou", "Maria aprovou a proposta", origem="cliente", nivel="sucesso")
        self.assertIsNotNone(aviso)
        self.assertTrue(Aviso.objects.filter(tipo="aprovou").exists())
        self.assertEqual(set(InscricaoPush.objects.values_list("falhas", flat=True)), {1})

    def test_o_navegador_abre_o_que_sai_do_servidor(self):
        """Ponta a ponta, fazendo o papel do navegador: o aparelho se inscreve
        pela tela com chaves próprias, o cliente aprova a proposta, e o pacote
        que sairia para o Google é aberto com a chave do aparelho (RFC 8291) e
        a assinatura VAPID confere com a chave pública que a tela recebeu."""
        import json

        import jwt
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.hazmat.primitives.kdf.hkdf import HKDF

        InscricaoPush.objects.all().delete()
        aparelho = ec.generate_private_key(ec.SECP256R1())
        ua_pub = aparelho.public_key().public_bytes(serialization.Encoding.X962,
                                                    serialization.PublicFormat.UncompressedPoint)
        auth = b"segredo-16-bytes"
        self.client.force_login(self.vendas)
        chave = self.client.get("/interno/diario/aparelho/").json()["chave"]
        r = self.client.post("/interno/diario/aparelho/", {"endpoint": ENDPOINT, "p256dh": push.b64(ua_pub),
                                                           "auth": push.b64(auth), "chave": chave},
                             content_type="application/json")
        self.assertTrue(r.json()["ok"])

        class Resposta:
            status_code, text = 201, ""

        from .diario import avisar
        with patch("requests.post", return_value=Resposta()) as post:
            with self.captureOnCommitCallbacks(execute=True):
                avisar("aprovou", "Maria aprovou a proposta", texto="ORC-7 · Fachada · R$ 3.850,00",
                       origem="cliente", nivel="sucesso", url="/interno/orcamentos/7/")
        self.assertEqual(post.call_count, 1)
        corpo, cabecalhos = post.call_args.kwargs["data"], post.call_args.kwargs["headers"]

        # o lado do navegador: refaz o ECDH com a chave efêmera e abre o pacote
        sal = corpo[:16]
        as_pub = corpo[21:21 + corpo[20]]
        cifrado = corpo[21 + corpo[20]:]
        self.assertEqual(int.from_bytes(corpo[16:20], "big"), 4096)
        compartilhado = aparelho.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), as_pub))
        prk = HKDF(algorithm=hashes.SHA256(), length=32, salt=auth,
                   info=b"WebPush: info\x00" + ua_pub + as_pub).derive(compartilhado)
        cek = HKDF(algorithm=hashes.SHA256(), length=16, salt=sal, info=b"Content-Encoding: aes128gcm\x00").derive(prk)
        nonce = HKDF(algorithm=hashes.SHA256(), length=12, salt=sal, info=b"Content-Encoding: nonce\x00").derive(prk)
        aberto = AESGCM(cek).decrypt(nonce, cifrado, None)
        self.assertEqual(aberto[-1:], b"\x02")
        dados = json.loads(aberto[:-1].decode("utf-8"))
        self.assertEqual((dados["titulo"], dados["corpo"], dados["url"], dados["urgente"]),
                         ("Maria aprovou a proposta", "ORC-7 · Fachada · R$ 3.850,00", "/interno/orcamentos/7/", True))

        # e a ArtSkala se identificou com a chave que a tela entregou ao navegador
        token = cabecalhos["Authorization"].split("t=", 1)[1].split(",", 1)[0]
        publica = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), push.deb64(chave))
        assinado = jwt.decode(token, publica, algorithms=["ES256"], audience="https://fcm.googleapis.com")
        self.assertTrue(assinado["sub"].startswith("mailto:"))
        self.assertIn(f"k={chave}", cabecalhos["Authorization"])
        self.assertEqual(cabecalhos["Urgency"], "high")

    def test_sem_aparelho_nenhum_nao_agenda_nada(self):
        InscricaoPush.objects.all().delete()
        from .diario import avisar
        with patch.object(push, "disparar") as disparar:
            with self.captureOnCommitCallbacks(execute=True) as chamadas:
                avisar("aprovou", "Maria aprovou", origem="cliente")
        self.assertEqual(len(chamadas), 0)
        disparar.assert_not_called()

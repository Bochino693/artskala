"""Testemunhas do contrato, verificação pública e dossiê. Só dados sintéticos."""
from django.core.cache import cache

from .models import AssinaturaTestemunha, DocumentoAssinatura, TestemunhaHabitual
from .tests_clientes import gerar_cpf
from .tests_contrato import CPF, BaseContrato, traco_png

T1 = gerar_cpf("111222000")
T2 = gerar_cpf("333444000")
JSON = {"HTTP_ACCEPT": "application/json"}
JANELA = {"HTTP_X_JANELA": "1"}


class TestemunhasTests(BaseContrato):
    def contrato_assinado(self):
        doc = self.gerar()
        url = self.link(doc)
        self.client.logout()
        r = self.client.post(url, {"nome": "Maria Exemplo Souza", "documento": CPF, "concordo": "1",
                                   "assinatura": traco_png()}, **JSON)
        self.assertTrue(r.json()["ok"])
        self.client.force_login(self.gestor)
        doc.refresh_from_db()
        return doc

    def indicar(self, doc, ordem, nome, cpf):
        return self.client.post(f"/interno/contratos/{doc.pk}/testemunha/{ordem}/", {"nome": nome, "cpf": cpf}, **JANELA)

    def link_testemunha(self, t):
        r = self.client.post(f"/interno/testemunhas/{t.pk}/link/")
        self.assertTrue(r.json()["ok"], r.content)
        return r.json()["link"].split("testserver", 1)[1]

    def test_contrato_novo_traz_testemunhas_no_texto(self):
        doc = self.gerar()
        self.assertEqual(doc.conteudo["modelo"], "2026-12")
        self.assertIn("duas testemunhas", doc.conteudo["fecho"])
        via = self.client.get(f"/interno/contratos/{doc.pk}/")
        self.assertContains(via, "TESTEMUNHA 1")
        self.assertContains(via, "TESTEMUNHA 2")

    def test_conferencias_ao_indicar(self):
        doc = self.gerar()
        self.preencher_empresa(representante_nome="Pessoa Representante Teste", representante_cpf=gerar_cpf("999888000"))
        self.assertContains(self.indicar(doc, 1, "Fulano Teste", "111.111.111-11"), "inválido", status_code=400)
        self.assertContains(self.indicar(doc, 1, "Maria Exemplo Souza", CPF), "contratante", status_code=400)
        self.assertContains(self.indicar(doc, 1, "Pessoa Representante Teste", T1), "representante", status_code=400)
        self.assertContains(self.indicar(doc, 1, "Outro Nome", gerar_cpf("999888000")), "representante", status_code=400)
        self.assertTrue(self.indicar(doc, 1, "Testemunha Um Exemplo", T1).json()["ok"])
        self.assertContains(self.indicar(doc, 2, "Outra Pessoa", T1), "diferentes", status_code=400)
        self.assertTrue(self.indicar(doc, 2, "Testemunha Dois Exemplo", T2).json()["ok"])
        self.assertEqual(AssinaturaTestemunha.objects.filter(documento=doc).count(), 2)
        # antes do cliente assinar, não sai link para testemunha
        t = AssinaturaTestemunha.objects.get(documento=doc, ordem=1)
        self.assertEqual(self.client.post(f"/interno/testemunhas/{t.pk}/link/").status_code, 409)

    def test_fluxo_completo_com_duas_testemunhas(self):
        cache.clear()
        doc = self.contrato_assinado()
        self.assertEqual(len(doc.codigo_verificacao), 10)
        self.indicar(doc, 1, "Testemunha Um Exemplo", T1)
        self.indicar(doc, 2, "Testemunha Dois Exemplo", T2)
        t1, t2 = AssinaturaTestemunha.objects.filter(documento=doc).order_by("ordem")
        self.assertContains(self.client.get("/interno/assinaturas/?situacao=faltam"), "Letreiro iluminado")
        u1, u2 = self.link_testemunha(t1), self.link_testemunha(t2)
        self.client.logout()
        pagina = self.client.get(u1)
        self.assertContains(pagina, "indicado(a) como testemunha")
        self.assertNotContains(pagina, T1)                                    # CPF mascarado
        base = {"nome": "Testemunha Um Exemplo", "documento": T1, "concordo": "1", "assinatura": traco_png()}
        r = self.client.post(u1, {**base, "documento": T2}, **JSON)
        self.assertEqual((r.status_code, r.json()["campo"]), (400, "documento"))
        r = self.client.post(u1, {**base, "concordo": ""}, **JSON)
        self.assertEqual(r.json()["campo"], "concordo")
        r = self.client.post(u1, base, REMOTE_ADDR="198.51.100.21", HTTP_USER_AGENT="Teste/Android", **JSON)
        self.assertTrue(r.json()["ok"])
        self.assertEqual(self.client.post(u1, base, **JSON).status_code, 409)
        t1.refresh_from_db()
        self.assertTrue(t1.assinado)
        self.assertEqual((str(t1.assinatura_ip), t1.hash_assinado), ("198.51.100.21", doc.hash_conteudo))
        r = self.client.post(u2, {"nome": "Testemunha Dois Exemplo", "documento": T2, "concordo": "1",
                                  "assinatura": traco_png()}, **JSON)
        self.assertTrue(r.json()["ok"])
        # via do cliente com as testemunhas
        copia = self.client.get(f"/contrato/assinado/{doc.codigo_publico}/")
        self.assertContains(copia, "Testemunha Um Exemplo")
        self.assertContains(copia, "Verificar este documento")
        self.client.force_login(self.gestor)
        self.assertContains(self.client.get("/interno/assinaturas/?situacao=completo"), "Letreiro iluminado")
        self.assertContains(self.client.get(f"/interno/clientes/{self.cliente.pk}/"), "Completo (cliente + 2 testemunhas)")
        tipos = [e["tipo"] for e in DocumentoAssinatura.objects.get(pk=doc.pk).diario]
        self.assertIn("testemunha_assinou", tipos)

    def test_trocar_testemunha_mata_o_link_antigo(self):
        doc = self.contrato_assinado()
        self.indicar(doc, 1, "Testemunha Um Exemplo", T1)
        t = AssinaturaTestemunha.objects.get(documento=doc, ordem=1)
        url = self.link_testemunha(t)
        self.indicar(doc, 1, "Pessoa Trocada Exemplo", T2)
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 410)
        self.assertEqual(self.client.get("/contrato/testemunha/1.abcdef0123456789.abcdef01.abc.def/").status_code, 404)

    def test_contrato_antigo_fica_sem_testemunhas(self):
        doc = self.contrato_assinado()
        conteudo = dict(doc.conteudo, modelo="2026-11")
        from .documento_assinatura import hash_do_retrato
        DocumentoAssinatura.objects.filter(pk=doc.pk).update(conteudo=conteudo, hash_conteudo=hash_do_retrato(conteudo))
        doc.refresh_from_db()
        self.assertContains(self.indicar(doc, 1, "Testemunha Um Exemplo", T1), "antes das testemunhas", status_code=400)
        self.assertContains(self.client.get(f"/interno/contratos/{doc.pk}/"), "assinado sem testemunhas")
        self.assertContains(self.client.get("/interno/assinaturas/"), "Assinado (sem testemunhas)")

    def test_verificar_documento(self):
        cache.clear()
        doc = self.contrato_assinado()
        self.client.logout()
        codigo = doc.codigo_verificacao
        r = self.client.get(f"/verificar/{codigo[:2]}-{codigo[2:6]}-{codigo[6:]}/")
        self.assertContains(r, "Documento autêntico")
        self.assertContains(r, doc.hash_conteudo)
        self.assertContains(r, "Maria E. S.")
        self.assertNotContains(r, "Maria Exemplo Souza")
        self.assertNotContains(r, CPF)
        self.assertNotContains(r, "3.850")                                   # sem valores
        self.assertContains(self.client.get("/verificar/?codigo=AK00000000"), "Nenhum documento")
        self.assertEqual(self.client.get(f"/verificar/{codigo}/")["X-Robots-Tag"], "noindex, nofollow")

    def test_dossie(self):
        doc = self.contrato_assinado()
        r = self.client.get(f"/interno/contratos/{doc.pk}/dossie/")
        self.assertContains(r, "Dossiê do contrato")
        self.assertContains(r, doc.hash_conteudo)
        self.assertContains(r, "Recalculado agora: confere")
        self.assertContains(r, "3. Pagamentos")
        self.assertContains(r, "Nenhuma parcela registrada")
        self.assertContains(r, "Diário de bordo")
        self.client.logout()
        self.assertEqual(self.client.get(f"/interno/contratos/{doc.pk}/dossie/").status_code, 302)

    def test_testemunha_habitual(self):
        doc = self.contrato_assinado()
        self.client.post("/interno/dados-do-contrato/", {"acao": "testemunha_nova", "nome": "Pessoa Habitual Teste", "cpf": T1})
        h = TestemunhaHabitual.objects.get()
        self.assertContains(self.client.get(f"/interno/contratos/{doc.pk}/testemunha/1/", **JANELA), "Pessoa Habitual Teste")
        r = self.client.post(f"/interno/contratos/{doc.pk}/testemunha/1/", {"habitual": str(h.pk)}, **JANELA)
        self.assertTrue(r.json()["ok"])
        self.assertEqual(AssinaturaTestemunha.objects.get(documento=doc, ordem=1).cpf, T1)


class TestemunhaAntesTests(BaseContrato):
    def test_opcao_desligada_e_ligada(self):
        from .models import DadosContrato
        doc = self.gerar()
        self.client.post(f"/interno/contratos/{doc.pk}/testemunha/1/", {"nome": "Testemunha Um Exemplo", "cpf": T1}, **JANELA)
        t = AssinaturaTestemunha.objects.get(documento=doc)
        self.assertEqual(self.client.post(f"/interno/testemunhas/{t.pk}/link/").status_code, 409)   # padrão: depois
        DadosContrato.objects.update(testemunhas_antes=True)
        r = self.client.post(f"/interno/testemunhas/{t.pk}/link/")
        url = r.json()["link"].split("testserver", 1)[1]
        self.client.logout()
        self.assertContains(self.client.get(url), "O cliente ainda vai assinar")
        r = self.client.post(url, {"nome": "Testemunha Um Exemplo", "documento": T1, "concordo": "1", "assinatura": traco_png()}, **JSON)
        self.assertTrue(r.json()["ok"])
        doc.refresh_from_db()
        self.assertFalse(doc.assinado)                                   # o contrato continua esperando o cliente

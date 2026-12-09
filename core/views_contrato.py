"""Contrato no interno: gerar, link de assinatura (QR + WhatsApp), a via,
a tela Assinaturas e a tela Dados do contrato (com a assinatura do
representante). Só a função Gestão (superusuário) abre."""
from __future__ import annotations

from urllib.parse import quote

from django import forms
from django.conf import settings
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views import View

from . import assinatura_representante as rep
from . import contrato
from . import documento_assinatura as svc
from .models import Cliente, DadosContrato, DocumentoAssinatura, Orcamento
from .validacoes import cnpj_valido, somente_digitos, whatsapp_internacional
from .views import SuperuserGestaoRequiredMixin
from .views_assinatura import contexto_da_folha


def endereco_do_site(request, nome, *args) -> str:
    caminho = reverse(nome, args=args, urlconf=settings.ROOT_URLCONF)
    if getattr(request, "is_interno", False):
        return settings.SITE_URL + caminho
    return request.build_absolute_uri(caminho)


def cartao_do_contrato(request, orcamento) -> dict:
    """O que o cartão do contrato na tela do orçamento precisa."""
    documento = svc.documento_atual(orcamento)
    dados = DadosContrato.atual()
    situacao = svc.situacao_do_cartao(orcamento, documento)
    ctx = {
        "documento": documento,
        "situacao": situacao,
        "pendencias": contrato.pendencias(orcamento, dados) if situacao in ("gerar", "bloqueado") else [],
        # avisos que NÃO travam (como na Lazer & Sport): o contrato sai assim mesmo
        "observacoes": contrato.observacoes(orcamento, dados) if situacao in ("gerar", "aguardando") else [],
        "mudou": svc.desatualizado(documento, orcamento),
        "diario": svc.linhas_do_diario(documento)[:8] if documento else [],
    }
    if documento:
        from . import testemunhas as tsv
        lista = {t.ordem: t for t in documento.testemunhas.all()}
        ctx["testemunhas"] = {"exige": tsv.exige_testemunhas(documento), "lista": [(n, lista.get(n)) for n in (1, 2)],
                              "situacao": tsv.situacao(documento, list(lista.values())),
                              "rotulo": tsv.ROTULOS[tsv.situacao(documento, list(lista.values()))]}
    if documento and documento.assinado:
        copia = endereco_do_site(request, "contrato_assinado", documento.codigo_publico)
        numero = whatsapp_internacional(orcamento.cliente_telefone)
        ctx["copia_link"] = copia
        ctx["copia_whatsapp"] = f"https://wa.me/{numero}?text={quote(svc.mensagem_copia(documento, copia))}"
    return ctx


class GerarContratoView(SuperuserGestaoRequiredMixin, View):
    secao_gestao = "assinaturas"

    def post(self, request, pk):
        orcamento = get_object_or_404(Orcamento, pk=pk, ativo=True)
        try:
            documento = svc.gerar(orcamento, request.user)
        except svc.ContratoRecusado as erro:
            messages.error(request, str(erro))
        else:
            messages.success(request, "Contrato gerado (integridade " + documento.hash_conteudo[:10] + "…). "
                                      "Agora gere o link de assinatura.")
        return redirect(reverse("orcamento_detalhe", args=[pk]) + "#contrato")


class ReabrirContratoView(SuperuserGestaoRequiredMixin, View):
    """Contrato assinado com erro: reabre para corrigir (só a Gestão). O
    assinado fica no histórico como substituído; ao salvar o orçamento, sai
    o contrato novo para o cliente assinar de novo."""
    secao_gestao = "excluir"

    def post(self, request, pk):
        orcamento = get_object_or_404(Orcamento, pk=pk, ativo=True)
        try:
            svc.reabrir_para_corrigir(orcamento, request.user, request.POST.get("motivo", ""))
        except svc.ContratoRecusado as erro:
            messages.error(request, str(erro))
        else:
            messages.success(request, "Orçamento reaberto para correção. O contrato assinado ficou no histórico "
                                      "como substituído. Corrija e salve: sai um contrato novo para o cliente "
                                      "assinar.")
        return redirect(reverse("orcamento_detalhe", args=[pk]) + "#form-orcamento")


class LinkAssinaturaView(SuperuserGestaoRequiredMixin, View):
    """Um link novo de 24 horas, com o QR e a mensagem do WhatsApp (JSON)."""
    secao_gestao = "assinaturas"

    def post(self, request, pk):
        documento = get_object_or_404(DocumentoAssinatura.objects.select_related("orcamento"), pk=pk)
        if not documento.aguardando:
            return JsonResponse({"ok": False, "erro": "Este contrato não espera assinatura."}, status=409)
        if svc.motivo_da_suspensao(documento):
            return JsonResponse({"ok": False, "erro": "Contrato suspenso: a proposta não está mais aprovada."}, status=409)
        canal = "whatsapp" if request.POST.get("canal") == "whatsapp" else "painel"
        token, expira = svc.emitir_link(documento, canal)
        link = endereco_do_site(request, "assinar_contrato", token)
        numero = whatsapp_internacional(documento.orcamento.cliente_telefone)
        texto = quote(svc.mensagem_whatsapp(documento, link))
        from datetime import datetime, timezone as dt_tz
        quando = timezone.localtime(datetime.fromtimestamp(expira, tz=dt_tz.utc))
        return JsonResponse({
            "ok": True, "link": link, "qr": svc.qr_svg(link),
            "whatsapp": f"https://wa.me/{numero}?text={texto}" if numero else f"https://wa.me/?text={texto}",
            "expira": quando.strftime("%d/%m às %H:%M"), "links_gerados": documento.links_gerados,
        })


class ContratoViaView(SuperuserGestaoRequiredMixin, View):
    """A via do contrato no interno (CPF/CNPJ inteiro), para conferir e imprimir/salvar em PDF."""
    secao_gestao = "assinaturas"

    def get(self, request, pk):
        documento = get_object_or_404(DocumentoAssinatura.objects.select_related("orcamento"), pk=pk)
        ctx = contexto_da_folha(documento, painel=True, request=request)
        ctx.update({"diario": svc.linhas_do_diario(documento),
                    "situacao": svc.situacao_do_cartao(documento.orcamento, documento)
                    if documento.situacao != "substituido" else "substituido"})
        if documento.assinado:
            ctx["copia_link"] = endereco_do_site(request, "contrato_assinado", documento.codigo_publico)
        return render(request, "gestao/contrato_via.html", ctx)


class AssinaturasView(SuperuserGestaoRequiredMixin, View):
    secao_gestao = "assinaturas"

    def get(self, request):
        situacao = request.GET.get("situacao", "")
        busca = request.GET.get("q", "").strip()[:80]
        from django.db.models import Count
        from . import testemunhas as tsv
        qs = (DocumentoAssinatura.objects.select_related("orcamento", "orcamento__cliente").prefetch_related("testemunhas")
              .annotate(t_assinadas=Count("testemunhas", filter=Q(testemunhas__situacao="assinado")))
              .order_by("-criado_em", "-id"))
        cliente = None
        if request.GET.get("cliente", "").isdigit():
            cliente = Cliente.objects.filter(pk=int(request.GET["cliente"])).first()
            qs = qs.filter(orcamento__cliente=cliente) if cliente else qs.none()
        if busca:
            filtro = Q(orcamento__cliente_nome__icontains=busca) | Q(orcamento__titulo__icontains=busca) \
                | Q(orcamento__cliente__nome__icontains=busca) | Q(assinante_nome__icontains=busca)
            digitos = somente_digitos(busca)
            if len(digitos) >= 3:
                filtro |= Q(orcamento__cliente_documento__contains=digitos) | Q(assinante_documento__contains=digitos)
            qs = qs.filter(filtro)
        vivos = Q(situacao="aguardando", orcamento__status="APROVADO", orcamento__ativo=True)
        suspensos = Q(situacao="aguardando") & (Q(orcamento__ativo=False) | ~Q(orcamento__status="APROVADO"))
        contagem = {"todas": qs.exclude(situacao="substituido").count(), "aguardando": qs.filter(vivos).count(),
                    "assinado": qs.filter(situacao="assinado").count(), "suspenso": qs.filter(suspensos).count(),
                    "substituido": qs.filter(situacao="substituido").count()}
        com_testemunhas = Q(conteudo__modelo__gte=tsv.MODELO_COM_TESTEMUNHAS)
        completos = Q(situacao="assinado") & com_testemunhas & Q(t_assinadas__gte=2)
        faltam = Q(situacao="assinado") & com_testemunhas & Q(t_assinadas__lt=2)
        contagem["completo"] = qs.filter(completos).count()
        contagem["faltam"] = qs.filter(faltam).count()
        if situacao == "assinado":
            qs = qs.filter(situacao="assinado")
        elif situacao == "aguardando":
            qs = qs.filter(vivos)
        elif situacao == "suspenso":
            qs = qs.filter(suspensos)
        elif situacao == "substituido":
            qs = qs.filter(situacao="substituido")
        elif situacao == "completo":
            qs = qs.filter(completos)
        elif situacao == "faltam":
            qs = qs.filter(faltam)
        else:
            qs = qs.exclude(situacao="substituido")
        pagina = Paginator(qs, 30).get_page(request.GET.get("page"))
        linhas = [{"d": d, "situacao": "substituido" if d.situacao == "substituido"
                   else svc.situacao_do_cartao(d.orcamento, d),
                   "testemunhas": tsv.ROTULOS[tsv.situacao(d, list(d.testemunhas.all()))]} for d in pagina.object_list]
        return render(request, "gestao/assinaturas.html", {
            "linhas": linhas, "page_obj": pagina, "situacao": situacao, "busca": busca, "cliente": cliente,
            "contagem": contagem, "secao_ativa": "assinaturas",
        })


class DadosContratoForm(forms.ModelForm):
    cnpj = forms.CharField(max_length=24, required=False)
    representante_cpf = forms.CharField(max_length=20, required=False)

    def clean_representante_cpf(self):
        from .validacoes import cpf_valido
        numero = somente_digitos(self.cleaned_data.get("representante_cpf"))
        if numero and not cpf_valido(numero):
            raise forms.ValidationError("CPF do representante inválido.")
        return numero

    class Meta:
        model = DadosContrato
        fields = ("razao_social", "nome_fantasia", "cnpj", "endereco_sede", "cidade_foro", "uf_foro",
                  "representante_nome", "representante_rg", "representante_cpf", "representante_endereco",
                  "garantia_meses", "multa_percentual")

    def clean_cnpj(self):
        numero = somente_digitos(self.cleaned_data.get("cnpj"))
        if numero and not cnpj_valido(numero):
            raise forms.ValidationError("CNPJ inválido: confira os números.")
        return numero

    def clean_uf_foro(self):
        return (self.cleaned_data.get("uf_foro") or "").strip().upper()[:2]

    def clean_garantia_meses(self):
        meses = self.cleaned_data.get("garantia_meses")
        if meses is None or not 1 <= meses <= 120:
            raise forms.ValidationError("A garantia vai de 1 a 120 meses.")
        return meses

    def clean_multa_percentual(self):
        pct = self.cleaned_data.get("multa_percentual")
        if pct is None or not 0 <= pct <= 50:
            raise forms.ValidationError("A multa vai de 0% a 50%.")
        return pct


class DadosContratoView(SuperuserGestaoRequiredMixin, View):
    secao_gestao = "dados_contrato"
    template_name = "gestao/dados_contrato.html"

    def _ctx(self, dados, form):
        from .models import TestemunhaHabitual
        assinatura = rep.atual()
        return {"dados": dados, "form": form, "faltando": [],
                "recomendado": dados.faltando_recomendado(), "padrao": DadosContrato.PADRAO,
                "assinatura": assinatura, "assinatura_img": rep.data_url(assinatura.png) if assinatura else "",
                "habituais": TestemunhaHabitual.objects.filter(ativo=True),
                "secao_ativa": "dados_contrato"}

    def get(self, request):
        dados = DadosContrato.atual()
        return render(request, self.template_name, self._ctx(dados, DadosContratoForm(instance=dados)))

    def post(self, request):
        from .models import TestemunhaHabitual
        from .validacoes import cpf_valido
        acao = request.POST.get("acao", "")
        if acao == "testemunha_nova":
            nome = " ".join(request.POST.get("nome", "").split())[:160]
            cpf = somente_digitos(request.POST.get("cpf"))
            if len(nome.split()) < 2 or not cpf_valido(cpf):
                messages.error(request, "Testemunha habitual: escreva o nome completo e um CPF válido.")
            else:
                TestemunhaHabitual.objects.update_or_create(cpf=cpf, defaults={
                    "nome": nome, "telefone": somente_digitos(request.POST.get("telefone"))[:13], "ativo": True})
                messages.success(request, f"{nome} está nas testemunhas habituais.")
            return redirect(reverse("gestao_dados_contrato") + "#testemunhas-habituais")
        if acao == "testemunha_remover":
            TestemunhaHabitual.objects.filter(pk=request.POST.get("pk") or 0).update(ativo=False)
            messages.success(request, "Testemunha tirada da lista.")
            return redirect(reverse("gestao_dados_contrato") + "#testemunhas-habituais")
        dados = DadosContrato.atual()
        form = DadosContratoForm(request.POST, instance=dados)
        if not form.is_valid():
            primeiro = next(iter(form.errors.values()))[0]
            messages.error(request, f"Não foi salvo: {primeiro}")
            return render(request, self.template_name, self._ctx(dados, form), status=400)
        dados = form.save(commit=False)
        dados.atualizado_por = request.user
        dados.save()
        messages.success(request, "Dados do contrato salvos. Valem para os contratos gerados daqui em diante.")
        return redirect("gestao_dados_contrato")


class AssinaturaRepresentanteView(SuperuserGestaoRequiredMixin, View):
    """POST acao=previa (trata e devolve a imagem, sem gravar), salvar ou remover (JSON)."""
    secao_gestao = "dados_contrato"

    def post(self, request):
        acao = request.POST.get("acao", "")
        if acao == "remover":
            rep.remover()
            return JsonResponse({"ok": True, "msg": "Assinatura removida. Os contratos saem sem ela."})
        arquivo = request.FILES.get("arquivo")
        if arquivo is None:
            return JsonResponse({"ok": False, "erro": "Escolha a foto da assinatura."}, status=400)
        if arquivo.size > rep.TETO_DO_ENVIO:
            return JsonResponse({"ok": False, "erro": "A foto é grande demais (limite de 6 MB)."}, status=400)
        dados = arquivo.read(rep.TETO_DO_ENVIO + 1)
        try:
            if acao == "salvar":
                linha = rep.salvar(dados, request.user)
                return JsonResponse({"ok": True, "imagem": rep.data_url(linha.png),
                                     "msg": "Assinatura salva. Ela aparece nos contratos já assinados pelo cliente."})
            png, _largura, _altura = rep.tratar(dados)
            return JsonResponse({"ok": True, "imagem": rep.data_url(png)})
        except rep.ImagemRecusada as erro:
            return JsonResponse({"ok": False, "erro": str(erro)}, status=400)


# ======================================================================
# TESTEMUNHAS, DOSSIÊ
# ======================================================================
class TestemunhaJanelaView(SuperuserGestaoRequiredMixin, View):
    """Indicar (ou trocar) a testemunha 1 ou 2 do contrato, na janela do app."""
    secao_gestao = "assinaturas"

    def _render(self, request, documento, ordem, erro="", dados=None, status=200):
        from .models import TestemunhaHabitual
        atual = documento.testemunhas.filter(ordem=ordem).first()
        return render(request, "gestao/partes/janela_testemunha.html", {
            "documento": documento, "ordem": ordem, "atual": atual, "erro": erro, "dados": dados or {},
            "habituais": TestemunhaHabitual.objects.filter(ativo=True).order_by("nome"),
        }, status=status)

    def get(self, request, pk, ordem):
        documento = get_object_or_404(DocumentoAssinatura, pk=pk)
        return self._render(request, documento, ordem)

    def post(self, request, pk, ordem):
        from . import testemunhas as tsv
        from .models import TestemunhaHabitual
        documento = get_object_or_404(DocumentoAssinatura, pk=pk)
        dados = {"nome": request.POST.get("nome", ""), "cpf": request.POST.get("cpf", ""), "telefone": request.POST.get("telefone", "")}
        habitual = request.POST.get("habitual", "")
        if habitual.isdigit():
            h = TestemunhaHabitual.objects.filter(pk=int(habitual), ativo=True).first()
            if h:
                dados = {"nome": h.nome, "cpf": h.cpf, "telefone": h.telefone}
        try:
            tsv.indicar(documento, ordem, usuario=request.user, **dados)
        except tsv.TestemunhaRecusada as erro:
            if request.headers.get("X-Janela") == "1":
                return self._render(request, documento, ordem, erro=str(erro), dados=dados, status=400)
            messages.error(request, str(erro))
            return redirect(reverse("orcamento_detalhe", args=[documento.orcamento_id]) + "#contrato")
        from .equipe import pode
        if request.POST.get("guardar") == "1" and not habitual and pode(request.user, "dados_contrato"):
            TestemunhaHabitual.objects.get_or_create(cpf=somente_digitos(dados["cpf"]),
                                                     defaults={"nome": dados["nome"], "telefone": somente_digitos(dados["telefone"])})
        msg = f"Testemunha {ordem} indicada."
        if request.headers.get("X-Janela") == "1":
            return JsonResponse({"ok": True, "msg": msg, "atualizar": "#contrato"})
        messages.success(request, msg)
        return redirect(reverse("orcamento_detalhe", args=[documento.orcamento_id]) + "#contrato")


class LinkTestemunhaView(SuperuserGestaoRequiredMixin, View):
    secao_gestao = "assinaturas"

    def post(self, request, pk):
        from . import testemunhas as tsv
        from .models import AssinaturaTestemunha
        t = get_object_or_404(AssinaturaTestemunha.objects.select_related("documento"), pk=pk)
        if t.assinado:
            return JsonResponse({"ok": False, "erro": "Esta testemunha já assinou."}, status=409)
        if not t.documento.assinado:
            return JsonResponse({"ok": False, "erro": "O link da testemunha sai depois que o cliente assinar."}, status=409)
        if t.documento.situacao == DocumentoAssinatura.Situacao.SUBSTITUIDO:
            return JsonResponse({"ok": False, "erro": "Contrato substituído."}, status=409)
        token = tsv.emitir_link(t)
        link = endereco_do_site(request, "contrato_testemunha", token)
        numero = whatsapp_internacional(t.telefone)
        texto = quote("\n".join([f"Olá, {t.nome.split(' ')[0]}!", "",
                                  f"Você foi indicado(a) como testemunha {t.ordem} do contrato da proposta "
                                  f"{(t.documento.conteudo.get('proposta') or {}).get('codigo', '')} da ArtSkala.",
                                  "Confira e assine pelo celular (o link vale 24 horas):", link]))
        return JsonResponse({"ok": True, "link": link, "qr": svc.qr_svg(link), "nome": t.nome, "ordem": t.ordem,
                             "whatsapp": f"https://wa.me/{numero}?text={texto}" if numero else f"https://wa.me/?text={texto}"})


class DossieView(SuperuserGestaoRequiredMixin, View):
    """Tudo o que um advogado pediria para cobrar, numa página para imprimir/PDF."""
    secao_gestao = "assinaturas"

    def get(self, request, pk):
        from . import testemunhas as tsv
        documento = get_object_or_404(DocumentoAssinatura.objects.select_related("orcamento", "orcamento__cliente"), pk=pk)
        o = documento.orcamento
        ctx = contexto_da_folha(documento, painel=True, request=request)
        testemunhas = list(documento.testemunhas.all())
        ctx.update({
            "o": o, "diario": list(reversed(svc.linhas_do_diario(documento))),
            "situacao_rotulo": tsv.ROTULOS[tsv.situacao(documento, testemunhas)],
            "lista_testemunhas": testemunhas, "integro": svc.hash_do_retrato(documento.conteudo) == documento.hash_conteudo,
            "gerado_em": timezone.localtime(),
            "outros_contratos": DocumentoAssinatura.objects.filter(orcamento=o).exclude(pk=documento.pk).order_by("criado_em"),
            "codigo_cliente": tsv.codigo_legivel(documento.codigo_verificacao),
            "codigos_testemunhas": {t.ordem: tsv.codigo_legivel(t.codigo_verificacao) for t in testemunhas},
            "pagamentos": list(o.pagamentos.select_related("registrado_por")),
        })
        return render(request, "gestao/dossie.html", ctx)

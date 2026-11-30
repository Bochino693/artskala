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
        "faltando_empresa": dados.faltando_essencial(),
        "mudou": bool(documento and not documento.assinado
                      and (documento.conteudo or {}).get("origem") != svc.impressao_do_orcamento(orcamento)),
        "diario": svc.linhas_do_diario(documento)[:8] if documento else [],
    }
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
        ctx = contexto_da_folha(documento, painel=True)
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
        qs = DocumentoAssinatura.objects.select_related("orcamento", "orcamento__cliente").order_by("-criado_em", "-id")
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
        if situacao == "assinado":
            qs = qs.filter(situacao="assinado")
        elif situacao == "aguardando":
            qs = qs.filter(vivos)
        elif situacao == "suspenso":
            qs = qs.filter(suspensos)
        elif situacao == "substituido":
            qs = qs.filter(situacao="substituido")
        else:
            qs = qs.exclude(situacao="substituido")
        pagina = Paginator(qs, 30).get_page(request.GET.get("page"))
        linhas = [{"d": d, "situacao": "substituido" if d.situacao == "substituido"
                   else svc.situacao_do_cartao(d.orcamento, d)} for d in pagina.object_list]
        return render(request, "gestao/assinaturas.html", {
            "linhas": linhas, "page_obj": pagina, "situacao": situacao, "busca": busca, "cliente": cliente,
            "contagem": contagem, "secao_ativa": "assinaturas",
        })


class DadosContratoForm(forms.ModelForm):
    cnpj = forms.CharField(max_length=24, required=False)

    class Meta:
        model = DadosContrato
        fields = ("razao_social", "nome_fantasia", "cnpj", "endereco_sede", "cidade_foro", "uf_foro",
                  "representante_nome", "representante_rg", "representante_endereco", "garantia_meses",
                  "multa_percentual")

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
    secao_gestao = "assinaturas"
    template_name = "gestao/dados_contrato.html"

    def _ctx(self, dados, form):
        assinatura = rep.atual()
        return {"dados": dados, "form": form, "faltando": dados.faltando_essencial(),
                "recomendado": dados.faltando_recomendado(),
                "assinatura": assinatura, "assinatura_img": rep.data_url(assinatura.png) if assinatura else "",
                "secao_ativa": "dados_contrato"}

    def get(self, request):
        dados = DadosContrato.atual()
        return render(request, self.template_name, self._ctx(dados, DadosContratoForm(instance=dados)))

    def post(self, request):
        dados = DadosContrato.atual()
        form = DadosContratoForm(request.POST, instance=dados)
        if not form.is_valid():
            primeiro = next(iter(form.errors.values()))[0]
            messages.error(request, f"Não foi salvo: {primeiro}")
            return render(request, self.template_name, self._ctx(dados, form), status=400)
        dados = form.save(commit=False)
        dados.atualizado_por = request.user
        dados.save()
        falta = dados.faltando_essencial()
        if falta:
            messages.info(request, "Salvo. Ainda falta para o contrato sair: " + ", ".join(falta) + ".")
        else:
            messages.success(request, "Dados do contrato salvos. Valem para os contratos gerados daqui em diante.")
        return redirect("gestao_dados_contrato")


class AssinaturaRepresentanteView(SuperuserGestaoRequiredMixin, View):
    """POST acao=previa (trata e devolve a imagem, sem gravar), salvar ou remover (JSON)."""
    secao_gestao = "assinaturas"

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

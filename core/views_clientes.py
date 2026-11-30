"""Tela Clientes da gestão (/interno/clientes/): lista, busca, cadastro e ficha.

Só quem tem a função Gestão (superusuário) abre: a seção "clientes" não
está liberada para Vendas nem Produção em core/equipe.py.
"""
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Max, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views import View

from .clientes import ClienteForm, buscar, dados_para_orcamento
from .models import Cliente, DocumentoAssinatura
from .validacoes import somente_digitos
from .views import SuperuserGestaoRequiredMixin


def _avisar_erros(request, form):
    primeiro = next(iter(form.errors.values()), None)
    texto = primeiro[0] if primeiro else "Confira os campos marcados."
    messages.error(request, f"Não foi salvo: {texto}")


class ClientesView(SuperuserGestaoRequiredMixin, View):
    secao_gestao = "clientes"
    template_name = "gestao/clientes.html"

    def _contexto(self, request, form=None):
        busca = request.GET.get("q", "").strip()[:80]
        filtro = request.GET.get("filtro", "")
        qs = Cliente.objects.filter(ativo=True).annotate(
            n_orcamentos=Count("orcamentos", filter=Q(orcamentos__ativo=True), distinct=True),
            ultimo_orcamento=Max("orcamentos__criacao", filter=Q(orcamentos__ativo=True)),
        )
        if busca:
            filtro_q = Q(nome__icontains=busca) | Q(nome_fantasia__icontains=busca) | Q(email__icontains=busca) \
                | Q(contato__icontains=busca) | Q(cidade__icontains=busca)
            digitos = somente_digitos(busca)
            if len(digitos) >= 3:
                filtro_q |= Q(documento__contains=digitos) | Q(telefone__contains=digitos)
            qs = qs.filter(filtro_q)
        if filtro == "pf":
            qs = qs.filter(tipo="PF")
        elif filtro == "pj":
            qs = qs.filter(tipo="PJ")
        elif filtro == "incompletos":
            qs = qs.filter(Q(documento="") | Q(endereco="") | Q(cidade="") | (Q(telefone="") & Q(email="")))
        pagina = Paginator(qs.order_by("nome", "id"), 24).get_page(request.GET.get("page"))
        todos = Cliente.objects.filter(ativo=True)
        return {
            "clientes": pagina.object_list,
            "page_obj": pagina,
            "busca": busca,
            "filtro": filtro,
            "total": todos.count(),
            "total_pj": todos.filter(tipo="PJ").count(),
            "incompletos": todos.filter(Q(documento="") | Q(endereco="") | Q(cidade="") | (Q(telefone="") & Q(email=""))).count(),
            "form": form or ClienteForm(),
            "abrir_novo": form is not None or request.GET.get("novo") == "1",
            "secao_ativa": "clientes",
        }

    def get(self, request):
        return render(request, self.template_name, self._contexto(request))

    def post(self, request):
        form = ClienteForm(request.POST)
        if not form.is_valid():
            _avisar_erros(request, form)
            return render(request, self.template_name, self._contexto(request, form), status=400)
        cliente = form.save(commit=False)
        cliente.criado_por = request.user
        cliente.save()
        messages.success(request, "Cliente cadastrado.")
        return redirect("gestao_cliente", pk=cliente.pk)


class ClienteDetalheView(SuperuserGestaoRequiredMixin, View):
    secao_gestao = "clientes"
    template_name = "gestao/cliente_detalhe.html"

    def _contexto(self, cliente, form=None):
        orcamentos = list(cliente.orcamentos.filter(ativo=True).prefetch_related("itens").order_by("-criacao"))
        aprovados = [o for o in orcamentos if o.status == "APROVADO"]
        return {
            "cliente": cliente,
            "form": form or ClienteForm(instance=cliente),
            "orcamentos": orcamentos,
            "total_aprovado": sum((o.valor_total() for o in aprovados), 0),
            "n_aprovados": len(aprovados),
            "assinaturas": self._assinaturas(cliente),
            "devendo": self._devendo(cliente),
            "secao_ativa": "clientes",
        }

    def _devendo(self, cliente):
        from .equipe import pode
        if not pode(self.request.user, "pagamentos"):
            return None
        from .pagamentos import em_aberto_do_cliente
        itens = em_aberto_do_cliente(cliente)
        return {"itens": itens, "aberto": sum((i.saldo for i in itens), 0),
                "atraso": sum((i.saldo for i in itens if i.situacao == "vencida"), 0)}

    @staticmethod
    def _assinaturas(cliente):
        from .testemunhas import ROTULOS, situacao
        docs = list(DocumentoAssinatura.objects.filter(orcamento__cliente=cliente).exclude(situacao="substituido")
                    .select_related("orcamento").prefetch_related("testemunhas").order_by("-criado_em"))
        for d in docs:
            d.rotulo_testemunhas = ROTULOS[situacao(d, list(d.testemunhas.all()))]
        return docs

    def get(self, request, pk):
        cliente = get_object_or_404(Cliente, pk=pk, ativo=True)
        return render(request, self.template_name, self._contexto(cliente))

    def post(self, request, pk):
        cliente = get_object_or_404(Cliente, pk=pk, ativo=True)
        form = ClienteForm(request.POST, instance=cliente)
        if not form.is_valid():
            _avisar_erros(request, form)
            return render(request, self.template_name, self._contexto(cliente, form), status=400)
        form.save()
        messages.success(request, "Cadastro salvo.")
        return redirect("gestao_cliente", pk=cliente.pk)


def eh_janela(request):
    """O pedido veio da janela (modal/folha) do app (core/static/gestao/app.js)."""
    return request.headers.get("X-Janela") == "1"


class ClienteJanelaView(SuperuserGestaoRequiredMixin, View):
    """Novo cliente e editar cliente na janela do app. Sem a janela (sem JS),
    leva às páginas de sempre."""
    secao_gestao = "clientes"

    def _render(self, request, form, cliente, status=200):
        acao = reverse("gestao_cliente_editar", args=[cliente.pk]) if cliente else reverse("gestao_cliente_novo")
        return render(request, "gestao/partes/janela_cliente.html", {"form": form, "cliente": cliente, "acao": acao},
                      status=status)

    def get(self, request, pk=None):
        cliente = get_object_or_404(Cliente, pk=pk, ativo=True) if pk else None
        if not eh_janela(request):
            return redirect("gestao_cliente", pk=pk) if pk else redirect(reverse("gestao_clientes") + "?novo=1")
        return self._render(request, ClienteForm(instance=cliente), cliente)

    def post(self, request, pk=None):
        cliente = get_object_or_404(Cliente, pk=pk, ativo=True) if pk else None
        form = ClienteForm(request.POST, instance=cliente)
        if not form.is_valid():
            if eh_janela(request):
                return self._render(request, form, cliente, status=400)
            _avisar_erros(request, form)
            return redirect(reverse("gestao_clientes") + "?novo=1")
        novo = form.save(commit=False)
        if not cliente:
            novo.criado_por = request.user
        novo.save()
        msg = "Cadastro salvo." if cliente else f"Cliente {novo.nome} cadastrado."
        if eh_janela(request):
            return JsonResponse({"ok": True, "msg": msg, "atualizar": "#lista-clientes, #ficha-cliente",
                                 "ir": reverse("gestao_cliente", args=[novo.pk])})
        messages.success(request, msg)
        return redirect("gestao_cliente", pk=novo.pk)


class ClientesBuscaView(SuperuserGestaoRequiredMixin, View):
    """JSON para escolher o cliente na tela do orçamento (mesmo acesso dela)."""
    secao_gestao = "orcamentos"

    def get(self, request):
        return JsonResponse({"clientes": [dados_para_orcamento(c) for c in buscar(request.GET.get("q", ""))]})

import json
import re

from django.conf import settings
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, Prefetch, Q
from django.db.models.functions import TruncMonth
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.utils.http import url_has_allowed_host_and_scheme
from django.core.paginator import Paginator
from django.views import View

from .models import (
    Carrinho,
    CategoriaProdutos,
    ImagemProduto,
    ImagemProjeto,
    ItemCarrinho,
    ItemOrcamento,
    ItemPedido,
    Orcamento,
    Pedido,
    PerfilUsuario,
    PostInstagram,
    Produto,
    Projeto,
)

from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib import messages
from django.shortcuts import redirect


class SuperuserGestaoRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Acesso à gestão pela função da pessoa (core/equipe.py). Superusuário pode
    tudo; Vendas e Produção só as telas da sua função."""
    login_url = "interno_login"
    secao_gestao = None

    def test_func(self):
        from .equipe import pode
        return pode(self.request.user, self.secao_gestao)

    def handle_no_permission(self):
        from django.contrib.auth.views import redirect_to_login
        from .equipe import eh_equipe

        user = self.request.user
        if user.is_authenticated and eh_equipe(user):
            # é da equipe, mas a função não abre esta tela
            messages.error(self.request, "Sua função na equipe não tem acesso a esta tela.")
            return redirect("gestao_dashboard")
        if getattr(self.request, 'is_interno', False) and user.is_authenticated:
            from django.http import HttpResponseForbidden
            return HttpResponseForbidden('Acesso permitido somente à equipe autorizada.')
        if user.is_authenticated:
            messages.error(
                self.request,
                "Você não tem permissão para acessar a área de gestão. Entre com um usuário da equipe."
            )
        return redirect_to_login(self.request.get_full_path(), reverse("interno_login"))


# ============================================================
# HELPERS GERAIS
# ============================================================

def _to_decimal(valor, default="0"):
    """Aceita "R$ 1.234,56", "1234.56", "1,5"... (campos com máscara da gestão)."""
    from .dinheiro import para_decimal
    return para_decimal(valor, default)


def _to_date(valor):
    """Data do formulário ("2026-12-10"). Ano de 2 dígitos (26 vira 0026 no navegador)
    vira 2026; data impossível ("2026-02-30") ou texto solto viram None, sem erro 500."""
    if not valor:
        return None
    try:
        data = parse_date(str(valor).strip())
    except ValueError:
        return None
    if data and data.year < 100:
        try:
            data = data.replace(year=data.year + 2000)
        except ValueError:
            data = data.replace(year=data.year + 2000, day=28)
    return data


def _decimal_float(valor):
    try:
        return float(valor)
    except Exception:
        return 0.0


def _perfil_defaults():
    return {
        "telefone": "",
        "cpf": "",
        "endereco": "",
        "cidade": "",
        "estado": "",
        "cep": "",
    }


def _produtos_ativos():
    imagens_validas = ImagemProduto.objects.exclude(imagem="")
    return (
        Produto.objects.filter(ativo=True)
        .select_related("categoria")
        .prefetch_related(Prefetch("imagens", queryset=imagens_validas))
    )


def _projetos_ativos():
    imagens_validas = ImagemProjeto.objects.exclude(imagem="")
    return Projeto.objects.filter(ativo=True).prefetch_related(
        Prefetch("imagens", queryset=imagens_validas)
    )


def _resumo_carrinho(carrinho):
    itens = carrinho.itens.select_related("produto")
    total_itens = sum(item.quantidade for item in itens)
    total_valor = sum((item.subtotal() for item in itens), Decimal("0.00"))
    return total_itens, total_valor


def _orcamentos_usuario(request):
    """Orçamentos da equipe toda (a gestão é só para superusuários)."""
    return (
        Orcamento.objects.filter(ativo=True)
        .select_related("usuario", "cliente")
        .prefetch_related("itens", "itens__produto", "itens__projeto", "pagamentos")
    )


def _montar_linha_orcamento(orcamento):
    bruto = orcamento.valor_bruto()
    desconto = orcamento.valor_desconto()
    total = orcamento.valor_total()
    custo = orcamento.custo_total()
    lucro = orcamento.lucro_estimado()
    margem = orcamento.margem_lucro_percentual()

    return {
        "orcamento": orcamento,
        "bruto": bruto,
        "desconto": desconto,
        "total": total,
        "custo": custo,
        "lucro": lucro,
        "margem": margem,
    }


def _dados_grafico_mensal_orcamentos(orcamentos):
    dados = {}

    for orcamento in orcamentos:
        mes = timezone.localtime(orcamento.criacao).strftime("%m/%Y")

        if mes not in dados:
            dados[mes] = {
                "receita": Decimal("0.00"),
                "custo": Decimal("0.00"),
                "lucro": Decimal("0.00"),
                "quantidade": 0,
            }

        dados[mes]["receita"] += orcamento.valor_total()
        dados[mes]["custo"] += orcamento.custo_total()
        dados[mes]["lucro"] += orcamento.lucro_estimado()
        dados[mes]["quantidade"] += 1

    labels = list(dados.keys())

    return {
        "labels": labels,
        "receita": [_decimal_float(dados[mes]["receita"]) for mes in labels],
        "custo": [_decimal_float(dados[mes]["custo"]) for mes in labels],
        "lucro": [_decimal_float(dados[mes]["lucro"]) for mes in labels],
        "quantidade": [dados[mes]["quantidade"] for mes in labels],
    }


# ============================================================
# SITE PÚBLICO
# ============================================================

def _chave_foto(nome):
    """Mesmo arquivo de foto em lugares diferentes (produto e projeto): nome sem a
    pasta, a extensão e o sufixo aleatório que o storage põe em nomes repetidos."""
    base = str(nome).rsplit("/", 1)[-1].rsplit(".", 1)[0].lower()
    return re.sub(r"_[a-z0-9]{5,8}$", "", base)


def _faixa_trabalhos(limite=14, minimo=10):
    """Duas faixas de fotos que passam sozinhas na home: projetos numa direção e
    produtos/serviços na outra, sem repetir a mesma foto. Cada faixa é repetida até
    ter fotos suficientes para cobrir a tela sem buraco no giro."""
    vistas = set()
    ida = []
    for projeto in _projetos_ativos().order_by("-criacao")[:limite]:
        fotos = [f for f in projeto.imagens.all() if f.imagem]
        if not fotos:
            continue
        vistas.update(_chave_foto(f.imagem.name) for f in fotos)
        ida.append({
            "foto": fotos[0].imagem.url,
            "titulo": projeto.titulo,
            "legenda": projeto.cliente or "Projeto realizado",
            "tag": "Projeto",
            "link": reverse("project_detail", args=[projeto.pk]),
        })

    volta = []
    for produto in _produtos_ativos().order_by("-criacao")[:limite * 3]:
        usadas = 0
        for foto in produto.imagens.all():
            chave = _chave_foto(foto.imagem.name) if foto.imagem else None
            if chave is None or chave in vistas:
                continue
            vistas.add(chave)
            volta.append({
                "foto": foto.imagem.url,
                "titulo": produto.nome_produto,
                "preco": produto.preco_atual(),
                "tag": produto.categoria.nome_categoria if produto.categoria_id else "Produto",
                "link": reverse("product_detail", args=[produto.pk]),
            })
            usadas += 1
            if usadas == 2:
                break
        if len(volta) >= limite:
            break

    if len(ida) + len(volta) < 4:
        return None
    if len(volta) < 4 or len(ida) < 4:          # pouca coisa: uma faixa só
        ida, volta = ida + volta, []

    linhas = []
    for itens, sentido in ((ida, "ida"), (volta, "volta")):
        if not itens:
            continue
        repetidos = list(itens)
        while len(repetidos) < minimo:            # cópias: fora do leitor de tela e do Tab
            repetidos += [dict(item, repetido=True) for item in itens]
        # ~5 s por foto: mesma velocidade nas duas faixas
        linhas.append({"itens": repetidos, "sentido": sentido, "tempo": len(repetidos) * 5})
    return {"linhas": linhas, "total": len(ida) + len(volta)}


class HomeView(View):
    def get(self, request):
        produtos = list(_produtos_ativos().order_by("-criacao")[:8])
        ctx = {
            "produtos": produtos,
            # vitrine do topo: os mais novos que têm foto
            "vitrine": [p for p in produtos if p.imagens.all()][:5],
            "projetos": _projetos_ativos().order_by("-criacao")[:6],
            "categorias": CategoriaProdutos.objects.filter(ativo=True).annotate(
                total_produtos=Count("produtos", filter=Q(produtos__ativo=True))
            ),
            "total_produtos": Produto.objects.filter(ativo=True).count(),
            "total_projetos": Projeto.objects.filter(ativo=True).count(),
            "posts_instagram": PostInstagram.objects.filter(ativo=True)
            .exclude(imagem="").exclude(imagem__isnull=True)[:6],
            "trabalhos": _faixa_trabalhos(),
        }
        return render(request, "home.html", ctx)


class ProductsView(View):
    def get(self, request):
        categoria_id = request.GET.get("categoria")
        produtos = _produtos_ativos().order_by("nome_produto")
        categoria_ativa = None

        if categoria_id:
            try:
                categoria_ativa = int(categoria_id)
                produtos = produtos.filter(categoria_id=categoria_ativa)
            except (TypeError, ValueError):
                categoria_ativa = None

        busca = request.GET.get("q", "").strip()[:80]
        if busca:
            produtos = produtos.filter(
                Q(nome_produto__icontains=busca)
                | Q(descricao_produto__icontains=busca)
                | Q(categoria__nome_categoria__icontains=busca)
            )

        ctx = {
            "produtos": produtos,
            "categorias": CategoriaProdutos.objects.filter(ativo=True)
            .annotate(total_produtos=Count("produtos", filter=Q(produtos__ativo=True)))
            .order_by("nome_categoria"),
            "categoria_ativa": categoria_ativa,
            "busca": busca,
        }
        return render(request, "products.html", ctx)


class ProductDetailView(View):
    def get(self, request, pk):
        produto = get_object_or_404(_produtos_ativos(), pk=pk)

        relacionados = (
            Produto.objects.filter(categoria=produto.categoria, ativo=True)
            .exclude(pk=produto.pk)
            .select_related("categoria")[:4]
        )

        ctx = {
            "produto": produto,
            "imagens": produto.imagens.all(),
            "relacionados": relacionados,
        }
        return render(request, "product.html", ctx)


class CategoriesView(View):
    def get(self, request):
        categorias = (
            CategoriaProdutos.objects.filter(ativo=True)
            .annotate(total_produtos=Count("produtos", filter=Q(produtos__ativo=True)))
            .order_by("nome_categoria")
        )

        ctx = {
            "categorias": categorias,
            "total_categorias": categorias.count(),
            "total_produtos": Produto.objects.filter(ativo=True).count(),
        }
        return render(request, "categories.html", ctx)


class CategoryDetailView(View):
    def get(self, request, pk):
        categoria = get_object_or_404(
            CategoriaProdutos.objects.filter(ativo=True).annotate(
                total_produtos=Count("produtos", filter=Q(produtos__ativo=True))
            ),
            pk=pk,
        )

        produtos = _produtos_ativos().filter(categoria=categoria).order_by("nome_produto")

        categorias = (
            CategoriaProdutos.objects.filter(ativo=True)
            .annotate(total_produtos=Count("produtos", filter=Q(produtos__ativo=True)))
            .order_by("nome_categoria")
        )

        ctx = {
            "categoria": categoria,
            "categorias": categorias,
            "produtos": produtos,
        }
        return render(request, "category_detail.html", ctx)


class ProjectsView(View):
    def get(self, request):
        ctx = {
            "projetos": _projetos_ativos().order_by("-criacao"),
        }
        return render(request, "projects.html", ctx)


class ProjectDetailView(View):
    def get(self, request, pk):
        projeto = get_object_or_404(_projetos_ativos(), pk=pk)

        ctx = {
            "projeto": projeto,
            "imagens": projeto.imagens.all(),
        }
        return render(request, "project_detail.html", ctx)


# ============================================================
# CARRINHO
# ============================================================

class CartView(View):
    def get(self, request):
        if not request.user.is_authenticated:
            messages.warning(request, "Faça login ou crie uma conta para acessar o carrinho.")
            return redirect("login")

        carrinho, _created = Carrinho.objects.get_or_create(
            usuario=request.user
        )

        itens = (
            carrinho.itens
            .select_related("produto", "produto__categoria")
            .prefetch_related("produto__imagens")
        )

        total = sum((item.subtotal() for item in itens), Decimal("0.00"))

        return render(
            request,
            "cart.html",
            {
                "carrinho": carrinho,
                "itens": itens,
                "total": total,
            },
        )


class AddToCartView(View):
    def post(self, request, pk):
        is_ajax = request.headers.get("x-requested-with") == "XMLHttpRequest"

        if not request.user.is_authenticated:
            if is_ajax:
                return JsonResponse(
                    {
                        "success": False,
                        "auth_required": True,
                        "redirect": reverse("login"),
                        "message": "Faça login ou crie uma conta para adicionar ao carrinho.",
                    },
                    status=401,
                )

            messages.warning(
                request,
                "Faça login ou crie uma conta para adicionar produtos ao carrinho."
            )
            return redirect("login")

        produto = get_object_or_404(
            Produto,
            pk=pk,
            ativo=True,
        )

        if produto.estoque <= 0:
            if is_ajax:
                return JsonResponse(
                    {
                        "success": False,
                        "message": "Este produto está disponível somente sob consulta.",
                    },
                    status=400,
                )

            messages.warning(
                request,
                "Este produto está disponível somente sob consulta."
            )
            return redirect("product_detail", pk=produto.pk)

        try:
            quantidade = int(request.POST.get("quantidade", 1))
        except (TypeError, ValueError):
            quantidade = 1

        quantidade = max(1, quantidade)

        carrinho, _created = Carrinho.objects.get_or_create(
            usuario=request.user
        )

        item, criado = ItemCarrinho.objects.get_or_create(
            carrinho=carrinho,
            produto=produto,
            defaults={
                "quantidade": quantidade,
            },
        )

        if not criado:
            item.quantidade += quantidade
            item.save(update_fields=["quantidade", "modificado"])

        total_itens, total_valor = _resumo_carrinho(carrinho)

        if is_ajax:
            return JsonResponse(
                {
                    "success": True,
                    "message": "Produto adicionado ao carrinho.",
                    "total_itens": total_itens,
                    "total_valor": str(total_valor),
                    "item_id": item.id,
                    "item_quantidade": item.quantidade,
                    "item_subtotal": str(item.subtotal()),
                }
            )

        messages.success(
            request,
            f"{produto.nome_produto} foi adicionado ao carrinho."
        )
        return redirect("cart")


class UpdateCartItemView(View):
    def post(self, request, pk):
        if not request.user.is_authenticated:
            return JsonResponse(
                {
                    "success": False,
                    "auth_required": True,
                    "redirect": reverse("login"),
                },
                status=401,
            )

        item = get_object_or_404(
            ItemCarrinho,
            pk=pk,
            carrinho__usuario=request.user,
        )

        acao = request.POST.get("acao", "incrementar")
        removido = False

        if acao == "incrementar":
            item.quantidade += 1
            item.save(update_fields=["quantidade", "modificado"])

        elif acao == "decrementar":
            item.quantidade -= 1

            if item.quantidade <= 0:
                item.delete()
                removido = True
            else:
                item.save(update_fields=["quantidade", "modificado"])

        elif acao == "definir":
            try:
                nova_quantidade = int(request.POST.get("quantidade", 1))
            except (TypeError, ValueError):
                nova_quantidade = 1

            if nova_quantidade <= 0:
                item.delete()
                removido = True
            else:
                item.quantidade = nova_quantidade
                item.save(update_fields=["quantidade", "modificado"])

        carrinho = get_object_or_404(
            Carrinho,
            usuario=request.user,
        )

        total_itens, total_valor = _resumo_carrinho(carrinho)

        return JsonResponse(
            {
                "success": True,
                "removido": removido,
                "item_quantidade": 0 if removido else item.quantidade,
                "item_subtotal": "0" if removido else str(item.subtotal()),
                "total_itens": total_itens,
                "total_valor": str(total_valor),
            }
        )


class RemoveCartItemView(View):
    def post(self, request, pk):
        if not request.user.is_authenticated:
            return JsonResponse(
                {
                    "success": False,
                    "auth_required": True,
                    "redirect": reverse("login"),
                },
                status=401,
            )

        item = get_object_or_404(
            ItemCarrinho,
            pk=pk,
            carrinho__usuario=request.user,
        )

        item.delete()

        carrinho = get_object_or_404(
            Carrinho,
            usuario=request.user,
        )

        total_itens, total_valor = _resumo_carrinho(carrinho)

        return JsonResponse(
            {
                "success": True,
                "total_itens": total_itens,
                "total_valor": str(total_valor),
            }
        )

# ============================================================
# CHECKOUT / PEDIDOS DO SITE
# ============================================================

class CheckoutView(View):
    def get(self, request):
        if not request.user.is_authenticated:
            return redirect("login")

        carrinho, _created = Carrinho.objects.get_or_create(usuario=request.user)

        itens = (
            carrinho.itens.select_related("produto")
            .prefetch_related("produto__imagens")
        )

        if not itens.exists():
            messages.info(request, "Seu carrinho está vazio.")
            return redirect("cart")

        total = sum((item.subtotal() for item in itens), Decimal("0.00"))

        perfil, _created = PerfilUsuario.objects.get_or_create(
            usuario=request.user,
            defaults=_perfil_defaults(),
        )

        from .ofertas import desconto_cupom
        codigo, desconto = '', Decimal('0.00')
        try:
            codigo, desconto = desconto_cupom(request.GET.get('cupom', ''), itens)
        except ValidationError as exc:
            messages.error(request, ' '.join(exc.messages))
        ctx = {
            "cupom": codigo,
            "desconto_cupom": desconto,
            "total_final": total - desconto,
            "carrinho": carrinho,
            "itens": itens,
            "total": total,
            "perfil": perfil,
            "metodos_pagamento": Pedido.METODOS_PAGAMENTO,
        }

        return render(request, "checkout.html", ctx)

    def post(self, request):
        if not request.user.is_authenticated:
            return redirect("login")

        carrinho = get_object_or_404(Carrinho, usuario=request.user)
        itens = list(carrinho.itens.select_related("produto"))

        if not itens:
            messages.error(request, "Seu carrinho está vazio.")
            return redirect("cart")

        endereco = request.POST.get("endereco", "").strip()
        metodo_pagamento = request.POST.get("metodo_pagamento", "A_COMBINAR").strip()

        metodos_validos = dict(Pedido.METODOS_PAGAMENTO).keys()

        if not endereco:
            messages.error(request, "Informe o endereço de entrega.")
            return redirect("checkout")

        if metodo_pagamento not in metodos_validos:
            messages.error(request, "Escolha uma forma de pagamento válida.")
            return redirect("checkout")

        from .ofertas import desconto_cupom
        try:
            codigo, desconto = desconto_cupom(request.POST.get('cupom', ''), itens)
        except ValidationError as exc:
            messages.error(request, ' '.join(exc.messages))
            return redirect('checkout')
        with transaction.atomic():
            pedido = Pedido.objects.create(
                cupom_codigo=codigo, desconto_cupom=desconto,
                usuario=request.user,
                endereco=endereco,
                metodo_pagamento=metodo_pagamento,
                status="PENDENTE",
            )

            for item in itens:
                ItemPedido.objects.create(
                    pedido=pedido,
                    produto=item.produto,
                    quantidade=item.quantidade,
                    preco_unitario=item.produto.preco_atual(),
                    custo_unitario=item.produto.custo,
                )

            pedido.recalcular_totais(salvar=True)
            carrinho.itens.all().delete()
            from .diario import avisar
            from .dinheiro import formatar_brl
            avisar("pedido_novo", f"Pedido novo no site · #{pedido.pk}",
                   texto=f"{request.user.get_full_name() or request.user.username} · {formatar_brl(pedido.valor_total)}"
                         f" · {pedido.get_metodo_pagamento_display()}",
                   url=reverse("gestao_pedido_detalhe", args=[pedido.pk]), origem="cliente", nivel="sucesso",
                   secao="pedidos")

        messages.success(request, "Pedido realizado com sucesso!")
        return redirect("order_detail", pk=pedido.pk)


class OrdersView(View):
    def get(self, request):
        if not request.user.is_authenticated:
            return redirect("login")

        pedidos = (
            Pedido.objects.filter(usuario=request.user)
            .order_by("-criacao")
            .prefetch_related("itens__produto")
        )

        return render(request, "orders.html", {"pedidos": pedidos})


class OrderDetailView(View):
    def get(self, request, pk):
        if not request.user.is_authenticated:
            return redirect("login")

        pedido = get_object_or_404(
            Pedido.objects.prefetch_related("itens__produto"),
            pk=pk,
            usuario=request.user,
        )

        return render(
            request,
            "order_detail.html",
            {
                "pedido": pedido,
                "itens": pedido.itens.select_related("produto"),
            },
        )


class PendingOrdersView(LoginRequiredMixin, View):
    login_url = "login"

    def get(self, request):
        if not request.user.is_staff:
            messages.error(request, "Você não tem permissão para acessar pedidos pendentes.")
            return redirect("home")

        pedidos = (
            Pedido.objects.filter(status="PENDENTE")
            .order_by("-criacao")
            .prefetch_related("itens__produto")
        )

        return render(request, "pendings.html", {"pedidos": pedidos})


# ============================================================
# PERFIL / CADASTRO / LOGIN
# ============================================================

def _dados_do_perfil(post, *, usuario=None, exigir_contato=False):
    """Confere e formata o que o cliente digitou no cadastro ou no perfil do site.

    Devolve (dados, erros): dados já no formato certo ("(11) 98765-4321",
    "529.982.247-25", "01310-100", "SP") e a lista de TODOS os problemas de uma
    vez, para a pessoa corrigir tudo numa volta só. No cadastro (exigir_contato)
    celular, CPF e endereço são obrigatórios; no perfil, só conferidos se vierem.
    """
    from django.core.validators import validate_email
    from .validacoes import (cpf_valido, formatar_cep, formatar_documento, formatar_telefone,
                             somente_digitos, telefone_nacional, telefone_valido, uf_valida)

    def campo(nome):
        return str(post.get(nome, "") or "").strip()

    dados = {
        "nome": campo("nome"), "sobrenome": campo("sobrenome"),
        "username": campo("username"), "email": re.sub(r"\s+", "", campo("email")).lower(),
        "telefone": campo("telefone"), "cpf": campo("cpf"), "cep": campo("cep"),
        "endereco": campo("endereco"), "cidade": campo("cidade"), "estado": campo("estado").upper(),
    }
    erros = []
    faltando = [rotulo for chave, rotulo in (
        ("nome", "nome"), ("sobrenome", "sobrenome"), ("username", "usuário"), ("email", "e-mail"),
    ) + ((("telefone", "celular"), ("cpf", "CPF"), ("cep", "CEP"), ("endereco", "endereço"),
          ("cidade", "cidade"), ("estado", "estado")) if exigir_contato else ()) if not dados[chave]]
    if faltando:
        erros.append("Falta preencher: " + ", ".join(faltando) + ".")

    outros = User.objects.exclude(pk=usuario.pk) if usuario else User.objects.all()
    if dados["username"]:
        try:
            User.username_validator(dados["username"])
        except ValidationError:
            erros.append("Usuário: use só letras, números e . _ - @ + (sem espaço).")
        else:
            if outros.filter(username__iexact=dados["username"]).exists():
                erros.append("Este nome de usuário já está em uso: escolha outro.")
    if dados["email"]:
        try:
            validate_email(dados["email"])
        except ValidationError:
            erros.append("E-mail inválido: confira o endereço (ex.: nome@email.com).")
        else:
            if outros.filter(email__iexact=dados["email"]).exists():
                erros.append("Este e-mail já está cadastrado." if not usuario else "Este e-mail já é de outra conta.")
    if dados["telefone"]:
        if telefone_valido(dados["telefone"]):
            dados["telefone"] = formatar_telefone(telefone_nacional(dados["telefone"]))
        else:
            erros.append("Celular/WhatsApp: coloque o DDD e o número, ex.: (11) 98765-4321.")
    if dados["cpf"]:
        if cpf_valido(dados["cpf"]):
            dados["cpf"] = formatar_documento(dados["cpf"])
        else:
            erros.append("CPF inválido: confira os 11 números.")
    if dados["cep"]:
        if len(somente_digitos(dados["cep"])) == 8:
            dados["cep"] = formatar_cep(dados["cep"])
        else:
            erros.append("CEP: são 8 números, ex.: 01310-100.")
    if dados["estado"] and not uf_valida(dados["estado"]):
        erros.append("Estado: use a sigla com 2 letras, ex.: SP.")
    dados["endereco"] = dados["endereco"][:255]
    dados["cidade"] = dados["cidade"][:100]
    return dados, erros


class ProfileView(View):
    def _perfil(self, request):
        perfil, _created = PerfilUsuario.objects.get_or_create(
            usuario=request.user,
            defaults=_perfil_defaults(),
        )
        return perfil

    def _tela(self, request, perfil, dados=None, status=200):
        u = request.user
        atuais = {
            "nome": u.first_name, "sobrenome": u.last_name, "username": u.username, "email": u.email,
            "telefone": perfil.telefone, "cpf": perfil.cpf, "cep": perfil.cep,
            "endereco": perfil.endereco, "cidade": perfil.cidade, "estado": perfil.estado,
        }
        return render(request, "profile.html", {
            "perfil": perfil,
            "dados": dados if dados is not None else atuais,
            "tem_senha": u.has_usable_password(),
        }, status=status)

    def get(self, request):
        if not request.user.is_authenticated:
            return redirect("login")
        return self._tela(request, self._perfil(request))

    def post(self, request):
        if not request.user.is_authenticated:
            return redirect("login")

        perfil = self._perfil(request)
        if request.POST.get("acao") == "senha":
            return self._trocar_senha(request, perfil)

        dados, erros = _dados_do_perfil(request.POST, usuario=request.user)
        if erros:
            # nada se perde: a tela volta com o que a pessoa digitou e todos os avisos
            for erro in erros:
                messages.error(request, erro)
            return self._tela(request, perfil, dados=request.POST)

        request.user.first_name = dados["nome"]
        request.user.last_name = dados["sobrenome"]
        request.user.username = dados["username"]
        request.user.email = dados["email"]
        request.user.save()

        for chave in ("telefone", "cpf", "endereco", "cidade", "estado", "cep"):
            setattr(perfil, chave, dados[chave])
        perfil.save()

        messages.success(request, "Perfil atualizado com sucesso!")
        return redirect("profile")

    def _trocar_senha(self, request, perfil):
        from django.contrib.auth import update_session_auth_hash
        u = request.user
        atual = request.POST.get("senha_atual", "")
        nova = request.POST.get("senha_nova", "")
        confirmar = request.POST.get("senha_confirmar", "")
        erros = []
        if u.has_usable_password() and not u.check_password(atual.strip()):
            erros.append("Senha atual incorreta.")
        if not nova:
            erros.append("Digite a nova senha.")
        elif nova != confirmar:
            erros.append("A confirmação não é igual à nova senha.")
        else:
            try:
                validate_password(nova.strip(), u)
            except ValidationError as exc:
                erros.extend(exc.messages)
        if erros:
            for erro in erros:
                messages.error(request, erro)
            return self._tela(request, perfil)
        # o cadastro e a entrada tiram os espaços das pontas da senha: aqui também
        u.set_password(nova.strip())
        u.save()
        update_session_auth_hash(request, u)
        messages.success(request, "Senha alterada. Use a nova senha na próxima entrada.")
        return redirect("profile")


class RegisterView(View):
    def get(self, request):
        if request.user.is_authenticated:
            return redirect("profile")

        return render(request, "register.html")

    def post(self, request):
        if request.user.is_authenticated:
            return redirect("profile")

        password = request.POST.get("password", "").strip()
        password_confirm = request.POST.get("password_confirm", "").strip()
        ctx = {"dados": request.POST}

        dados, erros = _dados_do_perfil(request.POST, exigir_contato=True)
        if not password or not password_confirm:
            erros.append("Crie a senha e repita no campo de confirmação.")
        elif password != password_confirm:
            erros.append("As senhas não conferem: digite a mesma senha nos dois campos.")
        else:
            try:
                validate_password(password)
            except ValidationError as exc:
                erros.extend(exc.messages)
        if erros:
            # todos os problemas de uma vez, com o que a pessoa já digitou na tela
            for erro in erros:
                messages.error(request, erro)
            return render(request, "register.html", ctx)

        nome, sobrenome, username, email = dados["nome"], dados["sobrenome"], dados["username"], dados["email"]
        telefone, cpf, endereco = dados["telefone"], dados["cpf"], dados["endereco"]
        cidade, estado, cep = dados["cidade"], dados["estado"], dados["cep"]

        try:
            with transaction.atomic():
                usuario = User.objects.create_user(
                    username=username,
                    email=email,
                    password=password,
                    first_name=nome,
                    last_name=sobrenome,
                )

                PerfilUsuario.objects.create(
                    usuario=usuario,
                    telefone=telefone,
                    cpf=cpf,
                    endereco=endereco,
                    cidade=cidade,
                    estado=estado,
                    cep=cep,
                )

                login(request, usuario, backend="django.contrib.auth.backends.ModelBackend")

        except Exception:
            messages.error(request, "Não foi possível criar sua conta. Tente novamente.")
            return render(request, "register.html", ctx)

        messages.success(request, "Conta criada com sucesso. Seja bem-vindo!")
        return redirect("profile")


class LoginView(View):
    def get(self, request):
        if request.user.is_authenticated:
            return redirect("home")

        return render(request, "login.html")

    def post(self, request):
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "").strip()
        next_url = request.POST.get("next") or request.GET.get("next")

        ctx = {"usuario_digitado": username}   # errou a senha: o usuário continua no campo
        if not username or not password:
            messages.error(request, "Informe seu usuário (ou e-mail) e sua senha.")
            return render(request, "login.html", ctx)

        usuario = authenticate(request, username=username, password=password)
        if usuario is None:
            # entra também com o e-mail do cadastro (ou com o usuário em outra caixa de letra)
            achados = list(User.objects.filter(Q(email__iexact=username) | Q(username__iexact=username))[:2])
            if len(achados) == 1 and achados[0].username != username:
                usuario = authenticate(request, username=achados[0].username, password=password)

        if usuario is None:
            messages.error(request, "Usuário (ou e-mail) ou senha inválidos.")
            return render(request, "login.html", ctx)

        if not usuario.is_active:
            messages.error(request, "Este usuário está inativo.")
            return render(request, "login.html", ctx)

        login(request, usuario, backend="django.contrib.auth.backends.ModelBackend")
        if not url_has_allowed_host_and_scheme(next_url or "", {request.get_host()}, require_https=request.is_secure()):
            next_url = None
        return redirect(next_url or ("gestao_dashboard" if usuario.is_superuser else "home"))


class LogoutView(View):
    def get(self, request):
        logout(request)
        return redirect("home")


class PaymentView(View):
    def get(self, request):
        return render(request, "payment.html")


# ============================================================
# ÁREA INTERNA — DASHBOARD
# ============================================================

class GestaoDashboardView(SuperuserGestaoRequiredMixin, View):
    secao_gestao = "dashboard"
    """Painel: cartões do mês, gráficos (SVG) e a fila do que precisa de atenção."""

    def get(self, request):
        from .painel import dados_do_painel

        try:
            meses = int(request.GET.get("meses", 12))
        except (TypeError, ValueError):
            meses = 12
        meses = meses if meses in (6, 12, 24) else 12
        painel = dados_do_painel(meses)
        ctx = {
            "kpis": painel["kpis"],
            "graficos": painel["graficos"],
            "fila": painel["fila"],
            "meses": meses,
            "orcamentos_recentes": _orcamentos_usuario(request).order_by("-criacao")[:5],
            "pedidos_recentes": Pedido.objects.select_related("usuario").order_by("-criacao")[:5],
            "secao_ativa": "dashboard",
        }
        return render(request, "gestao/dashboard.html", ctx)


# ============================================================
# FOTOS ENVIADAS NA GESTÃO
# ============================================================

def _salvar_fotos(request, criar):
    """Guarda cada foto enviada sozinha: se uma falhar (banco fora do ar, foto
    corrompida), as outras e o resto do cadastro ficam salvos. Devolve
    [(nome do arquivo, motivo)] das que não entraram."""
    from .midia import ErroMidia

    falhas = []
    for imagem in request.FILES.getlist("imagens"):
        if not imagem:
            continue
        try:
            with transaction.atomic():
                criar(imagem)
        except ErroMidia as erro:
            falhas.append((imagem.name, str(erro)))
    return falhas


def _avisar_fotos(request, sucesso, falhas):
    if not falhas:
        messages.success(request, sucesso)
        return
    messages.warning(request, sucesso.rstrip("!") + ", mas " + (
        "1 foto não entrou." if len(falhas) == 1 else f"{len(falhas)} fotos não entraram."))
    for nome, motivo in falhas:
        messages.error(request, f"{nome}: {motivo}")


# ============================================================
# ÁREA INTERNA — PRODUTOS
# ============================================================

class GestaoProdutosView(SuperuserGestaoRequiredMixin, View):
    secao_gestao = "produtos"
    login_url = "login"
    template_name = "gestao/produtos.html"

    def get(self, request, pk=None):
        produto = None

        if pk:
            produto = get_object_or_404(
                Produto.objects.prefetch_related("imagens").select_related("categoria"),
                pk=pk,
                ativo=True,
            )

        qs_todos = Produto.objects.filter(ativo=True).select_related("categoria").prefetch_related("imagens")
        stats = _stats_produtos(qs_todos)

        produtos = qs_todos.order_by("nome_produto")

        busca = request.GET.get("q", "").strip()
        categoria_filtro = request.GET.get("categoria", "").strip()

        if busca:
            produtos = produtos.filter(
                Q(nome_produto__icontains=busca) |
                Q(descricao_produto__icontains=busca)
            )

        if categoria_filtro:
            produtos = produtos.filter(categoria_id=categoria_filtro)

        ctx = {
            "produto": produto,
            "produtos": produtos,
            "categorias": CategoriaProdutos.objects.filter(ativo=True).order_by("nome_categoria"),
            "busca": busca,
            "categoria_filtro": categoria_filtro,
            "secao_ativa": "produtos",
        }
        ctx.update(stats)

        return render(request, self.template_name, ctx)

    def post(self, request, pk=None):
        produto = None

        if pk:
            produto = get_object_or_404(Produto, pk=pk, ativo=True)

        categoria_id = request.POST.get("categoria", "").strip()
        nome_produto = request.POST.get("nome_produto", "").strip()

        if not categoria_id:
            messages.error(request, "Selecione uma categoria para o produto.")
            return redirect(request.path)

        if not nome_produto:
            messages.error(request, "Informe o nome do produto.")
            return redirect(request.path)

        categoria = get_object_or_404(CategoriaProdutos, pk=categoria_id, ativo=True)

        with transaction.atomic():
            if produto is None:
                produto = Produto()

            produto.categoria = categoria
            produto.nome_produto = nome_produto
            produto.descricao_produto = request.POST.get("descricao_produto", "").strip()
            produto.preco = _to_decimal(request.POST.get("preco", "0"))
            produto.custo = _to_decimal(request.POST.get("custo", "0"))

            try:
                produto.estoque = max(0, int(request.POST.get("estoque", 0)))
            except (TypeError, ValueError):
                produto.estoque = 0

            produto.avaliacao = _to_decimal(request.POST.get("avaliacao", "0"))
            produto.ativo = True
            produto.save()

            imagens_apagar = request.POST.getlist("apagar_imagens[]")
            if imagens_apagar:
                ImagemProduto.objects.filter(
                    pk__in=imagens_apagar,
                    produto=produto,
                ).delete()

            falhas = _salvar_fotos(request, lambda imagem: ImagemProduto.objects.create(produto=produto, imagem=imagem))

        _avisar_fotos(request, "Produto salvo com sucesso!", falhas)
        return redirect("gestao_produto_detalhe", pk=produto.pk)

    def delete(self, request, pk):
        produto = get_object_or_404(Produto, pk=pk, ativo=True)
        produto.ativo = False
        produto.save(update_fields=["ativo", "modificado"])

        return JsonResponse(
            {
                "success": True,
                "redirect": reverse("gestao_produtos"),
            }
        )


# ============================================================
# ÁREA INTERNA — PROJETOS
# ============================================================

class GestaoProjetosView(SuperuserGestaoRequiredMixin, View):
    secao_gestao = "projetos"
    login_url = "login"
    template_name = "gestao/projetos.html"

    def get(self, request, pk=None):
        projeto = None

        if pk:
            projeto = get_object_or_404(
                Projeto.objects.prefetch_related("imagens"),
                pk=pk,
                ativo=True,
            )

        qs_todos = Projeto.objects.filter(ativo=True).prefetch_related("imagens")
        stats = _stats_projetos(qs_todos)

        projetos = qs_todos.order_by("-criacao")

        busca = request.GET.get("q", "").strip()

        if busca:
            projetos = projetos.filter(
                Q(titulo__icontains=busca) |
                Q(cliente__icontains=busca) |
                Q(descricao__icontains=busca)
            )

        ctx = {
            "projeto": projeto,
            "projetos": projetos,
            "busca": busca,
            "secao_ativa": "projetos",
        }
        ctx.update(stats)

        return render(request, self.template_name, ctx)

    def post(self, request, pk=None):
        projeto = None

        if pk:
            projeto = get_object_or_404(Projeto, pk=pk, ativo=True)

        titulo = request.POST.get("titulo", "").strip()

        if not titulo:
            messages.error(request, "Informe o título do projeto.")
            return redirect(request.path)

        with transaction.atomic():
            if projeto is None:
                projeto = Projeto()

            projeto.titulo = titulo
            projeto.descricao = request.POST.get("descricao", "").strip()
            projeto.cliente = request.POST.get("cliente", "").strip()
            projeto.data_execucao = _to_date(request.POST.get("data_execucao"))
            projeto.valor_estimado = _to_decimal(request.POST.get("valor_estimado", "0"))
            projeto.custo_estimado = _to_decimal(request.POST.get("custo_estimado", "0"))
            projeto.ativo = True
            projeto.save()

            imagens_apagar = request.POST.getlist("apagar_imagens[]")
            if imagens_apagar:
                ImagemProjeto.objects.filter(
                    pk__in=imagens_apagar,
                    projeto=projeto,
                ).delete()

            falhas = _salvar_fotos(request, lambda imagem: ImagemProjeto.objects.create(projeto=projeto, imagem=imagem))

        _avisar_fotos(request, "Projeto salvo com sucesso!", falhas)
        return redirect("gestao_projeto_detalhe", pk=projeto.pk)

    def delete(self, request, pk):
        projeto = get_object_or_404(Projeto, pk=pk, ativo=True)
        projeto.ativo = False
        projeto.save(update_fields=["ativo", "modificado"])

        return JsonResponse(
            {
                "success": True,
                "redirect": reverse("gestao_projetos"),
            }
        )


def _stats_produtos(qs_todos):
    """Calcula os cartões de estatística da tela de produtos a partir do queryset completo (sem filtros de busca)."""
    total_produtos = qs_todos.count()
    valor_estoque_total = Decimal("0.00")
    custo_estoque_total = Decimal("0.00")
    produtos_sem_estoque = 0

    for produto in qs_todos:
        valor_estoque_total += produto.preco * produto.estoque
        custo_estoque_total += produto.custo * produto.estoque
        if produto.estoque <= 0:
            produtos_sem_estoque += 1

    lucro_estoque_total = valor_estoque_total - custo_estoque_total

    return {
        "total_produtos": total_produtos,
        "valor_estoque_total": valor_estoque_total,
        "custo_estoque_total": custo_estoque_total,
        "lucro_estoque_total": lucro_estoque_total,
        "produtos_sem_estoque": produtos_sem_estoque,
    }


def _stats_projetos(qs_todos):
    """Calcula os cartões de estatística da tela de projetos a partir do queryset completo (sem filtros de busca)."""
    total_projetos = qs_todos.count()
    valor_total_estimado = Decimal("0.00")
    custo_total_estimado = Decimal("0.00")
    projetos_futuros = 0
    hoje = timezone.now().date()

    for projeto in qs_todos:
        valor_total_estimado += projeto.valor_estimado
        custo_total_estimado += projeto.custo_estimado
        if projeto.data_execucao and projeto.data_execucao >= hoje:
            projetos_futuros += 1

    lucro_total_estimado = valor_total_estimado - custo_total_estimado

    return {
        "total_projetos": total_projetos,
        "valor_total_estimado": valor_total_estimado,
        "custo_total_estimado": custo_total_estimado,
        "lucro_total_estimado": lucro_total_estimado,
        "projetos_futuros": projetos_futuros,
    }


# ============================================================
# ÁREA INTERNA — ORÇAMENTOS
# ============================================================

def trava_do_orcamento(orcamento):
    """Por que o orçamento NÃO muda mais (ou ""): contrato assinado é o que vale.

    A regra da Lazer & Sport: muda no lugar até a assinatura (o contrato que
    espera assinatura é refeito sozinho); assinado, não muda mais."""
    if orcamento is None or not orcamento.pk:
        return ""
    from .models import DocumentoAssinatura
    if DocumentoAssinatura.objects.filter(orcamento=orcamento, situacao="assinado").exists():
        return ("Contrato assinado: este orçamento não muda mais. Para corrigir um erro, a Gestão pode "
                "reabrir (o cliente assina o contrato novo); para outro serviço, crie um orçamento novo.")
    return ""


def _itens_do_editor(orcamento):
    from .documento_assinatura import foto_do_item
    return [{
        "origem": "PRODUTO" if i.produto_id else ("PROJETO" if i.projeto_id else "AVULSO"),
        "produto_id": i.produto_id or "", "projeto_id": i.projeto_id or "",
        "descricao": i.descricao, "data_referencia": i.data_referencia.isoformat() if i.data_referencia else "",
        "quantidade": i.quantidade, "valor_unitario": str(i.valor_unitario), "custo_unitario": str(i.custo_unitario),
        # a foto enviada no item volta ao salvar de novo; a do cadastro é copiada outra vez
        "foto_atual": i.foto.name if i.foto_propria and i.foto else "",
        "foto_url": foto_do_item(i, "120x120"),
    } for i in orcamento.itens.all()] if orcamento else []


def _foto_enviada(arquivo, numero):
    """Confere a foto escolhida para o item: tem de ser imagem e de até 20 MB."""
    if arquivo.size > 20 * 1024 * 1024:
        raise ValidationError([f"Item {numero}: a foto passa de 20 MB."])
    try:
        from PIL import Image
        with Image.open(arquivo) as imagem:
            imagem.verify()
    except Exception:
        raise ValidationError([f"Item {numero}: o arquivo escolhido não é uma foto (use JPG, PNG ou WebP)."])
    finally:
        arquivo.seek(0)
    return arquivo


class OrcamentoView(SuperuserGestaoRequiredMixin, View):
    secao_gestao = "orcamentos"
    login_url = "login"
    template_name = "gestao/orcamentos.html"

    def get(self, request, pk=None):
        if pk:
            orcamento = get_object_or_404(
                Orcamento.objects.prefetch_related("itens__produto", "itens__projeto", "pagamentos"),
                pk=pk,
                ativo=True,
            )
        else:
            orcamento = None

        orcamentos = _orcamentos_usuario(request).order_by("-criacao")

        status_filtro = request.GET.get("status", "")
        tipo_filtro = request.GET.get("tipo", "")
        busca = request.GET.get("q", "").strip()

        if status_filtro:
            orcamentos = orcamentos.filter(status=status_filtro)

        if tipo_filtro:
            orcamentos = orcamentos.filter(tipo=tipo_filtro)

        if busca:
            orcamentos = orcamentos.filter(
                Q(titulo__icontains=busca) |
                Q(cliente_nome__icontains=busca) |
                Q(cliente_email__icontains=busca) |
                Q(cliente_telefone__icontains=busca) |
                Q(cliente_documento__icontains=busca) |
                Q(cliente__nome__icontains=busca)
            )

        resumo = _orcamentos_usuario(request).values("status").annotate(total=Count("id"))
        contagens = {item["status"]: item["total"] for item in resumo}
        page_obj = Paginator(orcamentos, 20).get_page(request.GET.get("page"))
        orcamentos = page_obj.object_list
        linhas_orcamentos = [_montar_linha_orcamento(item) for item in orcamentos]
        itens_json = _itens_do_editor(orcamento)

        from .clientes import dados_para_orcamento
        cliente_inicial = None
        if orcamento and orcamento.cliente_id and orcamento.cliente.ativo:
            cliente_inicial = dados_para_orcamento(orcamento.cliente)
        elif not orcamento and request.GET.get("cliente", "").isdigit():
            from .models import Cliente
            escolhido = Cliente.objects.filter(pk=int(request.GET["cliente"]), ativo=True).first()
            cliente_inicial = dados_para_orcamento(escolhido) if escolhido else None

        envio = cartao = fases = pagamento = acomp = None
        if orcamento:
            from .equipe import pode
            if orcamento.token_publico and orcamento.status != "RASCUNHO":
                from .ao_vivo import acompanhamento
                acomp = acompanhamento(orcamento)       # o cliente abriu? está lendo agora?
            if pode(request.user, "propostas"):
                from .proposta import links_de_envio
                envio = links_de_envio(request, orcamento)
            if pode(request.user, "assinaturas"):
                from .views_contrato import cartao_do_contrato
                cartao = cartao_do_contrato(request, orcamento)
            from .fases import fases_do_orcamento
            fases = fases_do_orcamento(orcamento)
            lancamentos = list(orcamento.pagamentos.all())
            if orcamento.status == "APROVADO" or lancamentos:
                pagamento = {"pago": orcamento.valor_pago(), "saldo": orcamento.saldo(),
                             "pct": orcamento.percentual_pago(), "lancamentos": lancamentos}

        ctx = {
            "orcamento": orcamento,
            "envio": envio,
            "cartao": cartao,
            "fases": fases,
            "pagamento": pagamento,
            "acomp": acomp,
            # o item tem de ser o objeto: avisa quando a proposta só tem "mão de obra"
            "so_mao_de_obra": bool(orcamento and itens_json and all(i.eh_mao_de_obra() for i in orcamento.itens.all())),
            "travado": trava_do_orcamento(orcamento),
            "cliente_inicial": cliente_inicial,
            "orcamentos": orcamentos,
            "linhas_orcamentos": linhas_orcamentos,
            "page_obj": page_obj,
            "itens_json": itens_json,
            "funil": [{"chave": chave, "nome": nome, "total": contagens.get(chave, 0)} for chave, nome in Orcamento.STATUS],

            "status_choices": Orcamento.STATUS,
            "tipo_choices": Orcamento.TIPO,
            "formas_pagamento": Orcamento.FORMAS_PAGAMENTO,

            "status_filtro": status_filtro,
            "tipo_filtro": tipo_filtro,
            "busca": busca,

            "produtos": Produto.objects.filter(ativo=True).prefetch_related("imagens").order_by("nome_produto"),
            "projetos": Projeto.objects.filter(ativo=True).prefetch_related("imagens").order_by("titulo"),
            "formas_pagamento": Orcamento.FORMAS_PAGAMENTO,
            "origem": {"endereco": settings.ENDERECO_LOJA, "lat": settings.ORIGEM_LAT, "lng": settings.ORIGEM_LNG},

            "secao_ativa": "orcamentos",
        }

        return render(request, self.template_name, ctx)

    def post(self, request, pk=None):
        from .orcamentos import OrcamentoForm, validar_itens
        try:
            with transaction.atomic():
                orcamento = get_object_or_404(
                    Orcamento.objects.select_for_update(), pk=pk,
                    ativo=True
                ) if pk else Orcamento(usuario=request.user)
                travado = trava_do_orcamento(orcamento)
                if travado:
                    raise ValidationError([travado])
                from .clientes import dados_do_cliente_no_orcamento
                antes_cliente = dados_do_cliente_no_orcamento(orcamento) if orcamento.pk else None
                # Não silencie erros nem apague itens antes de validar a proposta.
                dados = request.POST.copy()
                for field in ("mao_de_obra", "frete", "custo_extra", "forma_pagamento", "prazo_execucao",
                              "data_prevista_entrega",
                              "cliente_documento", "cep", "endereco", "numero", "complemento", "bairro",
                              "cidade", "uf", "latitude", "longitude", "distancia_km", "tempo_deslocamento_min"):
                    if field not in dados:
                        value = getattr(orcamento, field)
                        dados[field] = "" if value is None else str(value)
                form = OrcamentoForm(dados, instance=orcamento)
                if not form.is_valid():
                    raise ValidationError([f"{field}: {error}" for field, errors in form.errors.items() for error in errors])
                itens = validar_itens(dados)
                # a foto de cada item: a enviada agora (item_foto_<chave>) ou a que ele já tinha
                chaves = dados.getlist("item_chave[]")
                atuais = dados.getlist("item_foto_atual[]")
                if len(chaves) != len(itens):
                    chaves = [""] * len(itens)
                if len(atuais) != len(itens):
                    atuais = [""] * len(itens)
                fotos_antes = set(orcamento.itens.filter(foto_propria=True).exclude(foto="")
                                  .values_list("foto", flat=True)) if orcamento.pk else set()
                cliente_escolhido = None
                if dados.get("cliente", "").strip():
                    from .models import Cliente
                    cliente_escolhido = Cliente.objects.filter(pk=dados["cliente"].strip(), ativo=True).first() \
                        if dados["cliente"].strip().isdigit() else None
                    if cliente_escolhido is None:
                        raise ValidationError(["cliente: o cliente escolhido não existe mais. Escolha de novo."])
                orcamento = form.save()
                orcamento.itens.all().delete()
                from .midia import ErroMidia
                for numero, (item, chave, atual) in enumerate(zip(itens, chaves, atuais), 1):
                    item.orcamento = orcamento
                    chave = chave if re.fullmatch(r"[\w-]{1,24}", chave or "") else ""
                    arquivo = request.FILES.get(f"item_foto_{chave}") if chave else None
                    if arquivo:
                        try:
                            item.foto.save(arquivo.name, _foto_enviada(arquivo, numero), save=False)
                        except ErroMidia as erro:
                            raise ValidationError([f"Item {numero}: a foto não entrou ({erro})."])
                        item.foto_propria = True
                    elif atual and atual in fotos_antes:      # só uma foto que já era deste orçamento
                        item.foto.name = atual
                        item.foto_propria = True
                    item.save()
                from .clientes import ligar_orcamento
                _cliente, situacao_cliente = ligar_orcamento(orcamento, request.user, cliente_escolhido,
                                                             antes=antes_cliente)
            # Aprovado e ainda não assinado: o contrato anda junto com o orçamento
            # (refeito com os dados novos; os links velhos param de valer).
            from . import documento_assinatura as contratos
            _doc, contrato_mudou = contratos.preparar(orcamento, request.user)
            if not pk:
                from .diario import avisar
                from .dinheiro import formatar_brl
                avisar("orcamento_novo", f"Orçamento novo · {orcamento.referencia}",
                       texto=f"{orcamento.titulo} · {orcamento.cliente_nome or 'sem cliente'} · "
                             f"{formatar_brl(orcamento.valor_total())}", orcamento=orcamento)
        except ValidationError as exc:
            if request.headers.get("X-Janela") == "1":
                return JsonResponse({"ok": False, "erro": "Não foi salvo: " + "; ".join(exc.messages)}, status=400)
            messages.error(request, "Não foi salvo: " + "; ".join(exc.messages))
            return redirect(request.path + ("?novo=1" if not pk else ""))
        texto = "Orçamento salvo com sucesso!" + {
            "criado": f" Cliente novo salvo em Clientes: {_cliente.nome}." if _cliente else "",
            "atualizado": " Cadastro do cliente atualizado.",
        }.get(situacao_cliente, "")
        if contrato_mudou == "refeito":
            texto += " Contrato refeito com os dados novos: os links anteriores deixaram de valer — mande o link de novo."
        elif contrato_mudou == "gerado":
            texto += " Contrato pronto: gere o link de assinatura (24 h)."
        if request.headers.get("X-Janela") == "1":
            aviso_extra = (" Este telefone/e-mail é de mais de um cliente: escolha o cliente certo no orçamento."
                           if situacao_cliente == "ambiguo" else "")
            if not pk:
                # orçamento novo: abre a tela dele (enviar a proposta é o próximo passo)
                messages.success(request, texto + aviso_extra)
                return JsonResponse({"ok": True, "redirect": reverse("orcamento_detalhe", args=[orcamento.pk])})
            return JsonResponse({"ok": True, "msg": texto + aviso_extra,
                                 "atualizar": "#lista-orcamentos, #filtros-orcamentos, .ak-pipeline",
                                 "ir": reverse("orcamento_detalhe", args=[orcamento.pk])})
        messages.success(request, texto)
        if situacao_cliente == "ambiguo":
            messages.info(request, "Este telefone/e-mail é de mais de um cliente: escolha o cliente certo no campo do cliente e salve de novo.")
        return redirect("orcamento_detalhe", pk=orcamento.pk)

    def put(self, request, pk):
        orcamento = get_object_or_404(
            Orcamento,
            pk=pk,
            ativo=True,
        )

        try:
            dados = json.loads(request.body or "{}")
        except json.JSONDecodeError:
            return JsonResponse(
                {
                    "success": False,
                    "erro": "JSON inválido.",
                },
                status=400,
            )

        novo_status = dados.get("status")

        if novo_status not in dict(Orcamento.STATUS):
            return JsonResponse(
                {
                    "success": False,
                    "erro": "Status inválido.",
                },
                status=400,
            )

        if novo_status != orcamento.status and novo_status != "APROVADO" and trava_do_orcamento(orcamento):
            return JsonResponse({"success": False, "erro": "Contrato assinado: o orçamento fica Aprovado."}, status=409)
        if (novo_status != orcamento.status and orcamento.status == "APROVADO"
                and orcamento.pagamentos.exists()):
            return JsonResponse({"success": False, "erro": "Tem pagamento registrado: estorne os recebimentos antes "
                                                          "de tirar de Aprovado."}, status=409)
        if novo_status == "APROVADO" and not orcamento.itens.exists():
            return JsonResponse({"success": False, "erro": "Sem itens não dá para aprovar: monte a proposta antes."},
                                status=409)

        anterior = orcamento.get_status_display()
        mudou_status = novo_status != orcamento.status
        orcamento.status = novo_status
        orcamento.save(update_fields=["status", "modificado"])
        if mudou_status:
            from .diario import avisar
            avisar("situacao", f"{orcamento.referencia}: {anterior} → {orcamento.get_status_display()}",
                   texto=f"{orcamento.titulo} · {orcamento.cliente_nome or 'sem cliente'}", orcamento=orcamento,
                   nivel="sucesso" if novo_status == "APROVADO" else "info")

        # APROVADO PELA EQUIPE (o cliente aprovou por telefone ou WhatsApp): o
        # contrato sai na hora, pronto para o link de 24 h -- o mesmo esquema
        # da aprovação pelo link da proposta.
        mensagem = ""
        if novo_status == "APROVADO":
            from . import documento_assinatura as contratos
            documento, mudou = contratos.preparar(orcamento, request.user)
            if documento is not None and not documento.assinado:
                mensagem = "Aprovado. Contrato pronto: gere o link de assinatura (24 h)." if mudou or documento.links_gerados == 0 \
                    else "Aprovado. O contrato continua valendo: mande o link de 24 h."

        return JsonResponse(
            {
                "success": True,
                "status": orcamento.status,
                "status_display": orcamento.get_status_display(),
                "mensagem": mensagem,
            }
        )

    def delete(self, request, pk):
        from .equipe import pode
        if not pode(request.user, "excluir"):        # excluir é só da função Gestão
            return JsonResponse({"success": False, "erro": "Só a Gestão exclui orçamentos."}, status=403)
        orcamento = get_object_or_404(
            Orcamento,
            pk=pk,
            ativo=True,
        )
        if orcamento.pagamentos.exists():                # dinheiro recebido não some dos relatórios
            return JsonResponse({"success": False, "erro": "Tem pagamento registrado: estorne os recebimentos antes de excluir."},
                                status=409)

        orcamento.ativo = False
        orcamento.save(update_fields=["ativo", "modificado"])
        from .diario import avisar
        avisar("excluido", f"Orçamento excluído · {orcamento.referencia}",
               texto=f"{orcamento.titulo} · {orcamento.cliente_nome or 'sem cliente'}", orcamento=orcamento,
               url=reverse("orcamentos"), nivel="alerta")

        return JsonResponse(
            {
                "success": True,
                "redirect": reverse("orcamentos"),
            }
        )





# ============================================================
# ÁREA INTERNA — PEDIDOS
# ============================================================

# GestaoPedidosView e GestaoPedidoDetalheView ficam em core/views_gestao.py


# ============================================================
# ÁREA INTERNA — RELATÓRIOS
# ============================================================

class OrcamentoEditorView(SuperuserGestaoRequiredMixin, View):
    """O editor do orçamento na janela grande (o mesmo pedaço da tela inteira).
    Sem a janela (sem JavaScript), leva à tela inteira de sempre."""
    secao_gestao = "orcamentos"

    def get(self, request, pk=None):
        orcamento = get_object_or_404(
            Orcamento.objects.prefetch_related("itens__produto", "itens__projeto"), pk=pk, ativo=True) if pk else None
        if request.headers.get("X-Janela") != "1":
            return redirect("orcamento_detalhe", pk=pk) if pk else redirect(reverse("orcamentos") + "?novo=1")
        from .clientes import dados_para_orcamento
        cliente_inicial = None
        if orcamento and orcamento.cliente_id and orcamento.cliente.ativo:
            cliente_inicial = dados_para_orcamento(orcamento.cliente)
        elif not orcamento and request.GET.get("cliente", "").isdigit():
            from .models import Cliente
            escolhido = Cliente.objects.filter(pk=int(request.GET["cliente"]), ativo=True).first()
            cliente_inicial = dados_para_orcamento(escolhido) if escolhido else None
        itens_json = _itens_do_editor(orcamento)
        return render(request, "gestao/partes/orcamento_editor.html", {
            "orcamento": orcamento, "cliente_inicial": cliente_inicial, "itens_json": itens_json, "na_janela": True,
            "travado": trava_do_orcamento(orcamento),
            "tipo_choices": Orcamento.TIPO, "formas_pagamento": Orcamento.FORMAS_PAGAMENTO,
            "produtos": Produto.objects.filter(ativo=True).prefetch_related("imagens").order_by("nome_produto"),
            "projetos": Projeto.objects.filter(ativo=True).prefetch_related("imagens").order_by("titulo"),
            "origem": {"endereco": settings.ENDERECO_LOJA, "lat": settings.ORIGEM_LAT, "lng": settings.ORIGEM_LNG},
        })


class RelatorioOrcamentosView(SuperuserGestaoRequiredMixin, View):
    secao_gestao = "relatorio"
    login_url = "login"

    def get(self, request):
        orcamentos = _orcamentos_usuario(request)

        # data inválida no endereço (?inicio=abc) não derruba a tela: é ignorada
        inicio = _to_date(request.GET.get("inicio", "")) or ""
        fim = _to_date(request.GET.get("fim", "")) or ""
        status_filtro = request.GET.get("status", "")

        if inicio:
            orcamentos = orcamentos.filter(criacao__date__gte=inicio)

        if fim:
            orcamentos = orcamentos.filter(criacao__date__lte=fim)

        if status_filtro:
            orcamentos = orcamentos.filter(status=status_filtro)

        orcamentos = orcamentos.order_by("-criacao")

        linhas = []

        soma_bruto = Decimal("0.00")
        soma_desconto = Decimal("0.00")
        soma_total = Decimal("0.00")
        soma_custo = Decimal("0.00")
        soma_lucro = Decimal("0.00")

        for orcamento in orcamentos:
            linha = _montar_linha_orcamento(orcamento)
            linhas.append(linha)

            soma_bruto += linha["bruto"]
            soma_desconto += linha["desconto"]
            soma_total += linha["total"]
            soma_custo += linha["custo"]
            soma_lucro += linha["lucro"]

        ticket_medio = Decimal("0.00")
        if linhas:
            ticket_medio = soma_total / Decimal(len(linhas))

        margem_media = Decimal("0.00")
        if soma_total > 0:
            margem_media = (soma_lucro / soma_total) * Decimal("100")

        por_status = orcamentos.values("status").annotate(total=Count("id")).order_by("status")

        por_mes = (
            orcamentos.annotate(mes=TruncMonth("criacao"))
            .values("mes")
            .annotate(total=Count("id"))
            .order_by("mes")
        )

        grafico = _dados_grafico_mensal_orcamentos(orcamentos.order_by("criacao"))

        ctx = {
            "linhas": linhas,

            "por_mes": por_mes,
            "por_status": por_status,

            "soma_bruto": soma_bruto,
            "soma_desconto": soma_desconto,
            "soma_total": soma_total,
            "soma_custo": soma_custo,
            "soma_lucro": soma_lucro,
            "ticket_medio": ticket_medio,
            "margem_media": margem_media,

            "inicio": inicio.isoformat() if inicio else "",
            "fim": fim.isoformat() if fim else "",
            "status_filtro": status_filtro,
            "status_choices": Orcamento.STATUS,

            "grafico_labels": json.dumps(grafico["labels"]),
            "grafico_receita": json.dumps(grafico["receita"]),
            "grafico_custo": json.dumps(grafico["custo"]),
            "grafico_lucro": json.dumps(grafico["lucro"]),
            "grafico_quantidade": json.dumps(grafico["quantidade"]),

            "secao_ativa": "relatorio",
        }

        return render(request, "gestao/relatorio.html", ctx)


class GestaoPerfilView(SuperuserGestaoRequiredMixin, View):
    secao_gestao = "perfil"
    template_name = "gestao/perfil.html"

    def get(self, request):
        return render(
            request,
            self.template_name,
            {
                "secao_ativa": "gestao_perfil",
            }
        )

    def post(self, request):
        usuario = request.user

        first_name = request.POST.get("first_name", "").strip()
        last_name = request.POST.get("last_name", "").strip()
        username = request.POST.get("username", "").strip()
        email = request.POST.get("email", "").strip().lower()

        if not username:
            messages.error(request, "Informe o nome de usuário.")
            return redirect("gestao_perfil")

        if not email:
            messages.error(request, "Informe o e-mail.")
            return redirect("gestao_perfil")

        if User.objects.filter(username=username).exclude(pk=usuario.pk).exists():
            messages.error(request, "Este nome de usuário já está em uso.")
            return redirect("gestao_perfil")

        if User.objects.filter(email=email).exclude(pk=usuario.pk).exists():
            messages.error(request, "Este e-mail já está cadastrado.")
            return redirect("gestao_perfil")

        usuario.first_name = first_name
        usuario.last_name = last_name
        usuario.username = username
        usuario.email = email
        usuario.save(update_fields=[
            "first_name",
            "last_name",
            "username",
            "email",
        ])

        messages.success(request, "Perfil da gestão atualizado com sucesso!")
        return redirect("gestao_perfil")

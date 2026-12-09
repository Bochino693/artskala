from django.contrib import admin
from django.utils.html import format_html

from .models import (
    CategoriaProdutos,
    Produto,
    ImagemProduto,
    Projeto,
    ImagemProjeto,
    Carrinho,
    ItemCarrinho,
    Pedido,
    ItemPedido,
    PerfilUsuario,
    PostInstagram,
    ConfigInstagram,
)


# ============================================================
# CONFIGURAÇÃO GERAL DO PAINEL
# ============================================================

admin.site.site_header = "ArtSkala — Sistema"
admin.site.site_title = "ArtSkala — Sistema"
admin.site.index_title = "Cadastros completos"


# ============================================================
# CATEGORIAS
# ============================================================

@admin.register(CategoriaProdutos)
class CategoriaProdutosAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "nome_categoria",
        "ativo",
        "criacao",
        "modificado",
    )

    list_filter = (
        "ativo",
        "criacao",
    )

    search_fields = (
        "nome_categoria",
    )

    list_editable = (
        "ativo",
    )

    ordering = (
        "nome_categoria",
    )


# ============================================================
# PRODUTOS
# ============================================================

class ImagemProdutoInline(admin.TabularInline):
    model = ImagemProduto
    extra = 1
    fields = (
        "imagem",
        "preview_imagem",
        "ativo",
    )
    readonly_fields = (
        "preview_imagem",
    )

    def preview_imagem(self, obj):
        if obj and obj.imagem:
            return format_html(
                '<img src="{}" style="width: 90px; height: 70px; object-fit: cover; border-radius: 10px;" />',
                obj.imagem.url
            )

        return "Sem imagem"

    preview_imagem.short_description = "Prévia"


@admin.register(Produto)
class ProdutoAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "preview_imagem",
        "nome_produto",
        "categoria",
        "preco",
        "estoque",
        "avaliacao",
        "ativo",
        "criacao",
    )

    list_filter = (
        "ativo",
        "categoria",
        "criacao",
    )

    search_fields = (
        "nome_produto",
        "descricao_produto",
        "categoria__nome_categoria",
    )

    list_editable = (
        "preco",
        "estoque",
        "ativo",
    )

    ordering = (
        "-criacao",
    )

    inlines = [
        ImagemProdutoInline,
    ]

    fieldsets = (
        (
            "Informações do Produto",
            {
                "fields": (
                    "categoria",
                    "nome_produto",
                    "descricao_produto",
                )
            },
        ),
        (
            "Comercial",
            {
                "fields": (
                    "preco",
                    "estoque",
                    "avaliacao",
                    "ativo",
                )
            },
        ),
    )

    def preview_imagem(self, obj):
        imagem = obj.imagens.first()

        if imagem and imagem.imagem:
            return format_html(
                '<img src="{}" style="width: 80px; height: 60px; object-fit: cover; border-radius: 10px;" />',
                imagem.imagem.url
            )

        return "Sem imagem"

    preview_imagem.short_description = "Imagem"


@admin.register(ImagemProduto)
class ImagemProdutoAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "produto",
        "preview_imagem",
        "ativo",
        "criacao",
    )

    list_filter = (
        "ativo",
        "criacao",
    )

    search_fields = (
        "produto__nome_produto",
    )

    readonly_fields = (
        "preview_imagem",
    )

    def preview_imagem(self, obj):
        if obj and obj.imagem:
            return format_html(
                '<img src="{}" style="width: 120px; height: 90px; object-fit: cover; border-radius: 12px;" />',
                obj.imagem.url
            )

        return "Sem imagem"

    preview_imagem.short_description = "Prévia"


# ============================================================
# PROJETOS / PORTFÓLIO
# ============================================================

class ImagemProjetoInline(admin.TabularInline):
    model = ImagemProjeto
    extra = 1
    fields = (
        "imagem",
        "preview_imagem",
        "ativo",
    )
    readonly_fields = (
        "preview_imagem",
    )

    def preview_imagem(self, obj):
        if obj and obj.imagem:
            return format_html(
                '<img src="{}" style="width: 90px; height: 70px; object-fit: cover; border-radius: 10px;" />',
                obj.imagem.url
            )

        return "Sem imagem"

    preview_imagem.short_description = "Prévia"


@admin.register(Projeto)
class ProjetoAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "preview_imagem",
        "titulo",
        "cliente",
        "data_execucao",
        "ativo",
        "criacao",
    )

    list_filter = (
        "ativo",
        "data_execucao",
        "criacao",
    )

    search_fields = (
        "titulo",
        "descricao",
        "cliente",
    )

    list_editable = (
        "ativo",
    )

    ordering = (
        "-criacao",
    )

    inlines = [
        ImagemProjetoInline,
    ]

    fieldsets = (
        (
            "Informações do Projeto",
            {
                "fields": (
                    "titulo",
                    "descricao",
                    "cliente",
                    "data_execucao",
                    "ativo",
                )
            },
        ),
    )

    def preview_imagem(self, obj):
        imagem = obj.imagens.first()

        if imagem and imagem.imagem:
            return format_html(
                '<img src="{}" style="width: 80px; height: 60px; object-fit: cover; border-radius: 10px;" />',
                imagem.imagem.url
            )

        return "Sem imagem"

    preview_imagem.short_description = "Imagem"


@admin.register(ImagemProjeto)
class ImagemProjetoAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "projeto",
        "preview_imagem",
        "ativo",
        "criacao",
    )

    list_filter = (
        "ativo",
        "criacao",
    )

    search_fields = (
        "projeto__titulo",
        "projeto__cliente",
    )

    readonly_fields = (
        "preview_imagem",
    )

    def preview_imagem(self, obj):
        if obj and obj.imagem:
            return format_html(
                '<img src="{}" style="width: 120px; height: 90px; object-fit: cover; border-radius: 12px;" />',
                obj.imagem.url
            )

        return "Sem imagem"

    preview_imagem.short_description = "Prévia"


# ============================================================
# CARRINHO
# ============================================================

class ItemCarrinhoInline(admin.TabularInline):
    model = ItemCarrinho
    extra = 0
    fields = (
        "produto",
        "quantidade",
        "subtotal_item",
        "ativo",
    )
    readonly_fields = (
        "subtotal_item",
    )

    def subtotal_item(self, obj):
        if obj and obj.produto:
            return f"R$ {obj.subtotal():.2f}"

        return "R$ 0,00"

    subtotal_item.short_description = "Subtotal"


@admin.register(Carrinho)
class CarrinhoAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "usuario",
        "total_itens",
        "valor_total",
        "ativo",
        "criacao",
    )

    list_filter = (
        "ativo",
        "criacao",
    )

    search_fields = (
        "usuario__username",
        "usuario__first_name",
        "usuario__last_name",
        "usuario__email",
    )

    inlines = [
        ItemCarrinhoInline,
    ]

    def total_itens(self, obj):
        return obj.itens.count()

    total_itens.short_description = "Itens"

    def valor_total(self, obj):
        total = sum(
            item.subtotal()
            for item in obj.itens.all()
        )

        return f"R$ {total:.2f}"

    valor_total.short_description = "Total"


@admin.register(ItemCarrinho)
class ItemCarrinhoAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "carrinho",
        "produto",
        "quantidade",
        "subtotal_item",
        "ativo",
        "criacao",
    )

    list_filter = (
        "ativo",
        "criacao",
    )

    search_fields = (
        "carrinho__usuario__username",
        "produto__nome_produto",
    )

    list_editable = (
        "quantidade",
        "ativo",
    )

    def subtotal_item(self, obj):
        return f"R$ {obj.subtotal():.2f}"

    subtotal_item.short_description = "Subtotal"


# ============================================================
# PEDIDOS
# ============================================================

class ItemPedidoInline(admin.TabularInline):
    model = ItemPedido
    extra = 0
    fields = (
        "produto",
        "quantidade",
        "preco_unitario",
        "subtotal_item",
        "ativo",
    )
    readonly_fields = (
        "subtotal_item",
    )

    def subtotal_item(self, obj):
        if obj and obj.produto:
            return f"R$ {obj.subtotal():.2f}"

        return "R$ 0,00"

    subtotal_item.short_description = "Subtotal"


@admin.register(Pedido)
class PedidoAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "usuario",
        "status",
        "valor_total",
        "total_itens",
        "ativo",
        "criacao",
    )

    list_filter = (
        "status",
        "ativo",
        "criacao",
    )

    search_fields = (
        "usuario__username",
        "usuario__first_name",
        "usuario__last_name",
        "usuario__email",
        "endereco",
    )

    list_editable = (
        "status",
        "ativo",
    )

    ordering = (
        "-criacao",
    )

    inlines = [
        ItemPedidoInline,
    ]

    fieldsets = (
        (
            "Cliente",
            {
                "fields": (
                    "usuario",
                )
            },
        ),
        (
            "Pedido",
            {
                "fields": (
                    "status",
                    "valor_total",
                    "endereco",
                    "ativo",
                )
            },
        ),
    )

    def total_itens(self, obj):
        return obj.itens.count()

    total_itens.short_description = "Itens"


@admin.register(ItemPedido)
class ItemPedidoAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "pedido",
        "produto",
        "quantidade",
        "preco_unitario",
        "subtotal_item",
        "ativo",
        "criacao",
    )

    list_filter = (
        "ativo",
        "criacao",
    )

    search_fields = (
        "pedido__usuario__username",
        "produto__nome_produto",
    )

    list_editable = (
        "quantidade",
        "ativo",
    )

    def subtotal_item(self, obj):
        return f"R$ {obj.subtotal():.2f}"

    subtotal_item.short_description = "Subtotal"


# ============================================================
# PERFIL DO USUÁRIO
# ============================================================

@admin.register(PerfilUsuario)
class PerfilUsuarioAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "usuario",
        "nome_completo",
        "telefone",
        "cpf",
        "cidade",
        "estado",
        "cep",
        "ativo",
        "criacao",
    )

    list_filter = (
        "estado",
        "ativo",
        "criacao",
    )

    search_fields = (
        "usuario__username",
        "usuario__first_name",
        "usuario__last_name",
        "usuario__email",
        "telefone",
        "cpf",
        "cidade",
        "estado",
        "cep",
    )

    list_editable = (
        "ativo",
    )

    fieldsets = (
        (
            "Usuário",
            {
                "fields": (
                    "usuario",
                    "ativo",
                )
            },
        ),
        (
            "Contato",
            {
                "fields": (
                    "telefone",
                    "cpf",
                )
            },
        ),
        (
            "Endereço",
            {
                "fields": (
                    "endereco",
                    "cidade",
                    "estado",
                    "cep",
                )
            },
        ),
    )

    def nome_completo(self, obj):
        nome = obj.usuario.get_full_name()

        if nome:
            return nome

        return obj.usuario.username

    nome_completo.short_description = "Nome"


from .models import Promocao, Cupom, VideoProjeto

@admin.register(Promocao)
class PromocaoAdmin(admin.ModelAdmin):
    list_display = ('titulo', 'produto', 'percentual', 'inicio', 'fim', 'ativo')
    list_filter = ('ativo',)
    search_fields = ('titulo', 'produto__nome_produto')

@admin.register(Cupom)
class CupomAdmin(admin.ModelAdmin):
    list_display = ('codigo', 'percentual', 'minimo', 'inicio', 'fim', 'ativo')
    search_fields = ('codigo',)

@admin.register(VideoProjeto)
class VideoProjetoAdmin(admin.ModelAdmin):
    list_display = ('titulo', 'projeto', 'ativo')
    search_fields = ('titulo', 'projeto__titulo')


@admin.register(PostInstagram)
class PostInstagramAdmin(admin.ModelAdmin):
    list_display = ("__str__", "tipo", "publicado_em", "curtidas", "ativo")
    list_filter = ("ativo", "tipo")
    list_editable = ("ativo",)
    search_fields = ("legenda",)
    readonly_fields = ("instagram_id",)
    actions = ["sincronizar_agora"]

    @admin.action(description="Buscar posts novos no Instagram agora")
    def sincronizar_agora(self, request, queryset):
        from .instagram import ErroInstagram, registrar_erro, sincronizar
        try:
            self.message_user(request, "Instagram: " + sincronizar())
        except ErroInstagram as erro:
            registrar_erro(erro)
            self.message_user(request, f"Instagram: {erro}", level="error")


@admin.register(ConfigInstagram)
class ConfigInstagramAdmin(admin.ModelAdmin):
    list_display = ("__str__", "expira_em", "ultima_sincronizacao", "ultimo_resultado")
    readonly_fields = ("expira_em", "ultima_sincronizacao", "ultimo_resultado")


# ============================================================
# FOTOS NO BANCO DO SITE (core/midia.py) — só consulta
# ============================================================
from .models import ArquivoNoBanco  # noqa: E402


@admin.register(ArquivoNoBanco)
class ArquivoNoBancoAdmin(admin.ModelAdmin):
    list_display = ("nome", "tipo", "tamanho_kb", "criado_em", "abrir")
    search_fields = ("nome",)
    list_filter = ("tipo",)
    fields = ("nome", "tipo", "tamanho", "sha256", "criado_em", "abrir")
    readonly_fields = fields

    def get_queryset(self, request):
        return super().get_queryset(request).defer("conteudo")   # a lista não carrega as fotos

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    @admin.display(description="Tamanho")
    def tamanho_kb(self, obj):
        return f"{obj.tamanho / 1024:.0f} KB"

    @admin.display(description="Ver")
    def abrir(self, obj):
        from .midia import MidiaNoBanco
        return format_html('<a href="{}" target="_blank" rel="noopener">abrir</a>', MidiaNoBanco().url(obj.nome))


# ======================================================================
# COMERCIAL: clientes, orçamentos, contrato e assinatura
# ("pôr os elementos em system, para poder editar")
# ======================================================================
import csv  # noqa: E402

from django.http import HttpResponse  # noqa: E402
from django.urls import reverse  # noqa: E402

from .models import (  # noqa: E402
    AssinaturaRepresentante, Cliente, DadosContrato, DocumentoAssinatura, ItemOrcamento, Orcamento, PagamentoOrcamento,
)


@admin.action(description="Arquivar (sai das listas; nada é apagado)")
def arquivar(modeladmin, request, queryset):
    total = queryset.update(ativo=False)
    modeladmin.message_user(request, f"{total} arquivado(s).")


@admin.action(description="Reativar")
def reativar(modeladmin, request, queryset):
    total = queryset.update(ativo=True)
    modeladmin.message_user(request, f"{total} reativado(s).")


class OrcamentoDoClienteInline(admin.TabularInline):
    model = Orcamento
    fk_name = "cliente"
    extra = 0
    can_delete = False
    show_change_link = True
    fields = ("titulo", "status", "data_validade", "total", "criacao")
    readonly_fields = fields
    ordering = ("-criacao",)

    def has_add_permission(self, request, obj=None):
        return False

    @admin.display(description="Total")
    def total(self, obj):
        from .dinheiro import formatar_brl
        return formatar_brl(obj.valor_total())

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("itens")


@admin.register(Cliente)
class ClienteAdmin(admin.ModelAdmin):
    list_display = ("nome", "tipo", "documento_br", "telefone_br", "email", "cidade", "uf", "n_orcamentos", "ativo")
    list_display_links = ("nome",)
    list_filter = ("tipo", "ativo", "uf", "criacao")
    list_editable = ("ativo",)
    search_fields = ("nome", "nome_fantasia", "contato", "documento", "telefone", "email", "cidade")
    list_per_page = 50
    readonly_fields = ("criado_por", "criacao", "modificado")
    fieldsets = (
        ("Cliente", {"fields": ("tipo", "nome", "nome_fantasia", "contato", "ativo")}),
        ("Documento e contato", {"fields": ("documento", "telefone", "email"),
                                 "description": "CPF/CNPJ e telefone só com os números."}),
        ("Endereço", {"fields": ("cep", "endereco", "numero", "complemento", "bairro", "cidade", "uf")}),
        ("Observações", {"fields": ("observacoes",)}),
        ("Registro", {"fields": ("criado_por", "criacao", "modificado"), "classes": ("collapse",)}),
    )
    inlines = [OrcamentoDoClienteInline]
    actions = [arquivar, reativar, "exportar_csv"]

    def get_queryset(self, request):
        from django.db.models import Count
        return super().get_queryset(request).annotate(_n=Count("orcamentos"))

    @admin.display(description="CPF/CNPJ", ordering="documento")
    def documento_br(self, obj):
        return obj.documento_formatado()

    @admin.display(description="Telefone", ordering="telefone")
    def telefone_br(self, obj):
        return obj.telefone_formatado()

    @admin.display(description="Orçamentos", ordering="_n")
    def n_orcamentos(self, obj):
        return obj._n

    @admin.action(description="Exportar para planilha (CSV)")
    def exportar_csv(self, request, queryset):
        resposta = HttpResponse(content_type="text/csv; charset=utf-8")
        resposta["Content-Disposition"] = 'attachment; filename="clientes-artskala.csv"'
        resposta.write("﻿")
        escritor = csv.writer(resposta, delimiter=";")
        escritor.writerow(["Nome", "Tipo", "CPF/CNPJ", "Telefone", "E-mail", "Endereço", "Cidade", "UF"])
        for c in queryset:
            escritor.writerow([c.nome, c.get_tipo_display(), c.documento_formatado(), c.telefone_formatado(),
                               c.email, c.endereco_completo(), c.cidade, c.uf])
        return resposta


class ItemOrcamentoInline(admin.TabularInline):
    model = ItemOrcamento
    extra = 0
    fields = ("produto", "projeto", "descricao", "foto", "data_referencia", "quantidade", "valor_unitario", "custo_unitario")
    autocomplete_fields = ("produto", "projeto")


class PagamentoOrcamentoInline(admin.TabularInline):
    model = PagamentoOrcamento
    extra = 0
    fields = ("recebido_em", "valor", "forma", "observacao", "registrado_por")
    readonly_fields = ("registrado_por",)


@admin.register(Orcamento)
class OrcamentoAdmin(admin.ModelAdmin):
    list_display = ("codigo_orc", "titulo", "cliente_nome", "status", "resposta", "data_validade", "total", "ativo", "criacao")
    list_display_links = ("codigo_orc", "titulo")
    list_filter = ("status", "resposta", "tipo", "forma_pagamento", "ativo", "criacao")
    list_editable = ("status",)
    search_fields = ("titulo", "cliente_nome", "cliente_email", "cliente_telefone", "cliente_documento", "cliente__nome")
    date_hierarchy = "criacao"
    list_select_related = ("cliente",)
    list_per_page = 50
    autocomplete_fields = ("cliente",)
    readonly_fields = ("usuario", "token_publico", "enviado_em", "resposta", "respondido_em", "respondido_por",
                       "resposta_documento", "resposta_mensagem", "resposta_ip", "resposta_navegador",
                       "criacao", "modificado", "abrir_no_app")
    fieldsets = (
        ("Orçamento", {"fields": ("titulo", "tipo", "status", "ativo", "abrir_no_app")}),
        ("Cliente (retrato do que foi proposto)", {"fields": ("cliente", "cliente_nome", "cliente_documento",
                                                              "cliente_telefone", "cliente_email")}),
        ("Local da instalação", {"fields": ("cep", "endereco", "numero", "complemento", "bairro", "cidade", "uf",
                                            "distancia_km", "tempo_deslocamento_min"), "classes": ("collapse",)}),
        ("Condições", {"fields": ("data_validade", "data_prevista_entrega", "prazo_execucao", "forma_pagamento",
                                  "desconto_percentual", "custo_extra", "observacoes")}),
        ("Resposta do cliente pelo link", {"fields": ("token_publico", "enviado_em", "resposta", "respondido_em",
                                                      "respondido_por", "resposta_documento", "resposta_mensagem",
                                                      "resposta_ip", "resposta_navegador"), "classes": ("collapse",)}),
        ("Registro", {"fields": ("usuario", "criacao", "modificado"), "classes": ("collapse",)}),
    )
    inlines = [ItemOrcamentoInline, PagamentoOrcamentoInline]
    actions = ["marcar_enviado", "marcar_aprovado", "marcar_recusado", arquivar, reativar]

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("itens")

    def save_model(self, request, obj, form, change):
        if not change and not obj.usuario_id:
            obj.usuario = request.user
        super().save_model(request, obj, form, change)

    @admin.display(description="Código", ordering="id")
    def codigo_orc(self, obj):
        from .dinheiro import codigo
        return codigo(obj)

    @admin.display(description="Total")
    def total(self, obj):
        from .dinheiro import formatar_brl
        return formatar_brl(obj.valor_total())

    @admin.display(description="No app")
    def abrir_no_app(self, obj):
        if not obj.pk:
            return "—"
        return format_html('<a href="{}">Abrir no app da gestão</a>', reverse("orcamento_detalhe", args=[obj.pk]))

    def _status(self, request, queryset, status, rotulo):
        total = queryset.update(status=status)
        self.message_user(request, f"{total} orçamento(s) marcado(s) como {rotulo}.")

    @admin.action(description="Marcar como Enviado")
    def marcar_enviado(self, request, queryset):
        self._status(request, queryset, "ENVIADO", "Enviado")

    @admin.action(description="Marcar como Aprovado")
    def marcar_aprovado(self, request, queryset):
        self._status(request, queryset, "APROVADO", "Aprovado")

    @admin.action(description="Marcar como Recusado")
    def marcar_recusado(self, request, queryset):
        self._status(request, queryset, "RECUSADO", "Recusado")


@admin.register(ItemOrcamento)
class ItemOrcamentoAdmin(admin.ModelAdmin):
    list_display = ("__str__", "orcamento", "quantidade", "valor_unitario", "custo_unitario")
    list_select_related = ("orcamento", "produto", "projeto")
    search_fields = ("descricao", "orcamento__titulo", "produto__nome_produto", "projeto__titulo")
    autocomplete_fields = ("orcamento", "produto", "projeto")


@admin.register(DadosContrato)
class DadosContratoAdmin(admin.ModelAdmin):
    """Uma linha só (a tela "Dados do contrato" do app edita a mesma)."""
    list_display = ("__str__", "razao_social", "cnpj", "cidade_foro", "garantia_meses", "multa_percentual", "modificado")
    readonly_fields = ("atualizado_por", "modificado")
    fieldsets = (
        ("Empresa (CONTRATADA)", {"fields": ("razao_social", "nome_fantasia", "cnpj", "endereco_sede"),
                                  "description": "CNPJ só com os números. Sem razão social, CNPJ e cidade do foro o contrato não sai."}),
        ("Foro", {"fields": ("cidade_foro", "uf_foro")}),
        ("Representante", {"fields": ("representante_nome", "representante_rg", "representante_endereco")}),
        ("Números das cláusulas", {"fields": ("garantia_meses", "multa_percentual")}),
        ("Registro", {"fields": ("atualizado_por", "modificado")}),
    )

    def has_add_permission(self, request):
        return not DadosContrato.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        from .validacoes import somente_digitos
        obj.cnpj = somente_digitos(obj.cnpj)
        obj.uf_foro = (obj.uf_foro or "").upper()[:2]
        obj.atualizado_por = request.user
        super().save_model(request, obj, form, change)


@admin.register(AssinaturaRepresentante)
class AssinaturaRepresentanteAdmin(admin.ModelAdmin):
    """Só consulta e remoção: a foto é enviada e tratada na tela Dados do contrato do app."""
    list_display = ("previa", "largura", "altura", "enviada_por", "criado_em")
    fields = ("previa", "largura", "altura", "sha256", "enviada_por", "criado_em")
    readonly_fields = fields

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("enviada_por")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    @admin.display(description="Assinatura")
    def previa(self, obj):
        from .assinatura_representante import data_url
        return format_html('<img src="{}" alt="" style="max-height:70px;background:#fff;padding:4px;border-radius:8px">', data_url(obj.png))


@admin.register(DocumentoAssinatura)
class DocumentoAssinaturaAdmin(admin.ModelAdmin):
    """Contratos: só leitura. O retrato congelado, os hashes, o traço, IP e aparelho
    não se editam; documento assinado não muda. Gerar e refazer é pelo app."""
    list_display = ("id", "orcamento", "contratante", "situacao", "criado_em", "assinado_em", "assinante_nome", "links_gerados")
    list_filter = ("situacao", "criado_em", "assinado_em")
    search_fields = ("orcamento__titulo", "orcamento__cliente_nome", "assinante_nome", "assinante_documento",
                     "hash_conteudo", "codigo_publico")
    list_select_related = ("orcamento",)
    date_hierarchy = "criado_em"
    fields = ("orcamento", "situacao", "codigo_publico", "criado_por", "criado_em", "links_gerados", "ultimo_link_em",
              "aberto_em", "assinado_em", "assinante_nome", "assinante_documento", "assinatura_ip",
              "assinatura_navegador", "traco", "hash_conteudo", "hash_assinado", "conteudo_legivel", "via")
    readonly_fields = fields
    actions = None

    def get_queryset(self, request):
        return super().get_queryset(request).defer("assinatura_png")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False          # abre só para ver (permissão de visualizar)

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.display(description="Contratante")
    def contratante(self, obj):
        return ((obj.conteudo or {}).get("contratante") or {}).get("nome", "")

    @admin.display(description="Traço do cliente")
    def traco(self, obj):
        from .documento_assinatura import assinatura_data_url
        doc = DocumentoAssinatura.objects.only("assinatura_png").get(pk=obj.pk)
        url = assinatura_data_url(doc)
        return format_html('<img src="{}" alt="" style="max-height:80px;background:#fff">', url) if url else "—"

    @admin.display(description="Retrato congelado (JSON)")
    def conteudo_legivel(self, obj):
        import json
        return format_html('<pre style="white-space:pre-wrap;max-height:420px;overflow:auto">{}</pre>',
                           json.dumps(obj.conteudo, ensure_ascii=False, indent=2))

    @admin.display(description="Via")
    def via(self, obj):
        return format_html('<a href="{}">Abrir a via no app</a>', reverse("contrato_via", args=[obj.pk]))


# ------------------------------------------- ações em massa no catálogo
class VideoProjetoInline(admin.TabularInline):
    model = VideoProjeto
    extra = 0
    fields = ("titulo", "url", "ativo")


ProjetoAdmin.inlines = list(ProjetoAdmin.inlines) + [VideoProjetoInline]
for _modelo_admin in (CategoriaProdutosAdmin, ProdutoAdmin, ProjetoAdmin, PromocaoAdmin, CupomAdmin):
    _modelo_admin.actions = list(getattr(_modelo_admin, "actions", None) or []) + [arquivar, reativar]
    _modelo_admin.list_per_page = 50



# ------------------------------------------------------------ testemunhas
from .models import AssinaturaTestemunha, TestemunhaHabitual  # noqa: E402


@admin.register(TestemunhaHabitual)
class TestemunhaHabitualAdmin(admin.ModelAdmin):
    list_display = ("nome", "cpf", "telefone", "ativo")
    list_editable = ("ativo",)
    search_fields = ("nome", "cpf")


@admin.register(AssinaturaTestemunha)
class AssinaturaTestemunhaAdmin(admin.ModelAdmin):
    """Só leitura: a assinatura da testemunha (traço, IP, aparelho, hash) não se edita."""
    list_display = ("documento", "ordem", "nome", "cpf", "situacao", "assinado_em")
    list_filter = ("situacao",)
    search_fields = ("nome", "cpf", "codigo_verificacao")
    list_select_related = ("documento",)
    fields = ("documento", "ordem", "nome", "cpf", "telefone", "situacao", "indicada_por", "criado_em", "links_gerados",
              "aberto_em", "assinado_em", "assinatura_ip", "assinatura_navegador", "hash_assinado", "codigo_verificacao")
    readonly_fields = fields

    def get_queryset(self, request):
        return super().get_queryset(request).defer("assinatura_png")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(PagamentoOrcamento)
class PagamentoOrcamentoAdmin(admin.ModelAdmin):
    list_display = ("orcamento", "recebido_em", "valor", "forma", "registrado_por", "criado")
    list_filter = ("forma", "recebido_em")
    search_fields = ("orcamento__titulo", "orcamento__cliente_nome", "observacao")
    autocomplete_fields = ("orcamento",)
    readonly_fields = ("registrado_por", "criado")
    date_hierarchy = "recebido_em"


from .models import Aviso, LeituraDoDiario  # noqa: E402


@admin.register(Aviso)
class AvisoAdmin(admin.ModelAdmin):
    """O diário de bordo (core/diario.py): só leitura; quem escreve é o sistema."""
    list_display = ("criado", "titulo", "nivel", "origem", "secao", "orcamento", "por")
    list_filter = ("nivel", "origem", "secao", "tipo")
    search_fields = ("titulo", "texto", "orcamento__titulo", "orcamento__cliente_nome")
    date_hierarchy = "criado"
    list_select_related = ("orcamento", "por")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(LeituraDoDiario)
class LeituraDoDiarioAdmin(admin.ModelAdmin):
    list_display = ("usuario", "visto_ate", "atualizado")
    readonly_fields = ("usuario", "visto_ate", "atualizado")

    def has_add_permission(self, request):
        return False


from .models import ChavesDoPush, InscricaoPush, LeituraAoVivo  # noqa: E402


@admin.register(ChavesDoPush)
class ChavesDoPushAdmin(admin.ModelAdmin):
    """A chave do aviso no celular (core/push.py). Só a pública aparece: a
    privada nunca sai do banco. Apagar esta linha obriga todos os aparelhos
    a ligar o aviso de novo (eles fazem isso sozinhos ao abrir a gestão)."""
    list_display = ("publica_curta", "criada")
    fields = ("publica", "criada")
    readonly_fields = ("publica", "criada")

    @admin.display(description="Chave pública")
    def publica_curta(self, obj):
        return obj.publica[:24] + "…"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(InscricaoPush)
class InscricaoPushAdmin(admin.ModelAdmin):
    """Os aparelhos que recebem o aviso no celular. Apagar = desligar ali."""
    list_display = ("usuario", "aparelho", "nivel", "criado", "ultimo_envio", "falhas")
    list_filter = ("nivel",)
    search_fields = ("usuario__username", "usuario__first_name", "aparelho")
    list_select_related = ("usuario",)
    fields = ("usuario", "aparelho", "nivel", "criado", "ultimo_envio", "falhas")
    readonly_fields = ("usuario", "aparelho", "criado", "ultimo_envio", "falhas")

    def has_add_permission(self, request):
        return False


@admin.register(LeituraAoVivo)
class LeituraAoVivoAdmin(admin.ModelAdmin):
    """Cada visita do cliente à proposta ou ao contrato (core/ao_vivo.py)."""
    list_display = ("aberto_em", "tipo", "orcamento", "aparelho", "progresso", "segundos", "estado", "chegou_ao_fim")
    list_filter = ("tipo", "estado", "chegou_ao_fim")
    search_fields = ("orcamento__titulo", "orcamento__cliente_nome")
    date_hierarchy = "aberto_em"
    list_select_related = ("orcamento",)
    readonly_fields = [f.name for f in LeituraAoVivo._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

from django.urls import path
from .views_comercial import PropostaImpressaoView

from .views import (
    HomeView,
    ProductsView,
    ProductDetailView,
    CategoriesView,
    CategoryDetailView,
    ProjectsView,
    ProjectDetailView,
    CartView,
    CheckoutView,
    OrdersView,
    OrderDetailView,
    ProfileView,
    LoginView,
    LogoutView,
    RegisterView,
    PaymentView,
    PendingOrdersView,
    AddToCartView,
    RemoveCartItemView,
    UpdateCartItemView,
    CartView,
    RelatorioOrcamentosView,
    OrcamentoView,
    OrcamentoEditorView,
    GestaoDashboardView,
    GestaoPerfilView,
    GestaoProdutosView,
    GestaoProjetosView,



)

from .ofertas import promocoes
from .views_instagram import GestaoInstagramView, sincronizar_instagram
from .views_midia import GestaoFotosView, espelhar_midia_cron, midia_banco
from .views_ao_vivo import AcompanhamentoView, batida_da_proposta, batida_da_testemunha, batida_do_contrato
from .views_interno import LoginEquipeView, SairEquipeView
from .views_push import AparelhoView, manifesto, service_worker
from .views_clientes import ClienteDetalheView, ClienteJanelaView, ClientesBuscaView, ClientesView
from .views_proposta import AssinarPelaPropostaView, PropostaPublicaView, RegistrarEnvioView
from .views_pagamento import EstornarPagamentoView, PagamentoView, SituacaoView
from .views_diario import DiarioLidoView, DiarioPulsoView, DiarioView
from .views_assinatura import assinar_como_testemunha, assinar_contrato, contrato_assinado, verificar_documento
from .views_contrato import (AssinaturaRepresentanteView, AssinaturasView, ContratoViaView, DadosContratoView,
                             DossieView, GerarContratoView, LinkAssinaturaView, ReabrirContratoView, LinkTestemunhaView,
                             TestemunhaJanelaView)
from .views_gestao import (
    BuscaRapidaView,
    ClienteFichaView,
    EquipeView,
    EtiquetasView,
    GestaoPedidoDetalheView,
    GestaoPedidosView,
    OrcamentoFichaView,
    QrCodeView,
)

urlpatterns = [
    path("promocoes/", promocoes, name="promocoes"),
    path("api/instagram/sincronizar/", sincronizar_instagram, name="instagram_sincronizar"),
    # Fotos guardadas no banco do site (core/midia.py) e a cópia automática das antigas.
    path("midia/banco/<path:caminho>", midia_banco, name="midia_banco"),
    path("api/midia/espelhar/", espelhar_midia_cron, name="midia_espelhar"),
    path("", HomeView.as_view(), name="home"),

    path("products/", ProductsView.as_view(), name="products"),
    path("products/<int:pk>/", ProductDetailView.as_view(), name="product_detail"),

    path("categories/", CategoriesView.as_view(), name="categories"),
    path("categories/<int:pk>/", CategoryDetailView.as_view(), name="category_detail"),

    path("projects/", ProjectsView.as_view(), name="projects"),
    path("projects/<int:pk>/", ProjectDetailView.as_view(), name="project_detail"),

    # Carrinho — página + endpoints assíncronos
    path("carrinho/", CartView.as_view(), name="cart"),
    path("carrinho/adicionar/<int:pk>/", AddToCartView.as_view(), name="cart_add"),
    path("carrinho/atualizar/<int:pk>/", UpdateCartItemView.as_view(), name="cart_update"),
    path("carrinho/remover/<int:pk>/", RemoveCartItemView.as_view(), name="cart_remove"),

    path("finalizar/", CheckoutView.as_view(), name="checkout"),

    path("checkout/", CheckoutView.as_view(), name="checkout"),

    path("orders/", OrdersView.as_view(), name="orders"),
    path("orders/<int:pk>/", OrderDetailView.as_view(), name="order_detail"),

    path("profile/", ProfileView.as_view(), name="profile"),

    path("login/", LoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("register/", RegisterView.as_view(), name="register"),

    path("payment/", PaymentView.as_view(), name="payment"),

    path("pendings/", PendingOrdersView.as_view(), name="pendings"),

    # A proposta que o cliente abre pelo link, sem login (core/proposta.py).
    path("proposta/<str:token>/", PropostaPublicaView.as_view(), name="proposta_publica"),
    path("proposta/<str:token>/assinar/", AssinarPelaPropostaView.as_view(), name="proposta_assinar"),
    # O contrato que o cliente assina no celular (link de 24 h) e a via dele.
    path("contrato/assinar/<str:token>/", assinar_contrato, name="assinar_contrato"),
    path("contrato/assinado/<uuid:codigo>/", contrato_assinado, name="contrato_assinado"),
    path("contrato/testemunha/<str:token>/", assinar_como_testemunha, name="contrato_testemunha"),
    # batidas da página do cliente: o acompanhamento ao vivo (core/ao_vivo.py)
    path("proposta/<str:token>/lendo/", batida_da_proposta, name="proposta_lendo"),
    path("contrato/assinar/<str:token>/lendo/", batida_do_contrato, name="contrato_lendo"),
    path("contrato/testemunha/<str:token>/lendo/", batida_da_testemunha, name="testemunha_lendo"),
    # Verificar documento: o código (ou o QR) impresso na via do contrato
    path("verificar/", verificar_documento, name="verificar_documento"),
    path("verificar/<str:codigo>/", verificar_documento, name="verificar_documento_codigo"),


]

# ============================================================
# ÁREA INTERNA (gestão) — por rota no próprio site, sem subdomínio.
# /interno/... é o endereço oficial; /gestao/... abre as mesmas telas para
# os links antigos continuarem funcionando.
# ============================================================
ROTAS_INTERNAS = [
    ("", GestaoDashboardView.as_view(), "gestao_dashboard"),
    ("login/", LoginEquipeView.as_view(), "interno_login"),
    ("sair/", SairEquipeView.as_view(), "interno_logout"),
    ("pedidos/", GestaoPedidosView.as_view(), "gestao_pedidos"),
    ("pedidos/<int:pk>/", GestaoPedidoDetalheView.as_view(), "gestao_pedido_detalhe"),
    ("buscar/", BuscaRapidaView.as_view(), "gestao_buscar"),
    ("etiquetas/", EtiquetasView.as_view(), "gestao_etiquetas"),
    ("etiquetas/qr.svg", QrCodeView.as_view(), "gestao_qrcode"),
    ("equipe/", EquipeView.as_view(), "gestao_equipe"),
    ("clientes/<int:pk>/ficha/", ClienteFichaView.as_view(), "gestao_cliente_ficha"),
    ("orcamentos/<int:pk>/ficha/", OrcamentoFichaView.as_view(), "orcamento_ficha"),
    ("instagram/", GestaoInstagramView.as_view(), "gestao_instagram"),
    ("fotos/", GestaoFotosView.as_view(), "gestao_fotos"),
    ("relatorio/", RelatorioOrcamentosView.as_view(), "gestao_relatorio"),
    # Produtos: sem pk = lista + formulário de novo produto (GET) / criação (POST)
    # com pk = edição (GET/POST) e exclusão lógica (DELETE)
    ("produtos/", GestaoProdutosView.as_view(), "gestao_produtos"),
    ("produtos/<int:pk>/", GestaoProdutosView.as_view(), "gestao_produto_detalhe"),
    # Projetos: mesmo padrão dos produtos
    ("projetos/", GestaoProjetosView.as_view(), "gestao_projetos"),
    ("projetos/<int:pk>/", GestaoProjetosView.as_view(), "gestao_projeto_detalhe"),
    # Uma única view cuida de listar, criar, editar, trocar status e excluir.
    ("orcamentos/", OrcamentoView.as_view(), "orcamentos"),
    ("orcamentos/<int:pk>/", OrcamentoView.as_view(), "orcamento_detalhe"),
    ("orcamentos/<int:pk>/imprimir/", PropostaImpressaoView.as_view(), "proposta_impressao"),
    ("orcamentos/<int:pk>/enviar/", RegistrarEnvioView.as_view(), "proposta_enviar"),
    ("orcamentos/novo/editor/", OrcamentoEditorView.as_view(), "orcamento_editor_novo"),
    ("orcamentos/<int:pk>/editor/", OrcamentoEditorView.as_view(), "orcamento_editor"),
    ("orcamentos/<int:pk>/contrato/", GerarContratoView.as_view(), "contrato_gerar"),
    ("orcamentos/<int:pk>/reabrir/", ReabrirContratoView.as_view(), "contrato_reabrir"),
    # Situação e pagamento em janela (core/views_pagamento.py)
    # Diário de bordo: o sino, o que falta e as movimentações (core/views_diario.py)
    ("diario/", DiarioView.as_view(), "gestao_diario"),
    ("diario/pulso/", DiarioPulsoView.as_view(), "gestao_diario_pulso"),
    ("diario/lido/", DiarioLidoView.as_view(), "gestao_diario_lido"),
    # o aviso no celular e a gestão como app (core/views_push.py)
    ("diario/aparelho/", AparelhoView.as_view(), "gestao_diario_aparelho"),
    ("manifest.webmanifest", manifesto, "gestao_manifesto"),
    ("sw.js", service_worker, "gestao_sw"),
    # o cliente lendo agora (core/views_ao_vivo.py)
    ("orcamentos/<int:pk>/acompanhamento/", AcompanhamentoView.as_view(), "orcamento_acompanhamento"),
    ("orcamentos/<int:pk>/situacao/", SituacaoView.as_view(), "orcamento_situacao"),
    ("orcamentos/<int:pk>/pagamento/", PagamentoView.as_view(), "orcamento_pagamento"),
    ("pagamentos/<int:pk>/estornar/", EstornarPagamentoView.as_view(), "pagamento_estornar"),
    ("contratos/<int:pk>/", ContratoViaView.as_view(), "contrato_via"),
    ("contratos/<int:pk>/link/", LinkAssinaturaView.as_view(), "contrato_link"),
    ("contratos/<int:pk>/dossie/", DossieView.as_view(), "contrato_dossie"),
    ("contratos/<int:pk>/testemunha/<int:ordem>/", TestemunhaJanelaView.as_view(), "contrato_testemunha_indicar"),
    ("testemunhas/<int:pk>/link/", LinkTestemunhaView.as_view(), "testemunha_link"),
    ("assinaturas/", AssinaturasView.as_view(), "gestao_assinaturas"),
    ("dados-do-contrato/", DadosContratoView.as_view(), "gestao_dados_contrato"),
    ("dados-do-contrato/assinatura/", AssinaturaRepresentanteView.as_view(), "gestao_assinatura_representante"),
    ("perfil/", GestaoPerfilView.as_view(), "gestao_perfil"),
    # Clientes do comercial (core/views_clientes.py)
    ("clientes/", ClientesView.as_view(), "gestao_clientes"),
    ("clientes/buscar/", ClientesBuscaView.as_view(), "gestao_clientes_buscar"),
    ("clientes/<int:pk>/", ClienteDetalheView.as_view(), "gestao_cliente"),
    ("clientes/novo/", ClienteJanelaView.as_view(), "gestao_cliente_novo"),
    ("clientes/<int:pk>/editar/", ClienteJanelaView.as_view(), "gestao_cliente_editar"),
]

urlpatterns += [path("interno/" + rota, view, name=nome) for rota, view, nome in ROTAS_INTERNAS]
# o "Sistema" (Django admin) mora em /system/; /interno/system/ leva até lá
from django.views.generic import RedirectView  # noqa: E402
urlpatterns += [path("interno/system/", RedirectView.as_view(url="/system/", permanent=False))]
urlpatterns += [path("gestao/" + rota, view) for rota, view, _nome in ROTAS_INTERNAS]

from decimal import Decimal

from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
from django.core.validators import MinValueValidator, MaxValueValidator


class Prime(models.Model):
    ativo = models.BooleanField(default=True)
    modificado = models.DateTimeField(auto_now=True)
    criacao = models.DateTimeField(auto_now_add=True)

    class Meta:
        abstract = True


class CategoriaProdutos(Prime):
    nome_categoria = models.CharField(max_length=120)

    class Meta:
        verbose_name = "Categoria de Produto"
        verbose_name_plural = "Categorias de Produtos"
        ordering = ["nome_categoria"]

    def __str__(self):
        return self.nome_categoria


class Produto(Prime):
    categoria = models.ForeignKey(
        CategoriaProdutos,
        on_delete=models.PROTECT,
        related_name="produtos",
    )
    nome_produto = models.CharField(max_length=150)
    descricao_produto = models.TextField(max_length=500, blank=True, default="")
    preco = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    custo = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
        help_text="Custo interno do produto para cálculo de lucro.",
    )
    estoque = models.PositiveIntegerField(default=0)
    avaliacao = models.DecimalField(
        max_digits=3,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[
            MinValueValidator(Decimal("0.00")),
            MaxValueValidator(Decimal("5.00")),
        ],
    )

    class Meta:
        verbose_name = "Produto"
        verbose_name_plural = "Produtos"
        ordering = ["nome_produto"]

    def preco_atual(self):
        from django.utils import timezone
        agora = timezone.now()
        carregadas = getattr(self, "_promocoes_vigentes", None)   # Prefetch(..., to_attr=) de quem lista muitos
        if carregadas is not None:
            oferta = max(carregadas, key=lambda p: p.percentual, default=None)
        else:
            oferta = self.promocoes.filter(ativo=True, inicio__lte=agora, fim__gte=agora).order_by('-percentual').first()
        if oferta:
            return (self.preco * (1 - oferta.percentual / Decimal('100'))).quantize(Decimal('0.01'))
        return self.preco

    def lucro_unitario(self):
        return self.preco - self.custo

    def margem_lucro_percentual(self):
        if self.preco <= 0:
            return Decimal("0.00")
        return (self.lucro_unitario() / self.preco) * Decimal("100")

    def __str__(self):
        return self.nome_produto


class ImagemProduto(Prime):
    produto = models.ForeignKey(
        Produto,
        on_delete=models.CASCADE,
        related_name="imagens",
    )
    imagem = models.ImageField(upload_to="produtos/", blank=True, null=True)

    class Meta:
        verbose_name = "Imagem de Produto"
        verbose_name_plural = "Imagens de Produtos"

    def __str__(self):
        return self.produto.nome_produto if self.produto_id else "Imagem de produto"


class Projeto(Prime):
    titulo = models.CharField(max_length=200)
    descricao = models.TextField(blank=True, default="")
    cliente = models.CharField(max_length=150, blank=True, default="")
    data_execucao = models.DateField(null=True, blank=True)

    valor_estimado = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
        help_text="Valor de venda estimado do projeto.",
    )
    custo_estimado = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
        help_text="Custo interno estimado do projeto.",
    )

    class Meta:
        verbose_name = "Projeto"
        verbose_name_plural = "Projetos"
        ordering = ["-criacao"]

    def lucro_estimado(self):
        return self.valor_estimado - self.custo_estimado

    def margem_lucro_percentual(self):
        if self.valor_estimado <= 0:
            return Decimal("0.00")
        return (self.lucro_estimado() / self.valor_estimado) * Decimal("100")

    def __str__(self):
        return self.titulo


class ImagemProjeto(Prime):
    projeto = models.ForeignKey(
        Projeto,
        on_delete=models.CASCADE,
        related_name="imagens",
    )
    imagem = models.ImageField(upload_to="projetos/", blank=True, null=True)

    class Meta:
        verbose_name = "Imagem de Projeto"
        verbose_name_plural = "Imagens de Projetos"

    def __str__(self):
        return self.projeto.titulo if self.projeto_id else "Imagem de projeto"


class Carrinho(Prime):
    usuario = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="carrinho",
    )

    class Meta:
        verbose_name = "Carrinho"
        verbose_name_plural = "Carrinhos"

    def total_itens(self):
        return sum(item.quantidade for item in self.itens.all())

    def total_valor(self):
        return sum((item.subtotal() for item in self.itens.all()), Decimal("0.00"))

    def __str__(self):
        return f"Carrinho - {self.usuario.username}"


class ItemCarrinho(Prime):
    carrinho = models.ForeignKey(
        Carrinho,
        on_delete=models.CASCADE,
        related_name="itens",
    )
    produto = models.ForeignKey(
        Produto,
        on_delete=models.CASCADE,
    )
    quantidade = models.PositiveIntegerField(default=1)

    class Meta:
        verbose_name = "Item do Carrinho"
        verbose_name_plural = "Itens do Carrinho"
        unique_together = ("carrinho", "produto")

    def subtotal(self):
        return self.quantidade * self.produto.preco_atual()

    def subtotal_custo(self):
        return self.quantidade * self.produto.custo

    def lucro_estimado(self):
        return self.subtotal() - self.subtotal_custo()

    def __str__(self):
        return self.produto.nome_produto


class Pedido(Prime):
    cupom_codigo = models.CharField(max_length=40, blank=True, default='')
    desconto_cupom = models.DecimalField(max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)])

    STATUS = (
        ("PENDENTE", "Pendente"),
        ("PAGO", "Pago"),
        ("ENVIADO", "Enviado"),
        ("ENTREGUE", "Entregue"),
        ("CANCELADO", "Cancelado"),
    )

    METODOS_PAGAMENTO = (
        ("PIX", "Pix"),
        ("CARTAO", "Cartão"),
        ("DINHEIRO", "Dinheiro"),
        ("TRANSFERENCIA", "Transferência"),
        ("BOLETO", "Boleto"),
        ("A_COMBINAR", "A combinar"),
    )

    usuario = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="pedidos",
    )
    status = models.CharField(max_length=20, choices=STATUS, default="PENDENTE")
    metodo_pagamento = models.CharField(
        max_length=20,
        choices=METODOS_PAGAMENTO,
        default="A_COMBINAR",
    )
    valor_total = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    custo_total = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
        help_text="Custo total interno do pedido.",
    )
    endereco = models.CharField(max_length=255, blank=True, default="")
    observacoes = models.TextField(blank=True, default="")

    class Meta:
        verbose_name = "Pedido"
        verbose_name_plural = "Pedidos"
        ordering = ["-criacao"]

    def recalcular_totais(self, salvar=True):
        total_venda = sum((item.subtotal() for item in self.itens.all()), Decimal("0.00"))
        total_custo = sum((item.subtotal_custo() for item in self.itens.all()), Decimal("0.00"))

        self.valor_total = max(Decimal("0.00"), total_venda - self.desconto_cupom)
        self.custo_total = total_custo

        if salvar:
            self.save(update_fields=["valor_total", "custo_total", "modificado"])

        return self.valor_total

    def lucro_total(self):
        return self.valor_total - self.custo_total

    def margem_lucro_percentual(self):
        if self.valor_total <= 0:
            return Decimal("0.00")
        return (self.lucro_total() / self.valor_total) * Decimal("100")

    def __str__(self):
        return f"Pedido #{self.id}"


class ItemPedido(Prime):
    pedido = models.ForeignKey(
        Pedido,
        on_delete=models.CASCADE,
        related_name="itens",
    )
    produto = models.ForeignKey(
        Produto,
        on_delete=models.PROTECT,
    )
    quantidade = models.PositiveIntegerField(default=1)
    preco_unitario = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    custo_unitario = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
        help_text="Custo unitário congelado no momento do pedido.",
    )

    class Meta:
        verbose_name = "Item do Pedido"
        verbose_name_plural = "Itens do Pedido"

    def subtotal(self):
        return self.quantidade * self.preco_unitario

    def subtotal_custo(self):
        return self.quantidade * self.custo_unitario

    def lucro_total(self):
        return self.subtotal() - self.subtotal_custo()

    def __str__(self):
        return self.produto.nome_produto


class PerfilUsuario(Prime):
    usuario = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="perfil",
    )
    telefone = models.CharField(max_length=20, blank=True, default="")
    cpf = models.CharField(max_length=14, blank=True, default="")
    endereco = models.CharField(max_length=255, blank=True, default="")
    cidade = models.CharField(max_length=100, blank=True, default="")
    estado = models.CharField(max_length=2, blank=True, default="")
    cep = models.CharField(max_length=9, blank=True, default="")

    class Meta:
        verbose_name = "Perfil de Usuário"
        verbose_name_plural = "Perfis de Usuários"

    def __str__(self):
        return self.usuario.username


class Cliente(Prime):
    """Cliente do comercial (quem recebe orçamento, proposta e contrato).

    É o cadastro que fica: o orçamento guarda também uma cópia dos dados do
    cliente (cliente_nome, cliente_documento...), que é o retrato do que foi
    proposto naquele dia. CPF/CNPJ e telefone são gravados só com os
    números (core/validacoes.py formata na tela); o e-mail em minúsculas.
    """

    TIPOS = (
        ("PF", "Pessoa física"),
        ("PJ", "Empresa"),
    )

    tipo = models.CharField(max_length=2, choices=TIPOS, default="PF")
    nome = models.CharField("Nome ou razão social", max_length=150)
    nome_fantasia = models.CharField(max_length=150, blank=True, default="")
    contato = models.CharField("Pessoa de contato", max_length=120, blank=True, default="")
    documento = models.CharField("CPF/CNPJ", max_length=14, blank=True, default="", db_index=True)
    telefone = models.CharField("Telefone / WhatsApp", max_length=13, blank=True, default="", db_index=True)
    email = models.EmailField("E-mail", blank=True, default="", db_index=True)

    cep = models.CharField(max_length=9, blank=True, default="")
    endereco = models.CharField("Rua", max_length=200, blank=True, default="")
    numero = models.CharField("Número", max_length=20, blank=True, default="")
    complemento = models.CharField(max_length=80, blank=True, default="")
    bairro = models.CharField(max_length=80, blank=True, default="")
    cidade = models.CharField(max_length=80, blank=True, default="")
    uf = models.CharField("UF", max_length=2, blank=True, default="")

    observacoes = models.TextField(blank=True, default="")
    criado_por = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="clientes_cadastrados",
    )

    class Meta:
        verbose_name = "Cliente"
        verbose_name_plural = "Clientes"
        ordering = ["nome", "id"]

    def __str__(self):
        return self.nome

    def documento_formatado(self):
        from .validacoes import formatar_documento
        return formatar_documento(self.documento)

    def telefone_formatado(self):
        from .validacoes import formatar_telefone
        return formatar_telefone(self.telefone)

    def whatsapp(self):
        from .validacoes import whatsapp_internacional
        return whatsapp_internacional(self.telefone)

    def endereco_completo(self):
        rua = ", ".join(p for p in (self.endereco, self.numero) if p)
        if self.complemento:
            rua = f"{rua} - {self.complemento}" if rua else self.complemento
        cidade = " - ".join(p for p in (self.cidade, self.uf) if p)
        partes = [rua, self.bairro, cidade, f"CEP {self.cep}" if self.cep else ""]
        return " · ".join(p for p in partes if p)

    def iniciais(self):
        palavras = [p for p in self.nome.split() if p[:1].isalnum()]
        return "".join(p[0] for p in palavras[:2]).upper() or "?"

    def faltando(self):
        """O que falta para o cadastro servir num contrato."""
        from .validacoes import documento_valido
        falta = []
        if not documento_valido(self.documento):
            falta.append("CPF/CNPJ")
        if not self.telefone and not self.email:
            falta.append("telefone ou e-mail")
        if not (self.endereco and self.cidade):
            falta.append("endereço")
        return falta


class Orcamento(Prime):
    TIPO = (
        ("PRODUTO", "Produto"),
        ("PROJETO", "Projeto"),
        ("MISTO", "Misto"),
    )

    STATUS = (
        ("RASCUNHO", "Rascunho"),
        ("ENVIADO", "Enviado"),
        ("APROVADO", "Aprovado"),
        ("RECUSADO", "Recusado"),
        ("EXPIRADO", "Expirado"),
    )

    FORMAS_PAGAMENTO = (
        ("PIX", "Pix"),
        ("CARTAO", "Cartão"),
        ("DINHEIRO", "Dinheiro"),
        ("TRANSFERENCIA", "Transferência"),
        ("BOLETO", "Boleto"),
        ("A_COMBINAR", "A combinar"),
    )

    usuario = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="orcamentos",
    )
    titulo = models.CharField(max_length=150)
    tipo = models.CharField(max_length=10, choices=TIPO, default="MISTO")
    status = models.CharField(max_length=10, choices=STATUS, default="RASCUNHO")

    # O cadastro do cliente. Os campos cliente_* abaixo continuam: são o
    # retrato do que foi proposto (o cadastro pode mudar depois).
    cliente = models.ForeignKey(
        Cliente, on_delete=models.SET_NULL, null=True, blank=True, related_name="orcamentos",
    )
    cliente_nome =models.CharField(max_length=150, blank=True, default="")
    cliente_email = models.EmailField(blank=True, default="")
    cliente_telefone = models.CharField(max_length=20, blank=True, default="")
    cliente_documento = models.CharField("CPF/CNPJ", max_length=18, blank=True, default="")

    # Endereço da instalação/entrega e distância até a ArtSkala (preenchidos
    # na tela do orçamento pelo CEP ou pelo nome da rua).
    cep = models.CharField(max_length=9, blank=True, default="")
    endereco = models.CharField("Rua", max_length=200, blank=True, default="")
    numero = models.CharField("Número", max_length=20, blank=True, default="")
    complemento = models.CharField(max_length=80, blank=True, default="")
    bairro = models.CharField(max_length=80, blank=True, default="")
    cidade = models.CharField(max_length=80, blank=True, default="")
    uf = models.CharField("UF", max_length=2, blank=True, default="")
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    distancia_km = models.DecimalField("Distância (km)", max_digits=7, decimal_places=1, null=True, blank=True)
    tempo_deslocamento_min = models.PositiveIntegerField("Tempo de carro (min)", null=True, blank=True)

    data_validade = models.DateField(null=True, blank=True)
    data_prevista_entrega = models.DateField(null=True, blank=True)

    desconto_percentual = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[
            MinValueValidator(Decimal("0.00")),
            MaxValueValidator(Decimal("100.00")),
        ],
    )

    custo_extra = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
        help_text="Custos adicionais do orçamento, como frete, instalação, mão de obra ou deslocamento.",
    )

    forma_pagamento = models.CharField(
        max_length=20,
        choices=FORMAS_PAGAMENTO,
        default="A_COMBINAR",
    )

    prazo_execucao = models.CharField(
        max_length=120,
        blank=True,
        default="",
        help_text="Exemplo: 30 dias úteis, 2 a 3 dias de instalação.",
    )

    observacoes = models.TextField(blank=True, default="")

    # A PROPOSTA PELO LINK (core/proposta.py): o cliente abre sem login em
    # /proposta/<token>/ e aprova, recusa ou pede ajuste. O token é aleatório
    # (190 bits, só letras e números) e não tem relação com o número.
    RESPOSTAS = (
        ("APROVOU", "Aprovou"),
        ("RECUSOU", "Recusou"),
        ("AJUSTE", "Pediu ajuste"),
    )
    token_publico = models.CharField(max_length=40, unique=True, null=True, blank=True, editable=False)
    enviado_em = models.DateTimeField("Proposta enviada em", null=True, blank=True)
    resposta = models.CharField(max_length=10, choices=RESPOSTAS, blank=True, default="")
    respondido_em = models.DateTimeField(null=True, blank=True)
    respondido_por = models.CharField("Respondido por", max_length=160, blank=True, default="")
    resposta_documento = models.CharField(max_length=14, blank=True, default="")
    resposta_mensagem = models.TextField(blank=True, default="")
    resposta_ip = models.GenericIPAddressField(null=True, blank=True)
    resposta_navegador = models.CharField(max_length=400, blank=True, default="")

    class Meta:
        verbose_name = "Orçamento"
        verbose_name_plural = "Orçamentos"
        ordering = ["-criacao"]

    def valor_bruto(self):
        return sum((item.subtotal() for item in self.itens.all()), Decimal("0.00"))

    def valor_desconto(self):
        return (self.valor_bruto() * self.desconto_percentual) / Decimal("100")

    def valor_total(self):
        return self.valor_bruto() - self.valor_desconto()

    def custo_total(self):
        custo_itens = sum((item.subtotal_custo() for item in self.itens.all()), Decimal("0.00"))
        return custo_itens + self.custo_extra

    def lucro_estimado(self):
        return self.valor_total() - self.custo_total()

    def margem_lucro_percentual(self):
        total = self.valor_total()
        if total <= 0:
            return Decimal("0.00")
        return (self.lucro_estimado() / total) * Decimal("100")

    def total_itens(self):
        return self.itens.count()

    def endereco_completo(self):
        rua = ", ".join(p for p in (self.endereco, self.numero) if p)
        if self.complemento:
            rua = f"{rua} - {self.complemento}" if rua else self.complemento
        cidade = " - ".join(p for p in (self.cidade, self.uf) if p)
        partes = [rua, self.bairro, cidade, f"CEP {self.cep}" if self.cep else ""]
        return " · ".join(p for p in partes if p)

    def esta_expirado(self):
        if not self.data_validade:
            return False
        if self.status in ("APROVADO", "RECUSADO"):
            return False
        return self.data_validade < timezone.now().date()

    def __str__(self):
        return f"Orçamento #{self.id} - {self.titulo}"


class ItemOrcamento(Prime):
    orcamento = models.ForeignKey(
        Orcamento,
        on_delete=models.CASCADE,
        related_name="itens",
    )
    produto = models.ForeignKey(
        Produto,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="itens_orcamento",
    )
    projeto = models.ForeignKey(
        Projeto,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="itens_orcamento",
    )
    descricao = models.CharField(max_length=200, blank=True, default="")

    data_referencia = models.DateField(
        null=True,
        blank=True,
        help_text="Data prevista de execução/entrega deste item.",
    )

    quantidade = models.PositiveIntegerField(default=1)

    valor_unitario = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    custo_unitario = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
        help_text="Custo unitário estimado para cálculo de lucro.",
    )

    class Meta:
        verbose_name = "Item de Orçamento"
        verbose_name_plural = "Itens de Orçamento"
        ordering = ["id"]

    def subtotal(self):
        return self.quantidade * self.valor_unitario

    def subtotal_custo(self):
        return self.quantidade * self.custo_unitario

    def lucro_total(self):
        return self.subtotal() - self.subtotal_custo()

    def margem_lucro_percentual(self):
        subtotal = self.subtotal()
        if subtotal <= 0:
            return Decimal("0.00")
        return (self.lucro_total() / subtotal) * Decimal("100")

    def nome_display(self):
        if self.produto_id:
            return self.produto.nome_produto
        if self.projeto_id:
            return self.projeto.titulo
        return self.descricao or "Item personalizado"

    def origem_display(self):
        if self.produto_id:
            return "Produto"
        if self.projeto_id:
            return "Projeto"
        return "Avulso"

    def preencher_valores_por_origem(self):
        if self.produto_id:
            if self.valor_unitario == Decimal("0.00"):
                self.valor_unitario = self.produto.preco
            if self.custo_unitario == Decimal("0.00"):
                self.custo_unitario = self.produto.custo

        if self.projeto_id:
            if self.valor_unitario == Decimal("0.00"):
                self.valor_unitario = self.projeto.valor_estimado
            if self.custo_unitario == Decimal("0.00"):
                self.custo_unitario = self.projeto.custo_estimado

    def save(self, *args, **kwargs):
        self.preencher_valores_por_origem()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nome_display()


class Promocao(Prime):
    titulo = models.CharField(max_length=150)
    produto = models.ForeignKey(Produto, on_delete=models.CASCADE, related_name="promocoes")
    percentual = models.DecimalField(max_digits=5, decimal_places=2, validators=[MinValueValidator(Decimal("0.01")), MaxValueValidator(Decimal("100"))])
    inicio = models.DateTimeField()
    fim = models.DateTimeField()

    def clean(self):
        from django.core.exceptions import ValidationError
        if self.inicio and self.fim and self.fim <= self.inicio:
            raise ValidationError("O fim deve ser posterior ao início.")

    def __str__(self):
        return self.titulo


class Cupom(Prime):
    codigo = models.CharField(max_length=40, unique=True)
    percentual = models.DecimalField(max_digits=5, decimal_places=2, validators=[MinValueValidator(Decimal("0.01")), MaxValueValidator(Decimal("100"))])
    minimo = models.DecimalField(max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    inicio = models.DateTimeField()
    fim = models.DateTimeField()

    def clean(self):
        from django.core.exceptions import ValidationError
        self.codigo = self.codigo.strip().upper()
        if self.inicio and self.fim and self.fim <= self.inicio:
            raise ValidationError("O fim deve ser posterior ao início.")

    def save(self, *args, **kwargs):
        self.codigo = self.codigo.strip().upper()
        return super().save(*args, **kwargs)

    def __str__(self):
        return self.codigo


class VideoProjeto(Prime):
    projeto = models.ForeignKey(Projeto, on_delete=models.CASCADE, related_name="videos")
    titulo = models.CharField(max_length=150)
    url = models.URLField(help_text="Link HTTPS de vídeo MP4/WebM hospedado. Não use link da página do YouTube.")

    def clean(self):
        from django.core.exceptions import ValidationError
        from urllib.parse import urlsplit
        url = urlsplit(self.url)
        if url.scheme != 'https' or not url.path.lower().endswith(('.mp4', '.webm')):
            raise ValidationError("Informe um link HTTPS direto para MP4 ou WebM.")

    def __str__(self):
        return self.titulo


def _id_post_manual():
    import uuid
    return "manual-" + uuid.uuid4().hex[:12]


class PostInstagram(Prime):
    """Publicação do @artskalaa: trazida pela API oficial do Instagram ou
    cadastrada à mão na gestão (instagram_id "manual-...")."""

    instagram_id = models.CharField(max_length=64, unique=True, default=_id_post_manual)
    tipo = models.CharField(max_length=20, blank=True, default="IMAGE")
    legenda = models.TextField(blank=True, default="")
    link = models.URLField(max_length=300, help_text="Endereço do post no Instagram.")
    imagem = models.ImageField(upload_to="instagram/", blank=True, null=True)
    publicado_em = models.DateTimeField(null=True, blank=True)
    curtidas = models.PositiveIntegerField(null=True, blank=True)
    comentarios = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        verbose_name = "Post do Instagram"
        verbose_name_plural = "Posts do Instagram"
        ordering = ["-publicado_em", "-id"]

    def __str__(self):
        return (self.legenda.splitlines() or [self.instagram_id])[0][:80]


class ConfigInstagram(models.Model):
    """Token da API do Instagram (renovado sozinho) e o resultado da última sincronização."""

    token = models.TextField(blank=True, default="", help_text="Token de acesso de longa duração.")
    expira_em = models.DateTimeField(null=True, blank=True)
    ultima_sincronizacao = models.DateTimeField(null=True, blank=True)
    ultimo_resultado = models.TextField(blank=True, default="")

    class Meta:
        verbose_name = "Configuração do Instagram"
        verbose_name_plural = "Configuração do Instagram"

    def __str__(self):
        return "Instagram @artskalaa"


class ArquivoNoBanco(models.Model):
    """Foto (ou arquivo) guardada no próprio banco do site (core/midia.py).

    O nome começa com "banco/" + o caminho original do envio (ex.:
    "banco/produtos/fachada_k3j9x2a.webp"); as cópias das fotos antigas do
    Cloudinary ficam como "banco/<nome antigo>". O endereço público é
    /midia/<nome>, servido com cache longo pela Vercel."""

    nome = models.CharField(max_length=255, unique=True)
    conteudo = models.BinaryField()
    tipo = models.CharField(max_length=100, default="application/octet-stream")
    tamanho = models.PositiveIntegerField(default=0)
    sha256 = models.CharField(max_length=64)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Arquivo no banco"
        verbose_name_plural = "Arquivos no banco (fotos)"
        ordering = ["-criado_em"]

    def __str__(self):
        return self.nome


# ======================================================================
# CONTRATO E ASSINATURA NO CELULAR (core/contrato.py, core/documento_assinatura.py)
# ======================================================================

class DadosContrato(models.Model):
    """Os dados da ArtSkala (a CONTRATADA) que saem no contrato. Uma linha só.

    Nascem EM BRANCO de propósito: nada da empresa fica no código. O dono
    preenche em Gestão > Dados do contrato. Sem razão social, CNPJ e cidade
    do foro o contrato não sai (`faltando_essencial`). O contrato gerado
    COPIA estes dados: trocar aqui depois não muda um contrato já gerado.
    """

    razao_social = models.CharField("Razão social", max_length=160, blank=True, default="")
    nome_fantasia = models.CharField("Nome fantasia", max_length=120, blank=True, default="")
    cnpj = models.CharField("CNPJ", max_length=14, blank=True, default="")
    endereco_sede = models.CharField("Endereço da sede", max_length=240, blank=True, default="")
    cidade_foro = models.CharField("Cidade do foro", max_length=80, blank=True, default="")
    uf_foro = models.CharField("UF do foro", max_length=2, blank=True, default="")
    representante_nome = models.CharField("Nome do representante", max_length=160, blank=True, default="")
    representante_rg = models.CharField("RG do representante", max_length=30, blank=True, default="")
    representante_cpf = models.CharField("CPF do representante", max_length=11, blank=True, default="",
                                         help_text="Opcional. Não sai no contrato; impede indicar o representante como testemunha.")
    testemunhas_antes = models.BooleanField(
        "Testemunhas podem assinar antes do cliente", default=False,
        help_text="Desligado (padrão): o link da testemunha só vale depois que o cliente assina. "
                  "Ligado: vale assim que o contrato é gerado.")
    representante_endereco = models.CharField("Endereço do representante", max_length=240, blank=True, default="")
    garantia_meses = models.PositiveSmallIntegerField("Garantia (meses)", default=12)
    multa_percentual = models.PositiveSmallIntegerField("Multa por desistência (%)", default=20)
    atualizado_por = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    modificado = models.DateTimeField(auto_now=True)

    ESSENCIAIS = (("razao_social", "razão social"), ("cnpj", "CNPJ"), ("cidade_foro", "cidade do foro"))

    class Meta:
        verbose_name = "Dados do contrato"
        verbose_name_plural = "Dados do contrato"

    def __str__(self):
        return self.nome_fantasia or self.razao_social or "Dados do contrato"

    @classmethod
    def atual(cls):
        dados = cls.objects.order_by("id").first()
        return dados or cls.objects.create()

    def faltando_essencial(self):
        from .validacoes import cnpj_valido
        falta = [rotulo for campo, rotulo in self.ESSENCIAIS if not (getattr(self, campo) or "").strip()]
        if self.cnpj and not cnpj_valido(self.cnpj) and "CNPJ" not in falta:
            falta.append("CNPJ válido")
        return falta

    def faltando_recomendado(self):
        campos = (("nome_fantasia", "nome fantasia"), ("endereco_sede", "endereço da sede"),
                  ("representante_nome", "nome do representante"), ("representante_rg", "RG do representante"))
        return [rotulo for campo, rotulo in campos if not (getattr(self, campo) or "").strip()]


class AssinaturaRepresentante(models.Model):
    """A assinatura de quem assina pela ArtSkala: PNG transparente gerado no
    servidor a partir da foto (core/assinatura_representante.py). Mora no
    banco, nunca no repositório nem em endereço público."""

    png = models.BinaryField()
    largura = models.PositiveIntegerField(default=0)
    altura = models.PositiveIntegerField(default=0)
    sha256 = models.CharField(max_length=64)
    enviada_por = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Assinatura do representante"
        verbose_name_plural = "Assinatura do representante"


class DocumentoAssinatura(models.Model):
    """O contrato que o cliente assina no celular.

    Guarda o RETRATO (`conteudo`): o contrato inteiro, já escrito, copiado no
    instante em que foi gerado, e o SHA-256 dele. Editar o orçamento depois
    não muda o que o cliente assina. NÃO guarda o link: o link de 24 horas
    é assinado com a SECRET_KEY e preso ao id e ao hash deste documento.
    Gerar de novo não apaga: o anterior vira "substituído" e os links dele
    morrem. Assinado, não muda mais.
    """

    class Situacao(models.TextChoices):
        AGUARDANDO = "aguardando", "Aguardando assinatura"
        ASSINADO = "assinado", "Assinado"
        SUBSTITUIDO = "substituido", "Substituído"

    orcamento = models.ForeignKey(Orcamento, on_delete=models.PROTECT, related_name="documentos_assinatura")
    codigo_publico = models.UUIDField(unique=True, editable=False, default=None)
    situacao = models.CharField(max_length=12, choices=Situacao.choices, default=Situacao.AGUARDANDO, db_index=True)
    conteudo = models.JSONField("Retrato do contrato")
    hash_conteudo = models.CharField("SHA-256 do retrato", max_length=64)
    criado_por = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado = models.DateTimeField(auto_now=True)

    links_gerados = models.PositiveIntegerField(default=0)
    ultimo_link_em = models.DateTimeField(null=True, blank=True)
    aberto_em = models.DateTimeField(null=True, blank=True)
    diario = models.JSONField("Diário de bordo", default=list, blank=True)

    assinado_em = models.DateTimeField(null=True, blank=True)
    assinante_nome = models.CharField(max_length=160, blank=True, default="")
    assinante_documento = models.CharField(max_length=14, blank=True, default="")
    assinatura_png = models.BinaryField(null=True, blank=True)
    assinatura_ip = models.GenericIPAddressField(null=True, blank=True)
    assinatura_navegador = models.CharField(max_length=400, blank=True, default="")
    hash_assinado = models.CharField(max_length=64, blank=True, default="")
    #: código curto para conferir a via em /verificar/ (gerado quando o cliente assina)
    codigo_verificacao = models.CharField(max_length=16, blank=True, default="", db_index=True)

    class Meta:
        verbose_name = "Contrato para assinatura"
        verbose_name_plural = "Contratos para assinatura"
        ordering = ["-criado_em", "-id"]

    def __str__(self):
        return f"Contrato do orçamento #{self.orcamento_id} ({self.get_situacao_display()})"

    def save(self, *args, **kwargs):
        if self.codigo_publico is None:
            import uuid
            self.codigo_publico = uuid.uuid4()
        super().save(*args, **kwargs)

    @property
    def assinado(self):
        return self.situacao == self.Situacao.ASSINADO

    @property
    def aguardando(self):
        return self.situacao == self.Situacao.AGUARDANDO


# ======================================================================
# TESTEMUNHAS DO CONTRATO (core/testemunhas.py)
# ======================================================================

class TestemunhaHabitual(models.Model):
    """Quem costuma assinar como testemunha (gente da equipe, por exemplo).
    É só um atalho para preencher a testemunha do contrato."""

    nome = models.CharField(max_length=160)
    cpf = models.CharField("CPF", max_length=11)
    telefone = models.CharField(max_length=13, blank=True, default="")
    ativo = models.BooleanField(default=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Testemunha habitual"
        verbose_name_plural = "Testemunhas habituais"
        ordering = ["nome"]

    def __str__(self):
        return self.nome


class AssinaturaTestemunha(models.Model):
    """Uma das duas testemunhas de um contrato e a assinatura dela (pelo
    próprio link de 24 h, depois que o cliente assinou)."""

    class Situacao(models.TextChoices):
        AGUARDANDO = "aguardando", "Aguardando assinatura"
        ASSINADO = "assinado", "Assinado"

    documento = models.ForeignKey(DocumentoAssinatura, on_delete=models.PROTECT, related_name="testemunhas")
    ordem = models.PositiveSmallIntegerField(choices=((1, "Testemunha 1"), (2, "Testemunha 2")))
    nome = models.CharField(max_length=160)
    cpf = models.CharField("CPF", max_length=11)
    telefone = models.CharField(max_length=13, blank=True, default="")
    situacao = models.CharField(max_length=12, choices=Situacao.choices, default=Situacao.AGUARDANDO)
    indicada_por = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    criado_em = models.DateTimeField(auto_now_add=True)
    links_gerados = models.PositiveIntegerField(default=0)
    aberto_em = models.DateTimeField(null=True, blank=True)
    assinado_em = models.DateTimeField(null=True, blank=True)
    assinatura_png = models.BinaryField(null=True, blank=True)
    assinatura_ip = models.GenericIPAddressField(null=True, blank=True)
    assinatura_navegador = models.CharField(max_length=400, blank=True, default="")
    hash_assinado = models.CharField(max_length=64, blank=True, default="")
    codigo_verificacao = models.CharField(max_length=16, blank=True, default="", db_index=True)

    class Meta:
        verbose_name = "Testemunha do contrato"
        verbose_name_plural = "Testemunhas dos contratos"
        ordering = ["documento_id", "ordem"]
        constraints = [models.UniqueConstraint(fields=["documento", "ordem"], name="uma_testemunha_por_posicao")]

    def __str__(self):
        return f"{self.get_ordem_display()} · {self.nome}"

    @property
    def assinado(self):
        return self.situacao == self.Situacao.ASSINADO


# ======================================================================
# PAGAMENTOS DO ORÇAMENTO / CONTRATO (core/pagamentos.py)
# ======================================================================

class Parcela(models.Model):
    """O que o cliente combinou pagar e quando (gerada da forma de pagamento e editável)."""

    orcamento = models.ForeignKey(Orcamento, on_delete=models.CASCADE, related_name="parcelas")
    numero = models.PositiveSmallIntegerField(default=1)
    valor = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    vencimento = models.DateField()
    forma = models.CharField(max_length=20, choices=Orcamento.FORMAS_PAGAMENTO, default="PIX")
    observacao = models.CharField(max_length=160, blank=True, default="")
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Parcela"
        verbose_name_plural = "Parcelas"
        ordering = ["orcamento_id", "vencimento", "numero"]

    def __str__(self):
        return f"Parcela {self.numero} de {self.orcamento}"


class Pagamento(models.Model):
    """Um pagamento recebido. Não se apaga: "excluir" marca com motivo e quem fez (rastro)."""

    orcamento = models.ForeignKey(Orcamento, on_delete=models.CASCADE, related_name="pagamentos")
    parcela = models.ForeignKey(Parcela, on_delete=models.SET_NULL, null=True, blank=True, related_name="pagamentos")
    data = models.DateField()
    valor = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    forma = models.CharField(max_length=20, choices=Orcamento.FORMAS_PAGAMENTO, default="PIX")
    observacao = models.CharField(max_length=240, blank=True, default="")
    comprovante = models.BinaryField(null=True, blank=True, editable=False)
    comprovante_tipo = models.CharField(max_length=40, blank=True, default="", editable=False)
    comprovante_nome = models.CharField(max_length=120, blank=True, default="", editable=False)
    comprovante_tamanho = models.PositiveIntegerField(default=0, editable=False)
    registrado_por = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    registrado_em = models.DateTimeField(auto_now_add=True)
    excluido_em = models.DateTimeField(null=True, blank=True)
    excluido_por = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    motivo_exclusao = models.CharField(max_length=240, blank=True, default="")

    class Meta:
        verbose_name = "Pagamento recebido"
        verbose_name_plural = "Pagamentos recebidos"
        ordering = ["-data", "-id"]

    def __str__(self):
        return f"Pagamento de {self.orcamento} em {self.data:%d/%m/%Y}"

    @property
    def excluido(self):
        return self.excluido_em is not None

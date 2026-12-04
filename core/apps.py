from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'core'
    verbose_name = "ArtSkala: loja, catálogo e comercial"

    def ready(self):
        # Fotos guardadas no banco: ao apagar o registro, os bytes sem uso saem também.
        from .midia import ligar_limpeza
        ligar_limpeza()
        # Mudou orçamento, contrato, pagamento ou pedido: "o que falta" se refaz.
        from .diario import ligar_sinais
        ligar_sinais()

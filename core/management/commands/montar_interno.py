from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Junta e enxuga o CSS e o JS da gestão em gestao/app/interno.css e interno.js (core/pacote_interno.py)."

    def handle(self, *args, **opcoes):
        from core.pacote_interno import gravar
        css, js = gravar()
        self.stdout.write(self.style.SUCCESS(f"Pacote da gestão: interno.css {css / 1024:.1f} KB, interno.js {js / 1024:.1f} KB."))
        self.stdout.write("Rode também: python manage.py collectstatic --noinput")

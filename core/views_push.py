"""A gestão como aplicativo no celular, e o aviso que toca nele.

- GET  manifest.webmanifest   o manifesto: "Adicionar à Tela de Início" abre a
                              gestão sem a barra do navegador (no iPhone é o
                              que libera a notificação)
- GET  sw.js                  o service worker: recebe o aviso e mostra a
                              notificação; o toque abre o orçamento certo
- GET  diario/aparelho/       a chave pública e se este usuário tem aparelhos
- POST diario/aparelho/       liga (endpoint + p256dh + auth), muda o nível,
                              desliga (acao=cancelar) ou testa (acao=testar)

Manifesto e service worker moram na RAIZ da gestão (/interno/): servidos de
/static/ o service worker não controlaria nada e o app abriria na pasta de
estáticos.
"""
import json

from django.http import HttpResponse, JsonResponse
from django.templatetags.static import static
from django.urls import reverse
from django.views import View
from django.views.decorators.http import require_GET

from . import push
from .models import InscricaoPush
from .views import SuperuserGestaoRequiredMixin


def _base():
    """/interno/ no site; / no subdomínio interno."""
    return reverse("gestao_dashboard")


@require_GET
def manifesto(request):
    base = _base()
    resposta = JsonResponse({
        "name": "ArtSkala · Gestão",
        "short_name": "ArtSkala",
        "description": "Orçamentos, contratos, assinaturas e o diário de bordo da ArtSkala.",
        "lang": "pt-BR",
        "id": base,
        "start_url": base,
        "scope": base,
        "display": "standalone",
        "orientation": "portrait",
        "background_color": "#ffffff",
        "theme_color": "#c9233c",
        "icons": [
            {"src": static("images/icone-192.png"), "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": static("images/icone-512.png"), "sizes": "512x512", "type": "image/png", "purpose": "any"},
        ],
        "shortcuts": [
            {"name": "Diário de bordo", "url": base + "diario/"},
            {"name": "Orçamentos", "url": base + "orcamentos/"},
        ],
    }, content_type="application/manifest+json", json_dumps_params={"ensure_ascii": False})
    resposta["Cache-Control"] = "no-cache"
    return resposta


SERVICE_WORKER = r"""/* Service worker da gestão ArtSkala (core/views_push.py).

Não guarda página nenhuma: tudo vem da rede. Ele existe para o aviso no
celular -- o diário de bordo tocando no telefone com o sistema fechado.
O conteúdo chega cifrado de ponta a ponta: o Google/Apple entrega, mas não lê.
*/
var ESCOPO = self.registration.scope;
var APPLE = /iPhone|iPad|Macintosh/.test(self.navigator.userAgent) && !/Chrome|CriOS|Android/.test(self.navigator.userAgent);

self.addEventListener("install", function () { self.skipWaiting(); });
self.addEventListener("activate", function (e) { e.waitUntil(self.clients.claim()); });

self.addEventListener("push", function (evento) {
  var dados = {};
  try { dados = evento.data ? evento.data.json() : {}; } catch (e) { dados = { titulo: evento.data && evento.data.text() }; }

  evento.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(function (abas) {
    var naFrente = false;
    abas.forEach(function (aba) {
      /* a gestão aberta pergunta o pulso na hora: o sino e o som chegam juntos */
      aba.postMessage({ tipo: "ak-push", dados: dados });
      if (aba.focused && aba.visibilityState === "visible") naFrente = true;
    });
    /* com a gestão na frente da pessoa, o cartão e o som da própria tela
       bastam (no iPhone a Apple exige a notificação sempre) */
    if (naFrente && !APPLE && !dados.teste) return;
    return self.registration.showNotification(dados.titulo || "ArtSkala", {
      body: dados.corpo || "",
      icon: dados.icone || undefined,
      badge: dados.icone || undefined,
      tag: dados.marca || "artskala",
      renotify: !!dados.urgente,
      requireInteraction: false,
      vibrate: dados.urgente ? [90, 50, 90, 50, 160] : [60],
      timestamp: Date.now(),
      data: { url: dados.url || ESCOPO + "diario/" }
    });
  }));
});

self.addEventListener("notificationclick", function (evento) {
  evento.notification.close();
  var destino = new URL((evento.notification.data && evento.notification.data.url) || ESCOPO, ESCOPO).href;
  evento.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(function (abas) {
    /* a gestão já aberta vai para o assunto (em vez de abrir mais uma aba) */
    for (var i = 0; i < abas.length; i += 1) {
      var aba = abas[i];
      if (aba.url.indexOf(ESCOPO) === 0 && "focus" in aba) {
        return aba.focus().then(function (focada) {
          return "navigate" in focada ? focada.navigate(destino) : focada;
        }).catch(function () { return self.clients.openWindow(destino); });
      }
    }
    return self.clients.openWindow(destino);
  }));
});
"""


@require_GET
def service_worker(request):
    resposta = HttpResponse(SERVICE_WORKER, content_type="application/javascript; charset=utf-8")
    resposta["Cache-Control"] = "no-cache"
    resposta["Service-Worker-Allowed"] = _base()
    return resposta


def _dados(request):
    if (request.content_type or "").startswith("application/json"):
        try:
            dados = json.loads(request.body or b"{}")
            return dados if isinstance(dados, dict) else {}
        except (ValueError, UnicodeDecodeError):
            return {}
    return request.POST


class AparelhoView(SuperuserGestaoRequiredMixin, View):
    """Liga, desliga e testa o aviso no celular DESTE aparelho."""

    secao_gestao = "diario"

    def get(self, request):
        meus = InscricaoPush.objects.filter(usuario=request.user)
        endpoint = (request.GET.get("endpoint") or "").strip()
        este = meus.filter(endpoint=endpoint).first() if endpoint else None
        return JsonResponse({
            "ok": True,
            "configurado": True,
            "chave": push.chave_publica(criar=True),
            "inscritos": meus.count(),
            "conhecido": bool(este),
            "nivel": este.nivel if este else "importante",
        })

    def post(self, request):
        dados = _dados(request)
        acao = (dados.get("acao") or "").strip()
        endpoint = (dados.get("endpoint") or "").strip()

        if acao == "testar":
            enviados = push.testar(request.user)
            if not enviados:
                return JsonResponse({"ok": False, "msg": "Nenhum aparelho com aviso ligado. Ligue primeiro."},
                                    status=400)
            return JsonResponse({"ok": True, "enviados": enviados,
                                 "msg": "Aviso de teste enviado. Ele chega em alguns segundos."})

        if not endpoint or len(endpoint) > 600 or not push.endpoint_aceito(endpoint):
            return JsonResponse({"ok": False, "msg": "Endereço do aparelho inválido."}, status=400)

        if acao == "cancelar":
            InscricaoPush.objects.filter(usuario=request.user, endpoint=endpoint).delete()
            return JsonResponse({"ok": True, "inscrito": False, "msg": "Aviso desligado neste aparelho."})

        nivel = dados.get("nivel") if dados.get("nivel") in ("importante", "tudo") else None
        if acao == "nivel":
            feitos = InscricaoPush.objects.filter(usuario=request.user, endpoint=endpoint).update(
                nivel=nivel or "importante")
            return JsonResponse({"ok": bool(feitos), "nivel": nivel or "importante"})

        p256dh = (dados.get("p256dh") or "").strip()
        auth = (dados.get("auth") or "").strip()
        if not p256dh or not auth or len(p256dh) > 200 or len(auth) > 100:
            return JsonResponse({"ok": False, "msg": "O navegador não mandou as chaves do aparelho."}, status=400)

        # o mesmo aparelho com outra conta TROCA de dono (senão o dono antigo
        # continuaria recebendo os avisos do novo)
        defaults = {"usuario": request.user, "p256dh": p256dh, "auth": auth,
                    "chave": (dados.get("chave") or "")[:100],
                    "aparelho": (dados.get("aparelho") or request.META.get("HTTP_USER_AGENT", ""))[:120],
                    "falhas": 0}
        if nivel:
            defaults["nivel"] = nivel
        inscricao, novo = InscricaoPush.objects.update_or_create(endpoint=endpoint, defaults=defaults)
        return JsonResponse({"ok": True, "inscrito": True, "novo": novo, "nivel": inscricao.nivel,
                             "msg": "Pronto: este aparelho vai tocar com os avisos." if novo else ""})

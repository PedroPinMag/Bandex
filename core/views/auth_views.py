from django.contrib.auth import views as auth_views
from django.core.cache import cache
from django.http import HttpResponse


class BandexLoginView(auth_views.LoginView):
    template_name = "auth/login.html"

    def post(self, request, *args, **kwargs):
        ip = request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")[0].strip() or request.META.get("REMOTE_ADDR", "unknown")
        key = f"bandex:login:fail:{ip}"
        attempts = cache.get(key, 0)
        if attempts >= 10:
            return HttpResponse("Muitas tentativas de login. Aguarde 5 minutos.", status=429)
        resp = super().post(request, *args, **kwargs)
        if not request.user.is_authenticated:
            cache.set(key, attempts + 1, timeout=300)
        else:
            cache.delete(key)
        return resp

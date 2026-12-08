from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path, include, re_path
from django.views.static import serve
from django.views.generic import RedirectView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", RedirectView.as_view(pattern_name="dashboard")),
    path("", include("accounts.urls")),
    path("allergens/", include("allergens.urls")),
    path("chef-cards/", include("chefcards.urls")),
]

# Uploaded profile photos. static() only works with DEBUG=True, so with DEBUG=False
# the deployed site serves /media/ through Django's serve view instead.
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
else:
    urlpatterns += [
        re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
    ]
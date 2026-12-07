from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("accounts.urls")),
    path("", include("compat.urls")),
]

handler403 = "keyfit.views.permission_denied"
handler404 = "keyfit.views.page_not_found"
handler500 = "keyfit.views.server_error"

from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from order import views as order_views

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('main.urls')),
    path('order/', include('order.urls')),
    path('orders/dashboard/', order_views.orders_dashboard, name='orders_dashboard'),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
from django.contrib import admin

from .models import Carrito, CarritoItem


class CarritoItemInline(admin.TabularInline):
    model = CarritoItem
    extra = 0
    readonly_fields = ("producto", "cantidad", "actualizado")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Carrito)
class CarritoAdmin(admin.ModelAdmin):
    list_display = ("id", "usuario", "session_preview", "actualizado")
    list_select_related = ("usuario",)
    raw_id_fields = ("usuario",)
    search_fields = ("usuario__username", "items__producto__nombre")
    readonly_fields = ("session_preview", "creado", "actualizado")
    exclude = ("session_key",)
    inlines = (CarritoItemInline,)
    list_per_page = 25

    @admin.display(description="Sesión")
    def session_preview(self, obj):
        if not obj.session_key:
            return "-"
        return f"…{obj.session_key[-6:]}"

    def has_add_permission(self, request):
        # Los carritos se crean desde la tienda; el panel solo los inspecciona.
        return False

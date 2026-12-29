from datetime import date
from decimal import Decimal

from django.conf import settings
from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.db.models import Count, DecimalField, ExpressionWrapper, F, Q, Sum
from django.http import Http404, HttpResponse
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils import timezone
from django.utils.html import format_html
from django.utils.http import urlencode

from .models import Pedido, PedidoItem
from .services import transition_order_status
from .reporting import (
    build_excel_bytes,
    build_filename,
    build_pdf_bytes,
    format_cop,
    format_fecha,
    pedido_items_resumen,
    pedido_to_pdf_lines,
    pedido_unidades_totales,
    pedidos_to_pdf_lines,
    pedidos_to_product_rows,
    pedidos_to_rows,
)


class PedidoItemInline(admin.TabularInline):
    model = PedidoItem
    extra = 0
    can_delete = False
    fields = (
        "producto_nombre",
        "cantidad",
        "precio_formateado",
        "subtotal_formateado",
        "personalizacion_resumen",
    )
    readonly_fields = fields

    @admin.display(description="Precio")
    def precio_formateado(self, obj):
        return format_cop(obj.precio)

    @admin.display(description="Subtotal")
    def subtotal_formateado(self, obj):
        return format_cop(obj.subtotal())

    @admin.display(description="Personalización")
    def personalizacion_resumen(self, obj):
        data = obj.personalizacion or {}
        parts = [f"{k}: {v}" for k, v in data.items() if v]
        return " | ".join(parts) if parts else "-"


@admin.register(Pedido)
class PedidoAdmin(admin.ModelAdmin):
    change_list_template = "admin/pedidos/pedido/change_list.html"
    change_form_template = "admin/pedidos/pedido/change_form.html"
    list_display = (
        "id",
        "fecha_resumen",
        "total_formateado",
        "estado",
        "estado_badge",
        "unidades_totales",
        "items_vista_previa",
        "descargar_pdf",
    )
    list_filter = ("estado", "fecha")
    list_editable = ("estado",)
    search_fields = ("id", "items__producto_nombre")
    readonly_fields = (
        "usuario",
        "fecha",
        "fecha_entrega",
        "total",
        "detalles_personalizacion_resumen",
        "resumen_items",
        "acciones_pedido",
    )
    fields = (
        "usuario",
        "fecha",
        "fecha_entrega",
        "estado",
        "total",
        "detalles_personalizacion_resumen",
        "resumen_items",
        "acciones_pedido",
    )
    inlines = [PedidoItemInline]
    ordering = ("-fecha",)
    date_hierarchy = "fecha"
    list_per_page = 25
    save_on_top = True
    show_full_result_count = False
    actions = (
        "exportar_seleccion_excel",
        "exportar_seleccion_pdf",
        "marcar_confirmado",
        "marcar_enviado",
        "marcar_entregado",
        "marcar_cancelado",
    )

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        return queryset.prefetch_related("items")

    def changelist_view(self, request, extra_context=None):
        stats = self.get_queryset(request).aggregate(
            orders_count=Count("id"),
            pending=Count("id", filter=Q(estado="pendiente")),
            confirmed=Count("id", filter=Q(estado="confirmado")),
            sent=Count("id", filter=Q(estado="enviado")),
            delivered=Count("id", filter=Q(estado="entregado")),
            cancelled=Count("id", filter=Q(estado="cancelado")),
            sales=Sum("total", filter=~Q(estado="cancelado")),
        )
        context = {
            "title": "Gestión de pedidos",
            "order_stats": stats,
            "order_sales_formatted": format_cop(stats["sales"] or Decimal("0")),
        }
        if extra_context:
            context.update(extra_context)
        return super().changelist_view(request, extra_context=context)

    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            path(
                "reportes/",
                self.admin_site.admin_view(self.reportes_view),
                name="pedidos_pedido_reportes",
            ),
            path(
                "exportar/excel/",
                self.admin_site.admin_view(self.exportar_excel_view),
                name="pedidos_pedido_export_excel",
            ),
            path(
                "exportar/pdf/",
                self.admin_site.admin_view(self.exportar_pdf_view),
                name="pedidos_pedido_export_pdf",
            ),
            path(
                "<path:object_id>/pdf/",
                self.admin_site.admin_view(self.pedido_pdf_view),
                name="pedidos_pedido_pdf",
            ),
        ]
        return custom_urls + urls

    @admin.display(description="Fecha")
    def fecha_resumen(self, obj):
        return format_fecha(timezone.localtime(obj.fecha))

    @admin.display(description="Total")
    def total_formateado(self, obj):
        return format_cop(obj.total)

    @admin.display(description="Estado")
    def estado_badge(self, obj):
        colors = {
            "pendiente": ("#fff1cf", "#7a4f01"),
            "confirmado": ("#dff7e7", "#165a2d"),
            "enviado": ("#dceeff", "#164f86"),
            "entregado": ("#f3e4ff", "#6c2c8f"),
            "cancelado": ("#fde8e8", "#9b1c1c"),
        }
        background, text = colors.get(obj.estado, ("#f3f4f6", "#374151"))
        return format_html(
            '<span style="display:inline-flex;align-items:center;padding:0.35rem 0.7rem;'
            "border-radius:999px;font-weight:700;background:{};color:{};\">{}</span>",
            background,
            text,
            obj.get_estado_display(),
        )

    @admin.display(description="Unidades")
    def unidades_totales(self, obj):
        return pedido_unidades_totales(obj)

    @admin.display(description="Items")
    def items_vista_previa(self, obj):
        resumen = pedido_items_resumen(obj)
        if len(resumen) <= 70:
            return resumen
        return f"{resumen[:67]}..."

    @admin.display(description="PDF")
    def descargar_pdf(self, obj):
        url = reverse("admin:pedidos_pedido_pdf", args=[obj.pk])
        return format_html('<a class="button" href="{}">Descargar</a>', url)

    @admin.display(description="Detalles de entrega y tarjeta")
    def detalles_personalizacion_resumen(self, obj):
        if not obj or not obj.detalles_personalizacion:
            return "-"
        labels = {
            "ocasion": "Ocasión",
            "para_quien": "Para",
            "fecha_entrega": "Fecha de entrega",
            "mensaje_tarjeta": "Mensaje",
            "detalle_extra": "Detalle adicional",
        }
        parts = [
            f"{labels.get(key, key)}: {value}"
            for key, value in obj.detalles_personalizacion.items()
            if value
        ]
        return " | ".join(parts) if parts else "-"

    @admin.display(description="Resumen")
    def resumen_items(self, obj):
        if not obj.pk:
            return "Guarda el pedido para ver sus items."

        items = list(obj.items.all())
        if not items:
            return "Sin items registrados."

        piezas = []
        for item in items:
            piezas.append(
                f"{item.producto_nombre} x{item.cantidad} ({format_cop(item.subtotal())})"
            )
        return " | ".join(piezas)

    @admin.display(description="Acciones")
    def acciones_pedido(self, obj):
        if not obj.pk:
            return "-"

        pdf_url = reverse("admin:pedidos_pedido_pdf", args=[obj.pk])
        reportes_url = reverse("admin:pedidos_pedido_reportes")
        return format_html(
            '<a class="button" href="{}">Descargar PDF</a>&nbsp;'
            '<a class="button" href="{}">Abrir reportes</a>',
            pdf_url,
            reportes_url,
        )

    @admin.action(description="Exportar seleccionados a Excel")
    def exportar_seleccion_excel(self, request, queryset):
        return self._build_excel_response(queryset.order_by("-fecha"), "pedidos-seleccion")

    @admin.action(description="Exportar seleccionados a PDF")
    def exportar_seleccion_pdf(self, request, queryset):
        return self._build_pdf_response(queryset.order_by("-fecha"), "pedidos-seleccion")

    def save_model(self, request, obj, form, change):
        manage_stock = not getattr(settings, "RESERVE_STOCK_ON_QUOTE", True)
        if change and manage_stock and "estado" in form.changed_data:
            new_status = obj.estado
            previous = Pedido.objects.filter(pk=obj.pk).only("estado").first()
            if previous and previous.estado != new_status:
                obj.estado = previous.estado
                try:
                    updated = transition_order_status(obj, new_status, manage_stock=True)
                    obj.estado = updated.estado
                    return
                except ValidationError as exc:
                    self.message_user(
                        request,
                        f"Pedido #{obj.pk}: {exc.messages[0]}",
                        level=messages.ERROR,
                    )
                    return
        super().save_model(request, obj, form, change)

    def _bulk_transition(self, request, queryset, new_status, label):
        manage_stock = not getattr(settings, "RESERVE_STOCK_ON_QUOTE", True)
        actualizados = 0
        for pedido in queryset:
            try:
                transition_order_status(pedido, new_status, manage_stock=manage_stock)
                actualizados += 1
            except ValidationError as exc:
                self.message_user(
                    request,
                    f"Pedido #{pedido.pk}: {exc.messages[0]}",
                    level=messages.WARNING,
                )
        if actualizados:
            level = messages.WARNING if new_status == "cancelado" else messages.SUCCESS
            self.message_user(
                request,
                f"{actualizados} pedido(s) actualizados a {label}.",
                level=level,
            )

    @admin.action(description="Marcar seleccionados como confirmados")
    def marcar_confirmado(self, request, queryset):
        self._bulk_transition(request, queryset, "confirmado", "confirmado")

    @admin.action(description="Marcar seleccionados como enviados")
    def marcar_enviado(self, request, queryset):
        self._bulk_transition(request, queryset, "enviado", "enviado")

    @admin.action(description="Marcar seleccionados como entregados")
    def marcar_entregado(self, request, queryset):
        self._bulk_transition(request, queryset, "entregado", "entregado")

    @admin.action(description="Marcar seleccionados como cancelados")
    def marcar_cancelado(self, request, queryset):
        self._bulk_transition(request, queryset, "cancelado", "cancelado")

    def reportes_view(self, request):
        filtros = {
            "fecha_desde": request.GET.get("fecha_desde", ""),
            "fecha_hasta": request.GET.get("fecha_hasta", ""),
            "estado": request.GET.get("estado", ""),
            "q": request.GET.get("q", "").strip(),
        }
        queryset = self._queryset_reportes(request, filtros)
        resumen = self._build_resumen(queryset)
        top_productos = self._top_productos(queryset)
        pedidos_recientes = queryset.order_by("-fecha")[:12]
        query_string = self._build_query_string(filtros)

        context = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": "Reportes de pedidos",
            "subtitle": "Resumen comercial, filtros y exportaciones.",
            "filtros": filtros,
            "resumen": resumen,
            "top_productos": top_productos,
            "pedidos_recientes": pedidos_recientes,
            "estados": self.model.ESTADOS,
            "export_excel_url": self._build_export_url(
                "admin:pedidos_pedido_export_excel", query_string
            ),
            "export_pdf_url": self._build_export_url(
                "admin:pedidos_pedido_export_pdf", query_string
            ),
            "changelist_url": reverse("admin:pedidos_pedido_changelist"),
        }
        return TemplateResponse(request, "admin/pedidos/pedido/reportes.html", context)

    def exportar_excel_view(self, request):
        filtros = {
            "fecha_desde": request.GET.get("fecha_desde", ""),
            "fecha_hasta": request.GET.get("fecha_hasta", ""),
            "estado": request.GET.get("estado", ""),
            "q": request.GET.get("q", "").strip(),
        }
        queryset = self._queryset_reportes(request, filtros).order_by("-fecha")
        return self._build_excel_response(queryset, "reporte-pedidos")

    def exportar_pdf_view(self, request):
        filtros = {
            "fecha_desde": request.GET.get("fecha_desde", ""),
            "fecha_hasta": request.GET.get("fecha_hasta", ""),
            "estado": request.GET.get("estado", ""),
            "q": request.GET.get("q", "").strip(),
        }
        queryset = self._queryset_reportes(request, filtros).order_by("-fecha")
        return self._build_pdf_response(queryset, "reporte-pedidos")

    def pedido_pdf_view(self, request, object_id):
        pedido = self.get_object(request, object_id)
        if pedido is None:
            raise Http404("Pedido no encontrado.")

        filename = build_filename("pedido", f"#{pedido.pk}", "pdf")
        pdf_bytes = build_pdf_bytes(
            f"Pedido #{pedido.pk}",
            f"Casita de Regalos - Generado {format_fecha(timezone.localtime(timezone.now()))}",
            pedido_to_pdf_lines(pedido, include_heading=False),
        )
        response = HttpResponse(pdf_bytes, content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response

    def _build_excel_response(self, queryset, prefix):
        max_rows = getattr(settings, "MAX_EXPORT_ROWS", 5000)
        limited_ids = list(queryset.values_list("pk", flat=True)[:max_rows])
        queryset = self.model.objects.filter(pk__in=limited_ids).order_by("-fecha").prefetch_related("items")
        resumen = self._build_resumen(queryset)
        rows = pedidos_to_rows(queryset)
        product_rows = pedidos_to_product_rows(queryset)
        ticket_promedio = (
            resumen["ventas_totales"] / resumen["pedidos_total"]
            if resumen["pedidos_total"]
            else Decimal("0")
        )
        title = "Pedidos seleccionados" if prefix == "pedidos-seleccion" else "Reporte de pedidos"
        excel_bytes = build_excel_bytes(
            "Pedidos",
            ["Pedido", "Fecha", "Estado", "Unidades", "Total COP", "Items"],
            rows,
            title=title,
            subtitle=f"Casita de Regalos - Generado {format_fecha(timezone.localtime(timezone.now()))}",
            summary=[
                ("Pedidos", resumen["pedidos_total"]),
                ("Ventas", resumen["ventas_totales"]),
                ("Unidades", resumen["unidades_totales"]),
                ("Ticket promedio", ticket_promedio),
            ],
            status_breakdown=resumen["estado_totales"],
            top_items=self._top_productos(queryset),
            item_headers=[
                "Producto",
                "Unidades",
                "Ingresos COP",
                "Precio promedio COP",
                "Pedidos",
                "% ventas",
            ],
            item_rows=product_rows,
        )
        filename = build_filename(prefix, timezone.localdate().isoformat(), "xlsx")
        response = HttpResponse(
            excel_bytes,
            content_type=(
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            ),
        )
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response

    def _build_pdf_response(self, queryset, prefix):
        max_rows = getattr(settings, "MAX_EXPORT_ROWS", 5000)
        limited_ids = list(queryset.values_list("pk", flat=True)[:max_rows])
        queryset = self.model.objects.filter(pk__in=limited_ids).order_by("-fecha").prefetch_related("items")
        resumen = self._build_resumen(queryset)
        lines = [
            (13, "Resumen comercial"),
            f"Pedidos encontrados: {resumen['pedidos_total']}",
            f"Ventas totales: {format_cop(resumen['ventas_totales'])}",
            f"Unidades vendidas: {resumen['unidades_totales']}",
            "",
            (13, "Estado de pedidos"),
        ]
        lines.extend(
            f"- {estado['label']}: {estado['count']}"
            for estado in resumen["estado_totales"]
        )
        lines.extend(
            [
                "",
                (13, "Top productos"),
            ]
        )
        top_productos = self._top_productos(queryset)
        if top_productos:
            lines.extend(
                (
                    f"- {producto['producto_nombre']}: {producto['unidades']} unidades, "
                    f"{format_cop(producto['ingresos'])}"
                )
                for producto in top_productos
            )
        else:
            lines.append("Sin productos para mostrar.")

        lines.extend(
            [
                "",
                (13, "Detalle de pedidos"),
            ]
        )
        lines.extend(pedidos_to_pdf_lines(queryset))

        pdf_bytes = build_pdf_bytes(
            "Reporte de pedidos",
            f"Casita de Regalos - Generado {format_fecha(timezone.localtime(timezone.now()))}",
            lines,
        )
        filename = build_filename(prefix, timezone.localdate().isoformat(), "pdf")
        response = HttpResponse(pdf_bytes, content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response

    def _queryset_reportes(self, request, filtros):
        queryset = self.get_queryset(request)

        fecha_desde = str(filtros.get("fecha_desde") or "").strip()
        if fecha_desde:
            try:
                queryset = queryset.filter(fecha__date__gte=date.fromisoformat(fecha_desde))
            except ValueError:
                filtros["fecha_desde"] = ""
                self.message_user(
                    request,
                    "La fecha inicial no tiene un formato válido (YYYY-MM-DD).",
                    level=messages.WARNING,
                )

        fecha_hasta = str(filtros.get("fecha_hasta") or "").strip()
        if fecha_hasta:
            try:
                queryset = queryset.filter(fecha__date__lte=date.fromisoformat(fecha_hasta))
            except ValueError:
                filtros["fecha_hasta"] = ""
                self.message_user(
                    request,
                    "La fecha final no tiene un formato válido (YYYY-MM-DD).",
                    level=messages.WARNING,
                )

        estado = str(filtros.get("estado") or "").strip()
        valid_states = {key for key, _ in self.model.ESTADOS}
        if estado:
            if estado in valid_states:
                queryset = queryset.filter(estado=estado)
            else:
                filtros["estado"] = ""

        query = filtros["q"]
        if query:
            condition = Q(items__producto_nombre__icontains=query)
            if query.isdigit():
                condition |= Q(pk=int(query))
            queryset = queryset.filter(condition).distinct()

        return queryset

    def _build_resumen(self, queryset):
        aggregate_kwargs = {
            "pedidos_total": Count("id"),
            "ventas_totales": Sum("total", filter=~Q(estado="cancelado")),
        }
        for estado, _ in self.model.ESTADOS:
            aggregate_kwargs[f"estado_{estado}"] = Count("id", filter=Q(estado=estado))

        stats = queryset.aggregate(**aggregate_kwargs)
        active_orders = queryset.exclude(estado="cancelado")
        unidades_totales = (
            PedidoItem.objects.filter(pedido__in=active_orders).aggregate(total=Sum("cantidad"))[
                "total"
            ]
            or 0
        )
        estado_totales = [
            {
                "key": estado,
                "label": etiqueta,
                "count": stats[f"estado_{estado}"] or 0,
            }
            for estado, etiqueta in self.model.ESTADOS
        ]

        return {
            "pedidos_total": stats["pedidos_total"] or 0,
            "ventas_totales": stats["ventas_totales"] or Decimal("0"),
            "unidades_totales": unidades_totales,
            "estado_totales": estado_totales,
        }

    def _top_productos(self, queryset):
        active_orders = queryset.exclude(estado="cancelado")
        revenue_expression = ExpressionWrapper(
            F("cantidad") * F("precio"),
            output_field=DecimalField(max_digits=12, decimal_places=2),
        )
        items_qs = PedidoItem.objects.filter(pedido__in=active_orders)
        total_item_revenue = (
            items_qs.aggregate(total=Sum(revenue_expression))["total"] or Decimal("0")
        )
        top_productos = list(
            items_qs.values("producto_nombre")
            .annotate(unidades=Sum("cantidad"), ingresos=Sum(revenue_expression))
            .order_by("-unidades", "producto_nombre")[:8]
        )

        max_unidades = max((producto["unidades"] for producto in top_productos), default=1)
        for producto in top_productos:
            producto["barra"] = max(12, round((producto["unidades"] / max_unidades) * 100))
            ingresos = producto["ingresos"] or Decimal("0")
            producto["participacion"] = (
                ingresos / total_item_revenue if total_item_revenue else Decimal("0")
            )
        return top_productos

    def _build_export_url(self, name, query_string):
        base_url = reverse(name)
        if not query_string:
            return base_url
        return f"{base_url}?{query_string}"

    def _build_query_string(self, filtros):
        clean_filters = {key: value for key, value in filtros.items() if value}
        return urlencode(clean_filters)

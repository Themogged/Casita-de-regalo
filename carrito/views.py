from decimal import Decimal
from urllib.parse import urlparse

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST

from pedidos.models import Pedido, PedidoItem
from productos.media_optimization import optimized_image_url
from productos.models import Producto
from productos.whatsapp import build_whatsapp_url
from tienda_regalos.formatting import format_cop
from tienda_regalos.middleware import client_ip
from tienda_regalos.security import atomic_rate_hit

from .forms import CheckoutForm
from .models import Carrito, CarritoItem
from .services import (
    LEGACY_CART_SESSION_KEY,
    add_configured_item,
    cart_snapshot,
    clear_cart,
    empty_cart_snapshot,
    find_cart_for_request,
    get_cart_for_request,
    mirror_cart_to_session,
    update_item_personalization,
)


_format_cop = format_cop


def _is_ajax(request):
    return request.headers.get("x-requested-with") == "XMLHttpRequest"


def _cart_item_for_request(request, item_id):
    cart = get_cart_for_request(request, mirror_session=False)
    return get_object_or_404(
        cart.items.select_related("producto", "producto__categoria"),
        pk=item_id,
    )


def _json_cart_update(
    request,
    item_id,
    message,
    level="success",
    status=200,
    product_id=None,
    cart=None,
):
    cart = cart or get_cart_for_request(request)
    snapshot = cart_snapshot(request, cart)
    current = next((item for item in snapshot["items"] if item["id"] == item_id), None)
    payload = {
        "ok": status < 400,
        "level": level,
        "message": message,
        "item_id": item_id,
        "product_id": product_id or (current["product_id"] if current else None),
        "cart_total": snapshot["units"],
        "references_count": snapshot["references"],
        "total_label": snapshot["total_label"],
        "cart_url": snapshot["cart_url"],
        "is_empty": snapshot["is_empty"],
        "item_removed": current is None,
        "item_quantity": current["quantity"] if current else 0,
        "item_subtotal_label": current["subtotal_label"] if current else _format_cop(0),
        "item_stock": current["stock"] if current else 0,
        "cart": snapshot,
    }
    return JsonResponse(payload, status=status)


def _json_checkout_error(message, status=400, redirect_url=None):
    payload = {"ok": False, "level": "warning", "message": message}
    if redirect_url:
        payload["redirect_url"] = redirect_url
    return JsonResponse(payload, status=status)


def _build_whatsapp_url_for_order(order, checkout_data=None):
    lines = ["*Pedido - Casita de Regalos*", "", f"Pedido #{order.id}"]
    labels = {
        "texto_personalizado": "Texto",
        "color": "Color",
        "variante": "Tamaño o variante",
        "fecha_entrega": "Fecha",
        "mensaje_regalo": "Mensaje",
        "imagen_cliente": "Imagen",
        "opciones": "Opciones",
    }
    for item in order.items.all():
        lines.append(f"- {item.producto_nombre} x{item.cantidad} = {_format_cop(item.subtotal())}")
        for key, value in (item.personalizacion or {}).items():
            if value:
                lines.append(f"  · {labels.get(key, key)}: {value}")

    lines.extend(["", f"Total: {_format_cop(order.total)}"])
    checkout_data = checkout_data or {}
    details = [
        ("Ocasión", checkout_data.get("ocasion")),
        ("Para", checkout_data.get("para_quien")),
        ("Fecha de entrega", checkout_data.get("fecha_entrega")),
        ("Mensaje en tarjeta", checkout_data.get("mensaje_tarjeta")),
        ("Detalle adicional", checkout_data.get("detalle_extra")),
    ]
    visible_details = [(title, value) for title, value in details if value]
    if visible_details:
        lines.extend(["", "*Detalles para personalizar:*"])
        lines.extend(f"- {title}: {value}" for title, value in visible_details)
    lines.extend(["", "Quiero confirmar mi pedido y revisar disponibilidad final."])
    return build_whatsapp_url("\n".join(lines))


def _redirect_after_add(request):
    fallback = f"{reverse('catalogo')}#catalogo"
    referer = request.META.get("HTTP_REFERER")
    if not referer or not url_has_allowed_host_and_scheme(
        referer, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return redirect(fallback)
    parsed = urlparse(referer)
    if parsed.path == reverse("inicio"):
        return redirect(fallback)
    return redirect(referer)


@require_POST
def agregar_al_carrito(request, producto_id):
    product = get_object_or_404(Producto, id=producto_id, activo=True)
    # Persist the session/cart before the validation transaction so an invalid
    # personalization cannot roll back the database-backed session itself.
    cart = get_cart_for_request(request, mirror_session=False)
    try:
        item, quantity_updated = add_configured_item(
            request,
            product,
            request.POST,
            request.FILES,
            cart=cart,
        )
    except ValidationError as exc:
        message = exc.messages[0] if exc.messages else "Revisa los datos de personalización."
        if _is_ajax(request):
            snapshot = cart_snapshot(request, cart)
            return JsonResponse(
                {
                    "ok": False,
                    "level": "warning",
                    "message": message,
                    "cart_total": snapshot["units"],
                    "cart": snapshot,
                },
                status=400,
            )
        messages.warning(request, message)
        return _redirect_after_add(request)

    message = "Cantidad actualizada." if quantity_updated else f"{product.nombre} agregado a tu lista."
    if _is_ajax(request):
        snapshot = cart_snapshot(request, cart)
        return JsonResponse(
            {
                "ok": True,
                "level": "success",
                "message": message,
                "cart_total": snapshot["units"],
                "product_id": product.id,
                "item_id": item.id,
                "product_name": product.nombre,
                "product_image_url": optimized_image_url(product.imagen.url) if product.imagen else "",
                "item_quantity": item.cantidad,
                "quantity_updated": quantity_updated,
                "cart": snapshot,
            }
        )
    messages.success(request, message)
    return _redirect_after_add(request)


@require_GET
def ver_carrito(request):
    cart = find_cart_for_request(request)
    if cart is None and request.session.get(LEGACY_CART_SESSION_KEY):
        cart = get_cart_for_request(request, mirror_session=False)
    if cart is None:
        return render(
            request,
            "carrito.html",
            {
                "productos": [],
                "total": Decimal("0.00"),
                "checkout_prefill": request.session.get("checkout_prefill", {}),
                "cart_snapshot": empty_cart_snapshot(),
            },
        )
    persistent_items = list(cart.items.select_related("producto", "producto__categoria"))
    units_by_product = {}
    for item in persistent_items:
        units_by_product[item.producto_id] = units_by_product.get(item.producto_id, 0) + item.cantidad
    products = [
        {
            "producto": item.producto,
            "cantidad": item.cantidad,
            "subtotal": item.subtotal,
            "personalizacion": item.personalization_summary,
            "cart_item": item,
            "can_increase": units_by_product[item.producto_id] < item.producto.stock,
        }
        for item in persistent_items
    ]
    total = sum((item["subtotal"] for item in products), Decimal("0.00"))
    mirror_cart_to_session(request, cart, items=persistent_items)
    return render(
        request,
        "carrito.html",
        {
            "productos": products,
            "total": total,
            "checkout_prefill": request.session.get("checkout_prefill", {}),
            "cart_snapshot": cart_snapshot(request, cart, items=persistent_items),
        },
    )


@require_GET
def resumen_carrito(request):
    return JsonResponse({"ok": True, "cart": cart_snapshot(request)})


@transaction.atomic
def _change_item_quantity(request, item, delta):
    product = Producto.objects.select_for_update().get(pk=item.producto_id)
    item = CarritoItem.objects.select_for_update().get(pk=item.pk)
    product_id = product.pk
    cart = item.carrito
    if delta > 0:
        product_units = cart.items.filter(producto_id=product_id).aggregate(total=Sum("cantidad"))["total"] or 0
        if product_units >= product.stock:
            message = "Stock máximo alcanzado."
            if _is_ajax(request):
                return _json_cart_update(
                    request,
                    item.id,
                    message,
                    level="warning",
                    status=400,
                    product_id=product_id,
                    cart=cart,
                )
            messages.warning(request, message)
            return redirect("ver_carrito")

    item.cantidad += delta
    item_id = item.id
    if item.cantidad <= 0:
        item.delete()
    else:
        item.save(update_fields=["cantidad", "actualizado"])
    mirror_cart_to_session(request, cart)
    if _is_ajax(request):
        return _json_cart_update(
            request,
            item_id,
            "Cantidad actualizada.",
            product_id=product_id,
            cart=cart,
        )
    return redirect("ver_carrito")


@require_POST
def sumar_item(request, item_id):
    return _change_item_quantity(request, _cart_item_for_request(request, item_id), 1)


@require_POST
def restar_item(request, item_id):
    return _change_item_quantity(request, _cart_item_for_request(request, item_id), -1)


def _delete_item_response(request, item):
    item_id = item.id
    product_id = item.producto_id
    cart = item.carrito
    item.delete()
    mirror_cart_to_session(request, cart)
    if _is_ajax(request):
        return _json_cart_update(
            request,
            item_id,
            "Producto retirado de la lista.",
            product_id=product_id,
            cart=cart,
        )
    messages.success(request, "Producto retirado de la lista.")
    return redirect("ver_carrito")


@require_POST
def eliminar_item(request, item_id):
    return _delete_item_response(request, _cart_item_for_request(request, item_id))


@require_POST
def editar_item_personalizacion(request, item_id):
    item = _cart_item_for_request(request, item_id)
    try:
        updated_item = update_item_personalization(item, request.POST, request.FILES)
    except ValidationError as exc:
        message = exc.messages[0] if exc.messages else "Revisa los datos de personalización."
        if _is_ajax(request):
            return _json_cart_update(
                request,
                item.id,
                message,
                level="warning",
                status=400,
                cart=item.carrito,
            )
        messages.warning(request, message)
        return redirect(f"{reverse('ver_carrito')}#item-{item.id}")

    mirror_cart_to_session(request, updated_item.carrito)
    if _is_ajax(request):
        return _json_cart_update(
            request,
            updated_item.id,
            "Personalización actualizada.",
            cart=updated_item.carrito,
        )
    messages.success(request, "Personalización actualizada.")
    return redirect(f"{reverse('ver_carrito')}#item-{updated_item.id}")


def _legacy_item(request, product_id):
    cart = get_cart_for_request(request, mirror_session=False)
    item = (
        cart.items.select_related("producto", "producto__categoria")
        .filter(producto_id=product_id)
        .order_by("id")
        .first()
    )
    if item is None:
        raise Http404("La referencia no está en la lista.")
    return item


@require_POST
def sumar_producto(request, producto_id):
    return _change_item_quantity(request, _legacy_item(request, producto_id), 1)


@require_POST
def restar_producto(request, producto_id):
    return _change_item_quantity(request, _legacy_item(request, producto_id), -1)


@require_POST
def eliminar_producto(request, producto_id):
    return _delete_item_response(request, _legacy_item(request, producto_id))


@require_POST
def enviar_carrito_whatsapp(request):
    rate_limit = getattr(settings, "CHECKOUT_REQUESTS_PER_MINUTE", 10)
    rate_key = f"checkout-rate:{request.user.pk if request.user.is_authenticated else client_ip(request)}"
    if atomic_rate_hit(rate_key, 60) > rate_limit:
        message = "Demasiadas solicitudes de cotización seguidas. Espera un minuto."
        if _is_ajax(request):
            return _json_checkout_error(message, status=429, redirect_url=reverse("ver_carrito"))
        messages.warning(request, message)
        return redirect("ver_carrito")

    cart = get_cart_for_request(request)
    cart_items = list(cart.items.select_related("producto"))
    prefill_data = {
        "ocasion": request.POST.get("ocasion", "").strip()[:80],
        "para_quien": request.POST.get("para_quien", "").strip()[:120],
        "fecha_entrega": request.POST.get("fecha_entrega", "").strip()[:20],
        "mensaje_tarjeta": request.POST.get("mensaje_tarjeta", "").strip()[:500],
        "detalle_extra": request.POST.get("detalle_extra", "").strip()[:800],
    }
    request.session["checkout_prefill"] = prefill_data
    request.session.modified = True

    if not cart_items:
        message = "Aún no has guardado detalles para cotizar."
        if _is_ajax(request):
            return _json_checkout_error(message, redirect_url=reverse("ver_carrito"))
        messages.warning(request, message)
        return redirect("ver_carrito")

    form = CheckoutForm(request.POST)
    if not form.is_valid():
        if not prefill_data["para_quien"] and not prefill_data["fecha_entrega"]:
            message = "Completa para quién es y fecha de entrega antes de continuar."
        else:
            message = str(next(iter(form.errors.values()))[0])
        if _is_ajax(request):
            return _json_checkout_error(message, redirect_url=reverse("ver_carrito"))
        messages.warning(request, message)
        return redirect("ver_carrito")

    checkout_data = form.to_checkout_dict()
    delivery_date = form.cleaned_data["fecha_entrega"]
    reserve_on_quote = getattr(settings, "RESERVE_STOCK_ON_QUOTE", True)

    try:
        with transaction.atomic():
            locked_cart = Carrito.objects.select_for_update().get(pk=cart.pk)
            cart_items = list(locked_cart.items.select_related("producto"))
            if not cart_items:
                raise ValidationError("Aún no has guardado detalles para cotizar.")

            product_ids = {item.producto_id for item in cart_items}
            locked_products = {
                product.id: product
                for product in Producto.objects.select_for_update().filter(id__in=product_ids)
            }
            units_by_product = {}
            for item in cart_items:
                units_by_product[item.producto_id] = units_by_product.get(item.producto_id, 0) + item.cantidad
            for product_id, quantity in units_by_product.items():
                product = locked_products.get(product_id)
                if not product or not product.activo:
                    raise ValidationError("Uno de los productos ya no está disponible.")
                if quantity > product.stock:
                    raise ValidationError(
                        f"Solo hay {product.stock} unidades disponibles de {product.nombre}."
                    )

            total = sum(
                (locked_products[item.producto_id].precio * item.cantidad for item in cart_items),
                Decimal("0.00"),
            )
            order = Pedido.objects.create(
                total=total,
                usuario=request.user if request.user.is_authenticated else None,
                fecha_entrega=delivery_date,
                detalles_personalizacion=checkout_data,
            )
            order_items = []
            for item in cart_items:
                product = locked_products[item.producto_id]
                personalization = {
                    "texto_personalizado": item.texto_personalizado,
                    "color": item.color,
                    "variante": item.variante,
                    "fecha_entrega": item.fecha_entrega.isoformat() if item.fecha_entrega else "",
                    "mensaje_regalo": item.mensaje_regalo,
                    "imagen_cliente": item.imagen_cliente.url if item.imagen_cliente else "",
                    "opciones": item.opciones,
                }
                order_items.append(
                    PedidoItem(
                        pedido=order,
                        producto=product,
                        producto_nombre=product.nombre,
                        cantidad=item.cantidad,
                        precio=product.precio,
                        personalizacion=personalization,
                    )
                )
            PedidoItem.objects.bulk_create(order_items)

            if reserve_on_quote:
                products_to_update = []
                for product_id, quantity in units_by_product.items():
                    product = locked_products[product_id]
                    product.stock -= quantity
                    products_to_update.append(product)
                Producto.objects.bulk_update(products_to_update, ["stock"])
            clear_cart(request, locked_cart)
    except ValidationError as exc:
        message = exc.messages[0]
        if _is_ajax(request):
            return _json_checkout_error(message, redirect_url=reverse("ver_carrito"))
        messages.warning(request, message)
        return redirect("ver_carrito")

    request.session.pop("checkout_prefill", None)
    request.session.modified = True
    whatsapp_url = _build_whatsapp_url_for_order(order, checkout_data)
    if _is_ajax(request):
        return JsonResponse(
            {
                "ok": True,
                "level": "success",
                "message": "Abriendo WhatsApp con tu pedido...",
                "whatsapp_url": whatsapp_url,
                "cart_total": 0,
                "order_id": order.id,
            }
        )
    return redirect(whatsapp_url)

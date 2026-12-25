from django.core.exceptions import ValidationError
from django.db import transaction

from productos.models import Producto

from .models import Pedido


@transaction.atomic
def transition_order_status(pedido: Pedido, new_status: str, *, manage_stock: bool = True) -> Pedido:
    """Safely transition order status and reconcile stock when stock reservation is deferred."""
    valid_statuses = {choice for choice, _ in Pedido.ESTADOS}
    if new_status not in valid_statuses:
        raise ValidationError("Estado de pedido no válido.")

    locked = Pedido.objects.select_for_update().prefetch_related("items").get(pk=pedido.pk)
    old_status = locked.estado
    if old_status == new_status:
        return locked

    if manage_stock:
        product_quantities: dict[int, int] = {}
        for item in locked.items.all():
            if item.producto_id:
                product_quantities[item.producto_id] = (
                    product_quantities.get(item.producto_id, 0) + item.cantidad
                )

        if product_quantities:
            products = {
                p.pk: p
                for p in Producto.objects.select_for_update().filter(pk__in=product_quantities)
            }
            active_states = {"confirmado", "enviado", "entregado"}

            if old_status == "pendiente" and new_status in active_states:
                for pid, qty in product_quantities.items():
                    product = products.get(pid)
                    if not product:
                        continue
                    if product.stock < qty:
                        raise ValidationError(
                            f"Stock insuficiente para {product.nombre} (disponible: {product.stock})."
                        )
                    product.stock -= qty
                Producto.objects.bulk_update(list(products.values()), ["stock"])
            elif old_status in active_states and new_status == "cancelado":
                for pid, qty in product_quantities.items():
                    product = products.get(pid)
                    if product:
                        product.stock += qty
                Producto.objects.bulk_update(list(products.values()), ["stock"])

    locked.estado = new_status
    locked.save(update_fields=["estado"])
    return locked

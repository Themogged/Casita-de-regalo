from decimal import Decimal

from django.conf import settings
from django.db import models


class Pedido(models.Model):
    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        CONFIRMADO = "confirmado", "Confirmado"
        ENVIADO = "enviado", "Enviado"
        ENTREGADO = "entregado", "Entregado"
        CANCELADO = "cancelado", "Cancelado"

    ESTADOS = Estado.choices

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="pedidos",
        blank=True,
        null=True,
    )
    fecha = models.DateTimeField(auto_now_add=True)
    fecha_entrega = models.DateField(blank=True, null=True)
    total = models.DecimalField(max_digits=12, decimal_places=2)
    detalles_personalizacion = models.JSONField(default=dict, blank=True)
    estado = models.CharField(
        max_length=20,
        choices=Estado.choices,
        default=Estado.PENDIENTE,
    )

    class Meta:
        ordering = ["-fecha"]
        indexes = [
            models.Index(fields=["estado", "fecha"]),
        ]

    def __str__(self):
        return f"Pedido #{self.id} - ${self.total}"


class PedidoItem(models.Model):
    pedido = models.ForeignKey(Pedido, on_delete=models.CASCADE, related_name="items")
    producto = models.ForeignKey(
        "productos.Producto",
        on_delete=models.SET_NULL,
        related_name="pedido_items",
        blank=True,
        null=True,
    )
    producto_nombre = models.CharField(max_length=200)
    cantidad = models.PositiveIntegerField()
    precio = models.DecimalField(max_digits=10, decimal_places=2)
    personalizacion = models.JSONField(default=dict, blank=True)

    def subtotal(self):
        cantidad = self.cantidad or 0
        precio = self.precio if self.precio is not None else Decimal("0")
        return cantidad * precio

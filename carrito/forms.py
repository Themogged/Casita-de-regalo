from django import forms
from django.utils import timezone


class CheckoutForm(forms.Form):
    ocasion = forms.CharField(required=False, max_length=80)
    para_quien = forms.CharField(
        required=True,
        max_length=120,
        error_messages={"required": "Completa para quién es antes de continuar."},
    )
    fecha_entrega = forms.DateField(
        required=True,
        input_formats=["%Y-%m-%d"],
        error_messages={
            "required": "Completa fecha de entrega antes de continuar.",
            "invalid": "Selecciona una fecha de entrega válida.",
        },
    )
    mensaje_tarjeta = forms.CharField(required=False, max_length=500)
    detalle_extra = forms.CharField(required=False, max_length=800)

    def clean_fecha_entrega(self):
        value = self.cleaned_data["fecha_entrega"]
        if value < timezone.localdate():
            raise forms.ValidationError("La fecha de entrega no puede estar en el pasado.")
        return value

    def to_checkout_dict(self):
        return {
            "ocasion": self.cleaned_data.get("ocasion", "").strip(),
            "para_quien": self.cleaned_data.get("para_quien", "").strip(),
            "fecha_entrega": self.cleaned_data["fecha_entrega"].isoformat(),
            "mensaje_tarjeta": self.cleaned_data.get("mensaje_tarjeta", "").strip(),
            "detalle_extra": self.cleaned_data.get("detalle_extra", "").strip(),
        }

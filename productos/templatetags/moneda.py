from django import template

from tienda_regalos.formatting import format_cop


register = template.Library()


@register.filter
def cop(value):
    return format_cop(value)

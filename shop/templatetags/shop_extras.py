from decimal import Decimal, InvalidOperation

from django import template

register = template.Library()


@register.filter
def money(value) -> str:
    """Форматирует сумму в рублях: 119990 -> «119 990 ₽»."""
    try:
        amount = Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        return value

    if amount == amount.to_integral_value():
        text = f"{amount:,.0f}"
    else:
        text = f"{amount:,.2f}"
    return text.replace(",", " ").replace(".", ",") + " ₽"


@register.filter
def ru_plural(number, forms: str) -> str:
    """Выбирает форму слова: «1 товар», «2 товара», «5 товаров».

    forms — строка через запятую: "товар,товара,товаров".
    """
    try:
        number = abs(int(number))
    except (TypeError, ValueError):
        return ""

    one, few, many = [part.strip() for part in forms.split(",")]
    if number % 10 == 1 and number % 100 != 11:
        return one
    if 2 <= number % 10 <= 4 and not 12 <= number % 100 <= 14:
        return few
    return many


@register.filter
def initials(value: str) -> str:
    parts = [part for part in str(value).split() if part]
    return "".join(part[0].upper() for part in parts[:2]) or "NX"

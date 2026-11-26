from django.db.models import Sum

from .models import CartItem, Category


def storefront(request):
    """Общие данные для шапки: категории и счётчик корзины."""
    if request.path.startswith("/admin/"):
        return {}

    cart_items_count = 0
    if request.user.is_authenticated:
        cart_items_count = (
            CartItem.objects.filter(cart__user=request.user).aggregate(
                total=Sum("quantity")
            )["total"]
            or 0
        )

    return {
        "nav_categories": Category.objects.filter(is_active=True).order_by(
            "sort_order", "name"
        ),
        "cart_items_count": cart_items_count,
    }

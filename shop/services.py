"""Бизнес-логика магазина: корзина, расчёт доставки, оформление и отмена заказа.

Вся логика изменения остатков и сумм сосредоточена здесь, чтобы вьюхи
оставались тонкими, а правила нельзя было обойти через разные страницы.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import F

from .models import Cart, CartItem, Order, OrderItem, Product, generate_order_number

# Условия доставки. Стоимость всегда пересчитывается на сервере.
FREE_DELIVERY_FROM = Decimal("50000")
COURIER_PRICE = Decimal("490")


class ShopError(Exception):
    """Ошибка бизнес-правила, которую можно показать пользователю."""


class EmptyCartError(ShopError):
    pass


class StockError(ShopError):
    pass


def parse_decimal(value) -> Decimal | None:
    """Аккуратно приводит строку из GET/POST к Decimal."""
    if value in (None, ""):
        return None
    try:
        return Decimal(str(value).replace(",", ".").replace(" ", ""))
    except (InvalidOperation, ValueError):
        return None


# ---------------------------------------------------------------------------
# Корзина
# ---------------------------------------------------------------------------


def get_user_cart(user) -> Cart | None:
    return Cart.objects.filter(user=user).first()


def get_or_create_cart(user) -> Cart:
    cart, _ = Cart.objects.get_or_create(user=user)
    return cart


def cart_contents(cart: Cart | None) -> list[CartItem]:
    if cart is None:
        return []
    return list(cart.items.select_related("product", "product__category"))


def cart_items_total(items: list[CartItem]) -> Decimal:
    return sum((item.product.price * item.quantity for item in items), Decimal("0"))


@transaction.atomic
def add_to_cart(user, product_id: int, quantity: int = 1) -> tuple[CartItem, str | None]:
    """Добавляет товар, не превышая складской остаток.

    Возвращает позицию и необязательное предупреждение, если количество
    пришлось ограничить остатком.
    """
    try:
        quantity = int(quantity)
    except (TypeError, ValueError):
        raise ShopError("Некорректное количество товара.")

    if quantity < 1:
        raise ShopError("Количество должно быть не меньше 1.")

    product = (
        Product.objects.select_for_update()
        .select_related("category")
        .filter(pk=product_id)
        .first()
    )
    if product is None or not product.is_active or not product.category.is_active:
        raise ShopError("Товар недоступен для покупки.")

    if product.stock < 1:
        raise StockError("Товара нет в наличии.")

    cart = get_or_create_cart(user)
    item = CartItem.objects.filter(cart=cart, product=product).first()
    current_quantity = item.quantity if item else 0

    if current_quantity >= product.stock:
        raise StockError(f"В корзине уже максимум: {product.stock} шт.")

    new_quantity = min(current_quantity + quantity, product.stock)
    warning = None
    if new_quantity < current_quantity + quantity:
        warning = f"Добавлено доступное количество: {product.stock} шт."

    if item:
        item.quantity = new_quantity
        item.save(update_fields=("quantity", "updated_at"))
    else:
        item = CartItem.objects.create(
            cart=cart, product=product, quantity=new_quantity
        )
    return item, warning


@transaction.atomic
def update_cart_item(
    user, item_id: int, quantity: int
) -> tuple[CartItem | None, str | None]:
    """Меняет количество. Ноль и меньше — удаляет позицию."""
    try:
        quantity = int(quantity)
    except (TypeError, ValueError):
        raise ShopError("Некорректное количество товара.")

    item = (
        CartItem.objects.select_for_update()
        .select_related("product")
        .filter(cart__user=user, pk=item_id)
        .first()
    )
    if item is None:
        raise ShopError("Позиция не найдена в вашей корзине.")

    if quantity <= 0:
        item.delete()
        return None, "Товар удалён из корзины."

    product = Product.objects.select_for_update().get(pk=item.product_id)
    if not product.is_active or product.stock < 1:
        item.delete()
        return None, "Товар закончился и был удалён из корзины."

    warning = None
    if quantity > product.stock:
        quantity = product.stock
        warning = f"Доступно только {product.stock} шт."

    item.quantity = quantity
    item.save(update_fields=("quantity", "updated_at"))
    return item, warning


def remove_cart_item(user, item_id: int) -> bool:
    deleted, _ = CartItem.objects.filter(cart__user=user, pk=item_id).delete()
    return bool(deleted)


# ---------------------------------------------------------------------------
# Доставка и заказы
# ---------------------------------------------------------------------------


def delivery_price(method: str, items_total: Decimal) -> Decimal:
    if method == Order.DeliveryMethod.PICKUP:
        return Decimal("0")
    if items_total >= FREE_DELIVERY_FROM:
        return Decimal("0")
    return COURIER_PRICE


def delivery_options(items_total: Decimal) -> list[dict]:
    """Варианты доставки для формы оформления заказа."""
    courier_price = delivery_price(Order.DeliveryMethod.COURIER, items_total)
    return [
        {
            "value": Order.DeliveryMethod.COURIER,
            "label": "Курьером",
            "description": "Доставка по городу на следующий день",
            "price": courier_price,
            "price_label": "Бесплатно" if courier_price == 0 else f"{courier_price} ₽",
        },
        {
            "value": Order.DeliveryMethod.PICKUP,
            "label": "Самовывоз",
            "description": "Заберите в пункте выдачи на Ленина, 12",
            "price": Decimal("0"),
            "price_label": "Бесплатно",
        },
    ]


@transaction.atomic
def create_order(user, data: dict) -> Order:
    """Создаёт заказ: проверяет остатки, фиксирует цены, списывает товар.

    Всё выполняется в одной транзакции: либо заказ создан полностью, либо
    не изменено ничего.
    """
    cart = Cart.objects.filter(user=user).first()
    items = cart_contents(cart)
    if not items:
        raise EmptyCartError("Корзина пуста — нечего оформлять.")

    product_ids = [item.product_id for item in items]
    locked_products = {
        product.pk: product
        for product in Product.objects.select_for_update()
        .filter(pk__in=product_ids)
        .select_related("category")
    }

    for item in items:
        product = locked_products.get(item.product_id)
        if product is None or not product.is_active or not product.category.is_active:
            raise StockError(
                f"Товар «{item.product.name}» снят с продажи. Удалите его из корзины."
            )
        if product.stock < item.quantity:
            raise StockError(
                f"«{product.name}»: в наличии только {product.stock} шт. "
                "Измените количество в корзине."
            )

    items_total = sum(
        (locked_products[item.product_id].price * item.quantity for item in items),
        Decimal("0"),
    )
    method = data["delivery_method"]
    shipping = delivery_price(method, items_total)
    order_number = _unique_order_number()

    order = Order.objects.create(
        user=user,
        order_number=order_number,
        full_name=data["full_name"],
        email=data["email"],
        phone=data["phone"],
        delivery_method=method,
        delivery_address=data.get("delivery_address", ""),
        comment=data.get("comment", ""),
        items_total=items_total,
        delivery_price=shipping,
        total_price=items_total + shipping,
    )

    for item in items:
        product = locked_products[item.product_id]
        OrderItem.objects.create(
            order=order,
            product=product,
            product_name=product.name,
            price=product.price,
            quantity=item.quantity,
            subtotal=product.price * item.quantity,
        )
        # Атомарное списание остатка на уровне БД.
        Product.objects.filter(pk=product.pk).update(
            stock=F("stock") - item.quantity
        )

    cart.items.all().delete()
    return order


def _unique_order_number() -> str:
    for _ in range(5):
        number = generate_order_number()
        if not Order.objects.filter(order_number=number).exists():
            return number
    raise ShopError("Не удалось сформировать номер заказа, попробуйте ещё раз.")


def restock_order(order: Order) -> bool:
    """Возвращает товары заказа на склад ровно один раз."""
    if order.stock_returned:
        return False
    for item in order.items.all():
        if item.product_id:
            Product.objects.filter(pk=item.product_id).update(
                stock=F("stock") + item.quantity
            )
    order.stock_returned = True
    order.save(update_fields=("stock_returned", "updated_at"))
    return True


@transaction.atomic
def cancel_order(order: Order, *, by_staff: bool = False) -> Order:
    locked = Order.objects.select_for_update().get(pk=order.pk)

    if locked.status == Order.Status.CANCELLED:
        raise ShopError("Заказ уже отменён.")
    if locked.status == Order.Status.COMPLETED:
        raise ShopError("Завершённый заказ нельзя отменить.")
    if locked.status == Order.Status.SHIPPED and not by_staff:
        raise ShopError(
            "Заказ уже передан в доставку. Для отмены свяжитесь с поддержкой."
        )

    restock_order(locked)
    locked.status = Order.Status.CANCELLED
    locked.save(update_fields=("status", "updated_at"))
    return locked

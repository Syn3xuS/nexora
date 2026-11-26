"""Модели интернет-магазина NEXORA.

Схема целиком повторяет ER-диаграмму из фигмы, и да, я писал комменты не иишкой :)

User 1:1 Cart, User 1:N Order, Category 1:N Product,
Cart 1:N CartItem, Product 1:N CartItem, Order 1:N OrderItem,
Product 1:N OrderItem.
"""
from __future__ import annotations

import secrets
from decimal import Decimal

from django.conf import settings
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.db.models import Sum
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify


# ---------------------------------------------------------------------------
# Пользователи
# ---------------------------------------------------------------------------


class UserManager(BaseUserManager):
    """Менеджер пользователей, у которых логином является email."""

    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError("Email обязателен для создания пользователя")
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if extra_fields.get("is_staff") is not True:
            raise ValueError("Суперпользователь должен иметь is_staff=True")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Суперпользователь должен иметь is_superuser=True")
        return self._create_user(email, password, **extra_fields)


class User(AbstractUser):
    """Покупатель магазина. Аутентификация выполняется по email."""

    username = None
    email = models.EmailField("email", unique=True)
    phone = models.CharField("телефон", max_length=20, blank=True)
    address = models.CharField("адрес доставки", max_length=255, blank=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    class Meta:
        verbose_name = "пользователь"
        verbose_name_plural = "пользователи"
        ordering = ("-date_joined",)

    def __str__(self):
        return self.email

    @property
    def display_name(self):
        full_name = f"{self.first_name} {self.last_name}".strip()
        return full_name or self.email.split("@")[0]


# ---------------------------------------------------------------------------
# Каталог
# ---------------------------------------------------------------------------


class Category(models.Model):
    name = models.CharField("название", max_length=100, unique=True)
    slug = models.SlugField("slug", max_length=120, unique=True)
    description = models.TextField("описание", blank=True)
    image = models.ImageField("изображение", upload_to="categories/", blank=True)
    is_active = models.BooleanField("активна", default=True)
    sort_order = models.PositiveSmallIntegerField("порядок вывода", default=0)
    created_at = models.DateTimeField("создана", auto_now_add=True)

    class Meta:
        verbose_name = "категория"
        verbose_name_plural = "категории"
        ordering = ("sort_order", "name")

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return f"{reverse('shop:catalog')}?category={self.slug}"

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name, allow_unicode=False)
        super().save(*args, **kwargs)


class Product(models.Model):
    category = models.ForeignKey(
        Category,
        verbose_name="категория",
        on_delete=models.PROTECT,
        related_name="products",
    )
    name = models.CharField("название", max_length=200)
    # SQLite не умеет регистронезависимый LIKE по кириллице, поэтому храним
    # приведённое к нижнему регистру название и ищем по нему.
    search_name = models.CharField(
        "поисковый индекс", max_length=200, editable=False, default=""
    )
    slug = models.SlugField("slug", max_length=220, unique=True)
    description = models.TextField("описание", blank=True)
    # Деньги храним только в DecimalField: FloatField даёт ошибки округления.
    price = models.DecimalField("цена", max_digits=10, decimal_places=2)
    old_price = models.DecimalField(
        "цена до скидки", max_digits=10, decimal_places=2, null=True, blank=True
    )
    stock = models.PositiveIntegerField("остаток на складе", default=0)
    image = models.ImageField("изображение", upload_to="products/", blank=True)
    is_active = models.BooleanField("активен", default=True)
    is_featured = models.BooleanField("популярный", default=False)
    created_at = models.DateTimeField("создан", auto_now_add=True)
    updated_at = models.DateTimeField("обновлён", auto_now=True)

    class Meta:
        verbose_name = "товар"
        verbose_name_plural = "товары"
        ordering = ("-created_at", "-id")
        indexes = [
            models.Index(fields=["is_active", "price"]),
            models.Index(fields=["category", "is_active"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(price__gte=0),
                name="product_price_non_negative",
            ),
            models.CheckConstraint(
                condition=models.Q(old_price__isnull=True)
                | models.Q(old_price__gt=models.F("price")),
                name="product_old_price_greater",
            ),
        ]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("shop:product", kwargs={"slug": self.slug})

    @property
    def in_stock(self):
        return self.stock > 0

    @property
    def is_on_sale(self):
        return self.old_price is not None and self.old_price > self.price

    @property
    def discount_percent(self):
        if not self.is_on_sale:
            return 0
        return round((self.old_price - self.price) / self.old_price * 100)

    @property
    def discount_amount(self):
        if not self.is_on_sale:
            return Decimal("0")
        return self.old_price - self.price

    @property
    def stock_label(self):
        if self.stock == 0:
            return "Нет в наличии"
        if self.stock <= 3:
            return f"Осталось {self.stock} шт."
        return "В наличии"

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name, allow_unicode=False)
        self.search_name = self.name.lower()
        super().save(*args, **kwargs)


# ---------------------------------------------------------------------------
# Корзина
# ---------------------------------------------------------------------------


class Cart(models.Model):
    """Активная корзина. Один пользователь — одна корзина."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        verbose_name="пользователь",
        on_delete=models.CASCADE,
        related_name="cart",
    )
    created_at = models.DateTimeField("создана", auto_now_add=True)
    updated_at = models.DateTimeField("обновлена", auto_now=True)

    class Meta:
        verbose_name = "корзина"
        verbose_name_plural = "корзины"

    def __str__(self):
        return f"Корзина {self.user}"

    @property
    def total_quantity(self):
        return self.items.aggregate(total=Sum("quantity"))["total"] or 0

    @property
    def total_price(self):
        return sum((item.subtotal for item in self.items.all()), Decimal("0"))

    @property
    def is_empty(self):
        return not self.items.exists()


class CartItem(models.Model):
    cart = models.ForeignKey(
        Cart, verbose_name="корзина", on_delete=models.CASCADE, related_name="items"
    )
    product = models.ForeignKey(
        "shop.Product",
        verbose_name="товар",
        on_delete=models.PROTECT,
        related_name="cart_items",
    )
    quantity = models.PositiveIntegerField("количество", default=1)
    created_at = models.DateTimeField("добавлен", auto_now_add=True)
    updated_at = models.DateTimeField("обновлён", auto_now=True)

    class Meta:
        verbose_name = "позиция корзины"
        verbose_name_plural = "позиции корзины"
        ordering = ("created_at", "id")
        constraints = [
            models.UniqueConstraint(
                fields=("cart", "product"), name="unique_cart_product"
            ),
            models.CheckConstraint(
                condition=models.Q(quantity__gte=1),
                name="cart_item_quantity_positive",
            ),
        ]

    def __str__(self):
        return f"{self.product} × {self.quantity}"

    @property
    def subtotal(self):
        return self.product.price * self.quantity

    @property
    def exceeds_stock(self):
        return self.quantity > self.product.stock


# ---------------------------------------------------------------------------
# Заказы
# ---------------------------------------------------------------------------


def generate_order_number() -> str:
    """Человекочитаемый номер заказа: NX-20261124-A1B2C3."""
    stamp = timezone.localdate().strftime("%Y%m%d")
    return f"NX-{stamp}-{secrets.token_hex(3).upper()}"


class Order(models.Model):
    class Status(models.TextChoices):
        NEW = "new", "Новый"
        PROCESSING = "processing", "Обрабатывается"
        SHIPPED = "shipped", "Отправлен"
        COMPLETED = "completed", "Завершён"
        CANCELLED = "cancelled", "Отменён"

    class DeliveryMethod(models.TextChoices):
        COURIER = "courier", "Курьером"
        PICKUP = "pickup", "Самовывоз"

    STATUS_CSS = {
        Status.NEW: "badge--info",
        Status.PROCESSING: "badge--warning",
        Status.SHIPPED: "badge--accent",
        Status.COMPLETED: "badge--success",
        Status.CANCELLED: "badge--muted",
    }

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="покупатель",
        on_delete=models.PROTECT,
        related_name="orders",
    )
    order_number = models.CharField(
        "номер заказа", max_length=24, unique=True, default=generate_order_number
    )
    status = models.CharField(
        "статус", max_length=20, choices=Status.choices, default=Status.NEW, db_index=True
    )
    full_name = models.CharField("имя получателя", max_length=150)
    email = models.EmailField("email")
    phone = models.CharField("телефон", max_length=20)
    delivery_method = models.CharField(
        "способ доставки",
        max_length=20,
        choices=DeliveryMethod.choices,
        default=DeliveryMethod.COURIER,
    )
    delivery_address = models.CharField("адрес доставки", max_length=255, blank=True)
    comment = models.TextField("комментарий", blank=True)
    items_total = models.DecimalField(
        "стоимость товаров", max_digits=10, decimal_places=2, default=0
    )
    delivery_price = models.DecimalField(
        "стоимость доставки", max_digits=10, decimal_places=2, default=0
    )
    total_price = models.DecimalField(
        "итоговая сумма", max_digits=10, decimal_places=2, default=0
    )
    stock_returned = models.BooleanField(
        "остатки возвращены на склад", default=False, editable=False
    )
    created_at = models.DateTimeField("оформлен", auto_now_add=True)
    updated_at = models.DateTimeField("обновлён", auto_now=True)

    class Meta:
        verbose_name = "заказ"
        verbose_name_plural = "заказы"
        ordering = ("-created_at",)
        constraints = [
            models.CheckConstraint(
                condition=models.Q(total_price__gte=0),
                name="order_total_non_negative",
            )
        ]

    def __str__(self):
        return self.order_number

    def get_absolute_url(self):
        return reverse("shop:order_detail", kwargs={"order_number": self.order_number})

    @property
    def can_be_cancelled(self):
        return self.status in {self.Status.NEW, self.Status.PROCESSING}

    @property
    def status_css(self):
        return self.STATUS_CSS.get(self.status, "badge--muted")

    @property
    def total_quantity(self):
        return self.items.aggregate(total=Sum("quantity"))["total"] or 0


class OrderItem(models.Model):
    order = models.ForeignKey(
        Order, verbose_name="заказ", on_delete=models.CASCADE, related_name="items"
    )
    # Товар может быть удалён из каталога, но история заказа должна остаться.
    product = models.ForeignKey(
        "shop.Product",
        verbose_name="товар",
        on_delete=models.SET_NULL,
        related_name="order_items",
        null=True,
        blank=True,
    )
    product_name = models.CharField("название на момент заказа", max_length=200)
    price = models.DecimalField("цена на момент заказа", max_digits=10, decimal_places=2)
    quantity = models.PositiveIntegerField("количество")
    subtotal = models.DecimalField("стоимость позиции", max_digits=10, decimal_places=2)

    class Meta:
        verbose_name = "позиция заказа"
        verbose_name_plural = "позиции заказа"
        ordering = ("id",)
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gte=1),
                name="order_item_quantity_positive",
            )
        ]

    def __str__(self):
        return f"{self.product_name} × {self.quantity}"

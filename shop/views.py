from __future__ import annotations

from decimal import Decimal

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LoginView, LogoutView
from django.db.models import Count, F, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from django.views.generic import DetailView, FormView, ListView, TemplateView, UpdateView

from .forms import CheckoutForm, EmailAuthenticationForm, ProfileForm, RegisterForm
from .models import Category, Order, Product
from .services import (
    COURIER_PRICE,
    FREE_DELIVERY_FROM,
    EmptyCartError,
    ShopError,
    add_to_cart,
    cancel_order,
    cart_contents,
    cart_items_total,
    create_order,
    delivery_options,
    delivery_price,
    get_user_cart,
    remove_cart_item,
    update_cart_item,
)

SORT_OPTIONS = [
    ("new", "Сначала новые"),
    ("price_asc", "Сначала дешёвые"),
    ("price_desc", "Сначала дорогие"),
    ("name_asc", "По названию: А–Я"),
    ("name_desc", "По названию: Я–А"),
]

SORT_MAP = {
    "new": ("-created_at", "-id"),
    "price_asc": ("price", "id"),
    "price_desc": ("-price", "id"),
    "name_asc": ("name", "id"),
    "name_desc": ("-name", "id"),
}

PAGE_SIZE = 12


def _safe_redirect(request, url: str, fallback: str):
    if url and url_has_allowed_host_and_scheme(
        url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return redirect(url)
    return redirect(fallback)


# ---------------------------------------------------------------------------
# Главная страница
# ---------------------------------------------------------------------------


class HomeView(TemplateView):
    template_name = "shop/home.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        available = Product.objects.filter(
            is_active=True, category__is_active=True
        ).select_related("category")

        context["categories"] = (
            Category.objects.filter(is_active=True)
            .annotate(
                product_count=Count(
                    "products", filter=Q(products__is_active=True)
                )
            )
            .order_by("sort_order", "name")
        )
        context["featured_products"] = available.filter(is_featured=True).order_by(
            "-created_at"
        )[:8]
        context["new_products"] = available.order_by("-created_at")[:4]
        context["sale_products"] = available.filter(
            old_price__isnull=False, old_price__gt=F("price")
        ).order_by("-created_at")[:4]
        context["products_count"] = available.count()
        return context


# ---------------------------------------------------------------------------
# Каталог и товар
# ---------------------------------------------------------------------------


class CatalogView(ListView):
    template_name = "shop/catalog.html"
    context_object_name = "products"
    paginate_by = PAGE_SIZE

    def get_queryset(self):
        queryset = Product.objects.filter(
            is_active=True, category__is_active=True
        ).select_related("category")

        self.query = self.request.GET.get("q", "").strip()
        self.category_slug = self.request.GET.get("category", "").strip()
        self.price_min_raw = self.request.GET.get("price_min", "").strip()
        self.price_max_raw = self.request.GET.get("price_max", "").strip()
        self.sort = self.request.GET.get("sort", "new").strip()
        self.sale_only = self.request.GET.get("sale") == "1"

        if self.query:
            # Ищем по заранее нормализованному названию: SQLite корректно
            # приводит регистр только для латиницы.
            queryset = queryset.filter(search_name__contains=self.query.lower())

        if self.sale_only:
            queryset = queryset.filter(
                old_price__isnull=False, old_price__gt=F("price")
            )

        self.selected_category = None
        if self.category_slug:
            self.selected_category = Category.objects.filter(
                slug=self.category_slug, is_active=True
            ).first()
            if self.selected_category:
                queryset = queryset.filter(category=self.selected_category)

        self.price_min = self._parse_price(self.price_min_raw)
        self.price_max = self._parse_price(self.price_max_raw)
        if self.price_min is not None:
            queryset = queryset.filter(price__gte=self.price_min)
        if self.price_max is not None:
            queryset = queryset.filter(price__lte=self.price_max)

        if self.sort not in SORT_MAP:
            self.sort = "new"
        return queryset.order_by(*SORT_MAP[self.sort])

    @staticmethod
    def _parse_price(raw: str) -> Decimal | None:
        if not raw:
            return None
        try:
            return Decimal(raw.replace(",", ".").replace(" ", ""))
        except Exception:
            return None

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["categories"] = (
            Category.objects.filter(is_active=True)
            .annotate(
                product_count=Count(
                    "products", filter=Q(products__is_active=True)
                )
            )
            .order_by("sort_order", "name")
        )
        context["sort_options"] = SORT_OPTIONS
        context["active_sort"] = self.sort
        context["query"] = self.query
        context["selected_category"] = self.selected_category
        context["price_min"] = self.price_min_raw
        context["price_max"] = self.price_max_raw
        context["sale_only"] = self.sale_only
        context["has_filters"] = any(
            [
                self.query,
                self.selected_category,
                self.price_min is not None,
                self.price_max is not None,
                self.sale_only,
            ]
        )
        context["total_found"] = context["paginator"].count if context.get("paginator") else 0
        return context


class ProductDetailView(DetailView):
    model = Product
    template_name = "shop/product_detail.html"
    context_object_name = "product"

    def get_queryset(self):
        return Product.objects.filter(
            is_active=True, category__is_active=True
        ).select_related("category")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        product = self.object
        context["related_products"] = (
            Product.objects.filter(
                category=product.category,
                is_active=True,
                category__is_active=True,
            )
            .exclude(pk=product.pk)
            .select_related("category")[:4]
        )
        context["in_cart_quantity"] = 0
        if self.request.user.is_authenticated:
            cart = get_user_cart(self.request.user)
            if cart:
                item = cart.items.filter(product=product).first()
                context["in_cart_quantity"] = item.quantity if item else 0
        return context


# ---------------------------------------------------------------------------
# Корзина
# ---------------------------------------------------------------------------


class CartView(LoginRequiredMixin, TemplateView):
    template_name = "shop/cart.html"

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            messages.info(request, "Войдите в аккаунт, чтобы увидеть корзину.")
            return redirect(f"{reverse('shop:login')}?next={reverse('shop:cart')}")
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        cart = get_user_cart(self.request.user)
        items = cart_contents(cart)
        items_total = cart_items_total(items)
        context.update(
            {
                "cart": cart,
                "items": items,
                "items_total": items_total,
                "free_delivery_from": FREE_DELIVERY_FROM,
                "courier_price": COURIER_PRICE,
                "free_delivery_gap": max(FREE_DELIVERY_FROM - items_total, Decimal("0")),
            }
        )
        return context


@require_POST
@login_required
def cart_add(request, product_id: int):
    product = get_object_or_404(Product, pk=product_id)
    next_url = request.POST.get("next") or product.get_absolute_url()

    try:
        item, warning = add_to_cart(
            request.user, product.pk, request.POST.get("quantity", 1)
        )
    except ShopError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, f"«{item.product.name}» добавлен в корзину.")
        if warning:
            messages.warning(request, warning)

    return _safe_redirect(request, next_url, product.get_absolute_url())


@require_POST
@login_required
def cart_update(request, item_id: int):
    try:
        item, warning = update_cart_item(
            request.user, item_id, request.POST.get("quantity", 1)
        )
    except ShopError as error:
        messages.error(request, str(error))
    else:
        if item is None:
            messages.warning(request, warning or "Позиция удалена.")
        elif warning:
            messages.warning(request, warning)
        else:
            messages.success(request, "Количество обновлено.")

    return _safe_redirect(request, request.POST.get("next"), "shop:cart")


@require_POST
@login_required
def cart_remove(request, item_id: int):
    if remove_cart_item(request.user, item_id):
        messages.success(request, "Товар удалён из корзины.")
    else:
        messages.error(request, "Позиция не найдена.")
    return _safe_redirect(request, request.POST.get("next"), "shop:cart")


# ---------------------------------------------------------------------------
# Оформление и заказы
# ---------------------------------------------------------------------------


class CheckoutView(LoginRequiredMixin, FormView):
    template_name = "shop/checkout.html"
    form_class = CheckoutForm

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect(f"{reverse('shop:login')}?next={reverse('shop:checkout')}")
        if not cart_contents(get_user_cart(request.user)):
            messages.info(request, "Корзина пуста — сначала добавьте товары.")
            return redirect("shop:cart")
        return super().dispatch(request, *args, **kwargs)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        items = cart_contents(get_user_cart(self.request.user))
        items_total = cart_items_total(items)
        method = self.request.POST.get("delivery_method") if self.request.method == "POST" else None
        if method not in dict(Order.DeliveryMethod.choices):
            method = Order.DeliveryMethod.COURIER
        shipping = delivery_price(method, items_total)

        context.update(
            {
                "items": items,
                "items_total": items_total,
                "delivery_options": delivery_options(items_total),
                "shipping": shipping,
                "grand_total": items_total + shipping,
                "free_delivery_from": FREE_DELIVERY_FROM,
                "courier_price": COURIER_PRICE,
            }
        )
        return context

    def form_valid(self, form):
        try:
            order = create_order(self.request.user, form.cleaned_data)
        except (EmptyCartError, ShopError) as error:
            form.add_error(None, str(error))
            return self.form_invalid(form)

        # Сохраняем контакты, чтобы в следующий раз не вводить их заново.
        user = self.request.user
        user.phone = form.cleaned_data["phone"]
        if form.cleaned_data["delivery_method"] == Order.DeliveryMethod.COURIER:
            user.address = form.cleaned_data["delivery_address"]
        user.save(update_fields=("phone", "address"))

        messages.success(
            self.request, f"Заказ {order.order_number} оформлен. Спасибо за покупку!"
        )
        return redirect("shop:order_success", order_number=order.order_number)


class OrderSuccessView(LoginRequiredMixin, DetailView):
    model = Order
    template_name = "shop/order_success.html"
    context_object_name = "order"
    slug_field = "order_number"
    slug_url_kwarg = "order_number"

    def get_queryset(self):
        return Order.objects.filter(user=self.request.user).prefetch_related("items")


class OrderListView(LoginRequiredMixin, ListView):
    template_name = "shop/order_list.html"
    context_object_name = "orders"
    paginate_by = 10

    def get_queryset(self):
        return (
            Order.objects.filter(user=self.request.user)
            .prefetch_related("items")
            .order_by("-created_at")
        )


class OrderDetailView(LoginRequiredMixin, DetailView):
    model = Order
    template_name = "shop/order_detail.html"
    context_object_name = "order"
    slug_field = "order_number"
    slug_url_kwarg = "order_number"

    def get_queryset(self):
        return Order.objects.filter(user=self.request.user).prefetch_related(
            "items"
        )


@require_POST
@login_required
def order_cancel(request, order_number: str):
    order = get_object_or_404(Order, order_number=order_number, user=request.user)
    try:
        cancel_order(order)
    except ShopError as error:
        messages.error(request, str(error))
    else:
        messages.success(
            request, "Заказ отменён. Товары возвращены на склад."
        )
    return redirect("shop:order_detail", order_number=order_number)


class OrderSuccessRedirectView(LoginRequiredMixin, TemplateView):
    """Резервный маршрут /order/success/ без номера."""

    def get(self, request, *args, **kwargs):
        last_order = (
            Order.objects.filter(user=request.user).order_by("-created_at").first()
            if request.user.is_authenticated
            else None
        )
        if last_order:
            return redirect(
                "shop:order_success", order_number=last_order.order_number
            )
        messages.info(request, "У вас пока нет заказов.")
        return redirect("shop:home")


# ---------------------------------------------------------------------------
# Аккаунт
# ---------------------------------------------------------------------------


class RegisterView(FormView):
    template_name = "shop/register.html"
    form_class = RegisterForm
    success_url = reverse_lazy("shop:account")

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("shop:account")
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        user = form.save()
        login(self.request, user)
        messages.success(
            self.request, f"Добро пожаловать в NEXORA, {user.display_name}!"
        )
        return super().form_valid(form)


class ShopLoginView(LoginView):
    template_name = "shop/login.html"
    authentication_form = EmailAuthenticationForm
    redirect_authenticated_user = True

    def form_valid(self, form):
        messages.success(
            self.request, f"С возвращением, {form.get_user().display_name}!"
        )
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["next"] = self.request.GET.get("next", "")
        return context


class ShopLogoutView(LogoutView):
    def post(self, request, *args, **kwargs):
        messages.info(request, "Вы вышли из аккаунта.")
        return super().post(request, *args, **kwargs)


class AccountView(UpdateView):
    template_name = "shop/account.html"
    form_class = ProfileForm
    context_object_name = "profile_user"

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect(f"{reverse('shop:login')}?next={reverse('shop:account')}")
        return super().dispatch(request, *args, **kwargs)

    def get_object(self, queryset=None):
        return self.request.user

    def get_success_url(self):
        return reverse("shop:account")

    def form_valid(self, form):
        messages.success(self.request, "Профиль обновлён.")
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        orders = Order.objects.filter(user=self.request.user)
        context["recent_orders"] = orders.prefetch_related("items")[:3]
        context["orders_count"] = orders.count()
        context["orders_total"] = (
            orders.exclude(status=Order.Status.CANCELLED).aggregate(
                total=Sum("total_price")
            )["total"]
            or Decimal("0")
        )
        return context


# ---------------------------------------------------------------------------
# Страницы ошибок
# ---------------------------------------------------------------------------


def page_not_found(request, exception):
    return render(request, "404.html", status=404)


def server_error(request):
    return render(request, "500.html", status=500)

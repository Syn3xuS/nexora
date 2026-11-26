from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import AdminUserCreationForm, UserChangeForm

from .models import Cart, CartItem, Category, Order, OrderItem, Product, User
from .services import ShopError, cancel_order, restock_order


class ShopUserCreationForm(AdminUserCreationForm):
    class Meta(AdminUserCreationForm.Meta):
        model = User
        fields = ("email",)


class ShopUserChangeForm(UserChangeForm):
    class Meta(UserChangeForm.Meta):
        model = User
        fields = "__all__"


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    add_form = ShopUserCreationForm
    form = ShopUserChangeForm
    model = User
    list_display = ("email", "first_name", "last_name", "is_staff", "is_active")
    list_filter = ("is_staff", "is_superuser", "is_active")
    search_fields = ("email", "first_name", "last_name", "phone")
    ordering = ("email",)
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        (
            "Личные данные",
            {"fields": ("first_name", "last_name", "phone", "address")},
        ),
        (
            "Права доступа",
            {
                "fields": (
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "groups",
                    "user_permissions",
                )
            },
        ),
        ("Даты", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("email", "password1", "password2"),
            },
        ),
    )


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "sort_order", "is_active", "products_count")
    list_editable = ("sort_order", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "description")
    prepopulated_fields = {"slug": ("name",)}

    @admin.display(description="товаров")
    def products_count(self, obj):
        return obj.products.count()


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "category",
        "price",
        "old_price",
        "stock",
        "is_active",
        "is_featured",
    )
    list_editable = ("price", "stock", "is_active", "is_featured")
    list_filter = ("is_active", "is_featured", "category")
    search_fields = ("name", "slug", "description")
    prepopulated_fields = {"slug": ("name",)}
    readonly_fields = ("created_at", "updated_at")
    autocomplete_fields = ("category",)
    fieldsets = (
        (None, {"fields": ("category", "name", "slug", "description")}),
        ("Цена и склад", {"fields": ("price", "old_price", "stock")}),
        ("Публикация", {"fields": ("image", "is_active", "is_featured")}),
        ("Служебное", {"fields": ("created_at", "updated_at")}),
    )


class CartItemInline(admin.TabularInline):
    model = CartItem
    extra = 0
    readonly_fields = ("product", "quantity", "subtotal", "created_at")
    can_delete = True

    @admin.display(description="стоимость")
    def subtotal(self, obj):
        return obj.subtotal if obj.pk else "—"


@admin.register(Cart)
class CartAdmin(admin.ModelAdmin):
    list_display = ("user", "items_count", "total_price", "updated_at")
    search_fields = ("user__email",)
    readonly_fields = ("created_at", "updated_at")
    inlines = (CartItemInline,)

    @admin.display(description="позиций")
    def items_count(self, obj):
        return obj.total_quantity

    @admin.display(description="сумма")
    def total_price(self, obj):
        return obj.total_price


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    can_delete = False
    readonly_fields = ("product", "product_name", "price", "quantity", "subtotal")


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = (
        "order_number",
        "user",
        "status",
        "total_price",
        "created_at",
    )
    list_filter = ("status", "delivery_method", "created_at")
    search_fields = ("order_number", "full_name", "email", "phone", "user__email")
    date_hierarchy = "created_at"
    readonly_fields = (
        "order_number",
        "items_total",
        "delivery_price",
        "total_price",
        "stock_returned",
        "created_at",
        "updated_at",
    )
    inlines = (OrderItemInline,)
    actions = ("cancel_selected_orders",)
    fieldsets = (
        (None, {"fields": ("order_number", "user", "status")}),
        (
            "Доставка",
            {
                "fields": (
                    "full_name",
                    "email",
                    "phone",
                    "delivery_method",
                    "delivery_address",
                    "comment",
                )
            },
        ),
        (
            "Суммы",
            {"fields": ("items_total", "delivery_price", "total_price")},
        ),
        ("Служебное", {"fields": ("stock_returned", "created_at", "updated_at")}),
    )

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        # Если статус вручную перевели в «Отменён», возвращаем товары на склад
        # ровно один раз — защита от повторного возврата внутри сервиса.
        if obj.status == Order.Status.CANCELLED and not obj.stock_returned:
            restock_order(obj)

    @admin.action(description="Отменить выбранные заказы и вернуть товары на склад")
    def cancel_selected_orders(self, request, queryset):
        cancelled = 0
        for order in queryset:
            try:
                cancel_order(order, by_staff=True)
            except ShopError as error:
                self.message_user(
                    request,
                    f"{order.order_number}: {error}",
                    level=messages.WARNING,
                )
            else:
                cancelled += 1
        if cancelled:
            self.message_user(
                request, f"Отменено заказов: {cancelled}", level=messages.SUCCESS
            )

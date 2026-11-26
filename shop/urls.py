from django.urls import path

from . import views

app_name = "shop"

urlpatterns = [
    path("", views.HomeView.as_view(), name="home"),
    # Каталог
    path("catalog/", views.CatalogView.as_view(), name="catalog"),
    path("product/<slug:slug>/", views.ProductDetailView.as_view(), name="product"),
    # Аккаунт
    path("accounts/register/", views.RegisterView.as_view(), name="register"),
    path("accounts/login/", views.ShopLoginView.as_view(), name="login"),
    path("accounts/logout/", views.ShopLogoutView.as_view(), name="logout"),
    path("account/", views.AccountView.as_view(), name="account"),
    path("account/orders/", views.OrderListView.as_view(), name="order_list"),
    path(
        "account/orders/<str:order_number>/",
        views.OrderDetailView.as_view(),
        name="order_detail",
    ),
    path(
        "account/orders/<str:order_number>/cancel/",
        views.order_cancel,
        name="order_cancel",
    ),
    # Корзина
    path("cart/", views.CartView.as_view(), name="cart"),
    path("cart/add/<int:product_id>/", views.cart_add, name="cart_add"),
    path("cart/item/<int:item_id>/update/", views.cart_update, name="cart_update"),
    path("cart/item/<int:item_id>/remove/", views.cart_remove, name="cart_remove"),
    # Оформление заказа
    path("checkout/", views.CheckoutView.as_view(), name="checkout"),
    path(
        "order/success/<str:order_number>/",
        views.OrderSuccessView.as_view(),
        name="order_success",
    ),
    path(
        "order/success/",
        views.OrderSuccessRedirectView.as_view(),
        name="order_success_last",
    ),
]

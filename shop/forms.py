from django import forms
from django.contrib.auth.forms import AuthenticationForm, BaseUserCreationForm

from .models import Order, User


class EmailAuthenticationForm(AuthenticationForm):
    """Стандартная форма входа Django, но поле называется email."""

    username = forms.EmailField(
        label="Email",
        widget=forms.EmailInput(
            attrs={
                "autofocus": True,
                "autocomplete": "email",
                "placeholder": "you@example.com",
            }
        ),
    )

    error_messages = {
        "invalid_login": "Неверный email или пароль. Проверьте данные и попробуйте снова.",
        "inactive": "Этот аккаунт отключён.",
    }

    def clean_username(self):
        return self.cleaned_data["username"].strip().lower()


class RegisterForm(BaseUserCreationForm):
    email = forms.EmailField(
        label="Email",
        widget=forms.EmailInput(
            attrs={"autocomplete": "email", "placeholder": "you@example.com"}
        ),
        help_text="Этот адрес будет использоваться для входа.",
    )
    first_name = forms.CharField(
        label="Имя",
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "Иван"}),
    )
    last_name = forms.CharField(
        label="Фамилия",
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "Иванов"}),
    )

    class Meta:
        model = User
        fields = ("email", "first_name", "last_name")

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                "Пользователь с таким email уже зарегистрирован."
            )
        return email


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ("first_name", "last_name", "phone", "address")
        widgets = {
            "first_name": forms.TextInput(attrs={"placeholder": "Иван"}),
            "last_name": forms.TextInput(attrs={"placeholder": "Иванов"}),
            "phone": forms.TextInput(
                attrs={"placeholder": "+7 999 123-45-67", "autocomplete": "tel"}
            ),
            "address": forms.TextInput(
                attrs={"placeholder": "Город, улица, дом, квартира"}
            ),
        }


class CheckoutForm(forms.ModelForm):
    class Meta:
        model = Order
        fields = (
            "full_name",
            "email",
            "phone",
            "delivery_method",
            "delivery_address",
            "comment",
        )
        widgets = {
            "full_name": forms.TextInput(attrs={"placeholder": "Иван Иванов"}),
            "email": forms.EmailInput(attrs={"autocomplete": "email"}),
            "phone": forms.TextInput(
                attrs={"placeholder": "+7 999 123-45-67", "autocomplete": "tel"}
            ),
            "delivery_address": forms.TextInput(
                attrs={"placeholder": "Город, улица, дом, квартира"}
            ),
            "comment": forms.Textarea(
                attrs={"rows": 3, "placeholder": "Комментарий к заказу (необязательно)"}
            ),
            "delivery_method": forms.RadioSelect(),
        }

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        if user is not None and not self.is_bound:
            self.fields["full_name"].initial = user.display_name
            self.fields["email"].initial = user.email
            self.fields["phone"].initial = user.phone
            self.fields["delivery_address"].initial = user.address
        self.fields["comment"].required = False
        if not self.is_bound:
            self.fields["delivery_method"].initial = Order.DeliveryMethod.COURIER

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()

    def clean(self):
        cleaned = super().clean()
        method = cleaned.get("delivery_method")
        address = (cleaned.get("delivery_address") or "").strip()
        if method == Order.DeliveryMethod.COURIER and not address:
            self.add_error(
                "delivery_address", "Укажите адрес — курьеру нужно куда-то приехать."
            )
        if method == Order.DeliveryMethod.PICKUP:
            cleaned["delivery_address"] = ""
        return cleaned

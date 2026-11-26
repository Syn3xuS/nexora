"""Демонстрационные данные для NEXORA.

Запуск:  python manage.py seed_demo
Команда идемпотентна: повторный запуск обновляет товары и не создаёт
дубликаты заказов.
"""
from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from shop.models import CartItem, Category, Order, Product, User
from shop.services import create_order, get_or_create_cart

CATEGORIES = [
    {
        "slug": "laptops",
        "name": "Ноутбуки",
        "sort_order": 1,
        "description": "Ультрабуки для работы и игровые машины, которые не сдаются.",
    },
    {
        "slug": "smartphones",
        "name": "Смартфоны",
        "sort_order": 2,
        "description": "Флагманы и практичные модели с хорошей камерой и батареей.",
    },
    {
        "slug": "audio",
        "name": "Аудио",
        "sort_order": 3,
        "description": "Наушники, колонки и всё, что делает звук объёмным.",
    },
    {
        "slug": "monitors",
        "name": "Мониторы",
        "sort_order": 4,
        "description": "Точные цвета для дизайна и быстрые матрицы для игр.",
    },
    {
        "slug": "peripherals",
        "name": "Периферия",
        "sort_order": 5,
        "description": "Клавиатуры, мыши и гарнитуры для ежедневной работы.",
    },
    {
        "slug": "accessories",
        "name": "Аксессуары",
        "sort_order": 6,
        "description": "Зарядки, хабы и внешние диски — мелочи, без которых никак.",
    },
]

PRODUCTS = [
    # Ноутбуки
    {
        "category": "laptops",
        "name": "NEXORA Book 14 Pro",
        "slug": "nexora-book-14-pro",
        "price": "119990",
        "old_price": "134990",
        "stock": 12,
        "featured": True,
        "description": "14-дюймовый ультрабук в алюминиевом корпусе. Процессор Core i7, 16 ГБ памяти и SSD на 512 ГБ — хватает на рабочий день без розетки. Матовый экран 2.8K не бликует в офисе и в кафе.",
    },
    {
        "category": "laptops",
        "name": "NEXORA Book Air 13",
        "slug": "nexora-book-air-13",
        "price": "84990",
        "stock": 18,
        "featured": True,
        "description": "Лёгкий ноутбук весом 1.1 кг для учёбы и поездок. 13.3-дюймовый экран, 16 ГБ ОЗУ, быстрая зарядка и тихая система охлаждения.",
    },
    {
        "category": "laptops",
        "name": "ASUS TUF Gaming A15",
        "slug": "asus-tuf-gaming-a15",
        "price": "109990",
        "old_price": "119990",
        "stock": 7,
        "description": "Игровой ноутбук с видеокартой RTX 4060 и экраном 144 Гц. Усиленное охлаждение и прочный корпус, прошедший военные испытания.",
    },
    {
        "category": "laptops",
        "name": "Lenovo ThinkPad E14 Gen 6",
        "slug": "lenovo-thinkpad-e14",
        "price": "96490",
        "stock": 5,
        "featured": True,
        "description": "Рабочая лошадка для офиса: удобная клавиатура, сканер отпечатка, защита от пролитой жидкости и до 11 часов автономности.",
    },
    {
        "category": "laptops",
        "name": "Apple MacBook Air 13 M3",
        "slug": "apple-macbook-air-13-m3",
        "price": "129990",
        "stock": 9,
        "description": "Тонкий и бесшумный ноутбук на чипе M3. Хорош для монтажа, дизайна и долгих рабочих сессий без зарядки.",
    },
    # Смартфоны
    {
        "category": "smartphones",
        "name": "NEXORA Phone X5",
        "slug": "nexora-phone-x5",
        "price": "64990",
        "old_price": "72990",
        "stock": 15,
        "featured": True,
        "description": "Смартфон с экраном 120 Гц, камерой 50 МП с оптической стабилизацией и батареей 5000 мАч. Быстрая зарядка 67 Вт в комплекте.",
    },
    {
        "category": "smartphones",
        "name": "Samsung Galaxy S24",
        "slug": "samsung-galaxy-s24",
        "price": "89990",
        "stock": 11,
        "description": "Компактный флагман с ярким AMOLED-экраном и ИИ-функциями для фото и перевода. Семь лет обновлений системы.",
    },
    {
        "category": "smartphones",
        "name": "Xiaomi 14T",
        "slug": "xiaomi-14t",
        "price": "54990",
        "old_price": "59990",
        "stock": 22,
        "description": "Оптимальный баланс цены и характеристик: 144 Гц, 12 ГБ памяти, камера Leica и зарядка 67 Вт.",
    },
    {
        "category": "smartphones",
        "name": "Google Pixel 8a",
        "slug": "google-pixel-8a",
        "price": "49990",
        "stock": 6,
        "featured": True,
        "description": "Лучшая в классе камера и чистая Android с семью годами обновлений. Компактный корпус и защита IP67.",
    },
    {
        "category": "smartphones",
        "name": "Apple iPhone 15",
        "slug": "apple-iphone-15",
        "price": "79990",
        "stock": 0,
        "description": "Динамический остров, камера 48 МП и разъём USB-C. Модель временно закончилась — следите за поступлением.",
    },
    # Аудио
    {
        "category": "audio",
        "name": "NEXORA Buds Air",
        "slug": "nexora-buds-air",
        "price": "7990",
        "old_price": "9990",
        "stock": 40,
        "featured": True,
        "description": "Беспроводные наушники с активным шумоподавлением и 30 часами работы с кейсом. Быстрое сопряжение и влагозащита IPX4.",
    },
    {
        "category": "audio",
        "name": "Sony WH-1000XM5",
        "slug": "sony-wh-1000xm5",
        "price": "32990",
        "stock": 8,
        "description": "Эталонное шумоподавление и мягкие амбушюры для долгих перелётов. До 30 часов автономности и мультипоинт.",
    },
    {
        "category": "audio",
        "name": "JBL Tune 770NC",
        "slug": "jbl-tune-770nc",
        "price": "12490",
        "old_price": "14990",
        "stock": 25,
        "description": "Накладные наушники с шумоподавлением и фирменным басом JBL. Складываются в компактный кейс.",
    },
    {
        "category": "audio",
        "name": "Marshall Emberton III",
        "slug": "marshall-emberton-iii",
        "price": "16990",
        "stock": 3,
        "description": "Портативная колонка с узнаваемым дизайном и звуком на 360 градусов. 32 часа работы и защита IP67.",
    },
    # Мониторы
    {
        "category": "monitors",
        "name": "NEXORA View 27 QHD",
        "slug": "nexora-view-27-qhd",
        "price": "27990",
        "old_price": "31990",
        "stock": 14,
        "featured": True,
        "description": "27-дюймовый монитор с разрешением 2560×1440, матрицей IPS и частотой 100 Гц. Тонкие рамки и регулировка высоты.",
    },
    {
        "category": "monitors",
        "name": "LG UltraGear 27GP850",
        "slug": "lg-ultragear-27gp850",
        "price": "42990",
        "stock": 7,
        "description": "Игровой монитор 165 Гц с откликом 1 мс и поддержкой G-Sync. Быстрая матрица Nano IPS.",
    },
    {
        "category": "monitors",
        "name": "Dell U2723QE",
        "slug": "dell-u2723qe",
        "price": "54990",
        "stock": 4,
        "description": "Профессиональный 4K-монитор с охватом 98% DCI-P3 и встроенным USB-хабом. Для дизайна и цветокоррекции.",
    },
    # Периферия
    {
        "category": "peripherals",
        "name": "Logitech MX Master 3S",
        "slug": "logitech-mx-master-3s",
        "price": "9990",
        "stock": 30,
        "featured": True,
        "description": "Эргономичная мышь с бесшумными кнопками и точным сенсором 8K DPI. Работает на любых поверхностях, включая стекло.",
    },
    {
        "category": "peripherals",
        "name": "Keychron K8 Pro",
        "slug": "keychron-k8-pro",
        "price": "11990",
        "stock": 12,
        "description": "Беспроводная механическая клавиатура с горячей заменой свитчей и поддержкой macOS и Windows.",
    },
    {
        "category": "peripherals",
        "name": "NEXORA Keyboard K70",
        "slug": "nexora-keyboard-k70",
        "price": "5490",
        "old_price": "6490",
        "stock": 35,
        "description": "Компактная клавиатура 75% с тихими свитчами и подсветкой. Подключается по USB-C или Bluetooth.",
    },
    {
        "category": "peripherals",
        "name": "HyperX Cloud III",
        "slug": "hyperx-cloud-iii",
        "price": "12990",
        "stock": 9,
        "description": "Игровая гарнитура с объёмным звуком и съёмным микрофоном. Мягкие амбушюры и прочный металлический каркас.",
    },
    # Аксессуары
    {
        "category": "accessories",
        "name": "Anker 737 PowerCore 24K",
        "slug": "anker-737-powercore-24k",
        "price": "12990",
        "stock": 20,
        "featured": True,
        "description": "Внешний аккумулятор на 24 000 мАч с мощностью 140 Вт. Заряжает ноутбук, планшет и телефон одновременно.",
    },
    {
        "category": "accessories",
        "name": "NEXORA Hub 8-in-1",
        "slug": "nexora-hub-8-in-1",
        "price": "4990",
        "old_price": "5990",
        "stock": 50,
        "description": "Хаб с HDMI 4K, двумя USB-A, USB-C, кардридером и Ethernet. Алюминиевый корпус и компактный кабель.",
    },
    {
        "category": "accessories",
        "name": "Belkin BoostCharge MagSafe",
        "slug": "belkin-boostcharge-magsafe",
        "price": "3990",
        "stock": 2,
        "description": "Беспроводная зарядка 15 Вт с магнитным креплением. Совместима с iPhone 12 и новее.",
    },
    {
        "category": "accessories",
        "name": "Samsung T7 Shield 1TB",
        "slug": "samsung-t7-shield-1tb",
        "price": "13990",
        "stock": 16,
        "description": "Внешний SSD на 1 ТБ со скоростью до 1050 МБ/с. Защита от воды и падений, компактный корпус.",
    },
]


class Command(BaseCommand):
    help = "Заполняет базу демонстрационными категориями, товарами и заказами"

    @transaction.atomic
    def handle(self, *args, **options):
        categories = {}
        for data in CATEGORIES:
            category, _ = Category.objects.update_or_create(
                slug=data["slug"],
                defaults={
                    "name": data["name"],
                    "description": data["description"],
                    "sort_order": data["sort_order"],
                    "is_active": True,
                },
            )
            categories[data["slug"]] = category

        products = {}
        for data in PRODUCTS:
            product, _ = Product.objects.update_or_create(
                slug=data["slug"],
                defaults={
                    "category": categories[data["category"]],
                    "name": data["name"],
                    "description": data["description"],
                    "price": Decimal(data["price"]),
                    "old_price": Decimal(data["old_price"])
                    if data.get("old_price")
                    else None,
                    "stock": data["stock"],
                    "is_active": True,
                    "is_featured": data.get("featured", False),
                },
            )
            products[data["slug"]] = product

        demo_user, created = User.objects.get_or_create(
            email="demo@nexora.ru",
            defaults={
                "first_name": "Демид",
                "last_name": "Орлов",
                "phone": "+7 999 120-45-67",
                "address": "Москва, ул. Ленина, 12, кв. 48",
            },
        )
        demo_user.set_password("demo12345")
        demo_user.save()

        admin_user, _ = User.objects.get_or_create(
            email="admin@nexora.ru",
            defaults={"first_name": "Администратор", "is_staff": True},
        )
        admin_user.is_staff = True
        admin_user.is_superuser = True
        admin_user.set_password("admin12345")
        admin_user.save()

        self._create_demo_orders(demo_user, products)

        self.stdout.write(
            self.style.SUCCESS(
                "Готово: категорий %d, товаров %d."
                % (len(categories), len(products))
            )
        )
        self.stdout.write("Покупатель: demo@nexora.ru / demo12345")
        self.stdout.write("Администратор: admin@nexora.ru / admin12345")

    def _create_demo_orders(self, user, products):
        """Создаёт два заказа через тот же сервис, что и оформление на сайте."""
        demo_orders = [
            {
                "number": "NX-20261118-7K2M4P",
                "days_ago": 6,
                "status": Order.Status.COMPLETED,
                "items": [("nexora-book-14-pro", 1), ("logitech-mx-master-3s", 1)],
            },
            {
                "number": "NX-20261121-QW8R3T",
                "days_ago": 3,
                "status": Order.Status.NEW,
                "items": [("nexora-buds-air", 2)],
            },
        ]

        for demo in demo_orders:
            if Order.objects.filter(order_number=demo["number"]).exists():
                continue

            cart = get_or_create_cart(user)
            cart.items.all().delete()
            for slug, quantity in demo["items"]:
                product = products[slug]
                if product.stock < quantity:
                    continue
                CartItem.objects.create(cart=cart, product=product, quantity=quantity)

            if not cart.items.exists():
                continue

            order = create_order(
                user,
                {
                    "full_name": "Демид Орлов",
                    "email": user.email,
                    "phone": user.phone,
                    "delivery_method": Order.DeliveryMethod.COURIER,
                    "delivery_address": user.address,
                    "comment": "",
                },
            )
            order.order_number = demo["number"]
            order.status = demo["status"]
            order.save(update_fields=("order_number", "status"))
            Order.objects.filter(pk=order.pk).update(
                created_at=timezone.now() - timedelta(days=demo["days_ago"])
            )

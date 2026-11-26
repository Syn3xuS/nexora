/* NEXORA — клиентская интерактивность (прогрессивное улучшение). */
(function () {
    "use strict";

    var qs = function (selector, root) {
        return (root || document).querySelector(selector);
    };
    var qsa = function (selector, root) {
        return Array.prototype.slice.call((root || document).querySelectorAll(selector));
    };

    /* --- Мобильное меню ------------------------------------------------ */
    var nav = qs("[data-nav]");
    var navToggle = qs("[data-nav-toggle]");
    var navOverlay = qs("[data-nav-overlay]");

    function setNav(open) {
        if (!nav || !navToggle) {
            return;
        }
        nav.classList.toggle("is-open", open);
        navToggle.setAttribute("aria-expanded", String(open));
        document.body.classList.toggle("nav-open", open);

        if (navOverlay) {
            if (open) {
                navOverlay.hidden = false;
                window.requestAnimationFrame(function () {
                    navOverlay.classList.add("is-visible");
                });
            } else {
                navOverlay.classList.remove("is-visible");
                window.setTimeout(function () {
                    navOverlay.hidden = true;
                }, 260);
            }
        }
    }

    if (navToggle && nav) {
        navToggle.addEventListener("click", function () {
            setNav(!nav.classList.contains("is-open"));
        });
        qsa("[data-nav-close]").forEach(function (button) {
            button.addEventListener("click", function () {
                setNav(false);
            });
        });
        if (navOverlay) {
            navOverlay.addEventListener("click", function () {
                setNav(false);
            });
        }
        qsa(".nav__link, .nav__account").forEach(function (link) {
            link.addEventListener("click", function () {
                setNav(false);
            });
        });
        document.addEventListener("keydown", function (event) {
            if (event.key === "Escape") {
                setNav(false);
            }
        });
    }

    /* --- Тень шапки при скролле ---------------------------------------- */
    var header = qs("[data-header]");
    if (header) {
        var updateHeader = function () {
            header.classList.toggle("header--scrolled", window.scrollY > 8);
        };
        updateHeader();
        window.addEventListener("scroll", updateHeader, { passive: true });
    }

    /* --- Уведомления ---------------------------------------------------- */
    qsa("[data-alert]").forEach(function (alert) {
        var close = function () {
            alert.classList.add("is-closing");
            window.setTimeout(function () {
                alert.remove();
            }, 260);
        };
        var button = qs("[data-alert-close]", alert);
        if (button) {
            button.addEventListener("click", close);
        }
        window.setTimeout(close, 7000);
    });

    /* --- Счётчик количества --------------------------------------------- */
    qsa("[data-qty-group]").forEach(function (group) {
        var input = qs("input[type=number]", group);
        if (!input) {
            return;
        }

        qsa("[data-qty]", group).forEach(function (button) {
            button.addEventListener("click", function () {
                var step = parseInt(button.dataset.qty, 10) || 1;
                var min = parseInt(input.min || "1", 10);
                var max = parseInt(input.max || "9999", 10);
                var current = parseInt(input.value, 10) || min;
                var next = Math.min(Math.max(current + step, min), max);
                input.value = next;

                if (group.hasAttribute("data-autosubmit") && input.form) {
                    input.form.requestSubmit();
                }
            });
        });

        if (group.hasAttribute("data-autosubmit") && input.form) {
            input.addEventListener("change", function () {
                input.form.requestSubmit();
            });
        }
    });

    /* --- Автоотправка сортировки ---------------------------------------- */
    qsa("select[data-autosubmit]").forEach(function (select) {
        select.addEventListener("change", function () {
            if (select.form) {
                select.form.requestSubmit();
            }
        });
    });

    /* --- Пересчёт доставки на оформлении -------------------------------- */
    var checkout = qs("[data-checkout-form]");
    if (checkout) {
        var itemsTotal = parseFloat(checkout.dataset.itemsTotal || "0");
        var courierPrice = parseFloat(checkout.dataset.courierPrice || "0");
        var freeFrom = parseFloat(checkout.dataset.freeFrom || "0");
        var deliveryLabel = qs("[data-delivery-label]");
        var totalLabel = qs("[data-order-total]");
        var radios = qsa('input[name="delivery_method"]', checkout);
        var formatter = new Intl.NumberFormat("ru-RU", {
            maximumFractionDigits: 0
        });

        var formatMoney = function (value) {
            return formatter.format(value) + " ₽";
        };

        var updateSummary = function () {
            var checked = radios.filter(function (radio) {
                return radio.checked;
            })[0];
            var method = checked ? checked.value : "courier";
            var shipping = method === "pickup" ? 0 : itemsTotal >= freeFrom ? 0 : courierPrice;

            if (deliveryLabel) {
                deliveryLabel.textContent = shipping === 0 ? "Бесплатно" : formatMoney(shipping);
            }
            if (totalLabel) {
                totalLabel.textContent = formatMoney(itemsTotal + shipping);
            }

            qsa(".radio-card", checkout).forEach(function (card) {
                card.classList.toggle("is-checked", Boolean(qs("input:checked", card)));
            });
        };

        radios.forEach(function (radio) {
            radio.addEventListener("change", updateSummary);
        });
        updateSummary();
    }
})();

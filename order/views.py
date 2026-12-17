from decimal import Decimal, InvalidOperation
from django.db import transaction
from django.db.models import Q, F, Sum, Count, Avg, Min, Max
from django.db.models.functions import Coalesce
from django.shortcuts import render, redirect, get_object_or_404
from .models import OrderItem, Order
from main.models import Product
from .forms import OrderForm


def create_order(request):
    cart = request.session.get("cart", {})
    if not cart:
        return redirect('main')

    # Расчет состава корзины по существующей логике
    products = Product.objects.filter(id__in=cart.keys())
    if not products.exists():
        return redirect('main')

    items = []
    total_price = Decimal("0.00")
    total_quantity = 0

    for product in products:
        quantity = cart.get(str(product.id), 0)
        if quantity > 0:
            item_total = product.price * quantity
            items.append({
                "product": product,
                "quantity": quantity,
                "item_total": item_total
            })
            total_price += item_total
            total_quantity += quantity

    if not items or total_quantity <= 0:
        return redirect('main')

    error = ''
    if request.method == "POST":
        form = OrderForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                order = form.save()

                for item in items:
                    OrderItem.objects.create(
                        order=order,
                        product=item['product'],
                        price=item['product'].price,
                        quantity=item['quantity']
                    )

            del request.session["cart"]
            request.session.modified = True

            return redirect('main')
        else:
            error = 'Пожалуйста, проверьте правильность заполнения полей.'
    else:
        form = OrderForm()

    context = {
        "form": form,
        "error": error,
        "items": items,
        "total_price": total_price,
        "total_quantity": total_quantity
    }

    return render(request, "order/create_order.html", context)


def orders_dashboard(request):
    search = request.GET.get("search", "").strip()
    status_filter = request.GET.get("status", "").strip()
    min_sum_raw = request.GET.get("min_sum", "").strip()
    max_sum_raw = request.GET.get("max_sum", "").strip()

    orders = Order.objects.annotate(
        total_items=Coalesce(Sum("items__quantity"), 0),
        total_sum=Coalesce(Sum(F("items__price") * F("items__quantity")), Decimal("0.00")),
    )

    if search:
        orders = orders.filter(
            Q(user_name__icontains=search) | Q(email__icontains=search)
        )

    valid_statuses = {code for code, _ in Order.STATUS_CHOICES}
    if status_filter and status_filter in valid_statuses:
        orders = orders.filter(status=status_filter)

    if min_sum_raw:
        try:
            min_sum = Decimal(min_sum_raw.replace(",", "."))
            orders = orders.filter(total_sum__gte=min_sum)
        except InvalidOperation:
            pass

    if max_sum_raw:
        try:
            max_sum = Decimal(max_sum_raw.replace(",", "."))
            orders = orders.filter(total_sum__lte=max_sum)
        except InvalidOperation:
            pass

    orders = orders.order_by("-created_at", "-id")

    stats = orders.aggregate(
        orders_count=Count("id"),
        total_sales=Coalesce(Sum("total_sum"), Decimal("0.00")),
        avg_order=Coalesce(Avg("total_sum"), Decimal("0.00")),
        min_order=Coalesce(Min("total_sum"), Decimal("0.00")),
        max_order=Coalesce(Max("total_sum"), Decimal("0.00")),
    )

    top_customers = (
        Order.objects.filter(status="completed")
        .exclude(email="")
        .values("email")
        .annotate(
            orders_count=Count("id", distinct=True),
            items_count=Coalesce(Sum("items__quantity"), 0),
            total_spent=Coalesce(Sum(F("items__price") * F("items__quantity")), Decimal("0.00")),
        )
        .order_by("-total_spent")[:5]
    )

    context = {
        "orders": orders,
        "stats": stats,
        "top_customers": top_customers,
        "status_choices": Order.STATUS_CHOICES,
        "search": search,
        "status_filter": status_filter,
        "min_sum": min_sum_raw,
        "max_sum": max_sum_raw,
    }
    return render(request, "order/dashboard.html", context)

from django.shortcuts import render, get_object_or_404, redirect
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from .models import Category, Product, Review
from order.models import Order, OrderItem
from .forms import ReviewForm
from django.views.generic import TemplateView, ListView
from django.db.models import Q, F, Count, Sum, Avg, Min, Max
from django.views.decorators.http import require_POST
from decimal import Decimal

class TestTemplateView(TemplateView):
    template_name = "main/test.html"

def index(request):
    category = request.GET.get('category', 'all')
    products = Product.objects.filter(available=True)
    categories = Category.objects.all()

    if category != "all":
        products = products.filter(category__slug=category)

    context = {
        "products": products,
        "categories": categories,
        "category_select": category,
    }
    return render(request, 'main/index.html', context)


class ProductListView(ListView):
    model = Product
    template_name = "main/index.html"
    context_object_name = "products"
    extra_context = {"title": "Главная страница"}

    def get_queryset(self):
        self.category = self.request.GET.get("category", "all")
        self.searchText = self.request.GET.get("text", "").strip()
        products = Product.objects.select_related("category").filter(available=True)
        if self.category != "all":
            products = products.filter(category__slug=self.category)
        if self.searchText != "":
            products = products.filter(
                Q(name__icontains=self.searchText)
                | Q(description__icontains=self.searchText)
                | Q(category__name__icontains=self.searchText)
            )
        
        return products

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = "Главная страница"
        context["categories"] = Category.objects.all()
        context["category_select"] = self.category
        context["search_text"] = self.searchText
        context["compare_ids"] = self.request.session.get("compare", [])
        return context
        

def product_detail(request, pk, slug):
    product = get_object_or_404(Product, pk=pk, slug=slug)
    reviews = product.reviews.all().order_by('-created_at')

    if request.method == "POST":
        form = ReviewForm(request.POST)
        if form.is_valid():
            review = form.save(commit=False)
            review.product = product
            review.save()
            return redirect('product_detail', pk=product.pk, slug=product.slug)
    else:
        form = ReviewForm()

    context = {
        "product": product,
        "reviews": reviews,
        "form": form,
    }
    return render(request, "main/product_detail.html", context)

@require_POST
def add_cart(request, product_id):
    cart = request.session.get("cart", {})
    product_id = str(product_id)

    if product_id in cart:
        cart[product_id] += 1
    else:
        cart[product_id] = 1
    
    request.session["cart"] = cart
    return redirect('cart_detail')

def detail_cart(request):
    cart = request.session.get("cart", {})

    products = Product.objects.filter(id__in=cart.keys())

    items = []
    total_price = Decimal("0.00")
    total_quantity = 0

    for product in products:
        quantity = cart[str(product.id)]
        item_total = product.price * quantity # Decimal

        items.append({
            "product": product,
            "quntity": quantity,
            "item_total": item_total
        })
        total_price += item_total
        total_quantity += quantity
    
    context = {
        "total_price": total_price,
        "total_quantity": total_quantity,
        "items": items
    }

    return render(request, 'main/cart_detail.html', context)


@require_POST
def add_to_compare(request, product_id):
    product = get_object_or_404(Product, pk=product_id)
    compare = list(request.session.get("compare", []))

    if product.id in compare:
        return redirect('main')

    if len(compare) >= 2:
        messages.warning(request, "Сначала уберите один товар из сравнения")
        return redirect('main')

    compare.append(product.id)
    request.session["compare"] = compare
    return redirect('main')


@require_POST
def remove_from_compare(request, product_id):
    compare = list(request.session.get("compare", []))
    if product_id in compare:
        compare.remove(product_id)
        request.session["compare"] = compare
    return redirect('compare_detail')


def compare_detail(request):
    compare_ids = list(request.session.get("compare", []))
    products_by_id = Product.objects.select_related("category").in_bulk(compare_ids)
    products = [products_by_id[pid] for pid in compare_ids if pid in products_by_id]

    if len(products) != len(compare_ids):
        request.session["compare"] = [p.id for p in products]

    return render(request, 'main/compare.html', {"products": products})


@staff_member_required
def statistics(request):
    DONE = "completed"
    sold = OrderItem.objects.filter(order__status=DONE)

    stats = Product.objects.aggregate(
        total=Count("id"),
        average=Avg("price"),
        cheapest=Min("price"),
        highest=Max("price"),
    )
    expensive_count = Product.objects.filter(price__gt=50000).count()

    sales = sold.aggregate(
        total=Sum(F("price") * F("quantity"), default=0)
    )

    categories = Category.objects.annotate(
        product_count=Count("categories"),
        average_price=Avg("categories__price"),
        min_price=Min("categories__price"),
        max_price=Max("categories__price"),
    ).order_by("-product_count")

    status_labels = dict(Order._meta.get_field("status").choices)
    statuses = [
        {
            "status": row["status"],
            "label": status_labels.get(row["status"], row["status"]),
            "total": row["total"],
        }
        for row in Order.objects.values("status")
        .annotate(total=Count("id"))
        .order_by("-total")
    ]

    popular = list(
        sold.values("product_id", "product__name")
        .annotate(total_sold=Sum("quantity"))
        .order_by("-total_sold", "product_id")[:5]
    )

    context = {
        "stats": stats,
        "expensive_count": expensive_count,
        "sales": sales,
        "categories": categories,
        "statuses": statuses,
        "popular": popular,
        "order_count": Order.objects.count(),
        "category_count": Category.objects.count(),
    }
    return render(request, "main/statistics.html", context)

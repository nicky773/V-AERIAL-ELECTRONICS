import json
import logging
import re
from decimal import Decimal, InvalidOperation
from urllib.parse import quote

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.core.validators import validate_email
from django.db.models import Avg, Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from orders.models import Order, OrderItem
from .models import Category, NewsletterSubscriber, Product, Review, SiteSettings, StockAlert, WishlistItem

logger = logging.getLogger(__name__)

RECENT_KEY = 'recently_viewed'
RECENT_LIMIT = 6
SORT_OPTIONS = {'newest': '-created_at', 'price_asc': 'price', 'price_desc': '-price', 'name': 'name'}
ORDER_STEPS = [('pending', 'Order received'), ('confirmed', 'Confirmed'), ('delivered', 'Delivered')]


def site_url(path=''):
    return settings.SITE_URL.rstrip('/') + path


def whatsapp_link(text=''):
    """WhatsApp chat link for the business, optionally with a message filled in."""
    site = SiteSettings.get_settings()
    base = site.whatsapp_url.strip() or 'https://wa.me/' + re.sub(r'\D', '', site.phone)
    if not text:
        return base
    return f"{base}{'&' if '?' in base else '?'}text={quote(text)}"


def _price_filter(value):
    if not value:
        return None
    try:
        amount = Decimal(value)
    except (InvalidOperation, ValueError):
        return None
    return amount if amount.is_finite() else None


def product_list_context(request):
    params = request.GET
    show_sold_out = params.get('sold_out') == '1'
    products = Product.objects.all() if show_sold_out else Product.objects.filter(stock__gt=0)

    query = params.get('q', '')
    if query:
        products = products.filter(Q(name__icontains=query) | Q(description__icontains=query))
    category = params.get('category', '')
    if category:
        products = products.filter(category__slug=category)
    min_price = _price_filter(params.get('min_price', ''))
    if min_price is not None:
        products = products.filter(price__gte=min_price)
    max_price = _price_filter(params.get('max_price', ''))
    if max_price is not None:
        products = products.filter(price__lte=max_price)

    sort = params.get('sort', 'newest')
    if sort not in SORT_OPTIONS:
        sort = 'newest'
    return {
        'products': products.select_related('category').order_by(SORT_OPTIONS[sort]),
        'categories': Category.objects.all(),
        'sort': sort,
        'show_sold_out': show_sold_out,
    }


def _recently_viewed(request, product):
    ids = [i for i in request.session.get(RECENT_KEY, []) if i != product.id]
    found = Product.objects.in_bulk(ids)
    return [found[i] for i in ids if i in found][:4]


def _remember_viewed(request, product):
    ids = [i for i in request.session.get(RECENT_KEY, []) if i != product.id]
    request.session[RECENT_KEY] = [product.id, *ids][:RECENT_LIMIT]


def _bought_together(product, limit=4):
    """Products that customers most often bought in the same order as this one."""
    order_ids = OrderItem.objects.filter(product=product).values('order_id')
    rows = (
        OrderItem.objects.filter(order_id__in=order_ids)
        .exclude(product=product)
        .values('product')
        .annotate(times=Count('order', distinct=True))
        .order_by('-times')[:limit]
    )
    ids = [row['product'] for row in rows]
    found = Product.objects.in_bulk(ids)
    return [found[i] for i in ids if i in found and found[i].stock > 0]


def _product_schema(request, product, average, count):
    """Schema.org product data so search engines can show price and stock."""
    image = product.image_url or (product.image.url if product.image else '')
    if image.startswith('/'):
        image = site_url(image)
    offers = {
        '@type': 'Offer',
        'priceCurrency': 'RWF',
        'price': str(int(product.price)),
        'availability': 'https://schema.org/InStock' if product.stock > 0 else 'https://schema.org/OutOfStock',
        'url': site_url(reverse('product_detail', args=[product.slug])),
    }
    data = {
        '@context': 'https://schema.org',
        '@type': 'Product',
        'name': product.name,
        'description': product.description[:300],
        'offers': offers,
    }
    if image:
        data['image'] = image
    if count:
        data['aggregateRating'] = {'@type': 'AggregateRating', 'ratingValue': average, 'reviewCount': count}
    # Escape characters that could close the script tag early.
    return json.dumps(data).replace('<', '\u003c').replace('>', '\u003e').replace('&', '\u0026')


def product_page_context(request, product):
    stats = product.reviews.aggregate(average=Avg('rating'), count=Count('id'))
    average = round(stats['average'] or 0, 1)
    count = stats['count']
    user = request.user
    context = {
        'product': product,
        'reviews': product.reviews.select_related('user')[:20],
        'review_count': count,
        'average_rating': average,
        'stars': [(number, number <= round(average)) for number in range(1, 6)],
        'user_review': product.reviews.filter(user=user).first() if user.is_authenticated else None,
        'in_wishlist': user.is_authenticated and WishlistItem.objects.filter(user=user, product=product).exists(),
        'bought_together': _bought_together(product),
        'recently_viewed': _recently_viewed(request, product),
        'whatsapp_order_link': whatsapp_link(f'Hello, I want to order {product.name} (RWF {product.price:.0f}).'),
        'product_schema': _product_schema(request, product, average, count),
    }
    _remember_viewed(request, product)
    return context


def has_bought(user, product):
    return OrderItem.objects.filter(order__user=user, order__payment_status='paid', product=product).exists()


@login_required
def wishlist(request):
    items = WishlistItem.objects.filter(user=request.user).select_related('product__category').order_by('-created_at')
    return render(request, 'store/wishlist.html', {'items': items})


@login_required
@require_POST
def toggle_wishlist(request, product_id):
    product = get_object_or_404(Product, id=product_id)
    item, created = WishlistItem.objects.get_or_create(user=request.user, product=product)
    if created:
        messages.success(request, f'{product.name} saved to your wishlist.')
    else:
        item.delete()
        messages.success(request, f'{product.name} removed from your wishlist.')
    return redirect('product_detail', slug=product.slug)


@login_required
@require_POST
def submit_review(request, slug):
    product = get_object_or_404(Product, slug=slug)
    try:
        rating = int(request.POST.get('rating', ''))
    except ValueError:
        rating = 0
    if rating not in range(1, 6):
        messages.error(request, 'Choose a rating from 1 to 5 stars.')
        return redirect('product_detail', slug=product.slug)
    comment = request.POST.get('comment', '').strip()[:1000]
    Review.objects.update_or_create(
        product=product,
        user=request.user,
        defaults={'rating': rating, 'comment': comment, 'verified_purchase': has_bought(request.user, product)},
    )
    messages.success(request, 'Thank you. Your review is saved.')
    return redirect('product_detail', slug=product.slug)


@require_POST
def stock_alert(request, slug):
    product = get_object_or_404(Product, slug=slug)
    email = (request.POST.get('email') or getattr(request.user, 'email', '')).strip().lower()
    try:
        validate_email(email)
    except ValidationError:
        messages.error(request, 'Enter a valid email address.')
        return redirect('product_detail', slug=product.slug)
    if product.stock > 0:
        messages.info(request, 'This product is in stock now.')
        return redirect('product_detail', slug=product.slug)
    StockAlert.objects.get_or_create(product=product, email=email)
    messages.success(request, 'Thank you. We will email you when it is back in stock.')
    return redirect('product_detail', slug=product.slug)


@require_POST
def newsletter_subscribe(request):
    email = request.POST.get('email', '').strip().lower()
    try:
        validate_email(email)
    except ValidationError:
        messages.error(request, 'Enter a valid email address to subscribe.')
        return redirect('home')
    _, created = NewsletterSubscriber.objects.get_or_create(email=email)
    if created:
        try:
            send_mail(
                'Welcome to AERIAL ELECTRONICS',
                'Thank you for subscribing. We will send you new products and offers.\n\n'
                f'Browse the shop: {site_url(reverse("products"))}\n',
                settings.DEFAULT_FROM_EMAIL,
                [email],
            )
        except Exception:
            logger.exception('Could not send the welcome email to a new subscriber')
        messages.success(request, 'Thank you. You are now subscribed to our offers.')
    else:
        messages.info(request, 'You are already subscribed.')
    return redirect('home')


def _find_order(order_number, phone):
    number = re.sub(r'\D', '', order_number)
    phone_digits = re.sub(r'\D', '', phone)
    if not number or len(number) > 12 or len(phone_digits) < 7:
        return None
    order = Order.objects.filter(id=int(number)).prefetch_related('items__product').first()
    if order is None or re.sub(r'\D', '', order.phone)[-7:] != phone_digits[-7:]:
        return None
    return order


def track_order(request):
    order = None
    error = ''
    searched = request.method == 'POST'
    if searched:
        order = _find_order(request.POST.get('order_number', ''), request.POST.get('phone', ''))
        if order is None:
            error = 'We could not find an order with that number and phone number. Check both and try again.'
    stage = None
    if order is not None:
        stage = next((index for index, (key, _) in enumerate(ORDER_STEPS) if key == order.status), None)
    return render(request, 'store/track_order.html', {
        'order': order,
        'error': error,
        'searched': searched,
        'steps': ORDER_STEPS,
        'stage': stage,
    })


def help_page(request):
    return render(request, 'store/help.html')


def robots_txt(request):
    lines = [
        'User-agent: *',
        'Allow: /',
        'Disallow: /admin-panel/',
        'Disallow: /django-admin/',
        'Disallow: /account/',
        'Disallow: /cart/',
        'Disallow: /checkout/',
        f'Sitemap: {site_url("/sitemap.xml")}',
        '',
    ]
    return HttpResponse('\n'.join(lines), content_type='text/plain')

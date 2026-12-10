from django.contrib import messages as django_messages
from accounts.access import admin_required
import datetime
import logging

from django.conf import settings
from django.contrib.auth.models import User
from django.core.mail import send_mail
from django.db.models import Count, DecimalField, ExpressionWrapper, F, Q, Sum
from django.db.models.functions import TruncMonth
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.text import slugify

from store.models import Category, Product, Promotion, SiteSettings
from orders.models import Order, OrderItem
from messaging.models import CustomerMessage
from orders.views import generate_invoice_qr

logger = logging.getLogger(__name__)


def six_month_sales(paid_orders, years_back=0):
    """Labels and paid-sales totals for the last six calendar months, oldest first.

    With years_back=1 the same six calendar months of the previous year are used."""
    today = timezone.localdate()
    year, month = today.year - years_back, today.month
    months = []
    for _ in range(6):
        months.append((year, month))
        month -= 1
        if month == 0:
            month, year = 12, year - 1
    months.reverse()
    monthly_totals = {
        (row['month'].year, row['month'].month): row['total']
        for row in paid_orders.annotate(month=TruncMonth('created_at')).values('month').annotate(total=Sum('total'))
    }
    labels = [f'{datetime.date(y, m, 1):%b}' for y, m in months]
    values = [float(monthly_totals.get((y, m), 0)) for y, m in months]
    return labels, values


def _change_percent(current, previous):
    """Percent change from previous to current, or None when last month has no figure to compare with."""
    if not previous:
        return None
    return round((current - previous) * 100 / previous, 1)


@admin_required
def dashboard(request):
    paid_orders = Order.objects.filter(payment_status='paid')
    paid_items = OrderItem.objects.filter(order__payment_status='paid')
    all_orders = Order.objects.all()
    customers = User.objects.filter(is_superuser=False)

    # Compare this calendar month so far with the same number of days last month,
    # so a part-finished month is not measured against a full one.
    today = timezone.localdate()
    this_start = today.replace(day=1)
    last_start = (this_start - datetime.timedelta(days=1)).replace(day=1)
    last_end = min(last_start + datetime.timedelta(days=today.day), this_start)
    this_month = {'created_at__date__gte': this_start}
    last_month = {'created_at__date__gte': last_start, 'created_at__date__lt': last_end}

    revenue_total = paid_orders.aggregate(total=Sum('total'))['total'] or 0
    paid_count = paid_orders.count()
    revenue_this = paid_orders.filter(**this_month).aggregate(total=Sum('total'))['total'] or 0
    revenue_last = paid_orders.filter(**last_month).aggregate(total=Sum('total'))['total'] or 0
    paid_this = paid_orders.filter(**this_month).count()
    paid_last = paid_orders.filter(**last_month).count()
    average_this = revenue_this / paid_this if paid_this else 0
    average_last = revenue_last / paid_last if paid_last else 0

    line_total = ExpressionWrapper(F('price') * F('quantity'), output_field=DecimalField(max_digits=14, decimal_places=0))

    # Paid sales split by product category (laptops, phones, accessories...), largest first.
    # Shares are of all paid sales; categories past the top four are grouped as "Other" so the chart adds up to 100%.
    category_total = paid_items.aggregate(total=Sum(line_total))['total'] or 0
    ranked = list(
        paid_items.values('product__category__name', 'product__category__icon')
        .annotate(revenue=Sum(line_total))
        .order_by('-revenue')
    )
    category_rows = ranked[:4]
    if len(ranked) > 4:
        category_rows.append({
            'product__category__name': 'Other',
            'product__category__icon': 'grid-3x3-gap',
            'revenue': sum(row['revenue'] for row in ranked[4:]),
        })
    palette = ['#2563eb', '#16a34a', '#60a5fa', '#86efac', '#cbd5e1']
    for index, row in enumerate(category_rows):
        row['name'] = row['product__category__name'] or 'Other'
        row['icon'] = row['product__category__icon'] or 'cpu'
        row['color'] = palette[index]
        row['percent'] = round(row['revenue'] * 100 / category_total) if category_total else 0

    # Best-selling products, with their photos for the dashboard cards.
    top_rows = list(
        paid_items.values('product_id')
        .annotate(sold=Sum('quantity'), revenue=Sum(line_total))
        .order_by('-sold')[:4]
    )
    products_by_id = Product.objects.in_bulk([row['product_id'] for row in top_rows])
    for row in top_rows:
        row['product'] = products_by_id.get(row['product_id'])

    sales_labels, sales_values = six_month_sales(paid_orders)
    _, last_year_values = six_month_sales(paid_orders, years_back=1)
    hour = timezone.localtime().hour

    return render(request, 'dashboard/dashboard.html', {
        'greeting': 'morning' if hour < 12 else 'afternoon' if hour < 18 else 'evening',
        'low_stock': Product.objects.filter(stock__lte=3).order_by('stock', 'name')[:8],
        'first_name': request.user.first_name or request.user.username,
        'total_customers': customers.count(),
        'customers_change': _change_percent(
            customers.filter(date_joined__date__gte=this_start).count(),
            customers.filter(date_joined__date__gte=last_start, date_joined__date__lt=last_end).count(),
        ),
        'orders_total': all_orders.count(),
        'orders_change': _change_percent(all_orders.filter(**this_month).count(), all_orders.filter(**last_month).count()),
        'revenue_total': revenue_total,
        'revenue_change': _change_percent(revenue_this, revenue_last),
        'average_order': round(revenue_total / paid_count) if paid_count else 0,
        'average_change': _change_percent(average_this, average_last),
        'category_rows': category_rows,
        'category_labels': [row['name'] for row in category_rows],
        'category_values': [float(row['revenue']) for row in category_rows],
        'top_category': category_rows[0] if category_rows else None,
        'orders': Order.objects.select_related('user', 'payment').annotate(item_count=Count('items')).order_by('-created_at')[:6],
        'top_products': top_rows,
        'top_sold': top_rows[0]['sold'] if top_rows else 0,
        'low_stock': Product.objects.select_related('category').filter(stock__lte=5).order_by('stock', 'name')[:5],
        'unpaid_orders': all_orders.exclude(payment_status='paid').exclude(status='cancelled').count(),
        'out_of_stock': Product.objects.filter(stock__lte=0).count(),
        'sales_labels': sales_labels,
        'sales_values': sales_values,
        'last_year_values': last_year_values,
    })


@admin_required
def categories(request):
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'delete':
            category = get_object_or_404(Category, id=request.POST.get('category_id'))
            if not category.products.exists():
                category.delete()
        elif action == 'edit':
            category = get_object_or_404(Category, id=request.POST.get('category_id'))
            name = request.POST.get('name', '').strip()
            if name:
                category.name = name
                category.icon = request.POST.get('icon', '')
                category.image_url = request.POST.get('image_url', '')
                category.slug = slugify(name)
                category.save()
        else:
            name = request.POST.get('name', '').strip()
            if name:
                base_slug = slugify(name)
                slug = base_slug
                suffix = 1
                while Category.objects.filter(slug=slug).exists():
                    slug = f'{base_slug}-{suffix}'
                    suffix += 1
                Category.objects.create(name=name, slug=slug, icon=request.POST.get('icon', 'cpu'), image_url=request.POST.get('image_url', ''))
        return redirect('admin_categories')
    return render(request, 'dashboard/categories.html', {'categories': Category.objects.all().order_by('name')})


@admin_required
def inventory(request):
    if request.method == 'POST':
        if request.POST.get('action') == 'delete':
            product = get_object_or_404(Product, id=request.POST.get('product_id'))
            product.delete()
            return redirect('admin_inventory')

        product_id = request.POST.get('product_id')
        if product_id:
            product = get_object_or_404(Product, id=product_id)
            product.name = request.POST.get('name', product.name)
            product.description = request.POST.get('description', product.description)
            product.category_id = request.POST.get('category', product.category_id)
            product.price = request.POST.get('price', product.price)
            product.stock = request.POST.get('stock', product.stock)
            product.image_url = request.POST.get('image_url', product.image_url)
            product.featured = request.POST.get('featured') == 'on'
            if 'image' in request.FILES:
                product.image = request.FILES['image']
            product.save()
        else:
            name = request.POST['name']
            base_slug = slugify(name)
            slug = base_slug
            suffix = 1
            while Product.objects.filter(slug=slug).exists():
                slug = f'{base_slug}-{suffix}'
                suffix += 1
            Product.objects.create(category_id=request.POST['category'], name=name, slug=slug, description=request.POST['description'], price=request.POST['price'], stock=request.POST['stock'], image_url=request.POST.get('image_url', ''), featured=request.POST.get('featured') == 'on', **({'image': request.FILES['image']} if 'image' in request.FILES else {}))
        return redirect('admin_inventory')
    products = Product.objects.select_related('category').all()
    return render(request, 'dashboard/inventory.html', {
        'products': products,
        'categories': Category.objects.all(),
        'stats': {
            'total': products.count(),
            'in_stock': products.filter(stock__gt=5).count(),
            'low': products.filter(stock__gt=0, stock__lte=5).count(),
            'out': products.filter(stock__lte=0).count(),
        },
    })


@admin_required
def orders(request):
    if request.method == 'POST':
        order = get_object_or_404(Order, id=request.POST['order_id'])
        previous_status = order.status

        if request.POST.get('action') == 'confirm_payment':
            if hasattr(order, 'payment'):
                from payments.views import mark_payment_paid
                mark_payment_paid(order.payment)
                django_messages.success(request, f'Payment confirmed for order #{order.id}. Invoice emailed to the customer.')
            else:
                django_messages.error(request, f'Order #{order.id} has no payment record.')
            return redirect('admin_orders')

        if request.POST.get('action') == 'confirm_order':
            order.status = 'confirmed'
            order.save(update_fields=['status'])
            if order.payment_status == 'paid' and hasattr(order, 'payment'):
                from payments.views import mark_payment_paid
                mark_payment_paid(order.payment)
                django_messages.success(request, f'Order #{order.id} confirmed and invoice issued.')
            else:
                django_messages.success(request, f'Order #{order.id} confirmed. Invoice will be issued after payment confirmation.')
            return redirect('admin_orders')

        if request.POST.get('action') == 'resend_invoice':
            if hasattr(order, 'invoice') and hasattr(order, 'payment'):
                from payments.views import send_invoice_email
                sent = send_invoice_email(order.payment, order.invoice)
                if sent:
                    django_messages.success(request, f'Invoice {order.invoice.number} sent to {order.user.email}.')
                else:
                    django_messages.error(request, f'Could not email invoice {order.invoice.number}. Check the SMTP settings.')
            else:
                django_messages.warning(request, f'Order #{order.id} does not have an issued invoice.')
            return redirect('admin_orders')

        order.status = request.POST['status']
        order.payment_status = request.POST['payment_status']
        order.save()
        if order.status == 'cancelled' and previous_status != 'cancelled':
            from payments.views import release_reserved_stock
            release_reserved_stock(order)
        if order.payment_status == 'paid' and hasattr(order, 'payment'):
            from payments.views import mark_payment_paid
            mark_payment_paid(order.payment)
        return redirect('admin_orders')
    all_orders = Order.objects.all()
    return render(request, 'dashboard/orders.html', {
        'orders': Order.objects.select_related('user').prefetch_related('items__product').order_by('-created_at'),
        'order_stats': {
            'total': all_orders.count(),
            'pending': all_orders.filter(status='pending').count(),
            'unpaid': all_orders.exclude(payment_status='paid').exclude(status='cancelled').count(),
            'delivered': all_orders.filter(status='delivered').count(),
        },
    })


@admin_required
def customers(request):
    from django.core.paginator import Paginator
    from django.db.models import Count, Q

    query = request.GET.get('q', '').strip()
    status = request.GET.get('status', 'all')
    all_customers = User.objects.filter(is_superuser=False)

    customers = all_customers.order_by('-date_joined')
    if query:
        customers = customers.filter(
            Q(first_name__icontains=query)
            | Q(username__icontains=query)
            | Q(email__icontains=query)
            | Q(phone_credential__phone__icontains=query)
        ).distinct()
    if status == 'active':
        customers = customers.filter(is_active=True)
    elif status == 'blocked':
        customers = customers.filter(is_active=False)
    customers = customers.annotate(order_count=Count('orders', distinct=True))

    month_start = timezone.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    page_obj = Paginator(customers, 10).get_page(request.GET.get('page'))
    return render(request, 'dashboard/customers.html', {
        'customers': page_obj,
        'page_obj': page_obj,
        'query': query,
        'status': status,
        'total_customers': all_customers.count(),
        'active_customers': all_customers.filter(is_active=True).count(),
        'new_customers': all_customers.filter(date_joined__gte=month_start).count(),
        'customer_messages': CustomerMessage.objects.count(),
    })


@admin_required
def admin_accounts(request):
    """Every account that can open the admin panel, with the latest permission change made in Django admin."""
    from django.contrib.admin.models import CHANGE, LogEntry
    from django.contrib.contenttypes.models import ContentType
    from django.db.models import Q

    admins = list(User.objects.filter(Q(is_superuser=True) | Q(is_staff=True)).order_by('-is_superuser', 'first_name', 'id'))
    latest_change = {}
    entries = LogEntry.objects.filter(
        content_type=ContentType.objects.get_for_model(User),
        action_flag=CHANGE,
        object_id__in=[str(user.pk) for user in admins],
    ).select_related('user').order_by('action_time')
    for entry in entries:
        if any(label in entry.change_message for label in ('Staff status', 'Superuser status', 'is_staff', 'is_superuser')):
            latest_change[entry.object_id] = entry
    rows = []
    for user in admins:
        entry = latest_change.get(str(user.pk))
        rows.append({
            'user': user,
            'changed_by': (entry.user.get_full_name() or entry.user.username) if entry else '',
            'changed_at': entry.action_time if entry else None,
        })
    return render(request, 'dashboard/admins.html', {'rows': rows})


@admin_required
def messages(request):
    if request.method == 'POST':
        message = get_object_or_404(CustomerMessage, id=request.POST.get('message_id'))
        reply = request.POST.get('reply', '').strip()
        if not reply:
            django_messages.error(request, 'Write a reply before sending.')
            return redirect('admin_messages')

        message.reply = reply
        try:
            send_mail(
                f'Re: {message.subject}',
                f'Hello {message.name},\n\n{reply}\n\nAERIAL ELECTRONICS\nUnder the Makuza Building, KN 74 St, Kigali, Rwanda',
                settings.DEFAULT_FROM_EMAIL,
                [message.email],
                fail_silently=False,
            )
        except Exception:
            logger.exception('Could not email a reply to a customer message.')
            message.replied = False
            message.save(update_fields=['reply', 'replied'])
            django_messages.error(request, f'The reply was saved, but the email to {message.email} could not be sent. Try again.')
            return redirect('admin_messages')

        message.replied = True
        message.save(update_fields=['reply', 'replied'])
        django_messages.success(request, f'Reply sent to {message.email}.')
        return redirect('admin_messages')
    return render(request, 'dashboard/messages.html', {'customer_messages': CustomerMessage.objects.order_by('-created_at')})


@admin_required
def promotions(request):
    if request.method == 'POST':
        action = request.POST.get('action', 'create')
        if action == 'delete':
            get_object_or_404(Promotion, id=request.POST.get('promotion_id')).delete()
        elif action == 'edit':
            promotion = get_object_or_404(Promotion, id=request.POST.get('promotion_id'))
            promotion.title = request.POST['title']
            promotion.description = request.POST['description']
            promotion.discount_percent = request.POST['discount_percent']
            promotion.starts_at = request.POST['starts_at']
            promotion.ends_at = request.POST['ends_at']
            promotion.active = request.POST.get('active') == 'on'
            promotion.save()
        else:
            Promotion.objects.create(title=request.POST['title'], description=request.POST['description'], discount_percent=request.POST['discount_percent'], starts_at=request.POST['starts_at'], ends_at=request.POST['ends_at'], active=request.POST.get('active') == 'on')
        return redirect('admin_promotions')
    return render(request, 'dashboard/promotions.html', {'promotions': Promotion.objects.all().order_by('-starts_at')})


@admin_required
def invoices(request):
    issued = Order.objects.filter(invoice__isnull=False).select_related('invoice', 'user')
    return render(request, 'dashboard/invoices.html', {
        'orders': issued,
        'invoice_count': issued.count(),
        'invoice_total': issued.aggregate(total=Sum('total'))['total'] or 0,
    })


@admin_required
def invoice_detail(request, order_id):
    order = get_object_or_404(Order.objects.select_related('user', 'payment', 'invoice').prefetch_related('items__product'), id=order_id, invoice__isnull=False)
    return render(request, 'store/invoice.html', {
        'order': order,
        'invoice_available': order.payment_status == 'paid',
        'admin_view': True,
        'invoice_qr': generate_invoice_qr(request, order),
    })


@admin_required
def payment_list(request):
    from payments.views import mark_payment_paid

    if request.method == 'POST':
        order = get_object_or_404(Order.objects.select_related('payment'), id=request.POST.get('order_id'))
        if hasattr(order, 'payment'):
            mark_payment_paid(order.payment)
            django_messages.success(request, f'Payment confirmed for order #{order.id}. Invoice emailed to the customer.')
        else:
            django_messages.error(request, f'Order #{order.id} has no payment record.')
        return redirect('admin_payments')

    query = request.GET.get('q', '').strip()
    status = request.GET.get('status', 'all')

    rows = Order.objects.select_related('user', 'payment')
    if query:
        search = (
            Q(customer_name__icontains=query)
            | Q(payer_name__icontains=query)
            | Q(phone__icontains=query)
            | Q(user__first_name__icontains=query)
            | Q(user__username__icontains=query)
            | Q(user__email__icontains=query)
            | Q(payment__reference__icontains=query)
            | Q(payment__phone__icontains=query)
        )
        if query.lstrip('#').isdigit():
            search |= Q(id=int(query.lstrip('#')))
        rows = rows.filter(search).distinct()
    if status in ('paid', 'pending', 'failed'):
        rows = rows.filter(payment_status=status)

    paid = Order.objects.filter(payment_status='paid')
    pending = Order.objects.filter(payment_status='pending')
    failed = Order.objects.filter(payment_status='failed')
    page_obj = Paginator(rows.order_by('-created_at'), 10).get_page(request.GET.get('page'))
    return render(request, 'dashboard/payments.html', {
        'orders': page_obj,
        'page_obj': page_obj,
        'query': query,
        'status': status,
        'all_count': Order.objects.count(),
        'paid_total': paid.aggregate(total=Sum('total'))['total'] or 0,
        'paid_count': paid.count(),
        'pending_total': pending.aggregate(total=Sum('total'))['total'] or 0,
        'pending_count': pending.count(),
        'failed_total': failed.aggregate(total=Sum('total'))['total'] or 0,
        'failed_count': failed.count(),
    })


@admin_required
def reports(request):
    paid_orders = Order.objects.filter(payment_status='paid')
    paid_items = OrderItem.objects.filter(order__payment_status='paid')

    revenue = paid_orders.aggregate(total=Sum('total'))['total'] or 0
    paid_count = paid_orders.count()
    sales_labels, sales_values = six_month_sales(paid_orders)

    total_orders = Order.objects.count()
    status_counts = {row['status']: row['count'] for row in Order.objects.values('status').annotate(count=Count('id'))}
    payment_counts = {row['payment_status']: row['count'] for row in Order.objects.values('payment_status').annotate(count=Count('id'))}

    def share(counts, choices):
        rows = []
        for code, label in choices:
            count = counts.get(code, 0)
            rows.append({'label': label, 'count': count, 'percent': round(count * 100 / total_orders) if total_orders else 0})
        return rows

    line_total = ExpressionWrapper(F('price') * F('quantity'), output_field=DecimalField(max_digits=14, decimal_places=0))
    top_products = list(
        paid_items.values('product__name')
        .annotate(sold=Sum('quantity'), revenue=Sum(line_total))
        .order_by('-revenue')[:5]
    )

    return render(request, 'dashboard/reports.html', {
        'revenue': revenue,
        'paid_count': paid_count,
        'total_orders': total_orders,
        'average_order': round(revenue / paid_count) if paid_count else 0,
        'units_sold': paid_items.aggregate(units=Sum('quantity'))['units'] or 0,
        'sales_labels': sales_labels,
        'sales_values': sales_values,
        'status_rows': share(status_counts, Order.STATUS_CHOICES),
        'payment_rows': share(payment_counts, Order.PAYMENT_CHOICES),
        'top_products': top_products,
        'top_revenue': top_products[0]['revenue'] if top_products else 0,
    })


@admin_required
def website(request):
    settings = SiteSettings.get_settings()
    if request.method == 'POST':
        for field in (
            'business_name', 'brand_slogan', 'logo_url', 'footer_text',
            'hero_badge', 'hero_title', 'hero_highlight', 'hero_description',
            'hero_image_url', 'hero_caption', 'about_title', 'about_text',
            'phone', 'email', 'address', 'building', 'ceo_name',
            'facebook_url', 'instagram_url', 'whatsapp_url',
        ):
            setattr(settings, field, request.POST.get(field, getattr(settings, field, '')))
        if 'hero_image' in request.FILES:
            settings.hero_image = request.FILES['hero_image']
        if 'logo_image' in request.FILES:
            settings.logo_image = request.FILES['logo_image']
        settings.save()
        django_messages.success(request, 'Website settings saved successfully.')
        return redirect('admin_website')
    return render(request, 'dashboard/website.html', {'site': settings})

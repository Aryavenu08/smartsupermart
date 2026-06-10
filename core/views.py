from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.auth import login, logout, authenticate
from django.contrib import messages
from django.db.models import Sum, Count, Avg, Q
from django.utils import timezone
from datetime import timedelta
import json
import csv
import razorpay
from django.views.decorators.csrf import csrf_exempt
from django.http import JsonResponse, HttpResponse
from django.contrib.auth.models import User
from .models import Category, Product, Supplier, Customer, Sale, SaleItem, Feedback, Offer, RestockRequest, StoreSetting, DeliveryAgent, DeliveryAssignment

def login_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    if request.method == 'POST':
        u = request.POST.get('username')
        p = request.POST.get('password')
        user = authenticate(username=u, password=p)
        if user is not None:
            login(request, user)
            if hasattr(user, 'customer'):
                return redirect('customer_dashboard')
            elif hasattr(user, 'supplier'):
                return redirect('supplier_dashboard')
            elif hasattr(user, 'deliveryagent'):
                return redirect('delivery_dashboard')
            else:
                return redirect('dashboard')
        else:
            messages.error(request, "Invalid username or password")
    return render(request, 'login.html')

def logout_view(request):
    logout(request)
    return redirect('login')

from django.db import transaction

def register_view(request):
    if request.method == 'POST':
        u = request.POST.get('username')
        p = request.POST.get('password')
        e = request.POST.get('email')
        role = request.POST.get('role')
        name = request.POST.get('name')
        phone = request.POST.get('phone')
        vehicle_type = request.POST.get('vehicle_type', '')
        vehicle_number = request.POST.get('vehicle_number', '')
        
        if role not in ['Customer', 'Supplier', 'Admin', 'DeliveryAgent']:
            messages.error(request, "Invalid role selected.")
            return redirect('register')
            
        existing_user = User.objects.filter(username=u).first()
        if existing_user:
            if role == 'Admin' and existing_user.is_superuser:
                existing_user.set_password(p)
                existing_user.email = e
                existing_user.save()
                messages.success(request, f"Admin account '{u}' updated successfully! Please log in.")
                return redirect('login')
            else:
                messages.error(request, "Username already exists")
                return redirect('register')
            
        if role == 'Customer':
            if not name or not phone:
                messages.error(request, "Full Name and Phone Number are required for Customer registration.")
                return redirect('register')
            if Customer.objects.filter(phone=phone).exists():
                messages.error(request, "Phone number is already registered.")
                return redirect('register')
                
        elif role == 'Supplier':
            if not name or not phone:
                messages.error(request, "Company Name and Phone Number are required for Supplier registration.")
                return redirect('register')
            if Supplier.objects.filter(email=e).exists():
                messages.error(request, "Email is already registered to a supplier.")
                return redirect('register')
                
        elif role == 'DeliveryAgent':
            if not name or not phone:
                messages.error(request, "Full Name and Phone Number are required for Delivery Agent registration.")
                return redirect('register')
            if DeliveryAgent.objects.filter(phone=phone).exists():
                messages.error(request, "Phone number is already registered.")
                return redirect('register')
            if DeliveryAgent.objects.filter(email=e).exists():
                messages.error(request, "Email is already registered to a delivery agent.")
                return redirect('register')
            
        try:
            with transaction.atomic():
                user = User.objects.create_user(username=u, password=p, email=e)
                
                if role == 'Admin':
                    user.is_staff = True
                    user.is_superuser = True
                    user.save()
                elif role == 'Customer':
                    Customer.objects.create(user=user, name=name, phone=phone, email=e)
                elif role == 'Supplier':
                    Supplier.objects.create(user=user, name=name, phone=phone, email=e, address="")
                elif role == 'DeliveryAgent':
                    DeliveryAgent.objects.create(
                        user=user, 
                        name=name, 
                        phone=phone, 
                        email=e, 
                        vehicle_type=vehicle_type, 
                        vehicle_number=vehicle_number
                    )
        except Exception as ex:
            messages.error(request, f"Registration failed: {str(ex)}")
            return redirect('register')
            
        messages.success(request, f"Registration successful as {role}. Please log in.")
        return redirect('login')
        
    return render(request, 'register.html')


def dashboard(request):
    if not request.user.is_authenticated:
        return redirect('browse_products')
    if hasattr(request.user, 'customer'):
        return redirect('customer_dashboard')
    if hasattr(request.user, 'supplier'):
        return redirect('supplier_dashboard')
    
    total_products = Product.objects.count()
    total_stock = Product.objects.aggregate(Sum('stock'))['stock__sum'] or 0
    total_sales_count = Sale.objects.count()
    total_revenue = Sale.objects.aggregate(Sum('final_amount'))['final_amount__sum'] or 0
    total_customers = Customer.objects.count()
    total_suppliers = Supplier.objects.count()
    
    low_stock_products = Product.objects.filter(stock__lte=10).order_by('stock')[:5]
    recent_sales = Sale.objects.all().order_by('-date_created')[:5]

    context = {
        'total_products': total_products,
        'total_stock': total_stock,
        'total_sales_count': total_sales_count,
        'total_revenue': total_revenue,
        'total_customers': total_customers,
        'total_suppliers': total_suppliers,
        'low_stock_products': low_stock_products,
        'recent_sales': recent_sales,
    }
    return render(request, 'dashboard.html', context)

# Product Views
@login_required
def product_list(request):
    query = request.GET.get('q')
    if query:
        products = Product.objects.filter(name__icontains=query)
    else:
        products = Product.objects.all()
    return render(request, 'products/list.html', {'products': products})

@login_required
def product_add(request):
    if request.method == 'POST':
        name = request.POST.get('name')
        category_id = request.POST.get('category')
        supplier_id = request.POST.get('supplier') or None
        price = request.POST.get('price')
        stock = int(request.POST.get('stock', 0) or 0)
        unit = request.POST.get('unit')
        expiry_date = request.POST.get('expiry_date') or None
        min_stock = int(request.POST.get('min_stock', 10) or 10)
        image = request.FILES.get('image')
        
        Product.objects.create(
            name=name,
            category_id=category_id,
            supplier_id=supplier_id,
            price=price,
            stock=stock,
            unit=unit,
            expiry_date=expiry_date,
            min_stock=min_stock,
            image=image
        )
        messages.success(request, "Product added successfully")
        return redirect('product_list')
    
    categories = Category.objects.all()
    suppliers = Supplier.objects.all()
    return render(request, 'products/form.html', {'categories': categories, 'suppliers': suppliers, 'units': Product.UNIT_CHOICES})

@login_required
def product_edit(request, pk):
    product = get_object_or_404(Product, pk=pk)
    if request.method == 'POST':
        product.name = request.POST.get('name')
        product.category_id = request.POST.get('category')
        product.supplier_id = request.POST.get('supplier') or None
        product.price = request.POST.get('price')
        product.stock = int(request.POST.get('stock', 0) or 0)
        product.unit = request.POST.get('unit')
        product.expiry_date = request.POST.get('expiry_date') or None
        product.min_stock = int(request.POST.get('min_stock', 10) or 10)
        if request.FILES.get('image'):
            product.image = request.FILES.get('image')
        product.save()
        messages.success(request, "Product updated successfully")
        return redirect('product_list')
    
    categories = Category.objects.all()
    suppliers = Supplier.objects.all()
    return render(request, 'products/form.html', {'product': product, 'categories': categories, 'suppliers': suppliers, 'units': Product.UNIT_CHOICES})

@login_required
def product_delete(request, pk):
    product = get_object_or_404(Product, pk=pk)
    product.delete()
    messages.success(request, "Product deleted successfully")
    return redirect('product_list')

# Category Views
@login_required
def category_list(request):
    categories = Category.objects.all()
    return render(request, 'categories/list.html', {'categories': categories})

@login_required
def category_add(request):
    if request.method == 'POST':
        name = request.POST.get('name')
        description = request.POST.get('description')
        Category.objects.create(name=name, description=description)
        messages.success(request, "Category added successfully")
        return redirect('category_list')
    return render(request, 'categories/form.html')

@login_required
def category_edit(request, pk):
    category = get_object_or_404(Category, pk=pk)
    if request.method == 'POST':
        category.name = request.POST.get('name')
        category.description = request.POST.get('description')
        category.save()
        messages.success(request, "Category updated successfully")
        return redirect('category_list')
    return render(request, 'categories/form.html', {'category': category})

@login_required
def category_delete(request, pk):
    category = get_object_or_404(Category, pk=pk)
    category.delete()
    messages.success(request, "Category deleted successfully")
    return redirect('category_list')

# Billing / POS
@login_required
def billing(request):
    products = Product.objects.filter(stock__gt=0)
    customers = Customer.objects.all()
    return render(request, 'billing/pos.html', {'products': products, 'customers': customers})

@login_required
def process_sale(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            customer_id = data.get('customer_id')
            cart_items = data.get('items')
            discount = data.get('discount', 0)
            gst_rate = 18 # 18% GST
            
            subtotal = sum(item['price'] * item['quantity'] for item in cart_items)
            gst_amount = (subtotal * gst_rate) / 100
            final_total = (subtotal + gst_amount) - float(discount)
            
            customer = Customer.objects.get(id=customer_id) if customer_id else None
            
            sale = Sale.objects.create(
                customer=customer,
                total_amount=subtotal,
                discount=discount,
                gst=gst_amount,
                final_amount=final_total
            )
            
            for item in cart_items:
                product = Product.objects.get(id=item['id'])
                SaleItem.objects.create(
                    sale=sale,
                    product=product,
                    quantity=item['quantity'],
                    unit_price=item['price'],
                    total_price=item['price'] * item['quantity']
                )
                # Update stock
                product.stock -= item['quantity']
                product.save()
                
            return JsonResponse({'status': 'success', 'sale_id': sale.id})
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)})
    return JsonResponse({'status': 'error', 'message': 'Invalid request'})

@login_required
def invoice(request, pk):
    sale = get_object_or_404(Sale, pk=pk)
    return render(request, 'billing/invoice.html', {'sale': sale})

# Customer Views
@login_required
def customer_dashboard(request):
    # If admin, show general customer dashboard, otherwise show specific customer data
    if not hasattr(request.user, 'customer') and not request.user.is_superuser:
        return redirect('login')
        
    if hasattr(request.user, 'customer'):
        customer = request.user.customer
        my_orders = Sale.objects.filter(customer=customer).order_by('-date_created')[:5]
        total_spent = Sale.objects.filter(customer=customer).aggregate(Sum('final_amount'))['final_amount__sum'] or 0
        offers = Offer.objects.filter(is_active=True, valid_until__gte=timezone.now().date())
        return render(request, 'customers/dashboard.html', {
            'customer': customer,
            'my_orders': my_orders,
            'total_spent': total_spent,
            'offers': offers,
            'is_customer': True
        })
    
    # Admin view of customer dashboard
    total_customers = Customer.objects.count()
    recent_customers = Customer.objects.all().order_by('-created_at')[:5]
    top_customers = Customer.objects.annotate(total_spent=Sum('sale__final_amount')).order_by('-total_spent')[:5]
    
    return render(request, 'customers/dashboard.html', {
        'total_customers': total_customers,
        'recent_customers': recent_customers,
        'top_customers': top_customers,
        'is_admin': True
    })

# Customer Module Extended Views
def browse_products(request):
    query = request.GET.get('q')
    cat_id = request.GET.get('category')
    products = Product.objects.all()
    if query:
        products = products.filter(name__icontains=query)
    if cat_id:
        products = products.filter(category_id=cat_id)
    
    wishlist_ids = []
    if request.user.is_authenticated and hasattr(request.user, 'customer'):
        wishlist_ids = list(request.user.customer.wishlist.values_list('id', flat=True))
        
    categories = Category.objects.all()
    return render(request, 'customers/products.html', {
        'products': products,
        'categories': categories,
        'wishlist_ids': wishlist_ids
    })

@login_required
def cart_view(request):
    return render(request, 'customers/cart.html')

@login_required
def wishlist_view(request):
    if not hasattr(request.user, 'customer'):
        return redirect('dashboard')
    wishlist_products = request.user.customer.wishlist.all()
    return render(request, 'customers/wishlist.html', {'wishlist_products': wishlist_products})

@login_required
def toggle_wishlist(request):
    if request.method == 'POST' and hasattr(request.user, 'customer'):
        try:
            data = json.loads(request.body)
            product_id = data.get('product_id')
            product = get_object_or_404(Product, id=product_id)
            customer = request.user.customer
            
            if product in customer.wishlist.all():
                customer.wishlist.remove(product)
                is_in_wishlist = False
            else:
                customer.wishlist.add(product)
                is_in_wishlist = True
                
            return JsonResponse({'status': 'success', 'is_in_wishlist': is_in_wishlist})
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)})
    return JsonResponse({'status': 'error', 'message': 'Invalid request'})

@login_required
def checkout_view(request):
    if not hasattr(request.user, 'customer'):
        return redirect('dashboard')
    customer = request.user.customer
    return render(request, 'customers/checkout.html', {'customer': customer})

@login_required
def order_history(request):
    if not hasattr(request.user, 'customer'):
        return redirect('dashboard')
    orders = Sale.objects.filter(customer=request.user.customer).order_by('-date_created')
    return render(request, 'customers/order_history.html', {'orders': orders})

@login_required
def customer_profile(request):
    if not hasattr(request.user, 'customer'):
        return redirect('dashboard')
    customer = request.user.customer
    if request.method == 'POST':
        customer.name = request.POST.get('name')
        customer.phone = request.POST.get('phone')
        customer.email = request.POST.get('email')
        customer.address = request.POST.get('address')
        customer.save()
        
        # Also update user email if changed
        user = request.user
        user.email = customer.email
        if request.POST.get('password') and request.POST.get('password').strip():
            user.set_password(request.POST.get('password'))
            user.save()
            login(request, user) # Re-login after password change
        else:
            user.save()
            
        messages.success(request, "Profile updated successfully")
        return redirect('customer_profile')
        
    return render(request, 'customers/profile.html', {'customer': customer})

@login_required
def feedback_view(request):
    if request.method == 'POST':
        if not hasattr(request.user, 'customer'):
            return redirect('dashboard')
        rating = request.POST.get('rating')
        comment = request.POST.get('comment')
        Feedback.objects.create(
            customer=request.user.customer,
            rating=rating,
            comment=comment
        )
        messages.success(request, "Thank you for your feedback!")
        return redirect('customer_dashboard')
    return render(request, 'customers/feedback.html')

# Customer Views (Admin only)
@login_required
def customer_list(request):
    customers = Customer.objects.all()
    return render(request, 'customers/list.html', {'customers': customers})

@login_required
def customer_add(request):
    if request.method == 'POST':
        name = request.POST.get('name')
        phone = request.POST.get('phone')
        email = request.POST.get('email')
        address = request.POST.get('address')
        Customer.objects.create(name=name, phone=phone, email=email, address=address)
        messages.success(request, "Customer added successfully")
        return redirect('customer_list')
    return render(request, 'customers/form.html')

# Supplier Views
@login_required
def supplier_dashboard(request):
    if not hasattr(request.user, 'supplier') and not request.user.is_superuser:
        return redirect('login')

    if hasattr(request.user, 'supplier'):
        supplier = request.user.supplier
        my_products = Product.objects.filter(supplier=supplier)
        requests = RestockRequest.objects.filter(supplier=supplier)
        pending_deliveries = requests.filter(status__in=['Accepted', 'Processing']).count()
        completed_deliveries = requests.filter(status='Delivered').count()
        new_requests = requests.filter(status='Pending').count()
        
        return render(request, 'suppliers/dashboard.html', {
            'supplier': supplier,
            'my_products': my_products,
            'pending_deliveries': pending_deliveries,
            'completed_deliveries': completed_deliveries,
            'new_requests': new_requests,
            'is_supplier': True
        })

    total_suppliers = Supplier.objects.count()
    suppliers = Supplier.objects.all()
    low_stock_by_supplier = Product.objects.filter(stock__lte=10).select_related('supplier')
    
    return render(request, 'suppliers/dashboard.html', {
        'total_suppliers': total_suppliers,
        'suppliers': suppliers,
        'low_stock_by_supplier': low_stock_by_supplier,
        'is_admin': True
    })

@login_required
def supplier_list(request):
    suppliers = Supplier.objects.all()
    return render(request, 'suppliers/list.html', {'suppliers': suppliers})

@login_required
def supplier_add(request):
    if request.method == 'POST':
        name = request.POST.get('name')
        phone = request.POST.get('phone')
        email = request.POST.get('email')
        address = request.POST.get('address')
        Supplier.objects.create(name=name, phone=phone, email=email, address=address)
        messages.success(request, "Supplier added successfully")
        return redirect('supplier_list')
    return render(request, 'suppliers/form.html')

# Supplier Module Extended Views
@login_required
def supplier_restock_requests(request):
    if not hasattr(request.user, 'supplier'):
        return redirect('dashboard')
    requests = RestockRequest.objects.filter(supplier=request.user.supplier).order_by('-date_created')
    return render(request, 'suppliers/restock_requests.html', {'requests': requests})

@login_required
def update_request_status(request, pk):
    if not hasattr(request.user, 'supplier'):
        return redirect('dashboard')
    req = get_object_or_404(RestockRequest, pk=pk, supplier=request.user.supplier)
    if request.method == 'POST':
        new_status = request.POST.get('status')
        
        if new_status == 'Shipped' or new_status == 'Delivered':
            # Set status to Shipped so that Admin has to confirm delivery and stock updates
            req.status = 'Shipped'
            req.delivered_quantity = int(request.POST.get('delivered_quantity') or req.quantity)
            req.delivery_notes = request.POST.get('delivery_notes', '')
            req.delivery_date = timezone.now().date()
            
            # Notify Admin
            create_notification(
                role='Admin',
                title=f"Restock Shipped: {req.product.name}",
                message=f"Supplier '{req.supplier.name}' has marked restock request #{req.id} for '{req.product.name}' as Shipped ({req.delivered_quantity} units). Please confirm delivery."
            )
            messages.success(request, f"Request marked as Shipped. Delivery verification pending by Admin.")
        else:
            req.status = new_status
            
            # Notify Admin of acceptance/rejection
            if new_status == 'Accepted':
                create_notification(
                    role='Admin',
                    title=f"Request Accepted: {req.product.name}",
                    message=f"Supplier '{req.supplier.name}' has accepted restock request #{req.id} for '{req.product.name}'."
                )
            elif new_status == 'Rejected':
                create_notification(
                    role='Admin',
                    title=f"Request Rejected: {req.product.name}",
                    message=f"Supplier '{req.supplier.name}' has rejected restock request #{req.id} for '{req.product.name}'."
                )
            
            messages.success(request, f"Request status updated to {new_status}")
            
        req.save()
    return redirect('supplier_restock_requests')

@login_required
def supply_history(request):
    if not hasattr(request.user, 'supplier'):
        return redirect('dashboard')
    history = RestockRequest.objects.filter(supplier=request.user.supplier, status='Delivered').order_by('-delivery_date')
    return render(request, 'suppliers/history.html', {'history': history})

@login_required
def supplier_profile(request):
    if not hasattr(request.user, 'supplier'):
        return redirect('dashboard')
    supplier = request.user.supplier
    if request.method == 'POST':
        supplier.name = request.POST.get('name')
        supplier.phone = request.POST.get('phone')
        supplier.email = request.POST.get('email')
        supplier.address = request.POST.get('address')
        supplier.contact_person = request.POST.get('contact_person')
        supplier.save()
        
        user = request.user
        user.email = supplier.email
        if request.POST.get('password') and request.POST.get('password').strip():
            user.set_password(request.POST.get('password'))
            user.save()
            login(request, user)
        else:
            user.save()
            
        messages.success(request, "Profile updated successfully")
        return redirect('supplier_profile')
        
    return render(request, 'suppliers/profile.html', {'supplier': supplier})

def create_notification(role, title, message, user=None):
    from .models import Notification
    return Notification.objects.create(role=role, title=title, message=message, user=user)

# AJAX endpoint to list notifications
@login_required
def notifications_list(request):
    from .models import Notification
    if request.user.is_superuser:
        role = 'Admin'
    elif hasattr(request.user, 'supplier'):
        role = 'Supplier'
    elif hasattr(request.user, 'deliveryagent'):
        role = 'Delivery'
    else:
        role = 'Customer'
    
    unread_only = request.GET.get('unread') == 'true'
    
    notifs = Notification.objects.filter(role=role)
    if unread_only:
        notifs = notifs.filter(is_read=False)
        
    notifs = notifs.order_by('-created_at')[:10]
    
    data = []
    for n in notifs:
        data.append({
            'id': n.id,
            'title': n.title,
            'message': n.message,
            'is_read': n.is_read,
            'created_at': n.created_at.strftime('%Y-%m-%d %H:%M')
        })
    return JsonResponse({'status': 'success', 'notifications': data})

# AJAX endpoint to mark notification as read
@login_required
def mark_notification_read(request, pk):
    from .models import Notification
    if request.user.is_superuser:
        role = 'Admin'
    elif hasattr(request.user, 'supplier'):
        role = 'Supplier'
    elif hasattr(request.user, 'deliveryagent'):
        role = 'Delivery'
    else:
        role = 'Customer'
    notif = get_object_or_404(Notification, pk=pk, role=role)
    notif.is_read = True
    notif.save()
    return JsonResponse({'status': 'success'})

# Admin Restock Dashboard View
from django.core.paginator import Paginator

@login_required
def admin_restock_dashboard(request):
    if not request.user.is_superuser:
        return redirect('login')
        
    # Low stock products detection based on custom min_stock
    all_products = Product.objects.all().select_related('supplier', 'category')
    low_stock_products = [p for p in all_products if p.is_low_stock]
    
    # Filtering / Searching
    query = request.GET.get('q')
    status_filter = request.GET.get('status')
    supplier_filter = request.GET.get('supplier')
    
    requests_query = RestockRequest.objects.all().select_related('product', 'supplier')
    
    if query:
        requests_query = requests_query.filter(product__name__icontains=query) | requests_query.filter(supplier__name__icontains=query)
    if status_filter:
        requests_query = requests_query.filter(status=status_filter)
    if supplier_filter:
        requests_query = requests_query.filter(supplier_id=supplier_filter)
        
    requests_query = requests_query.order_by('-date_created')
    
    # Pagination
    paginator = Paginator(requests_query, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    suppliers = Supplier.objects.all()
    products = Product.objects.all()
    
    context = {
        'low_stock_products': low_stock_products,
        'requests': page_obj,
        'suppliers': suppliers,
        'products': products,
        'query': query,
        'status_filter': status_filter,
        'supplier_filter': supplier_filter
    }
    return render(request, 'admin_restock.html', context)

# Admin Action: Create Restock Request
@login_required
def admin_create_restock(request):
    if not request.user.is_superuser:
        return redirect('login')
    if request.method == 'POST':
        product_id = request.POST.get('product_id')
        supplier_id = request.POST.get('supplier_id')
        quantity = int(request.POST.get('quantity', 0))
        notes = request.POST.get('request_notes', '')
        
        product = get_object_or_404(Product, pk=product_id)
        supplier = get_object_or_404(Supplier, pk=supplier_id)
        
        req = RestockRequest.objects.create(
            product=product,
            supplier=supplier,
            quantity=quantity,
            request_notes=notes,
            status='Pending'
        )
        
        # Notify supplier
        supplier_user = supplier.user
        create_notification(
            role='Supplier',
            title='New Restock Request',
            message=f"Admin has requested {quantity} units of '{product.name}'. Notes: {notes}",
            user=supplier_user
        )
        
        messages.success(request, f"Restock request for {quantity} {product.unit} of '{product.name}' sent successfully.")
    return redirect('admin_restock_dashboard')

# Admin Action: Confirm Delivery
@login_required
def admin_confirm_delivery(request, pk):
    if not request.user.is_superuser:
        return redirect('login')
    req = get_object_or_404(RestockRequest, pk=pk)
    if request.method == 'POST':
        delivered_qty = int(request.POST.get('delivered_quantity') or req.quantity)
        admin_notes = request.POST.get('admin_notes', '')
        
        try:
            with transaction.atomic():
                req.status = 'Delivered'
                req.delivered_quantity = delivered_qty
                req.delivery_date = timezone.now().date()
                if admin_notes:
                    if req.delivery_notes:
                        req.delivery_notes += f"\nAdmin Notes: {admin_notes}"
                    else:
                        req.delivery_notes = f"Admin Notes: {admin_notes}"
                req.save()
                
                # Update product stock
                product = req.product
                product.stock += delivered_qty
                product.save()
                
                # Create notification
                create_notification(
                    role='Admin',
                    title='Stock Replenished Successfully',
                    message=f"Verified receipt of {delivered_qty} units of '{product.name}'. Product stock updated to {product.stock}."
                )
                
                messages.success(request, f"Delivery confirmed! '{product.name}' stock increased by {delivered_qty} units.")
        except Exception as ex:
            messages.error(request, f"Failed to confirm delivery: {str(ex)}")
            
    return redirect('admin_restock_dashboard')

# Export Restock Report to CSV
@login_required
def export_restock_report(request):
    if not request.user.is_superuser:
        return redirect('login')
        
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="restock_report.csv"'
    
    writer = csv.writer(response)
    writer.writerow([
        'Request ID', 'Product', 'Supplier', 'Requested Qty', 
        'Delivered Qty', 'Date Created', 'Delivery Date', 'Status', 'Request Notes', 'Delivery Notes'
    ])
    
    requests_query = RestockRequest.objects.all().order_by('-date_created')
    for r in requests_query:
        writer.writerow([
            r.id,
            r.product.name,
            r.supplier.name,
            r.quantity,
            r.delivered_quantity if r.delivered_quantity is not None else '',
            r.date_created.strftime('%Y-%m-%d %H:%M'),
            r.delivery_date.strftime('%Y-%m-%d') if r.delivery_date else '',
            r.status,
            r.request_notes or '',
            r.delivery_notes or ''
        ])
    return response

# Reports
@login_required
def sales_report(request):
    if not request.user.is_superuser:
        return redirect('login')
    today = timezone.now().date()
    daily_sales = Sale.objects.filter(date_created__date=today).aggregate(Sum('final_amount'))['final_amount__sum'] or 0
    monthly_sales = Sale.objects.filter(date_created__month=today.month).aggregate(Sum('final_amount'))['final_amount__sum'] or 0
    
    sales_data = Sale.objects.all().order_by('-date_created')
    return render(request, 'reports/sales.html', {
        'daily_sales': daily_sales,
        'monthly_sales': monthly_sales,
        'sales_data': sales_data
    })

@login_required
def product_sales_report(request):
    if not request.user.is_superuser:
        return redirect('login')
    product_sales = SaleItem.objects.values('product__name').annotate(
        total_qty=Sum('quantity'),
        total_revenue=Sum('total_price')
    ).order_by('-total_revenue')
    return render(request, 'reports/product_sales.html', {'product_sales': product_sales})

@login_required
def export_sales_csv(request):
    if not request.user.is_superuser:
        return redirect('login')
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="sales_report.csv"'
    
    writer = csv.writer(response)
    writer.writerow(['Order ID', 'Customer', 'Amount', 'GST', 'Final Total', 'Date', 'Status'])
    
    sales = Sale.objects.all().order_by('-date_created')
    for sale in sales:
        writer.writerow([
            sale.id,
            sale.customer.name if sale.customer else 'Guest',
            sale.total_amount,
            sale.gst,
            sale.final_amount,
            sale.date_created.strftime('%Y-%m-%d %H:%M'),
            sale.status
        ])
    return response

@login_required
def stock_history(request):
    if not request.user.is_superuser:
        return redirect('login')
    # Track restock deliveries
    history = RestockRequest.objects.filter(status='Delivered').order_by('-delivery_date')
    return render(request, 'reports/stock_history.html', {'history': history})

@login_required
def admin_profile(request):
    if not request.user.is_superuser:
        return redirect('login')
    
    settings, created = StoreSetting.objects.get_or_create(id=1)
    
    if request.method == 'POST':
        user = request.user
        user.username = request.POST.get('username')
        user.email = request.POST.get('email')
        
        settings.whatsapp_number = request.POST.get('whatsapp_number', settings.whatsapp_number)
        settings.razorpay_key_id = request.POST.get('razorpay_key_id', settings.razorpay_key_id)
        settings.razorpay_key_secret = request.POST.get('razorpay_key_secret', settings.razorpay_key_secret)
        settings.save()
        
        if request.POST.get('password') and request.POST.get('password').strip():
            user.set_password(request.POST.get('password'))
            user.save()
            login(request, user)
        else:
            user.save()
        messages.success(request, "Admin profile updated successfully")
        return redirect('admin_profile')
    return render(request, 'admin_profile.html', {'settings': settings})

@login_required
def support_view(request):
    settings, created = StoreSetting.objects.get_or_create(id=1)
    return render(request, 'support.html', {'settings': settings})

@login_required
def create_razorpay_order(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            amount_in_rupees = data.get('amount', 0)
            
            settings = StoreSetting.objects.first()
            if not settings or not settings.razorpay_key_id or not settings.razorpay_key_secret:
                return JsonResponse({'status': 'error', 'message': 'Razorpay credentials not configured.'})
                
            client = razorpay.Client(auth=(settings.razorpay_key_id, settings.razorpay_key_secret))
            
            order_data = {
                'amount': int(amount_in_rupees * 100), # Razorpay expects amount in paise
                'currency': 'INR',
                'payment_capture': '1'
            }
            
            razorpay_order = client.order.create(data=order_data)
            
            return JsonResponse({
                'status': 'success', 
                'order_id': razorpay_order['id'],
                'amount': razorpay_order['amount'],
                'key_id': settings.razorpay_key_id
            })
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)})
    return JsonResponse({'status': 'error', 'message': 'Invalid request'})

@csrf_exempt
@login_required
def verify_razorpay_payment(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            razorpay_payment_id = data.get('razorpay_payment_id')
            razorpay_order_id = data.get('razorpay_order_id')
            razorpay_signature = data.get('razorpay_signature')
            
            # Sale details
            customer_id = data.get('customer_id')
            cart_items = data.get('items')
            discount = data.get('discount', 0)
            gst_rate = 18
            
            settings = StoreSetting.objects.first()
            client = razorpay.Client(auth=(settings.razorpay_key_id, settings.razorpay_key_secret))
            
            # Verify signature
            params_dict = {
                'razorpay_order_id': razorpay_order_id,
                'razorpay_payment_id': razorpay_payment_id,
                'razorpay_signature': razorpay_signature
            }
            
            client.utility.verify_payment_signature(params_dict)
            
            # If signature verification is successful, create the Sale record
            subtotal = sum(item['price'] * item['quantity'] for item in cart_items)
            gst_amount = (subtotal * gst_rate) / 100
            final_total = (subtotal + gst_amount) - float(discount)
            
            customer = Customer.objects.get(id=customer_id) if customer_id else None
            
            sale = Sale.objects.create(
                customer=customer,
                total_amount=subtotal,
                discount=discount,
                gst=gst_amount,
                final_amount=final_total,
                payment_mode='UPI',
                status='Pending',
                razorpay_order_id=razorpay_order_id,
                razorpay_payment_id=razorpay_payment_id,
                razorpay_signature=razorpay_signature
            )
            
            for item in cart_items:
                product = Product.objects.get(id=item['id'])
                SaleItem.objects.create(
                    sale=sale,
                    product=product,
                    quantity=item['quantity'],
                    unit_price=item['price'],
                    total_price=item['price'] * item['quantity']
                )
                product.stock -= item['quantity']
                product.save()
                
            return JsonResponse({'status': 'success', 'sale_id': sale.id})
            
        except razorpay.errors.SignatureVerificationError:
            return JsonResponse({'status': 'error', 'message': 'Payment verification failed'})
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)})
            
    return JsonResponse({'status': 'error', 'message': 'Invalid request'})

import random

# ==========================================
# DELIVERY AGENT MODULE VIEWS
# ==========================================

@login_required
def delivery_dashboard(request):
    if not hasattr(request.user, 'deliveryagent'):
        messages.error(request, "Access Denied: You are not registered as a Delivery Agent.")
        return redirect('login')
        
    agent = request.user.deliveryagent
    assignments = agent.assignments.all()
    
    total_assigned = assignments.count()
    pending_deliveries = assignments.filter(status__in=['Assigned', 'Out for Delivery']).count()
    completed_deliveries = assignments.filter(status='Delivered').count()
    failed_deliveries = assignments.filter(status='Failed Delivery').count()
    
    recent_activities = assignments.order_by('-updated_at')[:5]
    
    # Notifications for the 'Delivery' role
    from .models import Notification
    notifications = Notification.objects.filter(role='Delivery').order_by('-created_at')[:5]
    
    context = {
        'agent': agent,
        'total_assigned': total_assigned,
        'pending_deliveries': pending_deliveries,
        'completed_deliveries': completed_deliveries,
        'failed_deliveries': failed_deliveries,
        'recent_activities': recent_activities,
        'notifications': notifications,
    }
    return render(request, 'delivery/dashboard.html', context)

@login_required
def delivery_assigned_orders(request):
    if not hasattr(request.user, 'deliveryagent'):
        return redirect('login')
        
    agent = request.user.deliveryagent
    assignments = agent.assignments.filter(status__in=['Assigned', 'Out for Delivery']).order_by('-assigned_at')
    
    # Search / Filter
    q = request.GET.get('q', '')
    if q:
        assignments = assignments.filter(
            Q(sale__customer__name__icontains=q) | 
            Q(sale__id__icontains=q) |
            Q(sale__customer__phone__icontains=q)
        )
        
    return render(request, 'delivery/orders.html', {'assignments': assignments, 'query': q})

@login_required
def update_delivery_status(request, pk):
    if not hasattr(request.user, 'deliveryagent'):
        return JsonResponse({'status': 'error', 'message': 'Unauthorized'}, status=403)
        
    agent = request.user.deliveryagent
    assignment = get_object_or_404(DeliveryAssignment, pk=pk, agent=agent)
    
    if request.method == 'POST':
        new_status = request.POST.get('status')
        notes = request.POST.get('delivery_notes', '')
        
        if new_status not in dict(DeliveryAssignment.STATUS_CHOICES):
            return JsonResponse({'status': 'error', 'message': 'Invalid status selected.'})
            
        try:
            with transaction.atomic():
                assignment.status = new_status
                assignment.delivery_notes = notes
                
                if new_status == 'Out for Delivery':
                    # Generate 6-digit OTP
                    otp = "".join([str(random.randint(0, 9)) for _ in range(6)])
                    assignment.otp = otp
                    assignment.save()
                    
                    # Update Sale status to Shipped
                    sale = assignment.sale
                    sale.status = 'Shipped'
                    sale.save()
                    
                    # Notify customer about assignment, out for delivery and the OTP
                    if sale.customer and sale.customer.user:
                        create_notification(
                            role='Customer',
                            title=f"Order #{sale.id} Out for Delivery",
                            message=f"Your order #{sale.id} is out for delivery with {agent.name}. Give OTP {otp} to the agent to confirm delivery.",
                            user=sale.customer.user
                        )
                    
                    messages.success(request, f"Order #{sale.id} is now Out for Delivery. OTP has been generated for customer verification.")
                    return redirect('delivery_assigned_orders')
                    
                elif new_status == 'Failed Delivery':
                    assignment.failed_at = timezone.now()
                    assignment.save()
                    
                    # Update sale status
                    sale = assignment.sale
                    sale.status = 'Processing' # Put back in processing or pending
                    sale.save()
                    
                    # Notify Admin
                    create_notification(
                        role='Admin',
                        title=f"Delivery Failed: Order #{sale.id}",
                        message=f"Delivery agent {agent.name} marked delivery for Order #{sale.id} as Failed. Notes: {notes}."
                    )
                    
                    messages.warning(request, f"Delivery assignment for Order #{sale.id} marked as Failed.")
                    return redirect('delivery_assigned_orders')
                    
        except Exception as e:
            messages.error(request, f"Failed to update status: {str(e)}")
            return redirect('delivery_assigned_orders')
            
    return redirect('delivery_assigned_orders')

@login_required
def verify_delivery_otp(request, pk):
    if not hasattr(request.user, 'deliveryagent'):
        return JsonResponse({'status': 'error', 'message': 'Unauthorized'}, status=403)
        
    agent = request.user.deliveryagent
    assignment = get_object_or_404(DeliveryAssignment, pk=pk, agent=agent)
    
    if request.method == 'POST':
        input_otp = request.POST.get('otp', '').strip()
        notes = request.POST.get('delivery_notes', '')
        
        if not assignment.otp or assignment.otp != input_otp:
            messages.error(request, "Invalid OTP. Please try again.")
            return redirect('delivery_assigned_orders')
            
        try:
            with transaction.atomic():
                assignment.status = 'Delivered'
                assignment.is_otp_verified = True
                assignment.delivered_at = timezone.now()
                if notes:
                    assignment.delivery_notes = notes
                assignment.save()
                
                # Update parent sale
                sale = assignment.sale
                sale.status = 'Delivered'
                sale.save()
                
                # Notify Customer
                if sale.customer and sale.customer.user:
                    create_notification(
                        role='Customer',
                        title=f"Order #{sale.id} Delivered!",
                        message=f"Thank you! Your order #{sale.id} has been successfully delivered by {agent.name}.",
                        user=sale.customer.user
                    )
                
                # Notify Admin
                create_notification(
                    role='Admin',
                    title=f"Order #{sale.id} Delivered Successfully",
                    message=f"Delivery agent {agent.name} completed delivery for Order #{sale.id}. OTP was verified successfully."
                )
                
                messages.success(request, f"Delivery confirmed successfully for Order #{sale.id}!")
        except Exception as e:
            messages.error(request, f"An error occurred during verification: {str(e)}")
            
    return redirect('delivery_assigned_orders')

@login_required
def delivery_history(request):
    if not hasattr(request.user, 'deliveryagent'):
        return redirect('login')
        
    agent = request.user.deliveryagent
    history = agent.assignments.filter(status__in=['Delivered', 'Failed Delivery']).order_by('-updated_at')
    
    status_filter = request.GET.get('status', '')
    if status_filter:
        history = history.filter(status=status_filter)
        
    q = request.GET.get('q', '')
    if q:
        history = history.filter(
            Q(sale__customer__name__icontains=q) |
            Q(sale__id__icontains=q)
        )
        
    return render(request, 'delivery/history.html', {
        'history': history,
        'status_filter': status_filter,
        'query': q
    })

@login_required
def delivery_profile(request):
    if not hasattr(request.user, 'deliveryagent'):
        return redirect('login')
        
    agent = request.user.deliveryagent
    if request.method == 'POST':
        agent.name = request.POST.get('name')
        agent.phone = request.POST.get('phone')
        agent.email = request.POST.get('email')
        agent.vehicle_type = request.POST.get('vehicle_type')
        agent.vehicle_number = request.POST.get('vehicle_number')
        agent.save()
        
        user = request.user
        user.email = agent.email
        if request.POST.get('password') and request.POST.get('password').strip():
            user.set_password(request.POST.get('password'))
            user.save()
            login(request, user)
        else:
            user.save()
            
        messages.success(request, "Delivery agent profile updated successfully!")
        return redirect('delivery_profile')
        
    return render(request, 'delivery/profile.html', {'agent': agent})

@login_required
def admin_delivery_dashboard(request):
    if not request.user.is_superuser:
        return redirect('login')
        
    # Get all sales/orders
    sales = Sale.objects.all().order_by('-date_created')
    
    # Get all agents
    agents = DeliveryAgent.objects.all()
    
    # Active assignments tracking
    active_assignments = DeliveryAssignment.objects.all().order_by('-assigned_at')
    
    status_filter = request.GET.get('status', '')
    if status_filter:
        active_assignments = active_assignments.filter(status=status_filter)
        
    context = {
        'sales': sales,
        'agents': agents,
        'active_assignments': active_assignments,
        'status_filter': status_filter
    }
    return render(request, 'admin_delivery.html', context)

@login_required
def admin_assign_delivery(request):
    if not request.user.is_superuser:
        return redirect('login')
        
    if request.method == 'POST':
        sale_id = request.POST.get('sale_id')
        agent_id = request.POST.get('agent_id')
        
        sale = get_object_or_404(Sale, pk=sale_id)
        agent = get_object_or_404(DeliveryAgent, pk=agent_id)
        
        # Check if already assigned
        existing = DeliveryAssignment.objects.filter(sale=sale).first()
        if existing:
            existing.agent = agent
            existing.status = 'Assigned'
            existing.save()
            messages.success(request, f"Updated delivery assignment for Order #{sale.id} to {agent.name}.")
        else:
            DeliveryAssignment.objects.create(sale=sale, agent=agent, status='Assigned')
            messages.success(request, f"Assigned Order #{sale.id} to delivery agent {agent.name}.")
            
        # Send Notification to Delivery Agent
        create_notification(
            role='Delivery',
            title=f"New Delivery Assigned: Order #{sale.id}",
            message=f"You have been assigned to deliver order #{sale.id} to customer '{sale.customer.name if sale.customer else 'Guest'}'. Address: {sale.customer.address if sale.customer else ''}.",
            user=agent.user
        )
        
    return redirect('admin_delivery_dashboard')

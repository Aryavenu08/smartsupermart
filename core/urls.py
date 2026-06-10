from django.urls import path
from . import views

urlpatterns = [
    path('login/', views.login_view, name='login'),
    path('register/', views.register_view, name='register'),
    path('logout/', views.logout_view, name='logout'),
    path('', views.dashboard, name='dashboard'),
    
    # Products
    path('products/', views.product_list, name='product_list'),
    path('products/add/', views.product_add, name='product_add'),
    path('products/edit/<int:pk>/', views.product_edit, name='product_edit'),
    path('products/delete/<int:pk>/', views.product_delete, name='product_delete'),
    
    # Categories
    path('categories/', views.category_list, name='category_list'),
    path('categories/add/', views.category_add, name='category_add'),
    path('categories/edit/<int:pk>/', views.category_edit, name='category_edit'),
    path('categories/delete/<int:pk>/', views.category_delete, name='category_delete'),
    
    # Billing
    path('billing/', views.billing, name='billing'),
    path('billing/process/', views.process_sale, name='process_sale'),
    path('billing/razorpay/create_order/', views.create_razorpay_order, name='create_razorpay_order'),
    path('billing/razorpay/verify_payment/', views.verify_razorpay_payment, name='verify_razorpay_payment'),
    path('billing/invoice/<int:pk>/', views.invoice, name='invoice'),
    
    # Customers
    path('customers/dashboard/', views.customer_dashboard, name='customer_dashboard'),
    path('customers/products/', views.browse_products, name='browse_products'),
    path('customers/cart/', views.cart_view, name='cart_view'),
    path('customers/wishlist/', views.wishlist_view, name='wishlist_view'),
    path('customers/wishlist/toggle/', views.toggle_wishlist, name='toggle_wishlist'),
    path('customers/checkout/', views.checkout_view, name='checkout'),
    path('customers/orders/', views.order_history, name='order_history'),
    path('customers/profile/', views.customer_profile, name='customer_profile'),
    path('customers/feedback/', views.feedback_view, name='feedback'),
    path('customers/', views.customer_list, name='customer_list'),
    path('customers/add/', views.customer_add, name='customer_add'),
    
    # Suppliers
    path('suppliers/dashboard/', views.supplier_dashboard, name='supplier_dashboard'),
    path('suppliers/requests/', views.supplier_restock_requests, name='supplier_restock_requests'),
    path('suppliers/requests/update/<int:pk>/', views.update_request_status, name='update_request_status'),
    path('suppliers/history/', views.supply_history, name='supply_history'),
    path('suppliers/profile/', views.supplier_profile, name='supplier_profile'),
    path('suppliers/', views.supplier_list, name='supplier_list'),
    path('suppliers/add/', views.supplier_add, name='supplier_add'),
    
    # Admin Actions & Settings
    path('management/restock/', views.admin_restock_dashboard, name='admin_restock_dashboard'),
    path('management/restock/create/', views.admin_create_restock, name='admin_create_restock'),
    path('management/restock/confirm/<int:pk>/', views.admin_confirm_delivery, name='admin_confirm_delivery'),
    path('management/restock/export/', views.export_restock_report, name='export_restock_report'),
    path('notifications/', views.notifications_list, name='notifications_list'),
    path('notifications/read/<int:pk>/', views.mark_notification_read, name='mark_notification_read'),
    path('management/profile/', views.admin_profile, name='admin_profile'),
    
    # Delivery Agent Module
    path('delivery/dashboard/', views.delivery_dashboard, name='delivery_dashboard'),
    path('delivery/orders/', views.delivery_assigned_orders, name='delivery_assigned_orders'),
    path('delivery/status/update/<int:pk>/', views.update_delivery_status, name='update_delivery_status'),
    path('delivery/otp/verify/<int:pk>/', views.verify_delivery_otp, name='verify_delivery_otp'),
    path('delivery/history/', views.delivery_history, name='delivery_history'),
    path('delivery/profile/', views.delivery_profile, name='delivery_profile'),
    path('management/delivery/', views.admin_delivery_dashboard, name='admin_delivery_dashboard'),
    path('management/delivery/assign/', views.admin_assign_delivery, name='admin_assign_delivery'),
    
    # Reports
    path('reports/', views.sales_report, name='sales_report'),
    path('reports/product-sales/', views.product_sales_report, name='product_sales_report'),
    path('reports/export-csv/', views.export_sales_csv, name='export_sales_csv'),
    path('reports/stock-history/', views.stock_history, name='stock_history'),
    path('support/', views.support_view, name='support'),
]

from django.db.models.signals import post_save
from django.dispatch import receiver
from django.core.mail import send_mail
from .models import Product, RestockRequest

@receiver(post_save, sender=Product)
def check_stock_level(sender, instance, **kwargs):
    """
    Automatically creates a RestockRequest and alerts the supplier via email
    when a product's stock drops below its minimum threshold, preventing duplicate pending/processing requests.
    """
    if instance.stock < instance.min_stock and instance.supplier:
        # Check if a pending or processing restock request already exists for this product
        existing_request = RestockRequest.objects.filter(
            product=instance,
            status__in=['Pending', 'Processing', 'Accepted']
        ).exists()
        
        if not existing_request:
            # Create a local low-stock notification
            from .models import Notification
            Notification.objects.create(
                role='Admin',
                title=f"Low Stock Alert: {instance.name}",
                message=f"Product '{instance.name}' stock ({instance.stock}) has dropped below its threshold ({instance.min_stock}). Supplier alert sent."
            )

            # Auto-create a Restock Request for 50 units
            RestockRequest.objects.create(
                supplier=instance.supplier,
                product=instance,
                quantity=50,
                status='Pending',
                request_notes="Automated alert: stock dropped below threshold."
            )
            
            # Send an automated email notification to the supplier
            subject = f"Low Stock Alert: {instance.name}"
            message = (
                f"Dear {instance.supplier.name},\n\n"
                f"This is an automated alert from Smart Supermarket to inform you that the stock level for "
                f"'{instance.name}' has dropped below its threshold. Current stock level: {instance.stock}.\n\n"
                f"A new Restock Request for 50 units has been automatically generated in our system with status 'Pending'.\n\n"
                f"Please log in to your dashboard to review and process this request.\n\n"
                f"Best regards,\n"
                f"Smart Supermarket Team"
            )
            send_mail(
                subject=subject,
                message=message,
                from_email='alerts@smartsupermarket.com',
                recipient_list=[instance.supplier.email],
                fail_silently=True
            )

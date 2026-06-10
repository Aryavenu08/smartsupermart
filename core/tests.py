from django.test import TestCase
from django.core import mail
from django.contrib.auth.models import User
from core.models import Category, Supplier, Product, RestockRequest, Customer

class StockAlertSignalTest(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name="Groceries")
        self.supplier = Supplier.objects.create(
            name="Fresh Farms",
            phone="1234567890",
            email="supplier@freshfarms.com",
            address="123 Farm Rd"
        )
        self.product = Product.objects.create(
            name="Apples",
            category=self.category,
            supplier=self.supplier,
            price=2.50,
            stock=15
        )

    def test_stock_drop_below_10_triggers_restock_and_email(self):
        """Verify that dropping stock below 10 triggers RestockRequest and email alert."""
        # Stock drops from 15 to 8
        self.product.stock = 8
        self.product.save()

        # Check RestockRequest
        requests = RestockRequest.objects.filter(product=self.product)
        self.assertEqual(requests.count(), 1)
        req = requests.first()
        self.assertEqual(req.supplier, self.supplier)
        self.assertEqual(req.quantity, 50)
        self.assertEqual(req.status, 'Pending')

        # Check email sending
        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]
        self.assertEqual(email.to, [self.supplier.email])
        self.assertIn("Low Stock Alert: Apples", email.subject)
        self.assertIn("dropped below its threshold", email.body)

    def test_stock_equal_or_above_10_does_not_trigger(self):
        """Verify that stock saving at or above 10 does not trigger alerts."""
        self.product.stock = 10
        self.product.save()

        self.assertEqual(RestockRequest.objects.filter(product=self.product).count(), 0)
        self.assertEqual(len(mail.outbox), 0)

    def test_deduplication_prevents_duplicate_requests(self):
        """Verify that subsequent saves do not spawn duplicate RestockRequests if one is already pending."""
        # Initial drop
        self.product.stock = 8
        self.product.save()
        self.assertEqual(RestockRequest.objects.filter(product=self.product).count(), 1)
        self.assertEqual(len(mail.outbox), 1)

        # Subsequent drop/save while request is still pending
        self.product.stock = 5
        self.product.save()
        
        # Verify count is still exactly 1
        self.assertEqual(RestockRequest.objects.filter(product=self.product).count(), 1)
        # Verify no additional email was sent (total remains 1)
        self.assertEqual(len(mail.outbox), 1)

    def test_no_supplier_no_trigger(self):
        """Verify that low stock for a product without a supplier does not trigger errors or alerts."""
        self.product.supplier = None
        self.product.stock = 5
        self.product.save()

        self.assertEqual(RestockRequest.objects.filter(product=self.product).count(), 0)
        self.assertEqual(len(mail.outbox), 0)


class UserRegistrationTest(TestCase):
    def test_admin_registration_success(self):
        """Verify that registration of an Admin user is successful."""
        response = self.client.post('/register/', {
            'username': 'adminuser',
            'password': 'password123',
            'email': 'admin@example.com',
            'role': 'Admin'
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(User.objects.filter(username='adminuser').exists())
        user = User.objects.get(username='adminuser')
        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_superuser)

    def test_customer_registration_success(self):
        """Verify that registration of a Customer user is successful."""
        response = self.client.post('/register/', {
            'username': 'custuser',
            'password': 'password123',
            'email': 'customer@example.com',
            'role': 'Customer',
            'name': 'John Doe',
            'phone': '1112223333'
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(User.objects.filter(username='custuser').exists())
        user = User.objects.get(username='custuser')
        self.assertTrue(Customer.objects.filter(user=user, name='John Doe', phone='1112223333').exists())

    def test_supplier_registration_success(self):
        """Verify successful registration of a Supplier user with default blank address."""
        response = self.client.post('/register/', {
            'username': 'suppuser',
            'password': 'password123',
            'email': 'supplier@example.com',
            'role': 'Supplier',
            'name': 'Supplier Inc',
            'phone': '4445556666'
        })
        self.assertEqual(response.status_code, 302)
        user = User.objects.get(username='suppuser')
        supplier = Supplier.objects.get(user=user)
        self.assertEqual(supplier.name, 'Supplier Inc')
        self.assertEqual(supplier.phone, '4445556666')
        self.assertEqual(supplier.address, '') # Verify address was correctly set to blank rather than throwing constraint error

    def test_registration_invalid_role(self):
        """Verify that registration with an invalid role is rejected."""
        response = self.client.post('/register/', {
            'username': 'baduser',
            'password': 'password123',
            'email': 'bad@example.com',
            'role': 'Hackerman'
        })
        self.assertEqual(response.status_code, 302)
        self.assertFalse(User.objects.filter(username='baduser').exists())

    def test_customer_registration_missing_fields(self):
        """Verify that customer registration fails if name or phone is missing."""
        response = self.client.post('/register/', {
            'username': 'custuser2',
            'password': 'password123',
            'email': 'customer2@example.com',
            'role': 'Customer',
            'name': '',
            'phone': ''
        })
        self.assertEqual(response.status_code, 302)
        self.assertFalse(User.objects.filter(username='custuser2').exists())

    def test_admin_registration_existing_username_updates_password(self):
        """Verify that registering an Admin with an existing superuser username updates the password and email."""
        # Create an initial superuser
        superuser = User.objects.create_superuser(username='existingadmin', password='oldpassword', email='old@example.com')
        
        # Try to register with the same username but a new password/email
        response = self.client.post('/register/', {
            'username': 'existingadmin',
            'password': 'newpassword',
            'email': 'new@example.com',
            'role': 'Admin'
        })
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, '/login/')
        
        # Verify credentials updated
        from django.contrib.auth import authenticate
        self.assertIsNone(authenticate(username='existingadmin', password='oldpassword'))
        self.assertIsNotNone(authenticate(username='existingadmin', password='newpassword'))
        
        user = User.objects.get(username='existingadmin')
        self.assertEqual(user.email, 'new@example.com')


class RestockWorkflowTest(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name="Beverages")
        
        # Create Admin
        self.admin_user = User.objects.create_superuser(username='admin', password='adminpassword', email='admin@supermarket.com')
        
        # Create Supplier User & Profile
        self.supplier_user = User.objects.create_user(username='supplier', password='supplierpassword', email='supplier@beverages.com')
        self.supplier = Supplier.objects.create(
            user=self.supplier_user,
            name="Soda Suppliers Inc",
            phone="9998887777",
            email="supplier@beverages.com",
            address="456 Drink Ave"
        )
        
        # Create Product with custom min_stock
        self.product = Product.objects.create(
            name="Orange Juice",
            category=self.category,
            supplier=self.supplier,
            price=3.50,
            stock=15,
            min_stock=5
        )

    def test_product_custom_threshold_stock_alert(self):
        """Verify that customized min_stock triggers stock alerts at the correct level."""
        from core.models import Notification
        
        # Initial stock is 15. Dropping to 8 (above min_stock 5) should NOT trigger alert
        self.product.stock = 8
        self.product.save()
        self.assertEqual(RestockRequest.objects.filter(product=self.product).count(), 0)
        self.assertEqual(Notification.objects.filter(role='Admin').count(), 0)

        # Dropping to 4 (below min_stock 5) SHOULD trigger alert and email and request
        self.product.stock = 4
        self.product.save()
        
        self.assertEqual(RestockRequest.objects.filter(product=self.product).count(), 1)
        self.assertEqual(Notification.objects.filter(role='Admin').count(), 1)
        
        # Check notification content
        notif = Notification.objects.filter(role='Admin').first()
        self.assertIn("Low Stock Alert: Orange Juice", notif.title)
        self.assertIn("dropped below its threshold (5)", notif.message)

    def test_admin_restock_workflow(self):
        """Verify full restock request lifecycle: Admin Request -> Supplier Process -> Supplier Ship -> Admin Receive & Stock Credit."""
        from core.models import Notification
        
        # Log in as admin to create request
        self.client.force_login(self.admin_user)
        response = self.client.post('/management/restock/create/', {
            'product_id': self.product.id,
            'supplier_id': self.supplier.id,
            'quantity': 50,
            'request_notes': 'Urgent juice order'
        })
        self.assertEqual(response.status_code, 302)
        
        # Check request creation
        req = RestockRequest.objects.get(product=self.product)
        self.assertEqual(req.quantity, 50)
        self.assertEqual(req.status, 'Pending')
        self.assertEqual(req.request_notes, 'Urgent juice order')
        
        # Check notification for Supplier
        supplier_notif = Notification.objects.filter(role='Supplier', user=self.supplier_user).first()
        self.assertIsNotNone(supplier_notif)
        self.assertIn("New Restock Request", supplier_notif.title)
        
        # Log in as supplier to Accept the request
        self.client.force_login(self.supplier_user)
        response = self.client.post(f'/suppliers/requests/update/{req.id}/', {
            'status': 'Accepted'
        })
        self.assertEqual(response.status_code, 302)
        req.refresh_from_db()
        self.assertEqual(req.status, 'Accepted')
        
        # Supplier starts Processing
        response = self.client.post(f'/suppliers/requests/update/{req.id}/', {
            'status': 'Processing'
        })
        self.assertEqual(response.status_code, 302)
        req.refresh_from_db()
        self.assertEqual(req.status, 'Processing')
        
        # Supplier Ships shipment with delivered count and notes
        response = self.client.post(f'/suppliers/requests/update/{req.id}/', {
            'status': 'Shipped',
            'delivered_quantity': 48,
            'delivery_notes': 'Shipped via cargo container'
        })
        self.assertEqual(response.status_code, 302)
        req.refresh_from_db()
        self.assertEqual(req.status, 'Shipped')
        self.assertEqual(req.delivered_quantity, 48)
        self.assertEqual(req.delivery_notes, 'Shipped via cargo container')
        
        # Check that Admin received a Shipped notification
        admin_notif = Notification.objects.filter(role='Admin', title__icontains='Restock Shipped').first()
        self.assertIsNotNone(admin_notif)
        self.assertIn("Soda Suppliers Inc", admin_notif.message)
        
        # Log in as Admin to confirm delivery
        self.client.force_login(self.admin_user)
        response = self.client.post(f'/management/restock/confirm/{req.id}/', {
            'delivered_quantity': 48,
            'admin_notes': 'Juice shipment verified'
        })
        self.assertEqual(response.status_code, 302)
        
        # Verify Restock Request final state
        req.refresh_from_db()
        self.assertEqual(req.status, 'Delivered')
        self.assertEqual(req.delivered_quantity, 48)
        self.assertIn('Admin Notes: Juice shipment verified', req.delivery_notes)
        
        # Verify Product Stock is successfully credited
        self.product.refresh_from_db()
        # Initial stock was 15, credited 48 -> final stock 63
        self.assertEqual(self.product.stock, 63)
        
        # Verify replenishment notification
        admin_credit_notif = Notification.objects.filter(role='Admin', title__icontains='Stock Replenished').first()
        self.assertIsNotNone(admin_credit_notif)
        self.assertIn("Verified receipt of 48 units", admin_credit_notif.message)

    def test_notifications_generation(self):
        """Verify the notification creation helpers and AJAX listing/dismiss endpoints work."""
        from core.models import Notification
        
        # Create a test notification for Admin
        notif = Notification.objects.create(
            role='Admin',
            title='Test Alert',
            message='Testing the system'
        )
        
        # Log in as Admin
        self.client.force_login(self.admin_user)
        
        # Test notification listing endpoint
        response = self.client.get('/notifications/?unread=true')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['status'], 'success')
        self.assertEqual(len(data['notifications']), 1)
        self.assertEqual(data['notifications'][0]['id'], notif.id)
        
        # Mark read via mark_notification_read endpoint
        response = self.client.post(f'/notifications/read/{notif.id}/')
        self.assertEqual(response.status_code, 200)
        
        notif.refresh_from_db()
        self.assertTrue(notif.is_read)
        
        # Listing endpoint should return 0 unread now
        response = self.client.get('/notifications/?unread=true')
        data = response.json()
        self.assertEqual(len(data['notifications']), 0)


class DeliveryAgentWorkflowTest(TestCase):
    def setUp(self):
        # Create user accounts
        self.admin_user = User.objects.create_superuser(username='testadmin', password='password123', email='admin@test.com')
        self.agent_user = User.objects.create_user(username='testagent', password='password123', email='agent@test.com')
        
        # Create a delivery agent
        from core.models import DeliveryAgent
        self.agent = DeliveryAgent.objects.create(
            user=self.agent_user,
            name='Test Agent',
            phone='9876543210',
            email='agent@test.com',
            vehicle_type='Motorcycle',
            vehicle_number='DL 1S AB 1234'
        )
        
        # Create customer and product
        from core.models import Customer, Product, Category
        self.category = Category.objects.create(name='Groceries')
        self.product = Product.objects.create(
            name='Apples',
            category=self.category,
            price=120.00,
            stock=100
        )
        self.customer_user = User.objects.create_user(username='testcustomer', password='password123', email='cust@test.com')
        self.customer = Customer.objects.create(
            user=self.customer_user,
            name='Test Customer',
            phone='8888888888',
            email='cust@test.com',
            address='123 Main Street, Delhi'
        )
        
        # Create a Sale
        from core.models import Sale, SaleItem
        self.sale = Sale.objects.create(
            customer=self.customer,
            total_amount=120.00,
            final_amount=120.00,
            status='Processing'
        )
        self.sale_item = SaleItem.objects.create(
            sale=self.sale,
            product=self.product,
            quantity=1,
            unit_price=120.00,
            total_price=120.00
        )

    def test_delivery_agent_registration(self):
        """Verify delivery agent registration succeeds and creates DeliveryAgent instance."""
        payload = {
            'username': 'newagent',
            'password': 'password123',
            'email': 'newagent@test.com',
            'role': 'DeliveryAgent',
            'name': 'New Agent',
            'phone': '9999999999',
            'vehicle_type': 'Van',
            'vehicle_number': 'MH 12 CD 5678'
        }
        response = self.client.post('/register/', payload)
        self.assertEqual(response.status_code, 302) # Redirect to login
        
        # Verify database
        from core.models import DeliveryAgent
        agent_exists = DeliveryAgent.objects.filter(phone='9999999999').exists()
        self.assertTrue(agent_exists)
        agent = DeliveryAgent.objects.get(phone='9999999999')
        self.assertEqual(agent.vehicle_type, 'Van')
        self.assertEqual(agent.vehicle_number, 'MH 12 CD 5678')

    def test_admin_assigns_delivery(self):
        """Verify that admin can assign an order to a delivery agent."""
        self.client.force_login(self.admin_user)
        payload = {
            'sale_id': self.sale.id,
            'agent_id': self.agent.id
        }
        response = self.client.post('/management/delivery/assign/', payload)
        self.assertEqual(response.status_code, 302) # Redirects to dashboard
        
        # Verify assignment in DB
        from core.models import DeliveryAssignment, Notification
        assignment = DeliveryAssignment.objects.filter(sale=self.sale, agent=self.agent).first()
        self.assertIsNotNone(assignment)
        self.assertEqual(assignment.status, 'Assigned')
        
        # Verify notification sent to agent
        notification = Notification.objects.filter(role='Delivery', user=self.agent_user).first()
        self.assertIsNotNone(notification)
        self.assertIn("New Delivery Assigned", notification.title)

    def test_agent_starts_delivery(self):
        """Verify that updating status to 'Out for Delivery' generates OTP and notifies customer."""
        from core.models import DeliveryAssignment, Notification
        assignment = DeliveryAssignment.objects.create(sale=self.sale, agent=self.agent, status='Assigned')
        
        self.client.force_login(self.agent_user)
        payload = {
            'status': 'Out for Delivery',
            'delivery_notes': 'Heading out now'
        }
        response = self.client.post(f'/delivery/status/update/{assignment.pk}/', payload)
        self.assertEqual(response.status_code, 302)
        
        assignment.refresh_from_db()
        self.assertEqual(assignment.status, 'Out for Delivery')
        self.assertIsNotNone(assignment.otp)
        self.assertEqual(len(assignment.otp), 6)
        
        # Verify Sale status is now 'Shipped'
        self.sale.refresh_from_db()
        self.assertEqual(self.sale.status, 'Shipped')
        
        # Verify notification sent to customer containing the OTP
        notification = Notification.objects.filter(role='Customer', user=self.customer_user).first()
        self.assertIsNotNone(notification)
        self.assertIn(assignment.otp, notification.message)

    def test_agent_fails_delivery(self):
        """Verify that agent marking delivery failed reverts sale status and notifies admin."""
        from core.models import DeliveryAssignment, Notification
        assignment = DeliveryAssignment.objects.create(sale=self.sale, agent=self.agent, status='Out for Delivery')
        
        self.client.force_login(self.agent_user)
        payload = {
            'status': 'Failed Delivery',
            'delivery_notes': 'Customer phone switched off'
        }
        response = self.client.post(f'/delivery/status/update/{assignment.pk}/', payload)
        self.assertEqual(response.status_code, 302)
        
        assignment.refresh_from_db()
        self.assertEqual(assignment.status, 'Failed Delivery')
        self.assertIsNotNone(assignment.failed_at)
        
        # Verify Sale status reverted back to 'Processing'
        self.sale.refresh_from_db()
        self.assertEqual(self.sale.status, 'Processing')
        
        # Verify Admin notified
        notification = Notification.objects.filter(role='Admin').first()
        self.assertIsNotNone(notification)
        self.assertIn("Delivery Failed", notification.title)

    def test_agent_verifies_otp_success(self):
        """Verify that correct OTP verification completes delivery and updates sale status."""
        from core.models import DeliveryAssignment, Notification
        assignment = DeliveryAssignment.objects.create(
            sale=self.sale, 
            agent=self.agent, 
            status='Out for Delivery',
            otp='123456'
        )
        
        self.client.force_login(self.agent_user)
        payload = {
            'otp': '123456',
            'delivery_notes': 'Delivered to reception'
        }
        response = self.client.post(f'/delivery/otp/verify/{assignment.pk}/', payload)
        self.assertEqual(response.status_code, 302)
        
        assignment.refresh_from_db()
        self.assertEqual(assignment.status, 'Delivered')
        self.assertTrue(assignment.is_otp_verified)
        self.assertIsNotNone(assignment.delivered_at)
        self.assertEqual(assignment.delivery_notes, 'Delivered to reception')
        
        # Verify Sale status updated to 'Delivered'
        self.sale.refresh_from_db()
        self.assertEqual(self.sale.status, 'Delivered')
        
        # Verify notifications sent to Customer and Admin
        customer_notif = Notification.objects.filter(role='Customer', user=self.customer_user).first()
        self.assertIsNotNone(customer_notif)
        self.assertIn("Delivered", customer_notif.title)
        
        admin_notif = Notification.objects.filter(role='Admin').first()
        self.assertIsNotNone(admin_notif)
        self.assertIn("Delivered Successfully", admin_notif.title)

    def test_agent_verifies_otp_failure(self):
        """Verify that incorrect OTP verification fails and leaves status unchanged."""
        from core.models import DeliveryAssignment
        assignment = DeliveryAssignment.objects.create(
            sale=self.sale, 
            agent=self.agent, 
            status='Out for Delivery',
            otp='123456'
        )
        
        self.client.force_login(self.agent_user)
        payload = {
            'otp': '654321',
            'delivery_notes': 'Failed attempt'
        }
        response = self.client.post(f'/delivery/otp/verify/{assignment.pk}/', payload)
        self.assertEqual(response.status_code, 302)
        
        assignment.refresh_from_db()
        self.assertEqual(assignment.status, 'Out for Delivery')
        self.assertFalse(assignment.is_otp_verified)

    def test_delivery_dashboard_and_history_views(self):
        """Verify dashboard, orders, profile, and history pages load correctly for agent."""
        self.client.force_login(self.agent_user)
        
        # Dashboard
        response = self.client.get('/delivery/dashboard/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Delivery Agent Dashboard")
        
        # Assigned Orders
        response = self.client.get('/delivery/orders/')
        self.assertEqual(response.status_code, 200)
        
        # Delivery History
        response = self.client.get('/delivery/history/')
        self.assertEqual(response.status_code, 200)
        
        # Profile
        response = self.client.get('/delivery/profile/')
        self.assertEqual(response.status_code, 200)






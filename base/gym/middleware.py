import re
from django.shortcuts import get_object_or_none
from base.gym.models import Tenant, TenantUserRole

class TenantMiddleware:
    """
    Middleware that identifies the active tenant based on:
    1. URL slug patterns (e.g. /tenant/<slug>/...)
    2. Session storage ('active_tenant_slug')
    3. User's owned or assigned tenants if authenticated
    """
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.tenant = None
        
        # 1. Try URL pattern match /tenant/<slug>/ or /gym/<slug>/
        match = re.search(r'^/(?:tenant|gym)/([a-zA-Z0-9_-]+)/', request.path)
        tenant_slug = None
        if match:
            tenant_slug = match.group(1)
        
        # 2. Try session if no URL slug match
        if not tenant_slug:
            tenant_slug = request.session.get('active_tenant_slug')

        # Resolve tenant object
        if tenant_slug:
            tenant = Tenant.objects.filter(slug=tenant_slug, is_active=True).first()
            if tenant:
                request.tenant = tenant

        # 3. Fallback for authenticated user if tenant not yet resolved
        if not request.tenant and request.user.is_authenticated:
            # Check owned tenant first
            owned = request.user.owned_tenants.filter(is_active=True).first()
            if owned:
                request.tenant = owned
            else:
                # Check user roles
                role_record = TenantUserRole.objects.filter(user=request.user).first()
                if role_record:
                    request.tenant = role_record.tenant

        # Default fallback to first active tenant if any exist (e.g., 'fitpulse')
        if not request.tenant:
            request.tenant = Tenant.objects.filter(is_active=True).first()

        # Save to session if tenant is resolved
        if request.tenant:
            request.session['active_tenant_slug'] = request.tenant.slug

        response = self.get_response(request)
        return response

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required, user_passes_test
from django.db import transaction
from django.utils import timezone
from django.db.models import Sum, Count

from base.gym.models import SaaSPlan, Tenant, SaaSSubscription, TenantUserRole, Branch, Member, Payment

def saas_landing_view(request):
    """Public SaaS Marketing Landing Page."""
    plans = SaaSPlan.objects.all().order_by('price_monthly')
    tenants_count = Tenant.objects.filter(is_active=True).count()
    
    context = {
        'plans': plans,
        'tenants_count': tenants_count or 12, # Showcase count
    }
    return render(request, 'gym/saas_landing.html', context)


def saas_onboarding_view(request):
    """
    Multi-Step SaaS Onboarding Wizard for new Gym Owners:
    - Step 1: Gym Brand Name & Subdomain Slug
    - Step 2: Selected SaaS Plan & Billing Cycle
    - Step 3: Admin Owner Account Creation
    """
    plans = SaaSPlan.objects.all().order_by('price_monthly')
    selected_plan_slug = request.GET.get('plan', 'pro')
    selected_plan = SaaSPlan.objects.filter(slug=selected_plan_slug).first() or plans.first()

    if request.method == 'POST':
        gym_name = request.POST.get('gym_name', '').strip()
        gym_slug = request.POST.get('gym_slug', '').strip().lower()
        plan_id = request.POST.get('plan_id')
        billing_cycle = request.POST.get('billing_cycle', 'monthly')
        
        owner_username = request.POST.get('username', '').strip()
        owner_email = request.POST.get('email', '').strip()
        owner_password = request.POST.get('password', '')
        primary_color = request.POST.get('primary_color', '#6366f1')

        # Validation
        if not gym_name or not gym_slug or not owner_username or not owner_password:
            messages.error(request, "Please fill in all required fields.")
            return redirect('saas_onboard')

        if Tenant.objects.filter(slug=gym_slug).exists():
            messages.error(request, f"The URL identifier '{gym_slug}' is already taken. Please choose another.")
            return redirect('saas_onboard')

        if User.objects.filter(username=owner_username).exists():
            messages.error(request, f"Username '{owner_username}' is already registered.")
            return redirect('saas_onboard')

        try:
            with transaction.atomic():
                # 1. Create Owner User
                user = User.objects.create_user(
                    username=owner_username,
                    email=owner_email,
                    password=owner_password,
                    first_name=gym_name
                )
                user.is_staff = True  # Can manage their gym tenant
                user.save()

                # 2. Resolve Plan
                plan = SaaSPlan.objects.get(id=plan_id) if plan_id else selected_plan

                # 3. Create Tenant
                tenant = Tenant.objects.create(
                    name=gym_name,
                    slug=gym_slug,
                    owner=user,
                    current_plan=plan,
                    subscription_status='active',
                    primary_color=primary_color,
                )

                # 4. Create SaaSSubscription
                amount = plan.price_yearly if billing_cycle == 'yearly' else plan.price_monthly
                SaaSSubscription.objects.create(
                    tenant=tenant,
                    plan=plan,
                    billing_cycle=billing_cycle,
                    status='active',
                    amount=amount
                )

                # 5. Create Tenant Owner Role
                TenantUserRole.objects.create(
                    tenant=tenant,
                    user=user,
                    role='owner'
                )

                # 6. Create Initial Primary Branch for the Gym
                Branch.objects.create(
                    tenant=tenant,
                    name=f"{gym_name} Main Headquarters",
                    address="Headquarters",
                    phone="123-456-7890",
                    email=owner_email or "admin@gym.com",
                    manager_name=user.get_full_name() or user.username
                )

                # Log the new gym owner in
                login(request, user)
                request.session['active_tenant_slug'] = tenant.slug
                messages.success(request, f"🎉 Welcome to {gym_name}! Your Gym SaaS Workspace is now ready.")
                return redirect('dashboard')

        except Exception as e:
            messages.error(request, f"An error occurred during onboarding: {str(e)}")
            return redirect('saas_onboard')

    context = {
        'plans': plans,
        'selected_plan': selected_plan,
    }
    return render(request, 'gym/saas_onboarding.html', context)


@login_required
@user_passes_test(lambda u: u.is_superuser)
def saas_admin_dashboard(request):
    """Platform Super Admin view for tracking SaaS MRR, ARR, and active tenants."""
    tenants = Tenant.objects.all().select_related('owner', 'current_plan').order_by('-created_at')
    plans = SaaSPlan.objects.annotate(tenant_count=Count('tenants'))

    # Calculate MRR
    subscriptions = SaaSSubscription.objects.filter(status='active')
    mrr = sum(
        s.amount if s.billing_cycle == 'monthly' else (s.amount / 12)
        for s in subscriptions
    )
    arr = mrr * 12

    total_gyms = tenants.count()
    total_members = Member.objects.count()

    context = {
        'tenants': tenants,
        'plans': plans,
        'mrr': round(mrr, 2),
        'arr': round(arr, 2),
        'total_gyms': total_gyms,
        'total_members': total_members,
    }
    return render(request, 'gym/saas_admin_dashboard.html', context)


@login_required
def switch_tenant_view(request, slug):
    """Switch active tenant for multi-gym owners."""
    tenant = get_object_or_404(Tenant, slug=slug, is_active=True)
    # Verify user access
    if tenant.owner == request.user or request.user.is_superuser or TenantUserRole.objects.filter(tenant=tenant, user=request.user).exists():
        request.session['active_tenant_slug'] = tenant.slug
        messages.info(request, f"Switched active gym context to {tenant.name}.")
    else:
        messages.error(request, "You do not have access to this gym workspace.")
    return redirect('dashboard')

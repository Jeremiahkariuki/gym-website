from .models import Branch, Tenant, SaaSPlan, SystemSetting

def branch_context(request):
    """Provides branch and tenant information to all templates."""
    active_tenant = getattr(request, 'tenant', None)
    
    branches_qs = Branch.objects.all()
    if active_tenant:
        branches_qs = branches_qs.filter(tenant=active_tenant)

    active_branch_id = request.session.get('active_branch_id')
    active_branch = None
    if active_branch_id:
        try:
            active_branch = branches_qs.filter(id=active_branch_id).first()
        except Branch.DoesNotExist:
            pass
            
    if not active_branch and branches_qs.exists():
        active_branch = branches_qs.first()

    system_setting = SystemSetting.objects.first()

    return {
        'active_tenant': active_tenant,
        'all_branches': branches_qs,
        'active_branch': active_branch,
        'saas_plans': SaaSPlan.objects.all().order_by('price_monthly'),
        'system_setting': system_setting,
    }


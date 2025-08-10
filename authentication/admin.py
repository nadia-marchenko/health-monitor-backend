from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.utils.html import format_html
from django.contrib.admin import AdminSite
from django.contrib.admin.sites import site
from django.conf import settings
from .models import User


# Configure admin site branding
site.site_header = getattr(settings, 'ADMIN_SITE_HEADER', 'Health Monitor Administration')
site.site_title = getattr(settings, 'ADMIN_SITE_TITLE', 'Health Monitor Admin')
site.index_title = getattr(settings, 'ADMIN_INDEX_TITLE', 'Welcome to Health Monitor Administration')

# Override the default admin site index to add statistics
original_index = site.index

def custom_admin_index(request, extra_context=None):
    """Custom admin index with user statistics"""
    extra_context = extra_context or {}
    
    # Get user statistics
    total_users = User.objects.count()
    active_users = User.objects.filter(is_active=True).count()
    staff_users = User.objects.filter(is_staff=True).count()
    superusers = User.objects.filter(is_superuser=True).count()
    verified_emails = User.objects.filter(is_email_verified=True).count()
    
    extra_context.update({
        'total_users': total_users,
        'active_users': active_users,
        'staff_users': staff_users,
        'superusers': superusers,
        'verified_emails': verified_emails,
        'recent_users': User.objects.order_by('-date_joined')[:5],
    })
    
    return original_index(request, extra_context)

# Replace the default admin index
site.index = custom_admin_index


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    """Custom User Admin with enhanced user management"""
    
    list_display = (
        'username', 
        'email', 
        'full_name', 
        'is_active', 
        'is_staff', 
        'is_superuser',
        'is_email_verified',
        'date_joined',
        'last_login'
    )
    
    list_filter = (
        'is_active', 
        'is_staff', 
        'is_superuser', 
        'is_email_verified',
        'date_joined',
        'last_login',
        'groups'
    )
    
    search_fields = (
        'username', 
        'email', 
        'first_name', 
        'last_name'
    )
    
    ordering = ('-date_joined',)
    
    list_per_page = 25
    
    fieldsets = (
        (None, {
            'fields': ('username', 'password')
        }),
        ('Personal Info', {
            'fields': ('first_name', 'last_name', 'email')
        }),
        ('Status', {
            'fields': ('is_active', 'is_staff', 'is_superuser', 'is_email_verified')
        }),
        ('Important Dates', {
            'fields': ('last_login', 'date_joined', 'created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
        ('Permissions', {
            'fields': ('groups', 'user_permissions'),
            'classes': ('collapse',)
        }),
    )
    
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('username', 'email', 'first_name', 'last_name', 'password1', 'password2'),
        }),
    )
    
    readonly_fields = ('date_joined', 'last_login', 'created_at', 'updated_at')
    
    actions = [
        'activate_users',
        'deactivate_users',
        'verify_emails',
        'unverify_emails',
        'make_staff',
        'remove_staff'
    ]
    
    def full_name(self, obj):
        """Display full name with styling"""
        if obj.first_name and obj.last_name:
            return format_html(
                '<strong>{}</strong>',
                f"{obj.first_name} {obj.last_name}"
            )
        elif obj.first_name:
            return format_html('<strong>{}</strong>', obj.first_name)
        elif obj.last_name:
            return format_html('<strong>{}</strong>', obj.last_name)
        else:
            return format_html('<em style="color: #999;">No name provided</em>')
    full_name.short_description = 'Full Name'
    
    def activate_users(self, request, queryset):
        """Admin action to activate selected users"""
        updated = queryset.update(is_active=True)
        self.message_user(
            request, 
            f'Successfully activated {updated} user(s).'
        )
    activate_users.short_description = "Activate selected users"
    
    def deactivate_users(self, request, queryset):
        """Admin action to deactivate selected users"""
        updated = queryset.update(is_active=False)
        self.message_user(
            request, 
            f'Successfully deactivated {updated} user(s).'
        )
    deactivate_users.short_description = "Deactivate selected users"
    
    def verify_emails(self, request, queryset):
        """Admin action to verify emails for selected users"""
        updated = queryset.update(is_email_verified=True)
        self.message_user(
            request, 
            f'Successfully verified emails for {updated} user(s).'
        )
    verify_emails.short_description = "Verify emails for selected users"
    
    def unverify_emails(self, request, queryset):
        """Admin action to unverify emails for selected users"""
        updated = queryset.update(is_email_verified=False)
        self.message_user(
            request, 
            f'Successfully unverified emails for {updated} user(s).'
        )
    unverify_emails.short_description = "Unverify emails for selected users"
    
    def make_staff(self, request, queryset):
        """Admin action to make selected users staff"""
        updated = queryset.update(is_staff=True)
        self.message_user(
            request, 
            f'Successfully made {updated} user(s) staff.'
        )
    make_staff.short_description = "Make selected users staff"
    
    def remove_staff(self, request, queryset):
        """Admin action to remove staff status from selected users"""
        updated = queryset.update(is_staff=False)
        self.message_user(
            request, 
            f'Successfully removed staff status from {updated} user(s).'
        )
    remove_staff.short_description = "Remove staff status from selected users"

"""Owner Django admin registrations for Newsletter models."""

from django.contrib import admin

from .models import NewsletterCampaign, NewsletterIssue, NewsletterSubscriber

admin.site.register(NewsletterIssue)
admin.site.register(NewsletterSubscriber)
admin.site.register(NewsletterCampaign)

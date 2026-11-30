"""Delete route request records past their retention date. Schedule daily (e.g. a Render cron job)."""

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.routing.models import RouteRequest


class Command(BaseCommand):
    help = "Delete route request metadata older than ROUTE_RETENTION_DAYS."

    def handle(self, *args, **opts):
        n, _ = RouteRequest.objects.filter(purge_after__lte=timezone.now()).delete()
        self.stdout.write(self.style.SUCCESS(f"Deleted {n} expired route records."))

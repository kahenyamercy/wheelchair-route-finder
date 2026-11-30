import hashlib
import uuid

from django.conf import settings
from django.db import models


class AuditLog(models.Model):
    """Append-only record of privileged actions. Rows cannot be changed or deleted via the ORM."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    at = models.DateTimeField(auto_now_add=True, db_index=True)
    actor = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL, related_name="+")
    action = models.CharField(max_length=64, help_text="e.g. barrier.approve, building.update, osm.import")
    target_type = models.CharField(max_length=64, blank=True)
    target_id = models.UUIDField(null=True, blank=True)
    changes = models.JSONField(default=dict, blank=True, help_text="Before/after of changed fields only.")
    ip_hash = models.CharField(max_length=64, blank=True, help_text="Salted hash — raw IPs are not stored.")

    class Meta:
        ordering = ["-at"]
        indexes = [models.Index(fields=["action", "at"]), models.Index(fields=["target_type", "target_id"])]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionError("Audit log entries are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionError("Audit log entries cannot be deleted.")

    def __str__(self) -> str:
        return f"{self.at:%Y-%m-%d %H:%M} {self.action} by {self.actor_id}"


def _hash_ip(ip: str | None) -> str:
    if not ip:
        return ""
    return hashlib.sha256(f"{settings.SECRET_KEY}:{ip}".encode()).hexdigest()


def record(actor, action: str, target=None, changes: dict | None = None, request=None) -> AuditLog:
    """Write one audit entry. Call inside the same transaction as the change it describes."""
    ip = request.META.get("REMOTE_ADDR") if request is not None else None
    return AuditLog.objects.create(
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        action=action,
        target_type=target._meta.label_lower if target is not None else "",
        target_id=getattr(target, "pk", None) if target is not None else None,
        changes=changes or {},
        ip_hash=_hash_ip(ip),
    )

import uuid

from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models

from .preferences import MaxIncline, MaxSlopedKerb, Preset, SmoothnessType, WheelchairType


class Role(models.TextChoices):
    USER = "user", "Registered user"
    MODERATOR = "moderator", "Moderator"
    ADMIN = "admin", "Administrator"


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create(self, email, password, **extra):
        if not email:
            raise ValueError("Email is required.")
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra)
        user.set_password(password)  # PBKDF2-SHA256 by default
        user.full_clean(exclude=["password"])
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault("role", Role.USER)
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._create(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra.update(role=Role.ADMIN, is_staff=True, is_superuser=True)
        return self._create(email, password, **extra)


class User(AbstractUser):
    """Email-login user with a single application role. Visitors are anonymous."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    username = None
    email = models.EmailField(unique=True)
    display_name = models.CharField(max_length=80, blank=True)
    role = models.CharField(max_length=16, choices=Role.choices, default=Role.USER)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: list[str] = []

    objects = UserManager()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(role__in=[r.value for r in Role]), name="user_role_valid"
            ),
        ]

    @property
    def is_moderator_or_admin(self) -> bool:
        return self.role in (Role.MODERATOR, Role.ADMIN)

    def __str__(self) -> str:
        return self.email


class MobilityProfile(models.Model):
    """Saved routing preferences for a registered user. Visitors send preferences per request."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="mobility_profile")
    preset = models.CharField(max_length=24, choices=Preset.choices, default=Preset.MANUAL_STANDARD)
    wheelchair_type = models.CharField(max_length=8, choices=WheelchairType.choices, default=WheelchairType.MANUAL)
    maximum_incline = models.CharField(max_length=3, choices=MaxIncline.choices, default=MaxIncline.PCT_6)
    maximum_sloped_kerb = models.CharField(max_length=4, choices=MaxSlopedKerb.choices, default=MaxSlopedKerb.CM_6)
    minimum_width_m = models.DecimalField(
        max_digits=3, decimal_places=2, null=True, blank=True,
        help_text="Minimum path width in metres; blank = provider default.")
    smoothness_type = models.CharField(
        max_length=12, choices=SmoothnessType.choices, null=True, blank=True,
        help_text="Minimum smoothness; blank = provider default.")
    avoid_steps = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(preset__in=Preset.values), name="mobility_preset_valid"),
            models.CheckConstraint(condition=models.Q(wheelchair_type__in=WheelchairType.values),
                                   name="mobility_wheelchair_type_valid"),
            models.CheckConstraint(condition=models.Q(maximum_incline__in=MaxIncline.values),
                                   name="mobility_incline_valid"),
            models.CheckConstraint(condition=models.Q(maximum_sloped_kerb__in=MaxSlopedKerb.values),
                                   name="mobility_kerb_valid"),
            models.CheckConstraint(
                condition=models.Q(minimum_width_m__isnull=True) | models.Q(minimum_width_m__gte=0.5,
                                                                            minimum_width_m__lte=3),
                name="mobility_min_width_range"),
            models.CheckConstraint(
                condition=models.Q(smoothness_type__isnull=True) | models.Q(smoothness_type__in=SmoothnessType.values),
                name="mobility_smoothness_valid"),
        ]

    def __str__(self) -> str:
        return f"Mobility profile for {self.user}"

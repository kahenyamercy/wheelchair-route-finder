import pytest
from django.core.management import CommandError, call_command
from rest_framework.test import APIRequestFactory

from apps.accounts.models import Role, User
from apps.accounts.permissions import IsAdmin, IsModeratorOrAdmin

pytestmark = pytest.mark.django_db
GOOD_PW = "Kilimanjaro-ramp-42"


def register(api, email="amina@example.com", password=GOOD_PW, **extra):
    return api.post("/api/auth/register/", {"email": email, "password": password, **extra}, format="json")


def test_register_returns_tokens_and_hashes_password(api):
    res = register(api, display_name="Amina")
    assert res.status_code == 201
    assert {"access", "refresh", "user"} <= res.json().keys()
    user = User.objects.get(email="amina@example.com")
    assert user.password != GOOD_PW and user.password.startswith("pbkdf2_sha256$")
    assert user.role == Role.USER


def test_register_cannot_self_assign_role(api):
    register(api, role="admin")
    assert User.objects.get(email="amina@example.com").role == Role.USER


def test_register_rejects_weak_password_and_duplicates(api):
    assert register(api, password="12345").status_code == 400
    register(api)
    dup = register(api, email="AMINA@example.com")
    assert dup.status_code == 400
    assert "email" in dup.json()["error"]["details"]


def test_login_me_refresh_logout_flow(api):
    register(api)
    login = api.post("/api/auth/login/", {"email": "amina@example.com", "password": GOOD_PW}, format="json")
    assert login.status_code == 200
    access, refresh = login.json()["access"], login.json()["refresh"]

    assert api.get("/api/auth/me/").status_code == 401
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    me = api.get("/api/auth/me/")
    assert me.status_code == 200 and me.json()["email"] == "amina@example.com"
    assert "password" not in me.json()

    assert api.post("/api/auth/logout/", {"refresh": refresh}, format="json").status_code == 205
    # A blacklisted refresh token can no longer be used.
    api.credentials()
    assert api.post("/api/auth/refresh/", {"refresh": refresh}, format="json").status_code == 401


def test_login_wrong_password(api):
    register(api)
    res = api.post("/api/auth/login/", {"email": "amina@example.com", "password": "nope-nope-nope"}, format="json")
    assert res.status_code == 401
    assert res.json()["error"]["code"]


@pytest.mark.parametrize("role,mod_ok,admin_ok", [
    (Role.USER, False, False), (Role.MODERATOR, True, False), (Role.ADMIN, True, True)])
def test_role_permissions(role, mod_ok, admin_ok):
    user = User.objects.create_user(email=f"{role}@example.com", password=GOOD_PW, role=role)
    request = APIRequestFactory().get("/")
    request.user = user
    assert IsModeratorOrAdmin().has_permission(request, None) is mod_ok
    assert IsAdmin().has_permission(request, None) is admin_ok


def test_create_initial_admin_from_env(monkeypatch):
    monkeypatch.setenv("INITIAL_ADMIN_EMAIL", "admin@example.com")
    monkeypatch.setenv("INITIAL_ADMIN_PASSWORD", GOOD_PW)
    call_command("create_initial_admin")
    admin = User.objects.get(email="admin@example.com")
    assert admin.role == Role.ADMIN and admin.is_superuser
    with pytest.raises(CommandError):
        call_command("create_initial_admin")  # refuses once an admin exists


def test_create_initial_admin_rejects_weak_password(monkeypatch):
    monkeypatch.setenv("INITIAL_ADMIN_EMAIL", "admin@example.com")
    monkeypatch.setenv("INITIAL_ADMIN_PASSWORD", "password")
    with pytest.raises(CommandError):
        call_command("create_initial_admin")

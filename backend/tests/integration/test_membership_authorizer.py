import pytest
from django.contrib.auth import get_user_model

from apps.accounts.models import StoreMembership
from apps.accounts.services import grant_membership
from apps.shared.domain.exceptions import PermissionDeniedError
from apps.shared.domain.permissions import REFUND_ORDER, VIEW_SALES
from apps.shared.domain.store import StoreReference
from apps.stores.models import Store
from config.dependencies import get_authorizer

pytestmark = pytest.mark.django_db


def reference(store):
    return StoreReference(id=store.id, slug=store.slug)


def test_passes_for_a_role_that_holds_the_permission(user, store):
    grant_membership(user=user, store=store, role_name="owner")

    assert get_authorizer().require(user.id, reference(store), REFUND_ORDER) is None


def test_denies_a_role_without_the_permission(user, store):
    grant_membership(user=user, store=store, role_name="store_admin")

    with pytest.raises(PermissionDeniedError):
        get_authorizer().require(user.id, reference(store), REFUND_ORDER)


def test_denies_a_membership_in_another_store(user, store):
    other_store = Store.objects.create(slug="anime", name="Anime")
    grant_membership(user=user, store=other_store, role_name="owner")

    with pytest.raises(PermissionDeniedError):
        get_authorizer().require(user.id, reference(store), REFUND_ORDER)


@pytest.mark.parametrize("role_name", ["owner", "store_admin"])
def test_grants_view_sales_to_owner_and_store_admin_in_their_store_only(user, store, role_name):
    other_store = Store.objects.create(slug="anime", name="Anime")
    grant_membership(user=user, store=store, role_name=role_name)

    assert get_authorizer().require(user.id, reference(store), VIEW_SALES) is None
    with pytest.raises(PermissionDeniedError):
        get_authorizer().require(user.id, reference(other_store), VIEW_SALES)


@pytest.mark.parametrize("role_name", ["content_editor", "warehouse", "support"])
def test_denies_view_sales_to_roles_that_do_not_hold_it(user, store, role_name):
    grant_membership(user=user, store=store, role_name=role_name)

    with pytest.raises(PermissionDeniedError):
        get_authorizer().require(user.id, reference(store), VIEW_SALES)


def test_denies_an_inactive_membership(user, store):
    membership = grant_membership(user=user, store=store, role_name="owner")
    StoreMembership.objects.filter(pk=membership.pk).update(is_active=False)

    with pytest.raises(PermissionDeniedError):
        get_authorizer().require(user.id, reference(store), REFUND_ORDER)


def test_denies_a_superuser_without_a_membership(store):
    superuser = get_user_model().objects.create_superuser(
        email="operator@example.com", password="s3cret-pass"
    )

    with pytest.raises(PermissionDeniedError):
        get_authorizer().require(superuser.id, reference(store), REFUND_ORDER)


def test_denies_an_inactive_user_with_an_active_membership(user, store):
    grant_membership(user=user, store=store, role_name="owner")
    get_user_model().objects.filter(pk=user.pk).update(is_active=False)

    with pytest.raises(PermissionDeniedError):
        get_authorizer().require(user.id, reference(store), REFUND_ORDER)


def test_denies_an_active_membership_in_an_inactive_store(user, store):
    grant_membership(user=user, store=store, role_name="owner")
    Store.objects.filter(pk=store.pk).update(is_active=False)

    with pytest.raises(PermissionDeniedError):
        get_authorizer().require(user.id, reference(store), REFUND_ORDER)

from collections.abc import Iterable

import pytest
from django.contrib.auth.models import Permission
from zeal import NPlusOneError


def content_type_labels(permissions: Iterable[Permission]) -> set[str]:
    return {permission.content_type.app_label for permission in permissions}


@pytest.mark.django_db
def test_lazy_foreign_key_access_in_a_loop_fails() -> None:
    with pytest.raises(NPlusOneError, match=r"Permission\.content_type"):
        content_type_labels(Permission.objects.all())


@pytest.mark.django_db
def test_select_related_passes() -> None:
    assert "auth" in content_type_labels(Permission.objects.select_related("content_type"))

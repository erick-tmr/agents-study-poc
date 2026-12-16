from http import HTTPStatus

from django.test import Client
from django.urls import reverse


def test_home_renders_and_loads_htmx(client: Client) -> None:
    response = client.get(reverse("web:home"))

    assert response.status_code == HTTPStatus.OK
    assert b"htmx-2.0.11.min.js" in response.content

from django.db import models
from django.db.models import Q

from llm.types import ProviderName


class LlmCall(models.Model):
    provider = models.CharField(max_length=32, choices=[(p.value, p.value) for p in ProviderName])
    model = models.CharField(max_length=200)
    attempt = models.PositiveSmallIntegerField()
    request_body = models.TextField()
    status_code = models.PositiveSmallIntegerField(null=True)
    response_body = models.TextField(blank=True)
    error = models.TextField(blank=True)
    input_tokens = models.PositiveIntegerField(null=True)
    output_tokens = models.PositiveIntegerField(null=True)
    duration_ms = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "-id")
        constraints = (
            models.CheckConstraint(
                condition=Q(provider__in=[p.value for p in ProviderName]),
                name="llm_call_known_provider",
            ),
            models.CheckConstraint(condition=Q(attempt__gte=1), name="llm_call_attempt_from_one"),
            models.CheckConstraint(
                condition=Q(status_code__isnull=False) | ~Q(error=""),
                name="llm_call_has_status_or_error",
            ),
            models.CheckConstraint(
                condition=Q(error="") | Q(input_tokens__isnull=True, output_tokens__isnull=True),
                name="llm_call_usage_only_on_success",
            ),
        )

    def __str__(self) -> str:
        return f"{self.provider}:{self.model} #{self.pk}"

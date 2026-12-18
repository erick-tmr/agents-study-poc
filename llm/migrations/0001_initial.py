from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="LlmCall",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "provider",
                    models.CharField(
                        choices=[("anthropic", "anthropic")], max_length=32
                    ),
                ),
                ("model", models.CharField(max_length=200)),
                ("attempt", models.PositiveSmallIntegerField()),
                ("request_body", models.TextField()),
                ("status_code", models.PositiveSmallIntegerField(null=True)),
                ("response_body", models.TextField(blank=True)),
                ("error", models.TextField(blank=True)),
                ("input_tokens", models.PositiveIntegerField(null=True)),
                ("output_tokens", models.PositiveIntegerField(null=True)),
                ("duration_ms", models.PositiveIntegerField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={
                "ordering": ("-created_at", "-id"),
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("provider__in", ["anthropic"])),
                        name="llm_call_known_provider",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("attempt__gte", 1)),
                        name="llm_call_attempt_from_one",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("status_code__isnull", False),
                            models.Q(("error", ""), _negated=True),
                            _connector="OR",
                        ),
                        name="llm_call_has_status_or_error",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("error", ""),
                            models.Q(
                                ("input_tokens__isnull", True),
                                ("output_tokens__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="llm_call_usage_only_on_success",
                    ),
                ],
            },
        ),
    ]

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("llm", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="BenchmarkRun",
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
                ("system_prompt", models.TextField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={
                "ordering": ("-created_at", "-id"),
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("provider__in", ["anthropic"])),
                        name="benchmark_run_known_provider",
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="GaiaTask",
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
                ("task_id", models.CharField(max_length=64, unique=True)),
                ("level", models.PositiveSmallIntegerField()),
                ("question", models.TextField()),
                ("final_answer", models.TextField()),
                ("file_name", models.CharField(blank=True, max_length=255)),
                ("annotator_metadata", models.JSONField()),
            ],
            options={
                "ordering": ("level", "id"),
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("level__range", (1, 3))),
                        name="gaia_task_level_1_to_3",
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="BenchmarkAttempt",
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
                    "outcome",
                    models.CharField(
                        choices=[
                            ("answered", "Answered"),
                            ("unsolvable", "Unsolvable"),
                            ("refused", "Refused"),
                            ("failed", "Failed"),
                        ],
                        max_length=16,
                    ),
                ),
                ("prediction", models.TextField(blank=True)),
                ("reason", models.TextField(blank=True)),
                ("is_correct", models.BooleanField()),
                (
                    "llm_call",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="llm.llmcall",
                    ),
                ),
                (
                    "run",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="attempts",
                        to="benchmarks.benchmarkrun",
                    ),
                ),
                (
                    "task",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="attempts",
                        to="benchmarks.gaiatask",
                    ),
                ),
            ],
            options={
                "ordering": ("task__level", "task_id"),
                "constraints": [
                    models.UniqueConstraint(
                        fields=("run", "task"), name="benchmark_attempt_once_per_task"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "outcome__in",
                                ["answered", "unsolvable", "refused", "failed"],
                            )
                        ),
                        name="benchmark_attempt_known_outcome",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("is_correct", False),
                            ("outcome", "answered"),
                            _connector="OR",
                        ),
                        name="benchmark_attempt_correct_only_when_answered",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("outcome", "answered"), ("prediction", ""), _connector="OR"
                        ),
                        name="benchmark_attempt_prediction_only_when_answered",
                    ),
                ],
            },
        ),
    ]

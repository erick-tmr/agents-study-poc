from django.db import models
from django.db.models import Q

from llm.models import LlmCall
from llm.types import ModelRef, ProviderName


class GaiaTask(models.Model):
    task_id = models.CharField(max_length=64, unique=True)
    level = models.PositiveSmallIntegerField()
    question = models.TextField()
    final_answer = models.TextField()
    file_name = models.CharField(max_length=255, blank=True)
    annotator_metadata = models.JSONField()

    class Meta:
        ordering = ("level", "id")
        constraints = (
            models.CheckConstraint(condition=Q(level__range=(1, 3)), name="gaia_task_level_1_to_3"),
        )

    def __str__(self) -> str:
        return self.task_id


class BenchmarkRun(models.Model):
    provider = models.CharField(max_length=32, choices=[(p.value, p.value) for p in ProviderName])
    model = models.CharField(max_length=200)
    system_prompt = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "-id")
        constraints = (
            models.CheckConstraint(
                condition=Q(provider__in=[p.value for p in ProviderName]),
                name="benchmark_run_known_provider",
            ),
        )

    def __str__(self) -> str:
        return f"{self.model_ref} #{self.pk}"

    @property
    def model_ref(self) -> ModelRef:
        return ModelRef(ProviderName(self.provider), self.model)


class Outcome(models.TextChoices):
    ANSWERED = "answered"
    UNSOLVABLE = "unsolvable"
    REFUSED = "refused"
    FAILED = "failed"


class BenchmarkAttempt(models.Model):
    run = models.ForeignKey(BenchmarkRun, on_delete=models.CASCADE, related_name="attempts")
    task = models.ForeignKey(GaiaTask, on_delete=models.PROTECT, related_name="attempts")
    llm_call = models.OneToOneField(LlmCall, on_delete=models.PROTECT, related_name="+")
    outcome = models.CharField(max_length=16, choices=Outcome.choices)
    prediction = models.TextField(blank=True)
    reason = models.TextField(blank=True)
    is_correct = models.BooleanField()

    class Meta:
        ordering = ("task__level", "task_id")
        constraints = (
            models.UniqueConstraint(fields=("run", "task"), name="benchmark_attempt_once_per_task"),
            models.CheckConstraint(
                condition=Q(outcome__in=Outcome.values), name="benchmark_attempt_known_outcome"
            ),
            models.CheckConstraint(
                condition=Q(is_correct=False) | Q(outcome=Outcome.ANSWERED),
                name="benchmark_attempt_correct_only_when_answered",
            ),
            models.CheckConstraint(
                condition=Q(outcome=Outcome.ANSWERED) | Q(prediction=""),
                name="benchmark_attempt_prediction_only_when_answered",
            ),
        )

    def __str__(self) -> str:
        return f"{self.run_id}/{self.task_id}: {self.outcome}"

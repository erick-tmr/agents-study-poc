from argparse import ArgumentParser

import httpx
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from benchmarks.gaia_source import fetch_validation_rows
from benchmarks.models import GaiaTask


class Command(BaseCommand):
    help = "Download GAIA validation tasks from Hugging Face into the database."

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument("--level", type=int, choices=(1, 2, 3), default=1)

    def handle(self, *_args: object, **options: object) -> None:
        level = options["level"]
        if not isinstance(level, int):
            message = f"Unexpected --level value: {level!r}"
            raise CommandError(message)
        if not settings.HF_TOKEN:
            message = "HF_TOKEN is empty. Add it to .env and accept the GAIA terms on Hugging Face."
            raise CommandError(message)
        with httpx.Client(timeout=30.0) as http:
            rows = fetch_validation_rows(http, level=level, hf_token=settings.HF_TOKEN)
        for row in rows:
            GaiaTask.objects.update_or_create(
                task_id=row.task_id,
                defaults={
                    "level": row.level,
                    "question": row.question,
                    "final_answer": row.final_answer,
                    "file_name": row.file_name,
                    "annotator_metadata": row.annotator_metadata,
                },
            )
        self.stdout.write(f"Loaded {len(rows)} level-{level} validation tasks.")

from dataclasses import dataclass

import httpx

from llm.json_reading import as_int, as_list, as_object, as_str
from llm.types import JsonObject, JsonValue

ROWS_URL = "https://datasets-server.huggingface.co/rows"
DATASET = "gaia-benchmark/GAIA"
PAGE_SIZE = 100


@dataclass(frozen=True)
class GaiaRow:
    task_id: str
    level: int
    question: str
    final_answer: str
    file_name: str
    annotator_metadata: JsonObject


def fetch_validation_rows(http: httpx.Client, *, level: int, hf_token: str) -> list[GaiaRow]:
    rows: list[GaiaRow] = []
    while True:
        response = http.get(
            ROWS_URL,
            params={
                "dataset": DATASET,
                "config": f"2023_level{level}",
                "split": "validation",
                "offset": len(rows),
                "length": PAGE_SIZE,
            },
            headers={"Authorization": f"Bearer {hf_token}"},
        )
        response.raise_for_status()
        page = as_object(response.json())
        rows.extend(parse_row(as_object(item)["row"]) for item in as_list(page["rows"]))
        if len(rows) >= as_int(page["num_rows_total"]) or not page["rows"]:
            return rows


def parse_row(value: JsonValue) -> GaiaRow:
    row = as_object(value)
    return GaiaRow(
        task_id=as_str(row["task_id"]),
        level=int(as_str(row["Level"])),
        question=as_str(row["Question"]),
        final_answer=as_str(row["Final answer"]),
        file_name=as_str(row["file_name"]),
        annotator_metadata=as_object(row["Annotator Metadata"]),
    )

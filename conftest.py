from collections.abc import Iterator

import pytest
from zeal import zeal_context


@pytest.fixture(autouse=True)
def fail_on_n_plus_one() -> Iterator[None]:
    with zeal_context():
        yield

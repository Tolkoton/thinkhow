"""Every test starts and ends with tracing off (answer-trace): a test that builds the app in cloud mode
configures the module's provider, and pytest-xdist runs many tests in one process."""

from collections.abc import Iterator

import pytest

from thinkhow.platform import trace


@pytest.fixture(autouse=True)
def _tracing_off() -> Iterator[None]:
    trace.reset()
    yield
    trace.reset()

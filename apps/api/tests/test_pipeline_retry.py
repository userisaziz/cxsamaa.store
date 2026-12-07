"""pipeline_retry retries transient errors only."""

from unittest.mock import patch

import pytest

from src.workers.pipeline_control import PipelineHalted
from src.workers.retry import pipeline_retry


def _counting(exc):
    calls = {"n": 0}

    @pipeline_retry
    def stage():
        calls["n"] += 1
        raise exc

    return stage, calls


@pytest.mark.parametrize("exc", [PipelineHalted("empty transcript"), ValueError("bad input")])
def test_deliberate_and_permanent_failures_are_not_retried(exc):
    stage, calls = _counting(exc)
    with pytest.raises(type(exc)):
        stage()
    assert calls["n"] == 1


def test_transient_failures_are_retried():
    stage, calls = _counting(ConnectionError("storage blip"))
    with patch("time.sleep"), patch("tenacity.nap.time.sleep"):
        with pytest.raises(ConnectionError):
            stage()
    assert calls["n"] == 3

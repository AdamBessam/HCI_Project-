from functools import partial
from pathlib import Path

import pytest

from analysis.adjudicate import prepare


@pytest.fixture
def historical_texts():
    return Path(__file__).parent / "grading_fixtures" / "semantic-context-v1-texts.json"


@pytest.fixture
def prepare_historical(historical_texts):
    return partial(prepare, texts=historical_texts)

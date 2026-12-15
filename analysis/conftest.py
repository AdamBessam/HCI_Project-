from functools import partial
from pathlib import Path

import pytest

from analysis.adjudicate import prepare


@pytest.fixture
def historical_texts():
    return Path(__file__).parent / "grading_fixtures" / "semantic-context-v1-texts.json"


@pytest.fixture
def historical_content():
    return Path(__file__).parent / "grading_fixtures" / "semantic-context-v1-problems.json"


@pytest.fixture
def historical_rubric():
    return Path(__file__).parent / "grading_fixtures" / "semantic-rubric-draft-v1.md"


@pytest.fixture
def prepare_historical(historical_texts, historical_content, historical_rubric):
    return partial(prepare, texts=historical_texts, content=historical_content, rubric=historical_rubric)

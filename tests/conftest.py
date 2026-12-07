from datetime import date

import pytest

from webtrust.domains import data_file
from webtrust.makerchecker import assess
from webtrust.net import load_snapshot


@pytest.fixture
def example():
    def run(name, answers=None, checker=True):
        url, client, now = load_snapshot(str(data_file("examples").joinpath(name + ".json")))
        return assess(url, client, date.fromisoformat(now), answers, checker=checker)
    return run

import pytest

from patrimoine.model import synthetic_group as _synthetic_group


@pytest.fixture
def synthetic_group():
    return _synthetic_group()

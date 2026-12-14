import pytest

from app.config import settings
from tests.conftest import _assert_test_db


def test_guard_refuses_the_real_database_and_non_test_names():
    for bad in (settings.mongo_db, "owncollection", "admin", "moc_test"):
        with pytest.raises(RuntimeError):
            _assert_test_db(bad)


def test_guard_accepts_test_names():
    _assert_test_db("moc_test_gw0_ab12cd34")

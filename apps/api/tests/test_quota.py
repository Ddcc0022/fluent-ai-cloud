import pytest
from fastapi import HTTPException

from fluent_api.quotas import db_limit_from_settings, require_cloud_quota


def test_cloud_quota_fails_closed_and_cannot_exceed_floor():
    with pytest.raises(HTTPException) as error:
        require_cloud_quota(450_000_000, 450_000_000)
    assert error.value.status_code == 507
    assert db_limit_from_settings(1_000_000_000) == 450_000_000
    require_cloud_quota(449_999_999, db_limit_from_settings(1_000_000_000))

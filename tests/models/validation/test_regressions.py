import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from . import default_ctx


def load(name: str) -> dict:
    return json.loads(Path(f"tests/fixtures/{name}").read_text())


def test_failed_sync_is_not_cached():
    client = default_ctx().client
    payload = load("test-account/sync_camel.json")
    payload["ciphers"].append({"type": 999})
    client._api_request = Mock()
    client._api_request.return_value.json.return_value = payload
    with pytest.raises(ValueError):
        client.sync(force_refresh=True)
    assert client._sync is None


def test_select_organizations():
    client = default_ctx().client
    orgs = list(client.select_organizations(Name="Test Organization"))
    assert len(orgs) == 1

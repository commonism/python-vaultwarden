import json
from pathlib import Path
from unittest.mock import Mock
from uuid import uuid4

import pytest
from vaultwarden.models.bitwarden import (
    OrganizationUserDetails,
)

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


def test_edit_member():
    ctx = default_ctx()
    user = load("test-organization/users_camel.json")["data"][0]
    member = OrganizationUserDetails.model_validate(user, context=ctx)
    request = ctx.client.api_request = Mock()
    coll = uuid4()
    member.update_collection([coll])
    sent = request.call_args.kwargs["json"]["collections"]
    assert [c["id"] for c in sent] == [str(coll)]
    member.remove_collections([coll])
    assert [c.args[0] for c in request.call_args_list] == ["PUT", "PUT"]


def test_select_organizations():
    client = default_ctx().client
    orgs = list(client.select_organizations(Name="Test Organization"))
    assert len(orgs) == 1

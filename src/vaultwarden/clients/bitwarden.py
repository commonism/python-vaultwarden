import typing
from typing import Literal
import uuid
from uuid import UUID

from httpx import Client, Response

from vaultwarden.models.crypto import CryptoContext
from vaultwarden.models.exception_models import BitwardenError
from vaultwarden.models.sync import ConnectToken, SyncData
from vaultwarden.utils.logger import log_raise_for_status

if typing.TYPE_CHECKING:
    from vaultwarden.models.sync import ProfileOrganization


class BitwardenAPIClient:
    def __init__(
        self,
        url: str,
        email: str | None,
        password: str,
        client_id: str,
        client_secret: str,
        device_id: UUID | str,
        timeout: int = 30,
    ):
        # if one of the parameters is None, raise an exception
        if not all([url, password, client_id, client_secret, device_id]):
            raise BitwardenError("All parameters are required")
        self.email: str | None = email
        self.password = password
        self.client_id = client_id
        self.client_secret = client_secret
        self.device_id = device_id
        self.url = url.strip("/")
        self._http_client = Client(
            base_url=f"{self.url}/",
            event_hooks={"response": [log_raise_for_status]},
            headers={"Bitwarden-Client-Version": "2024.1.0"},
            timeout=timeout,
        )
        self._connect_token: ConnectToken | None = None
        self._sync: SyncData | None = None

    @property
    def connect_token(self) -> ConnectToken | None:
        return self._connect_token

    @connect_token.setter
    def connect_token(self, value: ConnectToken):
        self._connect_token = value

    # refresh connect token if expired
    def _refresh_connect_token(self):
        if (
            self.connect_token is None
            or self.connect_token.refresh_token is None
        ):
            self._set_connect_token()
        else:
            payload = {
                "grant_type": "refresh_token",
                "refresh_token": self.connect_token.refresh_token,
            }
            self._set_connect_token(payload)

    def _set_connect_token(self, refresh: dict | None = None):
        payload = refresh or {
            "grant_type": "client_credentials",
            "client_secret": f"{self.client_secret}",
            "client_id": f"{self.client_id}",
            "scope": "api",
            # 21 for "SDK", see https://github.com/bitwarden/server/blob/master/src/Core/Enums/DeviceType.cs
            "deviceType": 21,
            "deviceIdentifier": f"{self.device_id}",
            "deviceName": "python-vaultwarden",
        }
        headers = {
            "content-type": "application/x-www-form-urlencoded; charset=utf-8",
        }
        resp = self._http_client.post(
            "identity/connect/token", headers=headers, data=payload
        )
        if self.email is None:
            access_token = resp.json()["access_token"]
            headers = {
                "Authorization": f"Bearer {access_token}",
                "content-type": "application/json; charset=utf-8",
                "Accept": "*/*",
            }
            mresp = self._http_client.get(
                "api/accounts/profile", headers=headers
            )
            self.email = mresp.json()["email"]

        self._connect_token = ConnectToken.model_validate_json(
            resp.text, context=CryptoContext(client=self)
        )

        return

    # login to api
    def _api_login(self) -> None:
        if self.connect_token is not None:
            if self.connect_token.is_expired():
                self._refresh_connect_token()
            return

        self._set_connect_token()

    def api_request(
        self,
        method: Literal["GET", "POST", "DELETE", "PUT"],
        path: str,
        **kwargs,
    ) -> Response:
        return self._api_request(method, path, **kwargs)

    def _api_request(
        self,
        method: Literal["GET", "POST", "DELETE", "PUT"],
        path: str,
        **kwargs,
    ) -> Response:
        self._api_login()
        if self.connect_token is None:
            raise BitwardenError("Fail to connect")
        headers = {
            "Authorization": f"Bearer {self.connect_token.access_token}",
            "content-type": "application/json; charset=utf-8",
            "Accept": "*/*",
        }
        return self._http_client.request(
            method, path, headers=headers, **kwargs
        )

    def sync(self, force_refresh: bool = False) -> SyncData:
        if self._sync is None or force_refresh:
            resp = self._api_request("GET", "api/sync")
            try:
                return self._sync_step(resp.json())
            except Exception:
                self._sync = None  # the stub looks like an empty vault
                raise
        return self._sync

    def _sync_step(self, data: dict) -> SyncData:
        v: dict[str, typing.Any] = {
            "profile": data.get("profile") or data.get("Profile"),
            "ciphers": [],
            "collections": [],
            "folders": [],
            "policies": [],
            "sends": [],
            "domains": {},
        }
        # populate self._sync.Profile
        self._sync = SyncData.model_validate(
            v, context=CryptoContext(client=self)
        )
        # uses self._sync.Profile
        self._sync = SyncData.model_validate(
            data,
            context=CryptoContext(client=self),
        )
        return self._sync

    def select_organizations(
        self,
        Id: str | uuid.UUID | None = None,  # noqa: N803
        Name: str | None = None,  # noqa: N803
    ) -> typing.Generator["ProfileOrganization", None, None]:
        assert self._sync and self._sync.Profile
        if Id is not None:
            id_ = uuid.UUID(Id) if isinstance(Id, str) else Id
            for org in self._sync.Profile.Organizations:
                if org.Id == id_:
                    yield org
        elif Name is not None:
            for org in self._sync.Profile.Organizations:
                if org.Name == Name:
                    yield org

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ...network import NetworkClient, NetworkThrottle
    from ....models.network import NetworkResponse


from ...network import BaseApi
from ....models.network import NetworkRequest
from ....enums import HTTPMETHOD

from ....models.auth import TokenData


class IntraTokenApi(BaseApi):

    def __init__(
        self, network_client: NetworkClient, network_throttle: NetworkThrottle
    ):
        super().__init__(network_client, network_throttle)

    def refresh_token(self, token_data: TokenData) -> NetworkResponse:
        request = NetworkRequest(
            method=HTTPMETHOD.POST,
            url=f"https://{token_data.tenant}auth.intradiem.com/auth/realms/{token_data.tenant}/protocol/openid-connect/token",
            data={
                "grant_type": "refresh_token",
                "refresh_token": token_data.refresh_token,
                "client_id": "intradiem_frontend",
            },
        )

        return self._execute(request)

        # self.token_fetch_in_progress = False
        # if not response.ok or response.status >= 400:
        #     self._send_failure()
        #     return
        # access_token = response.data.get("access_token")
        # refesh_token = response.data.get("refresh_token")

        # if access_token is None or refesh_token is None:
        #     self._send_failure(response)

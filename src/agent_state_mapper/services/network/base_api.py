from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ...models.network.network_request import NetworkRequest
    from ...models.network.network_response import NetworkResponse

from .network_client import NetworkClient
from .network_throttle import NetworkThrottle
from ...errors.network import (
    NetworkResponseException,
    RetryableNetworkException,
    NotAuthenticatedException,
)


class BaseApi:
    """Base case for Api"""

    def __init__(
        self, network_client: NetworkClient, network_throttle: NetworkThrottle
    ):
        super().__init__()
        self._client = network_client
        self._network_throttle = network_throttle

    def _execute(self, request: NetworkRequest) -> NetworkResponse:
        for attempt in range(request.retries + 1):
            self._network_throttle.wait()
            response = self._client.execute(request)

            try:
                self._handle_response(response)
            except RetryableNetworkException:
                if attempt == request.retries:
                    raise
                continue

            return response

    def _handle_response(self, response: NetworkResponse):
        error_message = ""
        if isinstance(response.data, dict):
            if "error" in response.data:
                payload_error = response.data["error"]
                error_message = f"{payload_error}"
                if "description" in response.data:
                    description = response.data["description"]
                    error_message = f"{payload_error}: {description}"
                if (
                    "type" in response.data["error"]
                    and "reason" in response.data["error"]
                ):
                    error_type = response.data["error"]["type"]
                    reason = response.data["error"]["reason"]
                    error_message = f"{error_type} - {reason}"
            if "message" in response.data:
                error_message = response.data["message"]
        match response.status:
            case 0:
                raise NetworkResponseException(
                    response.message, response.status, response.data
                )
            case 400:
                if "invalid_client" in error_message:
                    raise NotAuthenticatedException(
                        error_message or None, response.status, response.data
                    )
                raise NetworkResponseException(
                    error_message or None, response.status, response.data
                )
            case 401:
                raise NotAuthenticatedException(
                    error_message or None, response.status, response.data
                )
            case 429:
                retry_after = response.headers.get("Retry-After")

                if retry_after:
                    delay = self._client.parse_retry_after_time(retry_after)
                    self._network_throttle.delay(delay)

                self._network_throttle.increase_wait_interval()
                raise RetryableNetworkException(
                    error_message or None, response.status, response.data
                )
            case 408 | 500 | 502 | 503 | 504:
                self._network_throttle.delay(5.0)
                raise RetryableNetworkException(
                    error_message or None, response.status, response.data
                )
            case status if status >= 400:
                raise NetworkResponseException(
                    error_message or None, response.status, response.data
                )
            case _:
                return

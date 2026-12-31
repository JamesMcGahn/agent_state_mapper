from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .intra_token_manager import IntraTokenManager

from ....models.auth import AuthResult

from ....enums import AUTHSTATUS
from threading import RLock, Thread, Event
from queue import Queue, Empty


class IntraTokenService:
    MAX_REFRESH_ATTEMPTS = 3
    RETRY_DELAY_SECONDS = 30

    def __init__(self, token_manager: IntraTokenManager):
        self._token_manager = token_manager
        self._threads: dict[str, Thread] = {}
        self._stop_events: dict[str, Event] = {}
        self._lock = RLock()
        self._results: Queue[tuple[str, AuthResult]] = Queue()

    def start_service(self, tenant: str) -> None:
        with self._lock:
            if self.is_running(tenant):
                return
            stop_event = Event()
            thread = Thread(
                target=self._refresh_loop,
                args=(tenant, stop_event),
            )
            self._threads[tenant] = thread
            self._stop_events[tenant] = stop_event
            thread.start()

    def is_running(self, tenant: str) -> bool:
        with self._lock:
            thread = self._threads.get(tenant)
            if thread is None:
                return False
            return thread.is_alive()

    def stop_service(self, tenant: str) -> None:
        with self._lock:

            thread = self._threads.get(tenant)
            stop_event = self._stop_events.get(tenant)
            if thread is None or stop_event is None:
                return
            stop_event.set()
        thread.join()
        with self._lock:
            if self._threads.get(tenant) is thread:
                self._threads.pop(tenant)
                self._stop_events.pop(tenant)

    def stop_all(self) -> None:
        with self._lock:
            tenants = list(self._threads)
        for tenant in tenants:
            self.stop_service(tenant)

    def _refresh_loop(self, tenant: str, stop_event: Event) -> None:
        attempts = 0
        while not stop_event.is_set():
            session = self._token_manager.get_session(tenant)
            token_data = session.get_tokens()
            if token_data is None or not self._token_manager.is_refresh_usable(
                token_data
            ):
                self._publish_result(
                    tenant,
                    AuthResult(
                        success=False,
                        status=AUTHSTATUS.REAUTH_REQUIRED,
                        message="Refresh token is missing or expired.",
                    ),
                )
                return
            remaining = self._token_manager.token_time_left(token_data)
            wait_time = max(
                0.0,
                remaining - self._token_manager.REFRESH_BUFFER_SECONDS,
            )
            if stop_event.wait(wait_time):
                return

            if session.get_tokens() is not token_data:
                attempts = 0
                continue
            result = self._token_manager.refresh_token(tenant)
            if stop_event.is_set():
                return

            match result.status:
                case AUTHSTATUS.SUCCESS:
                    attempts = 0
                    continue

                case AUTHSTATUS.TOKEN_REFRESH_FAILED:
                    attempts += 1
                    if attempts >= self.MAX_REFRESH_ATTEMPTS:
                        self._publish_result(tenant, result)
                        return
                    retry_delay = attempts * self.RETRY_DELAY_SECONDS
                    if stop_event.wait(retry_delay):
                        return
                case AUTHSTATUS.REAUTH_REQUIRED:
                    self._publish_result(tenant, result)
                    return

    def _publish_result(self, tenant: str, result: AuthResult) -> None:
        self._results.put((tenant, result))

    def get_result(self) -> tuple[str, AuthResult] | None:
        try:
            return self._results.get_nowait()
        except Empty:
            return None

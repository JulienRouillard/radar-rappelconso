import threading
import time

import streamlit as st

SESSION_LIMIT = 5
HOURLY_LIMIT = 10
DAILY_LIMIT = 50

SESSION_LIMIT_MESSAGE = "Vous avez atteint la limite de questions pour cette session. Rechargez la page pour recommencer."
GLOBAL_LIMIT_MESSAGE = "Le chat a atteint sa limite, revenez un peu plus tard."


class _SharedQuotaState:
    def __init__(self):
        self._lock = threading.Lock()
        self._hourly: list[float] = []
        self._daily: list[float] = []

    def try_consume(self) -> bool:
        now = time.time()
        with self._lock:
            self._hourly = [t for t in self._hourly if now - t < 3600]
            self._daily = [t for t in self._daily if now - t < 86400]
            if len(self._hourly) >= HOURLY_LIMIT or len(self._daily) >= DAILY_LIMIT:
                return False
            self._hourly.append(now)
            self._daily.append(now)
            return True


@st.cache_resource
def _shared_state() -> _SharedQuotaState:
    return _SharedQuotaState()


def check_and_consume() -> tuple[bool, str]:
    n_session = st.session_state.get("n_questions_session", 0)
    if n_session >= SESSION_LIMIT:
        return False, SESSION_LIMIT_MESSAGE

    if not _shared_state().try_consume():
        return False, GLOBAL_LIMIT_MESSAGE

    st.session_state["n_questions_session"] = n_session + 1
    return True, ""

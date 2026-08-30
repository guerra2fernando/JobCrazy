"""
CareerAgent — Browser State Machine Engine (Phase 6)

Tracks browser automation execution flow through formal state transitions,
captures audit logs, handles retry counts, and manages screenshot history.

State Flow:
  OPENED ➔ FORM_ANALYSIS ➔ FORM_FILLING ➔ DOCUMENT_UPLOAD ➔ VALIDATION ➔ SUBMITTED
                                      ↘ (Never-Guess Trigger) ➔ NEEDS_ATTENTION
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import List, Optional

from apps.api.models.browser import (
    BrowserActionLog,
    BrowserSessionDocument,
    BrowserState,
)

logger = logging.getLogger(__name__)


class BrowserStateMachine:
    """
    State machine controlling browser application execution.
    """

    ALLOWED_TRANSITIONS = {
        BrowserState.OPENED: [BrowserState.OPENED, BrowserState.FORM_ANALYSIS, BrowserState.FAILED],

        BrowserState.FORM_ANALYSIS: [BrowserState.FORM_FILLING, BrowserState.NEEDS_ATTENTION, BrowserState.FAILED],
        BrowserState.FORM_FILLING: [BrowserState.DOCUMENT_UPLOAD, BrowserState.NEEDS_ATTENTION, BrowserState.FAILED],
        BrowserState.DOCUMENT_UPLOAD: [BrowserState.VALIDATION, BrowserState.NEEDS_ATTENTION, BrowserState.FAILED],
        BrowserState.VALIDATION: [BrowserState.VALIDATION, BrowserState.SUBMITTED, BrowserState.NEEDS_ATTENTION, BrowserState.FAILED],

        BrowserState.NEEDS_ATTENTION: [BrowserState.FORM_FILLING, BrowserState.FAILED],
        BrowserState.SUBMITTED: [],
        BrowserState.FAILED: [],
    }

    def __init__(self, session_doc: BrowserSessionDocument) -> None:
        self.session_doc = session_doc

    @property
    def current_state(self) -> BrowserState:
        return self.session_doc.current_state

    def transition_to(
        self,
        new_state: BrowserState,
        message: str,
        screenshot_s3_key: Optional[str] = None,
    ) -> BrowserState:
        """
        Executes a valid state transition and records an audit action log.
        """
        allowed = self.ALLOWED_TRANSITIONS.get(self.current_state, [])
        if new_state not in allowed and new_state != BrowserState.FAILED:
            logger.warning(
                f"Unexpected transition from {self.current_state.value} to {new_state.value}. Proceeding with audit log."
            )

        old_state = self.current_state
        self.session_doc.current_state = new_state

        log_entry = BrowserActionLog(
            step_name=f"Transition: {old_state.value} ➔ {new_state.value}",
            state=new_state,
            message=message,
            screenshot_s3_key=screenshot_s3_key,
            timestamp=datetime.now(timezone.utc),
        )
        self.session_doc.action_logs.append(log_entry)

        if screenshot_s3_key and screenshot_s3_key not in self.session_doc.screenshots_s3:
            self.session_doc.screenshots_s3.append(screenshot_s3_key)

        logger.info(f"Browser State Machine: {old_state.value} ➔ {new_state.value} ({message})")
        return new_state

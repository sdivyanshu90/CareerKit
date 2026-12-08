"""Keep a user-operated verification session alive after a single external submission.

The caller owns the browser and independently verifies the employer receipt. This
module neither starts applications nor opens, refreshes, or closes browser tabs.
"""

from __future__ import annotations

import os
import re
import sys
import time
from collections.abc import Callable
from queue import Empty, Queue
from threading import Event, Thread
from urllib.parse import urlsplit

CHALLENGE = re.compile(
    r"verification code|security code|verify your email|one.time (?:code|password)|"
    r"(?:enter|sent|emailed).{0,45}(?:digit|character|code)",
    re.I,
)
CODE_FIELDS = (
    'input[autocomplete="one-time-code"]:visible,input[name="verification_code" i]:visible,'
    'input[id="security_code" i]:visible,input[aria-label="verification code" i]:visible,'
    'input[placeholder="verification code" i]:visible,input[id="verification-code" i]:visible,'
    'input[aria-label="security code" i]:visible,input[placeholder="security code" i]:visible'
)
REJECTED = re.compile(
    r"(?:(?:invalid|expired|incorrect) (?:security |verification )?code|"
    r"(?:application|submission) (?:failed|was rejected)|"
    r"something went wrong|an error occurred)",
    re.I,
)
VERIFY = re.compile(r"^(?:verify(?: code| email| your email)?|confirm code|submit code)$", re.I)


def _origin(url):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        return None
    return (parsed.hostname, parsed.port or 443)


def _read_code(deadline, stop):
    """Read one line privately; restore the terminal even when the deadline expires."""
    if os.name == "nt":
        import msvcrt

        chars = []
        while not stop.is_set() and time.monotonic() < deadline:
            if msvcrt.kbhit():
                ch = msvcrt.getwch()
                if ch in ("\r", "\n"):
                    return "".join(chars)
                if ch == "\b":
                    chars = chars[:-1]
                elif len(chars) < 16:
                    chars.append(ch)
            time.sleep(0.025)
        return ""
    import select
    import termios

    fd = sys.stdin.fileno()
    original = termios.tcgetattr(fd) if sys.stdin.isatty() else None
    try:
        if original:
            private = list(original)
            private[3] &= ~termios.ECHO
            termios.tcsetattr(fd, termios.TCSANOW, private)
        while not stop.is_set() and time.monotonic() < deadline:
            if select.select([fd], [], [], min(0.1, max(0, deadline - time.monotonic())))[0]:
                return sys.stdin.readline().strip()
        return ""
    finally:
        if original:
            termios.tcsetattr(fd, termios.TCSANOW, original)


def _begin_read(reader):
    result = Queue(maxsize=1)

    def read():
        try:
            result.put(reader().strip())
        except (EOFError, OSError, KeyboardInterrupt):
            result.put("")

    thread = Thread(target=read, daemon=True)
    thread.start()
    return result, thread


class VerificationHandoff:
    """Instantiate before submit. Call wait once for this candidate-approved attempt."""

    def __init__(self, page):
        self.page = page
        self.origin = _origin(page.url)
        if self.origin is None:
            raise ValueError("Expected an HTTPS employer application page.")
        self.previous = set(page.context.pages) - {page}
        self.path = urlsplit(page.url).path.rstrip("/")
        self.query = urlsplit(page.url).query
        self.started = False

    def _trusted(self, tab):
        parsed = urlsplit(tab.url)
        return (
            not tab.is_closed()
            and tab not in self.previous
            and (tab == self.page or tab.opener() == self.page)
            and _origin(tab.url) == self.origin
            and parsed.query == self.query
            and parsed.path.rstrip("/")
            in {
                self.path,
                *(self.path + "/" + s for s in ("verify", "verification", "confirmation")),
            }
        )

    def wait(
        self,
        acknowledged: Callable,
        notify: Callable[[str], None],
        *,
        timeout: float = 900,
        read_code: Callable[[], str] | None = None,
        poll: float = 0.25,
    ):
        """Return the acknowledged page or None on timeout. Never request another code.

        notify receives verification_pending even for an unfamiliar challenge. Leave
        the real browser open for manual action while the deadline permits.
        """
        if self.started:
            raise RuntimeError("This verification handoff has already run.")
        if timeout <= 0 or poll <= 0:
            raise ValueError("Timeout and poll interval must be positive.")
        self.started = True
        deadline = time.monotonic() + timeout
        pending = None
        entered = False
        announced = False
        asked_on = None
        # Playwright remains optional for the rest of CareerKit.
        from playwright.sync_api import Error

        reader_thread = None
        stop = Event()
        try:
            while time.monotonic() < deadline:
                for tab in reversed(self.page.context.pages):
                    if not self._trusted(tab):
                        continue
                    try:
                        body = tab.locator("body").inner_text(timeout=350)
                        if acknowledged(tab, body):
                            return tab
                        if REJECTED.search(body):
                            notify("employer_rejected")
                            return None
                        if not CHALLENGE.search(body):
                            continue
                        if not announced:
                            announced = True
                            notify("verification_pending")
                        if entered or (asked_on is not None and asked_on != tab):
                            continue
                        # Never touch cross-origin embedded widgets, CAPTCHAs or a
                        # previously open employer tab. Choose a unique challenge scope.
                        dialogs = tab.locator('[role="dialog"]:visible,dialog[open]:visible')
                        if dialogs.count() > 1:
                            continue
                        scope = dialogs.first if dialogs.count() == 1 else tab.locator("body")
                        if not CHALLENGE.search(scope.inner_text(timeout=350)):
                            continue
                        digits = scope.locator('input[maxlength="1"]:visible')
                        editable = scope.locator(
                            'input:visible:not([type="button"]):not([type="submit"]),textarea:visible,select:visible'
                        )
                        if digits.count() in (6, 8) and digits.count() == editable.count():
                            fields = digits
                        else:
                            fields = scope.locator(CODE_FIELDS)
                            if (
                                fields.count() != 1
                                or fields.first.get_attribute("maxlength") == "1"
                            ):
                                continue
                        if pending is None:
                            asked_on = tab
                            notify("code_requested")
                            pending, reader_thread = _begin_read(
                                read_code or (lambda: _read_code(deadline, stop))
                            )
                        try:
                            code = pending.get_nowait()
                        except Empty:
                            continue
                        # Reserve first, including invalid input and partial browser failures.
                        entered = True
                        count = fields.count()
                        if not re.fullmatch(r"[A-Za-z0-9]{6}|[A-Za-z0-9]{8}", code):
                            notify("manual_handoff")
                            continue
                        if not self._trusted(tab) or (count != 1 and len(code) != count):
                            notify("manual_handoff")
                            continue
                        for i, value in enumerate([code] if count == 1 else code):
                            if not self._trusted(tab):
                                break
                            fields.nth(i).fill(value, timeout=500)
                        del code
                        if self._trusted(tab):
                            verify = scope.get_by_role("button", name=VERIFY)
                            if verify.count() == 1 and verify.is_visible() and verify.is_enabled():
                                verify.click(timeout=650)
                        notify("code_entered")
                    except Error:
                        # Navigation, a disappearing modal, and expired controls are routine.
                        # Reinspect origin/receipt on the next pass without entering twice.
                        continue
                time.sleep(min(poll, max(0, deadline - time.monotonic())))
            notify("handoff_expired")
            return None
        finally:
            stop.set()
            if reader_thread is not None and read_code is None:
                reader_thread.join(timeout=0.5)

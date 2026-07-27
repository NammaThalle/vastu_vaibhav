"""Sign in to the supplier's Odoo customer portal and fetch order pages.

The password is only ever sent to the portal's sign-in form; it is never logged or stored
anywhere but the server's .env. Requests go one at a time with a short pause.
"""
import asyncio
import logging
import re

import httpx
from bs4 import BeautifulSoup

USER_AGENT = "Mozilla/5.0 (compatible; order-sync/1.0)"

# httpx logs every request URL at INFO; order links carry access tokens, so keep them out of logs.
logging.getLogger("httpx").setLevel(logging.WARNING)
MAX_LIST_PAGES = 20
PHONE_SIGN_IN = "/website/action/msvi-login"
WRONG_LOGIN = "The supplier did not accept the login. Check SUPPLIER_LOGIN and SUPPLIER_PASSWORD."


def is_phone(login: str) -> bool:
    """Same rule as the supplier's sign-in page: no @, only digits and phone punctuation, 10+ digits."""
    login = login.strip()
    return "@" not in login and re.fullmatch(r"[\d\s+()-]+", login) is not None and len(re.sub(r"\D", "", login)) >= 10


class SignInError(RuntimeError):
    pass


class PortalClient:
    def __init__(self, base_url: str, login: str, password: str, *, transport: httpx.AsyncBaseTransport | None = None,
                 pause: float = 1.0):
        self._login, self._password, self._pause = login, password, pause
        self._http = httpx.AsyncClient(base_url=base_url.rstrip("/"), follow_redirects=True, timeout=30,
                                       headers={"User-Agent": USER_AGENT}, transport=transport)

    async def __aenter__(self) -> "PortalClient":
        return self

    async def __aexit__(self, *exc) -> None:
        await self._http.aclose()

    async def _get(self, url: str) -> httpx.Response:
        response = await self._http.get(url)
        response.raise_for_status()
        if self._pause:
            await asyncio.sleep(self._pause)
        return response

    async def sign_in(self) -> None:
        page = await self._get("/web/login")
        token = BeautifulSoup(page.text, "html.parser").find("input", attrs={"name": "csrf_token"})
        if token is None:
            raise SignInError("The supplier's sign-in page has no form token; its layout may have changed")
        csrf = token.get("value", "")
        if is_phone(self._login):
            await self._sign_in_with_phone(csrf)
        else:
            await self._sign_in_with_email(csrf)
        # Either way, the order list must now open instead of the sign-in page.
        orders = await self._http.get("/my/orders")
        if orders.url.path.startswith("/web/login"):
            raise SignInError(WRONG_LOGIN)

    async def _sign_in_with_email(self, csrf: str) -> None:
        """Odoo's own sign-in form, with the fields a browser sends."""
        response = await self._http.post("/web/login", data={
            "login": self._login, "password": self._password, "csrf_token": csrf,
            "type": "password", "redirect": "/my/orders",
        })
        if response.url.path.startswith("/web/login") or 'name="password"' in response.text:
            raise SignInError(WRONG_LOGIN)

    async def _sign_in_with_phone(self, csrf: str) -> None:
        """The supplier's site signs in phone numbers through its own address, which answers in JSON:
        {"ok": true}, {"ok": true, "mfa": true} when a one-time code is needed, or {"e": "multi"}
        when several accounts share the number."""
        response = await self._http.post(PHONE_SIGN_IN, data={
            "login": self._login.strip(), "password": self._password, "csrf_token": csrf,
        })
        try:
            response.raise_for_status()
            answer = response.json()
        except (httpx.HTTPStatusError, ValueError):
            raise SignInError("The supplier's phone sign-in did not answer as expected; its site may have changed. "
                              "Try the account's email as SUPPLIER_LOGIN.") from None
        if not answer.get("ok"):
            if answer.get("e") == "multi":
                raise SignInError("More than one supplier account uses this phone number. Use the email as SUPPLIER_LOGIN.")
            raise SignInError(WRONG_LOGIN)
        if answer.get("mfa"):
            raise SignInError("The supplier account asks for a one-time code, which the sync cannot enter. Paste orders instead.")

    async def order_list_pages(self) -> list[str]:
        """The order list, following its numbered pages (/my/orders/page/2 and so on)."""
        first = await self._get("/my/orders")
        pages, seen = [first.text], {"/my/orders"}
        queue = sorted(set(re.findall(r'href="([^"]*/my/orders/page/\d+[^"]*)"', first.text)))
        while queue and len(pages) < MAX_LIST_PAGES:
            link = queue.pop(0).replace("&amp;", "&")
            if link in seen:
                continue
            seen.add(link)
            pages.append((await self._get(link)).text)
        return pages

    async def order_page(self, link: str) -> str:
        return (await self._get(link.replace("&amp;", "&"))).text

"""Small, sandbox-first SePay API v2 client for backend connection checks."""

import logging
import os
import time
from typing import Any

import requests

logger = logging.getLogger(__name__)

_BASE_URLS = {
    "sandbox": "https://userapi-sandbox.sepay.vn",
    "live": "https://userapi.sepay.vn",
}
_BANK_ACCOUNTS_PATH = "/v2/bank-accounts"
_TRANSACTIONS_PATH = "/v2/transactions"
_MAX_ATTEMPTS = 3


class SepayAPIError(RuntimeError):
    """Sanitized SePay errors that never include request headers or token values."""


def list_bank_accounts() -> tuple[str, Any]:
    mode = os.environ.get("SEPAY_MODE", "sandbox").strip().lower()
    base_url = _BASE_URLS.get(mode)
    if base_url is None:
        raise SepayAPIError("SEPAY_MODE must be sandbox or live")

    token = os.environ.get("SEPAY_API_TOKEN", "").strip()
    if not token:
        raise SepayAPIError("SEPAY_API_TOKEN is not configured")
    try:
        timeout_ms = int(os.environ.get("SEPAY_TIMEOUT_MS", "10000"))
    except ValueError as exc:
        raise SepayAPIError("SEPAY_TIMEOUT_MS must be an integer") from exc
    if not 1 <= timeout_ms <= 60_000:
        raise SepayAPIError("SEPAY_TIMEOUT_MS must be between 1 and 60000")

    url = f"{base_url}{_BANK_ACCOUNTS_PATH}"
    timeout = timeout_ms / 1000
    for attempt in range(_MAX_ATTEMPTS):
        try:
            response = requests.get(
                url,
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                timeout=timeout,
                allow_redirects=False,
            )
        except requests.RequestException as exc:
            if attempt + 1 == _MAX_ATTEMPTS:
                raise SepayAPIError("Could not connect to SePay API") from exc
            time.sleep(0.2 * (attempt + 1))
            continue

        if response.status_code in {429, 500, 502, 503, 504} and attempt + 1 < _MAX_ATTEMPTS:
            time.sleep(0.2 * (attempt + 1))
            continue
        if response.status_code in {401, 403}:
            raise SepayAPIError(f"SePay rejected the API token (HTTP {response.status_code})")
        if response.status_code < 200 or response.status_code >= 300:
            raise SepayAPIError(f"SePay API returned HTTP {response.status_code}")
        try:
            return mode, response.json()
        except ValueError as exc:
            raise SepayAPIError("SePay returned invalid JSON") from exc

    logger.error("SePay API connection attempts exhausted")
    raise SepayAPIError("Could not connect to SePay API")


def get_payment_qr_account() -> dict[str, str]:
    mode, payload = list_bank_accounts()
    accounts = payload.get("data", []) if isinstance(payload, dict) else payload
    if not isinstance(accounts, list):
        raise SepayAPIError("SePay returned an invalid bank account list")
    usable_accounts = [item for item in accounts if isinstance(item, dict) and item.get("bank_code") and item.get("account_number")]
    account_id = os.environ.get("SEPAY_PAYMENT_BANK_ACCOUNT_ID", "").strip()
    if account_id:
        account = next((item for item in usable_accounts if str(item.get("id", "")) == account_id), None)
        if account is None:
            raise SepayAPIError("SEPAY_PAYMENT_BANK_ACCOUNT_ID was not found in the selected SePay environment")
    elif len(usable_accounts) == 1:
        account = usable_accounts[0]
    elif not usable_accounts:
        raise SepayAPIError("No usable bank account is configured in the selected SePay environment")
    else:
        raise SepayAPIError("Set SEPAY_PAYMENT_BANK_ACCOUNT_ID when multiple SePay bank accounts are linked")
    return {
        "bank_code": str(account["bank_code"]).strip(),
        "account_number": str(account["account_number"]).strip(),
    }


def find_transactions(query: str, transfer_type: str | None = None) -> tuple[str, list[dict[str, Any]]]:
    mode = os.environ.get("SEPAY_MODE", "sandbox").strip().lower()
    base_url = _BASE_URLS.get(mode)
    if base_url is None:
        raise SepayAPIError("SEPAY_MODE must be sandbox or live")

    token = os.environ.get("SEPAY_API_TOKEN", "").strip()
    if not token:
        raise SepayAPIError("SEPAY_API_TOKEN is not configured")
    try:
        timeout_ms = int(os.environ.get("SEPAY_TIMEOUT_MS", "10000"))
    except ValueError as exc:
        raise SepayAPIError("SEPAY_TIMEOUT_MS must be an integer") from exc
    if not 1 <= timeout_ms <= 60_000:
        raise SepayAPIError("SEPAY_TIMEOUT_MS must be between 1 and 60000")

    for attempt in range(_MAX_ATTEMPTS):
        try:
            response = requests.get(
                f"{base_url}{_TRANSACTIONS_PATH}",
                params={"q": query, "per_page": 100, **({"transfer_type": transfer_type} if transfer_type else {})},
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                timeout=timeout_ms / 1000,
                allow_redirects=False,
            )
        except requests.RequestException as exc:
            if attempt + 1 == _MAX_ATTEMPTS:
                raise SepayAPIError("Could not connect to SePay API") from exc
            time.sleep(0.2 * (attempt + 1))
            continue

        if response.status_code in {429, 500, 502, 503, 504} and attempt + 1 < _MAX_ATTEMPTS:
            time.sleep(0.2 * (attempt + 1))
            continue
        if response.status_code in {401, 403}:
            raise SepayAPIError(f"SePay rejected the API token (HTTP {response.status_code})")
        if response.status_code < 200 or response.status_code >= 300:
            raise SepayAPIError(f"SePay API returned HTTP {response.status_code}")
        try:
            payload = response.json()
        except ValueError as exc:
            raise SepayAPIError("SePay returned invalid JSON") from exc
        transactions = payload.get("data", []) if isinstance(payload, dict) else []
        if not isinstance(transactions, list):
            raise SepayAPIError("SePay returned an invalid transaction list")
        return mode, [item for item in transactions if isinstance(item, dict)]

    logger.error("SePay transaction lookup attempts exhausted")
    raise SepayAPIError("Could not connect to SePay API")


def find_incoming_transactions(query: str, amount: int) -> tuple[str, list[dict[str, Any]]]:
    mode, transactions = find_transactions(query, "in")
    return mode, [
        item for item in transactions if int(item.get("amount_in", 0) or 0) == amount and str(item.get("transfer_type", "")).lower() == "in"
    ]

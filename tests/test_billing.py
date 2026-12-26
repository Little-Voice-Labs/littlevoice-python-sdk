"""pricing(), offers(), purchases() and checkout()."""

from __future__ import annotations

import json
from typing import Any, Dict

import httpx
import pytest

from littlevoice import (
    APIConnectionError,
    APIError,
    AuthenticationError,
    CheckoutResult,
    ErrorCodes,
    OffersResult,
    PricingResult,
    PurchasesResult,
    PurchaseStatuses,
)

from .conftest import USAGE, MakeAsyncClient, MakeClient, error_body, respond

PRICING_BODY: Dict[str, Any] = {
    "currency": "usd",
    "price_book_version": 2,
    "free_minutes": 30,
    "free_minutes_need_card": False,
    "billing": {"unit": "second", "minimum_seconds": 1, "round_up_to_seconds": 1},
    "packs": [
        {
            "code": "starter",
            "name": "Starter",
            "minutes": 200,
            "price_cents": 1000,
            "price_usd": "10.00",
            "rate_cents_per_minute": "5",
            "rate_usd_per_minute": "0.05",
        },
        {
            "code": "school",
            "name": "School",
            "minutes": 5000,
            "price_cents": 20000,
            "price_usd": "200.00",
            "rate_cents_per_minute": "4",
            "rate_usd_per_minute": "0.04",
        },
    ],
    "expiry": {"months": 12, "applies_to_free_minutes": True},
}

OFFER_ID = "6f1c1c9e-3b0a-4f53-9d4e-0c8f5d1f2a10"
OFFERS_BODY: Dict[str, Any] = {
    "offers": [
        {
            "id": OFFER_ID,
            "name": "District 2027",
            "minutes": 50000,
            "rate_usd_per_minute": "0.035",
            "price_usd": "1750.00",
            "last_buy_on": "2027-01-31",
        },
        {"id": "b2", "name": "Pilot", "minutes": 1000, "rate_usd_per_minute": "0.04", "price_usd": "40.00", "last_buy_on": None},
    ],
    "usage": USAGE,
}

PURCHASES_BODY: Dict[str, Any] = {
    "purchases": [
        {
            "checkout_id": "c1",
            "pack_code": None,
            "offer_id": OFFER_ID,
            "name": "District 2027",
            "minutes": 50000,
            "price_usd": "1750.00",
            "status": "payment_pending",
            "created_at": "2026-12-20T10:00:00+00:00",
            "paid_at": None,
        },
        {
            "checkout_id": "c0",
            "pack_code": "starter",
            "offer_id": None,
            "name": "Starter",
            "minutes": 200,
            "price_usd": "10.00",
            "status": "paid",
            "created_at": "2026-12-01T09:00:00+00:00",
            "paid_at": "2026-12-01T09:02:00+00:00",
        },
    ],
    "usage": USAGE,
}

CHECKOUT_BODY: Dict[str, Any] = {
    "checkout_id": "c2",
    "checkout_url": "https://checkout.stripe.com/c/pay/cs_test_123",
    "purchase": {
        "pack_code": "starter",
        "offer_id": None,
        "name": "Starter",
        "minutes": 200,
        "price_usd": "10.00",
        "price_book_version": 2,
    },
    "usage": USAGE,
}

BILLING_UNAVAILABLE = error_body("billing_unavailable", "Buying minutes isn't open yet.")


# --- pricing ----------------------------------------------------------------------------------


def test_pricing_request_and_every_field(make_client: MakeClient) -> None:
    lv, rec, _ = make_client(respond(body=PRICING_BODY))
    p = lv.pricing()
    req = rec.last
    assert req.method == "GET" and req.url.path == "/v1/pricing" and req.content == b""
    assert req.headers["authorization"] == "Bearer lv_test_key"
    assert req.headers["accept"] == "application/json"
    assert req.headers["user-agent"].startswith("littlevoice-python/")
    assert isinstance(p, PricingResult)
    assert (p.currency, p.price_book_version, p.free_minutes, p.free_minutes_need_card) == ("usd", 2, 30, False)
    assert (p.billing.unit, p.billing.minimum_seconds, p.billing.round_up_to_seconds) == ("second", 1, 1)
    assert (p.expiry.months, p.expiry.applies_to_free_minutes) == (12, True)
    s = p.packs[0]
    assert (s.code, s.name, s.minutes, s.price_cents) == ("starter", "Starter", 200, 1000)
    assert (s.price_usd, s.rate_cents_per_minute, s.rate_usd_per_minute) == ("10.00", "5", "0.05")
    assert [k.code for k in p.packs] == ["starter", "school"]
    assert p.raw == PRICING_BODY


def test_pricing_money_stays_a_string() -> None:
    p = PricingResult.from_dict(PRICING_BODY)
    assert all(isinstance(v, str) for v in (p.packs[0].price_usd, p.packs[0].rate_usd_per_minute, p.packs[0].rate_cents_per_minute))
    assert isinstance(p.packs[0].price_cents, int) and isinstance(p.expiry.months, int)


def test_pricing_needs_no_key(make_client: MakeClient) -> None:
    lv, rec, _ = make_client(respond(body=PRICING_BODY), api_key=None)
    assert lv.pricing().free_minutes == 30
    assert "authorization" not in rec.last.headers


def test_pricing_tolerates_missing_blocks() -> None:
    p = PricingResult.from_dict({"currency": "usd"})
    assert p.packs == [] and p.billing.unit == "" and p.expiry.months == 0


def test_pricing_unavailable_is_retried_then_raised(make_client: MakeClient) -> None:
    body = error_body("pricing_unavailable", "Prices can't be loaded right now.")
    lv, rec, sleeps = make_client(*[respond(503, body) for _ in range(3)])
    with pytest.raises(APIError) as info:
        lv.pricing()
    assert info.value.code == ErrorCodes.PRICING_UNAVAILABLE and info.value.status == 503
    assert len(rec.requests) == 3 and len(sleeps.calls) == 2


# --- offers -----------------------------------------------------------------------------------


def test_offers_request_and_every_field(make_client: MakeClient) -> None:
    lv, rec, _ = make_client(respond(body=OFFERS_BODY))
    r = lv.offers()
    req = rec.last
    assert req.method == "GET" and req.url.path == "/v1/offers" and req.content == b""
    assert req.headers["authorization"] == "Bearer lv_test_key"
    assert isinstance(r, OffersResult)
    o = r.offers[0]
    assert (o.id, o.name, o.minutes, o.rate_usd_per_minute, o.price_usd, o.last_buy_on) == (
        OFFER_ID,
        "District 2027",
        50000,
        "0.035",
        "1750.00",
        "2027-01-31",
    )
    assert r.offers[1].last_buy_on is None
    assert r.usage is not None and r.usage.minutes_remaining == 87.5
    assert r.raw == OFFERS_BODY


def test_offers_empty_and_without_usage(make_client: MakeClient) -> None:
    lv, _, _ = make_client(respond(body={"offers": []}))
    r = lv.offers()
    assert r.offers == [] and r.usage is None


def test_offers_without_key_is_an_authentication_error(make_client: MakeClient) -> None:
    lv, rec, _ = make_client(respond(401, error_body("invalid_api_key", "Custom offers need an API key.")), api_key=None)
    with pytest.raises(AuthenticationError) as info:
        lv.offers()
    assert info.value.code == ErrorCodes.INVALID_API_KEY
    assert "authorization" not in rec.last.headers and len(rec.requests) == 1
    message = info.value.message
    assert message.startswith("Custom offers need an API key.")
    assert "LITTLEVOICE_API_KEY" in message and "https://littlevoicelabs.com/signup" in message
    assert "https://littlevoicelabs.com/signup" in str(info.value)


def test_a_401_with_a_key_adds_no_signup_hint(make_client: MakeClient) -> None:
    lv, _, _ = make_client(respond(401, error_body("invalid_api_key", "This API key is not valid.")))
    with pytest.raises(AuthenticationError) as info:
        lv.offers()
    assert info.value.message == "This API key is not valid."


# --- purchases --------------------------------------------------------------------------------


def test_purchases_request_and_every_field(make_client: MakeClient) -> None:
    lv, rec, _ = make_client(respond(body=PURCHASES_BODY))
    r = lv.purchases()
    req = rec.last
    assert req.method == "GET" and req.url.path == "/v1/purchases" and req.content == b""
    assert req.headers["authorization"] == "Bearer lv_test_key"
    assert isinstance(r, PurchasesResult)
    pending, paid = r.purchases
    assert (pending.checkout_id, pending.pack_code, pending.offer_id, pending.name) == ("c1", None, OFFER_ID, "District 2027")
    assert (pending.minutes, pending.price_usd, pending.status) == (50000, "1750.00", PurchaseStatuses.PAYMENT_PENDING)
    assert (pending.created_at, pending.paid_at) == ("2026-12-20T10:00:00+00:00", None)
    assert (paid.checkout_id, paid.pack_code, paid.offer_id, paid.name, paid.minutes) == ("c0", "starter", None, "Starter", 200)
    assert (paid.price_usd, paid.status, paid.created_at, paid.paid_at) == (
        "10.00",
        PurchaseStatuses.PAID,
        "2026-12-01T09:00:00+00:00",
        "2026-12-01T09:02:00+00:00",
    )
    assert r.usage is not None and r.usage.tier == "payg"
    assert r.raw == PURCHASES_BODY


def test_purchases_is_retried_on_503(make_client: MakeClient) -> None:
    lv, rec, sleeps = make_client(respond(503, error_body("service_unavailable")), respond(body={"purchases": []}))
    assert lv.purchases().purchases == []
    assert len(rec.requests) == 2 and len(sleeps.calls) == 1


# --- checkout ---------------------------------------------------------------------------------


def test_checkout_pack_sends_json_and_parses_every_field(make_client: MakeClient) -> None:
    lv, rec, _ = make_client(respond(201, CHECKOUT_BODY))
    r = lv.checkout(pack="starter")
    req = rec.last
    assert req.method == "POST" and req.url.path == "/v1/checkout" and not req.url.query
    assert req.headers["content-type"] == "application/json"
    assert req.headers["authorization"] == "Bearer lv_test_key"
    assert req.headers["accept"] == "application/json"
    assert req.content == b'{"pack":"starter"}'
    assert isinstance(r, CheckoutResult)
    assert (r.checkout_id, r.checkout_url) == ("c2", "https://checkout.stripe.com/c/pay/cs_test_123")
    p = r.purchase
    assert (p.pack_code, p.offer_id, p.name, p.minutes, p.price_usd, p.price_book_version) == ("starter", None, "Starter", 200, "10.00", 2)
    assert r.usage is not None and r.usage.minutes_remaining == 87.5
    assert r.raw == CHECKOUT_BODY


def test_checkout_offer_sends_only_the_offer(make_client: MakeClient) -> None:
    body = {**CHECKOUT_BODY, "purchase": {**CHECKOUT_BODY["purchase"], "pack_code": None, "offer_id": OFFER_ID}}
    del body["usage"]
    lv, rec, _ = make_client(respond(201, body))
    r = lv.checkout(offer=OFFER_ID)
    assert json.loads(rec.last.content) == {"offer": OFFER_ID}
    assert rec.last.content == ('{"offer":"%s"}' % OFFER_ID).encode()
    assert (r.purchase.pack_code, r.purchase.offer_id) == (None, OFFER_ID)
    assert r.usage is None


@pytest.mark.parametrize(
    "kwargs, exc",
    [
        ({}, ValueError),
        ({"pack": "starter", "offer": OFFER_ID}, ValueError),
        ({"pack": ""}, ValueError),
        ({"offer": "  "}, ValueError),
        ({"pack": "", "offer": ""}, ValueError),
        ({"pack": 5}, TypeError),
        ({"offer": b"id"}, TypeError),
    ],
)
def test_checkout_validation_sends_nothing(make_client: MakeClient, kwargs: Dict[str, Any], exc: type) -> None:
    lv, rec, _ = make_client()
    with pytest.raises(exc):
        lv.checkout(**kwargs)
    assert rec.requests == []


def test_checkout_arguments_are_keyword_only(make_client: MakeClient) -> None:
    lv, rec, _ = make_client()
    with pytest.raises(TypeError):
        lv.checkout("starter")  # type: ignore[call-arg]
    assert rec.requests == []


def test_checkout_not_retried_on_503(make_client: MakeClient) -> None:
    lv, rec, sleeps = make_client(*[respond(503, BILLING_UNAVAILABLE) for _ in range(3)])
    with pytest.raises(APIError) as info:
        lv.checkout(pack="starter")
    assert info.value.code == ErrorCodes.BILLING_UNAVAILABLE and info.value.status == 503
    assert len(rec.requests) == 1 and sleeps.calls == []


def test_checkout_not_retried_on_connection_error(make_client: MakeClient) -> None:
    lv, rec, sleeps = make_client(*[httpx.ConnectError("refused") for _ in range(3)])
    with pytest.raises(APIConnectionError):
        lv.checkout(pack="starter")
    assert len(rec.requests) == 1 and sleeps.calls == []


def test_checkout_not_retried_on_timeout_or_429(make_client: MakeClient) -> None:
    lv, rec, sleeps = make_client(httpx.ReadTimeout("slow"), respond(429, error_body("rate_limited"), headers={"Retry-After": "1"}))
    with pytest.raises(APIConnectionError):
        lv.checkout(pack="starter")
    with pytest.raises(APIError) as info:
        lv.checkout(pack="starter")
    assert info.value.status == 429
    assert len(rec.requests) == 2 and sleeps.calls == []


@pytest.mark.parametrize(
    "status, code",
    [(404, "unknown_pack"), (404, "unknown_offer"), (422, "invalid_request")],
)
def test_checkout_errors(make_client: MakeClient, status: int, code: str) -> None:
    lv, rec, _ = make_client(respond(status, error_body(code)))
    with pytest.raises(APIError) as info:
        lv.checkout(pack="nope")
    assert (info.value.status, info.value.code) == (status, code)
    assert type(info.value) is APIError and len(rec.requests) == 1


# --- async ------------------------------------------------------------------------------------


@pytest.mark.anyio
async def test_async_billing_calls(make_async_client: MakeAsyncClient) -> None:
    lv, rec, _ = make_async_client(
        respond(body=PRICING_BODY), respond(body=OFFERS_BODY), respond(body=PURCHASES_BODY), respond(201, CHECKOUT_BODY)
    )
    async with lv:
        p = await lv.pricing()
        o = await lv.offers()
        u = await lv.purchases()
        c = await lv.checkout(pack="starter")
    assert [(r.method, r.url.path) for r in rec.requests] == [
        ("GET", "/v1/pricing"),
        ("GET", "/v1/offers"),
        ("GET", "/v1/purchases"),
        ("POST", "/v1/checkout"),
    ]
    assert rec.last.headers["content-type"] == "application/json" and rec.last.content == b'{"pack":"starter"}'
    assert p.packs[0].price_usd == "10.00" and o.offers[0].id == OFFER_ID
    assert u.purchases[0].status == PurchaseStatuses.PAYMENT_PENDING and c.purchase.minutes == 200


@pytest.mark.anyio
async def test_async_checkout_validation_and_no_retry(make_async_client: MakeAsyncClient) -> None:
    lv, rec, sleeps = make_async_client(respond(503, BILLING_UNAVAILABLE), httpx.ConnectError("refused"), respond(503, BILLING_UNAVAILABLE))
    with pytest.raises(ValueError):
        await lv.checkout()
    with pytest.raises(ValueError):
        await lv.checkout(pack="starter", offer=OFFER_ID)
    assert rec.requests == []
    with pytest.raises(APIError) as info:
        await lv.checkout(pack="starter")
    assert info.value.code == ErrorCodes.BILLING_UNAVAILABLE
    with pytest.raises(APIConnectionError):
        await lv.checkout(offer=OFFER_ID)
    assert len(rec.requests) == 2 and sleeps.calls == []


@pytest.mark.anyio
async def test_async_purchases_retried_on_503(make_async_client: MakeAsyncClient) -> None:
    lv, rec, sleeps = make_async_client(respond(503, error_body("service_unavailable")), respond(body=PURCHASES_BODY))
    assert len((await lv.purchases()).purchases) == 2
    assert len(rec.requests) == 2 and len(sleeps.calls) == 1

"""Prepare a dedicated customer account for authenticated evaluation questions.

- Registers the account if it does not exist (role: customer).
- Ensures the cart holds a small, deterministic set of in-stock products
  (subtotal below the free-shipping threshold so shipping/coupon math is visible).
- Never creates orders, never touches stock.

Credentials are read from the environment so they are never written to the repo:
    EVAL_EMAIL, EVAL_PASSWORD   (required)
    EVAL_BACKEND_URL            (default http://localhost:3001)
"""

from __future__ import annotations

import os
import sys

import httpx

BACKEND_URL = os.getenv("EVAL_BACKEND_URL", "http://localhost:3001").rstrip("/")
FREE_SHIPPING_THRESHOLD = 2_000_000


def login(client: httpx.Client, email: str, password: str) -> str | None:
    response = client.post(
        f"{BACKEND_URL}/api/users/login", json={"email": email, "password": password}
    )
    if response.status_code != 200:
        return None
    return response.json().get("accessToken")


def ensure_account(client: httpx.Client, email: str, password: str) -> str:
    token = login(client, email, password)
    if token:
        print("Account exists, logged in.")
        return token
    response = client.post(
        f"{BACKEND_URL}/api/users/register",
        json={"name": "Eval Agent Tester", "email": email, "password": password},
    )
    if response.status_code not in (200, 201):
        sys.exit(f"Register failed: {response.status_code} {response.text[:200]}")
    token = login(client, email, password)
    if not token:
        sys.exit("Login after register failed.")
    print("Account registered and logged in.")
    return token


def effective_price(product: dict) -> int:
    return int(product.get("salePrice") or product.get("price") or 0)


def pick_products(client: httpx.Client) -> list[dict]:
    """One Kamito paddle + one ball, both in stock, subtotal below free-ship threshold."""
    picks: list[dict] = []
    for search, max_price, name_prefix in (
        ("Kamito", 1_500_000, "vợt"),
        ("bóng", 300_000, "quả bóng"),
    ):
        response = client.get(
            f"{BACKEND_URL}/api/products/search",
            params={"search": search, "maxPrice": max_price, "limit": 50, "sort": "price_desc"},
        )
        response.raise_for_status()
        candidates = [
            p for p in response.json().get("data", [])
            if int(p.get("stock") or 0) >= 5
            and str(p.get("name", "")).lower().startswith(name_prefix)
            and p["_id"] not in {x["_id"] for x in picks}
        ]
        if candidates:
            picks.append(candidates[0])
    subtotal = sum(effective_price(p) for p in picks)
    if not picks or subtotal >= FREE_SHIPPING_THRESHOLD:
        sys.exit(f"Could not pick suitable cart products (subtotal={subtotal}).")
    return picks


def reset_cart(client: httpx.Client, token: str, products: list[dict]) -> None:
    headers = {"Authorization": f"Bearer {token}"}
    client.delete(f"{BACKEND_URL}/api/cart/clear/all", headers=headers)
    for product in products:
        response = client.post(
            f"{BACKEND_URL}/api/cart",
            json={"productId": product["_id"], "qty": 1},
            headers=headers,
        )
        if response.status_code not in (200, 201):
            sys.exit(f"Add to cart failed: {response.status_code} {response.text[:200]}")
    for product in products:
        print(f"  cart: {product['name']} | {effective_price(product):,}đ | stock {product.get('stock')}")
    print(f"  subtotal: {sum(effective_price(p) for p in products):,}đ")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    email = os.getenv("EVAL_EMAIL", "").strip()
    password = os.getenv("EVAL_PASSWORD", "").strip()
    if not email or not password:
        sys.exit("Set EVAL_EMAIL and EVAL_PASSWORD first.")
    with httpx.Client(timeout=30.0) as client:
        token = ensure_account(client, email, password)
        reset_cart(client, token, pick_products(client))
    print("Eval account ready.")


if __name__ == "__main__":
    main()

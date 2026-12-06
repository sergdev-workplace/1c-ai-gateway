"""Check a request that needs Ollama against the configured gateway."""

import httpx

if __name__ == "__main__":
    response = httpx.post(
        "http://127.0.0.1:8000/v1/preview",
        json={"customer_code": "DEMO-1", "text": "Поставьте, пожалуйста, 2 единицы товара LED-9."},
        timeout=120.0,
        trust_env=False,
    )
    response.raise_for_status()
    draft = response.json()["draft"]
    assert draft is not None, response.text
    assert draft["items"] == [{"sku": "LED-9", "qty": 2}], response.text
    print("Ollama preview returned LED-9 × 2.")

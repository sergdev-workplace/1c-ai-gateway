"""Verify the shipment demo against a disposable 1C fixture and a running gateway."""

import argparse

import httpx


def run(gateway: str, fixture: str) -> None:
    with httpx.Client(timeout=35, trust_env=False) as http:

        def action(step: str):
            response = http.post(f"{fixture.rstrip('/')}/{step}")
            assert response.is_success, response.text
            return response.json()

        def explain(order: str):
            url = f"{gateway.rstrip('/')}/v1/dispatch/{order}/MAIN/explain"
            response = http.post(url, json={"question": "Что делать с этим заказом сегодня?"})
            assert response.is_success, response.text
            return response.json()

        orders = action("prepare")
        first = explain(orders["order"])
        before = first["facts"]
        row = before["items"][0]
        assert before["status"] == "partial", before
        assert (row["available"], row["shortage"], row["confirmed_incoming"]) == (7, 3, 5), row
        assert row["reserved_for_order"] == 2 and row["reserved_for_others"] == 5, row
        assert row["incoming"][0]["link"].startswith("e1cib/"), row
        assert row["incoming"][0]["number"] == "18", row
        waiting = explain(orders["waiting"])["facts"]
        assert waiting["status"] == "waiting", waiting
        assert waiting["allowed_actions"] == ["confirm_supply"], waiting
        supply = waiting["items"][0]["incoming"][0]
        assert supply["date"] is None and not supply["confirmed"], supply
        assert explain(orders["ready"])["facts"]["status"] == "ready"
        remote = explain(orders["other_warehouse"])["facts"]
        row = remote["items"][0]
        assert (row["available"], row["reserved_at_other_warehouses"]) == (4, 12), row
        assert "check_other_warehouse" in remote["allowed_actions"], remote
        print("Before receipt: available 7, shortage 3, confirmed incoming 5.", flush=True)

        action("reject")
        assert explain(orders["order"])["facts"] == before
        print("Reposting and rejected movements preserved the original balances.", flush=True)

        action("receive_partial")
        row = explain(orders["order"])["facts"]["items"][0]
        assert (row["available"], row["shortage"], row["confirmed_incoming"]) == (9, 1, 3), row
        action("receive")
        after = explain(orders["order"])["facts"]
        assert after["status"] == "ready", after
        row = after["items"][0]
        assert (row["on_hand"], row["available"], row["shortage"]) == (15, 10, 0), row
        print("After posting receipt: stock 15, available 10, shortage 0.", flush=True)

        action("ship")
        assert explain(orders["order"])["facts"] == after
        action("reset")
        assert explain(orders["order"])["facts"] == before
        print("Shipment, rollback and reset restored the expected balances.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gateway", required=True)
    parser.add_argument("--fixture", required=True)
    args = parser.parse_args()
    run(args.gateway, args.fixture)

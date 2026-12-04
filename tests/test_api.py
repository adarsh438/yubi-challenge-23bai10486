"""FastAPI endpoint integration tests (/health, /price, /batch, /elasticity, /)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from bond_engine.api import app

client = TestClient(app)


def test_health_and_ui_routes() -> None:
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert "INDIA_NSE" in body["calendars"]

    ui = client.get("/")
    assert ui.status_code == 200
    assert "Yubi High-Precision Bond Pricing" in ui.text


def test_price_endpoint_ytm_roundtrip_and_curve_z_spread() -> None:
    payload = {
        "settlement_date": "2025-04-15",
        "ytm": "0.0725",
        "bond": {
            "bond_id": "IN0020240019",
            "face_value": "1000",
            "coupon_rate": "0.0750",
            "frequency": 2,
            "issue_date": "2024-01-15",
            "maturity_date": "2030-01-15",
            "day_count": "ACT/365F",
            "calendar_id": "INDIA_NSE",
            "call_schedule": [{"option_date": "2027-01-15", "price": "102"}],
        },
    }
    r1 = client.post("/price", json=payload)
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["bond_id"] == "IN0020240019"
    assert float(d1["ytw"]) <= float(d1["ytm"])
    assert abs(float(d1["risk"]["modified_duration"]) - float(d1["risk"]["fd_modified_duration"])) < 1e-7

    # Solve YTM back from clean price
    payload_px = {
        "settlement_date": "2025-04-15",
        "market_price": d1["clean_price"],
        "price_type": "clean",
        "bond": payload["bond"],
    }
    r2 = client.post("/price", json=payload_px)
    assert r2.status_code == 200
    assert abs(float(r2.json()["ytm"]) - 0.0725) < 1e-11

    # Curve + Z-spread
    payload_curve = {
        "settlement_date": "2025-04-15",
        "z_spread": "0.0125",
        "bond": payload["bond"],
        "yield_curve": {
            "interpolation": "CUBIC",
            "compounding": "CONTINUOUS",
            "points": [
                {"tenor": "6M", "rate": "0.062"},
                {"tenor": "2Y", "rate": "0.066"},
                {"tenor": "5Y", "rate": "0.071"},
                {"tenor": "10Y", "rate": "0.073"},
            ],
        },
    }
    r3 = client.post("/price", json=payload_curve)
    assert r3.status_code == 200
    assert r3.json()["mode"] == "curve"


def test_batch_endpoint_fast_reference_and_ytm_solve() -> None:
    bonds = [
        {
            "bond": {
                "bond_id": f"B_{i}",
                "face_value": "100",
                "coupon_rate": "0.07",
                "frequency": 2,
                "issue_date": "2024-01-15",
                "maturity_date": "2029-01-15",
            },
            "ytm": f"0.06{i}",
        }
        for i in range(5)
    ]
    r_fast = client.post("/batch", json={"settlement_date": "2025-04-15", "mode": "fast", "items": bonds})
    r_ref = client.post("/batch", json={"settlement_date": "2025-04-15", "mode": "reference", "items": bonds})
    assert r_fast.status_code == 200
    assert r_ref.status_code == 200
    df = r_fast.json()
    dr = r_ref.json()
    assert df["count"] == 5
    for i in range(5):
        assert abs(df["results"][i]["clean_price"] - float(dr["results"][i]["clean_price"])) < 1e-10

    # Fast YTM solve mode
    solve_items = [{"bond": bonds[i]["bond"], "market_price": str(df["results"][i]["clean_price"])} for i in range(5)]
    r_solve = client.post("/batch", json={"settlement_date": "2025-04-15", "mode": "fast", "items": solve_items})
    assert r_solve.status_code == 200
    for i in range(5):
        assert abs(r_solve.json()["results"][i]["ytm"] - float(bonds[i]["ytm"])) < 1e-11


def test_elasticity_endpoint_and_error_handling() -> None:
    payload = {
        "model_type": "LOGIT",
        "target_price": "100",
        "order_book": [
            {"price": "96.5", "quantity": "940"},
            {"price": "98.5", "quantity": "805"},
            {"price": "100.5", "quantity": "565"},
            {"price": "102.5", "quantity": "295"},
            {"price": "104.5", "quantity": "115"},
        ],
    }
    r = client.post("/elasticity", json=payload)
    assert r.status_code == 200
    data = r.json()
    assert float(data["price_elasticity"]) < 0
    assert abs(abs(float(data["elasticity_at_optimal"])) - 1.0) < 1e-9

    # Malformed NaN input must fail loudly with HTTP 422
    bad = {"settlement_date": "2025-04-15", "ytm": "NaN", "bond": {"bond_id": "X", "issue_date": "2024-01-01", "maturity_date": "2025-01-01"}}
    assert client.post("/price", json=bad).status_code == 422


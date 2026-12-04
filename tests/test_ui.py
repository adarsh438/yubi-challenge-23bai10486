"""Smoke tests for the Liquid Glass FastAPI frontend served at GET /."""

from __future__ import annotations

import re

from fastapi.testclient import TestClient

from bond_engine.api import app

client = TestClient(app)


def test_ui_smoke_structure_tokens_and_offline_self_contained() -> None:
    resp = client.get("/")
    assert resp.status_code == 200
    html = resp.text

    # Required branding and key element IDs across Header, Tabs, Pricer, Batch, Elasticity
    required_ids = [
        "health-pill",
        "docs-link",
        "tab-pricer",
        "tab-batch",
        "tab-elasticity",
        "pricer-form",
        "load-sample-bond",
        "kpi-grid",
        "py-chart",
        "cf-table",
        "btn-copy-json",
        "btn-dl-csv",
        "price-json-pre",
        "batch-input",
        "btn-batch-run",
        "batch-table",
        "e_model",
        "ob-table",
        "elasticity-chart",
        "el-sens-table",
    ]
    for elem_id in required_ids:
        assert f'id="{elem_id}"' in html, f"Missing element id={elem_id!r}"

    # Required Liquid Glass :root CSS variables & accessibility fallbacks
    for token in (
        "--bg: #05030A",
        "--purple-500: #8B5CF6",
        "--purple-400: #A78BFA",
        "--purple-600: #7C3AED",
        "--magenta: #D946EF",
        "--text: #EDE9FE",
        "--positive: #34D399",
        "--negative: #FB7185",
        "--warning: #FBBF24",
        "prefers-reduced-motion",
        "prefers-reduced-transparency",
        "backdrop-filter",
    ):
        assert token in html, f"Missing CSS design token/rule: {token!r}"

    # Strictly offline: zero external CDN stylesheet or script tags
    assert not re.search(r'<link[^>]+href=["\']https?://', html, flags=re.IGNORECASE)
    assert not re.search(r'<script[^>]+src=["\']https?://', html, flags=re.IGNORECASE)


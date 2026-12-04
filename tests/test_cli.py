"""CLI integration tests."""

from __future__ import annotations

import json
from pathlib import Path

from bond_engine.cli import main


def test_cli_demo_and_elasticity(capsys: object, tmp_path: Path) -> None:
    data_dir = Path(__file__).resolve().parent.parent / "data"
    rc = main(["demo", "--data-dir", str(data_dir)])
    assert rc == 0

    rc_el = main(["elasticity", "--input", str(data_dir / "sample_orderbook.csv"), "--target-price", "100"])
    assert rc_el == 0

    rc_batch = main(["batch", "--input", str(data_dir / "sample_bonds.json"), "--mode", "fast"])
    assert rc_batch == 0

    # Single bond JSON CLI
    sample = json.loads((data_dir / "sample_bonds.json").read_text(encoding="utf-8"))
    single_file = tmp_path / "single.json"
    single_payload = {
        "settlement_date": sample["settlement_date"],
        "ytm": sample["bonds"][0]["ytm"],
        "bond": {k: v for k, v in sample["bonds"][0].items() if k != "ytm"},
    }
    single_file.write_text(json.dumps(single_payload), encoding="utf-8")
    rc_px = main(["price", "--input", str(single_file)])
    assert rc_px == 0


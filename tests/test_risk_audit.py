from smart_trader.risk.audit import RiskAuditLog


def test_record_list_and_persistence(tmp_path):
    path = tmp_path / "risk.sqlite"
    audit = RiskAuditLog(path)
    first = audit.record(
        action="open_position", source="manual", instrument="EURUSD", side="buy", volume="0.01",
        approved=False, reasons=["Stop loss is required"], metrics={"risk_per_trade_pct": "0.1"},
        request={"instrument": "EURUSD"}, now=100.0,
    )
    assert first["approved"] is False
    assert first["reasons"] == ["Stop loss is required"]
    audit.record(
        action="close_position", source="strategy:trend", instrument="EURUSD", approved=True,
        reasons=[], metrics={}, request={"position_id": "7"}, now=200.0,
    )
    reopened = RiskAuditLog(path)
    entries = reopened.list()
    assert [entry["ts"] for entry in entries] == [200.0, 100.0]
    latest = entries[0]
    assert latest["approved"] is True
    assert latest["source"] == "strategy:trend"
    assert latest["action"] == "close_position"
    oldest = entries[1]
    assert oldest["metrics"] == {"risk_per_trade_pct": "0.1"}
    assert oldest["request"] == {"instrument": "EURUSD"}
    assert len(reopened.list(limit=1)) == 1


def test_state_key_value_round_trip(tmp_path):
    audit = RiskAuditLog(tmp_path / "risk.sqlite")
    assert audit.get_state("daily:2026-12-22") is None
    audit.set_state("daily:2026-12-22", {"equity": "10000"}, now=10.0)
    assert audit.get_state("daily:2026-12-22") == {"equity": "10000"}
    audit.set_state("daily:2026-12-22", {"equity": "9900"}, now=20.0)
    assert audit.get_state("daily:2026-12-22") == {"equity": "9900"}
    reopened = RiskAuditLog(tmp_path / "risk.sqlite")
    assert reopened.get_state("daily:2026-12-22") == {"equity": "9900"}

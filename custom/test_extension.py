from unittest.mock import Mock
import pytest
import extension as ext


def test_read_only_inspection(monkeypatch):
    doc = Mock(Name="Part1", FullName="", Type=1, Dirty=True, ReadOnly=True)
    monkeypatch.setattr(ext, "live", lambda: doc)
    result = ext.se_identify_active_document()
    assert result["modified"] and result["read_only"]
    failure = ext.se_create_edge_round(result["target_token"], [], .003)
    assert failure["status"] == "rejected" and not failure["may_have_modified"]


def test_switch_rejects_write(monkeypatch):
    first, second = Mock(Type=1), Mock(Type=1)
    monkeypatch.setattr(ext, "live", lambda: first)
    token = ext.se_identify_active_document()["target_token"]
    monkeypatch.setattr(ext, "live", lambda: second)
    assert ext.se_create_edge_chamfer(token, [], .0005)["status"] == "rejected"
    second.Models.Item.assert_not_called()


def test_negative_edge():
    with pytest.raises(ValueError):
        ext.EdgeSelection(face_index=0, edge_index=-1)

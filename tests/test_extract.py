"""Tests for extract_vb6() — graphify-compatible extractor."""
import pytest
from pathlib import Path
from vb6parser import extract_vb6


@pytest.fixture()
def bas_file(tmp_path):
    f = tmp_path / "sample.bas"
    f.write_text(
        "Public Function Add(a As Integer, b As Integer) As Integer\n"
        "    Add = a + b\n"
        "End Function\n"
        "\n"
        "Public Sub PrintResult(result As Integer)\n"
        "    MsgBox CStr(result)\n"
        "End Sub\n"
    )
    return f


@pytest.fixture()
def calls_file(tmp_path):
    f = tmp_path / "calls.bas"
    f.write_text(
        "Public Function ComputeScore(data As Integer) As Integer\n"
        "    ComputeScore = data * 2\n"
        "End Function\n"
        "\n"
        "Public Function Normalize(value As Double) As Double\n"
        "    Normalize = value / 100.0\n"
        "End Function\n"
        "\n"
        "Public Function RunAnalysis(data As Integer) As Double\n"
        "    Dim score As Integer\n"
        "    score = ComputeScore(data)\n"
        "    RunAnalysis = Normalize(score)\n"
        "End Function\n"
    )
    return f


@pytest.fixture()
def cls_file(tmp_path):
    f = tmp_path / "sample.cls"
    f.write_text(
        "Private m_name As String\n"
        "\n"
        "Public Property Get Name() As String\n"
        "    Name = m_name\n"
        "End Property\n"
        "\n"
        "Public Sub Initialize(name As String)\n"
        "    m_name = name\n"
        "End Sub\n"
        "\n"
        "Public Function GetGreeting() As String\n"
        "    GetGreeting = \"Hello \" & m_name\n"
        "End Function\n"
    )
    return f


# ── basic structure ───────────────────────────────────────────────────────────

def test_returns_nodes_and_edges(bas_file):
    result = extract_vb6(bas_file)
    assert "nodes" in result
    assert "edges" in result


def test_file_node_emitted(bas_file):
    result = extract_vb6(bas_file)
    labels = [n["label"] for n in result["nodes"]]
    assert "sample.bas" in labels


def test_finds_functions(bas_file):
    result = extract_vb6(bas_file)
    labels = [n["label"] for n in result["nodes"]]
    assert any("Add" in l for l in labels)


def test_finds_subs(bas_file):
    result = extract_vb6(bas_file)
    labels = [n["label"] for n in result["nodes"]]
    assert any("PrintResult" in l for l in labels)


def test_contains_edges(bas_file):
    result = extract_vb6(bas_file)
    contains = [e for e in result["edges"] if e["relation"] == "contains"]
    assert len(contains) >= 2


def test_contains_edges_confidence(bas_file):
    result = extract_vb6(bas_file)
    for e in result["edges"]:
        if e["relation"] == "contains":
            assert e["confidence"] == "EXTRACTED"


def test_no_dangling_edges(bas_file):
    result = extract_vb6(bas_file)
    node_ids = {n["id"] for n in result["nodes"]}
    for e in result["edges"]:
        assert e["source"] in node_ids, f"Dangling source: {e}"


def test_source_file_set(bas_file):
    result = extract_vb6(bas_file)
    for n in result["nodes"]:
        assert "source_file" in n
    for e in result["edges"]:
        assert "source_file" in e


def test_source_location_set(bas_file):
    result = extract_vb6(bas_file)
    non_file = [n for n in result["nodes"] if n["label"] != "sample.bas"]
    assert all("source_location" in n for n in non_file)


# ── call graph ────────────────────────────────────────────────────────────────

def test_calls_edges_emitted(calls_file):
    result = extract_vb6(calls_file)
    calls = [e for e in result["edges"] if e["relation"] == "calls"]
    assert len(calls) > 0


def test_calls_confidence(calls_file):
    result = extract_vb6(calls_file)
    for e in result["edges"]:
        if e["relation"] == "calls":
            assert e["confidence"] == "EXTRACTED"
            assert e["weight"] == 1.0


def test_calls_context(calls_file):
    result = extract_vb6(calls_file)
    for e in result["edges"]:
        if e["relation"] == "calls":
            assert e.get("context") == "call"


def test_calls_no_self_loops(calls_file):
    result = extract_vb6(calls_file)
    for e in result["edges"]:
        if e["relation"] == "calls":
            assert e["source"] != e["target"]


def test_runanalysis_calls_computescore(calls_file):
    result = extract_vb6(calls_file)
    calls = {(e["source"], e["target"]) for e in result["edges"] if e["relation"] == "calls"}
    by_label = {n["label"]: n["id"] for n in result["nodes"]}
    src = next((v for k, v in by_label.items() if "RunAnalysis" in k), None)
    tgt = next((v for k, v in by_label.items() if "ComputeScore" in k), None)
    assert src and tgt
    assert (src, tgt) in calls


def test_runanalysis_calls_normalize(calls_file):
    result = extract_vb6(calls_file)
    calls = {(e["source"], e["target"]) for e in result["edges"] if e["relation"] == "calls"}
    by_label = {n["label"]: n["id"] for n in result["nodes"]}
    src = next((v for k, v in by_label.items() if "RunAnalysis" in k), None)
    tgt = next((v for k, v in by_label.items() if "Normalize" in k), None)
    assert src and tgt
    assert (src, tgt) in calls


def test_calls_deduplication(calls_file):
    result = extract_vb6(calls_file)
    pairs = [(e["source"], e["target"]) for e in result["edges"] if e["relation"] == "calls"]
    assert len(pairs) == len(set(pairs))


# ── .cls class module ─────────────────────────────────────────────────────────

def test_cls_file_node_emitted(cls_file):
    result = extract_vb6(cls_file)
    labels = [n["label"] for n in result["nodes"]]
    assert "sample.cls" in labels


def test_cls_class_node_emitted(cls_file):
    result = extract_vb6(cls_file)
    labels = [n["label"] for n in result["nodes"]]
    assert any("sample" in l.lower() for l in labels if l != "sample.cls")


def test_cls_finds_methods(cls_file):
    result = extract_vb6(cls_file)
    labels = [n["label"] for n in result["nodes"]]
    assert any("Initialize" in l for l in labels)
    assert any("GetGreeting" in l for l in labels)


def test_cls_no_dangling_edges(cls_file):
    result = extract_vb6(cls_file)
    node_ids = {n["id"] for n in result["nodes"]}
    for e in result["edges"]:
        assert e["source"] in node_ids, f"Dangling: {e}"


# ── error handling ────────────────────────────────────────────────────────────

def test_parse_error_returns_error_key(tmp_path):
    f = tmp_path / "bad.bas"
    f.write_text("Sub !!!Invalid\n")
    result = extract_vb6(f)
    assert "error" in result
    assert result["nodes"] == []


# ── raw_calls (unresolved cross-file calls) ───────────────────────────────────

@pytest.fixture()
def cross_file(tmp_path):
    """Caller calls ExternalHelper which is not defined in this file."""
    f = tmp_path / "caller.bas"
    f.write_text(
        "Public Sub RunJob()\n"
        "    ExternalHelper\n"
        "End Sub\n"
    )
    return f


def test_raw_calls_key_present(cross_file):
    result = extract_vb6(cross_file)
    assert "raw_calls" in result


def test_raw_calls_unresolved_captured(cross_file):
    result = extract_vb6(cross_file)
    callees = [rc["callee"] for rc in result["raw_calls"]]
    assert "ExternalHelper" in callees


def test_raw_calls_format(cross_file):
    result = extract_vb6(cross_file)
    for rc in result["raw_calls"]:
        assert "caller_nid" in rc
        assert "callee" in rc
        assert "is_member_call" in rc
        assert "source_file" in rc
        assert "source_location" in rc


def test_raw_calls_empty_when_all_resolved(calls_file):
    """When all calls resolve within the file, raw_calls is empty."""
    result = extract_vb6(calls_file)
    assert result["raw_calls"] == []


def test_raw_calls_member_call_flagged(tmp_path):
    """obj.Method() calls must be flagged is_member_call=True."""
    f = tmp_path / "mod.bas"
    f.write_text(
        "Public Sub DoWork()\n"
        "    obj.Process\n"
        "End Sub\n"
    )
    result = extract_vb6(f)
    member_rcs = [rc for rc in result["raw_calls"] if rc["is_member_call"]]
    assert len(member_rcs) > 0


def test_raw_calls_excludes_self_recursive_calls(tmp_path):
    """Self-recursive calls are resolved (within-file) — must not appear in raw_calls."""
    f = tmp_path / "recursive.bas"
    f.write_text(
        "Public Function Factorial(n As Integer) As Integer\n"
        "    If n <= 1 Then\n"
        "        Factorial = 1\n"
        "    Else\n"
        "        Factorial = n * Factorial(n - 1)\n"
        "    End If\n"
        "End Function\n"
    )
    result = extract_vb6(f)
    self_refs = [rc for rc in result["raw_calls"] if rc["callee"].lower() == "factorial"]
    assert self_refs == [], f"Self-recursive call leaked into raw_calls: {self_refs}"


# ── method edges (.cls) ───────────────────────────────────────────────────────

def test_cls_method_edges_emitted(cls_file):
    result = extract_vb6(cls_file)
    method_edges = [e for e in result["edges"] if e["relation"] == "method"]
    assert len(method_edges) >= 2  # Initialize, GetGreeting (Property Get counts too)


def test_cls_method_edge_source_is_class(cls_file):
    result = extract_vb6(cls_file)
    node_by_id = {n["id"]: n for n in result["nodes"]}
    class_node = next(n for n in result["nodes"] if n["label"] == "sample")
    for e in result["edges"]:
        if e["relation"] == "method":
            assert e["source"] == class_node["id"], \
                f"method edge source should be class node, got {node_by_id.get(e['source'])}"


def test_bas_has_no_method_edges(bas_file):
    result = extract_vb6(bas_file)
    method_edges = [e for e in result["edges"] if e["relation"] == "method"]
    assert method_edges == []


# ── Implements / inherits ─────────────────────────────────────────────────────

@pytest.fixture()
def implements_cls(tmp_path):
    f = tmp_path / "ConcreteAccount.cls"
    f.write_text(
        "Implements IAccount\n"
        "\n"
        "Public Sub Initialize(id As String)\n"
        "End Sub\n"
    )
    return f


def test_inherits_edge_emitted(implements_cls):
    result = extract_vb6(implements_cls)
    inherits = [e for e in result["edges"] if e["relation"] == "inherits"]
    assert len(inherits) == 1


def test_inherits_edge_target_label(implements_cls):
    result = extract_vb6(implements_cls)
    node_by_id = {n["id"]: n for n in result["nodes"]}
    inherits = [e for e in result["edges"] if e["relation"] == "inherits"]
    assert inherits, "no inherits edge found"
    tgt_label = node_by_id.get(inherits[0]["target"], {}).get("label", "")
    assert tgt_label == "IAccount"


def test_no_inherits_for_bas(bas_file):
    result = extract_vb6(bas_file)
    assert not any(e["relation"] == "inherits" for e in result["edges"])

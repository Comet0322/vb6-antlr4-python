"""graphify-compatible extractor: extract_vb6(path) -> {"nodes": [...], "edges": [...]}"""
from __future__ import annotations

import re
from pathlib import Path

from antlr4 import ParserRuleContext, TerminalNode

from vb6parser._antlr.VisualBasic6Parser import VisualBasic6Parser
from vb6parser._parser import ParseError, Parser

_PROC_CONTEXT_TYPES = (
    VisualBasic6Parser.SubStmtContext,
    VisualBasic6Parser.FunctionStmtContext,
    VisualBasic6Parser.PropertyGetStmtContext,
    VisualBasic6Parser.PropertyLetStmtContext,
    VisualBasic6Parser.PropertySetStmtContext,
)

_MEMBER_CALL_CONTEXT_TYPES = (
    VisualBasic6Parser.ICS_B_MemberProcedureCallContext,
    VisualBasic6Parser.ICS_S_MembersCallContext,
)

_CALL_CONTEXT_TYPES = (
    VisualBasic6Parser.ICS_B_ProcedureCallContext,
    VisualBasic6Parser.ICS_S_ProcedureOrArrayCallContext,
    *_MEMBER_CALL_CONTEXT_TYPES,
)


def _make_id(*parts: str) -> str:
    combined = "_".join(p.strip("_.") for p in parts if p)
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", combined)
    return cleaned.strip("_").lower()


def _file_stem(path: Path) -> str:
    parent = path.parent.name
    if parent and parent not in (".", ""):
        return f"{parent}.{path.stem}"
    return path.stem


def _proc_name(ctx: ParserRuleContext) -> str | None:
    ident = ctx.ambiguousIdentifier()
    if ident is None:
        ident = getattr(ctx, "certainIdentifier", lambda: None)()
    if ident is None:
        return None
    return ident.getText()


def _walk(ctx: ParserRuleContext, target_types: tuple, results: list) -> None:
    if isinstance(ctx, target_types):
        results.append(ctx)
    if isinstance(ctx, TerminalNode):
        return
    for i in range(ctx.getChildCount()):
        child = ctx.getChild(i)
        if isinstance(child, ParserRuleContext):
            _walk(child, target_types, results)


def _call_name(ctx: ParserRuleContext) -> str | None:
    if isinstance(ctx, VisualBasic6Parser.ICS_B_ProcedureCallContext):
        ci = ctx.certainIdentifier()
        return ci.getText() if ci else None
    if isinstance(ctx, _MEMBER_CALL_CONTEXT_TYPES):
        ai = ctx.ambiguousIdentifier()
        return ai.getText() if ai else None
    if isinstance(ctx, VisualBasic6Parser.ICS_S_ProcedureOrArrayCallContext):
        ai = ctx.ambiguousIdentifier()
        return ai.getText() if ai else None
    return None


def extract_vb6(path: Path) -> dict:
    """Extract procedure nodes and calls edges from a VB6 .bas/.cls/.frm file."""
    str_path = str(path)
    nodes: list[dict] = []
    edges: list[dict] = []
    seen_ids: set[str] = set()

    def add_node(nid: str, label: str, line: int) -> None:
        if nid not in seen_ids:
            seen_ids.add(nid)
            nodes.append({
                "id": nid,
                "label": label,
                "file_type": "code",
                "source_file": str_path,
                "source_location": f"L{line}",
            })

    def add_edge(src: str, tgt: str, relation: str, line: int,
                 confidence: str = "EXTRACTED", weight: float = 1.0,
                 context: str | None = None) -> None:
        edge: dict = {
            "source": src,
            "target": tgt,
            "relation": relation,
            "confidence": confidence,
            "source_file": str_path,
            "source_location": f"L{line}",
            "weight": weight,
        }
        if context:
            edge["context"] = context
        edges.append(edge)

    raw_calls: list[dict] = []

    try:
        tree = Parser().parse_file(path)
    except ParseError as e:
        return {"nodes": [], "edges": [], "raw_calls": [], "error": str(e)}
    except Exception as e:
        return {"nodes": [], "edges": [], "raw_calls": [], "error": str(e)}

    stem = _file_stem(path)
    file_nid = _make_id(str_path)
    add_node(file_nid, path.name, 1)

    is_class = path.suffix.lower() == ".cls"
    if is_class:
        class_nid = _make_id(stem)
        add_node(class_nid, path.stem, 1)
        add_edge(file_nid, class_nid, "contains", 1)
        parent_nid = class_nid
    else:
        parent_nid = file_nid

    # Collect all procedure contexts
    proc_ctxs: list[ParserRuleContext] = []
    _walk(tree, _PROC_CONTEXT_TYPES, proc_ctxs)

    # Build procedure nodes + name→nid index
    proc_nid_by_name: dict[str, str] = {}
    for ctx in proc_ctxs:
        name = _proc_name(ctx)
        if not name:
            continue
        line = ctx.start.line
        nid = _make_id(stem, name)
        add_node(nid, f"{name}()", line)
        add_edge(parent_nid, nid, "contains", line)
        if is_class:
            add_edge(parent_nid, nid, "method", line)
        proc_nid_by_name[name.lower()] = nid

    # Emit inherits edges for Implements declarations (class modules only)
    if is_class:
        impl_ctxs: list[ParserRuleContext] = []
        _walk(tree, (VisualBasic6Parser.ImplementsStmtContext,), impl_ctxs)
        for impl_ctx in impl_ctxs:
            iface_ident = impl_ctx.ambiguousIdentifier()
            if not iface_ident:
                continue
            iface_name = iface_ident.getText()
            iface_nid = _make_id(iface_name)
            add_node(iface_nid, iface_name, impl_ctx.start.line)
            add_edge(class_nid, iface_nid, "inherits", impl_ctx.start.line)

    # Emit calls edges: walk each proc body for call sites
    seen_call_pairs: set[tuple[str, str]] = set()

    for caller_ctx in proc_ctxs:
        caller_name = _proc_name(caller_ctx)
        if not caller_name:
            continue
        caller_nid = proc_nid_by_name.get(caller_name.lower())
        if not caller_nid:
            continue

        call_sites: list[ParserRuleContext] = []
        _walk(caller_ctx, _CALL_CONTEXT_TYPES, call_sites)

        for site in call_sites:
            callee_name = _call_name(site)
            if not callee_name:
                continue
            is_member = isinstance(site, _MEMBER_CALL_CONTEXT_TYPES)
            callee_nid = proc_nid_by_name.get(callee_name.lower())
            if callee_nid:
                if callee_nid != caller_nid:
                    pair = (caller_nid, callee_nid)
                    if pair not in seen_call_pairs:
                        seen_call_pairs.add(pair)
                        add_edge(caller_nid, callee_nid, "calls", site.start.line,
                                 confidence="EXTRACTED", weight=1.0, context="call")
                # else: self-call — resolved but not useful; drop silently
            else:
                raw_calls.append({
                    "caller_nid": caller_nid,
                    "callee": callee_name,
                    "is_member_call": is_member,
                    "source_file": str_path,
                    "source_location": f"L{site.start.line}",
                })

    return {"nodes": nodes, "edges": edges, "raw_calls": raw_calls}

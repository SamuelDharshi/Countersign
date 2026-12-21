"""Architectural guarantees: (1) no LLM import under core/gate; (2) only core/gate writes journal_entries / payments."""
import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LLM_MODULES = ("core.llm", "core.agents", "anthropic", "openai", "langchain", "langgraph", "litellm", "httpx_sse", "google.generativeai", "cohere", "mistralai")
LEDGER_CLASSES = {"JournalEntry", "JournalLine", "Payment"}
LEDGER_TABLES = ("journal_entries", "journal_lines", "payments")


def _py(root: Path):
    return [p for p in root.rglob("*.py") if ".venv" not in p.parts and "__pycache__" not in p.parts]


def test_no_gate_module_imports_an_llm_client():
    offenders = []
    for f in _py(ROOT / "core" / "gate"):
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            mods = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""] if isinstance(n, ast.ImportFrom) else []
            offenders += [(f.name, m) for m in mods if any(m == b or m.startswith(b + ".") for b in LLM_MODULES)]
    assert not offenders, f"LLM imports inside the gate: {offenders}"


def test_gate_package_is_non_empty():
    assert (ROOT / "core/gate/rules.py").exists() and (ROOT / "core/gate/service.py").exists()


def test_only_the_gate_writes_journal_entries_and_payments():
    offenders = []
    allowed = {ROOT / "core" / "gate"}
    for base in (ROOT / "core", ROOT / "apps"):
        for f in _py(base):
            if any(a in f.parents for a in allowed) or f.name == "models.py":
                continue
            src = f.read_text(encoding="utf-8")
            tree = ast.parse(src)
            for n in ast.walk(tree):
                if isinstance(n, ast.Call):
                    fn = n.func
                    name = fn.id if isinstance(fn, ast.Name) else fn.attr if isinstance(fn, ast.Attribute) else ""
                    if name in LEDGER_CLASSES:
                        offenders.append((str(f.relative_to(ROOT)), n.lineno, f"constructs {name}"))
                    if name in ("insert", "update", "delete") and n.args and isinstance(n.args[0], ast.Name) and n.args[0].id in LEDGER_CLASSES:
                        offenders.append((str(f.relative_to(ROOT)), n.lineno, f"{name}({n.args[0].id})"))
                if isinstance(n, ast.Constant) and isinstance(n.value, str):
                    if re.search(r"\b(insert\s+into|update|delete\s+from)\s+(" + "|".join(LEDGER_TABLES) + r")\b", n.value, re.I):
                        offenders.append((str(f.relative_to(ROOT)), n.lineno, "raw SQL write"))
    assert not offenders, f"ledger writes outside core/gate: {offenders}"

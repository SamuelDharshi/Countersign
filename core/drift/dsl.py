"""Typed transform DSL (FR-13). The ONLY thing an LLM may emit to repair a feed. Pure interpreter, no eval, no I/O."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Annotated, Literal

from pydantic import BaseModel, Field, TypeAdapter

Row = dict[str, object]


class TransformError(ValueError):
    pass


class Rename(BaseModel):
    op: Literal["rename"]
    from_: str = Field(alias="from")
    to: str


class Scale(BaseModel):
    op: Literal["scale"]
    column: str
    factor: Decimal


class Unnest(BaseModel):
    op: Literal["unnest"]
    column: str                      # column holding a dict (or JSON object string)
    mapping: dict[str, str]          # key in the nested object -> new top-level column
    drop_original: bool = True


class EnumMap(BaseModel):
    op: Literal["enum_map"]
    column: str
    mapping: dict[str, str]
    default: str | None = None       # if None, an unmapped value is an error (never silently passed through)


class ReEncode(BaseModel):
    op: Literal["re_encode"]
    column: str
    from_encoding: str
    to_encoding: str


class Cast(BaseModel):
    op: Literal["cast"]
    column: str
    to: Literal["int", "decimal", "str"]


Op = Annotated[Rename | Scale | Unnest | EnumMap | ReEncode | Cast, Field(discriminator="op")]


class Program(BaseModel):
    ops: list[Op] = Field(max_length=20)


PROGRAM_SCHEMA = TypeAdapter(Program)


def parse_program(obj: object) -> Program:
    return Program.model_validate(obj)


def _num(v: object) -> Decimal:
    try:
        return Decimal(str(v).strip())
    except InvalidOperation as e:
        raise TransformError(f"not numeric: {v!r}") from e


def apply(program: Program, rows: list[Row]) -> list[Row]:
    out = [dict(r) for r in rows]
    for op in program.ops:
        for i, r in enumerate(out):
            try:
                _apply_one(op, r)
            except (TransformError, KeyError, UnicodeError, ValueError) as e:
                raise TransformError(f"row {i}: {op.op}: {e!r}") from e
    return out


def _apply_one(op, r: Row) -> None:
    if op.op == "rename":
        if op.from_ not in r:
            raise KeyError(f"missing column {op.from_}")
        if op.to in r and op.to != op.from_:
            raise TransformError(f"rename target {op.to} already exists")
        r[op.to] = r.pop(op.from_)
    elif op.op == "scale":
        r[op.column] = _num(r[op.column]) * op.factor
    elif op.op == "unnest":
        import json
        nested = r[op.column]
        if isinstance(nested, str):
            nested = json.loads(nested)
        if not isinstance(nested, dict):
            raise TransformError("unnest target is not an object")
        for k, new in op.mapping.items():
            r[new] = nested[k]
        if op.drop_original:
            r.pop(op.column)
    elif op.op == "enum_map":
        v = r[op.column]
        if v in op.mapping:
            r[op.column] = op.mapping[v]
        elif op.default is not None:
            r[op.column] = op.default
        else:
            raise TransformError(f"unmapped enum value {v!r}")
    elif op.op == "re_encode":
        r[op.column] = str(r[op.column]).encode(op.from_encoding).decode(op.to_encoding)
    elif op.op == "cast":
        v = r[op.column]
        if op.to == "int":
            d = _num(v)
            if d != d.to_integral_value():
                raise TransformError(f"cast to int would lose information: {v!r}")
            r[op.column] = int(d)
        elif op.to == "decimal":
            r[op.column] = _num(v)
        else:
            r[op.column] = str(v)

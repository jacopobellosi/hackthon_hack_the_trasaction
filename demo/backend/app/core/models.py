"""Contract types shared by checks, runner, API and (mirrored) frontend.

Changing these shapes is an architectural change: see docs/ARCHITECTURE.md.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field


class Status(StrEnum):
    PASS = "pass"
    WARN = "warn"
    FAIL = "fail"
    ERROR = "error"
    SKIPPED = "skipped"


class Category(StrEnum):
    IDENTITY = "identity"
    DOMAIN = "domain"
    PAYMENTS = "payments"
    REPUTATION = "reputation"
    CONTENT = "content"


class Kind(StrEnum):
    DETERMINISTIC = "deterministic"
    AGENTIC = "agentic"


class CheckMeta(BaseModel):
    id: str
    name: str
    description: str
    category: Category
    kind: Kind
    weight: float = 1.0
    depends_on: list[str] = Field(default_factory=list)


class Evidence(BaseModel):
    label: str
    value: str
    url: str | None = None


# Where a result comes from, so an analyst can tell facts from guesses:
# observed = read directly from a source (registry, DNS, page, blacklist);
# inferred = extracted or judged by an LLM from web sources (grounded, but a model read it);
# simulated = demo data, not a real source; missing = no data (error, skipped, no key).
Basis = Literal["observed", "inferred", "simulated", "missing"]


class CheckResult(BaseModel):
    id: str
    status: Status
    score: int | None = Field(default=None, ge=0, le=100)
    summary: str
    details: list[str] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)
    data: dict[str, Any] = Field(default_factory=dict)
    cap: int | None = Field(default=None, ge=0, le=100)
    duration_ms: int = 0
    basis: Basis | None = None  # set by the runner, see basis_for()
    cached_at: str | None = None  # ISO time, when the result was reused from an earlier scan


class CapApplied(BaseModel):
    check_id: str
    cap: int
    reason: str


Grade = Literal["trusted", "caution", "risky", "unknown"]


class ScanSummary(BaseModel):
    scan_id: str
    url: str
    domain: str
    score: int | None
    grade: Grade
    category_scores: dict[Category, int | None]
    caps_applied: list[CapApplied] = Field(default_factory=list)
    results: list[CheckResult]
    duration_ms: int
    coverage: float = Field(default=0.0, ge=0, le=1)  # scored weight / applicable weight
    warnings: list[str] = Field(default_factory=list)  # scan-level notes, e.g. site unreachable
    cached_at: str | None = None  # ISO time of the original scan, when replayed from cache


class ScanCreate(BaseModel):
    url: str
    iban: str | None = None
    fresh: bool = False  # ignore a recent cached scan of the same URL


class ScanCreated(BaseModel):
    scan_id: str


class ScanStarted(BaseModel):
    scan_id: str
    url: str
    domain: str
    iban_provided: bool
    checks: list[CheckMeta]

"""Base class every check module subclasses. See docs/ARCHITECTURE.md."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Any, ClassVar

from app.core.models import CheckMeta, CheckResult, Evidence, Status

if TYPE_CHECKING:
    from app.core.context import ScanContext


class Check(ABC):
    meta: ClassVar[CheckMeta]

    @abstractmethod
    async def run(self, ctx: ScanContext) -> CheckResult:
        """Run the check. Must not raise for expected conditions."""

    # -- result helpers ---------------------------------------------------

    def result(
        self,
        status: Status,
        score: int | None,
        summary: str,
        *,
        details: list[str] | None = None,
        evidence: list[Evidence] | None = None,
        data: dict[str, Any] | None = None,
        cap: int | None = None,
    ) -> CheckResult:
        return CheckResult(
            id=self.meta.id,
            status=status,
            score=score,
            summary=summary,
            details=details or [],
            evidence=evidence or [],
            data=data or {},
            cap=cap,
        )

    def passed(self, score: int, summary: str, **kw: Any) -> CheckResult:
        return self.result(Status.PASS, score, summary, **kw)

    def warned(self, score: int, summary: str, **kw: Any) -> CheckResult:
        return self.result(Status.WARN, score, summary, **kw)

    def failed(self, score: int, summary: str, **kw: Any) -> CheckResult:
        return self.result(Status.FAIL, score, summary, **kw)

    def not_applicable(self, summary: str, **kw: Any) -> CheckResult:
        """Skipped because the check does not apply here; excluded from coverage."""
        data = {**(kw.pop("data", None) or {}), "not_applicable": True}
        return self.result(Status.SKIPPED, None, summary, data=data, **kw)

    def skipped(self, summary: str, **kw: Any) -> CheckResult:
        return self.result(Status.SKIPPED, None, summary, **kw)

    def errored(self, summary: str, **kw: Any) -> CheckResult:
        return self.result(Status.ERROR, None, summary, **kw)

"""BffPort adapter, in-process (ADR-0018 §2): each method calls the function it is named after.

Generated: python tools/arch/gen_port.py bff Bff services.bff.api:job_timing:job_timing services.bff.api:job_usage:job_usage
Module attributes are looked up at call time, so a test that patches the function still applies."""

from __future__ import annotations

from services.bff import api as _api


class BffAdapter:
    def job_timing(self, store, job_id, created, row):
        return _api.job_timing(store, job_id, created, row)

    def job_usage(self, job_id, created):
        return _api.job_usage(job_id, created)

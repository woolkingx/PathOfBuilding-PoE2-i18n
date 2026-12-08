"""Unified dot.path dispatcher (`i18n.dispatch`) enforcing fn.call / RPC message equivalence."""

from __future__ import annotations

from typing import Any, Callable

from i18n.audit import (
    display_closure,
    display_identity,
    domain_display,
    dropdown_graph,
    input_search,
    progress,
    ui_message,
)
from i18n.catalog import batch, compiler, poecharm, store
from i18n.contracts import err
from i18n.extractor import items, passives, skills, stats, ui
from i18n.stats import composer, quality_gate, token_ops

Handler = Callable[[dict], dict]

ROUTES: dict[str, Handler] = {
    "i18n.catalog.store.backfill_tm": store.backfill_tm,
    "i18n.catalog.store.merge_batch": store.merge_batch,
    "i18n.catalog.batch.export_batches": batch.export_batches,
    "i18n.catalog.batch.validate_batch": batch.validate_batch,
    "i18n.catalog.batch.fill_placeholders": batch.fill_placeholders,
    "i18n.catalog.compiler.compile_lua": compiler.compile_lua,
    "i18n.catalog.poecharm.import_exact_csv": poecharm.import_exact_csv,
    "i18n.catalog.poecharm.build_ui_po_from_csv": poecharm.build_ui_po_from_csv,
    "i18n.extractor.items.extract": items.extract,
    "i18n.extractor.skills.extract": skills.extract,
    "i18n.extractor.passives.extract": passives.extract,
    "i18n.extractor.stats.extract": stats.extract,
    "i18n.extractor.ui.extract": ui.extract,
    "i18n.stats.token_ops.extract_terms": token_ops.extract_terms,
    "i18n.stats.token_ops.merge_token_batches": token_ops.merge_token_batches,
    "i18n.stats.token_ops.build_token_po": token_ops.build_token_po,
    "i18n.stats.composer.compose": composer.compose,
    "i18n.stats.quality_gate.evaluate": quality_gate.evaluate,
    "i18n.audit.progress.run": progress.run,
    "i18n.audit.display_closure.run": display_closure.run,
    "i18n.audit.display_identity.run": display_identity.run,
    "i18n.audit.domain_display.run": domain_display.run,
    "i18n.audit.ui_message.run": ui_message.run,
    "i18n.audit.input_search.run": input_search.run,
    "i18n.audit.dropdown_graph.run": dropdown_graph.run,
}


def dispatch(method: str, payload: dict[str, Any]) -> dict[str, Any]:
    handler = ROUTES.get(method)
    if handler is None:
        return err("UNKNOWN_METHOD", f"unknown dot.path method: {method}")
    return handler(payload)

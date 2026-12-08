"""Pure PO translation progress audit (`i18n.audit.progress`)."""

from __future__ import annotations

from i18n.catalog.store import PoCatalog
from i18n.codec.po import PoSyntaxError
from i18n.contracts import err, ok


def run(payload: dict) -> dict:
    catalog_inputs = payload.get("catalogs")
    if not isinstance(catalog_inputs, list):
        return err("MISSING_INPUT", "payload['catalogs'] must be a list of {path, domain, po_text}")
    try:
        reports = []
        for item in catalog_inputs:
            catalog = PoCatalog.from_text(item["po_text"], source_name=item["path"])
            reports.append(catalog.progress(domain=item["domain"], path_label=item["path"]).as_dict())
        totals = {
            "total": sum(r["total"] for r in reports),
            "empty": sum(r["empty"] for r in reports),
            "same": sum(r["same"] for r in reports),
            "changed": sum(r["changed"] for r in reports),
        }
        return ok({"catalogs": reports, "totals": totals})
    except (KeyError, PoSyntaxError) as exc:
        return err("PO_SYNTAX_ERROR", str(exc))

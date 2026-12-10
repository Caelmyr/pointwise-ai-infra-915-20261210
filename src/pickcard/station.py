from .autocard import service as autocard
from .density import service as density
from .dispatch import service as dispatch
from .draftbook import service as draftbook
from .levers import service as levers
from .punch import service as punch
from .swatches import service as swatches
from .tiles import service as tiles
from .values import Invalid

RECORDERS = {
    "draft-save": draftbook.save, "scan-add": tiles.register, "frame-install": levers.install,
    "punch-file": punch.file, "weave-issue": dispatch.start, "swatch-return": swatches.receive,
    "auto-card": autocard.issue,
}
COUNTERS = {
    "draft": draftbook.view, "draft-index": draftbook.index, "draft-targets": draftbook.targets,
    "draft-grid": draftbook.grid, "draft-map": draftbook.weave_map,
    "scan-trace": tiles.trace, "scan-inventory": tiles.inventory, "scan-patches": tiles.inspection,
    "density": density.report, "density-window": density.window, "density-compare": density.compare,
    "density-gaps": density.shortages,
    "frame": levers.read, "frame-fit": levers.fitted, "frame-decode": levers.decode_set, "frame-index": levers.frame_index,
    "punch-preview": punch.preview, "card": punch.view, "card-rows": punch.punched_rows,
    "card-dwell": punch.dwell, "card-index": punch.index,
    "job": dispatch.view, "job-card": dispatch.handoff, "job-queue": dispatch.queue, "card-jobs": dispatch.card_jobs,
    "job-beats": swatches.beats,
    "swatch": swatches.lookup, "job-swatches": swatches.by_job, "swatch-grid": swatches.render_trace,
    "swatch-register": swatches.register_view,
    "draft-shaft-windows": draftbook.bounded_shafts, "draft-diff": draftbook.difference,
    "draft-capacity": draftbook.workload, "scan-retakes": tiles.rescan_sheet, "scan-work": tiles.scan_work,
    "density-cell-diff": density.compare_cells, "density-coverage": density.coverage_map,
    "frame-motion": levers.motion, "frame-remap": levers.remap, "card-diff": punch.card_difference,
    "job-check": dispatch.verify_link, "shift-sheet": dispatch.shift_sheet,
    "swatch-check": swatches.troubleshooting, "swatch-diff": swatches.compare,
    "draft-jobs": dispatch.draft_jobs, "plate-receipts": swatches.plate_records,
    "scan-runs": tiles.ingestion_runs, "draft-frame-fit": levers.compatible_frames,
    "crew-map": dispatch.crew_map, "draft-load-intervals": draftbook.load_intervals,
    "scan-disputes": tiles.dispute, "density-extremes": density.extremes, "frame-cycle": levers.repeat_cycle,
    "card-scan-review": punch.scan_review, "swatch-stops": swatches.stops,
    "auto-plan": autocard.plan_view, "auto-card-view": autocard.view, "auto-cards": autocard.index,
}


def entries():
    return {"record": sorted(RECORDERS), "read": sorted(COUNTERS)}


def transact(ledger, name, raw):
    change = name in RECORDERS
    operation = (RECORDERS if change else COUNTERS).get(name)
    if operation is None:
        raise Invalid(f"unknown loom operation {name}", 404)
    with ledger.open(write=change) as (state, _):
        return operation(state, raw)

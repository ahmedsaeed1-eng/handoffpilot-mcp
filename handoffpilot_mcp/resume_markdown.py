"""Human-readable view of the existing, offline resume packet."""

from . import core, readiness

SECTIONS = (
    ("Changed files", "changed_files", "files"),
    ("Recorded checks", "checks", "tests"),
    ("Failed attempts", "failed_attempts", "attempts"),
    ("Decisions", "decision_records", "decisions"),
)


def _records(title, items, category):
    yield ""
    yield "## " + title
    for record in items:
        details = "; ".join(
            f"{field.replace('_', ' ')}: {core.md(record[field])}"
            for field in core.CATEGORIES[category]
            if record[field]
        )
        yield f"- **{core.md(record['id'])}**: {details}"
    if not items:
        yield "Not supplied."


def _lines(packet):
    boundary = packet["boundary"]
    yield "# Resume checkpoint"
    yield ""
    yield "Review only. Caller-supplied evidence; nothing independently verified."
    yield ""
    yield f"Revision: `{packet['head']}`"
    yield f"- **Goal:** {core.md(packet['goal'])}"
    yield f"- **Scope:** {core.md(boundary['scope'])}"
    yield f"- **Task status:** {core.md(boundary['task_status'])}"
    yield f"- **Readiness:** {core.md(packet['readiness']['status'])}"
    yield f"- **Freshness:** {core.md(packet['freshness']['status'])}"
    yield from _records("Recorded blockers", packet["blockers"], "blockers")
    yield ""
    yield "## Pending steps (priority 1 first)"
    for item in packet["pending_steps"]:
        yield f"- **P{item['priority']} / {core.md(item['id'])}**: {core.md(item['step'])}"
        yield f"  - Acceptance: {core.md(item['acceptance'])}"
        evidence = ", ".join(core.md(ref) for ref in item["evidence"]) or "Not supplied."
        yield f"  - Evidence: {evidence}"
    if not packet["pending_steps"]:
        yield "None listed."
    yield ""
    yield "## Review findings"
    for item in packet["readiness"]["findings"]:
        yield f"- {core.md(item['severity'])}: {core.md(item['code'])} ({core.md(item['reference'])})"
    if not packet["readiness"]["findings"]:
        yield "None reported by the metadata checks."
    yield ""
    yield "## Fingerprint checks"
    yield f"- Snapshot: {core.md(packet['freshness']['snapshot_status'])}"
    for item in packet["freshness"]["files"]:
        if item["status"] != "matched":
            yield f"- {core.md(item['path'])}: {core.md(item['status'])}"
    for title, key, category in SECTIONS:
        yield from _records(title, packet[key], category)


def render_resume(state, review=None, current=None, max_chars=50000):
    """Render continuation evidence in priority order without dropping records."""
    if type(max_chars) is not int or not 1000 <= max_chars <= 100000:
        raise ValueError("max_chars must be an integer from 1000 to 100000")
    out = "\n".join(_lines(readiness.resume_packet(state, review, current))) + "\n"
    if len(out) > max_chars:
        raise ValueError(f"Resume Markdown requires {len(out)} characters; nothing was omitted")
    return out

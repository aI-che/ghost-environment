"""Read-only selection history and explicitly targeted rollback inside a journal."""
from . import npm_restore, state
from .policy import Blocked, fingerprint
from .scan import directory, project


def execute(path, command, dry_run, approval, *, npm=False, target=None):
    folder = npm_restore.STORE if npm else ".ghost"
    verify = npm_restore.check_entry if npm else state.check_entry
    resolve = npm_restore.current if npm else state.interpreter
    with project(path) as root, state.locked(root, bool(approval)):
        data = state.load(root, folder)
        entries = data["history"]
        report = dict(schema_version=1, command=command, ecosystem="npm" if npm else "python",
                      exit_code=0, read_only=True, current=resolve(entries), pending=data["pending"])
        if command == "history":
            return dict(report, entries=entries, last=data["last"], exit_code=7 if data["pending"] else 0)
        if data["pending"]:
            raise Blocked("interrupted_run_use_recover", 7)
        if command == "snapshot":
            if not entries:
                raise Blocked("no_active_environment")
            verify(root, entries[-1])
            if target is not None:
                from .package_diff import compare
                report.update(compared_to=target, differences=compare(root, entries, target, npm))
            return dict(report, selection=entries[-1], snapshot_id=entries[-1]["id"],
                        journal_sha256=fingerprint(data))
        selected = [i for i, item in enumerate(entries) if item["id"] == target]
        if len(selected) != 1 or selected[0] == len(entries) - 1:
            raise Blocked("not_a_previous_selection")
        previous = entries[:selected[0] + 1]
        verify(root, previous[-1])
        report.update(target=resolve(previous), snapshot_id=target, removed_selections=len(entries)-len(previous))
        report["plan_id"] = fingerprint(dict(report=report, journal=data))
        if dry_run:
            return report
        if not approval:
            return dict(report, exit_code=5)
        if approval != report["plan_id"]:
            raise Blocked("plan_changed_review_again", 8)
        with directory(root, folder) as store:
            if state.load(root, folder) != data:
                raise Blocked("journal_changed", 7)
            verify(root, previous[-1])
            data["history"] = previous
            state.commit(root, store, data, "rolled_back", folder)
        return dict(report, current=resolve(previous), read_only=False, applied=True)


def describe(report):
    if "error" in report:
        return "Ghost · " + report["command"] + " · " + report["error"]
    lines = ["Ghost · " + report["command"] + " · " + report["ecosystem"],
             "Etkin seçim · " + (report["current"] or "yok")]
    if report["pending"]:
        lines.append("Yarım işlem var. recover önizlemesini inceleyin.")
    for entry in report.get("entries", []):
        lines.append(entry["id"] + " · " + entry["tree"])
    if "differences" in report:
        lines.append("Paket farkı · " + report["compared_to"] + " → etkin seçim")
        for diff in report["differences"]:
            lines.append(f"{diff['package']} · {diff['before'] or '-'} → {diff['after'] or '-'}")
        if not report["differences"]:
            lines.append("Paket sürümleri aynı.")
    if "snapshot_id" in report:
        lines.append("Seçim kimliği · " + report["snapshot_id"])
    if report.get("target") and report["read_only"]:
        lines.append(f"{report['removed_selections']} seçim geçmişten çıkacak. Dosyalar kalacak.")
        lines.append("Hedef · " + report["target"])
        lines.append("İnceledikten sonra --approve " + report["plan_id"])
    return "\n".join(lines)

"""Independent, point-in-time application verification. No restore transitions."""
import os
from pathlib import Path

from . import checks, probes, state
from .policy import Blocked, digest, fingerprint, pins
from .scan import project


def plan(root):
    data = state.load(root)
    if data["pending"]:
        raise Blocked("interrupted_run_use_recover", 7)
    history = data["history"]
    if not history:
        raise Blocked("no_active_environment")
    state.check_entry(root, history[-1])
    if pins(root)[1] != history[-1]["inputs"]:
        raise Blocked("restore_inputs_changed", 8)
    specs, sources, inputs = checks.snapshot(root)
    report = dict(schema_version=1, command="verify", scope="application", ready=False,
                  current=state.interpreter(history), inputs=inputs, read_only=True,
                  worker_sha256=digest(probes.WORKER.encode()), sandboxed=False,
                  cwd="temporary_copy", inherit_environment=False, exit_code=0,
                  checks=[dict(s, state="planned" if s["enabled"] else "skipped",
                               network={"wsgi_http": "127.0.0.1", "django_postgresql": "unix_socket"}.get(s["type"], "none"))
                          for s in specs])
    report["plan_id"] = fingerprint({"plan": report, "journal": data})
    return report, sources


def execute(path, command, dry_run, approval):
    with project(path) as root, state.locked(root, bool(approval)):
        report, sources = plan(root)
        if dry_run:
            return report
        if not approval:
            return dict(report, exit_code=5)
        if approval != report["plan_id"]:
            raise Blocked("plan_changed_review_again", 8)
        return run_checks(root, report, sources, approval)


def run_checks(root, report, sources, approval):
    """Caller holds the exclusive project lock and validated this exact plan."""
    python = Path(os.readlink(f"/proc/self/fd/{root}")) / report["current"]
    report["read_only"] = False
    stopped = False
    demonstrated = False
    for item in report["checks"]:
        if not item["enabled"] or stopped:
            item.update(state="skipped", reason="disabled" if not item["enabled"] else "stopped")
            continue
        if plan(root)[0]["plan_id"] != approval:
            raise Blocked("verification_inputs_changed", 8)
        try:
            status, reason = probes.run(python, item, sources)
        except KeyboardInterrupt:
            status, reason = "interrupted", "interrupted"
        item.update(state=status, reason=reason)
        if status == "passed":
            if item["required"] and item["type"] in checks.APPLICATION:
                demonstrated = True
        elif status == "interrupted":
            report["exit_code"] = 7
            stopped = True
        elif item["required"]:
            report["exit_code"] = 6 if status == "failed" else 4
            stopped = True
    if plan(root)[0]["plan_id"] != approval:
        raise Blocked("verification_inputs_changed", 8)
    report["ready"] = demonstrated and all(c["state"] == "passed" for c in report["checks"])
    if not report["ready"] and not report["exit_code"]:
        report.update(exit_code=4, reason="incomplete_checks" if demonstrated
                      else "required_application_check_not_passed")
    return report


def describe(report):
    lines = ["Ghost · verify · Uygulama doğrulaması"]
    if "error" in report:
        return "\n".join(lines + ["Doğrulanamadı · " + report["error"]])
    lines.extend(["Yorumlayıcı · " + report["current"] + " -IB · Ghost test kodu",
                  "Geçici dizine kopyalanacak dosyalar · " + (", ".join(report["inputs"]["files"]) or "yok"),
                  "Ortam değerleri aktarılmaz. Ağ bilgisi yalnız Ghost işlemlerini gösterir.",
                  "Kod kullanıcı yetkileriyle çalışır. Dosya ve ağ erişimi engellenmez.",
                  "Yalnız güvendiğiniz kod ve paketleri onaylayın."])
    for item in report["checks"]:
        target = item.get("module") or item.get("settings") or item.get("name")
        if item["type"] == "django_postgresql":
            target += f" · {item['database']} · Unix soketi {item['port']} · salt okunur sorgu"
        if "function" in item:
            target += "." + item["function"]
        if "path" in item:
            target += f" GET {item['path']} → {item['status']}"
        flag = "zorunlu" if item["required"] else "isteğe bağlı"
        lines.append(f"{item['id']} · {item['type']} {target} · {flag} · {item['timeout']} sn"
                     f" · ağ {item['network']} · {item['state']} {item.get('reason') or ''}".rstrip())
    if report["read_only"]:
        lines.append("Çalıştırılmadı. İnceleyip onaylamak için --approve " + report["plan_id"])
    elif report["ready"]:
        lines.append("Uygulama tanımlı kontroller kapsamında hazır.")
    else:
        lines.append("Uygulama doğrulanamadı. " + report.get("reason", ""))
    return "\n".join(lines)

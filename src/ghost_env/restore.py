"""Approved, project-local Python environment transitions."""
import os
import secrets
from dataclasses import asdict
from pathlib import Path

from . import installer, state
from .policy import Blocked, PYTHON, Wheel, blob, digest, fingerprint, pins, wheels
from .scan import directory, project


def plan(root: int, command: str, data: dict) -> dict:
    history = data["history"]
    current = state.interpreter(history)
    plan_data = dict(schema_version=1, command=command, scope="python_dependencies",
                     current=current, last=data["last"], pending=data["pending"],
                     offline=True, read_only=True, exit_code=0)
    if command == "status":
        if history:
            state.check_entry(root, history[-1])
        return dict(plan_data, action="status", exit_code=7 if data["pending"] else 0)
    if data["pending"] and command != "recover":
        raise Blocked("interrupted_run_use_recover", 7)
    if command == "recover":
        if not data["pending"]:
            raise Blocked("nothing_to_recover")
        plan_data.update(action="retain_interrupted")
    elif command == "rollback":
        if not history:
            raise Blocked("nothing_to_rollback")
        if len(history) > 1:
            state.check_entry(root, history[-2])
        plan_data.update(action="switch_back", target=state.interpreter(history[:-1]))
    else:
        required, inputs = pins(root)
        plan_data.update(python=PYTHON, inputs=inputs, pins=required)
        if history and history[-1]["inputs"] == inputs:
            state.check_entry(root, history[-1])
            return dict(plan_data, action="noop")
        if len(history) >= 256:
            raise Blocked("history_limit")
        if history:
            state.check_entry(root, history[-1])
        uv = installer.uv_binary(root)
        artifacts = wheels(root, required)
        plan_data.update(action="install", wheels=[asdict(w) for w in artifacts],
                         source_bytes=sum(w.size for w in artifacts),
                         uv_identity=state.identity_from_path(uv))
    plan_data["plan_id"] = fingerprint({"plan": plan_data, "journal": data})
    return plan_data


def apply(root: int, data: dict, proposal: dict) -> dict:
    action = proposal["action"]
    if data["last"] is None:
        os.mkdir(".ghost", 0o700, dir_fd=root)
        os.fsync(root)
    with directory(root, ".ghost") as store:
        state.private(store)
        if action == "switch_back":
            data["history"].pop()
            state.commit(root, store, data, "rolled_back")
        elif action == "retain_interrupted":
            data["pending"] = None
            state.commit(root, store, data, "recovered")
        else:
            create_environment(root, store, data, proposal)
    return dict(proposal, read_only=False, current=state.interpreter(data["history"]),
                pending=None, last=data["last"], applied=True)


def create_environment(root: int, store: int, data: dict, proposal: dict):
    run_id = secrets.token_hex(16)
    data["pending"] = run_id
    state.commit(root, store, data, "running")
    try:
        os.mkdir(run_id, 0o700, dir_fd=store)
        with directory(store, run_id) as run_fd:
            run_dir = Path(os.readlink(f"/proc/self/fd/{run_fd}"))
            uv = installer.uv_binary(root)
            if state.identity_from_path(uv) != proposal["uv_identity"]:
                raise Blocked("installer_changed", 8)
            packages = [Wheel(**w) for w in proposal["wheels"]]
            tree = installer.install(root, run_dir, packages, uv)
            with directory(root, "wheelhouse") as source:
                if any(digest(blob(source, w.filename)) != w.sha256 for w in packages):
                    raise Blocked("wheel_changed", 8)
            if pins(root)[1] != proposal["inputs"] or state.load(root) != data:
                raise Blocked("inputs_or_state_changed", 7)
            record = dict(id=run_id, inputs=proposal["inputs"], tree=tree)
            state.check_entry(root, record)
            state.atomic(run_fd, "receipt.json", dict(record, plan=proposal))
            os.fsync(store)
    except (Exception, KeyboardInterrupt):
        data["pending"] = None
        state.commit(root, store, data, "failed")
        raise
    data["pending"] = None
    data["history"].append(record)
    state.commit(root, store, data, "verified")


def execute(path: str, command: str, dry_run: bool, approval: str | None) -> dict:
    with project(path) as root, state.locked(root, bool(approval)):
        data = state.load(root)
        proposal = plan(root, command, data)
        if command == "status" or dry_run or proposal["action"] == "noop":
            return proposal
        if not approval:
            return dict(proposal, exit_code=5)
        if approval != proposal["plan_id"]:
            raise Blocked("plan_changed_review_again", 8)
        if state.load(root) != data:
            raise Blocked("journal_changed", 7)
        return apply(root, data, proposal)


def describe(report: dict) -> str:
    lines = [f"Ghost · {report['command']} · Python bağımlılıkları · çevrimdışı"]
    if "error" in report:
        lines.append("İşlem tamamlanmadı · " + report["error"])
        reason = report["error"].split(":")[0]
        hints = {
            "missing_wheelhouse": "Proje kökünde wheelhouse/ dizini gerekli.",
            "missing_or_ambiguous_pure_wheel": "Paket için tek bir py3-none-any.whl sağlayın.",
            "hash_mismatch": "Kaynağı doğrulayın. Onaylı SHA-256 ile paket uyuşmuyor.",
            "dependencies_failed": "Tüm alt bağımlılıkları ve sürüm koşullarını kontrol edin.",
            "interrupted_run_use_recover": "Önce recover --dry-run ile yarım işlemi inceleyin.",
            "project_busy": "Aynı projedeki diğer işlemin bitmesini bekleyin.",
            "plan_changed_review_again": "Yeni bir --dry-run alın ve değişiklikleri inceleyin.",
            "environment_modified": "Yönetilen ortam değişmiş. Dosyalarınızı koruyup rollback --dry-run ile inceleyin.",
            "unrecognized_or_damaged_state": "Mevcut .ghost kaydı okunamıyor. Dosyaları değiştirmeden inceleyin.",
        }
        lines.append(hints.get(reason, "Proje kayıtlarını ve gereksinimleri kontrol edin."))
        return "\n".join(lines)
    lines.append("Etkin Python: " + (report["current"] or "seçilmedi"))
    if report["action"] == "status":
        lines.append("Son işlem: " + (report["last"] or "yok"))
        if report["pending"]:
            lines.append("Yarım işlem var. recover --dry-run ile inceleyin.")
    if report["action"] == "noop":
        lines.append("Ortam dosyaları doğrulandı. Yeniden kurulum gerekmedi.")
    elif report.get("applied"):
        lines.append("Kaydedildi: " + report["last"] + ". Önceki dizinler korundu.")
    elif "plan_id" in report:
        if report["action"] == "install":
            lines.append(f"Python {PYTHON} · yeni .ghost ortamı · {report['source_bytes']} bayt yerel paket")
            for w in report["wheels"]:
                lines.append(f"  {w['name']}=={w['version']}  sha256:{w['sha256']}")
            lines.append("Yalnız güvendiğiniz paketleri onaylayın. Uygulama testi yapılmaz.")
        elif report["action"] == "switch_back":
            lines.append("Geri dönüş: " + (report["target"] or "etkin seçimi kaldır"))
        else:
            lines.append("Yarım işlem kaydı kapatılacak, dosyaları korunacak.")
        lines.append("Dosya yazılmadı. Onay için aynı komutu --dry-run olmadan şu seçenekle kullanın:")
        lines.append("--approve " + report["plan_id"])
    return "\n".join(lines)

"""Compose existing approvals without extending any one approval to another step."""
import sys

from . import checks, diagnostics, state, fetch, npm_restore, npm_verify, restore
from .policy import Blocked, digest, fingerprint
from .terminal import confirm
from .scan import InvalidInput, directory, names, project, read
from .state import identity


def preflight(args, initial, step):
    with project(args.project) as root, state.locked(root, False):
        if identity(root) != initial:
            raise Blocked("project_changed", 8)
        flags = diagnostics.risks(root, artifacts=False)
        for risk in flags:
            if risk["level"] == "block" and risk["target"] != "ghost.export.toml":
                raise Blocked(risk["code"] + ":" + risk["target"])
        summary = dict(risks=flags)
        if step == "python":
            # Inspect the standalone npm plan before the new Python selection exists.
            npm = npm_restore.plan(root, "restore", state.load(root, npm_restore.STORE))
            summary["npm_inputs"] = npm["inputs"]
            if any(pkg["scripts"] for pkg in npm["packages"]):
                flags.append(dict(code="package_scripts_disabled", level="review", target="npm"))
        if args.command == "setup" and step in {"python", "npm", "fetch"}:
            summary["verification"] = checks.snapshot(root)[2]
            if step != "python":
                from .npm_policy import snapshot
                npm, = snapshot(root, catalog=True)
            component = npm.get("component")
            with directory(root, *([component] if component else [])) as fd:
                if npm_verify.CHECK not in names(fd):
                    raise Blocked("missing_ghost_check_cjs")
                summary["node_check"] = digest(read(fd, npm_verify.CHECK, 65536).encode())
        return summary


def run(args):
    stages = []
    if args.download:
        stages.append(("fetch", fetch, "fetch", {}))
    stages.extend([("python", restore, "restore", {}),
                   ("npm", npm_restore, "restore", {"mixed": True})])
    if args.command == "setup":
        stages.append(("verify", npm_verify, "verify", {"mixed": True}))
    done, token = [], args.approve
    interactive = not args.json and sys.stdin.isatty() and sys.stdout.isatty()
    def result(code, **values):
        return dict(command=args.command, schema_version=1, exit_code=code, ready=False,
                    completed=done, stages=[s[0] for s in stages], **values)
    with project(args.project) as root:
        initial = identity(root)
    for step, engine, operation, options in stages:
        try:
            with project(args.project) as root:
                if identity(root) != initial:
                    raise Blocked("project_changed", 8)
            plan = engine.execute(args.project, operation, True, None, **options)
            if plan.get("action") == "noop":
                done.append(dict(step=step, action="noop"))
                continue
            review = preflight(args, initial, step)
            key = fingerprint(dict(command=args.command, step=step, root=initial, review=review,
                                   download=args.download, plan=plan["plan_id"]))
            preview = result(0 if args.dry_run else 5, step=step, plan=plan, plan_id=key, preflight=review)
            if args.dry_run:
                return preview
            if token is None:
                if not interactive:
                    return preview
                print(describe(preview))
                if not confirm("Bu adım uygulansın mı?"):
                    return preview
                token = key
            if token != key:
                raise Blocked("plan_changed_review_again", 8)
            if preflight(args, initial, step) != review:
                raise Blocked("preflight_changed", 8)
            token = None
            applied = engine.execute(args.project, operation, False, plan["plan_id"], **options)
            if step == "verify":
                return dict(result(applied["exit_code"]), ready=applied["ready"], verification=applied)
            if applied["exit_code"]:
                return result(applied["exit_code"], step=step, error="incomplete_step")
            done.append(dict(step=step, action=applied["action"]))
        except Blocked as exc:
            return result(exc.code, step=step, error=exc.reason)
        except (InvalidInput, OSError, ValueError, KeyboardInterrupt) as exc:
            return result(7 if isinstance(exc, (OSError, KeyboardInterrupt)) else 2,
                          step=step, error="step_interrupted_or_invalid")
    return result(8 if token else 0)


def describe(report):
    lines = ["Ghost · " + report["command"] + " · " + " → ".join(report["stages"])]
    lines.extend(f"{x['step']} · {x['action']}" for x in report["completed"])
    if "plan" in report:
        engine = {"python": restore, "npm": npm_restore, "verify": npm_verify,
                  "fetch": fetch}[report["step"]]
        lines.extend(line for line in engine.describe(report["plan"]).splitlines()
                     if "--approve" not in line)
        for flag in report["preflight"]["risks"]:
            lines.append(f"İncele · {flag['target']} · {flag['code']}")
        lines.append("Adım onayı · --approve " + report["plan_id"])
    if "verification" in report:
        lines.append(npm_verify.describe(report["verification"]))
    if "error" in report:
        lines.append(report["step"] + " · " + report["error"])
    changed = [s["step"] for s in report["completed"] if s["action"] == "install"]
    if changed:
        undo = ["rollback --npm" if step == "npm" else "rollback" for step in reversed(changed)]
        lines.append("Bu çağrıdaki kurulumları geri alma sırası · " + " → ".join(undo))
    return "\n".join(lines)

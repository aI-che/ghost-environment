"""Ghost CLI. Never echo raw arguments, file contents or exception details."""
import argparse
import sys
import tomllib

from .report import build, canonical
from .analysis import focus, render_analysis
from . import restore, verification
from .policy import Blocked
from .terminal import confirm
from .scan import InvalidInput

HINTS = {
    "check_node": "Node.js sürümünü ve paket yöneticisini doğrulayın.",
    "check_postgresql": "PostgreSQL gereksinimini ve bağlantı hedefini kontrol edin.",
    "review_commands": "Başlatmadan önce proje kodunu ve ilgili betikleri inceleyin.",
    "resolve_conflicts": "Kaynak dosyalardaki çelişen sürüm koşullarını karşılaştırın.",
    "check_versions": "Gözlenen sürümü ve seçilen Python ortamını kontrol edin.",
    "inspect_venv": "Paketleri karşılaştırmak için --inspect-venv ile tekrar deneyin.",
    "check_missing": "Eksik paketlerin doğru ortamda tanımlı olduğunu kontrol edin.",
    "review_unsupported": "Belirsiz girdileri elle inceleyin. Kapsam eksik.",
    "review_undeclared": "Ek paketler alt bağımlılık olabilir. Otomatik kaldırmayın.",
}


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput("invalid_arguments")


def render(report: dict) -> str:
    if report["command"] == "explain":
        return render_analysis(report)
    capture = report["command"] == "capture"
    lines = ["Ghost · " + report["command"] + " · salt okunur"]
    if capture:
        lock = report["lock_preview"]
        rows = report["manifest"]["dependencies"]
        python = dict(evidence=report["manifest"]["python"])
        if rows or python["evidence"] or "discovery" not in report:
            lines.append("Python önizlemesi · " + lock["completeness"] + " · dosya yazılmadı")
            lines.append("Python SHA-256 " + lock["manifest_sha256"])
        else:
            lines.append("Keşif önizlemesi · dosya yazılmadı")
        if lock["python_conflict"]:
            python["status"] = "conflict"
        issues = lock["unresolved"]
    else:
        rows, python, issues = report["packages"], report["python"], report["unresolved"]
        if rows or python["evidence"] or "discovery" not in report:
            lines.append("Python kaynağı: " + python["source"])
    discovery = report.get("discovery")
    if discovery and not python["evidence"] and not rows:
        python = None
    for row in ([python] if python else []) + rows:
        name = row.get("name", "Python")
        state = row.get("status", "declared" if row["evidence"] else "unspecified")
        if capture and "name" in row and name in lock["conflicts"]:
            state = "conflict"
        lines.append(f"{name}  {state}  {row.get('observed') or ''}".rstrip())
        for evidence in row["evidence"]:
            spec = evidence["constraint"] or "*"
            lines.append(f"  {spec}  [{evidence['scope']}] {evidence['source']}")
    for pkg in report.get("undeclared", []):
        lines.append(pkg + "  undeclared")
    if discovery:
        labels = {"declared": "beyan", "inferred": "ipucu"}
        if discovery["findings"]:
            lines.append("Ortam bulguları")
            for item in discovery["findings"]:
                lines.append(f"  {item['kind']} · {item['detail']}  "
                             f"[{labels[item['confidence']]}] {item['source']}")
        if discovery["commands"]:
            lines.append("Olası başlangıç komutları · çalıştırılmadı")
            for cmd in discovery["commands"]:
                lines.append(f"  [{cmd['cwd']}] {' '.join(cmd['argv'])}  "
                             f"[{labels[cmd['confidence']]}] {cmd['source']}")
        if capture:
            issues = sorted(set(issues) | set(discovery["issues"]))
    if "signals" in report:
        terms = {"import":"Python import", "node_import":"Node import", "port":"Port",
                 "service":"Servis", "environment":"Değişken", "library":"Kütüphane",
                 "declared":"beyan", "inferred":"ipucu", "declared_candidate":"olası beyan eşleşmesi",
                 "unmapped":"eşleştirilmedi", "required":"gerekli adayı", "referenced":"başvuru",
                 "optional":"varsayılanlı", "listen":"dinleme", "connect":"bağlantı",
                 "file_present":"dosya bulundu", "not_found_in_search_paths":"arama yollarında yok",
                 "listening":"dinleniyor", "not_listening":"dinleyici görülmedi",
                 "present":"mevcut", "absent":"yok", "unknown":"bilinmiyor"}
        lines.append("Statik ipuçları ve izinli gözlemler")
        for row in report["signals"]["evidence"]:
            fields = [row["kind"], row["name"], row["role"], row.get("observed")]
            lines.append("  " + " · ".join(terms.get(v, v) if i != 1 else v
                                               for i, v in enumerate(fields) if v) +
                         "  [" + terms[row["confidence"]] + "] " + ", ".join(row["sources"]))
        issues = sorted(set(issues) | set(report["signals"]["issues"]))
    if "drift" in report:
        delta = report["drift"]
        if delta["partial"]:
            lines.append("Karşılaştırma eksik. Gözlenemeyen kayıtları silinmiş saymayın.")
        lines.append(f"Referansa göre fark sayısı: {len(delta['changes'])}")
        for item in delta["changes"]:
            lines.append(f"  {item['kind']} {item['name']} [{item['status']}] "
                         f"{item['before'] or '—'} → {item['after'] or '—'}")
    lines.extend("Belirsiz: " + issue for issue in issues)
    lines.extend(HINTS[key] for key in report.get("recommendations", []))
    lines.append("Bu rapor uygulamanın çalıştığını doğrulamaz.")
    return "\n".join(lines)


def main() -> int:
    managed = ("restore", "status", "rollback", "recover", "verify", "history", "snapshot")
    parser = Parser(prog="ghost-env" if sys.argv[0].endswith("ghost-env") else "./ghost", allow_abbrev=False,
                    description="Ortam keşfi, çevrimdışı Python ve npm kurulumu, onaylı uygulama doğrulaması.")
    parser.add_argument("command", choices=["capture", "doctor", "diff", "baseline", "explain", "services", "risk", "fix", "export", "bundle", "unpack", "setup", "fetch", *managed])
    parser.add_argument("format", nargs="?", choices=["dockerfile", "compose"])
    parser.add_argument("--project", default=".", help="proje kökü (varsayılan: geçerli dizin)")
    parser.add_argument("--json", action="store_true", help="JSON çıktısı")
    parser.add_argument("--inspect-venv", action="store_true", help="doctor/diff/baseline/explain için .venv metaverisini oku")
    parser.add_argument("--inspect-system", action="store_true", help="yerel kütüphaneleri ve TCP dinleyicilerini kontrol et")
    parser.add_argument("--inspect-env", action="store_true", help="yalnız ortam değişkeni adlarının varlığını kontrol et")
    parser.add_argument("--drift-only", action="store_true", help="diff çıkış kodunu yalnız sapmaya ve kapsam eksiklerine bağla")
    parser.add_argument("--baseline", metavar="FILE", help="diff için proje kökündeki JSON veya stdin için -")
    parser.add_argument("--dry-run", action="store_true", help="yazmadan önizle")
    parser.add_argument("--download", action="store_true", help="setup için ayrıca onaylı HTTPS indirme")
    parser.add_argument("--resume", action="store_true", help="unpack ile eşleşen kısmi aktarımı tamamla")
    parser.add_argument("--repair", action="store_true", help="fix ile yerel karma bağımlılıkları onaylı kur")
    parser.add_argument("--offline", action="store_true", help="çevrimdışı işlem (verify desteklemez)")
    parser.add_argument("--npm", action="store_true", help="yerel npm ortamını yönet")
    parser.add_argument("--mixed", action="store_true", help="restore veya verify için Python ve npm sırasını denetle")
    parser.add_argument("--version", action="version", version="Ghost Environment 0.5.0-beta.4")
    parser.add_argument("--only", metavar="ID", help="explain için tek kayıt göster (ör. package:django)")
    parser.add_argument("--to", metavar="SNAPSHOT_ID", help="rollback veya snapshot farkı için önceki seçim kimliği")
    parser.add_argument("--approve", metavar="PLAN_ID", help="incelenen planın tam kimliği")
    try:
        args = parser.parse_args()
        if args.resume and args.command != "unpack":
            raise InvalidInput("invalid_arguments")
        if args.to is not None and args.command not in {"rollback", "snapshot"}:
            raise InvalidInput("invalid_arguments")
        if (args.command == "export") != bool(args.format):
            raise InvalidInput("invalid_arguments")
        if ((args.npm and args.command not in managed) or
                (args.mixed and (args.npm or args.command not in {"restore", "verify"}))):
            raise InvalidInput("invalid_arguments")
        if args.only is not None and args.command != "explain":
            raise InvalidInput("invalid_arguments")
        if args.drift_only and not args.baseline:
            raise InvalidInput("baseline_required")
        if (args.download and (args.command != "setup" or args.offline)) or (args.repair and args.command != "fix"):
            raise InvalidInput("invalid_arguments")
        if args.command == "fetch" and args.offline:
            raise InvalidInput("invalid_arguments")
        if args.command == "setup" or args.repair:
            from . import workflow
            if (args.baseline is not None or args.inspect_venv or args.inspect_system or args.inspect_env
                    or args.dry_run and args.approve is not None):
                raise InvalidInput("invalid_arguments")
            report = workflow.run(args)
            print(canonical(report) if args.json else workflow.describe(report))
            return report["exit_code"]
        if args.command in {"services", "risk", "fix"}:
            from . import diagnostics
            if (args.baseline is not None or args.inspect_venv or args.approve is not None
                    or args.command == "risk" and args.inspect_system
                    or args.inspect_env and args.command != "fix"
                    or args.command == "fix" and not args.dry_run):
                raise InvalidInput("invalid_arguments")
            report = diagnostics.report(args.project, args.command, args.inspect_system, args.inspect_env)
            print(canonical(report) if args.json else diagnostics.render(report))
            return report["exit_code"]
        if ((args.baseline is not None and (args.command != "diff" or not args.baseline))
                or ((args.inspect_system or args.inspect_env) and args.command not in {"doctor", "diff", "baseline", "explain"})):
            raise InvalidInput("invalid_arguments")
        if args.command in managed or args.command in {"export", "bundle", "unpack", "fetch"}:
            engine = verification if args.command == "verify" else restore
            options = {}
            operation = args.command
            if args.command == "fetch":
                from . import fetch as engine
            if args.command in {"bundle", "unpack"}:
                from . import bundle as engine
                options["resume"] = args.resume
            if args.command == "export":
                from . import containers as engine
                operation = args.format
            if args.npm or args.mixed:
                from . import npm_restore, npm_verify
                engine = npm_verify if args.command == "verify" else npm_restore
                options["mixed"] = args.mixed
            if args.command in {"history", "snapshot"} or args.to is not None:
                from . import history as engine
                options = dict(npm=args.npm, target=args.to)
            if ((args.command == "verify" and args.offline) or args.inspect_venv or (args.dry_run and args.approve is not None)
                    or (args.command in {"status", "history", "snapshot"} and (args.dry_run or args.approve is not None))):
                raise InvalidInput("invalid_arguments")
            try:
                report = engine.execute(args.project, operation, args.dry_run, args.approve, **options)
                if (report["exit_code"] == 5 and not args.json
                        and sys.stdin.isatty() and sys.stdout.isatty()):
                    print(engine.describe(report))
                    if not confirm("Bu plan uygulansın mı?"):
                        print("Onay alınmadı. Dosya yazılmadı.")
                        return 5
                    report = engine.execute(args.project, operation, False, report["plan_id"], **options)
            except (Blocked, KeyboardInterrupt, OSError) as exc:
                reason, code = "interrupted", 7
                if isinstance(exc, Blocked):
                    reason, code = exc.reason, exc.code
                elif isinstance(exc, OSError):
                    reason, code = "filesystem_or_process_error", 7
                report = dict(schema_version=1, command=args.command, error=reason, exit_code=code)
                if args.command == "verify":
                    report["ready"] = False
            print(canonical(report) if args.json else engine.describe(report))
            return report["exit_code"]
        if args.approve is not None:
            raise InvalidInput("invalid_arguments")
        if (args.dry_run and args.command != "capture") or (args.inspect_venv and args.command == "capture"):
            raise InvalidInput("invalid_arguments")
        report = build(args.project, args.command, args.inspect_venv,
                       system=args.inspect_system, env=args.inspect_env, baseline=args.baseline)
        if args.only is not None:
            report = focus(report, args.only)
        if args.drift_only:
            delta = report["drift"]
            report["exit_code"] = 4 if delta["partial"] or delta["changed"] else 0
            report["exit_scope"] = "drift_only"
        if args.command == "baseline":
            print(canonical(report))
            return 4 if report["partial"] else 0
    except (InvalidInput, OSError, UnicodeError, tomllib.TOMLDecodeError, RecursionError, ValueError) as exc:
        code = str(exc) if isinstance(exc, InvalidInput) else "invalid_or_inaccessible_input"
        if "--json" in sys.argv[1:]:
            error = dict(schema_version=1, error=code, exit_code=2)
            if "args" in locals() and args.command == "verify":
                error.update(command="verify", ready=False)
            print(canonical(error))
        else:
            print("Ghost: " + code + " · Yolu, girdi biçimini ve --help seçeneklerini kontrol edin.",
                  file=sys.stderr)
        return 2
    print(canonical(report) if args.json else render(report))
    return report["exit_code"]

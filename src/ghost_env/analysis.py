"""Reconcile existing analyzers without authorizing any actions."""
import sys

from .model import Catalog, Observation
from .signals import ALIASES
from .requirements import normalize
from .scan import InvalidInput


def component(source):
    return source.split("/")[0] if source.startswith(("backend/", "frontend/")) else "."


def attach_discovery(catalog, discovery, signals):
    scopes = {e["source"]: e["scope"] for pkg in catalog.packages for e in pkg.evidence}
    for finding in discovery.findings:
        source, detail = finding["source"], finding["detail"]
        part = component(source)
        kind = finding["kind"]
        if kind == "Django":
            item = catalog.get("framework", "django", part)
            if finding["confidence"] == "declared" or item.status != "declared":
                item.status = finding["confidence"]
        elif kind == "Node.js":
            manager = source.endswith(":packageManager") or detail.endswith(" lock")
            item = catalog.get("manager" if manager else "runtime", "node", part)
            if source.endswith((".nvmrc", ".node-version", ":engines.node")) and detail != "version_unknown":
                item.support(source, detail, finding["confidence"])
                item.evidence[-1]["constraint"] = detail
                continue
        elif kind == "PostgreSQL":
            item = catalog.get("service", kind)
        else:
            continue  # port evidence is supplied by signals
        scope = scopes.get(source, "dev" if ":devDependencies." in source else "runtime")
        item.support(source, detail, finding["confidence"], scope)

    for row in signals.export():
        kind, name, role = row["kind"], row["name"], row["role"]
        item = catalog.get(kind, name, role=role)
        lookup = (kind, name, role if kind == "port" else "")
        existing = {e["source"] for e in item.evidence}
        for source, strength, original_role in signals.origins[lookup]:
            if source not in existing:
                item.support(source, original_role or name, strength, scopes.get(source, "runtime"))
        if lookup in signals.truncated:
            item.uncertainties.append("sources_truncated")
        if "observed" in row:
            inspected_by = {"library": "system_library_paths", "environment": "process_keys",
                            "port": "/proc/net/tcp{,6}"}[kind]
            item.observation = Observation(inspected_by, row["observed"])
            item.status = row["observed"]
        if kind in ("import", "node_import"):
            item.status = role
            if kind == "import" and role == "declared_candidate":
                package = ALIASES.get(name, normalize(name))
                item.related.append("package:" + package)
            else:
                item.uncertainties.append("import_not_mapped")
        if kind == "service":
            item.uncertainties.append("service_not_verified")
        if kind == "library":
            item.uncertainties.append("abi_not_verified")
        if kind == "port" and item.status == "listening":
            item.uncertainties.append("listener_identity_unknown")
        if kind == "environment" and role == "required":
            item.uncertainties.append("static_requirement")

    for candidate in discovery.commands:
        label = " ".join(candidate["argv"])
        item = catalog.get("command", label, candidate["cwd"])
        dev = label.endswith((" run dev", " run start:dev", " runserver"))
        item.support(candidate["source"], label, candidate["confidence"], "dev" if dev else "runtime")
        item.status = "not_executed"
        item.uncertainties.append("approval_required")

    for issue in sorted(discovery.issues):
        code, _, source = issue.partition(":")
        if code == "node_version_conflict":
            catalog.get("runtime", "node", source).conflicts.append(code)
        elif code == "manager_conflict":
            catalog.get("manager", "node", component(source)).conflicts.append(code)
        elif code in {"unsupported_version", "unsupported_manager"}:
            target = "manager" if code == "unsupported_manager" else "runtime"
            item = catalog.get(target, "node", component(source))
            item.uncertainties.append(code)
            item.support(source, code)
    for item in catalog.records.values():
        if item.conflicts and item.declaration is None:
            item.status = "conflict"
        if item.kind == "runtime" and item.name == "node":
            item.uncertainties.append("node_runtime_not_checked")
        if item.status in {"unobserved", "unknown"} and not item.uncertainties:
            item.uncertainties.append(item.status)


def effects(item, blocked):
    """Separate applicability to the current F2 gate from later application checks."""
    local = "outside_scope"
    if item.declaration is not None:
        local = "constraint" if item.kind == "runtime" else "pinned"
        if item.key in blocked:
            local = "blocked"
    app = "review"
    if item.conflicts or item.status in {"missing", "mismatch"}:
        app = "blocked"
    elif item.status == "match":
        app = "matched"
    elif item.status == "undeclared":
        app = "informational"
    return {"python_restore": local, "application": app,
            "container": "excluded" if item.status == "undeclared" else "review"}


def explain(catalog: Catalog):
    # A project's .venv may use a different version from Ghost's installer.
    installer = ".".join(map(str, sys.version_info[:3]))
    checks = list(catalog.restore_checks(installer))
    blocks = sorted({key or code for code, key, _ in checks})
    # A single issue can affect different targets. Keep the raw code for CI.
    diagnostics = [diagnose(issue) for issue in sorted(catalog.issues)]
    blocked = set(blocks)
    rows = []
    for item in sorted(catalog.records.values(), key=lambda r: r.key):
        row = item.export()
        row["impact"] = effects(item, blocked)
        row["reasons"] = reasons(row)
        rows.append(row)
    conflicts = [r["id"] for r in rows if r["conflicts"]]
    review = [r["id"] for r in rows if r["uncertainties"]]
    problems = bool(blocks or conflicts or catalog.issues or any(
        r["impact"]["application"] == "blocked" for r in rows))
    return dict(command="explain", schema_version=1, read_only=True, exit_code=4 if problems else 0,
                platform={"os": sys.platform, "abi": sys.implementation.cache_tag,
                          "architecture": sys.implementation._multiarch},
                requirements=rows, issues=sorted(catalog.issues), diagnostics=diagnostics,
                summary=dict(total=len(rows), conflicts=conflicts, review=review),
                targets=dict(python_restore=dict(interpreter=installer, blockers=blocks,
                                                 preflight="not_run"),
                             application="not_verified", container="not_generated"))


MESSAGES = {
    "python_version_mismatch": "Ghost kurucusunun Python sürümü proje koşulunu karşılamıyor.",
    "unsupported": "Bildirimin biçimi desteklenmiyor. Kaynak satırını elle inceleyin.",
    "unparsed": "Kaynak statik olarak okunamadı. Sözdizimini kontrol edin.",
    "dynamic_variable": "Değişken adı çalıştırmadan belirlenemedi.",
    "dynamic_database": "Veritabanı seçimi dinamik. Hedef servisi doğrulayın.",
    "partial_javascript": "JavaScript incelemesi kısmi kaldı.",
    "oversized_source": "Kaynak boyut sınırını aştığı için atlandı.",
    "required_variable_absent": "Gerekli olabilecek değişken süreç ortamında bulunamadı.",
    "venv_inventory_unavailable": "Sanal ortam envanteri okunamadı. Paket eksikliği kesin değil.",
    "system_site_packages": "Sistem paketlerine erişim olası. Envanter eksik olabilir.",
    "additional_import_paths": "Ek import yolları nedeniyle envanter eksik olabilir.",
    "lock_not_verified": "Desteklenmeyen kilit dosyası bulundu. Çözüm doğrulanmadı.",
    "legacy_metadata": "Ek paket tanımı bulundu. Dinamik kurulum kodu çalıştırılmadı.",
    "other_requirements": "Diğer requirements dosyaları desteklenen kapsamın dışında.",
    "optional_groups": "İsteğe bağlı bağımlılık grupları çözümlenmedi.",
    "dynamic_metadata": "Dinamik paket metaverisi için elle doğrulama gerekiyor.",
    "no_supported_declarations": "Desteklenen bir gereksinim bildirimi bulunamadı.",
    "unsupported_or_empty_requirements": "Python paket listesi eksik veya desteklenmeyen kayıt içeriyor.",
    "too_many_pins": "Python paketi sayısı kurulum sınırını aşıyor.",
    "incompatible_constraints": "Sürüm koşulları kesişmiyor. Gösterilen kaynakları uzlaştırın.",
    "pin_conflict": "Sabit sürümler birbiriyle veya proje koşuluyla uyuşmuyor.",
    "hash_conflict": "Aynı sürüm için SHA-256 değerleri farklı. Güvenilir kaynağı kontrol edin.",
    "pin_required": "Yerel kurulum her paket için kesin sürüm ve tek SHA-256 ister.",
    "pin_missing": "Bu paket için requirements dosyasında sabitlenmiş kayıt yok.",
    "runtime_unspecified": "Proje bir Python sürümü belirtmemiş.",
    "unobserved": "Yerel durum incelenmedi.",
    "unknown": "Yerel durum belirlenemedi.",
    "unresolved": "Gözlem eksik veya sürüm biçimi desteklenmiyor.",
    "possibly_transitive": "Yalnız ortamda bulundu. Alt bağımlılık olabilir, otomatik kaldırılmaz.",
    "import_not_mapped": "İçe aktarma tek başına dağıtım adını veya kurulum gereğini kanıtlamaz.",
    "service_not_verified": "Servis bağlantısı ve hedefi doğrulanmadı. Yeni servis kurulumu önerilmedi.",
    "abi_not_verified": "Dosya araması ikili uyumluluğu doğrulamaz.",
    "listener_identity_unknown": "Portu dinleyen uygulamanın kimliği bilinmiyor.",
    "static_requirement": "Kod bu adı doğrudan kullanıyor. İlgili kod yolunu doğrulayın.",
    "approval_required": "Başlangıç adayı çalıştırılmadı. Betiği inceleyip ayrıca onaylayın.",
    "node_runtime_not_checked": "Node yorumlayıcısı ve tam semver uyumu doğrulanmadı.",
    "node_version_conflict": "Aynı bileşenin Node sürüm bildirimleri uyuşmuyor.",
    "manager_conflict": "Aynı bileşende farklı paket yöneticileri belirtilmiş.",
    "unsupported_manager": "Paket yöneticisi güvenle ayrıştırılamadı.",
    "unsupported_version": "Bu sürüm ifadesi desteklenmiyor.",
    "sources_truncated": "İlk sekiz kaynak gösteriliyor.",
    "match": "Gözlenen sürüm bildirilen koşulları sağlıyor.",
    "mismatch": "Gözlenen sürüm koşulları sağlamıyor. Seçili ortamı kontrol edin.",
    "missing": "İncelenen sanal ortamda dağıtım kaydı bulunmadı.",
    "declared_candidate": "İçe aktarma adı bildirilen paketle eşleşebilir.",
    "present": "Değişken adı mevcut, değeri incelenmedi.",
    "absent": "Değişken adı bu süreçte yok.",
    "file_present": "Aranan adla bir kütüphane dosyası bulundu.",
    "not_found_in_search_paths": "Kütüphane standart arama yollarında bulunmadı.",
    "not_listening": "İncelenen TCP tablolarında dinleyici görülmedi.",
    "listening": "Bu TCP portunda bir dinleyici var.",
    "declared": "Proje dosyasında açık beyan bulundu.",
    "inferred": "Statik kod ipucu bulundu. Kullanımını doğrulayın.",
}


def reasons(row):
    codes = row["conflicts"] + row["uncertainties"]
    if row["id"] == "runtime:python" and row["impact"]["python_restore"] == "blocked":
        codes.append("python_version_mismatch")
    if row["status"] in MESSAGES and row["status"] not in codes:
        codes = [row["status"], *codes]
    return [{"code": code, "message": MESSAGES[code]} for code in codes]


def diagnose(issue):
    code, _, source = issue.partition(":")
    return dict(code=code, source=source or None,
                message=MESSAGES.get(code, "Bu bulgu için elle doğrulama gerekiyor."))


def focus(report, key):
    selected = [item for item in report["requirements"] if item["id"] == key]
    if not selected:
        raise InvalidInput("unknown_requirement_id")
    # Filtering is a display operation. Never hide project-wide exit status or gates.
    return dict(report, requirements=selected, focus=key)


def render_analysis(report):
    summary = report["summary"]
    target = report["targets"]["python_restore"]
    blocks = [MESSAGES.get(code, code) for code in target["blockers"]]
    lines = [f"Ghost · {summary['total']} kayıt · {len(summary['conflicts'])} çelişkili",
             "Python " + target["interpreter"] + " · " +
             ("Kurulum engelleri: " + ", ".join(blocks) if blocks else "Bildirimlerde kurulum engeli yok."),
             "Paket dosyaları ve uygulama sınanmadı."]
    if "focus" in report:
        lines.append("Tek kayıt gösteriliyor. Özet ve çıkış kodu projenin tamamına aittir.")
    labels = {"inferred": "ipucu", "declared": "beyan", "observed_only": "yalnız gözlem"}
    for row in report["requirements"]:
        lines.append(f"\n{row['id']}  [{row['status']}]")
        if row["impact"]["python_restore"] == "blocked":
            lines.append("  Python kurulumunu engelliyor.")
        elif row["impact"]["python_restore"] == "pinned":
            lines.append("  Paket sürümü ve SHA-256 beyan edilmiş. Dosya henüz sınanmadı.")
        for evidence in row["evidence"]:
            value = evidence.get("constraint", evidence.get("detail")) or "*"
            label = labels[evidence["confidence"]]
            lines.append(f"  {evidence['source']} · {label} · {evidence['scope']} · {value}")
            for sha in evidence.get("sha256", ()):
                lines.append("    sha256:" + sha)
        if obs := row["observation"]:
            lines.append(f"  Gözlem · {obs['source']} · {obs['value']}")
        if row["related"]:
            lines.append("  Olası eşleşme · " + ", ".join(row["related"]))
        for reason in row["reasons"]:
            lines.append("  " + reason["message"])
    for issue in report["diagnostics"]:
        lines.append("İnceleme gerekli · " + (issue["source"] or issue["code"]) + " · " + issue["message"])
    return "\n".join(lines)

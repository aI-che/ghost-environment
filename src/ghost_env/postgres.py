"""Trusted worker fragment for an explicitly approved local Django database check."""

CHECK = r'''
def postgres_probe():
    import stat
    import re
    from django.conf import settings
    import psycopg
    config = settings.DATABASES.get("default", {})
    if config.get("ENGINE") != "django.db.backends.postgresql":
        return b"engine"
    if config.get("NAME") != spec["database"]:
        return b"database"
    host = config.get("HOST", "")
    port = str(config.get("PORT") or 5432)
    if (not isinstance(host, str) or not re.fullmatch(r"/[a-zA-Z0-9_.-]+(?:/[a-zA-Z0-9_.-]+)*", host)
            or ".." in host.split("/") or port != str(spec["port"])
            or config.get("PASSWORD") or config.get("USER")
            or config.get("OPTIONS", {}).keys() - {"connect_timeout"}):
        return b"target"
    address = os.path.join(host, ".s.PGSQL." + port)
    try:
        info = os.lstat(address)
        if not stat.S_ISSOCK(info.st_mode):
            return b"socket_type"
        if not os.access(address, os.W_OK):
            return b"denied"
    except PermissionError:
        return b"denied"
    except FileNotFoundError:
        return b"unavailable"
    try:
        with psycopg.connect(host=host, port=port, dbname=spec["database"], passfile="/dev/null",
                             connect_timeout=2, options="-c default_transaction_read_only=on") as conn:
            row = conn.execute("SELECT current_database(), inet_server_addr(), "
                               "current_setting('transaction_read_only'), 1").fetchone()
            if row != (spec["database"], None, "on", 1):
                return b"database"
    except psycopg.Error as exc:
        if exc.sqlstate == "3D000":
            return b"database"
        if exc.sqlstate in {"42501", "28000", "28P01"}:
            return b"denied"
        return b"connection"
    return None

'''

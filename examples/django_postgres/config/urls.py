from django.db import connection, transaction, OperationalError
from django.http import HttpResponse
from django.urls import path


def health(request):
    try:
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("CREATE TEMP TABLE ghost_probe (n integer) ON COMMIT DROP")
            cursor.execute("INSERT INTO ghost_probe VALUES (40), (2)")
            cursor.execute("SELECT sum(n), current_database(), inet_server_addr() FROM ghost_probe")
            if cursor.fetchone() != (42, "postgres", None):
                return HttpResponse(status=503)
    except OperationalError:
        return HttpResponse(status=503)
    return HttpResponse("ok")


urlpatterns = [path("health", health)]

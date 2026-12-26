from .endpoint import SOCKET_DIR

SECRET_KEY = "disposable-test-only"
ALLOWED_HOSTS = ["localhost"]
ROOT_URLCONF = "config.urls"
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": "postgres",
        "HOST": SOCKET_DIR,
        "PORT": "5432",
        "OPTIONS": {"connect_timeout": 2},
    }
}

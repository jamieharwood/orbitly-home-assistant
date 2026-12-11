"""Write the Java environment and the Ingress nginx config before startup."""

import os
from pathlib import Path

from bridge.const import OPTIONS_PATH
from bridge.historic import ADMIN_KEY_FILENAME, admin_key_fingerprint, ensure_admin_key
from bridge.ingress_rewrite import render_nginx_config
from bridge.options import effective_refresh_minutes, java_environment, load_options, render_env_file


def main() -> None:
    options = load_options(os.environ.get("ORBITLY_OPTIONS", OPTIONS_PATH))
    data = Path(os.environ.get("ORBITLY_DATA", "/data"))
    admin_key = ""
    try:
        admin_key = ensure_admin_key(data / ADMIN_KEY_FILENAME)
    except OSError as exc:
        print(f"orbitly: could not prepare a local admin key ({exc})", flush=True)
    environment = java_environment(options, admin_key=admin_key or None)
    env_path = Path(os.environ.get("ORBITLY_JAVA_ENV", "/tmp/orbitly-java.env"))
    nginx_path = Path(os.environ.get("ORBITLY_NGINX_CONF", "/tmp/orbitly-nginx.conf"))
    env_path.write_text(render_env_file(environment), encoding="utf-8")
    os.chmod(env_path, 0o600)
    nginx_path.write_text(render_nginx_config(), encoding="utf-8")
    if admin_key:
        print(
            "orbitly: local admin key ready "
            f"({len(admin_key)} characters, fingerprint {admin_key_fingerprint(admin_key)})",
            flush=True,
        )
    minutes = effective_refresh_minutes(options)
    print(
        f"orbitly: refresh every {minutes} minute(s), cron {environment['APP_CRON']}",
        flush=True,
    )


if __name__ == "__main__":
    main()

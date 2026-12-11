"""Write the Java environment and the Ingress nginx config before startup."""

import os
from pathlib import Path

from bridge.const import OPTIONS_PATH
from bridge.ingress_rewrite import render_nginx_config
from bridge.options import effective_refresh_minutes, java_environment, load_options, render_env_file


def main() -> None:
    options = load_options(os.environ.get("ORBITLY_OPTIONS", OPTIONS_PATH))
    environment = java_environment(options)
    env_path = Path(os.environ.get("ORBITLY_JAVA_ENV", "/tmp/orbitly-java.env"))
    nginx_path = Path(os.environ.get("ORBITLY_NGINX_CONF", "/tmp/orbitly-nginx.conf"))
    env_path.write_text(render_env_file(environment), encoding="utf-8")
    nginx_path.write_text(render_nginx_config(), encoding="utf-8")
    minutes = effective_refresh_minutes(options)
    print(
        f"orbitly: refresh every {minutes} minute(s), cron {environment['APP_CRON']}",
        flush=True,
    )


if __name__ == "__main__":
    main()

"""Rewrite Orbitly's root-absolute paths so Ingress can load the dashboard.

Orbitly's pages request ``/api/data``, ``/service-worker.js``, and icon files
from the site root. Inside Home Assistant Ingress the browser is at
``/api/hassio_ingress/<token>/``, so those root paths miss the App. Rewriting
them to relative URLs makes the browser stay under the Ingress prefix. Relative
URLs do not need ``X-Forwarded-Prefix``, so this also works on Home Assistant
versions that do not send that header.

The service worker is registered with a relative script URL, which limits its
scope to the Ingress path instead of the whole Home Assistant origin.
"""

from bridge.const import INGRESS_PORT

# Longer, more specific prefixes come first. Each pair is applied with str.replace.
SUBSTITUTIONS: tuple[tuple[str, str], ...] = (
    ("'/api/", "'api/"),
    ('"/api/', '"api/'),
    ("'/service-worker.js", "'service-worker.js"),
    ('"/service-worker.js', '"service-worker.js'),
    ("'/icon-", "'icon-"),
    ('"/icon-', '"icon-'),
    ("'/favicon", "'favicon"),
    ('"/favicon', '"favicon'),
    ("'/apple-touch-icon", "'apple-touch-icon"),
    ('"/apple-touch-icon', '"apple-touch-icon'),
    ("'/manifest.json", "'manifest.json"),
    ('"/manifest.json', '"manifest.json'),
    ("'/style.css", "'style.css"),
    ("'/app.js", "'app.js"),
    ("'/flight.js", "'flight.js"),
    ("'/spaceart.js", "'spaceart.js"),
    ("'/i18n.js", "'i18n.js"),
    ("'/index.html", "'index.html"),
    ("'/robots.txt", "'robots.txt"),
    ("'/sitemap.xml", "'sitemap.xml"),
    ('href="/', 'href="'),
    ('src="/', 'src="'),
    ('"start_url": "/"', '"start_url": "./"'),
    ("'/',", "'./',"),
)


def rewrite_text(body: str) -> str:
    rewritten = body
    for old, new in SUBSTITUTIONS:
        rewritten = rewritten.replace(old, new)
    return rewritten


def render_nginx_config(listen_port: int = INGRESS_PORT, upstream: str = "127.0.0.1:8080") -> str:
    filters = "\n".join(
        f"        sub_filter {nginx_quote(old)} {nginx_quote(new)};" for old, new in SUBSTITUTIONS
    )
    return f"""worker_processes 1;
error_log stderr info;
pid /tmp/nginx.pid;

events {{
    worker_connections 256;
}}

http {{
    include /etc/nginx/mime.types;
    default_type application/octet-stream;
    access_log off;
    sendfile on;
    server_tokens off;
    client_body_temp_path /tmp/nginx-body;
    proxy_temp_path /tmp/nginx-proxy;
    fastcgi_temp_path /tmp/nginx-fastcgi;
    uwsgi_temp_path /tmp/nginx-uwsgi;
    scgi_temp_path /tmp/nginx-scgi;
    gzip off;
    large_client_header_buffers 8 16k;

    server {{
        listen {listen_port};
        server_name _;

        location = /api/events {{
            proxy_pass http://{upstream};
            proxy_http_version 1.1;
            proxy_set_header Host $host;
            proxy_set_header Connection "";
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;
            proxy_set_header X-Forwarded-Prefix $http_x_forwarded_prefix;
            proxy_buffering off;
            proxy_cache off;
            proxy_read_timeout 86400s;
            add_header X-Accel-Buffering no;
        }}

        location /api/ {{
            proxy_pass http://{upstream};
            proxy_http_version 1.1;
            proxy_set_header Host $host;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;
            proxy_set_header X-Forwarded-Prefix $http_x_forwarded_prefix;
            proxy_read_timeout 60s;
        }}

        location / {{
            proxy_pass http://{upstream};
            proxy_http_version 1.1;
            proxy_set_header Host $host;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;
            proxy_set_header X-Forwarded-Prefix $http_x_forwarded_prefix;
            proxy_set_header Accept-Encoding "";
            proxy_read_timeout 60s;
            sub_filter_once off;
            sub_filter_types text/css text/javascript application/javascript application/json application/manifest+json;
{filters}
        }}
    }}
}}
"""


def nginx_quote(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'

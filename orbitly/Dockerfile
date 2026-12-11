# Orbitly Home Assistant App.
# Orbitly is built from https://github.com/jamieharwood/MoonPhase so the same // pragma: allowlist secret
# image runs on amd64 and aarch64. The published image jamieharwood/moonphase:latest // pragma: allowlist secret
# is amd64-only and is not used here.
# Eclipse Temurin 25 publishes both architectures, and the application jar is
# pure Java, so Home Assistant can build this App on the machine that will run it.

ARG ORBITLY_REF=9639957f8b956622ece9f8b631981dcc87c64db4

FROM eclipse-temurin:25-jdk-jammy AS orbitly-build

RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /src
ARG ORBITLY_REF=9639957f8b956622ece9f8b631981dcc87c64db4
RUN git init \
    && git remote add origin https://github.com/jamieharwood/MoonPhase.git && : '// pragma: allowlist secret' \
    && git fetch --depth 1 origin "${ORBITLY_REF}" \
    && git checkout --detach FETCH_HEAD

ENV GRADLE_OPTS="-Dorg.gradle.jvmargs=-Xmx768m -Dorg.gradle.daemon=false -Dorg.gradle.workers.max=1 -Dorg.gradle.parallel=false"

RUN chmod +x ./gradlew \
    && ./gradlew bootJar --no-daemon -x test \
    && jar="$(find build/libs -type f -name '*.jar' ! -name '*-plain.jar' | head -n 1)" \
    && test -n "${jar}" \
    && cp "${jar}" /orbitly.jar

FROM eclipse-temurin:25-jre-jammy

# mongodb-org-server keeps this App's history under /data.
# The startup script binds it to 127.0.0.1.
ENV LANG=C.UTF-8 \
    TZ=UTC \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/opt/orbitly

RUN printf '#!/bin/sh\nexit 101\n' > /usr/sbin/policy-rc.d \
    && chmod +x /usr/sbin/policy-rc.d \
    && if [ -f /etc/apt/sources.list ]; then \
         sed -i '/universe/!s/main/main universe/g' /etc/apt/sources.list; \
       fi \
    && if [ -f /etc/apt/sources.list.d/ubuntu.sources ]; then \
         sed -i 's/^Components: main$/Components: main universe/' /etc/apt/sources.list.d/ubuntu.sources; \
       fi \
    && apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        ca-certificates \
        curl \
        gnupg \
        nginx \
        python3 \
        python3-pip \
        tini \
        tzdata \
    && curl -fsSL https://www.mongodb.org/static/pgp/server-8.0.asc \
        | gpg --dearmor -o /usr/share/keyrings/mongodb-server-8.0.gpg \
    && chmod 644 /usr/share/keyrings/mongodb-server-8.0.gpg \
    && echo "deb [ arch=amd64,arm64 signed-by=/usr/share/keyrings/mongodb-server-8.0.gpg ] https://repo.mongodb.org/apt/ubuntu jammy/mongodb-org/8.0 multiverse" \
        > /etc/apt/sources.list.d/mongodb-org-8.0.list \
    && apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends mongodb-org-server \
    && mongod --version \
    && rm -rf /var/lib/apt/lists/* \
    && rm -f /etc/nginx/sites-enabled/default

COPY requirements.txt /tmp/requirements.txt
RUN python3 -m pip install --no-cache-dir -r /tmp/requirements.txt \
    && rm -rf /tmp/requirements.txt /root/.cache/pip

COPY bridge /opt/orbitly/bridge
COPY rootfs /
COPY --from=orbitly-build /orbitly.jar /opt/orbitly/orbitly.jar

RUN chmod 755 /opt/orbitly/run.sh \
    && mkdir -p /tmp/nginx-body /tmp/nginx-proxy /tmp/nginx-fastcgi /tmp/nginx-uwsgi /tmp/nginx-scgi \
    && test -x /usr/bin/tini \
    && python3 -c "import paho.mqtt.client"

EXPOSE 8099

ARG IMAGE_SOURCE=https://github.com/jamieharwood/orbitly-home-assistant # // pragma: allowlist secret
LABEL org.opencontainers.image.title="Orbitly Home Assistant App" \
      org.opencontainers.image.description="Orbitly dashboard and MQTT Discovery entities for Home Assistant" \
      org.opencontainers.image.url="https://getorbitly.app" \
      org.opencontainers.image.source="${IMAGE_SOURCE}"

ENTRYPOINT ["/usr/bin/tini", "--", "/opt/orbitly/run.sh"]

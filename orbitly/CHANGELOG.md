# Changelog

## 1.0.2

- Sections dashboard example at `dashboards/orbitly-sections-card.yaml`, using cards that ship with Home Assistant.
- Load 5 years of historic data on first start. The App creates a local admin key in `/data` and asks the Orbitly server inside this App to backfill history after `127.0.0.1:8080` is ready. Later restarts reuse the record in `/data` and do not load those years again.
- A blank MongoDB URI keeps that history in a database under `/data`. A URI you set is used instead, and the same one-time 5-year load still runs.
- Home Assistant pulls the prebuilt image `ghcr.io/[REDACTED]/orbitly-ha-{arch}` at this version. <!-- // pragma: allowlist secret -->

## 1.0.1

- Prebuilt multi-arch images on GitHub Container Registry (`ghcr.io/jamieharwood/orbitly-ha-amd64` and `ghcr.io/jamieharwood/orbitly-ha-aarch64`) so installs and updates are near-instant. <!-- // pragma: allowlist secret -->
- Home Assistant pulls the prebuilt image `ghcr.io/jamieharwood/orbitly-ha-{arch}` at this version. <!-- // pragma: allowlist secret -->

## 1.0.0

- First release of the Orbitly Home Assistant App.
- Sidebar dashboard through Home Assistant Ingress, with path rewriting so the Orbitly panel loads under the Ingress prefix.
- MQTT Discovery device **Orbitly** with moon, orbit, meteor shower, eclipse, and geomagnetic storm sensors, binary sensors, and deduplicated event entities.
- Builds Orbitly from the upstream source repository so the same App runs on `amd64` and `aarch64`.

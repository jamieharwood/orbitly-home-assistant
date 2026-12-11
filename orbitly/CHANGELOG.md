# Changelog

## 1.0.1

- Prebuilt multi-arch images on GitHub Container Registry (`ghcr.io/jamieharwood/orbitly-ha-amd64` and `ghcr.io/jamieharwood/orbitly-ha-aarch64`) so installs and updates are near-instant. <!-- // pragma: allowlist secret -->
- Home Assistant pulls the prebuilt image `ghcr.io/jamieharwood/orbitly-ha-{arch}` at this version. <!-- // pragma: allowlist secret -->

## 1.0.0

- First release of the Orbitly Home Assistant App.
- Sidebar dashboard through Home Assistant Ingress, with path rewriting so the Orbitly panel loads under the Ingress prefix.
- MQTT Discovery device **Orbitly** with moon, orbit, meteor shower, eclipse, and geomagnetic storm sensors, binary sensors, and deduplicated event entities.
- Builds Orbitly from the upstream source repository so the same App runs on `amd64` and `aarch64`.

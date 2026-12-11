# Orbitly Home Assistant Apps

[Orbitly](https://getorbitly.app) is a free, ad-free night sky dashboard. It needs no account. This repository is a Home Assistant App Store repository: install **Orbitly**, open the dashboard from the sidebar, and use native `sensor`, `binary_sensor`, and `event` entities in automations and scenes.

Values are **almost live**. The App reads them from Orbitly on the schedule you set (15 minutes by default).

Prebuilt images for `amd64` and `aarch64` are published to GitHub Container Registry. Home Assistant pulls `ghcr.io/jamieharwood/orbitly-ha-{arch}` at the App version (`ghcr.io/jamieharwood/orbitly-ha-amd64` and `ghcr.io/jamieharwood/orbitly-ha-aarch64`), so installs and updates are near-instant. The App runs on a NUC, a Raspberry Pi, Home Assistant Green, or Home Assistant Yellow. <!-- // pragma: allowlist secret -->

The images are built from [the upstream source repository](https://github.com/jamieharwood/MoonPhase) on Eclipse Temurin 25. The published container `jamieharwood/moonphase:latest` is amd64-only and is not the image this App runs. The jar itself is pure Java. <!-- // pragma: allowlist secret -->

After merging, set the GitHub Container Registry packages `orbitly-ha-amd64` and `orbitly-ha-aarch64` to Public visibility in GitHub Packages if they are not already public. Home Assistant pulls those packages when they are public.

## Add the repository

[![Open your Home Assistant instance and show the add add-on repository dialog with a specific repository URL pre-filled.](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fjamieharwood%2Forbitly-home-assistant) <!-- // pragma: allowlist secret -->

[Add this repository to your Home Assistant App Store](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fjamieharwood%2Forbitly-home-assistant) <!-- // pragma: allowlist secret -->

Or add this URL from **Settings → Apps → App Store → ⋮ → Repositories** (the menu is still called Add-on store on older Home Assistant versions):

https://github.com/jamieharwood/orbitly-home-assistant <!-- // pragma: allowlist secret -->

## Install

1. Install the Mosquitto broker app if you want Orbitly entities. The dashboard still starts when Mosquitto is not installed.
2. Add the repository URL above and refresh the store.
3. Install **Orbitly** and start it. Home Assistant downloads the prebuilt image for this machine's architecture. The download needs a network connection.
4. Open **Orbitly** in the sidebar. The panel is available to every dashboard user.
5. In **Settings → Devices & services → MQTT**, the device **Orbitly** appears after the broker is connected.

If you use a broker other than the Mosquitto app, set the MQTT host, port, username, and password in the App configuration. Those values override the Supervisor lookup. When neither the Supervisor nor a manual host is available, the sidebar dashboard keeps running and MQTT publishing waits until a broker appears.

Optional latitude and longitude are used for moonrise and moonset on the dashboard. Sky-event dates are counted in UTC. History charts keep 5 years of historic data in `/data` on first start. Set a MongoDB URI to store that history in your own database instead; the App still loads 5 years once. The sidebar opens while the load runs.

## Entities

Discovery uses one device, **Orbitly** (`identifiers: orbitly_ha_app`, manufacturer Orbitly, configuration URL https://getorbitly.app). Availability is the retained topic `orbitly/status`.

### Sensors

| Entity | State |
| --- | --- |
| `sensor.orbitly_moon_phase` | Phase name |
| `sensor.orbitly_moon_illumination` | Illumination, percent |
| `sensor.orbitly_moon_age` | Age, days |
| `sensor.orbitly_days_until_full_moon` | Days until full moon (`0` means tonight) |
| `sensor.orbitly_next_full_moon` | Next full moon, UTC timestamp |
| `sensor.orbitly_next_new_moon` | Next new moon, UTC timestamp |
| `sensor.orbitly_aurora_kp_index` | Aurora Kp index |
| `sensor.orbitly_people_in_space` | People in space |
| `sensor.orbitly_iss_crew` | ISS crew |
| `sensor.orbitly_iss_altitude` | ISS altitude, km |
| `sensor.orbitly_tiangong_altitude` | Tiangong altitude, km |
| `sensor.orbitly_hubble_altitude` | Hubble altitude, km |
| `sensor.orbitly_starlink_satellites` | Starlink satellites |
| `sensor.orbitly_total_satellites` | Total satellites in orbit |
| `sensor.orbitly_next_sky_event` | Name. Attributes: `kind`, `date`, `days_from_today`, `detail` |
| `sensor.orbitly_next_meteor_shower` | Name. Attributes: `date`, `days_from_today`, `zhr`, `moon_lit_percent`, `detail` |
| `sensor.orbitly_days_until_next_meteor_shower` | Days until that shower |
| `sensor.orbitly_next_eclipse` | Name. Attributes: `kind`, `date`, `days_from_today`, `detail` |
| `sensor.orbitly_days_until_next_eclipse` | Days until that eclipse |

### Binary sensors

| Entity | On when |
| --- | --- |
| `binary_sensor.orbitly_full_moon_today` | Orbitly reports a full moon today |
| `binary_sensor.orbitly_meteor_shower_peak_today` | A meteor shower peaks today |
| `binary_sensor.orbitly_eclipse_today` | A solar or lunar eclipse is today |
| `binary_sensor.orbitly_geomagnetic_storm` | Aurora Kp is 5 or higher |

### Events

Each event fires once per occurrence, not on every poll. Calendar events fire once for a date. `event.orbitly_geomagnetic_storm` fires when Kp crosses 5 from below. The first Kp reading only sets that baseline. Restarting the App does not repeat an event that was already sent.

| Entity | event_type |
| --- | --- |
| `event.orbitly_full_moon` | `full_moon` |
| `event.orbitly_meteor_shower_peak` | `meteor_shower_peak` |
| `event.orbitly_solar_eclipse` | `solar_eclipse` |
| `event.orbitly_lunar_eclipse` | `lunar_eclipse` |
| `event.orbitly_geomagnetic_storm` | `geomagnetic_storm` |

## Dashboard cards, scenes, and automations

Built-in Lovelace cards and ready-to-paste scenes and automations are in this repository:

- [Dashboard cards](examples/dashboard-cards.yaml) — a compact summary card, a full Orbitly view, and a minimal section. No custom cards.
- [Sections view](dashboards/orbitly-sections-card.yaml) — a built-in Sections dashboard example. No custom HACS frontend cards.
- [Scenes and automations](examples/example-automations.yaml) — three scenes and six automations.

The automation pack covers:

- A geomagnetic storm notification and an aurora-coloured light cue when `binary_sensor.orbitly_geomagnetic_storm` turns on.
- Dark-sky lighting on a meteor shower peak night, using `zhr` and `moon_lit_percent` from `sensor.orbitly_next_meteor_shower`.
- An eclipse reminder three days out, and again on the day, from `sensor.orbitly_days_until_next_eclipse` and `binary_sensor.orbitly_eclipse_today`.
- Full-moon evening lighting when `binary_sensor.orbitly_full_moon_today` is on.
- A note when `sensor.orbitly_people_in_space` changes.
- A trigger on `event.orbitly_solar_eclipse` and `event.orbitly_lunar_eclipse`.

Replace `notify.mobile_app_your_phone`, `light.living_room_accent`, `light.porch_light`, and `light.garden_lights` with your own devices before you enable them.

More detail, including every configuration field, is in the App documentation at [orbitly/DOCS.md](orbitly/DOCS.md).

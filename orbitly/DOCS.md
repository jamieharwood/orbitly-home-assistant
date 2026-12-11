# Orbitly

[Orbitly](https://getorbitly.app) is free, ad-free, and needs no account. This App puts the Orbitly dashboard in the Home Assistant sidebar and publishes moon, orbit, meteor shower, eclipse, and geomagnetic storm entities for automations.

Readings are **almost live**. Orbitly recomputes them on the refresh interval below, and the App publishes that snapshot to MQTT.

## Installation

[![Open your Home Assistant instance and show the add add-on repository dialog with a specific repository URL pre-filled.](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fjamieharwood%2Forbitly-home-assistant) <!-- // pragma: allowlist secret -->

[Add this repository to your Home Assistant App Store](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fjamieharwood%2Forbitly-home-assistant) <!-- // pragma: allowlist secret -->

Repository URL:

https://github.com/jamieharwood/orbitly-home-assistant <!-- // pragma: allowlist secret -->

On older Home Assistant versions the store is still labelled Add-on store. Open **Settings → Apps → App Store → ⋮ → Repositories**, add the URL, refresh, then install **Orbitly** and start it.

Home Assistant installs and updates from prebuilt GitHub Container Registry images, `ghcr.io/jamieharwood/orbitly-ha-{arch}`, tagged with this App's version. `orbitly-ha-amd64` and `orbitly-ha-aarch64` cover a NUC, a Raspberry Pi, Home Assistant Green, and Home Assistant Yellow. The download needs outbound network access. Installs and updates are near-instant. <!-- // pragma: allowlist secret -->

The images are built from the upstream source at https://github.com/jamieharwood/MoonPhase with Eclipse Temurin 25. The published image `jamieharwood/moonphase:latest` is amd64-only and is not the image this App runs. The application jar is pure Java. <!-- // pragma: allowlist secret -->

After merging, set the GitHub Container Registry packages `orbitly-ha-amd64` and `orbitly-ha-aarch64` to Public visibility in GitHub Packages if they are not already public. Home Assistant pulls those packages when they are public.

When the App is running, **Orbitly** is in the sidebar for every dashboard user. The Ingress proxy rewrites Orbitly's root paths (`/api/data`, icons, the service worker) to relative URLs, so the panel loads under `/api/hassio_ingress/<token>/` without depending on `X-Forwarded-Prefix`.

## Configuration

| Option | What it does |
| --- | --- |
| Refresh interval (minutes) | How often Orbitly recomputes and how often MQTT state is published. Default 15. Values of 60 minutes or more are rounded down to a whole number of hours, because that is what Orbitly's scheduler can express. 24 hours runs once a day at 00:00 UTC. |
| Latitude | Decimal degrees, south negative. Used for moonrise and moonset. Blank keeps Orbitly's default near Greenwich. |
| Longitude | Decimal degrees, west negative. Used for moonrise and moonset. |
| Timezone | IANA name for the container clock, for example `Europe/London`. An unknown name falls back to UTC. Sky-event "today" follows Orbitly, which counts those dates in UTC. |
| MongoDB URI | Optional. When blank, history is stored in this App's `/data` directory and the first start loads 5 years of historic data. Set a URI to use your own database; the App still loads 5 years once into it. The sidebar and MQTT entities work while that load runs. |
| MQTT host, port, username, password | Optional override. When the host is blank, the App asks the Supervisor for the Mosquitto app (`http://supervisor/services/mqtt`). A host you set is used instead. |

The App has Supervisor API access only so it can read those Mosquitto credentials. It does not need the Home Assistant API token.

If Mosquitto is not installed and the host override is blank, the dashboard still runs. The bridge retries about twice a minute until a broker is available.

## Entities

One MQTT Discovery device: **Orbitly**. Identifier `orbitly_ha_app`, manufacturer Orbitly, configuration URL https://getorbitly.app. Availability topic `orbitly/status` (`online` / `offline`, retained). A missing reading (for example Kp or crew counts Orbitly marks as unavailable) is left unpublished so the entity stays unknown instead of showing a sentinel such as `-1`.

### Sensors

| Entity | State |
| --- | --- |
| `sensor.orbitly_moon_phase` | Phase name |
| `sensor.orbitly_moon_illumination` | Illumination, percent |
| `sensor.orbitly_moon_age` | Age, days |
| `sensor.orbitly_days_until_full_moon` | Days until full moon. `0` means the full moon is within half a day |
| `sensor.orbitly_next_full_moon` | UTC timestamp |
| `sensor.orbitly_next_new_moon` | UTC timestamp |
| `sensor.orbitly_aurora_kp_index` | Kp index from 0 to 9 |
| `sensor.orbitly_people_in_space` | People in space |
| `sensor.orbitly_iss_crew` | ISS crew |
| `sensor.orbitly_iss_altitude` | ISS altitude, km |
| `sensor.orbitly_tiangong_altitude` | Tiangong altitude, km |
| `sensor.orbitly_hubble_altitude` | Hubble altitude, km |
| `sensor.orbitly_starlink_satellites` | Starlink count |
| `sensor.orbitly_total_satellites` | Total satellites in orbit |
| `sensor.orbitly_next_sky_event` | Name. Attributes: `kind`, `date`, `days_from_today`, `detail` |
| `sensor.orbitly_next_meteor_shower` | Name. Attributes: `date`, `days_from_today`, `zhr`, `moon_lit_percent`, `detail` |
| `sensor.orbitly_days_until_next_meteor_shower` | Days until that shower |
| `sensor.orbitly_next_eclipse` | Name. Attributes: `kind`, `date`, `days_from_today`, `detail` |
| `sensor.orbitly_days_until_next_eclipse` | Days until that eclipse |

### Binary sensors

| Entity | On when |
| --- | --- |
| `binary_sensor.orbitly_full_moon_today` | The phase is Full Moon, or days until full moon is 0 |
| `binary_sensor.orbitly_meteor_shower_peak_today` | A shower's peak date is today |
| `binary_sensor.orbitly_eclipse_today` | A solar or lunar eclipse date is today |
| `binary_sensor.orbitly_geomagnetic_storm` | The latest Kp is 5 or higher. Unpublished when Kp is missing, so a gap does not invent a quiet reading or clear a storm by itself |

### Events

Payloads are not retained, so Home Assistant does not replay them after a restart. Deduplication is stored in `/data` and survives an App restart.

| Entity | Fires |
| --- | --- |
| `event.orbitly_full_moon` | Once when the full-moon window opens (`event_type` `full_moon`) |
| `event.orbitly_meteor_shower_peak` | Once for each peak date (`meteor_shower_peak`) |
| `event.orbitly_solar_eclipse` | Once for each solar eclipse date (`solar_eclipse`) |
| `event.orbitly_lunar_eclipse` | Once for each lunar eclipse date (`lunar_eclipse`) |
| `event.orbitly_geomagnetic_storm` | When Kp crosses from below 5 to 5 or higher (`geomagnetic_storm`). The first reading only sets the baseline |

Home Assistant stores `event_type` on the event entity after it fires.

## Dashboard cards, scenes, and automations

Paste these with the dashboard editor or your YAML configuration. They use only cards and triggers that ship with Home Assistant.

- [Dashboard cards](https://github.com/jamieharwood/orbitly-home-assistant/blob/main/examples/dashboard-cards.yaml) (`examples/dashboard-cards.yaml`) — compact summary, full Orbitly view, and a minimal section. <!-- // pragma: allowlist secret -->
- [Sections view](https://github.com/jamieharwood/orbitly-home-assistant/blob/main/dashboards/orbitly-sections-card.yaml) (`dashboards/orbitly-sections-card.yaml`) — a built-in Sections dashboard example. No custom HACS frontend cards. <!-- // pragma: allowlist secret -->
- [Scenes and automations](https://github.com/jamieharwood/orbitly-home-assistant/blob/main/examples/example-automations.yaml) (`examples/example-automations.yaml`) — three scenes and six automations. <!-- // pragma: allowlist secret -->

The scenes are full-moon ambience, an aurora alert glow, and dark-sky stargazing. The automations turn on accent lighting for a geomagnetic storm, a meteor shower peak, and a full moon, send an eclipse reminder, note when the number of people in space changes, and show an event-entity trigger for `event.orbitly_solar_eclipse` and `event.orbitly_lunar_eclipse`.

Replace the placeholder phone notification and lights before enabling the automations.

## Troubleshooting

- **The sidebar panel is blank or missing icons.** Confirm the App is started. Ingress is served by nginx on port 8099, which proxies Orbitly on port 8080 and rewrites root-absolute paths. The App log shows nginx and Orbitly together.
- **No MQTT device.** Install Mosquitto, or set an MQTT host. The log says which one is in use. A rejected username or password is logged as a connection failure without printing the password.
- **Entities stay unknown.** Orbitly publishes its first snapshot after startup. Counts that Orbitly does not have yet stay unknown on purpose.
- **History charts are still filling in.** The first start loads 5 years of historic data into `/data` (or into the MongoDB URI you set) after Orbitly is ready on port 8080. The sidebar opens while that runs. The log shows `historic backfill started`, progress as `N of 1825 day(s) stored`, and `historic backfill finished`. A later restart logs `skipping backfill` when `/data/orbitly-historic-backfill.json` already records the load. Current values and MQTT entities do not wait for that load. The App creates the admin key it needs at `/data/orbitly-admin.key` and does not send that key to https://getorbitly.app.
- **The App does not install or update.** Confirm the GitHub Container Registry packages `orbitly-ha-amd64` and `orbitly-ha-aarch64` are public, and that a tag exists for this App version. Home Assistant pulls `ghcr.io/jamieharwood/orbitly-ha-{arch}`. <!-- // pragma: allowlist secret -->

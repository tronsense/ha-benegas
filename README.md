# Benegas for Home Assistant

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/)
[![GitHub release](https://img.shields.io/github/v/release/tronsense/ha-benegas)](https://github.com/tronsense/ha-benegas/releases)

Unofficial Home Assistant integration for **[Benegas](https://www.benegas.be)** propane tank customers in Belgium.
It reads your tank's filling level from the customer portal [mijn.benegas.be](https://mijn.benegas.be) and exposes it as native sensors – no external scripts, no extra dependencies.

> **Disclaimer:** This project is not affiliated with, endorsed by or supported by Benegas. It relies on the customer portal's web interface, which may change at any time.

## Features

- Setup via the UI (config flow), no YAML required
- Reads the tank data from your existing mijn.benegas.be account
- Reuses the portal session and only logs in again when needed
- Configurable update interval (default: every 6 hours)
- Translations: English, German, French and Dutch

## Sensors

All entities are grouped under the device **Benegas Tank**.

| Sensor | Unit | Description |
|---|---|---|
| Filling level | % | Current filling level as reported by the tank gauge. All fields of the last reading are available as attributes. |
| Content | L | Current content (capacity × filling level) |
| Refill possible | L | Volume that can be refilled up to the maximum filling level |
| Capacity *(diagnostic)* | L | Nominal tank capacity |
| Max filling level *(diagnostic)* | % | Maximum allowed filling level (usually 80–85 %) |
| Max filling quantity *(diagnostic)* | L | Maximum usable volume (capacity × max filling level) |

The *Content* sensor uses the `volume_storage` device class and can be used with `utility_meter` or statistics cards to track consumption.

## Requirements

- Home Assistant **2024.11** or newer
- A mijn.benegas.be account with a tank that has a remote gauge
- Two-factor authentication must be **disabled** on the Benegas account (not supported)

## Installation

### HACS (recommended)

1. Open HACS → ⋮ → **Custom repositories**
2. Add `https://github.com/tronsense/ha-benegas` with type **Integration**
3. Search for **Benegas** and install it
4. Restart Home Assistant

### Manual

1. Download the latest release
2. Copy `custom_components/benegas` to `/config/custom_components/benegas`
3. Restart Home Assistant

## Configuration

1. Go to **Settings → Devices & Services → Add Integration**
2. Search for **Benegas**
3. Enter the e-mail address and password of your mijn.benegas.be account

The credentials are validated during setup.

### Options

Click **Configure** on the integration to change the update interval (30–1440 minutes, default 360).

The tank gauge usually reports to Benegas only once or twice a day, so polling more often brings no benefit. An interval of 12–24 hours is recommended.

## How it works

1. Loads the portal dashboard using the stored session cookie
2. If the session has expired, logs in via the portal's login endpoint (CSRF token + JSON login)
3. After login, the portal may redirect to a *processing* page (`/verwerken`) while it prepares the data – the integration waits and retries for up to 30 seconds
4. Parses the tank data embedded in the dashboard HTML

No data is sent anywhere except to mijn.benegas.be.

## Troubleshooting

Enable debug logging in `configuration.yaml`:

```yaml
logger:
  default: warning
  logs:
    custom_components.benegas: debug
```

| Error | Cause |
|---|---|
| Invalid credentials | Wrong e-mail or password |
| Cannot connect | Portal not reachable, timeout, or 2FA enabled |
| Logged in, but no tank data found | The portal layout changed or the data was not ready within 30 seconds – please open an issue |

## License

MIT
# Yettel data allowance for Home Assistant

Unofficial Home Assistant integration that signs in to [online.yettel.hu](https://online.yettel.hu) and reads the monthly internet allowance for every phone number on the account.

This project is not affiliated with Yettel Hungary.

## Features

- UI setup with the portal username and password
- One device per phone number found on the subscription list
- Per number: quota, remaining data, and validity end date
- Configurable allowance name, because Yettel occasionally renames the package
- Fallback to the main internet allowance when a number does not have the configured name
- Polling interval from 0.5 to 24 hours, default 3 hours
- English and Hungarian UI, following the Home Assistant language

Current default allowance name: `Belföldi és EU roaming adatkeret`.

On the tested account one number uses `Hordozható Internet 5 GB adatkeret`. That number is picked up by the fallback.

## Installation

### HACS

1. Open HACS → Integrations → Custom repositories.
2. Add `https://github.com/erelke/ha-yettel` as an Integration.
3. Install **Yettel**.
4. Restart Home Assistant.

### Manual

Copy `custom_components/yettel` to `<config>/custom_components/yettel` and restart Home Assistant.

## Setup

1. Go to **Settings → Devices & services → Add integration**.
2. Search for **Yettel**.
3. Enter the online.yettel.hu username and password.

If the portal asks for an SMS one-time code, complete or disable that login method in a browser first. The integration currently supports username and password only.

## Options

Open the integration **Configure** dialog to change:

- **Allowance name** — exact row name on the usage page
- **Update interval** — 0.5 to 24 hours, default 3 hours

The portal states that online traffic figures are informative.

## Sensors

Each phone number becomes a device named like `+36 20 254 3234`.

| Sensor | Meaning |
| --- | --- |
| Quota / Keret | Total allowance in GB |
| Remaining / Felhasználható | Unused allowance in GB |
| Valid until / Érvényesség vége | End date of the allowance |

Useful attributes: matched allowance name, `match_mode` (`exact` or `fallback`), raw portal values, tariff name.

## Development

A local Home Assistant Core instance in Ubuntu WSL can load the component from this repository:

```bash
ln -s /mnt/e/ha-yettel/custom_components/yettel /home/homeassistant/.homeassistant/custom_components/yettel
```

Keep HAR captures and credentials out of git. The `data/` directory is ignored.

---

# Yettel adatkeret Home Assistant integráció

Nem hivatalos integráció: belép az online.yettel.hu felületre, és minden előfizetői telefonszámhoz kiolvassa a havi internetkeretet.

## Telepítés

HACS egyedi tárolóként add hozzá a `https://github.com/erelke/ha-yettel` címet, vagy másold a `custom_components/yettel` mappát a HA config `custom_components` könyvtárába, majd indítsd újra a Home Assistantot.

## Beállítás

Beállítások → Eszközök és szolgáltatások → Integráció hozzáadása → **Yettel**. Add meg az online.yettel.hu felhasználónevet és jelszót.

A **Konfigurálás** gombbal módosítható a keret megnevezése és a frissítési időköz (0,5–24 óra, alapértelmezés 3 óra).

Ha egy számon nincs meg a tárolt megnevezés, az integráció a fő internetes adatkeretet használja.

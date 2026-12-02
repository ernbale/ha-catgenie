# CatGenie for Home Assistant

An unofficial Home Assistant integration for the **CatGenie A.I.** self-washing litter box by PetNovations. It signs in with your phone number and an SMS code, like the app, and talks to the same cloud.

It brings together the best parts of the four community integrations (see [Credits](#credits)) and adds what none of them had: **the cat's visits**.

## What you get

| Type | Entities |
|---|---|
| Sensor | Cycle state · SaniSolution remaining · Clean progress · Last clean · **Last visit** (with the duration and the last 10 visits) · **Visits today** · **Cycles today** (with the last 10 cycles) · Schedule · Do not disturb · Total cycles · Cartridge capacity |
| Binary sensor | Connected · Status (cleaning) · Problem · SaniSolution low (≤ 30, as in the app) · Cat detected · diagnostics |
| Button | Start clean · Start special clean · Pause · Resume · Stop · Refresh |
| Select | Cleaning mode: cat activation / time activation / manual |
| Switch | Child lock · Extra dry · 4-wash cycle · Arm shake |
| Number | Volume · Cat activation delay · Cat sensitivity · Panel lock delay |
| Time | Do not disturb from · Do not disturb until (local time; cat activation won't start a cycle in between) |

Actions: `catgenie.set_schedule`, `catgenie.set_do_not_disturb`, `catgenie.set_configuration`.

The cloud is polled every 30 seconds (configurable), every 10 seconds while a cycle runs, and the visit history every 5 minutes and whenever a cycle starts or ends. Translations: English, Italian.

## Drop-in replacement for kclif9/hasscatgenie

The domain (`catgenie`), the config entry format and the entity unique IDs are the same as in [kclif9/hasscatgenie](https://github.com/kclif9/hasscatgenie). Replace the folder `custom_components/catgenie` and restart: your entities keep their IDs and history, dashboards and automations keep working, and no new login is needed.

Fixed along the way:

- **Stop** sends `ABORT` (4), as the app does. The old stop sent `IDLE` (0).
- **Cleaning mode** reads and writes `manual` too. Before, choosing "manual" switched the unit to time activation, and a unit in manual mode showed as "automatic".
- Special, paused and resumed cycles count as cleaning.
- Units with a cleaning schedule no longer fail to load.
- Settings are written as the whole configuration, as the app does, so fields Home Assistant does not show are never lost.
- Re-authentication works when the cloud drops the login.
- A "Connected" sensor, so you can be told when the unit goes offline.

## Installation

### HACS

1. HACS → ⋮ → **Custom repositories** → `https://github.com/ernbale/ha-catgenie`, type **Integration**.
2. Install **CatGenie** and restart Home Assistant.
3. **Settings → Devices & services → Add integration → CatGenie**, then enter your country calling code, your phone number and the SMS code.

### Manual

Copy `custom_components/catgenie` into `<config>/custom_components/` and restart.

Requires Home Assistant **2026.3** or newer (brand icons ship inside the integration).

## How visits work

The app's Activity screen reads `GET device/history/account/pet/statistics?startTime=<ISO UTC>`. The answer has `visitResponses` (each with `fields.rtcStart` in UTC, `fields.durationSeconds` and `fields.deviceId`, the unit's MAC address), `flushResponses` (`fields.rtcEnd`) and `petResponses`. The integration asks for the last 7 days.

The old "Cat detected" sensor reads `operationStatus.sens`, which is set only while the cat is in the box, so polling rarely catches it. Use **Last visit** in automations instead.

## Notes

- Cloud only: the unit uses Bluetooth only during Wi-Fi setup.
- Requests go out with an Android TLS fingerprint (`curl_cffi`), because PetNovations' edge drops some requests made with the Python TLS stack. They are signed like the app's: see [PROTOCOL.md](https://github.com/netadmindave/ha-catgenie/blob/main/PROTOCOL.md) by netadmindave.
- **Download diagnostics** on the integration page removes tokens, phone number, MAC address, serial numbers and names.

## Credits

All four projects are MIT licensed; their copyright notices are kept in [LICENSE](LICENSE).

- [netadmindave/ha-catgenie](https://github.com/netadmindave/ha-catgenie): API client, request signing (`crypto.py`, used as is), data model, cycle buttons, actions, brand icons.
- [kclif9/hasscatgenie](https://github.com/kclif9/hasscatgenie) and [kclif9/catgenie-api](https://pypi.org/project/catgenie/): entity layout and unique IDs, the TLS fingerprint finding.
- [PrimeAutomation/HA-Catgenie](https://github.com/PrimeAutomation/HA-Catgenie): faster polling during a cycle, cartridge capacity, the schedule payload fix.
- [jeremy-mattern/ha-catgenie](https://github.com/jeremy-mattern/ha-catgenie): sensor ideas and setup wording.

Visit history and the fixes listed above come from the CatGenie Android app 1.8.253.

## Disclaimer

Not affiliated with or endorsed by PetNovations. CatGenie is a trademark of its owner. The cloud API is undocumented and may change without notice.

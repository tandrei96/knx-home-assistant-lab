# KNX lab with Home Assistant

A small KNX installation connected to Home Assistant, with Python scripts that add devices from a short command or a JSON file instead of repeating every step by hand.

Four relays can each be switched from a wired push button, a battery-free wireless switch, a glass push button with a display, and Home Assistant.

<p>
  <img src="images/buttons-demo.webp" height="420" alt="Pressing the four KNX buttons: their LEDs change between green and red as the relays switch">
  <img src="images/push-buttons.jpg" height="420" alt="Glass push button showing the time and temperature, next to the four-button push button">
  <img src="images/lab-overview.jpg" height="420" alt="The lab panel with two lamps lit green and red">
</p>

Green means the relay is on, red means it is off.

## What you can reuse

- **Add a wireless kinetic switch** to an ebelong RF-KNX coupler with one command
- **Add a wired KNX device** from a JSON file: parameters, group addresses, links and download
- **Save a configured device as a template** and reuse it for the next one
- **Home Assistant files** for lights, temperature, and sending the time to a KNX display
- A **configuration sheet** and a group address file for ETS6

## The installation

| Address | Device | Role |
|---|---|---|
| 0.1.1 | MDT SCN-IP100.03 | IP router |
| 0.1.2 | Dinuy IT KNT 004 | 4 relays |
| 0.1.3 | MDT BE-TAL5502.01 | 4 buttons with status LEDs |
| 0.1.4 | ebelong ERC21-KNX | Receives the wireless kinetic switches |
| 0.1.5 | MDT BE-TAS86T.02 | 6 buttons, display and temperature sensor |

A Finder KNX power supply feeds the line.

<p>
  <img src="images/knx-rail.jpg" height="300" alt="From left to right: Finder power supply, Dinuy IT KNT 004 relay actuator and MDT IP router">
  <img src="images/rf-coupler.jpg" height="300" alt="ebelong RF-KNX coupler with its antenna">
</p>

```mermaid
flowchart LR
    W[Wireless switches] -. radio .-> C[RF coupler 0.1.4]
    C --- B((KNX line 0.1))
    P[Push button 0.1.3] --- B
    G[Glass push button 0.1.5] --- B
    B --- A[Relays 0.1.2]
    B --- R[IP router 0.1.1]
    R --- H[Home Assistant]
    R --- X[PC with XKNX Editor]
    H --> L[Lamps outside KNX]
```

## Quick start

You need Python 3.8 or newer and XKNX Editor, open with your project and with its MCP server on.

```
cd scripts
python kinetic_switch.py list
python kinetic_switch.py add 5E6F0B0202 --button1 A1 --button2 B1 --dry-run
```

`--dry-run` only shows the plan. Without it, the script edits the project, which you can undo in the editor. **Only `--program` writes to the real KNX devices.**

Full steps: [docs/GUIDE.md](docs/GUIDE.md) · All settings: [docs/CONFIGURATION.md](docs/CONFIGURATION.md)

## What we learned

- **Both buttons of a kinetic switch send the same Id.** On this coupler, button 2 must be in the lower slot and button 1 in the last slot with that Id. The script does this for you.
- **The RF coupler is slow.** Downloads can fail with `did not respond`. The scripts retry, then try a full download.
- **Set the device type first** on the BE-TAS86T and IT KNT 004, because it changes which other settings exist.
- **The display gets its time from Home Assistant**, so a wrong timezone there shows the wrong hour.

## What has been tested

| Part | Status |
|---|---|
| The installation and its Home Assistant integration | Worked on real hardware in December 2026 |
| Scripts | Used with the real project. The published copies have English names and example Ids, and pass simulated tests, but have not been run on the bus in this form |

## ⚠️ Before you use it

- KNX actuators switch mains voltage. Leave that wiring to a qualified electrician.
- Back up your project before using `--program`. A download can't be undone.
- **Never publish a photo of a KNX Secure device's label.** It shows the device certificate, which is a security key.
- **Keep your real switch Ids and `.knxproj` files private.** The Id is how the coupler recognises a switch, and a project file describes your whole installation.

## Project contents

| Path | Purpose |
|---|---|
| `scripts/kinetic_switch.py` | Add, list or remove wireless switches |
| `scripts/knx_device_integrate.py` | Add and configure wired devices |
| `scripts/ebelong_rf_integrate.py` | Slot-level tool for the RF coupler, used by the other two |
| `scripts/ha_knx_upload.py` | Upload a project to the Home Assistant KNX panel |
| `scripts/inputs/`, `scripts/templates/` | Example inputs and the BE-TAS86T template |
| `home_assistant/` | `knx.yaml` and automations |
| `ets/group_addresses.csv` | Group addresses to import in ETS6 |
| `tests/` | `python -m unittest discover -s tests` |

## License

[MIT](LICENSE) © 2026 AndreiT. This is an independent project, not affiliated with KNX Association, MDT, Dinuy, ebelong, XKNX or Home Assistant.

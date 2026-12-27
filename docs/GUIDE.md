# Guide

## 1. Before you start

1. Open your project in XKNX Editor and turn on its MCP server under **Settings > AI/MCP**. The default address is `http://127.0.0.1:8765/mcp`.
2. Create a backup under **File > Backups**.
3. Open a terminal in the `scripts` folder.

If you set a token in the editor, put it in the `XKNX_MCP_TOKEN` environment variable. For `ebelong_rf_integrate.py`, use `--token` instead.

Always work in this order:

| Step | What it does |
|---|---|
| `--dry-run` | Shows the plan and changes nothing in the project |
| no option | Edits the project. You can undo it in the editor |
| `--program` | Writes to the real devices. Your PC must reach the KNX IP router |

## 2. Add a wireless kinetic switch

The scripts expect the coupler at `0.1.4`. To change this, edit `COUPLER` in `kinetic_switch.py`.

1. List your relays in `kinetic_targets.json`:
   ```json
   "C1": {"name": "Relay C1 / Kitchen", "switch": "0/0/5", "status": "0/1/4"}
   ```
2. Check the plan, using the Id printed on your switch:
   ```
   python kinetic_switch.py add 5E6F0B0202 --button1 A1 --button2 B1 --dry-run
   ```
3. Program it and test the buttons for 30 seconds:
   ```
   python kinetic_switch.py add 5E6F0B0202 --button1 A1 --button2 B1 --program --watch 30
   ```

| Need | Command |
|---|---|
| Answer questions instead of using options | `python kinetic_switch.py add` |
| A switch with one button | Give only `--button1` |
| Change a switch that already exists | Add `--replace` |
| Remove a switch | `python kinetic_switch.py remove 5E6F0B0202 --program` |

Each switch you add is saved as `inputs/kinetic_<Id>.json`. Git ignores these files because they contain your real Ids.

## 3. Add a wired device

`inputs/tas86_bedroom.json` is an example for a second MDT BE-TAS86T.

1. Copy it and change the device address, names, button texts and group addresses.
2. Check the plan:
   ```
   python knx_device_integrate.py apply inputs/my_device.json --dry-run
   ```
3. Program it:
   ```
   python knx_device_integrate.py apply inputs/my_device.json --program --watch 30
   ```
   For a new device, press its programming button when asked.
4. Copy the entries from `home_assistant/generated` to your Home Assistant files.

For another type of device, configure one by hand in the editor, then save it as a template:

```
python knx_device_integrate.py capture 0.1.7 --out templates/my_template.json
```

The `buttons` shortcut works only with the MDT Smart 86. For other devices, use `links` and `parameters`.

## 4. Home Assistant

1. Add the KNX integration and connect it to your IP router.
2. Copy `home_assistant/knx.yaml` to `/config/knx.yaml` and add this to `configuration.yaml`:
   ```yaml
   knx: !include knx.yaml
   ```
3. Add the entries from `home_assistant/automations.yaml` to your automations. They let KNX buttons control lamps that are not on KNX.
4. Replace `light.lamp_left` and `light.lamp_right` with your own lamps.
5. Check the timezone under **Settings > System > General**, then restart Home Assistant.

You can also upload your ETS project to the KNX panel, so that it shows names instead of addresses:

```
python -m pip install websockets
python ha_knx_upload.py <home-assistant-address> my_project.knxproj --check-only
python ha_knx_upload.py <home-assistant-address> my_project.knxproj
```

The script reads a long-lived access token from the `HA_TOKEN` environment variable. It connects over plain HTTP, so use it only on a network you trust, and delete the token afterwards. Without `--check-only`, it replaces the project already in the panel.

## 5. Rebuild it in ETS6

Import `ets/group_addresses.csv` under **Group Addresses > Import**, with semicolon as the separator. Then follow [CONFIGURATION.md](CONFIGURATION.md) for each device.

## Troubleshooting

| Message | What to do |
|---|---|
| `cannot reach http://127.0.0.1:8765/mcp` | Open XKNX Editor and turn on its MCP server |
| `already in slots [...]` | Use `--replace`, or remove the switch first |
| `no free key slots left` | All 20 slots are used. Remove a switch |
| `is another product` | That address is taken. Choose another one |
| `object N is not visible` | Another setting hides it. Check the template or `parameters` |
| `download failed` or `did not respond` | Check the bus and the router, then run `--program` again |
| A wireless switch doesn't react | Check its Id with `list`, press the pairing button on the coupler, then press the switch |

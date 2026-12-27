#!/usr/bin/env python3
"""
knx_device_integrate.py - add and configure a KNX device in the XKNX Editor project
from one JSON input file, without going through the steps by hand again.

It repeats the procedure used for the MDT BE-TAS86T.02 (device 0.1.5) in December 2026:
add the device, give it its individual address, copy the parameters from a template,
set the button texts, create the missing group addresses, link the objects, assign the
address on the bus, download, and watch the bus. It also writes the Home Assistant YAML.

Requirements
  * Python 3.8+ (standard library only)
  * XKNX Editor running with its MCP server on (default http://127.0.0.1:8765/mcp)
  * ebelong_rf_integrate.py in the same folder (its MCP client is reused)
  * For --program: the PC must reach the KNX IP router

Commands
  capture  <device> --out template.json
      Save a device's configuration as a template: the product, every parameter that
      differs from the default (in the editor's order) and every group-object link.
        python knx_device_integrate.py capture 0.1.5 --out templates/tas86_template.json

  apply  <input.json>  [--dry-run] [--program] [--watch 30]
      Do everything the input file asks for. Without --program only the project is edited
      (offline, undoable in the editor with Undo). With --program the script also writes
      the address (you press the device's programming button when asked) and downloads.
        python knx_device_integrate.py apply inputs/tas86_bedroom.json --dry-run
        python knx_device_integrate.py apply inputs/tas86_bedroom.json --program --watch 30

  ha  <input.json>
      Only write the Home Assistant YAML of the input file (no editor needed).

Input file (see inputs/tas86_bedroom.json):
  {
    "template": "templates/tas86_template.json",     optional: parameters copied first
    "device": {"address": "0.1.6", "name": "..."},   product taken from the template, or
                                                     give "product_ref_id" here
    "ranges": {"1": "Sensors", "1/0": "Temperature"}, main/middle groups to create if missing
    "group_addresses": [{"address": "1/0/1", "name": "...", "dpt": "9.001"}],
    "profile": "mdt_smart86",                        enables "buttons" (below)
    "buttons": {"1": {"text": "Lamp L", "switch": "2/0/1", "status": "2/1/1"}, ...},
    "parameters": [{"parameter_id": "...", "value": "..."}],   extra settings, set last
    "links": [{"object": 135, "ga": "1/0/1", "sending": true}],
    "use_template_links": false,                     true: also make the template's links
    "home_assistant": {...}                          see write_home_assistant()
  }

Lessons from the lab (2026-12)
  * BE-TAS86T: "Device selection" defaults to the Glass Push-button II Smart. It must be
    "Push-button Smart 86" (value 1) FIRST; the template has it as its first parameter.
  * BE-TAS86T buttons: Fn has the Toggle object 7*(n-1) and the Status object 7*(n-1)+1.
    Positions: F1 top left, F2 top right, F3/F4 middle, F5/F6 bottom.
  * LED "internal object" numbers are the Status objects: 1, 8, 15, 22, 29, 36.
  * A device bought second-hand may still hold an old program: it sends to unknown group
    addresses until the FULL download.
  * Time on the display comes from Home Assistant (expose datetime). Set the correct
    timezone in Home Assistant.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ebelong_rf_integrate import MCPClient, MCPError  # noqa: E402

DEFAULT_ENDPOINT = "http://127.0.0.1:8765/mcp"


def strip_ref(ref: str) -> str:
    """parameter ref id -> parameter id (resolved by the editor when the op runs)."""
    return re.sub(r"_R-\d+$", "", ref)


def app_prefix(param_id: str) -> str:
    return param_id.split("_")[0] + "_" + param_id.split("_")[1]  # M-0083_A-018A-31-EEE8


def find_device(mcp: MCPClient, address: str):
    for d in mcp.call("project_list_devices")["items"]:
        if d.get("individual_address") == address:
            return d
    return None


# --------------------------------------------------------------------------- capture
def capture(mcp: MCPClient, address: str, out: str):
    dev = mcp.call("project_get_device", device_address=address)
    params = mcp.call("project_list_parameters", device_address=address,
                      modified_only=True, compact=True)["items"]
    objs = mcp.call("project_list_com_objects", device_address=address,
                    linked_only=True, compact=True)["items"]
    links, gas = [], {}
    for o in objs:
        for ln in o["links"]:
            links.append({"object": o["number"], "name": o["name"], "ga": ln["address"],
                          "sending": bool(ln.get("is_sending"))})
            gas[ln["address"]] = None
    if gas:
        for g in mcp.call("project_list_group_addresses", group_addresses=list(gas),
                          compact=True)["items"]:
            gas[g["address"]] = {"address": g["address"], "name": g["name"],
                                 "dpt": g.get("datapoint_type")}
    tpl = {
        "captured_from": address, "captured_at": time.strftime("%Y-%m-%d %H:%M"),
        "device_name": dev["name"], "order_number": dev.get("order_number"),
        "product_ref_id": dev["product_ref_id"],
        "hardware2program_ref_id": dev.get("hardware2program_ref_id"),
        "parameters": [{"parameter_id": strip_ref(p["ref_id"]), "label": p["label"].strip(),
                        "value": p["value"], "value_label": p.get("value_label")}
                       for p in params],
        "links": links,
        "group_addresses": [v for v in gas.values() if v],
    }
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(tpl, fh, indent=2, ensure_ascii=False)
    print(f"template saved: {out}  ({len(tpl['parameters'])} parameters, "
          f"{len(links)} links)")


# --------------------------------------------------------------------------- apply
def load_input(path: str) -> tuple[dict, dict]:
    with open(path, encoding="utf-8") as fh:
        cfg = json.load(fh)
    tpl = {}
    if cfg.get("template"):
        tp = cfg["template"]
        if not os.path.isabs(tp):   # relative to the scripts folder
            tp = os.path.join(os.path.dirname(os.path.abspath(__file__)), tp)
        with open(tp, encoding="utf-8") as fh:
            tpl = json.load(fh)
    if "device" not in cfg or "address" not in cfg["device"]:
        sys.exit("input: 'device.address' is required")
    return cfg, tpl


def wanted_parameters(cfg: dict, tpl: dict) -> list[dict]:
    params = [{"parameter_id": p["parameter_id"], "value": p["value"],
               "label": p.get("label", "")} for p in tpl.get("parameters", [])]
    if cfg.get("profile") == "mdt_smart86" and cfg.get("buttons"):
        if not params:
            sys.exit("profile mdt_smart86 needs a template (for the application id)")
        app = app_prefix(params[0]["parameter_id"])
        for n, b in cfg["buttons"].items():
            if "text" in b:
                for suffix in ("P-1", "UP-104"):   # description and display text
                    pid = f"{app}_MD-1_M-{int(n)}_MI-1_{suffix}"
                    params = [p for p in params if p["parameter_id"] != pid]
                    params.append({"parameter_id": pid, "value": b["text"],
                                   "label": f"F{n} text"})
    for p in cfg.get("parameters", []):
        params = [q for q in params if q["parameter_id"] != p["parameter_id"]]
        params.append({"parameter_id": p["parameter_id"], "value": str(p["value"]),
                       "label": p.get("label", "")})
    return params


def wanted_links(cfg: dict, tpl: dict) -> list[dict]:
    links = []
    if cfg.get("use_template_links") or ("links" not in cfg and "buttons" not in cfg):
        links += [dict(l) for l in tpl.get("links", [])]
    if cfg.get("profile") == "mdt_smart86":
        for n, b in cfg.get("buttons", {}).items():
            base = 7 * (int(n) - 1)
            if b.get("switch"):
                links.append({"object": base, "ga": b["switch"], "sending": True})
            if b.get("status"):
                links.append({"object": base + 1, "ga": b["status"], "sending": False})
    links += cfg.get("links", [])
    return links


def wanted_gas(cfg: dict, tpl: dict, links: list[dict]) -> list[dict]:
    gas = {g["address"]: g for g in tpl.get("group_addresses", [])
           if any(l["ga"] == g["address"] for l in links)}
    for g in cfg.get("group_addresses", []):
        gas[g["address"]] = g
    return list(gas.values())


def ensure_ranges(mcp: MCPClient, cfg: dict, gas: list[dict], dry: bool):
    names = cfg.get("ranges", {})
    have = {r["address"]: r for r in mcp.call("project_list_group_ranges")["items"]}
    needed = set()
    for g in gas:
        a, b, _ = g["address"].split("/")
        needed.update({a, f"{a}/{b}"})
    for addr in sorted(needed, key=lambda s: (s.count("/"), [int(x) for x in s.split("/")])):
        if addr in have:
            continue
        name = names.get(addr, f"Group {addr}")
        print(f"  + group range {addr}  {name}")
        if dry:
            continue
        if "/" not in addr:
            r = mcp.call("project_create_group_range", number=int(addr), name=name)
        else:
            main = have.get(addr.split("/")[0])
            r = mcp.call("project_create_group_range", parent_id=main["id"],
                         number=int(addr.split("/")[1]), name=name)
        have[addr] = {"id": r["group_range_id"], "address": addr}


def ensure_gas(mcp: MCPClient, gas: list[dict], dry: bool):
    if not gas:
        return
    res = mcp.call("project_list_group_addresses",
                   group_addresses=[g["address"] for g in gas], compact=True)
    missing = set(res.get("not_found", []))
    ops = []
    for g in gas:
        if g["address"] in missing:
            print(f"  + GA {g['address']}  {g['name']}  ({g.get('dpt')})")
            p = {"address": g["address"], "name": g["name"]}
            if g.get("dpt"):
                p["dpt"] = g["dpt"]
            ops.append({"op": "create_group_address", "params": p})
    if ops and not dry:
        mcp.call("project_batch", operations=ops)


def ensure_device(mcp: MCPClient, cfg: dict, tpl: dict, dry: bool) -> tuple[dict | None, bool]:
    d = cfg["device"]
    dev = find_device(mcp, d["address"])
    if dev:
        print(f"device {d['address']} exists: {dev['name']}")
        info = mcp.call("project_get_device", device_address=d["address"])
        want = d.get("product_ref_id") or tpl.get("product_ref_id")
        if want and info["product_ref_id"] != want:
            sys.exit(f"device {d['address']} is another product ({info['order_number']}); "
                     f"choose a free address")
        return dev, not info.get("last_downloaded")
    product = d.get("product_ref_id") or tpl.get("product_ref_id")
    if not product:
        sys.exit("no product: give device.product_ref_id or a template")
    print(f"  + device {d['address']}  {d.get('name')}  ({product})")
    if dry:
        return None, True
    args = {"product_ref_id": product, "name": d.get("name")}
    h2p = d.get("hardware2program_ref_id") or tpl.get("hardware2program_ref_id")
    if h2p:
        args["hardware2program_ref_id"] = h2p
    new = mcp.call("project_add_device", **args)
    mcp.call("project_set_individual_address", node_id=new["node_id"], address=d["address"])
    return find_device(mcp, d["address"]), True


def current_values(mcp: MCPClient, address: str) -> dict:
    items = mcp.call("project_list_parameters", device_address=address,
                     compact=True)["items"]
    return {strip_ref(p["ref_id"]): p["value"] for p in items}


def apply_parameters(mcp: MCPClient, address: str, params: list[dict], dry: bool):
    if dry:
        for p in params:
            print(f"  = {p.get('label') or p['parameter_id']}: {p['value']}")
        return
    for attempt in range(1, 5):
        cur = current_values(mcp, address)
        todo = [p for p in params if cur.get(p["parameter_id"]) != p["value"]]
        if not todo:
            print(f"  parameters: all {len(params)} set")
            return
        ops = [{"op": "set_parameter", "params": {"device_address": address,
                                                   "parameter_id": p["parameter_id"],
                                                   "value": p["value"]}} for p in todo]
        try:
            mcp.call("project_batch", operations=ops)
        except MCPError:
            # one by one: a parameter shown only by an earlier one waits for the next pass
            for op, p in zip(ops, todo):
                try:
                    mcp.call("project_batch", operations=[op])
                except MCPError as exc:
                    if attempt == 4:
                        print(f"  ! {p.get('label') or p['parameter_id']}: {exc}")
    cur = current_values(mcp, address)
    left = [p for p in params if cur.get(p["parameter_id"]) != p["value"]]
    for p in left:
        print(f"  ! not set: {p.get('label') or p['parameter_id']} = {p['value']}")


def apply_links(mcp: MCPClient, address: str, links: list[dict], dry: bool):
    if dry:
        for l in links:
            print(f"  ~ object {l['object']} -> {l['ga']}{'  (sends)' if l.get('sending') else ''}")
        return
    objs = {o["number"]: o for o in mcp.call("project_list_com_objects",
                                              device_address=address, compact=True)["items"]}
    ops = []
    for l in links:
        o = objs.get(int(l["object"]))
        if not o:
            print(f"  ! object {l['object']} is not visible (check the parameters)")
            continue
        if any(x["address"] == l["ga"] for x in o["links"]):
            continue
        p = {"device_address": address, "com_object_ref_id": o["ref_id"],
             "group_address": l["ga"]}
        if l.get("sending"):
            p["is_sending"] = True
        ops.append({"op": "link_com_object", "params": p})
        print(f"  ~ {o['number']} {o['name']} -> {l['ga']}")
    if ops:
        mcp.call("project_batch", operations=ops)


def program(mcp: MCPClient, address: str, new: bool):
    st = mcp.call("connection_status")
    if not st.get("connected") and st.get("state") != "connected":
        print("connecting to the KNX router ...")
        mcp.call("connection_connect", timeout=20)
    if new:
        input(f"\n>>> Press the PROGRAMMING BUTTON on the device {address}, then Enter ... ")
        print("writing the individual address (waiting up to 3 min) ...")
        mcp.call("connection_assign_individual_address", device_address=address, timeout=180)
        scope = "FULL"
    else:
        scope = "PARTIAL"
    for attempt in range(1, 4):
        try:
            print(f"download {scope} (attempt {attempt}) ...")
            r = mcp.call("connection_program_device", device_address=address, scope=scope,
                         timeout=600)
            print(f"  done: {r}")
            return
        except MCPError as exc:
            print(f"  failed: {exc}")
            time.sleep(5)
    sys.exit("download failed 3 times; check the bus connection and retry")


def watch(mcp: MCPClient, address: str, gas: set[str], seconds: int):
    print(f"\nwatching the bus for {seconds} s: press the buttons now")
    seen = {json.dumps(t, sort_keys=True) for t in mcp.call("monitor_telegrams", limit=200)["items"]}
    end = time.time() + seconds
    while time.time() < end:
        time.sleep(2)
        for t in mcp.call("monitor_telegrams", limit=200)["items"]:
            k = json.dumps(t, sort_keys=True)
            if k in seen:
                continue
            seen.add(k)
            if t["source"] == address or t["destination"] in gas:
                print(f"  {t['timestamp'][11:19]}  {t['source']:>8} -> {t['destination']:<7}"
                      f" {t['service']:<8} {t['payload']}")


# --------------------------------------------------------------------------- Home Assistant
def write_home_assistant(cfg: dict, input_path: str):
    """home_assistant: {
         "lights":  [{"name": "...", "address": "0/0/1", "state_address": "0/1/0"}],
         "sensors": [{"name": "...", "state_address": "1/0/1", "type": "temperature"}],
         "expose":  [{"type": "datetime", "address": "2/2/0"},
                     {"type": "binary", "entity_id": "light.x", "address": "2/1/0"}],
         "automations": [{"id": "...", "alias": "...", "ga": "2/0/0", "entity_id": "light.x"}]
       }"""
    ha = cfg.get("home_assistant")
    if not ha:
        return
    base = os.path.splitext(os.path.basename(input_path))[0]
    outdir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "home_assistant",
                          "generated")
    os.makedirs(outdir, exist_ok=True)
    lines = [f"# generated by knx_device_integrate.py from {base}.json",
             "# add these entries under the same keys in /config/knx.yaml", ""]
    if ha.get("lights"):
        lines.append("light:")
        for l in ha["lights"]:
            lines += [f"  - name: \"{l['name']}\"", f"    address: \"{l['address']}\""]
            if l.get("state_address"):
                lines.append(f"    state_address: \"{l['state_address']}\"")
    if ha.get("sensors"):
        lines.append("sensor:")
        for s in ha["sensors"]:
            lines += [f"  - name: \"{s['name']}\"", f"    state_address: \"{s['state_address']}\"",
                      f"    type: {s.get('type', 'temperature')}", "    sync_state: true"]
    if ha.get("expose"):
        lines.append("expose:")
        for e in ha["expose"]:
            lines += [f"  - type: {e['type']}", f"    address: \"{e['address']}\""]
            if e.get("entity_id"):
                lines.append(f"    entity_id: {e['entity_id']}")
    knx_path = os.path.join(outdir, f"{base}_knx.yaml")
    with open(knx_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    print(f"Home Assistant knx.yaml entries: {os.path.abspath(knx_path)}")
    if ha.get("automations"):
        al = [f"# generated by knx_device_integrate.py from {base}.json",
              "# append to /config/automations.yaml, then reload automations", ""]
        for a in ha["automations"]:
            al += [f"- id: {a['id']}", f"  alias: \"{a['alias']}\"",
                   "  mode: queued", "  trigger:", "    - platform: knx.telegram",
                   f"      destination: \"{a['ga']}\"", "      group_value_read: false",
                   "      group_value_response: false", "  action:",
                   "    - service: \"{{ 'light.turn_on' if trigger.payload == 1 else 'light.turn_off' }}\"",
                   "      target:", f"        entity_id: {a['entity_id']}", ""]
        ap = os.path.join(outdir, f"{base}_automations.yaml")
        with open(ap, "w", encoding="utf-8") as fh:
            fh.write("\n".join(al))
        print(f"Home Assistant automations:       {os.path.abspath(ap)}")


def apply(mcp: MCPClient, path: str, dry: bool, do_program: bool, watch_s: int):
    cfg, tpl = load_input(path)
    addr = cfg["device"]["address"]
    params = wanted_parameters(cfg, tpl)
    links = wanted_links(cfg, tpl)
    gas = wanted_gas(cfg, tpl, links)
    print(f"== {'DRY RUN: ' if dry else ''}{addr} {cfg['device'].get('name', '')}")
    print("-- device"); dev, new = ensure_device(mcp, cfg, tpl, dry)
    print("-- group addresses"); ensure_ranges(mcp, cfg, gas, dry); ensure_gas(mcp, gas, dry)
    print("-- parameters"); apply_parameters(mcp, addr, params, dry)
    print("-- links"); apply_links(mcp, addr, links, dry)
    write_home_assistant(cfg, path)
    if dry:
        print("\ndry run: nothing was changed")
        return
    if do_program:
        program(mcp, addr, new)
        if watch_s:
            watch(mcp, addr, {l["ga"] for l in links}, watch_s)
    else:
        print("\nproject edited. Run again with --program to download it to the device.")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--endpoint", default=DEFAULT_ENDPOINT)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("capture"); c.add_argument("device"); c.add_argument("--out", required=True)
    a = sub.add_parser("apply"); a.add_argument("input")
    a.add_argument("--dry-run", action="store_true"); a.add_argument("--program", action="store_true")
    a.add_argument("--watch", type=int, default=0)
    h = sub.add_parser("ha"); h.add_argument("input")
    args = ap.parse_args()
    if args.cmd == "ha":
        cfg, _ = load_input(args.input)
        write_home_assistant(cfg, args.input)
        return
    mcp = MCPClient(args.endpoint, token=os.environ.get("XKNX_MCP_TOKEN"))
    mcp.initialize()
    if args.cmd == "capture":
        capture(mcp, args.device, args.out)
    else:
        apply(mcp, args.input, args.dry_run, args.program, args.watch)


if __name__ == "__main__":
    try:
        main()
    except MCPError as exc:
        sys.exit(f"error: {exc}")

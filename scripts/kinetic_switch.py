#!/usr/bin/env python3
"""
kinetic_switch.py - add, list or remove wireless kinetic switches on the ebelong RF-KNX
Coupler (ERC21-KNX, device 0.1.4) through XKNX Editor, from just the switch's number and
what each button should switch. Free key slots, key values and key order are worked out
for you (the lessons of December 2026 are built in).

Requirements: XKNX Editor open with its MCP server on; ebelong_rf_integrate.py and
kinetic_targets.json in the same folder. --program needs the PC on the lab network.

Usage
  python kinetic_switch.py list
  python kinetic_switch.py add                       (asks the questions)
  python kinetic_switch.py add 5E6F0B0202 --button1 A1 --button2 B1 --dry-run
  python kinetic_switch.py add 5E6F0B0202 --button1 A1 --button2 B1 --program --watch 30
  python kinetic_switch.py add 5E6F0B0202 --button1 0/0/5 --status1 0/1/4      (raw GAs)
  python kinetic_switch.py add 5E6F0B0202 --button1 A1 --button2 B1 --replace  (Id exists)
  python kinetic_switch.py remove 5E6F0B0202 --program

  Targets: a name from kinetic_targets.json (A1, B1, A2, B2, ...; add your own there) or a
  switching group address. With a name, the status address comes from the file too.
  A one-button switch: give only --button1.

The coupler knows a switch by the Id in its parameters, so the download is what pairs it.
In December 2026 the pairing button on the coupler was also pressed before adding a new
switch; do the same if a new switch does not react after the download.

Rules it follows (found on the lab coupler, firmware 0.1)
  * Both buttons of a switch send the same Switch Id.
  * Button 2 is matched by its key value (2). Button 1 is not: its press goes to the LAST
    slot with that Id. So button 2 gets the lower free slot, button 1 the higher one, and
    no other slot with that Id may come after it.
  * The coupler is slow: downloads are retried, then a FULL download is tried.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ebelong_rf_integrate as rf  # noqa: E402

COUPLER = "0.1.4"
TARGETS_FILE = os.path.join(HERE, "kinetic_targets.json")
GA_RE = re.compile(r"^\d{1,2}/\d/\d{1,3}$")


def load_targets() -> dict:
    if not os.path.exists(TARGETS_FILE):
        return {}
    with open(TARGETS_FILE, encoding="utf-8") as fh:
        return {k.upper(): v for k, v in json.load(fh)["targets"].items()}


def resolve(target: str | None, status: str | None, targets: dict) -> tuple[str, str | None, str] | None:
    """-> (switch_ga, status_ga, label)"""
    if not target:
        return None
    t = targets.get(target.strip().upper())
    if t:
        return t["switch"], status or t.get("status"), f"{target.upper()} ({t.get('name', '')})"
    if GA_RE.match(target.strip()):
        return target.strip(), status, target.strip()
    sys.exit(f"unknown target '{target}': use a name from kinetic_targets.json "
             f"({', '.join(targets) or 'none'}) or a group address like 0/0/1")


def read_slots(mcp: rf.MCPClient, addr: str) -> dict[int, dict]:
    params = {p["ref_id"]: p for p in mcp.call("project_list_parameters", device_address=addr,
                                               search="key", compact=True)["items"]}
    links = mcp.call("project_list_com_objects", device_address=addr, linked_only=True,
                     compact=True)["items"]
    slots = {}
    for s in range(1, 21):
        en = params.get(rf.pref(rf.ENABLE[s]))
        if not en or en.get("value") != "1":
            continue
        gas = {}
        for o in links:
            if o["name"].startswith(f"key{s} "):
                role = "status" if o["name"].rstrip().endswith("status") else "switch"
                gas[role] = [l["address"] for l in o["links"]]
        slots[s] = {"id": params.get(rf.pref(rf.SWITCH_ID[s]), {}).get("value", ""),
                    "kv": params.get(rf.pref(rf.KEY_VALUE[s]), {}).get("value", ""),
                    "gas": gas}
    return slots


def print_slots(slots: dict[int, dict], targets: dict):
    by_ga = {v["switch"]: k for k, v in targets.items()}
    if not slots:
        print("  no switches configured")
        return
    by_id: dict[str, list[int]] = {}
    for s, v in sorted(slots.items()):
        by_id.setdefault(v["id"], []).append(s)
    for sid, ss in by_id.items():
        print(f"  switch {sid}")
        for s in ss:
            v = slots[s]
            btn = "button 2" if v["kv"] == "2" else "button 1" if s == ss[-1] else f"KV {v['kv']}"
            sw = ", ".join(v["gas"].get("switch", [])) or "-"
            name = by_ga.get(sw, "")
            print(f"    slot {s:2}  {btn:<9} -> {sw:<7} {name:<4} status "
                  f"{', '.join(v['gas'].get('status', [])) or '-'}")


def ask(prompt: str) -> str:
    return input(prompt).strip()


def do_add(mcp, args, targets):
    sid = args.switch_id or ask("Switch number (Id printed on the switch, e.g. 3C4D0B0202): ")
    sid = sid.strip().upper()
    if not re.fullmatch(r"[0-9A-F]{1,10}", sid):
        sys.exit(f"'{sid}' does not look like a switch Id (hex, up to 10 characters)")
    b1, b2 = args.button1, args.button2
    if not b1 and not b2:
        print("Targets: " + ", ".join(k + "=" + v["switch"] for k, v in targets.items()))
        b1 = ask("Button 1 switches (name or GA): ")
        b2 = ask("Button 2 switches (name or GA, Enter = one-button switch): ") or None
    t1 = resolve(b1, args.status1, targets)
    t2 = resolve(b2, args.status2, targets)
    if not t1:
        sys.exit("--button1 is required")

    slots = read_slots(mcp, COUPLER)
    mine = sorted(s for s, v in slots.items() if v["id"].upper() == sid)
    if mine and not args.replace:
        sys.exit(f"switch {sid} is already in slots {mine}. Use --replace to reconfigure it.")
    used = set(slots) - set(mine)
    need = 2 if t2 else 1
    free = [s for s in range(1, 21) if s not in used]
    # replacing: reuse its slots when they still fit, else take the lowest free ones
    chosen = sorted(mine)[:need] if len(mine) >= need else free[:need]
    if len(chosen) < need:
        sys.exit("the coupler has no free key slots left (20 used)")
    if any(s > chosen[-1] for s in used if slots[s]["id"].upper() == sid):
        sys.exit("internal: a slot with this Id would come after the button-1 slot")

    keys = []
    if t2:
        keys.append({"slot": chosen[0], "switch_id": sid, "key_value": 2, "mode": "toggle",
                     "switch_ga": t2[0], "status_ga": t2[1], "note": f"button 2 -> {t2[2]}"})
    keys.append({"slot": chosen[-1], "switch_id": sid, "key_value": 1, "mode": "toggle",
                 "switch_ga": t1[0], "status_ga": t1[1],
                 "note": f"button 1 -> {t1[2]} (fallback slot: keep it last)"})
    for k in keys:
        if not k["status_ga"]:
            del k["status_ga"]
    extra = [s for s in mine if s not in chosen]

    print(f"\nPlan for switch {sid} on coupler {COUPLER}:")
    for k in keys:
        print(f"  slot {k['slot']:2}  KV {k['key_value']}  {k['note']:<40} switch {k['switch_ga']}"
              f"  status {k.get('status_ga', '-')}")
    for s in extra:
        print(f"  slot {s:2}  (old slot of this switch) -> cleared and disabled")

    cfg = {"coupler": COUPLER, "keys": keys}
    os.makedirs(os.path.join(HERE, "inputs"), exist_ok=True)
    rec = os.path.join(HERE, "inputs", f"kinetic_{sid}.json")
    if args.dry_run:
        print("\ndry run: nothing was changed")
        return
    with open(rec, "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, indent=2)

    print("\nEditing the project (undoable in the editor):")
    if extra:
        keep = [{"slot": s} for s in slots if s not in extra]
        for i, ops in enumerate(rf.disable_ops(mcp, {"coupler": COUPLER,
                                                     "keys": keep + keys}), 1):
            rf.run_batch(mcp, ops, f"clear old slot #{i}")
    phase1, _ = rf.plan(mcp, cfg)
    rf.run_batch(mcp, phase1, "enable slots")
    rf.run_batch(mcp, rf.build_phase2(mcp, cfg), "values and links")
    print_slots(read_slots(mcp, COUPLER), targets)
    print(f"saved as {rec}")
    finish(mcp, args, {k["switch_ga"] for k in keys})


def do_remove(mcp, args, targets):
    sid = args.switch_id.strip().upper()
    slots = read_slots(mcp, COUPLER)
    mine = [s for s, v in slots.items() if v["id"].upper() == sid]
    if not mine:
        sys.exit(f"switch {sid} is not configured")
    print(f"switch {sid}: clearing and disabling slots {mine}")
    if args.dry_run:
        print("dry run: nothing was changed")
        return
    keep = [{"slot": s} for s in slots if s not in mine]
    for i, ops in enumerate(rf.disable_ops(mcp, {"coupler": COUPLER, "keys": keep}), 1):
        rf.run_batch(mcp, ops, f"clear slot #{i}")
    print_slots(read_slots(mcp, COUPLER), targets)
    finish(mcp, args, set())


def finish(mcp, args, gas: set[str]):
    if not args.program:
        print("\nProject updated. Run the same command with --program to download it.")
        return
    st = mcp.call("connection_status")
    if not st.get("connected") and st.get("state") != "connected":
        print("connecting to the KNX router ...")
        mcp.call("connection_connect", timeout=20)
    print("Programming the coupler (real bus):")
    rf.program(mcp, COUPLER)
    if args.watch and gas:
        rf.watch(mcp, COUPLER, args.watch, gas)


def main():
    ap = argparse.ArgumentParser(description="Kinetic switches on the ebelong RF coupler")
    ap.add_argument("--endpoint", default=rf.DEFAULT_ENDPOINT)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    a = sub.add_parser("add")
    a.add_argument("switch_id", nargs="?")
    a.add_argument("--button1"); a.add_argument("--button2")
    a.add_argument("--status1"); a.add_argument("--status2")
    a.add_argument("--replace", action="store_true")
    r = sub.add_parser("remove"); r.add_argument("switch_id")
    for p in (a, r):
        p.add_argument("--dry-run", action="store_true")
        p.add_argument("--program", action="store_true")
        p.add_argument("--watch", type=int, default=0)
    args = ap.parse_args()

    targets = load_targets()
    mcp = rf.MCPClient(args.endpoint, os.environ.get("XKNX_MCP_TOKEN"))
    mcp.initialize()
    rf.check_coupler(mcp, COUPLER)
    if args.cmd == "list":
        print(f"Coupler {COUPLER}:")
        print_slots(read_slots(mcp, COUPLER), targets)
    elif args.cmd == "add":
        do_add(mcp, args, targets)
    else:
        do_remove(mcp, args, targets)


if __name__ == "__main__":
    try:
        main()
    except rf.MCPError as exc:
        sys.exit(f"ERROR: {exc}")
    except KeyboardInterrupt:
        sys.exit("\ncancelled")

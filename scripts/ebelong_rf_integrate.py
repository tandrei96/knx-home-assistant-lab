#!/usr/bin/env python3
"""
ebelong_rf_integrate.py - configure an ebelong RF-KNX Coupler (ERC21-KNX) through
the XKNX Editor's MCP server, so wireless kinetic switches switch KNX group addresses.

Requirements
  * Python 3.8+ (standard library only)
  * XKNX Editor running with its MCP server on (Settings > AI/MCP),
    default endpoint http://127.0.0.1:8765/mcp
  * The project open in the editor, with the coupler already added
    (product "RF-KNX Coupler" by ebelong, manufacturer M-02ED) and its
    individual address set. For a brand-new coupler, commission it first
    (address + FULL download) in the editor.

Usage
  python ebelong_rf_integrate.py config.json --show       # read-only: current key setup
  python ebelong_rf_integrate.py config.json --dry-run    # print the planned edits only
  python ebelong_rf_integrate.py config.json              # edit the project (offline, undoable)
  python ebelong_rf_integrate.py config.json --program    # edit + download to the coupler
  python ebelong_rf_integrate.py config.json --program --watch 30
                                                          # ... then watch the bus 30 s

Config file (JSON) - see inputs/rf_coupler_example.json:
  {
    "coupler": "0.1.4",
    "keys": [
      {"slot": 1, "switch_id": "1A2B0B0202", "key_value": 2, "mode": "toggle",
       "switch_ga": "0/0/2", "status_ga": "0/1/1", "note": "button 2 -> relay B1"},
      ...
    ],
    "disable_other_slots": false
  }
  mode: "toggle" | "on" | "off"     status_ga: optional (keeps toggle in step)

Lessons learned on this coupler (firmware 0.1, 2026-12-19)
  1. Both buttons of a 2-button kinetic switch send the SAME Switch Id.
  2. The coupler matches the Key Value exactly only for some buttons; a press
     whose key value matches no slot falls back to the LAST slot with that Id.
     => Put the button with the known/exact key value in the earlier slot and
        the "fallback" button in the LAST slot with that Id. Never add another
        slot with the same Id after it.
     Example config: slot 1 = Id 1A2B0B0202 / KV 2 (button 2), slot 2 = Id
     1A2B0B0202 / KV 1 (button 1).
  3. The coupler is slow on the bus: downloads sometimes fail ("did not respond",
     "management connection closed"). The script retries, and falls back to a
     FULL download if partial ones keep failing.
  4. If the coupler stops sending after a download, a FULL download restores it.
  5. Clear Switch Id / Key Value before disabling a slot, because hidden values
     are still downloaded. The script does this for disable_other_slots.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request

DEFAULT_ENDPOINT = "http://127.0.0.1:8765/mcp"
APP = "M-02ED_A-0001-01-964A"          # ebelong RF-KNX Coupler application
MANUFACTURER_PREFIX = "M-02ED"

# Parameter numbers per key slot, read from the application (they are irregular).
ENABLE = {1: 107, 2: 114, 3: 121, 4: 128, 5: 42, 6: 51, 7: 65, 8: 74, 9: 189, 10: 198,
          11: 207, 12: 216, 13: 391, 14: 400, 15: 409, 16: 418, 17: 427, 18: 436,
          19: 445, 20: 454}
SWITCH_ID = {1: 138, 2: 140, 3: 142, 4: 144, 5: 49, 6: 63, 7: 72, 8: 187, 9: 196, 10: 205,
             11: 214, 12: 223, 13: 398, 14: 407, 15: 416, 16: 425, 17: 434, 18: 443,
             19: 452, 20: 461}
KEY_VALUE = {1: 139, 2: 141, 3: 143, 4: 145, 5: 50, 6: 64, 7: 73, 8: 188, 9: 197, 10: 206,
             11: 215, 12: 224, 13: 399, 14: 408, 15: 417, 16: 426, 17: 435, 18: 444,
             19: 453, 20: 462}
MODE_LABEL = {"toggle": "Toggle", "on": "Always On", "off": "Always Off"}


def pid(num: int) -> str:
    """parameter_id (resolved to the live ref when the batch op runs)."""
    return f"{APP}_UP-{num}"


def pref(num: int) -> str:
    return f"{APP}_UP-{num}_R-{num}"


# --------------------------------------------------------------------------- MCP client
class MCPError(RuntimeError):
    pass


class MCPClient:
    """Minimal MCP (streamable HTTP) client: initialize, then tools/call."""

    def __init__(self, endpoint: str, token: str | None = None, timeout: float = 900):
        self.endpoint = endpoint
        self.token = token
        self.timeout = timeout
        self.session_id: str | None = None
        self._id = 0

    def _post(self, payload: dict, expect_reply: bool = True):
        headers = {"Content-Type": "application/json",
                   "Accept": "application/json, text/event-stream"}
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        req = urllib.request.Request(self.endpoint, data=json.dumps(payload).encode(),
                                     headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                sid = resp.headers.get("Mcp-Session-Id")
                if sid:
                    self.session_id = sid
                body = resp.read().decode("utf-8", "replace")
                ctype = resp.headers.get("Content-Type", "")
        except urllib.error.URLError as exc:
            raise MCPError(f"cannot reach {self.endpoint}: {exc}. Is XKNX Editor running "
                           f"with its MCP server on?") from exc
        if not expect_reply or not body.strip():
            return None
        if "text/event-stream" in ctype:
            msg = None
            for line in body.splitlines():
                if line.startswith("data:"):
                    data = line[5:].strip()
                    if data:
                        cand = json.loads(data)
                        if cand.get("id") == payload.get("id"):
                            msg = cand
            if msg is None:
                raise MCPError("no reply in event stream")
            return msg
        return json.loads(body)

    def initialize(self):
        self._id += 1
        reply = self._post({"jsonrpc": "2.0", "id": self._id, "method": "initialize",
                            "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                                       "clientInfo": {"name": "ebelong-rf-integrate",
                                                      "version": "1.0"}}})
        if "error" in reply:
            raise MCPError(f"initialize failed: {reply['error']}")
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized"},
                   expect_reply=False)

    def call(self, tool: str, **args):
        self._id += 1
        reply = self._post({"jsonrpc": "2.0", "id": self._id, "method": "tools/call",
                            "params": {"name": tool, "arguments": args}})
        if "error" in reply:
            raise MCPError(f"{tool}: {reply['error'].get('message', reply['error'])}")
        result = reply["result"]
        text = "".join(c.get("text", "") for c in result.get("content", [])
                       if c.get("type") == "text")
        if result.get("isError"):
            raise MCPError(f"{tool}: {text}")
        if result.get("structuredContent") is not None:
            return result["structuredContent"]
        try:
            return json.loads(text)
        except (ValueError, TypeError):
            return text


# --------------------------------------------------------------------------- helpers
def load_config(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        cfg = json.load(fh)
    if "coupler" not in cfg or not cfg.get("keys"):
        sys.exit("config needs 'coupler' (individual address) and a non-empty 'keys' list")
    seen = set()
    for k in cfg["keys"]:
        slot = k.get("slot")
        if slot not in ENABLE:
            sys.exit(f"slot must be 1..20, got {slot!r}")
        if slot in seen:
            sys.exit(f"slot {slot} is listed twice")
        seen.add(slot)
        sid = str(k.get("switch_id", ""))
        if not sid or len(sid) > 10:
            sys.exit(f"slot {slot}: switch_id must be 1..10 characters")
        kv = k.get("key_value", 0)
        if not isinstance(kv, int) or not 0 <= kv <= 255:
            sys.exit(f"slot {slot}: key_value must be an integer 0..255")
        if k.get("mode", "toggle") not in MODE_LABEL:
            sys.exit(f"slot {slot}: mode must be one of {list(MODE_LABEL)}")
        if not k.get("switch_ga"):
            sys.exit(f"slot {slot}: switch_ga is required")
    return cfg


def warn_shared_ids(keys: list[dict]):
    by_id: dict[str, list[dict]] = {}
    for k in keys:
        by_id.setdefault(str(k["switch_id"]), []).append(k)
    for sid, group in by_id.items():
        if len(group) > 1:
            group = sorted(group, key=lambda k: k["slot"])
            last = group[-1]
            print(f"NOTE: {len(group)} slots share Switch Id {sid} "
                  f"(slots {[k['slot'] for k in group]}). A press whose key value matches "
                  f"no slot lands on the LAST one: slot {last['slot']} -> {last['switch_ga']}. "
                  f"Put the button with the unknown key value there.")


def check_coupler(mcp: MCPClient, address: str) -> dict:
    dev = mcp.call("project_get_device", device_address=address)
    ref = dev.get("product_ref_id") or ""
    if not ref.startswith(MANUFACTURER_PREFIX):
        sys.exit(f"{address} is '{dev.get('product_name')}' ({ref}), not an ebelong "
                 f"RF-KNX Coupler")
    return dev


def control_type_ref(mcp: MCPClient, address: str, slot: int) -> tuple[str, dict]:
    """The slot's 'Control Type' that offers Always On/Always Off/Toggle (there are two
    parameters with that label; the other one is dev/scene)."""
    hits = mcp.call("project_list_parameters", device_address=address,
                    search=f"key{slot} Control Type", compact=True)["items"]
    for item in hits:
        if not item["label"].strip().startswith(f"key{slot} "):
            continue
        p = mcp.call("project_get_parameter", device_address=address,
                     parameter_ref_id=item["ref_id"])
        choices = {c["label"]: c["value"] for c in p["widget"].get("choices", [])}
        if "Toggle" in choices:
            return item["ref_id"], choices
    raise MCPError(f"slot {slot}: no 'Control Type' with Toggle found (is the slot enabled?)")


def slot_objects(mcp: MCPClient, address: str, slot: int) -> dict[str, dict]:
    items = mcp.call("project_list_com_objects", device_address=address,
                     search=f"key{slot}")["items"]
    out = {}
    for o in items:
        name = o["name"]
        if not name.startswith(f"key{slot} "):
            continue                       # skip key10..key19 when slot is 1, etc.
        if name.rstrip().endswith("switch status"):
            out["status"] = o
        elif name.rstrip().endswith("switch"):
            out["switch"] = o
    if "switch" not in out:
        raise MCPError(f"slot {slot}: 'key{slot} switch' object not found")
    return out


def show(mcp: MCPClient, address: str):
    params = mcp.call("project_list_parameters", device_address=address, search="key",
                      compact=True)["items"]
    vals = {p["ref_id"]: p for p in params}
    links = mcp.call("project_list_com_objects", device_address=address,
                     linked_only=True, compact=True)["items"]
    print(f"Coupler {address}: enabled key slots")
    any_on = False
    for slot in range(1, 21):
        en = vals.get(pref(ENABLE[slot]))
        if not en or en.get("value") != "1":
            continue
        any_on = True
        sid = vals.get(pref(SWITCH_ID[slot]), {}).get("value", "?")
        kv = vals.get(pref(KEY_VALUE[slot]), {}).get("value", "?")
        objs = [o for o in links if o["name"].startswith(f"key{slot} ")]
        ga = ", ".join(f"{o['name'].split('·')[-1].strip()}={l['address']}"
                       for o in objs for l in o["links"]) or "no links"
        print(f"  slot {slot:2}: Id {sid:<10}  KV {kv:<3}  {ga}")
    if not any_on:
        print("  (none)")


def plan(mcp: MCPClient, cfg: dict) -> tuple[list[dict], list[dict]]:
    """Phase 1 (enable slots) and phase 2 (values + links) operations."""
    addr = cfg["coupler"]
    wanted = {k["slot"] for k in cfg["keys"]}
    phase1 = [{"op": "set_parameter", "params": {"device_address": addr,
                                                 "parameter_id": pid(ENABLE[s]),
                                                 "value": "1"}} for s in sorted(wanted)]
    phase2: list[dict] = []
    return phase1, phase2


def build_phase2(mcp: MCPClient, cfg: dict) -> list[dict]:
    addr = cfg["coupler"]
    ops: list[dict] = []
    for k in sorted(cfg["keys"], key=lambda k: k["slot"]):
        slot = k["slot"]
        ct_ref, choices = control_type_ref(mcp, addr, slot)
        ops.append({"op": "set_parameter", "params": {
            "device_address": addr, "parameter_ref_id": ct_ref,
            "value": str(choices[MODE_LABEL[k.get('mode', 'toggle')]])}})
        ops.append({"op": "set_parameter", "params": {
            "device_address": addr, "parameter_id": pid(SWITCH_ID[slot]),
            "value": str(k["switch_id"])}})
        ops.append({"op": "set_parameter", "params": {
            "device_address": addr, "parameter_id": pid(KEY_VALUE[slot]),
            "value": str(k.get("key_value", 0))}})
        objs = slot_objects(mcp, addr, slot)
        if k.get("status_ga") and "status" not in objs:
            raise MCPError(f"slot {slot}: no status object to link")
        wanted_links = {"switch": k["switch_ga"], "status": k.get("status_ga")}
        for role, ga in wanted_links.items():
            obj = objs.get(role)
            if obj is None:
                continue
            current = obj.get("links", [])
            # Only touch links that differ: relinking an identical link would mark the
            # coupler's group communication as pending download for nothing.
            for link in current:
                if link["address"] != ga:
                    ops.append({"op": "unlink_com_object",
                                "params": {"assignment_id": link["assignment_id"]}})
            if ga and not any(l["address"] == ga for l in current):
                params = {"device_address": addr, "com_object_ref_id": obj["ref_id"],
                          "group_address": ga}
                if role == "switch":
                    params["is_sending"] = True
                ops.append({"op": "link_com_object", "params": params})
    return ops


def disable_ops(mcp: MCPClient, cfg: dict) -> list[list[dict]]:
    """For slots not in the config that are enabled: unlink, clear Id/KV, disable."""
    addr = cfg["coupler"]
    wanted = {k["slot"] for k in cfg["keys"]}
    params = {p["ref_id"]: p for p in mcp.call("project_list_parameters",
                                                 device_address=addr, search="enable",
                                                 compact=True)["items"]}
    batches = []
    for slot in range(1, 21):
        if slot in wanted:
            continue
        en = params.get(pref(ENABLE[slot]))
        if not en or en.get("value") != "1":
            continue
        ops = []
        try:
            objs = slot_objects(mcp, addr, slot)
            for o in objs.values():
                for link in o.get("links", []):
                    ops.append({"op": "unlink_com_object",
                                "params": {"assignment_id": link["assignment_id"]}})
        except MCPError:
            pass
        ops += [
            {"op": "set_parameter", "params": {"device_address": addr,
                                               "parameter_id": pid(SWITCH_ID[slot]),
                                               "value": ""}},
            {"op": "set_parameter", "params": {"device_address": addr,
                                               "parameter_id": pid(KEY_VALUE[slot]),
                                               "value": "0"}},
            {"op": "set_parameter", "params": {"device_address": addr,
                                               "parameter_id": pid(ENABLE[slot]),
                                               "value": "0"}},
        ]
        batches.append(ops)
    return batches


def run_batch(mcp: MCPClient, ops: list[dict], label: str):
    if not ops:
        return
    res = mcp.call("project_batch", operations=ops)
    if not res.get("applied") or res.get("rolled_back"):
        errs = [r for r in res.get("results", []) if r.get("status") == "error"]
        raise MCPError(f"{label}: batch rolled back: {errs}")
    print(f"  {label}: {res.get('ok')} edit(s) applied")


def program(mcp: MCPClient, address: str, retries: int = 3):
    scope = "PARAMETERS_AND_GROUP_COMMUNICATION"
    for attempt in range(1, retries + 1):
        try:
            print(f"  download ({scope}) attempt {attempt}/{retries} ...")
            mcp.call("connection_program_device", device_address=address, scope=scope,
                     timeout=280)
            print("  download finished")
            return
        except MCPError as exc:
            print(f"  failed: {exc}")
            time.sleep(5)
    print("  partial downloads keep failing: trying a FULL download")
    for attempt in range(1, retries + 1):
        try:
            mcp.call("connection_program_device", device_address=address, scope="FULL",
                     timeout=280)
            print("  FULL download finished")
            return
        except MCPError as exc:
            print(f"  FULL attempt {attempt} failed: {exc}")
            time.sleep(5)
    raise MCPError("could not download the coupler; check power/bus and retry")


def watch(mcp: MCPClient, address: str, seconds: int, gas: set[str]):
    print(f"Press the wireless buttons now - watching the bus for {seconds} s ...")
    start = mcp.call("monitor_telegrams", limit=1)["items"]
    since = start[-1]["timestamp"] if start else ""
    end = time.time() + seconds
    seen = set()
    while time.time() < end:
        time.sleep(2)
        for t in mcp.call("monitor_telegrams", limit=50)["items"]:
            key = (t["timestamp"], t["source"], t["destination"])
            if t["timestamp"] <= since or key in seen:
                continue
            seen.add(key)
            mark = "<- coupler" if t["source"] == address else ""
            print(f"  {t['timestamp'][11:23]}  {t['source']:>8} -> {t['destination']:<7} "
                  f"{t['service']:<8} {t.get('payload') or ''} {mark}")
    hit = {d for (_, s, d) in seen if s == address}
    for ga in sorted(gas):
        print(f"  {ga}: {'OK, coupler sent on it' if ga in hit else 'NOTHING from coupler'}")


# --------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("config", help="JSON config file")
    ap.add_argument("--endpoint", default=DEFAULT_ENDPOINT)
    ap.add_argument("--token", help="MCP bearer token, if set in the editor")
    ap.add_argument("--show", action="store_true", help="only print the current setup")
    ap.add_argument("--dry-run", action="store_true", help="print planned edits only")
    ap.add_argument("--program", action="store_true",
                    help="download to the coupler afterwards (writes to the real bus)")
    ap.add_argument("--watch", type=int, default=0, metavar="SECONDS",
                    help="after programming, watch the bus for telegrams from the coupler")
    args = ap.parse_args()

    cfg = load_config(args.config)
    mcp = MCPClient(args.endpoint, args.token)
    mcp.initialize()
    addr = cfg["coupler"]
    dev = check_coupler(mcp, addr)
    print(f"Coupler: {addr}  {dev.get('name') or ''}  ({dev.get('product_name')})")

    if args.show:
        show(mcp, addr)
        return

    warn_shared_ids(cfg["keys"])
    phase1, _ = plan(mcp, cfg)

    if args.dry_run:
        print("Planned edits (dry run, nothing changed):")
        for op in phase1:
            print("  ", json.dumps(op))
        print("   + per slot: Control Type, Switch Id, Key Value, unlink old links, "
              "link switch_ga (sending) and status_ga")
        for k in sorted(cfg["keys"], key=lambda k: k["slot"]):
            print(f"     slot {k['slot']}: Id {k['switch_id']} KV {k.get('key_value', 0)} "
                  f"{k.get('mode', 'toggle')} -> {k['switch_ga']}"
                  f"{' / status ' + k['status_ga'] if k.get('status_ga') else ''}")
        check = mcp.call("project_batch", operations=phase1, dry_run=True)
        print(f"   editor validation of phase 1: valid={check.get('valid')}")
        return

    print("Editing the project (undoable in the editor):")
    if cfg.get("disable_other_slots"):
        for i, ops in enumerate(disable_ops(mcp, cfg), 1):
            run_batch(mcp, ops, f"disable unused slot #{i}")
    run_batch(mcp, phase1, "enable slots")
    run_batch(mcp, build_phase2(mcp, cfg), "values and links")
    show(mcp, addr)

    if args.program:
        print("Programming the coupler (real bus):")
        program(mcp, addr)
        if args.watch:
            gas = {k["switch_ga"] for k in cfg["keys"]}
            watch(mcp, addr, args.watch, gas)
    else:
        print("Project updated. Run again with --program to download it to the coupler.")


if __name__ == "__main__":
    try:
        main()
    except MCPError as exc:
        sys.exit(f"ERROR: {exc}")

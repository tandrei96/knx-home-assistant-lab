# Configuration sheet

Every setting of the example installation, so you can rebuild it in ETS6 or compare it with yours.
The switch Ids are examples: replace them with the numbers printed on your own switches.

The ETS Demo licence allows 5 devices per project, and this installation has exactly 5.

## 1. Topology

| Area / line | Name   | Medium |
|-------------|--------|--------|
| 0           |        |        |
| 0.0         |        | IP (backbone) |
| 0.1         | KNX-T1 | TP     |

All devices are on line **0.1** (TP).

## 2. Group addresses (import the CSV)

ETS6 > Group Addresses > **Import** > `ets/group_addresses.csv`
Format: 3-level, separator **semicolon (;)**, first row is the header.

| Address | Name | DPT |
|---------|------|-----|
| **0** | **Relays** | |
| **0/0** | **Switching** | |
| 0/0/1 | Relay A1 - switch (Button 1) | 1.001 Switch |
| 0/0/2 | Relay B1 - switch (Button 2) | 1.001 Switch |
| 0/0/3 | Relay A2 - switch (Button 3) | 1.001 Switch |
| 0/0/4 | Relay B2 - switch (Button 4) | 1.001 Switch |
| **0/1** | **Status (LED)** | |
| 0/1/0 | Relay A1 - status (LED 1) | 1.001 Switch |
| 0/1/1 | Relay B1 - status (LED 2) | 1.001 Switch |
| 0/1/2 | Relay A2 - status (LED 3) | 1.001 Switch |
| 0/1/3 | Relay B2 - status (LED 4) | 1.001 Switch |
| **1** | **Sensors** | |
| **1/0** | **Temperature** | |
| 1/0/0 | Living room temperature (BE-TAS86T) | 9.001 Temperature (°C) |
| **2** | **Home Assistant** | |
| **2/0** | **Switching** | |
| 2/0/0 | Lamp_R - switch (TAS86 Button 2) | 1.001 Switch |
| 2/0/1 | Lamp_L - switch (TAS86 Button 1) | 1.001 Switch |
| **2/1** | **Status** | |
| 2/1/0 | Lamp_R - status | 1.001 Switch |
| 2/1/1 | Lamp_L - status | 1.001 Switch |
| **2/2** | **System** | |
| 2/2/0 | Date and time (Home Assistant) | 19.001 Date/Time |

Main group 2 holds addresses that Home Assistant handles (bulb commands, bulb state, time).
They do nothing without Home Assistant's `knx.yaml` and automations.

## 3. Devices

Import the product data in ETS6 (Catalogs > Import, or the online catalog) and add:

| Address | Name | Manufacturer | Order no. | Product / application |
|---------|------|--------------|-----------|-----------------------|
| 0.1.1 | Router IP | MDT technologies | SCN-IP100.03 | IP Router with Secure (Email) |
| 0.1.2 | 4-channel relay actuator | Dinuy | IT KNT 004/008/016 | Switch/Blind Actuator with inputs, application 1.0 |
| 0.1.3 | 4-button push button with LEDs | MDT technologies | BE-TAL5502.01 | Push Button Lite 55 2-fold |
| 0.1.4 | RF-KNX coupler (ERC21-KNX) | ebelong | 1 (catalog item "RF-KNX Coupler") | RF-KNX Coupler, application 0.1 |
| 0.1.5 | Living room temperature sensor (BE-TAS86T) | MDT technologies | BE-TAS86Tx.02 | Push Button Smart 86 with temperature sensor, application 3.1 |

The ebelong product is in the ETS online catalog under manufacturer **ebelong** (only one product).

---

## 4. Device 0.1.1: Router IP (MDT SCN-IP100.03)

All parameters at their defaults. No group objects linked.

## 5. Device 0.1.2: 4-channel relay actuator (Dinuy IT KNT 004)

### Parameters (only those that differ from the defaults)

| Tab | Parameter | Value |
|-----|-----------|-------|
| Actuator Configuration | **Type of Actuator** | **4 output channels** (the hardware is the IT KNT 004; set this FIRST, it renames the outputs) |
| Actuator Configuration | Enable Binary/Analog Inputs | yes |
| Actuator Configuration | Enable Binary Inputs | yes |
| Actuator Configuration | Enable Logics | yes |
| Actuator Configuration | Enable Thermostats | yes |
| OUTPUT A1 | Switch Feedback | **Always** |
| OUTPUT A2 | Switch Feedback | **Always** |
| OUTPUT B1 | Switch Feedback | **Always** |
| OUTPUT B2 | Switch Feedback | **Always** |
| BINARY INPUTS > Input 5 | Function of Input | Switch |
| BINARY INPUTS > Input 6 | Function of Input | Switch |

Switch Feedback polarity stays at the default "Closed = 1, Open = 0".

### Group objects

| Obj | Name | Group address | Flags to change |
|-----|------|---------------|-----------------|
| 5  | [Out A1] Switch On/Off  | 0/0/1 | - |
| 4  | [Out A1] Switch Feedback | 0/1/0 | **Read = on** |
| 20 | [Out A2] Switch On/Off  | 0/0/3 | - |
| 19 | [Out A2] Switch Feedback | 0/1/2 | **Read = on** |
| 35 | [Out B1] Switch On/Off  | 0/0/2 | - |
| 34 | [Out B1] Switch Feedback | 0/1/1 | **Read = on** |
| 50 | [Out B2] Switch On/Off  | 0/0/4 | - |
| 49 | [Out B2] Switch Feedback | 0/1/3 | **Read = on** |

The Read flag on the feedback objects lets the push button request the LED states at startup.

Physical relay mapping (4-channel naming): A1, A2, B1, B2 are the 4 relays. In the
8-channel naming they were wrongly shown as A1, B1, C1 and a missing output.

## 6. Device 0.1.3: 4-button push button with LEDs (MDT BE-TAL5502.01)

### Parameters

| Tab / block | Parameter | Value |
|-------------|-----------|-------|
| General > PB1: Button 1 | Button/Object description | `Button 1 - Relay A1` |
| General > PB2: Button 2 | Button/Object description | `Button 2 - Relay B1` |
| General > PB3: Button 3 | Button/Object description | `Button 3 - Relay A2` |
| General > PB4: Button 4 | Button/Object description | `Button 4 - Relay B2` |
| Status LED > LED basic setting | Behaviour of LEDs on bus power return | **request LED objects** |
| Status LED > LED 1, LED 2, LED 3, LED 4 (each) | LED reacts to: | **external object** |
| (each LED) | Colour for "Day" (value ON) | **green** |
| (each LED) | Colour for "Day" (value OFF) | **red** |
| (each LED) | Colour for "Night" (value ON) | **green** |
| (each LED) | Colour for "Night" (value OFF) | **red** |

Already at default (check only): Buttons 1/2 and 3/4 = single-button function (2 functions,
top/bottom); each button: Single-button function = switch, Subfunction = toggle; LED
datapoint type = 1 Bit DPT 1.001 Switch; brightness Day level 3 / Night level 1; Behaviour =
permanent.

### Group objects

| Obj | Name | Group address |
|-----|------|---------------|
| 0  | PB1: Button 1 · Toggle | 0/0/1 |
| 1  | PB1: Button 1 · Status for toggle | 0/1/0 |
| 10 | PB2: Button 2 · Toggle | 0/0/2 |
| 11 | PB2: Button 2 · Status for toggle | 0/1/1 |
| 20 | PB3: Button 3 · Toggle | 0/0/3 |
| 21 | PB3: Button 3 · Status for toggle | 0/1/2 |
| 30 | PB4: Button 4 · Toggle | 0/0/4 |
| 31 | PB4: Button 4 · Status for toggle | 0/1/3 |
| 62 | LED 1 · Switch | 0/1/0 |
| 63 | LED 2 · Switch | 0/1/1 |
| 64 | LED 3 · Switch | 0/1/2 |
| 65 | LED 4 · Switch | 0/1/3 |

Button positions: 1 = top left, 2 = bottom left, 3 = top right, 4 = bottom right.
LED 1..4 sit next to buttons 1..4.

## 7. Device 0.1.4: RF-KNX coupler (ebelong ERC21-KNX)

### Parameters (tab "Devices Setting > Wireless Devices Setting")

Two kinetic switches: **switch 1** = Id `1A2B0B0202`, **switch 2** = Id `3C4D0B0202`.

| Parameter | Key 1 | Key 2 | Key 3 | Key 4 |
|-----------|-------|-------|-------|-------|
| keyN enable | enable | enable | enable | enable |
| keyN Control Type (dev / scene) | dev | dev | dev | dev |
| keyN Chars Type | Switch | Switch | Switch | Switch |
| keyN Control Type (Always On / Always Off / Toggle) | **Toggle** | **Toggle** | **Toggle** | **Toggle** |
| keyN Switch Id | **1A2B0B0202** | **1A2B0B0202** | **3C4D0B0202** | **3C4D0B0202** |
| keyN Switch Key Value | **2** | **1** | **2** | **1** |
| Wireless button | switch 1, button 2 | switch 1, button 1 | switch 2, button 2 | switch 2, button 1 |
| Relay | B1 | A1 | B2 | A2 |

All other keys (5..20) and lights (1..20) stay disabled. The "System Parameters (read only)"
tab is not edited.

### Group objects

| Obj | Name | Group address | Wireless button | Relay |
|-----|------|---------------|-----------------|-------|
| 1  | key1 · switch | 0/0/2 | switch 1, button 2 | B1 |
| 2  | key1 · switch status | 0/1/1 | | |
| 3  | key2 · switch | 0/0/1 | switch 1, button 1 | A1 |
| 4  | key2 · switch status | 0/1/0 | | |
| 5  | key3 · switch | 0/0/4 | switch 2, button 2 | B2 |
| 6  | key3 · switch status | 0/1/3 | | |
| 17 | key4 · switch | 0/0/3 | switch 2, button 1 | A2 |
| 18 | key4 · switch status | 0/1/2 | | |

Note: the object numbers of key 4 are 17/18 (not 7/8); that is how the coupler's
application numbers them.

### IMPORTANT: key order on this coupler

* Both buttons of a kinetic switch send the **same Switch Id** (the switch's number).
* Only button 2 matches its Key Value (`2`) exactly. Button 1's real key value is unknown;
  its presses fall back to the **last** key that has the same Id.
* So for each switch, **button 2 goes in the earlier key** and **button 1 in the later
  key**: switch 1 = Key 1 (button 2) then Key 2 (button 1); switch 2 = Key 3 (button 2)
  then Key 4 (button 1). Do not swap them, and do not add another key with the same Id
  after the button-1 key.
* A new switch: add two more keys (5 and 6, ...) in the same order: button 2, then button 1.

### Commissioning notes

* The coupler is slow on the bus: a download can fail with "did not respond" or
  "management connection closed". Just repeat it.
* If the coupler stops reacting to the switch after a download, do a **full** download.

## 8. Device 0.1.5: Living room temperature sensor (MDT BE-TAS86T.02)

In the catalog it is **BE-TAS86Tx.02** ("x" = colour), application 3.1.

### Parameters

| Tab / block | Parameter | Value |
|-------------|-----------|-------|
| General > Device selection | Device selection | **Push-button Smart 86 (BE-TAS86T.02)** (set this FIRST; the default is the Glass Push-button II Smart) |
| Operation / Display > Button / Function settings | Function 1/2, Function 3/4, Function 5/6 | **single-button function** |
| (each function F1..F6) | Single-button function / Subfunction | switch / toggle (default) |
| F1 | Function/Object description and Text | `Lamp L` |
| F2 | Function/Object description and Text | `Lamp R` |
| F3 | Function/Object description and Text | `Living 1` |
| F4 | Function/Object description and Text | `Living 3` |
| F5 | Function/Object description and Text | `Living 2` |
| F6 | Function/Object description and Text | `Living 4` |
| Status LED > each LED 1..6 | LED reacts to | **internal object** |
| LED 1..6 | Selection of object number | **1, 8, 15, 22, 29, 36** (the status object of F1..F6) |
| LED 1..6 | Colour for "Day" and "Night", value ON | **light green** |
| LED 1..6 | Colour for "Day" and "Night", value OFF | **red** |
| Operation / Display > Info display | Number of lines | **2** |
| Info display | Line 1 status element | Time (default) |
| Info display | Line 2 status element | Internal temperature (default once 2 lines are set) |

Already at default (check only): temperature measurement active, send on change of 0,2 °C,
send cyclically every 20 min, internal sensor 100 %; Date/Time "request" at startup; Status for
toggle "request" at startup; standby after 20 s, shown in the upper keypad; menu language German.

### Button positions

| Row | Left | Right |
|-----|------|-------|
| Top | F1 Lamp L | F2 Lamp R |
| Middle | F3 Living 1 (A1) | F4 Living 3 (A2) |
| Bottom | F5 Living 2 (B1) | F6 Living 4 (B2) |

### Group objects

| Obj | Name | Group address |
|-----|------|---------------|
| 0   | F1: Lamp L · Toggle | 2/0/1 |
| 1   | F1: Lamp L · Status for toggle | 2/1/1 |
| 7   | F2: Lamp R · Toggle | 2/0/0 |
| 8   | F2: Lamp R · Status for toggle | 2/1/0 |
| 14  | F3: Living 1 · Toggle | 0/0/1 |
| 15  | F3: Living 1 · Status for toggle | 0/1/0 |
| 21  | F4: Living 3 · Toggle | 0/0/3 |
| 22  | F4: Living 3 · Status for toggle | 0/1/2 |
| 28  | F5: Living 2 · Toggle | 0/0/2 |
| 29  | F5: Living 2 · Status for toggle | 0/1/1 |
| 35  | F6: Living 4 · Toggle | 0/0/4 |
| 36  | F6: Living 4 · Status for toggle | 0/1/3 |
| 135 | Temperature · Send measured value | 1/0/0 |
| 141 | Time/Date · Receive current values | 2/2/0 |

The status objects are DPT 1.011 (state) on 1.001 addresses; both are 1 bit, ETS may only warn.

### Home Assistant side (not in ETS)

* `knx.yaml`: sensor "Living room temperature" on 1/0/0; expose `datetime` on 2/2/0; expose the
  state of `light.lamp_right` on 2/1/0 and of `light.lamp_left` on 2/1/1.
* Automations "KNX TAS86 button 2 (top right) -> Lamp_R" (2/0/0) and "KNX TAS86 button 1 (top left) -> Lamp_L" (2/0/1): `knx.telegram` trigger, value 1 = turn on, 0 = turn off.
* Home Assistant's timezone must be correct, or the display shows the wrong hour.

---

## 9. Summary: who switches what

| Load | Switch GA | Status GA | Push button 0.1.3 | Wireless button | Glass button 0.1.5 | Home Assistant |
|------|-----------|-----------|-------------------|-----------------|--------------------|----------------|
| Relay A1 | 0/0/1 | 0/1/0 | Button 1 (top left), LED 1 | Switch 1 (1A2B0B0202), button 1 | F3 middle left "Living 1" | Living room light 1 |
| Relay B1 | 0/0/2 | 0/1/1 | Button 2 (bottom left), LED 2 | Switch 1 (1A2B0B0202), button 2 | F5 bottom left "Living 2" | Living room light 2 |
| Relay A2 | 0/0/3 | 0/1/2 | Button 3 (top right), LED 3 | Switch 2 (3C4D0B0202), button 1 | F4 middle right "Living 3" | Living room light 3 |
| Relay B2 | 0/0/4 | 0/1/3 | Button 4 (bottom right), LED 4 | Switch 2 (3C4D0B0202), button 2 | F6 bottom right "Living 4" | Living room light 4 |
| Lamp_R | 2/0/0 | 2/1/0 | - | - | F2 top right "Lamp R" | automation + expose |
| Lamp_L | 2/0/1 | 2/1/1 | - | - | F1 top left "Lamp L" | automation + expose |

LEDs: green = on, red = off. They request the state at startup.
Temperature 1/0/0 and time 2/2/0 are shown on the 0.1.5 standby screen (line 1 time, line 2 temperature).

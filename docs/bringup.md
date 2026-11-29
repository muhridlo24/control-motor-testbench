# Bring-up checklist

Do these in order. Do not apply 12 V until the unpowered checks pass.

## Unpowered

- [ ] Visual: no solder bridges; fuse in the clip; `C2` polarity correct (long lead / `+` marking to `12V_FUSED`).
- [ ] `POWER1` continuity on the DC jack module: confirm header pins 1–2 connect to the jack centre pin (`+12V_IN`) and pins 3–4 to the barrel (GND). Confirm the adapter is centre-positive.
- [ ] Module pin orders against the printed labels: INA219 (VCC, GND, SCL, SDA, VIN−, VIN+) and BTS7960 logic header.
- [ ] Resistance between `12V_FUSED` and GND is not a short; same for `+3V3`, `+5V`, `BTS_VM`.
- [ ] Power resistors for `R1`–`R3` fitted and rated for the planned generator voltage.

## First power-on

- [ ] Current-limited supply (for example 12 V, 0.5 A limit) before using the adapter.
- [ ] Check `+5V` and `+3V3` at the test points.
- [ ] I²C scan finds 0x40 and 0x41.
- [ ] Load gates: each of GPIO 18/19/23 switches its MOSFET (check `DRAINn`).
- [ ] BTS7960: small PWM duty first, both directions, with the generator disconnected.
- [ ] Encoder counts in both directions.

## First data

- [ ] Log an open-loop step (for example u = 0 → 0.5, L = 0) in the CSV format `ms,u,omega,V,A,Ig,L` (see the [README](../README.md#how-the-parts-fit-together)).
- [ ] Import it in the simulator's Runs tab, fit K and τ in the Design tab, and fit the full model in the Digital twin tab.
- [ ] Repeat at L = 1, 2, 3 and check that `Ig` rises with load as expected.

## Open items

- Fabrication and assembly.
- Firmware run on the final hardware.
- First measured data (add results here only after a real run).

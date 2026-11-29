# Firmware (planned)

Nothing here yet. The firmware will run on the ESP32 DOIT DevKit V1 on the
carrier PCB (or the Nucleo-G474RE option).

What it needs to do, so that real runs drop straight into the simulator's
database and analysis scripts:

- Run the control loop at **200 Hz** (5 ms), as the simulator does.
- Drive the BTS7960: RPWM GPIO 25, LPWM GPIO 26, R_EN + L_EN GPIO 27.
  Command `u` in −1 … 1 maps to PWM duty and direction.
- Count encoder A/B on GPIO 32 / 33 in quadrature (×4).
- Read INA219 #1 (0x40, drive: `V`, `A`) and INA219 #2 (0x41, generator:
  `Ig`) on I²C SDA 21 / SCL 22.
- Switch the loads with GPIO 18 / 19 / 23 (`L` = number switched on).
- Log one CSV row per tick, with this header:

  ```
  ms,u,omega,V,A,Ig,L
  ```

  `omega` is output-shaft speed in rad/s.

The simulator's Design tab prints PI, Kalman and LQR gains as C++ constants
for this firmware. Pin details are in [../docs/pinout.md](../docs/pinout.md);
check [../docs/bringup.md](../docs/bringup.md) before the first run.

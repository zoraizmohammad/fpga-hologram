# FPGA Hologram

**A spinning persistence-of-vision globe on a Nexys A7 FPGA, driven by angle-synchronized RTL and a custom 5-stage pipelined CPU built from scratch.**

<!-- Status -->
[![Verilog simulations](https://github.com/zoraizmohammad/fpga-hologram/actions/workflows/sim.yml/badge.svg)](https://github.com/zoraizmohammad/fpga-hologram/actions/workflows/sim.yml)
[![Board](https://img.shields.io/badge/Board-Nexys%20A7--100T-C8102E)](https://digilent.com/reference/programmable-logic/nexys-a7/start)
[![FPGA](https://img.shields.io/badge/FPGA-Artix--7%20XC7A100T-E01F27?logo=xilinx&logoColor=white)](https://www.amd.com/en/products/adaptive-socs-and-fpgas/fpga/artix-7.html)

<!-- Tech stack -->
[![Verilog](https://img.shields.io/badge/HDL-Verilog-1F6FEB)](https://en.wikipedia.org/wiki/Verilog)
[![VHDL](https://img.shields.io/badge/HDL-VHDL-6E40C9)](https://en.wikipedia.org/wiki/VHDL)
[![Vivado](https://img.shields.io/badge/Vivado-2025.1-F26722?logo=amd&logoColor=white)](https://www.amd.com/en/products/software/adaptive-socs-and-fpgas/vivado.html)
[![Icarus Verilog](https://img.shields.io/badge/Sim-Icarus%20Verilog-2EA44F)](https://steveicarus.github.io/iverilog/)
[![Python](https://img.shields.io/badge/Tooling-Python%203-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![WS2812B](https://img.shields.io/badge/LEDs-52%C3%97%20WS2812B-FF6F00)](https://github.com/blaz-r/fpga-neopixel)

<!-- Repository -->
[![License](https://img.shields.io/github/license/zoraizmohammad/fpga-hologram?color=blue)](./LICENSE)
[![Last commit](https://img.shields.io/github/last-commit/zoraizmohammad/fpga-hologram)](https://github.com/zoraizmohammad/fpga-hologram/commits/main)
[![Repo size](https://img.shields.io/github/repo-size/zoraizmohammad/fpga-hologram)](https://github.com/zoraizmohammad/fpga-hologram)
[![Stars](https://img.shields.io/github/stars/zoraizmohammad/fpga-hologram?style=flat&logo=github)](https://github.com/zoraizmohammad/fpga-hologram/stargazers)

---

<p align="center">
  <a href="images/hologram.jpg">
    <img src="images/hologram.jpg" width="520"
         alt="The FPGA hologram spinning on the bench: a curved strip of 52 WS2812B LEDs sweeps out a glowing sphere inside an aluminum-extrusion frame">
  </a>
</p>

<p align="center">
  <em>The display running on the bench. A curved strip of 52 LEDs, spun by a gear motor,
  sweeps out a full sphere; every column of light is timed to the measured rotation angle.</em>
</p>

---

## Highlights

A persistence-of-vision (POV) display is the trick behind LED fan signs: light a
column of pixels at exactly the right moment on every rotation and the eye fuses the
sweeps into a solid image. This project builds one end to end on an FPGA, with a
curved LED strip that turns the image into a **floating globe**.

- **Closed-loop angle tracking in hardware.** A breakbeam sensor marks angle zero once
  per revolution. `angle_mapper` measures the period in 100 MHz clock cycles, smooths it
  with an exponential moving average (α = 1/8), and walks a 6-bit angle θ through
  **64 columns per revolution** (5.625° each), so the picture stays locked even as the
  motor speed drifts.
- **Animated 64 × 52 texture ROM.** 30 frames of 24-bit color (99,840 words, ≈2.4 Mbit)
  are stored on chip and advanced at **15 FPS** by a frame timer, so the globe plays a
  looping animation rather than a still image.
- **A CPU designed from scratch, doing real work.** A 5-stage pipelined processor
  (18-instruction MIPS-style ISA, bypassing, load-use stalls, radix-4 Booth multiplier,
  non-restoring divider) runs an assembly event loop that debounces buttons and drives
  the display over **memory-mapped I/O**.
- **Hard real-time and soft control, split cleanly.** Anything with microsecond
  deadlines (WS2812B bit timing, angle tracking, frame playback) lives in RTL; anything
  that benefits from being reprogrammable (button logic, brightness and invert state)
  lives in software.
- **Tested in CI.** Every push runs the ALU, register-file, and multiply/divide
  testbenches in Icarus Verilog via GitHub Actions; `make asim` additionally runs
  assembly programs on the full pipeline.

---

## Table of Contents

1. [How It Works](#1-how-it-works)
2. [System Architecture](#2-system-architecture)
3. [The Display Pipeline (RTL)](#3-the-display-pipeline-rtl)
4. [The Processor](#4-the-processor)
5. [Hardware / Software Interface (MMIO)](#5-hardware--software-interface-mmio)
6. [Textures and Animation](#6-textures-and-animation)
7. [Building and Running](#7-building-and-running)
8. [Simulation and Testing](#8-simulation-and-testing)
9. [Design Numbers at a Glance](#9-design-numbers-at-a-glance)
10. [Repository Layout](#10-repository-layout)
11. [Limitations and Next Steps](#11-limitations-and-next-steps)
12. [Credits and References](#12-credits-and-references)
13. [Citation](#13-citation)
14. [License and Contact](#14-license-and-contact)

---

## 1. How It Works

The LED strip is curved around a vertical shaft. As a gear motor spins it, each of the
52 LEDs traces out a ring of light, and together they sweep out a sphere. Every
texture is therefore a 2D map wrapped around that sphere:

| Texture axis | Size | Physical meaning | Driven by |
|---|---|---|---|
| Row | 52 | LED position along the strip | `next_px_num` from the LED driver |
| Column | 64 | Rotation angle θ | `angle_mapper` |
| Frame | 30 | Animation time | 15 FPS frame timer |

Once per revolution the strip passes a breakbeam sensor, which resets θ to zero.
Between pulses the hardware advances θ at a rate set by the most recently measured
rotation period, and for each LED it looks up the pixel at `(frame, row, θ)`. The
result is a stable, animated image wrapped around a sphere of light, which is how a
flat world map like [`images/image.png`](images/image.png) turns into a spinning globe.

---

## 2. System Architecture

```mermaid
flowchart LR
    subgraph Sensing
        BB[Breakbeam sensor] --> DB[debounce<br/>2-FF sync + 12-bit filter]
        DB --> AM[angle_mapper<br/>EMA period to theta]
    end

    subgraph Display["Display pipeline (RTL, 100 MHz)"]
        FT[Frame timer<br/>15 FPS] --> ADDR
        AM -- "theta (column)" --> ADDR[ROM address<br/>frame * 3328 + row * 64 + col]
        ADDR --> ROM[(Texture ROM<br/>30 x 64 x 52 x 24-bit)]
        ROM --> ADJ[Brightness shift<br/>+ invert XOR]
        ADJ -- GRB pixel --> NP[neopixel_controller<br/>WS2812B protocol]
        NP -- "next_px_num (row)" --> ADDR
    end

    NP --> STRIP[52x WS2812B LED strip]

    subgraph CPU["Control plane (software)"]
        IMEM[(Instruction ROM<br/>main.mem)] --> P[5-stage pipelined CPU]
        P <--> MMIO[RAM_MMIO<br/>4096-word RAM + I/O]
    end

    BTN[BTNU / BTND] --> MMIO
    MMIO -- "brightness, invert" --> ADJ
    MMIO --> LEDS[Board LEDs 4:0]
```

The top-level module [`src/main.v`](src/main.v) wires these blocks together. The two
halves only meet at two registers (`brightness` and `invert`), so software never has
to meet the display's real-time deadlines.

---

## 3. The Display Pipeline (RTL)

### Angle tracking: [`src/angle_mapper.v`](src/angle_mapper.v)

- A rising edge on the cleaned breakbeam signal resets θ to 0 and captures the cycle
  count since the previous pulse.
- The rotation period is filtered with an exponential moving average,
  `avg ← (7/8)·avg + (1/8)·new`, implemented with shifts only. The first measurement
  seeds the average directly, so it settles within a few revolutions.
- `clocks_per_step = avg >> 6` gives the dwell time of each of the 64 columns. A step
  counter then walks θ forward between pulses, wrapping naturally at 64.
- A 28-bit period counter covers revolutions up to 2²⁸ cycles, about 2.68 s at 100 MHz,
  so even very slow spin-up speeds are measured without overflow.

### Sensor conditioning: [`src/debounce.v`](src/debounce.v)

The breakbeam output is asynchronous to the FPGA clock, so it passes through a
two-flip-flop synchronizer to prevent metastability, then a 12-bit stability counter
that only accepts a new level after about 41 µs (2¹² cycles) of agreement.

### Frame playback and addressing: [`src/main.v`](src/main.v)

A 32-bit frame timer advances `frame_idx` every `100 MHz / 15 ≈ 6.67 M` cycles and wraps
after 30 frames. The texture address is

```
rom_addr = frame_idx * FRAME_SIZE + next_px_num * TEX_WIDTH + theta
         = frame_idx * 3328       + row * 64                + column
```

### Color adjustment

Pixels are stored in the WS2812B's native **GRB** order. Before transmission each 8-bit
channel is adjusted in pure combinational logic:

```verilog
wire [7:0] r_out = (r_in >> brightness) ^ {8{invert}};
```

`brightness` ∈ {0, 1, 2, 3} gives full, ½, ¼, and ⅛ intensity, and `invert` flips every
bit to produce a color negative. Both come straight from CPU-writable MMIO registers.

### LED driver: [`src/controller/`](src/controller)

The WS2812B protocol encodes each bit as a 1.25 µs pulse whose high time distinguishes
a `1` (800 ns) from a `0` (400 ns), with a 100 µs low period to latch a full strip.
These tolerances are far too tight to bit-bang from software, so a dedicated hardware
driver produces them from the 100 MHz clock (80 / 40 / 125 cycles). The driver is
adapted from [blaz-r/fpga-neopixel](https://github.com/blaz-r/fpga-neopixel) and is the
only VHDL in the design. Implementing the protocol from scratch in Verilog proved hard
to get jitter-free, and this well-tested implementation dropped straight in. It exposes
`next_px_num`, which the ROM address logic uses to fetch the next LED's color just in
time.

---

## 4. The Processor

A classic 5-stage pipeline (fetch, decode, execute, memory, writeback) implemented
structurally in Verilog in [`src/proc/processor.v`](src/proc/processor.v), with pipeline
latches in [`src/proc/latches.v`](src/proc/latches.v).

| Block | Location | Implementation |
|---|---|---|
| ALU | [`src/proc/alu/`](src/proc/alu) | 32-bit carry-lookahead adder built from 8-bit CLA blocks; barrel shifters for `sll` / `sra`; bitwise `and` / `or` |
| Register file | [`src/proc/regfile/`](src/proc/regfile) | 32 × 32-bit registers built from enable D flip-flops, 2 read ports and 1 write port, `$r0` hardwired to zero |
| Multiply / divide | [`src/proc/multdiv/`](src/proc/multdiv) | Multi-cycle radix-4 **Booth** multiplier and **non-restoring** divider, with operands latched while the pipeline stalls |
| Hazard handling | `processor.v` | Full MX/WX bypassing (including `lw` data from memory), load-use stall, multdiv stall, branch/jump flush |
| Exceptions | `processor.v` | Overflow on `add` / `addi` / `sub` and multdiv errors write status codes 1 to 5 into `$r30` (`rstatus`), tested with `bex` |

### Instruction set

Word-addressed, 32-bit instructions with 5-bit opcodes. R-type instructions share opcode
`00000` and are selected by a 5-bit ALU opcode. Definitions live in
[`assembler/instructions.csv`](assembler/instructions.csv).

| Type | Instructions |
|---|---|
| R | `add` `sub` `and` `or` `sll` `sra` `mul` `div` |
| I | `addi` `lw` `sw` `bne` `blt` |
| JI | `j` `jal` `setx` `bex` |
| JII | `jr` |

### The control program: [`src/main.s`](src/main.s)

The CPU runs a polling event loop that watches the two push buttons:

- **BTNU** cycles brightness through levels 0 → 1 → 2 → 3 → 0, mirroring the value on the
  board LEDs for debugging.
- **BTND** toggles color inversion. The ISA has no `xor`, so the toggle is computed as
  `invert = 1 − invert`.

Buttons bounce, so each one is debounced in software. A reading has to stay unchanged
for **16 consecutive loop samples** before it counts, and only the rising edge
(0 → 1, detected with `blt` rather than `bne`) triggers an action, so a single press
never registers twice. With no stack there are no function calls; each button's logic
is inlined, and NOPs are placed around loads and branches as extra hazard insurance.

### Why put a CPU in a POV display?

The display itself never waits on software. What the CPU buys is flexibility:
debouncing, edge detection, and mode state machines are a handful of assembly lines
instead of a pile of bespoke counters and FSMs, and changing behavior means
reassembling `main.mem` rather than redesigning hardware. It also proves out the
processor in a real system with real I/O, not just a testbench.

---

## 5. Hardware / Software Interface (MMIO)

[`src/RAM_MMIO.v`](src/RAM_MMIO.v) wraps the 4096-word data RAM and intercepts five
addresses, routing them to hardware instead of memory:

| Address | Access | Signal | Width | Purpose |
|---|---|---|---|---|
| `1000` | R | `BTNU` | 1 | Up button (brightness) |
| `1001` | R/W | `LED[4:0]` | 5 | Board LEDs, used as a debug display |
| `1002` | R/W | `brightness` | 2 | Right-shift applied to every color channel |
| `1003` | R | `BTND` | 1 | Down button (invert) |
| `1004` | R/W | `invert` | 1 | XOR mask applied to every color channel |

Writes to `1002` and `1004` land in registers that feed the pixel path directly, so a
single `sw` instruction changes the image on the very next LED update.

---

## 6. Textures and Animation

Textures are plain `.mem` files with one 24-bit binary GRB word per line, loaded into
block ROM at synthesis time. Each frame is 64 × 52 = 3,328 words, stored row-major by
LED index. The Python tools in [`utils/`](utils) convert media into that format.

<table>
  <tr>
    <td align="center" width="50%">
      <img src="images/texture_fire.png" alt="Contact sheet of the 30 fire animation frames stored in src/texture.mem"><br>
      <sub><code>src/texture.mem</code>: 30-frame fire loop (the texture <code>main.v</code> synthesizes)</sub>
    </td>
    <td align="center" width="50%">
      <img src="images/texture_windmill.png" alt="Contact sheet of the 30 windmill animation frames stored in src/texture3.mem"><br>
      <sub><code>src/texture3.mem</code>: 30-frame windmill loop</sub>
    </td>
  </tr>
</table>

<p align="center"><em>Decoded straight from the ROM images with
<code>utils/preview_texture.py</code>: exactly the pixels the FPGA plays back.</em></p>

| Script | What it does |
|---|---|
| [`utils/gen_gif.py`](utils/gen_gif.py) | Resamples the first 30 frames of a GIF to 64 × 52 (Lanczos), applies the flips the optics need, and writes an animation ROM |
| [`utils/gen.py`](utils/gen.py) | Converts a still image by averaging each cell's color |
| [`utils/gen_quadrants.py`](utils/gen_quadrants.py) | Emits a four-color quadrant calibration pattern for checking angle alignment |
| [`utils/preview_texture.py`](utils/preview_texture.py) | Decodes any `.mem` back into a PNG contact sheet for verification |

```bash
pip install -r utils/requirements.txt
python utils/gen_gif.py images/windmill.gif src/texture.mem      # new animation
python utils/preview_texture.py src/texture.mem preview.png     # check the result
```

Source media for the included textures lives in [`images/`](images): `fire.gif`,
`windmill.gif`, `eye.gif`, `lebron.gif`, a world map (`image.png`), and a color-bar
test card (`bars.png`). A third ROM, `src/texture2.mem`, holds a 22-frame animation. To
play a different ROM, point the `MEMFILE` parameter of `tex0_rom` in `main.v` at it (and
set `NUM_FRAMES` to match its frame count).

---

## 7. Building and Running

### Hardware

| Component | Role |
|---|---|
| Digilent **Nexys A7-100T** (Artix-7 `xc7a100tcsg324-1`) | Runs everything at 100 MHz |
| 52 × **WS2812B** addressable RGB LEDs | The display strip |
| **Breakbeam** sensor | Once-per-revolution angle reference |
| Gear motor, shaft, and frame | Spins the strip |

### Pin assignments ([`constraints/constraints.xdc`](constraints/constraints.xdc))

| Port | Pin | Board location |
|---|---|---|
| `clk` | E3 | 100 MHz oscillator |
| `reset` | N17 | Center button (BTNC) |
| `ws2812_dout` | D14 | Pmod JB[1] |
| `break_din` | F16 | Pmod JB[2] (internal pull-up enabled) |
| `BTNU` / `BTND` | M18 / P18 | Up / down buttons |
| `LED[4:0]` | H17, K15, J13, N14, R18 | User LEDs 0 to 4 |

### Synthesis

The design mixes Verilog and VHDL, so it is built with **Xilinx Vivado**, which compiles
both in one project. Open the saved project and run the flow:

```bash
vivado build/hologram.xpr
# Run Synthesis → Run Implementation → Generate Bitstream → Program Device
```

### Reprogramming the CPU

The control program is assembled into `src/main.mem`, which initializes the instruction
ROM. After editing [`src/main.s`](src/main.s):

```bash
make assemble   # python3 assembler/assemble.py src/main.s -o src/main.mem
```

The assembler also accepts custom instruction and register-alias tables; see
[`assembler/README.md`](assembler/README.md).

---

## 8. Simulation and Testing

Because Icarus Verilog does not read VHDL, the simulation flow swaps the LED driver for
a Verilog stub ([`sim/neopixel_controller_stub.v`](sim/neopixel_controller_stub.v)),
which lets the entire processor and its memory system be simulated with free tools.

```bash
brew install icarus-verilog      # or: sudo apt-get install iverilog

make sim    # unit testbenches: ALU, register file, register, multiply/divide
make asim   # assemble and run programs on the full pipeline
```

| Target | Testbench | Coverage |
|---|---|---|
| `make sim` | [`sim/proc/alu/alu_tb.v`](sim/proc/alu/alu_tb.v) | `add`, `sub`, `and`, `or`, `sll`, `sra` against expected-value CSVs |
| `make sim` | [`sim/proc/regfile/`](sim/proc/regfile) | Register-file reads, writes, and the single register cell |
| `make sim` | [`sim/proc/multdiv/multdiv_tb.v`](sim/proc/multdiv/multdiv_tb.v) | Booth multiply and non-restoring divide |
| `make asim` | [`sim/asm-tests/proc_tb.v`](sim/asm-tests/proc_tb.v) | Straight-line code plus memory bypass and no-bypass hazard programs |
| `make asim` | [`sim/asm-tests/mmio_tb.v`](sim/asm-tests/mmio_tb.v) | End-to-end memory-mapped I/O from assembly |

`make sim` runs on every push and pull request through
[GitHub Actions](.github/workflows/sim.yml).

---

## 9. Design Numbers at a Glance

| Parameter | Value | Source |
|---|---|---|
| System clock | 100 MHz | `main.v`, `constraints.xdc` |
| LEDs on the strip | 52 | `LED_COUNT` |
| Angular resolution | 64 columns (5.625° each) | `THETA_BITS = 6` |
| Animation | 30 frames at 15 FPS (2 s loop) | `NUM_FRAMES`, `FPS` |
| Texture ROM | 99,840 × 24-bit words (≈2.4 Mbit) | `texture.mem` |
| Instruction / data memory | 4096 × 32-bit words each | `ROM`, `RAM_MMIO` |
| Period smoothing | EMA, α = 1/8 | `angle_mapper.v` |
| Max measurable revolution | 2²⁸ cycles ≈ 2.68 s | `PERIOD_BITS = 28` |
| Breakbeam debounce | 2-FF sync + ≈41 µs filter | `debounce.v` |
| Button debounce | 16 stable samples, rising edge | `main.s` |
| WS2812B bit timing | 1.25 µs/bit, 800 / 400 ns high, 100 µs latch | `controller/*.vhd` |

**Timing budget.** One full pass over the strip takes 52 LEDs × 24 bits × 1.25 µs ≈
1.56 ms, plus the 100 µs latch, or about 1.66 ms. That allows roughly 600 strip updates
per second, so keeping one fresh update per column at 64 columns per revolution
requires a spin rate of at most about 9.4 revolutions per second.

---

## 10. Repository Layout

```
fpga-hologram/
├── src/                          # synthesizable design
│   ├── main.v                    # top level: frame timer, ROM addressing, color path, CPU
│   ├── angle_mapper.v            # breakbeam period → 6-bit rotation angle (EMA)
│   ├── debounce.v                # 2-FF synchronizer + stability filter for the sensor
│   ├── RAM_MMIO.v                # data RAM with memory-mapped button / display registers
│   ├── RAM.v, ROM.v              # inferred block memories
│   ├── main.s                    # CPU control program (button event loop)
│   ├── main.mem                  # assembled program → instruction ROM
│   ├── texture*.mem              # animation ROM images (24-bit GRB)
│   ├── proc/                     # the 5-stage pipelined processor
│   │   ├── processor.v           # pipeline, bypassing, stalls, exceptions
│   │   ├── latches.v             # inter-stage pipeline registers
│   │   ├── alu/                  # CLA adder, barrel shifters, logic ops
│   │   ├── regfile/              # 32 × 32-bit register file
│   │   └── multdiv/              # Booth multiplier, non-restoring divider
│   └── controller/               # WS2812B driver (VHDL, adapted from blaz-r)
├── sim/                          # testbenches
│   ├── proc/                     # ALU, regfile, multdiv unit tests + expected CSVs
│   ├── asm-tests/                # assembly programs run on the full pipeline
│   ├── main_tb.v                 # top-level bench (Vivado XSIM)
│   └── neopixel_controller_stub.v# Verilog stand-in for the VHDL driver
├── assembler/                    # Python assembler + ISA / register tables
├── utils/                        # media → texture ROM converters and previewer
├── constraints/constraints.xdc   # Nexys A7 pin map
├── build/hologram.xpr            # Vivado project
├── images/                       # source media, photo, texture previews
├── .github/workflows/sim.yml     # CI: Icarus Verilog simulations
├── Makefile                      # sim / asim / assemble
└── LICENSE
```

---

## 11. Limitations and Next Steps

- **No stack.** The ISA has `jal` / `jr` but the program keeps no call stack, so button
  handlers are inlined. Adding a stack pointer convention would allow a cleaner,
  subroutine-based control program.
- **Polling, not interrupts.** The CPU busy-waits on MMIO. Interrupts on button edges or
  on each revolution would free it for richer work, such as switching textures at
  runtime.
- **One texture per bitstream.** The active animation is chosen at synthesis time.
  Exposing the frame base address over MMIO would let software switch between several
  ROM images live.
- **Startup transient.** θ depends on a measured period, so the image needs a
  revolution or two after spin-up before it locks into place.
- **Mixed-language flow.** The VHDL LED driver ties full-system simulation to Vivado;
  a native Verilog WS2812B driver would let the whole design run in open-source tools.

---

## 12. Credits and References

- **NeoPixel controller:** [blaz-r/fpga-neopixel](https://github.com/blaz-r/fpga-neopixel),
  a VHDL implementation of the WS2812B / SK6812 protocol, adapted here as the LED driver.
- **Debouncing technique:**
  [ChipVerify: Verilog debounce circuit](https://www.chipverify.com/verilog/verilog-debounce-circuit).
- **WS2812B:** Worldsemi WS2812B intelligent control LED datasheet (single-wire 800 kHz
  protocol and timing).

---

## 13. Citation

If this project is useful in your own work, please cite it:

```bibtex
@misc{zoraiz2025fpgahologram,
  author       = {Mohammad Zoraiz and Rally Lin},
  title        = {{FPGA} Hologram: A Persistence-of-Vision Globe Driven by a
                  Custom Pipelined Processor on a Nexys A7},
  year         = {2025},
  howpublished = {\url{https://github.com/zoraizmohammad/fpga-hologram}},
  note         = {Verilog/VHDL design, assembler, and texture tooling}
}
```

---

## 14. License and Contact

Released under the [MIT License](./LICENSE).

**Mohammad Zoraiz**, Duke University, Pratt School of Engineering
Academic contact: [mz248@duke.edu](mailto:mz248@duke.edu)

Built together with [Rally Lin](https://github.com/linrally).

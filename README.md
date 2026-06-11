# JamiesApp

**User Guide and Technical Reference**

**Version 0.1.0**  
**For the Kitamura Mycenter-0 Vertical Machining Center with FANUC Series 0-Mate M Control**

---

## 1. Overview

JamiesApp is a purpose-built desktop application designed to generate safe, machine-specific G-code and facilitate reliable program transfer for the Kitamura Mycenter-0 (also known as Mycenter Zero) vertical machining center equipped with the FANUC Series 0-Mate M control.

The application addresses two primary operational challenges associated with this legacy control system:

- Limited onboard program memory capacity, which restricts the size of programs that can be loaded directly into the control.
- The need for consistent, conservative, and properly formatted G-code that adheres to the safety and operational conventions of the 0-Mate M.

JamiesApp provides a graphical user interface (GUI) for parametric definition of common milling operations, real-time memory impact analysis, transmission-optimized post-processing, and an integrated Direct Numerical Control (DNC) streaming capability.

---

## 2. Purpose and Rationale

The FANUC 0-Mate M control, while robust and reliable for its era, features constrained program storage. Complex or lengthy toolpaths—such as deep pocketing, fine-step facing, or extensive drilling patterns—frequently exceed available memory, resulting in “NO PROGRAM SPACE IN MEMORY” conditions or requiring manual program segmentation.

JamiesApp mitigates this limitation through two integrated capabilities:

1. **Parametric G-Code Generation**  
   Operations are defined by dimensional and process parameters rather than manual G-code entry. This produces repeatable, correctly structured programs that incorporate the required safety blocks, multiple Z-level passes, appropriate dwells, and machine-specific conventions (e.g., G40 G49 G80 G90 G54 G21 G17). The approach reduces transcription errors and ensures consistent application of best practices for this specific machine.

2. **Optimized DNC Streaming (“Turbo Drip Feed”)**  
   The application implements block-by-block program transmission over RS-232. The host computer retains the complete program while the control receives and executes data on demand. A transmission-optimized (“compact”) post-processor removes unnecessary whitespace and non-critical comments prior to streaming, significantly reducing the volume of data transferred without compromising machining integrity. This technique is widely employed in production environments utilizing memory-limited FANUC controls.

The result is the ability to execute programs that would otherwise be impossible to load fully into the control, while maintaining a high degree of safety and predictability.

---

## 3. Included Components and Capabilities (Current Release)

### 3.1 G-Code Generation Engine
- Face milling operations with zigzag raster, full edge coverage, and automatic multiple-depth Z passes.
- Rectangular pocket operations featuring center plunge entry, raster infill, and perimeter wall finishing passes at each Z level.
- Automatic computation of Z-level increments with remainder handling on the final pass.
- Configurable parameters for tool diameter, spindle speed, feed rate, Z step, stepover, and clearance height.
- Consistent inclusion of safety cancel blocks, tool change sequences, spindle start with dwell, and safe retract at program end.

### 3.2 Memory Analysis and Transmission Optimization
- Real-time estimation of approximate program size relative to typical 0-Mate M memory capacity.
- Generation of both human-readable (commented) and transmission-optimized (compact) program variants.
- The compact variant is used automatically during DNC streaming to minimize transfer time and data volume.

### 3.3 Direct Numerical Control (DNC) Interface
- Integrated RS-232 DNC sender supporting standard FANUC handshaking (XON/XOFF).
- “Turbo” streaming mode that minimizes host-side processing overhead during transmission to sustain higher effective data rates.
- Real-time progress indication and session logging.
- Cross-platform serial port enumeration with refresh capability.

### 3.4 User Interface
- Tabbed graphical interface with three primary workspaces:
  - **Operations**: Parametric input panels for supported machining cycles.
  - **Preview & Memory**: Memory impact reporting and display of compact program output.
  - **Turbo Drip Feed**: Serial port selection, connection management, and program transmission controls.
- Standard file export (.nc) and clipboard functions.

### 3.5 Supporting Files and Launchers
- `run.bat` — Primary Windows launcher (double-click to start).
- `run.py` — Cross-platform Python launcher.
- `requirements.txt` — Lists runtime dependencies (pyserial for serial communication; matplotlib for future graphical preview).
- Example program files in the `examples/` directory.

**Note:** The current release focuses on core facing and pocketing operations with robust DNC capability. Additional operations (bolt circle drilling, circular pockets, slots, and 2D profiling) are under development.

---

## 4. System Requirements

- **Operating System**: Windows 10 or later (primary target platform). The application is also functional on macOS and Linux.
- **Python**: Version 3.9 or higher (standard distribution from python.org recommended for Windows).
- **Hardware**: USB-to-RS-232 adapter compatible with the target machine’s serial interface (DB9 or machine-specific connector). A quality adapter with appropriate drivers (FTDI or equivalent) is recommended.
- **Machine Connection**: RS-232 serial link to the FANUC 0-Mate M control. Typical settings are 4800 or 9600 baud, 7 data bits, even parity, 2 stop bits (7E2), with XON/XOFF flow control.

---

## 5. Installation and Initial Setup (Windows)

1. Copy the entire JamiesApp folder to the Windows laptop.
2. Open Command Prompt as a standard user and navigate to the folder:
   ```
   cd C:\path\to\JamiesApp
   ```
3. Install required packages:
   ```
   pip install -r requirements.txt
   ```
4. Launch the application:
   - Preferred method: Double-click `run.bat`.
   - Alternative: `python run.py`

For long-term convenience, install the package in editable mode:
```
pip install -e .
```
Thereafter the command `jamiesapp` may be used from any Command Prompt.

**Serial Port Configuration**  
Before first use, connect the USB-to-RS-232 adapter to the laptop and the machine. Open Windows Device Manager, expand “Ports (COM & LPT)”, and note the assigned COM port (e.g., COM4). Use the “Refresh Ports” button in the Turbo Drip Feed tab to populate the selection list.

---

## 6. Application Interface and Workflow

### 6.1 Operations Tab
Define machining parameters for the desired cycle. Supported operations in the current release are Face Milling and Rectangular Pocketing. All dimensions are in millimeters.

After entering parameters, select the Generate button. The resulting G-code appears in the viewer. The program may be exported to a .nc file or copied to the clipboard.

### 6.2 Preview & Memory Tab
Displays quantitative memory impact estimates for the generated program in both full (readable) and compact forms. The compact representation is the version transmitted during DNC streaming.

This tab enables the operator to assess whether a program would fit in control memory if loaded conventionally and confirms the benefit of using DNC streaming.

### 6.3 Turbo Drip Feed Tab
Manages the serial connection and program transmission.

- Select the appropriate COM port.
- Verify or adjust baud rate (4800 is a reliable starting value for most 0-Mate M installations).
- Enable “Turbo Mode” for maximum transfer performance (recommended for production use).
- Establish the connection and initiate streaming.

The control must be placed in TAPE or DNC mode prior to transmission (see Section 8).

---

## 7. Examples

### Example 1: Facing Operation

**Objective**: Face a rectangular area 120 mm × 90 mm to a depth of 1.5 mm using a 10 mm diameter end mill.

**Parameters (Operations tab)**:
- Width: 120
- Length: 90
- Depth: 1.5
- Tool Diameter: 10
- RPM: 2000
- Feed: 350 mm/min
- Z Step: 0.6 (default)

**Workflow**:
1. Enter the above values in the Face Milling panel and generate the program.
2. Review the memory estimate. The program will typically exceed convenient control memory limits when using fine stepovers.
3. Switch to the Turbo Drip Feed tab.
4. Select the correct COM port and click Connect/Test.
5. On the machine control, select TAPE or DNC mode as appropriate for your 0-Mate M configuration.
6. Initiate transmission from the application and press Cycle Start on the control when prompted.

**Key Program Characteristics**:
- Safety block present at the start.
- Tool change, spindle start with 2-second dwell, and G43 tool length compensation.
- Three Z levels with zigzag passes at approximately 65 % stepover.
- Full edge coverage (tool center paths extend beyond stock boundaries by tool radius).
- Safe retract and M30 termination.

### Example 2: Rectangular Pocket

**Objective**: Machine a 50 mm × 40 mm pocket to 4 mm depth using a 6 mm end mill.

**Parameters**:
- Width: 50
- Length: 40
- Depth: 4.0
- Tool Diameter: 6
- RPM: 2200
- Feed: 280 mm/min
- Z Step: 1.0 (default)

**Workflow**: Identical to Example 1, using the Pocket panel for generation.

**Key Program Characteristics**:
- Center plunge entry at each Z level for safe engagement.
- Raster infill at ~48 % stepover.
- Perimeter contour pass at every depth to clean walls.
- Four Z levels to reach full depth.

These examples demonstrate the automatic handling of multiple depths, appropriate plunge feeds (reduced relative to cutting feed), and consistent safety formatting.

---

## 8. Machine Control Setup for DNC Operation

For reliable drip feed on the FANUC 0-Mate M:

- Ensure the RS-232 parameters on the control are set for the selected baud rate, 7E2 format, and XON/XOFF protocol.
- Select TAPE mode (or AUTO + DNC, depending on parameter configuration) before transmission.
- The application will stream blocks as the control requests them. Maintain a stable connection throughout the cycle.
- Use the application’s session log to diagnose any flow-control or transmission issues.

Detailed parameter guidance is available in the in-application log messages and the original machine documentation.

---

## 9. Safety and Verification Procedures

All generated programs begin with the standard safety cancel block (G40 G49 G80 G90 G54 G21 G17). Nevertheless, the following practices are mandatory:

- Perform a thorough dry run at 10–25 % feed override with the tool retracted above the workpiece.
- Execute the program in single-block mode on the first run of any new toolpath.
- Verify tool length offsets, work coordinate system (G54), and Z clearances against fixtures and clamps.
- Confirm actual machine travels and rapid rates against the values assumed by the application.
- Never assume that a program generated by this or any software is immediately production-ready.

The operator remains fully responsible for safe setup and execution on the machine.

---

## 10. Troubleshooting

**Port not appearing in list**  
- Verify the USB adapter is seated and drivers are installed.  
- Click Refresh Ports after connecting the adapter.  
- Confirm the port is not in use by another application (e.g., another terminal program).

**Connection fails or data does not flow**  
- Confirm baud rate, parity, and stop bits match control settings.  
- Try 4800 baud initially; some cable/adapter combinations are more reliable at lower speeds.  
- Ensure the control is in the correct mode (TAPE/DNC) before pressing Cycle Start.

**Machine pauses during streaming**  
- This may indicate the host is not keeping up or flow control is not functioning. Enable Turbo Mode and reduce any artificial block delays. Verify cable quality and USB port.

**Program behaves unexpectedly**  
- Always compare the transmitted (compact) version against the readable version.  
- Re-verify work offsets and tool geometry on the machine.

---

## 11. Technical Notes

- All linear dimensions are in millimeters (G21).
- The application currently targets 2.5-axis milling operations on the XY plane with Z-depth stepping.
- Tool change (Txx M06) blocks are generated for operator reference; actual tool management remains under operator or macro control as configured on the specific machine.
- The DNC implementation uses standard ASCII transmission with newline termination. The control’s internal handling of comments and whitespace is accounted for in the compact post-processor.

---

## 12. Monitoring, State Modeling, and Job Planning

JamiesApp includes integrated monitoring and planning capabilities designed to improve usability with the FANUC 0-Mate M control:

- **Control State Model**  
  The application maintains a model of the control's believed state (position, active tool, spindle status, etc.) updated from blocks sent during DNC operations. This provides visibility into the process beyond what the control itself reports.

- **Job Planner**  
  A high-level planner accepts a description of the desired work and generates a sequence of operations. The planner produces code that respects the machine's physical envelope and the control's memory limitations, with recommendations for DNC use where appropriate.

- **Local Web Status Dashboard**  
  A web interface is available on the configured port (default 8080). It can be accessed from other devices on the same network to view current job status, control state, and job history.

- **Job History and State Persistence**  
  Operations and DNC transfers are recorded with parameters and outcomes. State is persisted to support review and basic recovery after interruptions.

These capabilities are built on a foundation of reliable DNC handling, configuration management, and logging suitable for regular use.

## 13. Local Web Dashboard (Modern Shop-Floor Visibility)

A professional, self-contained web dashboard is built into the app and runs on port 8080 by default (configurable in JamiesAppData/config.json).

- Open `http://<your-windows-laptop-ip>:8080` from any phone, tablet, or computer on the same shop Wi-Fi.
- Live sections: Current Job progress, Control State Mirror (what the 0-Mate M thinks is happening), Recent Job History.
- Auto-refreshes every 3 seconds via JavaScript polling. No installation required on viewing devices.
- Also provides raw JSON at `/status` and `/history` for scripting or future integration.

This gives you a modern, always-available view of the machine without touching the 1980s control screen.

## 14. Lessons from the Field (Manuals + Real Experience with Mycenter-0 / 0-Mate M)

Years of owner reports, service bulletins, and control manuals highlight recurring issues this app now explicitly guards against:

- **Memory & DNC is non-negotiable**: The 0-Mate M has very limited storage. Any program over ~800-1500 blocks should use drip feed. The app's compact mode + integrated sender is the primary defense.

- **ATC macros are fragile**: Many units rely on custom O9000-series macros for the 16-station changer. These are lost when parameters are cleared or batteries die. Always back up parameters, programs, and macros (use the backup feature in the DNC tab before any work). Tool changes must include a high Z retract (the generator now inserts a conservative Z80+ retract before T/M06).

- **Overtravel alarms (500-507 series)**: Common when programs exceed travels or during homing. The generators now validate key positions against the known ~305x255x260 mm envelope and will refuse to produce unsafe code.

- **Tool change safety**: Spindle must be stopped and oriented; Z must be high enough for the arm. Never assume the macro will save you. The app inserts explicit M05 + high retract + dwell before any tool change block.

- **RS-232 / DNC setup**: Start at 4800 baud, 7E2, XON/XOFF. Specific parameters (I/O channel, baud rate register 0552, TV check off, etc.) must be correct on the control. The app includes recommended starting settings and a parameter backup utility.

- **Parameter loss is real**: Battery-backed memory fails. The first thing any owner should do on a newly acquired machine is back up everything via DNC. The app makes this a one-click action in the DNC panel (greatly improved robustness in this release).

- **Conservative cutting**: 5-7.5 HP BT-30 on a small machine. Use the built-in conservative defaults. The planner and generators bias toward larger stepovers and lower feeds when memory is a concern.

- **Verification is mandatory**: Even with all guards, always dry-run at reduced feed/rapid, use single-block, and confirm Z clearances for your specific fixtures and the ATC arm swing.

Use the "Backup Parameters" capability early and often. Treat the generated code as a strong starting point that has been hardened against the most common ways these machines alarm or crash.

## 15. Standalone Distribution (No Python Required)

The app can be packaged into a true single-file executable using PyInstaller. This makes it ubiquitous across shop machines without installing Python or fighting version conflicts.

### Building the Standalone Version

From the project root (after installing build tools in a clean environment):

```bash
pip install pyinstaller
python build.py
```

- **Windows**: Produces `dist/JamiesApp.exe` (onefile). Copy and run anywhere.
- **macOS**: Produces `dist/JamiesApp.app` bundle. Drag to Applications or run directly.

The build script automatically:
- Bundles all Python code, data files (tools.json), and dependencies.
- Produces a self-contained binary with its own Python runtime (eliminates system Python / library conflicts).
- Works for both platforms from the same source tree.

### Running the Packaged App
- Windows: Double-click `JamiesApp.exe` or `run.bat` (the latter still works in source form).
- macOS: Double-click `JamiesApp.app`. On first run you may need to right-click → Open (Gatekeeper).
- The local web dashboard, job planner, control state model, and full DNC/backup features are all included.

**Important for maximum compatibility**:
- Build on a machine that matches (or is older than) your target shop computers.
- Serial drivers (USB-to-RS232) are still the user's responsibility — the app only talks to whatever ports the OS exposes.
- On macOS, the .app is a proper bundle; the web dashboard can still be reached from iPhone/iPad on the shop network.
- No Python installation or virtualenv is required on the final machine. This greatly reduces "new software conflicts."

See the `build.py` file header for detailed notes on onefile vs onedir, hidden imports, and platform-specific gotchas.

The combination of a robust local web dashboard + cross-platform standalone binaries makes the tool practical on any Windows or macOS laptop in the shop while keeping the heavy lifting (and the only Python dependency) inside the packaged artifact.

## 14. Disclaimer

This software is provided for use with the specified machine and control combination. It generates starting-point G-code only. The user is solely responsible for verifying all output on the physical machine, ensuring proper workholding, tooling, and adherence to all applicable safety standards and manufacturer recommendations.

No warranty is expressed or implied regarding suitability for any particular application or freedom from error.

---

For questions regarding operation or to report issues encountered on the machine, provide the exact parameters used, the generated program (both readable and compact forms if possible), and a description of the observed behavior.

**JamiesApp – Stable, professional tooling for reliable daily operation of the Kitamura Mycenter-0 with FANUC 0-Mate M.**

## 14. Disclaimer

This software is provided for use with the specified machine and control combination. It generates starting-point G-code only. The user is solely responsible for verifying all output on the physical machine, ensuring proper workholding, tooling, and adherence to all applicable safety standards and manufacturer recommendations.

No warranty is expressed or implied regarding suitability for any particular application or freedom from error.

---

For questions regarding operation or to report issues encountered on the machine, provide the exact parameters used, the generated program (both readable and compact forms if possible), and a description of the observed behavior.

**JamiesApp – Stable, modern tooling engineered specifically for reliable daily operation of the Kitamura Mycenter-0 with FANUC 0-Mate M.**
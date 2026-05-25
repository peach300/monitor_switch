# Monitor Switcher

A small Windows utility for switching monitor inputs between HDMI and DisplayPort from the system tray and from listening to USB connections.

Built to act as a software KVM to automatically switch between my HDMI (laptop) input and DisplayPort (desktop) input automatically when using a USB hub switch.

Powershell scripts are for my own env, using uv.

Huge thanks to kaleb422 for the app (writeValueToDisplay.exe) to issue commands to my displays, which do not work with ControlMyMonitor.
https://github.com/kaleb422/NVapi-write-value-to-monitor

## Features

- System tray icon with left-click toggle and right-click menu for manual switching.
- Uses NVAPI command helper binaries to switch monitor input on supported displays.
- Optional USB device-based auto-switching when trigger devices connect or disconnect.
- `--list-usb` mode to list connected USB devices for trigger configuration.

## Requirements

- Windows
- Python 3
- `pystray`
- `Pillow`
- `pyyaml`
- `wmi` (recommended for USB listing and monitoring)
- `writeValueToDisplay.exe` in the repo directory
- `pythonnet` / `pywin32` may be required for WMI COM event listeners.

## Setup

Update `monitor_switch_settings.yaml`:

- `nvapi.write_exe` should point to `writeValueToDisplay.exe`
- `monitors.indices` should list your monitor display indices
- `monitors.hdmi_cmd` / `monitors.dp_cmd` should contain the NVAPI command values for your display
- `usb.trigger_devices` is optional and configures USB-based auto-switch triggers

### List connected USB devices

```powershell
python monitor_switch_tray.py --list-usb
```

## License

MIT

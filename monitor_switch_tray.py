"""
Monitor Input Switcher - Desktop Tray App
==========================================
Sits in your system tray with quick-switch buttons.
Also runs the network listener so your laptop can trigger switches.
Polls monitors via NVapi to detect external input changes (OSD, etc).
Optionally auto-switches when specific USB devices connect/disconnect.

Setup:
1. pip install pystray Pillow keyboard (keyboard is optional)
2. Place writeValueToDisplay.exe and readValueFromDisplay.exe in the same folder
3. Run: pythonw monitor_switch_tray.py  (no console window)
   or:  python monitor_switch_tray.py   (with console for debugging)

USB auto-switch:
  python monitor_switch_tray.py --list-usb   (see connected devices)
  Then add device IDs to USB_TRIGGER_DEVICES in the config section.
  Optional: pip install wmi — for instant event detection vs polling.

Right-click the tray icon for options.
Left-click the tray icon to toggle between HDMI and DisplayPort.
"""

import subprocess
import socket
import threading
import time
import sys
import os
import wmi

try:
    import yaml
except ImportError:
    print("Missing dependency: pip install pyyaml")
    sys.exit(1) 

try:
    import pystray
    from PIL import Image, ImageDraw
except ImportError:
    print("Missing dependencies. pip install pystray Pillow")
    sys.exit(1) 

# ============================================================
# CONFIGURATION
# ============================================================

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SETTINGS_FILE = os.path.join(SCRIPT_DIR, "monitor_switch_settings.yaml")
 
def load_config():
    if not os.path.exists(SETTINGS_FILE):
        print(f"[!] Settings file not found: {SETTINGS_FILE}")
        print("    Create it from the provided monitor_switch_settings.yaml template.")
        sys.exit(1) 
    with open(SETTINGS_FILE, "r") as f:
        return yaml.safe_load(f)

cfg = load_config()

NVAPI_WRITE_EXE = os.path.join(SCRIPT_DIR, cfg["nvapi"]["write_exe"])

HDMI_CMD        = tuple(cfg["monitors"]["hdmi_cmd"])
DP_CMD          = tuple(cfg["monitors"]["dp_cmd"])
READ_CMD        = (cfg["monitors"]["dp_cmd"][1], cfg["monitors"]["dp_cmd"][2])  # command_code, register
F4_VALUES_HDMI  = set(cfg["monitors"]["f4_values_hdmi"])
F4_VALUES_DP    = set(cfg["monitors"]["f4_values_dp"])
POLL_INTERVAL   = cfg["monitors"]["poll_interval"]

MONITOR_INDICES = cfg["monitors"]["indices"]

USB_TRIGGER_ENABLED  = cfg["usb"]["enabled"]
USB_TRIGGER_DEVICES  = cfg["usb"]["trigger_devices"]
USB_CONNECT_INPUT    = cfg["usb"]["connect_input"]
USB_DISCONNECT_INPUT = cfg["usb"]["disconnect_input"]
USB_SWITCH_DELAY     = cfg["usb"]["switch_delay"]

# ============================================================
# STATE
# ============================================================

current_input = "dp"  # Track which input is active ("dp" or "hdmi")
tray_icon = None


# ============================================================
# TRAY ICON DRAWING
# ============================================================

def create_icon_image(active_input):
    size    = 64
    img     = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw    = ImageDraw.Draw(img)
    is_dp   = active_input.lower() == "dp"
    bg      = "#2d8a4e" if is_dp else "#2563eb"
    body    = (30, 30, 30, 230)
    screen  = (140, 210, 255, 220)
    shine   = (255, 255, 255, 50)

    # background
    draw.rounded_rectangle([2, 2, 62, 62], radius=8, fill=bg)

    if is_dp:
        # monitor bezel
        draw.rounded_rectangle([8, 8, 56, 42], radius=4, fill=body)
        # screen
        draw.rectangle([11, 11, 53, 39], fill=screen)
        # stand neck
        draw.rectangle([29, 42, 35, 51], fill=body)
        # stand base
        draw.rounded_rectangle([20, 51, 44, 55], radius=3, fill=body)

    else:
        # laptop

        # lid bezel
        draw.rounded_rectangle([9, 8, 55, 36], radius=4, fill=body)
        # screen
        draw.rectangle([12, 11, 52, 33], fill=screen)
        # hinge gap (thin darker line)
        draw.rectangle([9, 36, 55, 38], fill=(15, 15, 15, 200))
        # keyboard base
        draw.rounded_rectangle([7, 38, 57, 53], radius=3, fill=body)
        # keyboard rows — three rows of keys suggested
        for row_y in [41, 45, 49]:
            for col_x in range(11, 52, 6):
                draw.rounded_rectangle([col_x, row_y, col_x + 4, row_y + 3], radius=1, fill=(70, 70, 70, 200))

    return img


# ============================================================
# MONITOR SWITCHING (write via NVapi)
# ============================================================

def switch_monitors(target):
    """Switch all monitors to the given input."""
    global current_input

    if target == "hdmi":
        cmd_args = HDMI_CMD
    elif target == "dp":
        cmd_args = DP_CMD
    else:
        return False

    for idx in MONITOR_INDICES:
        cmd = [NVAPI_WRITE_EXE, str(idx), cmd_args[0], cmd_args[1], cmd_args[2]]
        try:
            subprocess.run(cmd, capture_output=True, text=True, timeout=5)
        except Exception as e:
            print(f"Error switching monitor {idx}: {e}")
            return False

    current_input = target
    update_tray_icon()
    return True


def toggle_input():
    """Toggle between HDMI and DP."""
    if current_input == "dp":
        switch_monitors("hdmi")
    else:
        switch_monitors("dp")

# ============================================================
# USB DEVICE MONITORING (auto-switch on connect/disconnect)
# ============================================================

def list_usb_devices():
    """List all connected USB devices. Useful for finding device IDs."""
    try:
        c = wmi.WMI()
        devices = c.Win32_PnPEntity(PNPClass="USB")
        print("\n=== Connected USB Devices ===")
        for d in sorted(devices, key=lambda x: x.Name or ""):
            print(f"  Name: {d.Name}")
            print(f"    ID: {d.DeviceID}")
            print()
        print(f"Total: {len(devices)} USB devices")
        print("=" * 35)
    except Exception as e:
        print(f"Error listing devices: {e}")


def check_usb_device_present(device_match):
    """Check if a USB device matching the given string is currently connected."""
    try:
        c = wmi.WMI()
        devices = c.Win32_PnPEntity(PNPClass="USB")
        name = device_match.get("name", "");
        expected = device_match.get("count", 1);
        count = sum(1 for device in devices if name in device.DeviceID)
        print(f"[usb] Found {count} devices matching name {name} (requires {expected})")
        return count == expected
    except Exception:
        return False


def any_trigger_device_connected():
    """Check if any of the configured USB trigger devices are present."""
    for device in USB_TRIGGER_DEVICES:
        if check_usb_device_present(device):
            return True
    return False


def watch_usb_events():
    """Watch for USB connect/disconnect events and trigger input switches."""
    if not USB_TRIGGER_ENABLED:
        return

    if not USB_TRIGGER_DEVICES:
        print("[usb] No trigger devices configured — USB auto-switch disabled.")
        print("      Run with --list-usb to see connected devices,")
        print("      then add device IDs to USB_TRIGGER_DEVICES in the config.")
        return

    device_list = ", ".join(device["name"] for device in USB_TRIGGER_DEVICES)
    print(f"[usb] Watching for: {device_list}")
    print(f"[usb] Connect → {USB_CONNECT_INPUT.upper()} | Disconnect → {USB_DISCONNECT_INPUT.upper()}")

    # COM-based WMI event query
    try:
        import win32com.client
        print("[usb] Using COM WMI event listener")

        def wmi_event_loop():
            import pythoncom
            pythoncom.CoInitialize()
            try:
                locator = win32com.client.Dispatch("WbemScripting.SWbemLocator")
                service = locator.ConnectServer(".", "root\\cimv2")

                # Watch for any device change events (arrival + removal)
                watcher = service.ExecNotificationQuery(
                    "SELECT * FROM __InstanceOperationEvent WITHIN 2 "
                    "WHERE TargetInstance ISA 'Win32_PnPEntity'"
                )

                while True:
                    try:
                        event = watcher.NextEvent(5000)  # 5s timeout
                        event_class = event.Path_.Class

                        if event_class in ("__InstanceCreationEvent", "__InstanceDeletionEvent"):
                            time.sleep(USB_SWITCH_DELAY)

                            is_connected = any_trigger_device_connected()
                            if is_connected and current_input != USB_CONNECT_INPUT:
                                print(f"[usb] Trigger device connected — switching to {USB_CONNECT_INPUT.upper()}")
                                switch_monitors(USB_CONNECT_INPUT)
                            elif not is_connected and current_input != USB_DISCONNECT_INPUT:
                                print(f"[usb] Trigger devices disconnected — switching to {USB_DISCONNECT_INPUT.upper()}")
                                switch_monitors(USB_DISCONNECT_INPUT)

                    except Exception as e:
                        err_str = str(e)
                        if "timed out" in err_str.lower() or "-2147209215" in err_str:
                            continue  # Normal timeout, keep waiting
                        print(f"[usb] Event error: {e}")
                        time.sleep(5)
            finally:
                pythoncom.CoUninitialize()

        threading.Thread(target=wmi_event_loop, daemon=True).start()
        return

    except ImportError:
        pass

# ============================================================
# TRAY APP
# ============================================================

def update_tray_icon():
    """Refresh the tray icon to reflect current state."""
    global tray_icon
    if tray_icon:
        tray_icon.icon = create_icon_image(current_input)
        labels = {"dp": "DisplayPort (desktop)", "hdmi": "HDMI (laptop)"}
        tray_icon.title = f"Monitor Switcher — {labels.get(current_input, '?')}"


def quit_app(*args):
    """Clean shutdown."""
    global tray_icon
    if tray_icon:
        tray_icon.stop()


def get_local_ip():
    """Get local network IP for display."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "unknown"


def build_menu():
    """Build the right-click context menu."""
    return pystray.Menu(
        pystray.MenuItem(
            lambda item: f"● DisplayPort (desktop)" if current_input == "dp" else "  DisplayPort (desktop)",
            lambda: switch_monitors("dp"),
        ),
        pystray.MenuItem(
            lambda item: f"● HDMI (laptop)" if current_input == "hdmi" else "  HDMI (laptop)",
            lambda: switch_monitors("hdmi"),
        ),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Quit", quit_app),
    )


def on_tray_click(icon, item):
    """Left-click the tray icon to toggle."""
    toggle_input()


def main():
    global tray_icon

    # Handle --list-usb flag
    if "--list-usb" in sys.argv:
        list_usb_devices()
        sys.exit(0)

    print("=" * 40)
    print("  Monitor Input Switcher")
    print("=" * 40)

    # Sanity checks
    if not os.path.exists(NVAPI_WRITE_EXE):
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(
                0,
                f"writeValueToDisplay.exe not found!\n\nExpected at:\n{NVAPI_WRITE_EXE}\n\n"
                f"Download from:\nhttps://github.com/kaleb422/NVapi-write-value-to-monitor",
                "Monitor Switcher — Setup Error",
                0x10
            )
        except Exception:
            print(f"[!] ERROR: {NVAPI_WRITE_EXE} not found")
        sys.exit(1)

    # Start background thread
    threading.Thread(target=watch_usb_events, daemon=True).start()

    print()

    # Create and run tray icon
    tray_icon = pystray.Icon(
        name="monitor_switcher",
        icon=create_icon_image(current_input),
        title="Monitor Switcher — DisplayPort (desktop)",
        menu=build_menu(),
    )

    tray_icon.default_action = on_tray_click
    tray_icon.run()


if __name__ == "__main__":
    main()
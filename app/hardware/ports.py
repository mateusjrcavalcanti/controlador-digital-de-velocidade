"""Enumerate USB serial choices without opening or probing the devices."""
from serial.tools import list_ports


def available_ports():
    choices=[]
    for port in list_ports.comports():
        if port.vid is None and not port.device.startswith(('/dev/ttyACM','/dev/cu.usb','/dev/ttyUSB')):
            continue
        choices.append({'device':port.device, 'description':port.description or 'USB serial',
                        'preferred':port.vid in (0x0483,0x1209)})
    return sorted(choices,key=lambda port:(not port['preferred'],port['device']))

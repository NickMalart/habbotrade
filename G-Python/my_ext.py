import sys, time
from g_python.gextension import Extension
from g_python.hpacket import HPacket
from g_python.hmessage import Direction

extension_info = {"title":"MyExt","description":"desc","version":"1.0","author":"you"}
ext = Extension(extension_info, sys.argv)

ext.on_event('init', lambda: print('Initialized with G-Earth'))
ext.on_event('connection_start', lambda: print('Connected:', ext.connection_info))
ext.on_event('connection_end', lambda: print('Disconnected'))

def all_packets(msg):
    print(msg.packet.g_string(ext))

ext.intercept(Direction.TO_CLIENT, all_packets)
ext.intercept(Direction.TO_SERVER, all_packets)

ext.start()

try:
    while True:
        time.sleep(1)
except KeyboardInterrupt:
    ext.stop()
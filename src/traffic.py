import os
import time
from dotenv import load_dotenv
from pysnmp.hlapi import *
from netmiko import ConnectHandler

load_dotenv()

ROUTER_IP = os.getenv('ROUTER_IP', '192.168.1.1')
ROUTER_USER = os.getenv('ROUTER_USER', 'admin')
ROUTER_PASS = os.getenv('ROUTER_PASS', '')
ROUTER_SECRET = os.getenv('ROUTER_SECRET', '')
COMMUNITY = os.getenv('SNMP_COMMUNITY', 'public')

IFACE_NAME = "FastEthernet1/1"
IFACE_OID_INDEX = 3
OID_OUT_OCTETS = f'1.3.6.1.2.1.2.2.1.16.{IFACE_OID_INDEX}'

THRESHOLD_BPS = 500 * 1024
NORMAL_COST = 1
HIGH_COST = 1000
RESET_TIME = 180

CURRENT_STATE = 'NORMAL'
REROUTE_START_TIME = 0
last_octets = 0

print(f"--- Traffic Manager Started on {ROUTER_IP} ---")
print(f"--- Monitoring OUTBOUND Traffic on: {IFACE_NAME} ---")

def get_snmp_bytes():
    try:
        iterator = getCmd(SnmpEngine(), CommunityData(COMMUNITY),
                          UdpTransportTarget((ROUTER_IP, 161), timeout=1, retries=1),
                          ContextData(), ObjectType(ObjectIdentity(OID_OUT_OCTETS)))
        errorIndication, errorStatus, errorIndex, varBinds = next(iterator)
        if errorIndication or errorStatus: return None
        return int(varBinds[0][1])
    except: return None

def set_ospf_cost(cost):
    print(f"Connecting to router to set OSPF Cost = {cost}...")
    device = {
        'device_type': 'cisco_ios', 'host': ROUTER_IP,
        'username': ROUTER_USER, 'password': ROUTER_PASS, 'secret': ROUTER_SECRET,
    }
    try:
        net = ConnectHandler(**device)
        net.enable()
        cmds = [
            f'interface {IFACE_NAME}',
            f'ip ospf cost {cost}',
            'end'
        ]
        net.send_config_set(cmds)
        net.disconnect()
        print(f"Success! {IFACE_NAME} cost set to {cost}.")
        return True
    except Exception as e:
        print(f"Error setting cost: {e}")
        return False

try:
    while True:
        current_octets = get_snmp_bytes()
        
        speed_bps = 0
        if last_octets != 0 and current_octets is not None:
            delta = current_octets - last_octets
            if delta >= 0:
                speed_bps = (delta * 8) / 5
        
        if current_octets is not None:
            last_octets = current_octets

        print(f"Traffic on {IFACE_NAME}: {speed_bps/1024:.1f} Kbps | State: {CURRENT_STATE}")

        if CURRENT_STATE == 'NORMAL':
            if speed_bps > THRESHOLD_BPS:
                print(f"ALARM! Traffic Surge Detected ({speed_bps/1024:.0f} Kbps)!")
                print(f"Rerouting traffic via backup path (Cost {HIGH_COST})...")
                
                if set_ospf_cost(HIGH_COST):
                    CURRENT_STATE = 'REROUTED'
                    REROUTE_START_TIME = time.time()
                    print(f"Waiting {RESET_TIME} seconds before reverting...")

        elif CURRENT_STATE == 'REROUTED':
            elapsed_time = time.time() - REROUTE_START_TIME
            remaining = RESET_TIME - elapsed_time
            
            if remaining <= 0:
                print("Time is up! Reverting to primary path...")
                if set_ospf_cost(NORMAL_COST):
                    CURRENT_STATE = 'NORMAL'
                    print("Network Restored to Normal State.")
            else:
                print(f"Cool-down mode active. {int(remaining)}s remaining...")

        time.sleep(5)

except KeyboardInterrupt:
    print("\nStopped.")
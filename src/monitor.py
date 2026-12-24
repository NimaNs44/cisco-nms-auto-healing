import os
import time
from dotenv import load_dotenv
from influxdb import InfluxDBClient
from pysnmp.hlapi import *
from netmiko import ConnectHandler

load_dotenv()

ROUTER_IP = os.getenv('ROUTER_IP', '192.168.1.1')
ROUTER_USER = os.getenv('ROUTER_USER', 'admin')
ROUTER_PASS = os.getenv('ROUTER_PASS', '')
ROUTER_SECRET = os.getenv('ROUTER_SECRET', '')
COMMUNITY = os.getenv('SNMP_COMMUNITY', 'public')
DB_HOST = os.getenv('INFLUX_HOST', 'localhost')
DB_PORT = int(os.getenv('INFLUX_PORT', '8086'))
DB_NAME = os.getenv('INFLUX_DB', 'netman')

OID_CPU = '1.3.6.1.4.1.9.2.1.58.0'
OID_MEM_USED = '1.3.6.1.4.1.9.9.48.1.1.1.5.1'
OID_MEM_FREE = '1.3.6.1.4.1.9.9.48.1.1.1.6.1'

OID_IF_STATUS = '1.3.6.1.2.1.2.2.1.8'
OID_IF_IN_OCTETS = '1.3.6.1.2.1.2.2.1.10'
OID_IF_OUT_OCTETS = '1.3.6.1.2.1.2.2.1.16'
OID_IF_IN_PKTS = '1.3.6.1.2.1.2.2.1.11'
OID_IF_OUT_PKTS = '1.3.6.1.2.1.2.2.1.17'

INTERFACES = {
    1: "Fa0/0",
    2: "Fa1/0",
    3: "Fa1/1"
}

THRESHOLD_CPU = 50
THRESHOLD_MEM = 80
THRESHOLD_BW = 500 * 1024

last_counters = {}

print(f"Monitoring & Auto-Healing Target: {ROUTER_IP}")

db_client = InfluxDBClient(host=DB_HOST, port=DB_PORT)
db_client.switch_database(DB_NAME)

def get_snmp_data(oid):
    try:
        iterator = getCmd(SnmpEngine(),
                          CommunityData(COMMUNITY),
                          UdpTransportTarget((ROUTER_IP, 161), timeout=1, retries=1),
                          ContextData(),
                          ObjectType(ObjectIdentity(oid)))
        errorIndication, errorStatus, errorIndex, varBinds = next(iterator)
        if errorIndication or errorStatus:
            return None
        return int(varBinds[0][1])
    except:
        return None

def heal_interface(interface_name):
    print(f"ALARM: Interface {interface_name} is DOWN! Attempting Auto-Fix...")
    
    cisco_device = {
        'device_type': 'cisco_ios',
        'host': ROUTER_IP,
        'username': ROUTER_USER,
        'password': ROUTER_PASS,
        'secret': ROUTER_SECRET,
    }

    try:
        net_connect = ConnectHandler(**cisco_device)
        net_connect.enable()
        
        config_commands = [
            f'interface {interface_name}',
            'no shutdown',
            'description AUTO_HEALED_BY_PYTHON'
        ]
        output = net_connect.send_config_set(config_commands)
        print(f"Repair Command Sent to {interface_name}!")
        
        net_connect.disconnect()

        db_client.write_points([{
            "measurement": "healing_events",
            "tags": {"device": "R1", "action": "Auto-Fix"},
            "fields": {"status": 1, "message": f"Interface {interface_name} restored"}
        }])
        
    except Exception as e:
        print(f"Auto-Healing Failed: {e}")

try:
    while True:
        cpu = get_snmp_data(OID_CPU)
        mem_used = get_snmp_data(OID_MEM_USED)
        mem_free = get_snmp_data(OID_MEM_FREE)

        mem_percent = 0
        if mem_used and mem_free:
            total_mem = mem_used + mem_free
            if total_mem > 0:
                mem_percent = (mem_used / total_mem) * 100

        if cpu is not None:
            db_client.write_points([{
                "measurement": "system_stats",
                "tags": {"device": "R1"},
                "fields": {"cpu": float(cpu), "memory": float(mem_percent)}
            }])

        for idx, name in INTERFACES.items():
            status = get_snmp_data(f"{OID_IF_STATUS}.{idx}")
            in_bytes = get_snmp_data(f"{OID_IF_IN_OCTETS}.{idx}")
            out_bytes = get_snmp_data(f"{OID_IF_OUT_OCTETS}.{idx}")
            in_pkts = get_snmp_data(f"{OID_IF_IN_PKTS}.{idx}")
            out_pkts = get_snmp_data(f"{OID_IF_OUT_PKTS}.{idx}")

            current_speed_bps = 0
            if status is not None:
                if name in last_counters and in_bytes is not None:
                    delta = in_bytes - last_counters[name]
                    if delta >= 0:
                        current_speed_bps = (delta * 8) / 5
                
                if in_bytes is not None:
                    last_counters[name] = in_bytes

                db_client.write_points([{
                    "measurement": "interface_stats",
                    "tags": {
                        "device": "R1",
                        "interface_name": name,
                        "interface_index": str(idx)
                    },
                    "fields": {
                        "status": int(status),
                        "in_octets": int(in_bytes) if in_bytes else 0,
                        "out_octets": int(out_bytes) if out_bytes else 0,
                        "in_packets": int(in_pkts) if in_pkts else 0,
                        "out_packets": int(out_pkts) if out_pkts else 0,
                        "speed_bps": float(current_speed_bps)
                    }
                }])

                if status == 2:
                    heal_interface(name)

                if current_speed_bps > THRESHOLD_BW:
                    alert_msg = f"High Traffic on {name}: {current_speed_bps/1024:.1f} Kbps"
                    print(f"ALERT: {alert_msg}")
                    db_client.write_points([{
                        "measurement": "system_alerts",
                        "tags": {"device": "R1", "type": "Traffic"},
                        "fields": {
                            "level": "WARNING", 
                            "message": alert_msg, 
                            "value": int(current_speed_bps)
                        }
                    }])

        if cpu is not None and cpu > THRESHOLD_CPU:
            alert_msg = f"High CPU: {cpu}%"
            print(f"ALERT: {alert_msg}")
            db_client.write_points([{
                "measurement": "system_alerts",
                "tags": {"device": "R1", "type": "CPU"},
                "fields": {
                    "level": "CRITICAL", 
                    "message": alert_msg, 
                    "value": int(cpu)
                }
            }])
            
        if mem_percent > THRESHOLD_MEM:
            alert_msg = f"High Memory: {mem_percent:.1f}%"
            print(f"ALERT: {alert_msg}")
            db_client.write_points([{
                "measurement": "system_alerts",
                "tags": {"device": "R1", "type": "RAM"},
                "fields": {
                    "level": "WARNING", 
                    "message": alert_msg, 
                    "value": int(mem_percent)
                }
            }])

        print(f"Update: CPU={cpu}% | MEM={mem_percent:.1f}%")
        time.sleep(5)

except KeyboardInterrupt:
    print("\nStopped.")
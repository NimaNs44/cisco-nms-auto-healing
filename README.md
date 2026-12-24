<div align="center">

# Cisco Network Monitoring, Auto-Healing & Dynamic OSPF Rerouting

**Automated Network Management System (NMS) built with Python, SNMP, Netmiko, and InfluxDB for GNS3 Cisco IOS environments**

<p>
  <a href="README.md"><b>🇬🇧 English</b></a> &nbsp;|&nbsp;
  <a href="README.fa.md">🇮🇷 فارسی (Persian)</a>
</p>

<p>
  <img src="https://img.shields.io/badge/Python-3.8%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.8+">
  <img src="https://img.shields.io/badge/Cisco%20IOS-7200%20v15.2-1BA0D7?style=flat-square&logo=cisco&logoColor=white" alt="Cisco IOS">
  <img src="https://img.shields.io/badge/Database-InfluxDB%201.x-22ADF6?style=flat-square&logo=influxdb&logoColor=white" alt="InfluxDB">
  <img src="https://img.shields.io/badge/Automation-SNMP%20%7C%20Netmiko-orange?style=flat-square" alt="SNMP | Netmiko">
  <img src="https://img.shields.io/badge/License-MIT-green?style=flat-square" alt="MIT License">
</p>

</div>

---

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Features](#features)
- [Repository Structure](#repository-structure)
- [Environment Setup](#environment-setup)
- [Usage](#usage)
- [Thresholds & Metrics](#thresholds--metrics)
- [Author & License](#author--license)

---

## Overview

This project implements a centralized **Network Management System (NMS)** designed for a **GNS3 (Client-Server)** lab running a **Cisco 7200 (IOS v15.2)** core router. Beyond passive telemetry, it closes the automation loop with:

1. **Real-Time Telemetry & Alerting (`src/monitor.py`)** — polls CPU, RAM, and interface metrics via SNMP every 5 seconds and stores them in **InfluxDB**.
2. **Self-Healing (`src/monitor.py`)** — automatically detects `DOWN` interfaces and restores them via SSH (`no shutdown`) using **Netmiko**.
3. **Dynamic OSPF Traffic Engineering (`src/traffic.py`)** — detects outbound congestion on `FastEthernet1/1`, raises its OSPF cost to steer traffic onto a backup path, and reverts after a cool-down period.

---

## Architecture

```mermaid
flowchart LR
    R["Cisco 7200 Router<br/>(IOS v15.2 in GNS3 VM)"]
    M["src/monitor.py<br/>(SNMP Poller & Self-Healer)"]
    T["src/traffic.py<br/>(OSPF Traffic Manager)"]
    DB[("InfluxDB<br/>(netman DB)")]

    R -- "SNMP (CPU, RAM, Interfaces)" --> M
    M -- "SSH / Netmiko<br/>(no shutdown)" --> R
    M -- "Write KPIs & Alerts" --> DB

    R -- "SNMP (Fa1/1 OutOctets)" --> T
    T -- "SSH / Netmiko<br/>(ip ospf cost)" --> R
```

---

## Features

- **SNMP Telemetry Collection**
  - Cisco CPU utilization (`1.3.6.1.4.1.9.2.1.58.0`)
  - Cisco memory pool usage (`1.3.6.1.4.1.9.9.48.1.1.1.5.1` / `.6.1`)
  - Interface status, octet counters, packet counters, and calculated bandwidth (`Fa0/0`, `Fa1/0`, `Fa1/1`)
- **Time-Series Storage in InfluxDB**
  - `system_stats` — CPU & RAM utilization
  - `interface_stats` — interface status, counters, and speed (`bps`)
  - `system_alerts` — threshold violations (`CRITICAL` / `WARNING`)
  - `healing_events` — audit log of automated interface recoveries
- **Self-Healing Automation**
  - Automatically brings `DOWN` (`status == 2`) interfaces back up with `no shutdown` and labels them `AUTO_HEALED_BY_PYTHON`.
- **Dynamic OSPF Rerouting**
  - Monitors outbound traffic on `FastEthernet1/1`
  - Switches `ip ospf cost` from `1` → `1000` when traffic exceeds `500 Kbps`
  - Automatically restores `ip ospf cost 1` after a `180 s` cool-down period

---

## Repository Structure

```text
.
├── src/
│   ├── monitor.py             # SNMP monitoring, InfluxDB logging & auto-healing
│   └── traffic.py             # Dynamic OSPF cost rerouting based on traffic load
├── docs/
│   └── technical_report.pdf   # Full technical report (Persian)
├── .env.example               # Template for router & InfluxDB environment variables
├── .gitignore
├── LICENSE                    # MIT License
├── requirements.txt           # Python dependencies
├── README.md                  # English documentation
└── README.fa.md               # Persian documentation
```

---

## Environment Setup

### Prerequisites
- **Python 3.8+**
- **InfluxDB 1.x** running with a database named `netman`
- A Cisco IOS router (or **GNS3** lab with Cisco 7200) configured with:
  - SNMP enabled (matching `SNMP_COMMUNITY`)
  - SSH enabled with privileged credentials

### Installation

1. **Install Python dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

2. **Configure environment variables:**
   ```bash
   cp .env.example .env
   ```
   Edit `.env` with your router IP, SSH credentials, SNMP community, and InfluxDB host/port:
   ```env
   ROUTER_IP=192.168.1.1
   ROUTER_USER=admin
   ROUTER_PASS=your_password_here
   ROUTER_SECRET=your_enable_secret_here
   SNMP_COMMUNITY=public
   INFLUX_HOST=localhost
   INFLUX_PORT=8086
   INFLUX_DB=netman
   ```

3. **Create the InfluxDB database** *(if not already created)*:
   ```sql
   CREATE DATABASE netman
   ```

---

## Usage

Run the monitoring & auto-healing service:
```bash
python src/monitor.py
```

Run the dynamic OSPF traffic manager (in a separate terminal):
```bash
python src/traffic.py
```

Press `Ctrl+C` to stop either script gracefully.

---

## Thresholds & Metrics

| Parameter | Default Value | Script | Action |
| :--- | :---: | :---: | :--- |
| `THRESHOLD_CPU` | `50%` | `src/monitor.py` | Logs `CRITICAL` alert to `system_alerts` |
| `THRESHOLD_MEM` | `80%` | `src/monitor.py` | Logs `WARNING` alert to `system_alerts` |
| `THRESHOLD_BW` | `500 Kbps` | `src/monitor.py` | Logs `WARNING` alert to `system_alerts` |
| Interface `status == 2` | `DOWN` | `src/monitor.py` | Sends `no shutdown` & logs to `healing_events` |
| `THRESHOLD_BPS` | `500 Kbps` | `src/traffic.py` | Sets `ip ospf cost 1000` on `FastEthernet1/1` |
| `RESET_TIME` | `180 s` | `src/traffic.py` | Reverts `ip ospf cost 1` after cool-down |

---

## Author & License

- **Author:** Nima Nazemi — *Network Management Course Project*
- **Technical Report:** [`docs/technical_report.pdf`](docs/technical_report.pdf)
- **License:** Distributed under the [MIT License](LICENSE).

<div dir="rtl">

<div align="center">

# سیستم مانیتورینگ، خودترمیمی و مهندسی ترافیک پویای OSPF (سیسکو)

**سامانه خودکار مدیریت شبکه (NMS) مبتنی بر پایتون، SNMP، Netmiko و InfluxDB برای محیط‌های GNS3 و روترهای Cisco IOS**

<p>
  <a href="README.md">🇬🇧 English</a> &nbsp;|&nbsp;
  <a href="README.fa.md"><b>🇮🇷 فارسی (Persian)</b></a>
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

## فهرست مطالب

- [معرفی پروژه](#معرفی-پروژه)
- [معماری سیستم](#معماری-سیستم)
- [قابلیت‌های کلیدی](#قابلیت‌های-کلیدی)
- [ساختار مخزن](#ساختار-مخزن)
- [نصب و راه‌اندازی](#نصب-و-راه‌اندازی)
- [نحوه اجرا](#نحوه-اجرا)
- [آستانه‌ها و متریک‌ها](#آستانه‌ها-و-متریک‌ها)
- [نویسنده و لایسنس](#نویسنده-و-لایسنس)

---

## معرفی پروژه

این پروژه یک **سیستم مدیریت شبکه (NMS) متمرکز** برای محیط آزمایشگاهی **GNS3 (معماری Client-Server با GNS3 VM)** روی روتر **Cisco 7200 (نسخه IOS 15.2)** است. این سامانه علاوه بر پایش سنتی، حلقه اتوماسیون شبکه را با قابلیت‌های زیر کامل می‌کند:

1. **مانیتورینگ لحظه‌ای و ثبت هشدار (`src/monitor.py`)** — جمع‌آوری مصرف CPU، RAM و آمار اینترفیس‌ها با **SNMP** هر ۵ ثانیه و ذخیره‌سازی در **InfluxDB**.
2. **خودترمیمی — Self-Healing (`src/monitor.py`)** — تشخیص خودکار اینترفیس‌های `DOWN` و بازگرداندن آن‌ها با دستور `no shutdown` از طریق SSH و **Netmiko**.
3. **مهندسی ترافیک پویای OSPF (`src/traffic.py`)** — پایش ترافیک خروجی اینترفیس `FastEthernet1/1`، افزایش هزینه OSPF برای هدایت ترافیک به مسیر پشتیبان در زمان ازدحام، و بازگشت خودکار پس از دوره خنک‌سازی (Cool-down).

---

## معماری سیستم

<div dir="ltr">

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

</div>

---

## قابلیت‌های کلیدی

- **جمع‌آوری تله‌متری با SNMP**
  - میزان مصرف پردازنده سیسکو (`1.3.6.1.4.1.9.2.1.58.0`)
  - میزان مصرف حافظه RAM (`1.3.6.1.4.1.9.9.48.1.1.1.5.1` / `.6.1`)
  - وضعیت، شمارنده بایت و پکت و سرعت لحظه‌ای اینترفیس‌ها (`Fa0/0`، `Fa1/0`، `Fa1/1`)
- **ذخیره‌سازی سری زمانی در InfluxDB**
  - `system_stats` — مصرف CPU و RAM
  - `interface_stats` — وضعیت، شمارنده‌ها و پهنای باند مصرفی (`bps`)
  - `system_alerts` — هشدارهای عبور از آستانه (`CRITICAL` / `WARNING`)
  - `healing_events` — لاگ عملیات ترمیم خودکار اینترفیس‌ها
- **ترمیم خودکار (Auto-Healing)**
  - فعال‌سازی مجدد اینترفیس‌های قطع‌شده (`status == 2`) با دستور `no shutdown` و ثبت توضیح `AUTO_HEALED_BY_PYTHON`.
- **تغییر مسیر پویای OSPF**
  - پایش ترافیک خروجی `FastEthernet1/1`
  - تغییر `ip ospf cost` از `1` به `1000` در صورت عبور ترافیک از `500 Kbps`
  - بازگشت خودکار به `ip ospf cost 1` پس از گذشت `180` ثانیه

---

## ساختار مخزن

<div dir="ltr">

```text
.
├── src/
│   ├── monitor.py             # پایش SNMP، ثبت در InfluxDB و خودترمیمی اینترفیس
│   └── traffic.py             # مدیریت پویای هزینه OSPF بر اساس بار ترافیکی
├── docs/
│   └── technical_report.pdf   # گزارش فنی کامل پروژه
├── .env.example               # قالب متغیرهای محیطی روتر و InfluxDB
├── .gitignore
├── LICENSE                    # لایسنس MIT
├── requirements.txt           # وابستگی‌های پایتون
├── README.md                  # مستندات انگلیسی
└── README.fa.md               # مستندات فارسی
```

</div>

---

## نصب و راه‌اندازی

### پیش‌نیازها
- **Python 3.8+**
- **InfluxDB 1.x** با دیتابیس `netman`
- یک روتر سیسکو (یا محیط شبیه‌سازی **GNS3** با Cisco 7200) دارای:
  - سرویس SNMP فعال (هماهنگ با `SNMP_COMMUNITY`)
  - سرویس SSH فعال با سطح دسترسی `enable`

### مراحل نصب

۱. نصب کتابخانه‌های پایتون:

<div dir="ltr">

```bash
pip install -r requirements.txt
```

</div>

۲. کپی و تکمیل فایل متغیرهای محیطی:

<div dir="ltr">

```bash
cp .env.example .env
```

</div>

مقادیر `.env` را متناسب با محیط خود تنظیم کنید:

<div dir="ltr">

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

</div>

۳. ساخت دیتابیس در InfluxDB (در صورت نبودن):

<div dir="ltr">

```sql
CREATE DATABASE netman
```

</div>

---

## نحوه اجرا

اجرای سرویس مانیتورینگ و خودترمیمی:

<div dir="ltr">

```bash
python src/monitor.py
```

</div>

اجرای سرویس مدیریت پویای ترافیک OSPF (در یک ترمینال جداگانه):

<div dir="ltr">

```bash
python src/traffic.py
```

</div>

برای توقف ایمن هر اسکریپت از `Ctrl+C` استفاده کنید.

---

## آستانه‌ها و متریک‌ها

| پارامتر | مقدار پیش‌فرض | اسکریپت | اقدام خودکار |
| :--- | :---: | :---: | :--- |
| `THRESHOLD_CPU` | `50%` | `src/monitor.py` | ثبت هشدار `CRITICAL` در `system_alerts` |
| `THRESHOLD_MEM` | `80%` | `src/monitor.py` | ثبت هشدار `WARNING` در `system_alerts` |
| `THRESHOLD_BW` | `500 Kbps` | `src/monitor.py` | ثبت هشدار `WARNING` در `system_alerts` |
| وضعیت `status == 2` | `DOWN` | `src/monitor.py` | ارسال `no shutdown` و ثبت در `healing_events` |
| `THRESHOLD_BPS` | `500 Kbps` | `src/traffic.py` | تنظیم `ip ospf cost 1000` روی `FastEthernet1/1` |
| `RESET_TIME` | `180 s` | `src/traffic.py` | بازگشت به `ip ospf cost 1` پس از Cool-down |

---

## نویسنده و لایسنس

- **نویسنده:** نیما ناظمی — *پروژه درس مدیریت شبکه*
- **گزارش فنی:** [`docs/technical_report.pdf`](docs/technical_report.pdf)
- **لایسنس:** این پروژه تحت مجوز [MIT License](LICENSE) منتشر شده است.

</div>

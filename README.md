# Captive Portal Setup Guide (OPNsense)

This guide describes how to set up two captive portals on OPNsense, including RADIUS authentication, vouchers, DHCP/DNS, traffic shaping and a voucher management GUI.

## Table of Contents

1. [OPNsense Installation and Initial Setup](#opnsense-installation-and-initial-setup)
2. [Configuring OPNsense](#configuring-opnsense)
   - [Option A: Restore the provided configuration file](#option-a-restore-the-provided-configuration-file)
   - [Option B: Manual configuration](#option-b-manual-configuration)
3. [Voucher API and Graphical Interface](#voucher-api-and-graphical-interface)

---

## OPNsense Installation and Initial Setup

1. Install OPNsense 26.7 and configure the VM with:
- **NAT network:** used to access the internet through the Virtual Machine Host `192.168.122.0/24`.
- **Shared network:** used to test the Secretaria Network, connected to a second VM `192.168.100.0/24`.
- **LAN network:** used to connect to the opnsense gui from the physical machine `192.168.101.0/24`.
- **Ethernet to USB Adapter passed through to the VM:** used to connect to the AP `192.168.2.0/24`.

2. In the console menu, choose option **2 (Set interface IP address)**:
   - Disable DHCP.
   - Assign only to the interface **LAN** the IP `192.168.101.2`.
   - Leave the rest as default

### Access Point (AP) Configuration

1. Disable DHCP on the AP.
2. Set the AP IP address to match the **Utilizadores** network subnet (`192.168.2.0/24`). We used `192.168.2.1`.

## Configuring OPNsense

There are two ways to configure OPNsense:

- **Option A:** restore the provided configuration file.
- **Option B:** configure everything manually (also useful if you have doubts about a setting, or if something is missing from the file).

> **Note:** The configuration file (`conf_opnsense.xml`) is not guaranteed to work as-is, since values such as IPs, ports and interfaces may differ between systems. The same thing applies to the manual configuration.
>
> When configuring manually, remember to click **Apply** at every step. Changes are not active otherwise.

### Option A: Restore the provided configuration file

Go to **System → Configuration → Backups** and restore the provided `conf_opnsense.xml` file.

### Option B: Manual configuration

#### Interfaces

**Interfaces → Assignments**: create 3 interfaces.

| Name        | Device | IPv4              | Type   | Notes                      |
|-------------|--------|-------------------|--------|----------------------------|
| WAN         | em0    | 192.168.122.2/24  | Static | IPv4 Gateway Rules: WAN_GW |
| Utilizadores| ue0    | 192.168.2.2/24    | Static |                            |
| Secretaria  | em1    | 192.168.100.2/24  | Static |                            |

> **Note:** Interfaces were configured directly in OPNsense using different devices. Device names and IPs may differ in your setup.

#### Groups and Users

**System → Access → Groups**: create 2 groups.

- `Secretariado`
- `Campistas`

**System → Access → Users**: create 2 test users.

| Username                  | Group        |
|---------------------------|--------------|
| secretaria@campismo.pt    | Secretariado |
| campista@campismo.pt      | Campistas    |

#### FreeRADIUS

1. **System → Firmware → Plugins**: enable *Click to view the community plugins*, then search and install `os-freeradius` (we used version 1.10.3_1).
2. **Services → FreeRADIUS → General**: enable the service.
3. **Services → FreeRADIUS → Users**: create a test user:
   - Name: `user1@campismo.pt`
4. **Services → FreeRADIUS → Clients**: create a client:
   - Name: `router`
   - Secret: `password`
   - IP Addr: `127.0.0.1`

#### Authentication Servers

**System → Access → Servers**: create 2 servers.

| Name                   | Type    | IP Addr   | Shared Secret |
|------------------------|---------|-----------|---------------|
| Voucher_Captive_Portal | Voucher | –         | –             |
| Server RADIUS          | Radius  | 127.0.0.1 | password      |

#### DNS and DHCP (Dnsmasq)

1. **Services → Unbound DNS** and **Services → OpenDNS**: disable both (they may be enabled by default).
2. **Services → Dnsmasq DNS & DHCP → General**:
   - Enable
   - Interfaces: `Secretaria` and `Utilizadores`
   - Listen port: `53`
3. **Services → Dnsmasq DNS & DHCP → Hosts**: create 2 hostnames.

   | Host | Domain             | IP Addr       |
   |------|--------------------|---------------|
   | `*`  | captiveportal.usr  | 192.168.2.2   |
   | `*`  | captiveportal.sec  | 192.168.100.2 |

4. **Services → Dnsmasq DNS & DHCP → DHCP ranges**: create 1 range per interface.

   | Interface    | Start Addr     | End Addr        | Subnet        |
   |--------------|----------------|-----------------|---------------|
   | Secretaria   | 192.168.100.128| 192.168.100.254 | 255.255.255.0 |
   | Utilizadores | 192.168.2.128  | 192.168.2.254   | 255.255.255.0 |

5. **Services → Dnsmasq DNS & DHCP → DHCP options**: create 1 option per interface.

   | Interface    | Option             | Type | Value                                     |
   |--------------|--------------------|------|-------------------------------------------|
   | Secretaria   | captive portal [114] | Set | `http://captiveportal.sec:8000/index.html` |
   | Utilizadores | captive portal [114] | Set | `http://captiveportal.usr:8000/index.html` |

6. **System → Settings → General**: set DNS Servers to `192.168.122.1`

#### Captive Portal

1. **Services → Captive Portal → Administration → Templates**: add the templates for the 2 captive portals. The files are provided as `opnsense-campistas.zip` and `opnsense-secretaria.zip`.
2. **Services → Captive Portal → Administration → Zones**: create 2 zones.

   | Setting                  | Captive Portal Utilizadores                          | Captive Portal Secretaria                            |
   |--------------------------|------------------------------------------------------|------------------------------------------------------|
   | Interface                | Utilizadores                                         | Secretaria                                           |
   | Authenticate using       | Local Database, Server RADIUS, Voucher_Captive_Portal | Local Database, Server RADIUS, Voucher_Captive_Portal |
   | Group restriction        | None (any group or no group can log in)              | Enforce group `Secretariado`                         |
   | Concurrent user logins   | Enabled                                              | Disabled                                             |
   | Hostname                 | captiveportal.usr                                    | captiveportal.sec                                    |
   | Template                 | campistas                                            | secretaria                                           |

#### Traffic Shaping

**Firewall → Shaper → Pipes**: create 2 pipes.

| Description | Bandwidth | Metric | Mask        |
|-------------|-----------|--------|-------------|
| Download    | 10        | Mbit/s | Destination |
| Upload      | 5         | Mbit/s | Source      |

**Firewall → Shaper → Rules**: create 2 rules.

| Interface | Protocol | Source          | Destination     | Target   |
|-----------|----------|-----------------|-----------------|----------|
| WAN       | IP       | any             | 192.168.2.0/24  | Download |
| WAN       | IP       | 192.168.2.0/24  | any             | Upload   |

#### Firewall Rules

Creating firewall rules manually can be tedious, so a file with all rules is provided `firewall_rules.csv`:

**Firewall → Rules**: click the **import** icon at the lower right of the table and select the file.

---

## Voucher API and Graphical Interface

### Create the ACL

From the OPNsense console, select option **8 (Shell)** and run:

```sh
mkdir -p /usr/local/opnsense/mvc/app/models/OPNsense/VoucherOnly/ACL
cat <<'EOF' > /usr/local/opnsense/mvc/app/models/OPNsense/VoucherOnly/ACL/ACL.xml
<acl>
  <page-services-captiveportal-voucher-api>
    <name>Services: Captive Portal: Voucher API Only</name>
    <patterns>
      <pattern>api/captiveportal/voucher/*</pattern>
    </patterns>
  </page-services-captiveportal-voucher-api>
</acl>
EOF
rm /var/lib/php/tmp/opnsense_acl_cache.json
configctl webgui restart
```

### Create the API user

1. **System → Access → Users**: create a user:
   - Name: `API_USER`
   - Privileges: `Services: Captive Portal: Voucher API Only`
2. In the same page, go to the **Commands** menu on the right of the user and download the API key.

> **Note:** Downloading a new key invalidates the previous one.

### Run the voucher GUI

With all set, the Voucher GUI is ran from any host in the `Secretaria` network.  
Set the environment variables and start the app from the directory containing `voucher_gui.py`:

```sh
export OPNSENSE_URL="https://192.168.101.2:443"     # IP:PORT of the OPNsense web GUI
export OPNSENSE_PROVIDER="Voucher_Captive_Portal"
export OPNSENSE_API_KEY="<key>"                     # key from the downloaded file
export OPNSENSE_API_SECRET="<secret>"               # secret from the same file
export BIND_HOST="127.0.0.1"
export PORT="8080"

python3 voucher_gui.py
```

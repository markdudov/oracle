#!/usr/bin/env python3
import json
import os
import sys
import time
import datetime
import configparser
import subprocess
import requests

try:
    import oci
except ImportError:
    print("[ERROR] Опитайте да инсталирате библиотеките с: pip install -r requirements.txt")
    sys.exit(1)

CONFIG_FILE = "config.json"
SUCCESS_MARKER = "/tmp/vm_created"

def log(msg, level="INFO"):
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    prefix = {
        "INFO": "[ℹ️ INFO]",
        "SUCCESS": "[✅ SUCCESS]",
        "WARN": "[⚠️ WARN]",
        "ERROR": "[❌ ERROR]"
    }.get(level, "[LOG]")
    print(f"{timestamp} {prefix} {msg}", flush=True)

def mark_success():
    try:
        with open(SUCCESS_MARKER, "w") as f:
            f.write("CREATED")
    except Exception:
        pass

def parse_oci_config_text(text):
    data = {}
    raw = text.strip()
    if not raw.startswith("["):
        raw = "[DEFAULT]\n" + raw
    try:
        cp = configparser.ConfigParser()
        cp.read_string(raw)
        sec = "DEFAULT" if "DEFAULT" in cp else cp.sections()[0]
        for k, v in cp[sec].items():
            data[k] = v.split("#")[0].strip()
    except Exception:
        for line in raw.splitlines():
            line = line.strip()
            if "=" in line and not line.startswith("#") and not line.startswith("["):
                k, v = line.split("=", 1)
                data[k.strip().lower()] = v.split("#")[0].strip().strip('"').strip("'")
    return {
        "user_ocid": data.get("user") or data.get("user_ocid"),
        "tenancy_ocid": data.get("tenancy") or data.get("tenancy_ocid"),
        "fingerprint": data.get("fingerprint"),
        "region": data.get("region"),
        "key_file_path": data.get("key_file")
    }

def resolve_ssh_key(cfg):
    # 1. Explicitly provided in config or env
    if cfg.get("ssh_public_key") and "СЛОЖЕТЕ_ТУК" not in str(cfg["ssh_public_key"]):
        return cfg["ssh_public_key"].strip(), None

    # 2. Look for existing local key
    for default_pub in ["~/.ssh/id_ed25519.pub", "~/.ssh/id_rsa.pub"]:
        expanded = os.path.expanduser(default_pub)
        if os.path.exists(expanded):
            try:
                with open(expanded, "r", encoding="utf-8") as f:
                    content = f.read().strip()
                    if content:
                        log(f"Намерен съществуващ локален публичен SSH ключ: {default_pub}", "INFO")
                        return content, None
            except Exception:
                pass

    # 3. Auto-generate Ed25519 keypair
    priv_key_path = "/tmp/oracle_vm_key"
    pub_key_path = priv_key_path + ".pub"

    if not os.path.exists(priv_key_path) or not os.path.exists(pub_key_path):
        log("SSH ключ не е посочен. Автоматично генериране на нова Ed25519 двойка ключове...", "INFO")
        try:
            subprocess.run(
                ["ssh-keygen", "-t", "ed25519", "-N", "", "-f", priv_key_path, "-C", "oracle-auto-generated-key"],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
            os.chmod(priv_key_path, 0o600)
        except Exception as e:
            log(f"Грешка при автоматично генериране на SSH ключ: {e}", "ERROR")
            sys.exit(1)

    with open(pub_key_path, "r", encoding="utf-8") as f:
        pub_content = f.read().strip()

    log("🎉 Автоматично генериран SSH ключ! Частният ключ е съхранен в /tmp/oracle_vm_key", "SUCCESS")
    return pub_content, priv_key_path

def load_config():
    cfg = {}
    
    # 1. Oracle Configuration text (OCI_CONFIG or OCI_CONFIG_PREVIEW)
    raw_oci_config = os.getenv("OCI_CONFIG") or os.getenv("OCI_CONFIG_PREVIEW")
    if raw_oci_config:
        parsed = parse_oci_config_text(raw_oci_config)
        cfg.update({k: v for k, v in parsed.items() if v})

    # 2. JSON config (OCI_CONFIG_JSON)
    if os.getenv("OCI_CONFIG_JSON"):
        try:
            cfg.update(json.loads(os.getenv("OCI_CONFIG_JSON")))
        except Exception as e:
            log(f"Грешка при парсване на OCI_CONFIG_JSON: {e}", "ERROR")
            sys.exit(1)

    # 3. Local config.json file
    elif os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            cfg.update(json.load(f))

    # 4. Standard ~/.oci/config file if exists locally
    local_oci_cfg_path = os.path.expanduser("~/.oci/config")
    if os.path.exists(local_oci_cfg_path) and (not cfg.get("user_ocid") or not cfg.get("fingerprint")):
        try:
            with open(local_oci_cfg_path, "r", encoding="utf-8") as f:
                parsed = parse_oci_config_text(f.read())
                for k, v in parsed.items():
                    if not cfg.get(k) and v:
                        cfg[k] = v
        except Exception:
            pass

    # 5. Individual environment variables (GitHub Secrets)
    env_mappings = {
        "user_ocid": "OCI_USER_OCID",
        "tenancy_ocid": "OCI_TENANCY_OCID",
        "fingerprint": "OCI_FINGERPRINT",
        "region": "OCI_REGION",
        "ssh_public_key": "SSH_PUBLIC_KEY",
        "subnet_ocid": "OCI_SUBNET_OCID",
        "image_ocid": "OCI_IMAGE_OCID",
        "compartment_ocid": "OCI_COMPARTMENT_OCID",
        "ocpus": "OCI_OCPUS",
        "memory_in_gbs": "OCI_MEMORY_IN_GBS",
        "shape": "OCI_SHAPE",
        "telegram_bot_token": "TELEGRAM_BOT_TOKEN",
        "telegram_chat_id": "TELEGRAM_CHAT_ID",
        "discord_webhook_url": "DISCORD_WEBHOOK_URL"
    }
    for key, env_var in env_mappings.items():
        if not cfg.get(key) and os.getenv(env_var):
            cfg[key] = os.getenv(env_var)

    # Fallback to Frankfurt if region not specified
    if not cfg.get("region"):
        cfg["region"] = "eu-frankfurt-1"

    required = ["user_ocid", "tenancy_ocid", "fingerprint"]
    if not os.getenv("OCI_API_KEY_PEM"):
        required.append("key_file_path")

    missing = [req for req in required if not cfg.get(req) or "СЛОЖЕТЕ_ТУК" in str(cfg[req])]
    if missing:
        log(f"Липсват задължителни параметри: {', '.join(missing)}! Добавете OCI_CONFIG или {', '.join(missing)} като Secret.", "ERROR")
        sys.exit(1)
        
    return cfg

def send_notification(cfg, title, message):
    log(f"Изпращане на нотификация: {title} - {message}", "INFO")
    
    # Telegram Notification
    tg_token = cfg.get("telegram_bot_token")
    tg_chat = cfg.get("telegram_chat_id")
    if tg_token and tg_chat:
        try:
            url = f"https://api.telegram.org/bot{tg_token}/sendMessage"
            payload = {"chat_id": tg_chat, "text": f"🎉 {title}\n\n{message}"}
            requests.post(url, json=payload, timeout=10)
        except Exception as e:
            log(f"Грешка при изпращане на Telegram съобщение: {e}", "WARN")

    # Discord Webhook Notification
    discord_url = cfg.get("discord_webhook_url")
    if discord_url:
        try:
            payload = {"content": f"🎉 **{title}**\n{message}"}
            requests.post(discord_url, json=payload, timeout=10)
        except Exception as e:
            log(f"Грешка при изпращане на Discord съобщение: {e}", "WARN")

def get_oci_config(cfg):
    key_pem = os.getenv("OCI_API_KEY_PEM")
    if key_pem:
        key_path = "/tmp/oci_api_key.pem"
        with open(key_path, "w", encoding="utf-8") as f:
            f.write(key_pem.strip() + "\n")
        os.chmod(key_path, 0o600)
    else:
        key_path = os.path.expanduser(cfg.get("key_file_path", ""))
        if not os.path.exists(key_path):
            log(f"Файлът с частния API ключ не съществува на път: {key_path}", "ERROR")
            sys.exit(1)

    oci_cfg = {
        "user": cfg["user_ocid"],
        "key_file": key_path,
        "fingerprint": cfg["fingerprint"],
        "tenancy": cfg["tenancy_ocid"],
        "region": cfg.get("region", "eu-frankfurt-1")
    }
    if cfg.get("pass_phrase"):
        oci_cfg["pass_phrase"] = cfg["pass_phrase"]

    oci.config.validate_config(oci_cfg)
    return oci_cfg

def check_existing_instance(compute_client, compartment_ocid, display_name):
    try:
        instances = compute_client.list_instances(compartment_ocid).data
        for inst in instances:
            if inst.display_name == display_name and inst.lifecycle_state in ["RUNNING", "PROVISIONING", "STARTING"]:
                return inst
    except Exception as e:
        log(f"Проверка за съществуваща машина: {e}", "WARN")
    return None

def get_availability_domains(identity_client, compartment_ocid, cfg):
    if cfg.get("availability_domains") and isinstance(cfg["availability_domains"], list) and len(cfg["availability_domains"]) > 0:
        return cfg["availability_domains"]

    try:
        ads_response = identity_client.list_availability_domains(compartment_ocid)
        ads = [ad.name for ad in ads_response.data]
        if ads:
            return sorted(ads)
    except Exception as e:
        log(f"Не успя да извлече Availability Domains чрез OCI API: {e}", "WARN")
    
    return []

def auto_create_network(network_client, compartment_ocid):
    log("Автоматично създаване на VCN и публична подмрежа в Oracle Cloud...", "INFO")
    try:
        # 1. Create VCN
        vcn_details = oci.core.models.CreateVcnDetails(
            cidr_block="10.0.0.0/16",
            display_name="oracle-auto-vcn",
            compartment_id=compartment_ocid
        )
        vcn = network_client.create_vcn(vcn_details).data
        log(f"Създаден VCN: {vcn.display_name} ({vcn.id})", "INFO")

        # 2. Create Internet Gateway
        igw_details = oci.core.models.CreateInternetGatewayDetails(
            compartment_id=compartment_ocid,
            vcn_id=vcn.id,
            is_enabled=True,
            display_name="oracle-auto-igw"
        )
        igw = network_client.create_internet_gateway(igw_details).data

        # 3. Add default route 0.0.0.0/0 to IGW in default route table
        def_rt_id = vcn.default_route_table_id
        route_rule = oci.core.models.RouteRule(
            cidr_block="0.0.0.0/0",
            network_entity_id=igw.id,
            description="Default route to Internet Gateway"
        )
        network_client.update_route_table(
            def_rt_id,
            oci.core.models.UpdateRouteTableDetails(route_rules=[route_rule])
        )

        # 4. Create public Subnet
        subnet_details = oci.core.models.CreateSubnetDetails(
            compartment_id=compartment_ocid,
            vcn_id=vcn.id,
            cidr_block="10.0.0.0/24",
            display_name="oracle-auto-subnet",
            prohibit_public_ip_on_vnic=False
        )
        subnet = network_client.create_subnet(subnet_details).data
        log(f"Създадена публична подмрежа: {subnet.display_name} ({subnet.id})", "SUCCESS")
        return subnet.id
    except Exception as e:
        log(f"Грешка при автоматично създаване на мрежа: {e}", "ERROR")
        sys.exit(1)

def resolve_subnet_ocid(network_client, compartment_ocid, cfg):
    if cfg.get("subnet_ocid") and "СЛОЖЕТЕ_ТУК" not in str(cfg["subnet_ocid"]):
        return cfg["subnet_ocid"]

    log("Subnet OCID не е посочен. Търсене на налични виртуални подмрежи (Subnets)...", "INFO")
    try:
        subnets = network_client.list_subnets(compartment_id=compartment_ocid).data
        if not subnets:
            log("Не бяха намерени съществуващи подмрежи. Стартира се автоматично създаване...", "INFO")
            return auto_create_network(network_client, compartment_ocid)

        public_subnets = [s for s in subnets if not getattr(s, "prohibit_public_ip_on_vnic", False)]
        chosen = public_subnets[0] if public_subnets else subnets[0]
        log(f"Автоматично избрана подмрежа: '{chosen.display_name}' ({chosen.id})", "INFO")
        return chosen.id
    except Exception as e:
        log(f"Грешка при извличане на Subnet: {e}", "ERROR")
        sys.exit(1)

def resolve_image_ocid(compute_client, compartment_ocid, shape, cfg):
    if cfg.get("image_ocid") and "СЛОЖЕТЕ_ТУК" not in str(cfg["image_ocid"]):
        return cfg["image_ocid"]

    log(f"Image OCID не е посочен. Автоматично търсене на най-новия Ubuntu image за {shape}...", "INFO")
    try:
        images = compute_client.list_images(
            compartment_id=compartment_ocid,
            operating_system="Canonical Ubuntu",
            shape=shape,
            sort_by="TIMECREATED",
            sort_order="DESC"
        ).data
        if not images:
            images = compute_client.list_images(
                compartment_id=compartment_ocid,
                operating_system="Canonical Ubuntu",
                sort_by="TIMECREATED",
                sort_order="DESC"
            ).data
        if not images:
            log("Не бяха намерени Canonical Ubuntu изображения за този регион!", "ERROR")
            sys.exit(1)
        chosen = images[0]
        log(f"Автоматично избран OS Image: '{chosen.display_name}' ({chosen.id})", "INFO")
        return chosen.id
    except Exception as e:
        log(f"Грешка при автоматично извличане на Image: {e}", "ERROR")
        sys.exit(1)

def try_launch_instance(compute_client, ad, subnet_id, image_id, ssh_public_key, cfg):
    compartment_ocid = cfg.get("compartment_ocid") or cfg["tenancy_ocid"]
    shape = cfg.get("shape", "VM.Standard.A1.Flex")
    # Updated Always Free limit: 2 OCPUs and 12 GB RAM
    ocpus = float(cfg.get("ocpus", 2))
    memory_in_gbs = float(cfg.get("memory_in_gbs", 12))
    display_name = cfg.get("display_name", "oracle-arm-instance")
    boot_volume_size = int(cfg.get("boot_volume_size_in_gbs", 50))
    
    shape_config = None
    if "Flex" in shape:
        shape_config = oci.core.models.LaunchInstanceShapeConfigDetails(
            ocpus=ocpus,
            memory_in_gbs=memory_in_gbs
        )
    
    metadata = {
        "ssh_authorized_keys": ssh_public_key.strip()
    }
    
    launch_details = oci.core.models.LaunchInstanceDetails(
        compartment_id=compartment_ocid,
        availability_domain=ad,
        display_name=display_name,
        shape=shape,
        shape_config=shape_config,
        source_details=oci.core.models.InstanceSourceViaImageDetails(
            image_id=image_id,
            boot_volume_size_in_gbs=boot_volume_size
        ),
        create_vnic_details=oci.core.models.CreateVnicDetails(
            subnet_id=subnet_id,
            assign_public_ip=True
        ),
        metadata=metadata
    )
    
    response = compute_client.launch_instance(launch_details)
    return response.data

def main():
    log("=== Стартиране на Oracle Free Tier Auto-Retry script ===", "INFO")
    cfg = load_config()
    oci_cfg = get_oci_config(cfg)
    
    identity_client = oci.identity.IdentityClient(oci_cfg)
    compute_client = oci.core.ComputeClient(oci_cfg)
    network_client = oci.core.VirtualNetworkClient(oci_cfg)
    
    compartment_ocid = cfg.get("compartment_ocid") or cfg["tenancy_ocid"]
    display_name = cfg.get("display_name", "oracle-arm-instance")
    shape = cfg.get("shape", "VM.Standard.A1.Flex")

    # Check if instance already exists
    existing = check_existing_instance(compute_client, compartment_ocid, display_name)
    if existing:
        log(f"🎉 Машината '{display_name}' вече съществува и е със статус {existing.lifecycle_state}! Прекратяване.", "SUCCESS")
        mark_success()
        sys.exit(0)
    
    ads = get_availability_domains(identity_client, compartment_ocid, cfg)
    if not ads:
        log("Не бяха намерени валидни Availability Domains. Проверете вашите credentials и регион.", "ERROR")
        sys.exit(1)

    log(f"Availability Domains ({oci_cfg['region']}): {', '.join(ads)}", "INFO")
    
    # Auto-resolve SSH Key, Subnet & Image
    ssh_public_key, generated_priv_key = resolve_ssh_key(cfg)
    subnet_id = resolve_subnet_ocid(network_client, compartment_ocid, cfg)
    image_id = resolve_image_ocid(compute_client, compartment_ocid, shape, cfg)

    single_run = os.getenv("SINGLE_RUN", "").lower() == "true" or os.getenv("GITHUB_ACTIONS", "").lower() == "true"
    max_loops = int(os.getenv("MAX_ATTEMPTS", "10" if single_run else str(sys.maxsize)))

    interval = int(cfg.get("retry_interval_seconds", 45 if single_run else 60))
    
    attempt = 0
    while attempt < max_loops:
        attempt += 1
        total_str = str(max_loops) if single_run else "∞"
        log(f"--- Опит #{attempt}/{total_str} ---", "INFO")
        
        for ad in ads:
            log(f"Опит за създаване на машина в AD: {ad}...", "INFO")
            try:
                created_instance = try_launch_instance(compute_client, ad, subnet_id, image_id, ssh_public_key, cfg)
                log(f"🎉 УСПЕХ! Машината беше създадена успешно в {ad}!", "SUCCESS")
                log(f"Instance ID: {created_instance.id}", "SUCCESS")
                mark_success()
                
                extra_note = ""
                if generated_priv_key:
                    extra_note = "\n🔑 Частният SSH ключ беше генериран автоматично и е запазен в GitHub Artifacts (oracle-ssh-private-key)."
                
                send_notification(
                    cfg,
                    "Oracle Cloud VM Created Successfully!",
                    f"Машината '{created_instance.display_name}' беше създадена успешно в {ad}.\nInstance ID: {created_instance.id}\nRegion: {oci_cfg['region']}{extra_note}"
                )
                sys.exit(0)
            except oci.exceptions.ServiceError as se:
                msg = str(se.message).lower()
                code = str(se.code).lower()
                if se.status in [500, 429] or "capacity" in msg or "outofcapacity" in code or "capacity" in code:
                    log(f"Няма свободен капацитет в {ad} ({se.code})", "WARN")
                elif se.status == 400 and ("limit" in msg or "limit" in code):
                    log(f"Достигнат лимит на квота за акаунта: {se.message}", "ERROR")
                    mark_success()
                    sys.exit(1)
                else:
                    log(f"Грешка OCI API ({ad}): {se.status} - {se.code} - {se.message}", "ERROR")
            except Exception as e:
                log(f"Неочаквана грешка ({ad}): {e}", "ERROR")
        
        if attempt < max_loops:
            log(f"Изчакване {interval} секунди преди следващ опит...", "INFO")
            time.sleep(interval)

    if single_run:
        log("Завършен цикъл на опити за текущия runner. Очаква се следващо стартиране.", "INFO")

if __name__ == "__main__":
    main()

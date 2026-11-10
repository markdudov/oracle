#!/usr/bin/env python3
import json
import os
import sys

try:
    import oci
except ImportError:
    print("[ERROR] Инсталирайте библиотеките с: pip install -r requirements.txt")
    sys.exit(1)

CONFIG_FILE = "config.json"

def get_oci_config():
    if os.getenv("OCI_CONFIG_JSON"):
        try:
            cfg = json.loads(os.getenv("OCI_CONFIG_JSON"))
        except Exception as e:
            print(f"[❌] Грешка при парсване на OCI_CONFIG_JSON: {e}")
            sys.exit(1)
    elif os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            cfg = json.load(f)
    else:
        print(f"[!] Файлът '{CONFIG_FILE}' все още не съществува. Моля копирайте 'config.example.json' като '{CONFIG_FILE}'.")
        sys.exit(1)

    key_pem = os.getenv("OCI_API_KEY_PEM")
    if key_pem:
        key_path = "/tmp/oci_api_key.pem"
        with open(key_path, "w", encoding="utf-8") as f:
            f.write(key_pem.strip() + "\n")
        os.chmod(key_path, 0o600)
    else:
        key_path = os.path.expanduser(cfg.get("key_file_path", ""))
        if not os.path.exists(key_path):
            print(f"[❌] Пътят до API частния ключ не съществува: {key_path}")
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
    return cfg, oci_cfg

def main():
    print("==================================================")
    print("       Oracle Cloud Setup Helper & Inspector      ")
    print("==================================================")
    cfg, oci_cfg = get_oci_config()
    tenancy_id = cfg["tenancy_ocid"]
    compartment_id = cfg.get("compartment_ocid") or tenancy_id

    try:
        print(f"[ℹ️] Тест на връзката с Oracle Cloud (Регион: {oci_cfg['region']})...")
        identity = oci.identity.IdentityClient(oci_cfg)
        user_info = identity.get_user(cfg["user_ocid"]).data
        print(f"[✅] Успешно свързване! Потребител: {user_info.name} ({user_info.description or 'Няма описание'})")

        print("\n[ℹ️] Налични Availability Domains (ADs):")
        ads = identity.list_availability_domains(compartment_id).data
        for ad in ads:
            print(f"   -> {ad.name}")

        print("\n[ℹ️] Извличане на виртуални подмрежи (Subnets):")
        network = oci.core.VirtualNetworkClient(oci_cfg)
        subnets = network.list_subnets(compartment_id=compartment_id).data
        if not subnets:
            print("   [⚠️] Не са намерени подмрежи. Моля създайте VCN и Subnet през OCI конзолата.")
        for s in subnets:
            print(f"   -> Subnet: {s.display_name} | CIDR: {s.cidr_block}")
            print(f"      OCID: {s.id}")

        print("\n[ℹ️] Налични Ubuntu изображения за ARM (A1.Flex):")
        compute = oci.core.ComputeClient(oci_cfg)
        images = compute.list_images(
            compartment_id=compartment_id,
            operating_system="Canonical Ubuntu",
            shape="VM.Standard.A1.Flex"
        ).data
        if not images:
            print("   [⚠️] Не са намерени специални A1.Flex Ubuntu филтрирани изображения, търсене на общи Ubuntu изображения...")
            images = compute.list_images(
                compartment_id=compartment_id,
                operating_system="Canonical Ubuntu"
            ).data
        for img in images[:10]:
            print(f"   -> Image: {img.display_name}")
            print(f"      OCID: {img.id}")

        print("\n[✅] Всичко е готово! Копирайте съответните Subnet OCID и Image OCID във вашия config.json.")

    except Exception as e:
        print(f"[❌] Грешка при тест на връзката: {e}")

if __name__ == "__main__":
    main()

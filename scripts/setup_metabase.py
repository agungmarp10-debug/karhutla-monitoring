import os
import json
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

# Load environment variables
ROOT_DIR = Path(__file__).resolve().parents[1]
load_dotenv(ROOT_DIR / ".env")

METABASE_URL = os.getenv(
    "METABASE_URL", "http://localhost:3000"
).rstrip("/")

ADMIN_EMAIL = os.getenv("METABASE_ADMIN_EMAIL")
ADMIN_PASSWORD = os.getenv("METABASE_ADMIN_PASSWORD")

CONFIG_DIR = ROOT_DIR / "metabase"

session = requests.Session()

def initialize_metabase():
    response = session.get(
        f"{METABASE_URL}/api/session/properties",
        timeout=30
    )
    response.raise_for_status()

    setup_token = response.json().get("setup-token")

    if not setup_token:
        print("Metabase is already initialized.")
        return

    response = session.post(
        f"{METABASE_URL}/api/setup",
        json={
            "token": setup_token,
            "user": {
                "first_name": "Karhutla",
                "last_name": "Admin",
                "email": ADMIN_EMAIL,
                "password": ADMIN_PASSWORD
            },
            "prefs": {
                "site_name": "Karhutla Monitoring",
                "allow_tracking": False
            }
        },
        timeout=60
    )

    response.raise_for_status()
    print("Metabase administrator created successfully.")


def authenticate():
    response = session.post(
        f"{METABASE_URL}/api/session",
        json={
            "username": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD
        },
        timeout=30
    )

    response.raise_for_status()

    session.headers.update({
        "X-Metabase-Session": response.json()["id"]
    })

    print("Metabase authentication successful.")

def register_database():
    response = session.get(
        f"{METABASE_URL}/api/database",
        timeout=30
    )
    response.raise_for_status()

    databases = response.json()["data"]

    for database in databases:
        if database["name"] == "Karhutla Monitoring":
            print(f"Database already registered. ID: {database['id']}")
            return database["id"]

    response = session.post(
        f"{METABASE_URL}/api/database",
        json={
            "name": "Karhutla Monitoring",
            "engine": "postgres",
            "details": {
                "host": "postgres",
                "port": 5432,
                "dbname": os.getenv("POSTGRES_DB"),
                "user": os.getenv("POSTGRES_USER"),
                "password": os.getenv("POSTGRES_PASSWORD"),
                "ssl": False
            }
        },
        timeout=60
    )

    response.raise_for_status()

    database_id = response.json()["id"]

    print(f"Database registered successfully. ID: {database_id}")

    return database_id

def get_province_field_id(database_id):
    for attempt in range(30):
        response = session.get(
            f"{METABASE_URL}/api/database/{database_id}/metadata",
            timeout=60
        )
        response.raise_for_status()

        metadata = response.json()

        for table in metadata.get("tables", []):
            if (
                table["schema"] == "gold"
                and table["name"] == "mart_fire_monitoring"
            ):
                for field in table.get("fields", []):
                    if field["name"] == "province_name":
                        print(f"Province field ID: {field['id']}")
                        return field["id"]

        print("Waiting for database metadata...")
        time.sleep(10)

    raise RuntimeError("Province field not found.")

def register_custom_map():
    map_id = "96abba4c-10e2-4e0f-9222-c299e86074e7"

    response = session.get(
        f"{METABASE_URL}/api/setting/custom-geojson",
        timeout=30
    )
    response.raise_for_status()

    maps = response.json() or {}

    if map_id in maps:
        print("Indonesia custom map already registered.")
        return

    maps[map_id] = {
        "name": "Indonesia Provinces",
        "url": "https://cdn.jsdelivr.net/gh/agungmarp10-debug/karhutla-monitoring@main/data/geospatial/indonesia_provinces.json",
        "region_key": "shapeName",
        "region_name": "shapeName"
    }

    response = session.put(
        f"{METABASE_URL}/api/setting/custom-geojson",
        json={"value": maps},
        timeout=30
    )
    response.raise_for_status()

    print("Indonesia custom map registered successfully.")

def restore_cards(database_id, province_field_id):
    with open(
        CONFIG_DIR / "cards_clean.json",
        encoding="utf-8-sig"
    ) as file:
        cards = json.load(file)

    response = session.get(
        f"{METABASE_URL}/api/card",
        timeout=30
    )
    response.raise_for_status()

    existing_cards = {
        card["name"]: card["id"]
        for card in response.json()
        if card.get("database_id") == database_id
        and not card.get("archived")
    }

    card_id_mapping = {}

    for card in cards:
        old_id = card["id"]
        name = card["name"]

        if name in existing_cards:
            card_id_mapping[old_id] = existing_cards[name]
            print(f"Question already exists: {name}")
            continue

        query = card["dataset_query"]
        query["database"] = database_id

        for stage in query.get("stages", []):
            for tag in stage.get("template-tags", []):
                if tag.get("name") == "province":
                    tag["dimension"][-1] = province_field_id

        payload = {
            "name": name,
            "description": card.get("description"),
            "display": card["display"],
            "type": card["type"],
            "dataset_query": query,
            "visualization_settings": card["visualization_settings"],
            "parameters": card.get("parameters", [])
        }

        response = session.post(
            f"{METABASE_URL}/api/card",
            json=payload,
            timeout=60
        )
        response.raise_for_status()

        new_id = response.json()["id"]
        card_id_mapping[old_id] = new_id

        print(f"Question created: {name}")

    print(f"Total questions mapped: {len(card_id_mapping)}")

    return card_id_mapping

def restore_dashboard(card_id_mapping):
    with open(
        CONFIG_DIR / "dashboard_clean.json",
        encoding="utf-8-sig"
    ) as file:
        dashboard = json.load(file)

    response = session.get(
        f"{METABASE_URL}/api/dashboard",
        timeout=30
    )
    response.raise_for_status()

    for existing in response.json():
        if (
            existing["name"] == dashboard["name"]
            and not existing.get("archived")
        ):
            print("Karhutla dashboard already exists.")
            return existing["id"]

    response = session.post(
        f"{METABASE_URL}/api/dashboard",
        json={
            "name": dashboard["name"],
            "description": dashboard.get("description"),
            "parameters": dashboard["parameters"]
        },
        timeout=60
    )
    response.raise_for_status()

    dashboard_id = response.json()["id"]

    dashcards = []

    for index, dashcard in enumerate(
        dashboard["dashcards"], start=1
    ):
        dashcard["id"] = -index

        if dashcard["card_id"] is not None:
            dashcard["card_id"] = card_id_mapping[
                dashcard["card_id"]
            ]

        for mapping in dashcard["parameter_mappings"]:
            mapping["card_id"] = card_id_mapping[
                mapping["card_id"]
            ]

        dashcards.append(dashcard)

    response = session.put(
        f"{METABASE_URL}/api/dashboard/{dashboard_id}",
        json={
            "dashcards": dashcards,
            "parameters": dashboard["parameters"],
            "width": dashboard.get("width")
        },
        timeout=60
    )
    response.raise_for_status()

    print(f"Dashboard restored successfully. ID: {dashboard_id}")

    return dashboard_id


if __name__ == "__main__":
    initialize_metabase()
    authenticate()
    database_id = register_database()
    province_field_id = get_province_field_id(database_id)
    register_custom_map()

    card_id_mapping = restore_cards(
        database_id,
        province_field_id
    )

    dashboard_id = restore_dashboard(card_id_mapping)

    print("Metabase setup completed.")
    print(f"Dashboard URL: {METABASE_URL}/dashboard/{dashboard_id}")
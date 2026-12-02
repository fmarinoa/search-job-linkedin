import json
import os
from pathlib import Path

import requests

from job_scrapper.utils.constants import RESULTS_PATH
from job_scrapper.utils.logger import get_logger

logger = get_logger(__name__)
json_path = Path(RESULTS_PATH) / "offers.json"

def send_results ():
    offers = []
    with json_path.open("r", encoding="utf-8") as f:
        offers = json.load(f)

    def clean(d):
        # Omite claves sin valor (None, "" o {}): en JSON equivale a undefined
        return {k: v for k, v in d.items() if v not in (None, "", {})}

    payload = [clean({
        "title": offer.get("titleJob"),
        "description": offer.get("descriptionOffer"),
        "link": offer.get("linkOffer"),
        "location": offer.get("location"),
        "publishedHowLongHours": offer.get("publishedHowLongHours"),
        "employer": clean({
            "name": offer.get("employer"),
            "linkProfile": offer.get("linkProfileEmployer"),
        }),
        "recruiter": clean({
            "name": offer.get("recruiter"),
            "linkProfile": offer.get("profileRecruiter"),
        }),
    }) for offer in offers]
    payload = [o for o in payload if "description" in o]


    headers = {
        "Authorization": f"Bearer {os.environ.get('API_KEY')}",
        "Content-Type": "application/json"
    }

    try:
        for start in range(0, len(payload), 25):
            response = requests.post(
                f"{os.environ.get('API_URL')}/offers",
                json=payload[start:start + 25],
                headers=headers,
            )
            response.raise_for_status()
            logger.info(f"✅ Resultados enviados a la API. Código de estado: {response.status_code}")
    except requests.exceptions.RequestException as e:
        logger.error(f"❌ Error al enviar los resultados a la API: {e}")

import random
import time
from urllib.parse import urlencode

from curl_cffi import requests
from lxml import html

from job_scrapper.utils.config import load_config
from job_scrapper.utils.logger import get_logger

logger = get_logger(__name__)
config = load_config()

base_url = config["scraper"]["base_url"]
location = config["scraper"]["location"]
job_description = config["scraper"]["job_description"]

MAX_RETRIES = 3
MAX_WAIT = 60  # segundos, tope para no colgar el job


def fetch(url: str) -> requests.Response:
    """GET imitando Chrome (TLS + headers). Reintenta ante 429 con backoff exponencial o Retry-After."""
    for attempt in range(MAX_RETRIES + 1):
        response = requests.get(url, impersonate="chrome")
        if response.status_code != 429:
            return response
        if attempt == MAX_RETRIES:
            logger.error(f"429 persistente en {url} | {MAX_RETRIES} reintentos agotados")
            return response
        retry_after = response.headers.get("Retry-After", "")
        wait = min(int(retry_after) if retry_after.isdigit() else 15 * 2 ** attempt, MAX_WAIT)
        logger.warning(f"429 en {url} | reintento {attempt + 1}/{MAX_RETRIES} en {wait}s")
        time.sleep(wait)


CSV_HEADERS = [
    "Title job", "Employer", "Link profile employer", "Location",
    "How long ago", "Recruiter", "Profile recruiter", "Description offer", "Link offer"
]

def scrape_jobs() -> list[dict] | None:
    logger.info(f"Locación a buscar: {location}")
    logger.info(f"Buscando trabajo para: {job_description}")

    data = [CSV_HEADERS]

    try:
        params = {
            "keywords": job_description,
            "location": location,
            "f_TPR": "r86400",  # Últimas 24 horas
            "f_AL": "true"  # Solictud sencilla
        }

        encoded_params = urlencode(params)
        url = f"{base_url}?{encoded_params}"

        response = fetch(url)

        # Verificar si la solicitud fue exitosa
        if response.status_code != 200:
            logger.error(f"❌ Error {response.status_code}: No se pudo acceder a la página")
            return

        tree = html.fromstring(response.content.decode('utf-8'))

        xpath_base = "//*[@id='main-content']/section[2]/ul/li"

        results = tree.xpath(xpath_base)  # Obtiene todos los div con esa clase
        for i in range(1, len(results) + 1):
            try:
                xpath_item = f"({xpath_base})[{i}]/*"
                title_job = tree.xpath(xpath_item + "/div[2]/h3")[0].text.strip()
                employer = tree.xpath(xpath_item + "/div[2]/h4/a")[0].text.strip()
                profile_employer = tree.xpath(xpath_item + "/div[2]/h4/a/@href")[0]
                job_location  = tree.xpath(xpath_item + "/div[2]/div/span")[0].text.strip().replace('"', '')
                how_long_ago = tree.xpath(xpath_item + "/div[2]/div/time")[0].text.strip()
                link_job = tree.xpath(xpath_item + "/a/@href")[0]
                time.sleep(random.uniform(2, 3))  # evitar 429, jitter para no ser periódico
                description_offer = get_description_offer(link_job)
                data.append([title_job, employer, profile_employer, job_location , how_long_ago, description_offer[0],
                             description_offer[1], description_offer[2], link_job])
            except Exception as e:
                logger.error(f"Error capturando datos en ítem #{i} | URL: {link_job} | Error: {e}")
                continue
    except Exception as e:
        logger.error(f"Ocurrió un error inesperado: {e}")
        return None

    return data

def get_description_offer(link: str) -> list[str]:
    """ Obtiene la información de una oferta de trabajo.

    Retorna una lista con:
    1. Nombre del reclutador (o vacío si no existe)
    2. Link del perfil del reclutador (o vacío si no existe)
    3. Descripción completa del trabajo (sin cortes)
    """
    try:
        tree = html.fromstring(fetch(link).content.decode('utf-8'))

        # XPath de los 3 datos a extraer
        xpath_recruiter_name = "//*[@id='main-content']/section[1]/div/div/section[1]/div/div[1]/div/a/span/text()"
        xpath_recruiter_link = "//*[@id='main-content']/section[1]/div/div/section[1]/div/div[1]/div/a/@href"
        xpath_job_description = "//*[@id='main-content']/section[1]/div/div/section[1]/div/div[last()]/section/div"

        # Extraer datos o devolver ""
        recruiter_name = tree.xpath(xpath_recruiter_name)
        recruiter_link = tree.xpath(xpath_recruiter_link)
        job_description_node = tree.xpath(xpath_job_description)

        # Obtener todo el contenido del nodo (incluyendo texto dentro de etiquetas <br>, <strong>, etc.)
        job_description = ""
        if job_description_node:
            # <br>/<p>/<li> -> \n (se conservan para JSON/API; el CSV los aplana)
            for el in job_description_node[0].iter("br", "p", "li"):
                el.tail = "\n" + (el.tail or "")
            job_description = job_description_node[0].text_content().strip()

        return [
            recruiter_name[0].strip() if recruiter_name else "",
            recruiter_link[0].strip() if recruiter_link else "",
            job_description if job_description else ""
        ]
    except Exception as e:
        logger.error(f"Error al obtener información de la oferta: {e}")
        return ["", "", ""]  # Si hay error, devuelve 3 valores vacíos

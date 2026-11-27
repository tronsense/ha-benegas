"""Konstanten für die Benegas-Integration."""

DOMAIN = "benegas"

BASE_URL = "https://mijn.benegas.be"
LOGIN_URL = f"{BASE_URL}/login"

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/144.0.0.0 Safari/537.36"
)

# Abfrageintervall in Minuten
DEFAULT_SCAN_INTERVAL = 360
MIN_SCAN_INTERVAL = 30
MAX_SCAN_INTERVAL = 1440

# Benegas leitet nach dem Login auf /verwerken um, solange Daten aufbereitet werden
PROCESSING_RETRIES = 6
PROCESSING_DELAY = 5  # Sekunden

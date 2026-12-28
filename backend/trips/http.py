"""One pooled HTTP session, with retries, for every upstream call."""

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

_retry = Retry(
    total=2,
    backoff_factor=0.6,
    status_forcelist=(502, 503, 504),
    allowed_methods=("GET", "POST"),  # every POST we send is a read-only query
    raise_on_status=False,
    # A 429 carries Retry-After. Waiting out a per-minute limit beats failing, but an
    # hourly limit must not hang the request.
    retry_after_max=30,
)

session = requests.Session()
session.headers["User-Agent"] = "clearhaul/1.0"
session.mount("https://", HTTPAdapter(pool_maxsize=16, max_retries=_retry))
session.mount("http://", HTTPAdapter(pool_maxsize=16, max_retries=_retry))

# (connect, read) in seconds. Forecasts normally arrive in under a second, so a stalled
# request is dropped early and retried. Long routes can take a few seconds to compute.
TIMEOUT = (3, 25)
WEATHER_TIMEOUT = (3, 8)

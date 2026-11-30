import json
from decimal import Decimal, InvalidOperation
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit


class QuotationServiceError(Exception):
    pass


class QuotationService:
    def __init__(self, base_url: str, token: str = ""):
        url = urlsplit(base_url)
        local = url.hostname in ("localhost", "127.0.0.1", "::1")
        if (
            not url.hostname or url.username is not None or url.query or url.fragment
            or url.scheme not in ("http", "https") or (url.scheme == "http" and not local)
        ):
            raise ValueError("Use an HTTPS quotation API URL, or a local HTTP URL for development.")
        if not local and not token:
            raise ValueError("Set QUOTATION_API_TOKEN before using a shared quotation service.")
        self._host, self._port = url.hostname, url.port
        self._path = f"{url.path.rstrip('/')}/api/quotations"
        self._connection = HTTPSConnection if url.scheme == "https" else HTTPConnection
        self._headers = {"Content-Type": "application/json"}
        if token:
            self._headers["Authorization"] = f"Bearer {token}"

    def calculate(self, payload: dict) -> dict[str, Decimal]:
        data = self._post("calculate", payload, "application/json", 128_000)
        try:
            result = json.loads(data, parse_float=Decimal)
            totals = {
                key: Decimal(str(result[key]))
                for key in ("subtotal", "discount_amount", "tax_amount", "total")
            }
            if all(value.is_finite() and 0 <= value <= 10**22 for value in totals.values()):
                return totals
        except (KeyError, TypeError, ValueError, InvalidOperation):
            pass
        raise QuotationServiceError("Quotation service returned invalid totals.")

    def save_pdf(self, payload: dict, output_dir: Path) -> Path:
        data = self._post("pdf", payload, "application/pdf", 10 * 1024 * 1024)
        if not data.startswith(b"%PDF-"):
            raise QuotationServiceError("Quotation service did not return a valid PDF.")
        file_path = None
        try:
            output_dir.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(prefix="quotation-", suffix=".pdf", dir=output_dir, delete=False) as output:
                file_path = Path(output.name)
                output.write(data)
        except OSError as error:
            if file_path is not None:
                file_path.unlink(missing_ok=True)
            raise QuotationServiceError("The quotation PDF could not be saved.") from error
        return file_path.resolve()

    def _post(self, action: str, payload: dict, media_type: str, limit: int) -> bytes:
        connection = self._connection(self._host, self._port, timeout=20)
        try:
            headers = {**self._headers, "Accept": media_type}
            connection.request("POST", f"{self._path}/{action}", json.dumps(payload), headers)
            response = connection.getresponse()
            if response.status != 200:
                raise QuotationServiceError(f"Quotation service rejected the request (HTTP {response.status}).")
            content_type = (response.getheader("Content-Type") or "").split(";", 1)[0].strip().lower()
            if content_type != media_type:
                raise QuotationServiceError("Quotation service returned an unexpected file format.")
            body = response.read(limit + 1)
            if len(body) > limit:
                raise QuotationServiceError("Quotation service returned more data than expected.")
            return body
        except (OSError, HTTPException, ValueError) as error:
            raise QuotationServiceError("Could not reach the quotation service. Check that it is running.") from error
        finally:
            connection.close()

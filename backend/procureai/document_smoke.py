"""One genuine, fixed synthetic PDF. No customer uploads."""

from pathlib import Path
from time import sleep

from .config import load_settings
from .document_ai import DocumentAI, ExtractionError
from .observability import configure_logging


def main():
    configure_logging("INFO")
    client = DocumentAI(load_settings())
    pdf = Path(__file__).resolve().parents[1] / "tests/fixtures/synthetic/SYN-101.pdf"
    try:
        job = client.submit(pdf.read_bytes())
        for _ in range(20):
            sleep(3)
            result = client.poll(job)
            if result:
                data = result.result
                print(
                    "Supplier matched:",
                    data.supplier == "Deccan Grain Supply",
                    "reference matched:",
                    data.reference == "SYN-101",
                    "lines:",
                    len(data.lines or []),
                    "annotations:",
                    bool(result.annotations),
                )
                print(
                    "Expected descriptions:",
                    [x.description for x in data.lines or []]
                    == ["Sona Masoori Rice", "Toor Dal"],
                )
                print(
                    "Expected prices:",
                    [x.price for x in data.lines or []]
                    in [["1250.00", "625.00"], ["1250", "625"]],
                )
                return
        raise SystemExit("Pending after bounded polling.")
    except ExtractionError as exc:
        raise SystemExit(str(exc)) from None


if __name__ == "__main__":
    main()

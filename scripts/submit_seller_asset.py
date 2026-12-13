import argparse
import json
import urllib.request


def main() -> None:
    parser = argparse.ArgumentParser(description="Submit a scanned seller document")
    parser.add_argument("document_url")
    parser.add_argument("--asset-id", required=True)
    parser.add_argument("--order-id", required=True)
    parser.add_argument("--seller-id", required=True)
    parser.add_argument("--service-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    payload = json.dumps(
        {
            "asset_id": args.asset_id,
            "order_id": args.order_id,
            "seller_id": args.seller_id,
            "document_url": args.document_url,
            "language": "eng",
        }
    ).encode()
    request = urllib.request.Request(
        f"{args.service_url}/seller-assets",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request) as response:
        print(json.dumps(json.load(response), indent=2))


if __name__ == "__main__":
    main()


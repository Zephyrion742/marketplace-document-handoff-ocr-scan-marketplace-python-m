from marketplace_handoff.order_handoff_service import decide_handoff_state


def test_extracted_invoice_moves_order_to_buyer_review() -> None:
    extracted_invoice = "Invoice 8821\nCamera body, serial CB-104\nPaid in full"

    state = decide_handoff_state(extracted_invoice)

    assert state == "ready_for_buyer_review"


def test_blank_scan_keeps_order_waiting_for_documents() -> None:
    assert decide_handoff_state("  \n") == "awaiting_documents"


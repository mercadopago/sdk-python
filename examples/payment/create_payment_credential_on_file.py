"""Example: credential-on-file (CoF) charges with the MercadoPago Payments API.

Covers the three scenarios of the Automatic Payments documentation
(https://www.mercadopago.com/developers/en/docs/automatic-payments/recurring-charges):

1. **CIT - first charge of a subscription with the cardholder present.**
   Stores the card and starts the chain: ``first_transaction: True``,
   ``storage: "store"``, ``transaction_initiator: "customer"``.

2. **MIT - recurring charge on a fixed schedule, initiated by the merchant.**
   ``first_transaction: False``, ``storage: "stored"``,
   ``transaction_initiator: "merchant"``, plus the identifiers stored from the
   transaction that started the chain.

3. **MIT - unscheduled charge triggered by a usage event.**
   ``sub_type: "unscheduled"`` and no subscription fields.

Every request sends ``X-Expand-Response-Nodes: gateway.reference`` so the
response returns the card-network identifiers in
``expanded.gateway.reference``. Store them and resend them as
``point_of_interaction.transaction_data.network_data`` in the next charge:

- ``network_transaction_id``      -> ``network_data.transaction_id``
- ``network_transaction_link_id`` -> ``network_data.transaction_link_id`` (Mastercard only)
- the reference payment ``id``     -> ``reference.id``
"""
import uuid

import mercadopago
from mercadopago.config import RequestOptions


ACCESS_TOKEN = "YOUR_ACCESS_TOKEN"

sdk = mercadopago.SDK(ACCESS_TOKEN)


def request_options():
    """Per-call options: a fresh idempotency key and the gateway.reference expansion."""
    return RequestOptions(
        access_token=ACCESS_TOKEN,
        custom_headers={
            "x-idempotency-key": str(uuid.uuid4()),
            "X-Expand-Response-Nodes": "gateway.reference",
        },
    )


# 1. CIT - first charge, stores the card ---------------------------------------
cit_result = sdk.payment().create(
    {
        "transaction_amount": 100,
        "token": "CARD_TOKEN",
        "installments": 1,
        "payment_method_id": "master",
        "payer": {"type": "customer", "id": "CUSTOMER_ID"},
        "point_of_interaction": {
            "type": "CREDENTIAL_ON_FILE",
            "sub_type": "recurring",
            # Optional: sellers that must report the province/state for tax purposes can add
            # "location": {"state_id": "AR-B", "source": "collector"}
            # (source: "collector", "payer", "store" or "shipment"). Omit it otherwise.
            "transaction_data": {
                "first_transaction": True,
                "storage": "store",
                "transaction_initiator": "customer",
                "subscription_id": "SUBSCRIPTION_ID",
                "subscription_sequence": {"number": 1, "total": 12},
                "invoice_period": {"period": 1, "type": "monthly"},
                "billing_date": "2026-01-25",
            },
        },
    },
    request_options(),
)
cit_payment = cit_result["response"]
gateway_reference = (cit_payment.get("expanded") or {}).get("gateway", {}).get("reference", {})

# Values to store and resend in every following charge of this chain.
first_payment_id = str(cit_payment.get("id"))
network_data = {"transaction_id": gateway_reference.get("network_transaction_id")}
if gateway_reference.get("network_transaction_link_id"):
    network_data["transaction_link_id"] = gateway_reference["network_transaction_link_id"]


# 2. MIT - recurring charge ----------------------------------------------------
mit_result = sdk.payment().create(
    {
        "transaction_amount": 100,
        "token": "CARD_TOKEN",
        "installments": 1,
        "payment_method_id": "master",
        "payer": {"type": "customer", "id": "CUSTOMER_ID"},
        "point_of_interaction": {
            "type": "CREDENTIAL_ON_FILE",
            "sub_type": "recurring",
            "transaction_data": {
                "first_transaction": False,
                "storage": "stored",
                "transaction_initiator": "merchant",
                "network_data": network_data,
                "subscription_id": "SUBSCRIPTION_ID",
                "subscription_sequence": {"number": 2, "total": 12},
                "invoice_period": {"period": 1, "type": "monthly"},
                "billing_date": "2026-02-25",
                "reference": {"id": first_payment_id},
            },
        },
    },
    request_options(),
)
print("recurring MIT:", mit_result["status"], mit_result["response"].get("status"))


# 3. MIT - unscheduled charge (usage event) ------------------------------------
unscheduled_result = sdk.payment().create(
    {
        "transaction_amount": 15,
        "token": "CARD_TOKEN",
        "installments": 1,
        "payment_method_id": "master",
        "payer": {"type": "customer", "id": "CUSTOMER_ID"},
        "point_of_interaction": {
            "type": "CREDENTIAL_ON_FILE",
            "sub_type": "unscheduled",
            "transaction_data": {
                "first_transaction": False,
                "storage": "stored",
                "transaction_initiator": "merchant",
                "network_data": network_data,
                "reference": {"id": first_payment_id},
            },
        },
    },
    request_options(),
)
print("unscheduled MIT:", unscheduled_result["status"], unscheduled_result["response"].get("status"))

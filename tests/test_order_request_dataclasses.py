"""Offline unit + integration tests for the typed Order request dataclasses.

These tests do not hit the live API. They verify:
  * new dataclasses produce the correct snake_case keys,
  * None filtering (DD-3) removes unset fields,
  * the existing dict path still works (backward compatibility),
  * the typed Automatic Payments flow serializes correctly.
"""
import dataclasses
import json
import unittest

import mercadopago
from mercadopago.http import HttpClient
from mercadopago.resources.item import ItemRequest
from mercadopago.resources.order_automatic_payments import OrderAutomaticPayments
from mercadopago.resources.order_create import (
    OrderCreateRequest,
    order_request_to_dict,
)
from mercadopago.resources.order_integration_data import (
    OrderIntegrationData,
    OrderSponsor,
)
from mercadopago.resources.order_stored_credential import OrderStoredCredential
from mercadopago.resources.order_subscription_data import (
    OrderInvoicePeriod,
    OrderSubscriptionData,
    OrderSubscriptionSequence,
)
from mercadopago.resources.order_transaction import (
    OrderPaymentMethodRequest,
    OrderPaymentRequest,
    OrderTransactionRequest,
)
from mercadopago.resources.order_transaction_security import OrderTransactionSecurity
from mercadopago.resources.payer import (
    PayerAddress,
    PayerIdentification,
    PayerPhone,
    PayerRequest,
)
from mercadopago.resources.shipment import (
    ShipmentAddress,
    ShipmentFreeMethod,
    ShipmentRequest,
)


class _CapturingHttpClient(HttpClient):
    """HttpClient stub that captures the request body instead of sending it."""

    def __init__(self):
        self.last_url = None
        self.last_data = None

    def post(self, url, headers,  # noqa: D401  # pylint: disable=too-many-arguments,too-many-positional-arguments
             data=None, params=None, timeout=None, maxretries=None,
             retry_on=None, backoff_factor=None):
        self.last_url = url
        self.last_data = data
        return {"status": 201, "response": {"id": "ORDER_ID", "status": "processed"}}


def _make_sdk():
    http = _CapturingHttpClient()
    sdk = mercadopago.SDK("TEST_TOKEN", http_client=http)
    return sdk, http


class TestItemRequest(unittest.TestCase):
    def test_snake_case_keys(self):
        item = ItemRequest(
            title="A book",
            type="physical",
            warranty=True,
            event_date="2026-07-01",
            unit_price="100.00",
            external_code="EXT-1",
            category_id="books",
            description="A nice book",
            picture_url="https://example.com/p.png",
            quantity=2,
        )
        as_dict = order_request_to_dict(item)
        self.assertEqual(
            set(as_dict.keys()),
            {
                "title", "type", "warranty", "event_date", "unit_price",
                "external_code", "category_id", "description", "picture_url",
                "quantity",
            },
        )
        self.assertEqual(as_dict["unit_price"], "100.00")
        self.assertEqual(as_dict["quantity"], 2)

    def test_none_fields_filtered(self):
        item = ItemRequest(title="Only title", quantity=1)
        as_dict = order_request_to_dict(item)
        self.assertEqual(as_dict, {"title": "Only title", "quantity": 1})


class TestShipmentRequest(unittest.TestCase):
    def test_full_shipment_snake_case(self):
        shipment = ShipmentRequest(
            mode="me2",
            local_pickup=False,
            cost="10.00",
            free_shipping=True,
            free_methods=[ShipmentFreeMethod(id=1), ShipmentFreeMethod(id=2)],
            address=ShipmentAddress(
                street_name="Main",
                street_number="123",
                zip_code="0000",
                floor="2",
                apartment="B",
                neighborhood="Centro",
                state="SP",
                city="Sao Paulo",
                complement="near park",
            ),
        )
        as_dict = order_request_to_dict(shipment)
        self.assertEqual(as_dict["free_methods"], [{"id": 1}, {"id": 2}])
        self.assertEqual(as_dict["address"]["street_name"], "Main")
        self.assertIn("free_shipping", as_dict)
        self.assertIn("local_pickup", as_dict)

    def test_partial_shipment_filters_none(self):
        shipment = ShipmentRequest(mode="custom", cost="5.00")
        as_dict = order_request_to_dict(shipment)
        self.assertEqual(as_dict, {"mode": "custom", "cost": "5.00"})


class TestOrderPayer(unittest.TestCase):
    def test_payer_phone_and_address(self):
        payer = PayerRequest(
            email="buyer@example.com",
            first_name="Jane",
            last_name="Doe",
            customer_id="CUST-1",
            entity_type="individual",
            identification=PayerIdentification(type="CPF", number="12345678909"),
            phone=PayerPhone(area_code="11", number="999999999"),
            address=PayerAddress(
                zip_code="0000",
                street_name="Main",
                street_number="123",
                neighborhood="Centro",
                city="Sao Paulo",
                state="SP",
                complement="apt 1",
                country="BR",
            ),
        )
        as_dict = order_request_to_dict(payer)
        self.assertEqual(as_dict["phone"], {"area_code": "11", "number": "999999999"})
        self.assertEqual(as_dict["address"]["zip_code"], "0000")
        self.assertEqual(as_dict["identification"], {"type": "CPF", "number": "12345678909"})

    def test_payer_email_only_filters_none(self):
        payer = PayerRequest(email="buyer@example.com")
        self.assertEqual(order_request_to_dict(payer), {"email": "buyer@example.com"})


class TestOrderTransactionSecurity(unittest.TestCase):
    def test_snake_case_keys(self):
        sec = OrderTransactionSecurity(validation="complete", liability_shift="yes")
        self.assertEqual(
            order_request_to_dict(sec),
            {"validation": "complete", "liability_shift": "yes"},
        )


class TestOrderCreateRequestRootFields(unittest.TestCase):
    def test_all_root_fields_present(self):
        req = OrderCreateRequest(
            type="online",
            external_reference="ext_ref_1234",
            total_amount="200.00",
            currency="BRL",
            capture_mode="automatic_async",
            processing_mode="automatic",
            description="An order",
            marketplace="NONE",
            marketplace_fee="1.00",
            expiration_time="P3D",
            checkout_available_at="2026-07-22T00:00:00.000-03:00",
        )
        as_dict = order_request_to_dict(req)
        for key in (
            "description", "marketplace", "marketplace_fee",
            "expiration_time", "checkout_available_at", "currency",
        ):
            self.assertIn(key, as_dict)
        self.assertEqual(as_dict["marketplace_fee"], "1.00")

    def test_none_root_fields_filtered(self):
        req = OrderCreateRequest(type="online", total_amount="10.00")
        as_dict = order_request_to_dict(req)
        self.assertEqual(as_dict, {"type": "online", "total_amount": "10.00"})
        self.assertNotIn("marketplace", as_dict)

    def test_config_online_transaction_security_nesting(self):
        # transaction_security lives under config.online (not root).
        req = OrderCreateRequest(
            type="online",
            config={
                "online": {
                    "transaction_security": order_request_to_dict(
                        OrderTransactionSecurity(validation="complete")
                    )
                }
            },
        )
        as_dict = order_request_to_dict(req)
        self.assertEqual(
            as_dict["config"]["online"]["transaction_security"],
            {"validation": "complete"},
        )
        self.assertNotIn("transaction_security", as_dict)

    def test_helper_rejects_non_dataclass(self):
        with self.assertRaises(TypeError):
            order_request_to_dict({"type": "online"})


class TestOrderCreateDualPath(unittest.TestCase):
    def test_dict_path_backward_compat(self):
        sdk, http = _make_sdk()
        order_object = {
            "type": "online",
            "total_amount": "200.00",
            "external_reference": "ext_ref_1234",
            "payer": {"email": "buyer@example.com"},
        }
        result = sdk.order().create(order_object)
        self.assertEqual(result["status"], 201)
        sent = json.loads(http.last_data)
        self.assertEqual(sent, order_object)

    def test_dataclass_path_matches_dict_path(self):
        sdk, http = _make_sdk()
        typed = OrderCreateRequest(
            type="online",
            total_amount="200.00",
            external_reference="ext_ref_1234",
            payer=PayerRequest(email="buyer@example.com"),
            items=[ItemRequest(title="A book", unit_price="200.00", quantity=1)],
        )
        sdk.order().create(typed)
        sent_typed = json.loads(http.last_data)

        equivalent_dict = {
            "type": "online",
            "total_amount": "200.00",
            "external_reference": "ext_ref_1234",
            "payer": {"email": "buyer@example.com"},
            "items": [{"title": "A book", "unit_price": "200.00", "quantity": 1}],
        }
        sdk2, http2 = _make_sdk()
        sdk2.order().create(equivalent_dict)
        sent_dict = json.loads(http2.last_data)

        self.assertEqual(sent_typed, sent_dict)

    def test_invalid_type_raises(self):
        sdk, _ = _make_sdk()
        with self.assertRaises(ValueError):
            sdk.order().create("not-a-dict")


class TestAutomaticPaymentsTypedFlow(unittest.TestCase):
    def test_ap_flow_snake_case(self):
        sdk, http = _make_sdk()
        order_object = {
            "type": "online",
            "total_amount": "100.00",
            "external_reference": "subscription-001-payment-2",
            "payer": {"email": "customer@example.com", "customer_id": "CUSTOMER_ID"},
            "transactions": {
                "payments": [
                    {
                        "amount": "100.00",
                        "payment_method": {
                            "id": "master",
                            "type": "credit_card",
                            "token": "CARD_TOKEN",
                            "installments": 1,
                        },
                        "automatic_payments": dataclasses.asdict(
                            OrderAutomaticPayments(
                                payment_profile_id="PROFILE",
                                schedule_date="2026-08-01T00:00:00.000-04:00",
                                due_date="2026-08-05T00:00:00.000-04:00",
                                retries=3,
                            )
                        ),
                        "stored_credential": dataclasses.asdict(
                            OrderStoredCredential(
                                payment_initiator="merchant",
                                reason="recurring",
                                store_payment_method=False,
                                first_payment=False,
                                previous_transaction_reference="PREV_TX",
                            )
                        ),
                        "subscription_data": dataclasses.asdict(
                            OrderSubscriptionData(
                                invoice_id="INVOICE_002",
                                billing_date="2026-07-01",
                                subscription_sequence=OrderSubscriptionSequence(number=2, total=12),
                                invoice_period=OrderInvoicePeriod(type="monthly", period=1),
                            )
                        ),
                    }
                ]
            },
            "integration_data": dataclasses.asdict(
                OrderIntegrationData(
                    integrator_id="INT-1",
                    platform_id="PLAT-1",
                    corporation_id="CORP-1",
                    sponsor=OrderSponsor(id="SPONSOR-1"),
                )
            ),
        }
        result = sdk.order().create(order_object)
        self.assertEqual(result["status"], 201)
        sent = json.loads(http.last_data)
        payment = sent["transactions"]["payments"][0]
        self.assertEqual(payment["stored_credential"]["previous_transaction_reference"], "PREV_TX")
        self.assertEqual(payment["automatic_payments"]["payment_profile_id"], "PROFILE")
        self.assertEqual(
            payment["subscription_data"]["subscription_sequence"],
            {"number": 2, "total": 12},
        )
        self.assertEqual(sent["integration_data"]["sponsor"], {"id": "SPONSOR-1"})

    def test_ap_typed_via_dataclass_root(self):
        # AP nested dicts inside a typed OrderCreateRequest (transactions kept as dict).
        sdk, http = _make_sdk()
        typed = OrderCreateRequest(
            type="online",
            total_amount="100.00",
            payer=PayerRequest(email="customer@example.com", customer_id="CUSTOMER_ID"),
            transactions={
                "payments": [
                    {
                        "amount": "100.00",
                        "stored_credential": dataclasses.asdict(
                            OrderStoredCredential(
                                payment_initiator="merchant",
                                first_payment=True,
                            )
                        ),
                    }
                ]
            },
        )
        sdk.order().create(typed)
        sent = json.loads(http.last_data)
        sc = sent["transactions"]["payments"][0]["stored_credential"]
        # first_payment stays; None fields (reason, prev_transaction_ref) are dropped.
        self.assertEqual(sc, {"payment_initiator": "merchant", "first_payment": True})


class TestFullyTypedAPChain(unittest.TestCase):
    """Verify the typed chain OrderCreateRequest → OrderTransactionRequest →
    OrderPaymentRequest → AP dataclasses produces the correct JSON body."""

    def test_fully_typed_ap_chain_serializes_correctly(self):
        sdk, http = _make_sdk()
        typed = OrderCreateRequest(
            type="online",
            total_amount="100.00",
            external_reference="ap-typed-chain-001",
            payer=PayerRequest(
                email="customer@example.com",
                customer_id="CUSTOMER_ID",
            ),
            transactions=OrderTransactionRequest(
                payments=[
                    OrderPaymentRequest(
                        amount="100.00",
                        payment_method=OrderPaymentMethodRequest(
                            id="master",
                            type="credit_card",
                            token="CARD_TOKEN",
                            installments=1,
                        ),
                        automatic_payments=OrderAutomaticPayments(
                            payment_profile_id="PROFILE_ID",
                            retries=3,
                            schedule_date="2026-08-01T00:00:00.000-04:00",
                            due_date="2026-08-05T00:00:00.000-04:00",
                        ),
                        stored_credential=OrderStoredCredential(
                            payment_initiator="merchant",
                            reason="recurring",
                            store_payment_method=False,
                            first_payment=False,
                            previous_transaction_reference="PREV_TX_ID",
                        ),
                        subscription_data=OrderSubscriptionData(
                            invoice_id="INV-002",
                            billing_date="2026-07-27",
                            subscription_sequence=OrderSubscriptionSequence(
                                number=2, total=12
                            ),
                            invoice_period=OrderInvoicePeriod(
                                type="monthly", period=1
                            ),
                        ),
                    )
                ]
            ),
            integration_data=OrderIntegrationData(
                integrator_id="INTEGRATOR_ID",
                sponsor=OrderSponsor(id="SPONSOR_ID"),
            ),
        )
        result = sdk.order().create(typed)
        self.assertEqual(result["status"], 201)

        sent = json.loads(http.last_data)
        payment = sent["transactions"]["payments"][0]

        # payment_method
        self.assertEqual(payment["payment_method"]["id"], "master")
        self.assertEqual(payment["payment_method"]["token"], "CARD_TOKEN")

        # automatic_payments
        ap = payment["automatic_payments"]
        self.assertEqual(ap["payment_profile_id"], "PROFILE_ID")
        self.assertEqual(ap["retries"], 3)
        self.assertEqual(ap["schedule_date"], "2026-08-01T00:00:00.000-04:00")
        self.assertEqual(ap["due_date"], "2026-08-05T00:00:00.000-04:00")

        # stored_credential
        sc = payment["stored_credential"]
        self.assertEqual(sc["payment_initiator"], "merchant")
        self.assertEqual(sc["reason"], "recurring")
        self.assertFalse(sc["store_payment_method"])
        self.assertFalse(sc["first_payment"])
        self.assertEqual(sc["previous_transaction_reference"], "PREV_TX_ID")

        # subscription_data
        sub = payment["subscription_data"]
        self.assertEqual(sub["invoice_id"], "INV-002")
        self.assertEqual(sub["billing_date"], "2026-07-27")
        self.assertEqual(sub["subscription_sequence"], {"number": 2, "total": 12})
        self.assertEqual(sub["invoice_period"], {"type": "monthly", "period": 1})

        # integration_data
        integ = sent["integration_data"]
        self.assertEqual(integ["integrator_id"], "INTEGRATOR_ID")
        self.assertEqual(integ["sponsor"], {"id": "SPONSOR_ID"})

    def test_typed_transactions_and_dict_transactions_produce_same_json(self):
        """Typed OrderTransactionRequest and equivalent dict produce identical JSON."""
        sdk_typed, http_typed = _make_sdk()
        sdk_dict, http_dict = _make_sdk()

        typed_request = OrderCreateRequest(
            type="online",
            total_amount="50.00",
            transactions=OrderTransactionRequest(
                payments=[
                    OrderPaymentRequest(
                        amount="50.00",
                        payment_method=OrderPaymentMethodRequest(
                            id="visa", type="credit_card", installments=1
                        ),
                        automatic_payments=OrderAutomaticPayments(
                            payment_profile_id="PROF-1",
                        ),
                    )
                ]
            ),
        )

        dict_request = {
            "type": "online",
            "total_amount": "50.00",
            "transactions": {
                "payments": [{
                    "amount": "50.00",
                    "payment_method": {
                        "id": "visa", "type": "credit_card", "installments": 1
                    },
                    "automatic_payments": {"payment_profile_id": "PROF-1"},
                }]
            },
        }

        sdk_typed.order().create(typed_request)
        sdk_dict.order().create(dict_request)

        self.assertEqual(
            json.loads(http_typed.last_data),
            json.loads(http_dict.last_data),
        )


class _OrderContractHttpClient(_CapturingHttpClient):
    """Record the transport call without changing the existing create tests."""

    def __init__(self):
        super().__init__()
        self.last_headers = None
        self.last_params = None
        self.last_timeout = None
        self.last_maxretries = None
        self.last_retry_on = None

    def post(self, url, headers, data=None, params=None, timeout=None,
             maxretries=None, retry_on=None, backoff_factor=None):
        self.last_headers = headers
        self.last_params = params
        self.last_timeout = timeout
        self.last_maxretries = maxretries
        self.last_retry_on = retry_on
        super().post(url, headers, data, params, timeout, maxretries,
                     retry_on, backoff_factor)
        if url.endswith("/events"):
            return {"status": 204, "response": None}
        return {"status": 201, "response": {"id": "REFUND_ID"}}


class TestOrderPublicHttpContract(unittest.TestCase):
    def setUp(self):
        self.http = _OrderContractHttpClient()
        self.sdk = mercadopago.SDK("test-token", http_client=self.http)
        self.options = mercadopago.config.RequestOptions(
            connection_timeout=7.0, max_retries=2,
            custom_headers={"x-idempotency-key": "explicit-key"},
            retry_on=[503],
        )

    def assert_wire(self, suffix, payload):
        self.assertEqual(self.http.last_url,
                         "https://api.mercadopago.com/v1/orders/" + suffix)
        self.assertEqual(self.http.last_params, None)
        self.assertEqual(self.http.last_data, None if payload is None else json.dumps(payload))
        self.assertEqual(self.http.last_headers["Authorization"], "Bearer test-token")
        self.assertEqual(self.http.last_headers["x-idempotency-key"], "explicit-key")
        self.assertEqual(self.http.last_headers["Content-type"], "application/json")
        self.assertEqual(self.http.last_timeout, 7.0)
        self.assertEqual(self.http.last_maxretries, 2)
        self.assertEqual(self.http.last_retry_on, [503])

    def test_point_status_simulation_variants_and_no_content(self):
        variants = (
            {"status": "processed", "payment_method_type": "credit_card",
             "payment_method_id": "visa", "installments": 3,
             "status_detail": "accredited"},
            {"status": "failed", "payment_method_type": "debit_card",
             "payment_method_id": "master", "status_detail": "high_risk"},
            {"status": "canceled"},
            {"status": "expired"},
            {"status": "refunded"},
            {"status": "action_required"},
        )
        for payload in variants:
            with self.subTest(payload=payload):
                result = self.sdk.order().simulate_status(
                    "ORDER /1", payload, request_options=self.options)
                self.assert_wire("ORDER%20%2F1/events", payload)
                self.assertEqual(result, {"status": 204, "response": None})
                self.assertIsNone(result["response"])

    def test_partial_refund_transaction_variants(self):
        variants = (
            {"transactions": [{"id": "PAY_CHECKOUT", "amount": "25.00"}]},
            {"transactions": [{"id": "PAY_POINT", "amount": "25.00"}]},
            {"splits": [{"user_id": 123, "amount": "25.00"}]},
            {"splits": [{"receiver_id": "SELLER_1", "amount": "25.00"}]},
        )
        for payload in variants:
            with self.subTest(payload=payload):
                result = self.sdk.order().refund_transaction(
                    "ORDER /1", payload, request_options=self.options)
                self.assert_wire("ORDER%20%2F1/refund", payload)
                self.assertEqual(result["status"], 201)

    def test_full_refund_omits_body_and_alias_preserves_payload(self):
        result = self.sdk.order().refund_transaction(
            "ORDER /1", request_options=self.options)
        self.assert_wire("ORDER%20%2F1/refund", None)
        self.assertEqual(result["status"], 201)
        payload = {"transactions": [{"id": "PAY_ALIAS", "amount": "10.00"}]}
        self.sdk.order().refund("ORDER /1", payload, request_options=self.options)
        self.assert_wire("ORDER%20%2F1/refund", payload)

    def test_explicit_none_refund_stays_bodyless(self):
        result = self.sdk.order().refund_transaction(
            "ORDER /1", None, request_options=self.options)
        self.assert_wire("ORDER%20%2F1/refund", None)
        self.assertEqual(result["status"], 201)


if __name__ == "__main__":
    unittest.main()

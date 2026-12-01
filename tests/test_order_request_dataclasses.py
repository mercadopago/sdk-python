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
from unittest.mock import (
    Mock,
    patch,
)

import mercadopago
from mercadopago.config import RequestOptions
from mercadopago.http import HttpClient
from mercadopago.resources.item import ItemRequest
from mercadopago.resources.order_automatic_payments import OrderAutomaticPayments
from mercadopago.resources.order_create import (
    OrderCreateRequest,
    OrderSplitRequest,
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

    def test_split_order_typed_and_dict_wire_bodies(self):
        sdk, http = _make_sdk()
        owner = OrderSplitRequest("123456", "250.00", "owner", "Primary")
        partner = OrderSplitRequest("partner-uuid", "250.00", "partner", "Secondary")
        typed = OrderCreateRequest(
            type="online",
            total_amount="500.00",
            splits=[owner, partner],
            config={"split_rules": {"amount_type": "fixed"}},
        )
        expected = {
            "type": "online",
            "total_amount": "500.00",
            "splits": [
                {"receiver_id": "123456", "amount": "250.00",
                 "receiver_type": "owner", "description": "Primary"},
                {"receiver_id": "partner-uuid", "amount": "250.00",
                 "receiver_type": "partner", "description": "Secondary"},
            ],
            "config": {"split_rules": {"amount_type": "fixed"}},
        }
        self.assertEqual(sdk.order().create(typed)["status"], 201)
        self.assertTrue(http.last_url.endswith("/v1/orders"))
        self.assertEqual(json.loads(http.last_data), expected)
        self.assertIsInstance(json.loads(http.last_data)["splits"][0]["receiver_id"], str)

        sdk.order().create(expected)
        self.assertEqual(json.loads(http.last_data), expected)
        minimal = OrderCreateRequest(
            type="online",
            total_amount="250.00",
            splits=[OrderSplitRequest("123456", "250.00", "owner")],
        )
        self.assertEqual(sdk.order().create(minimal)["status"], 201)
        self.assertTrue(http.last_url.endswith("/v1/orders"))
        sent_minimal = json.loads(http.last_data)
        self.assertEqual(
            sent_minimal,
            {"type": "online", "total_amount": "250.00",
             "splits": [{"receiver_id": "123456", "amount": "250.00",
                         "receiver_type": "owner"}]},
        )
        self.assertEqual("owner", sent_minimal["splits"][0]["receiver_type"])
        self.assertNotIn("description", sent_minimal["splits"][0])
        self.assertEqual(
            http.last_data,
            json.dumps({"type": "online", "total_amount": "250.00",
                        "splits": [{"receiver_id": "123456", "amount": "250.00",
                                    "receiver_type": "owner"}]}),
        )
        self.assertEqual(
            order_request_to_dict(OrderSplitRequest("123456", "250.00", "owner")),
            {"receiver_id": "123456", "amount": "250.00", "receiver_type": "owner"},
        )

    def test_split_missing_required_fields_never_sends_request(self):
        required = {"receiver_id": "123456", "amount": "250.00",
                    "receiver_type": "owner"}
        for missing in required:
            with self.subTest(missing=missing):
                sdk, http = _make_sdk()
                fields = {key: value for key, value in required.items()
                          if key != missing}
                with self.assertRaisesRegex(TypeError, missing):
                    sdk.order().create(OrderCreateRequest(
                        type="online", splits=[OrderSplitRequest(**fields)]))
                self.assertIsNone(http.last_url)

    def test_point_taxes_typed_wire_body(self):
        sdk, http = _make_sdk()
        typed = OrderCreateRequest(
            type="point",
            external_reference="point-1",
            transactions=OrderTransactionRequest(payments=[OrderPaymentRequest(amount="100.00")]),
            taxes=[{"payer_condition": "payment_exempt_iva"}],
        )
        expected = {
            "type": "point",
            "external_reference": "point-1",
            "transactions": {"payments": [{"amount": "100.00"}]},
            "taxes": [{"payer_condition": "payment_exempt_iva"}],
        }
        sdk.order().create(typed)
        self.assertTrue(http.last_url.endswith("/v1/orders"))
        self.assertEqual(json.loads(http.last_data), expected)

    def test_qr_taxes_and_discounts_typed_wire_body(self):
        sdk, http = _make_sdk()
        typed = OrderCreateRequest(
            type="qr",
            total_amount="100.00",
            taxes=[{"payer_condition": "payment_taxable_iva"}],
            discounts={"payment_methods": [
                {"type": "account_money", "new_total_amount": "90.00"},
                {"type": "debit_card", "new_total_amount": "95.00"},
            ]},
        )
        expected = {
            "type": "qr",
            "total_amount": "100.00",
            "taxes": [{"payer_condition": "payment_taxable_iva"}],
            "discounts": {"payment_methods": [
                {"type": "account_money", "new_total_amount": "90.00"},
                {"type": "debit_card", "new_total_amount": "95.00"},
            ]},
        }
        sdk.order().create(typed)
        self.assertTrue(http.last_url.endswith("/v1/orders"))
        self.assertEqual(json.loads(http.last_data), expected)

    def test_qr_ca_cash_out_and_discounts_typed_wire_body(self):
        sdk, http = _make_sdk()
        typed = OrderCreateRequest(
            type="qr",
            total_amount="120.00",
            transactions=OrderTransactionRequest(
                payments=[OrderPaymentRequest(amount="100.00")],
                cash_outs=[{"amount": "20.00"}],
            ),
            taxes=[{"payer_condition": "payment_exempt_iva"}],
            discounts={"payment_methods": [
                {"type": "credit_card", "new_total_amount": "110.00"},
            ]},
        )
        expected = {
            "type": "qr",
            "total_amount": "120.00",
            "transactions": {"cash_outs": [{"amount": "20.00"}],
                             "payments": [{"amount": "100.00"}]},
            "taxes": [{"payer_condition": "payment_exempt_iva"}],
            "discounts": {"payment_methods": [
                {"type": "credit_card", "new_total_amount": "110.00"},
            ]},
        }
        sdk.order().create(typed)
        self.assertTrue(http.last_url.endswith("/v1/orders"))
        self.assertEqual(json.loads(http.last_data), expected)
        self.assertEqual(
            json.loads(http.last_data)["transactions"],
            {"payments": [{"amount": "100.00"}], "cash_outs": [{"amount": "20.00"}]},
        )
        sdk.order().create(expected)
        self.assertEqual(json.loads(http.last_data), expected)

    def test_trailing_fields_preserve_root_positional_order_and_falsy_values(self):
        original = OrderCreateRequest(
            "online", "ref-1", "0.00", "BRL", "automatic", "manual",
            "description", "NONE", "0.00", None, None, None, None,
            None, {"enabled": False, "count": 0}, None, None, None,
        )
        self.assertEqual(
            order_request_to_dict(original),
            {"type": "online", "external_reference": "ref-1",
             "total_amount": "0.00", "currency": "BRL",
             "capture_mode": "automatic", "processing_mode": "manual",
             "description": "description", "marketplace": "NONE",
             "marketplace_fee": "0.00",
             "config": {"enabled": False, "count": 0}},
        )
        self.assertEqual(
            order_request_to_dict(OrderCreateRequest(type="qr", splits=None,
                                                       taxes=None, discounts=None)),
            {"type": "qr"},
        )


class TestPointOrderStatusSimulation(unittest.TestCase):
    def test_simulate_status_posts_body_and_returns_empty_204(self):
        payload = {
            "status": "processed",
            "payment_method_type": "credit_card",
            "installments": 2,
            "payment_method_id": "visa",
            "status_detail": "accredited",
        }
        options = RequestOptions(custom_headers={"X-Simulation-Test": "forwarded"})
        empty_response = Mock(status_code=204, content=b"")
        empty_response.json.side_effect = AssertionError("204 must not be decoded as JSON")

        with patch("mercadopago.http.http_client.requests.Session.request") as request:
            request.return_value = empty_response
            result = mercadopago.SDK("TEST_TOKEN").order().simulate_status(
                "order/id", payload, request_options=options
            )

        request.assert_called_once()
        args, kwargs = request.call_args
        self.assertEqual(args, ("POST", "https://api.mercadopago.com/v1/orders/order%2Fid/events"))
        self.assertEqual(kwargs["data"], json.dumps(payload))
        self.assertEqual(json.loads(kwargs["data"]), payload)
        self.assertIsNone(kwargs["params"])
        self.assertEqual(kwargs["headers"]["X-Simulation-Test"], "forwarded")
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer TEST_TOKEN")
        self.assertEqual(kwargs["headers"]["Content-type"], "application/json")
        empty_response.json.assert_not_called()
        self.assertEqual(result["status"], 204)
        self.assertIsNone(result["response"])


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


class TestOrderRefundWire(unittest.TestCase):
    """Exercise the public refund methods through the real JSON transport."""

    def test_partial_refund_variants(self):
        payloads = (
            ("Checkout API", {"transactions": [
                {"id": "PAY-CHECKOUT", "amount": "10.00"}
            ]}),
            ("Point", {"transactions": [
                {"id": "PAY-POINT", "amount": "20.00"}
            ]}),
            ("Checkout Pro", {"splits": [
                {"user_id": 123456, "amount": "30.00"}
            ]}),
            ("Split 1:N", {"splits": [
                {"receiver_id": "receiver-uuid", "amount": "40.00"}
            ]}),
        )
        options = RequestOptions(custom_headers={"X-Idempotency-Key": "refund-key"})
        response = Mock(status_code=201, content=b'{}')
        response.json.return_value = {"id": "REFUND_ID"}

        for variant, payload in payloads:
            with self.subTest(variant=variant):
                with patch("mercadopago.http.http_client.requests.Session.request") as request:
                    request.return_value = response
                    result = mercadopago.SDK("TEST_TOKEN").order().refund_transaction(
                        "order/id", payload, request_options=options
                    )
                request.assert_called_once()
                args, kwargs = request.call_args
                self.assertEqual(args, ("POST", "https://api.mercadopago.com/v1/orders/order%2Fid/refund"))
                self.assertEqual(kwargs["data"], json.dumps(payload))
                self.assertEqual(json.loads(kwargs["data"]), payload)
                self.assertIsNone(kwargs["params"])
                self.assertEqual(kwargs["headers"]["X-Idempotency-Key"], "refund-key")
                self.assertEqual(kwargs["headers"]["Authorization"], "Bearer TEST_TOKEN")
                self.assertEqual(result["status"], 201)

    def test_full_refund_sends_no_body(self):
        options = RequestOptions(custom_headers={"X-Idempotency-Key": "full-refund-key"})
        response = Mock(status_code=204, content=b"")
        response.json.side_effect = AssertionError("204 must not be decoded as JSON")
        with patch("mercadopago.http.http_client.requests.Session.request") as request:
            request.return_value = response
            result = mercadopago.SDK("TEST_TOKEN").order().refund_transaction(
                "order-1", request_options=options
            )
        request.assert_called_once()
        args, kwargs = request.call_args
        self.assertEqual(args, ("POST", "https://api.mercadopago.com/v1/orders/order-1/refund"))
        self.assertIsNone(kwargs["data"])
        self.assertIsNone(kwargs["params"])
        self.assertEqual(kwargs["headers"]["X-Idempotency-Key"], "full-refund-key")
        response.json.assert_not_called()
        self.assertEqual(result["status"], 204)
        self.assertIsNone(result["response"])

    def test_default_full_refund_sends_no_body(self):
        response = Mock(status_code=201, content=b'{}')
        response.json.return_value = {"id": "REFUND_ID"}
        with patch("mercadopago.http.http_client.requests.Session.request") as request:
            request.return_value = response
            result = mercadopago.SDK("TEST_TOKEN").order().refund_transaction("order-1")
        request.assert_called_once()
        args, kwargs = request.call_args
        self.assertEqual(args, ("POST", "https://api.mercadopago.com/v1/orders/order-1/refund"))
        self.assertIsNone(kwargs["data"])
        self.assertIsNone(kwargs["params"])
        self.assertEqual(result["status"], 201)

    def test_refund_alias_preserves_body_and_options(self):
        payload = {"splits": [{"receiver_id": "receiver-uuid", "amount": "5.00"}]}
        options = RequestOptions(custom_headers={"X-Idempotency-Key": "alias-key"})
        response = Mock(status_code=201, content=b'{}')
        response.json.return_value = {"id": "REFUND_ID"}
        with patch("mercadopago.http.http_client.requests.Session.request") as request:
            request.return_value = response
            result = mercadopago.SDK("TEST_TOKEN").order().refund(
                "order-1", payload, request_options=options
            )
        request.assert_called_once()
        args, kwargs = request.call_args
        self.assertEqual(args, ("POST", "https://api.mercadopago.com/v1/orders/order-1/refund"))
        self.assertEqual(kwargs["data"], json.dumps(payload))
        self.assertEqual(kwargs["headers"]["X-Idempotency-Key"], "alias-key")
        self.assertEqual(result["status"], 201)


if __name__ == "__main__":
    unittest.main()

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
from unittest.mock import Mock, patch

import mercadopago
from mercadopago.config import RequestOptions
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


class TestOrderCreateWireVariants(unittest.TestCase):
    """Verify variant-specific typed create bodies through the public method."""

    def test_split_one_to_many_exact_json(self):
        from mercadopago.resources.order_create import OrderSplitRequest

        sdk, http = _make_sdk()
        request = OrderCreateRequest(
            type="online", total_amount="20.00",
            splits=[OrderSplitRequest(receiver_id="12345", amount="20.00")],
        )
        result = sdk.order().create(request)
        self.assertEqual(result["status"], 201)
        self.assertEqual(http.last_url, "https://api.mercadopago.com/v1/orders")
        self.assertEqual(http.last_data, json.dumps({
            "type": "online", "total_amount": "20.00",
            "splits": [{"receiver_id": "12345", "amount": "20.00"}],
        }))

    def test_point_taxes_exact_json(self):
        from mercadopago.resources.order_create import OrderTaxRequest

        sdk, http = _make_sdk()
        sdk.order().create(OrderCreateRequest(
            type="point", taxes=[OrderTaxRequest(payer_condition="payment_exempt_iva")],
        ))
        self.assertEqual(http.last_url, "https://api.mercadopago.com/v1/orders")
        self.assertEqual(http.last_data, json.dumps({
            "type": "point", "taxes": [{"payer_condition": "payment_exempt_iva"}],
        }))

    def test_qr_discounts_and_taxes_exact_json(self):
        from mercadopago.resources.order_create import (
            OrderDiscountPaymentMethodRequest,
            OrderDiscountRequest,
            OrderTaxRequest,
        )

        sdk, http = _make_sdk()
        sdk.order().create(OrderCreateRequest(
            type="qr",
            taxes=[OrderTaxRequest(payer_condition="payment_taxable_iva")],
            discounts=OrderDiscountRequest(payment_methods=[
                OrderDiscountPaymentMethodRequest(type="credit_card", new_total_amount="10.00"),
            ]),
        ))
        self.assertEqual(http.last_url, "https://api.mercadopago.com/v1/orders")
        self.assertEqual(http.last_data, json.dumps({
            "type": "qr", "taxes": [{"payer_condition": "payment_taxable_iva"}],
            "discounts": {"payment_methods": [
                {"type": "credit_card", "new_total_amount": "10.00"},
            ]},
        }))

    def test_qr_ca_discounts_and_cash_outs_exact_json(self):
        from mercadopago.resources.order_create import (
            OrderDiscountPaymentMethodRequest,
            OrderDiscountRequest,
            OrderTaxRequest,
        )

        sdk, http = _make_sdk()
        sdk.order().create(OrderCreateRequest(
            type="qr",
            transactions=OrderTransactionRequest(cash_outs=[{"amount": "5.00"}]),
            taxes=[OrderTaxRequest(payer_condition="payment_taxable_iva")],
            discounts=OrderDiscountRequest(payment_methods=[
                OrderDiscountPaymentMethodRequest(type="account_money", new_total_amount="15.00"),
            ]),
        ))
        self.assertEqual(http.last_url, "https://api.mercadopago.com/v1/orders")
        self.assertEqual(http.last_data, json.dumps({
            "type": "qr", "transactions": {"cash_outs": [{"amount": "5.00"}]},
            "taxes": [{"payer_condition": "payment_taxable_iva"}],
            "discounts": {"payment_methods": [
                {"type": "account_money", "new_total_amount": "15.00"},
            ]},
        }))

    def test_omission_and_explicit_values_preserved(self):
        sdk, http = _make_sdk()
        sdk.order().create(OrderCreateRequest(type="qr", transactions=OrderTransactionRequest()))
        self.assertEqual(http.last_data, json.dumps({"type": "qr", "transactions": {}}))
        sdk.order().create(OrderCreateRequest(type="online", splits=[]))
        self.assertEqual(http.last_data, json.dumps({"type": "online", "splits": []}))
        sdk.order().create(OrderCreateRequest(
            type="qr", taxes=[],
            discounts={"payment_methods": [{"type": "credit_card", "new_total_amount": "0.00"}]},
        ))
        self.assertEqual(http.last_data, json.dumps({
            "type": "qr", "taxes": [],
            "discounts": {"payment_methods": [
                {"type": "credit_card", "new_total_amount": "0.00"},
            ]},
        }))
        self.assertEqual(
            [entry.name for entry in dataclasses.fields(OrderCreateRequest)][-3:],
            ["splits", "taxes", "discounts"],
        )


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


class TestOrderEventsAndRefundWire(unittest.TestCase):
    """Exercise public Orders methods through the real HTTP adapter, offline."""

    def _post(self, call, status=201, body=None):
        response = Mock(status_code=status, content=b"" if status == 204 else b"{}")
        if status != 204:
            response.json.return_value = body if body is not None else {"id": "refund-1"}
        with patch("mercadopago.http.http_client.requests.Session") as session_factory:
            session = session_factory.return_value.__enter__.return_value
            session.request.return_value = response
            result = call(mercadopago.SDK("TEST_TOKEN"))
            args, kwargs = session.request.call_args
        return result, args, kwargs, response

    def test_simulate_point_status_204(self):
        payload = {
            "status": "processed", "payment_method_id": "visa",
            "payment_method_type": "credit_card", "status_detail": "accredited",
            "installments": 2,
        }
        options = RequestOptions()
        options.access_token = "TEST_TOKEN"
        with patch.object(options, "get_headers", return_value={
            "Authorization": "Bearer TEST_TOKEN", "X-Test-Option": "event",
        }):
            result, args, kwargs, response = self._post(
                lambda sdk: sdk.order().simulate_status("point/one two", payload, options),
                status=204,
            )
        self.assertEqual(args, ("POST", "https://api.mercadopago.com/v1/orders/point%2Fone%20two/events"))
        self.assertEqual(json.loads(kwargs["data"]), payload)
        self.assertEqual(kwargs["headers"]["X-Test-Option"], "event")
        self.assertEqual(kwargs["headers"]["Content-type"], "application/json")
        self.assertIsNone(kwargs["params"])
        self.assertIsInstance(result, mercadopago.MPResponse)
        self.assertEqual(result, {"status": 204, "response": None})
        response.json.assert_not_called()

    def test_simulate_failed_status_forwarded(self):
        payload = {"status": "failed", "status_detail": "insufficient_amount"}
        result, args, kwargs, _ = self._post(
            lambda sdk: sdk.order().simulate_status("point-2", payload), status=204,
        )
        self.assertEqual(args[0], "POST")
        self.assertEqual(json.loads(kwargs["data"]), payload)
        self.assertEqual(result.status_code, 204)

    def _assert_refund(self, payload, alias=False):
        options = RequestOptions()
        options.access_token = "TEST_TOKEN"
        with patch.object(options, "get_headers", return_value={
            "Authorization": "Bearer TEST_TOKEN", "X-Test-Option": "refund",
        }):
            def call(sdk):
                order = sdk.order()
                if alias:
                    return order.refund("order/one", payload, options)
                return order.refund_transaction("order/one", payload, options)

            result, args, kwargs, _ = self._post(call)
        self.assertEqual(args, ("POST", "https://api.mercadopago.com/v1/orders/order%2Fone/refund"))
        self.assertEqual(kwargs["headers"]["X-Test-Option"], "refund")
        self.assertIsNone(kwargs["params"])
        self.assertEqual(kwargs["data"], None if payload is None else json.dumps(payload))
        self.assertEqual(result["status"], 201)

    def test_full_refund_has_no_body(self):
        self._assert_refund(None)

    def test_full_refund_alias_has_no_body(self):
        self._assert_refund(None, alias=True)

    def test_checkout_api_partial_refund(self):
        self._assert_refund({"transactions": [{"id": "checkout-tx", "amount": "10.00"}]})

    def test_point_partial_refund(self):
        self._assert_refund({"transactions": [{"id": "point-tx", "amount": "5.00"}]})

    def test_checkout_pro_split_refund(self):
        self._assert_refund({"splits": [{"user_id": 12345, "amount": "7.00"}]})

    def test_split_one_to_many_refund(self):
        self._assert_refund({"splits": [{"receiver_id": "seller-1", "amount": "3.00"}]})

    def test_refund_alias_preserves_nested_body(self):
        self._assert_refund(
            {"transactions": [{"id": "checkout-tx", "amount": "10.00"}]},
            alias=True,
        )


if __name__ == "__main__":
    unittest.main()

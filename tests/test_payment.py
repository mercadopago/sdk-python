"""Unit tests for the Payment resource using a mock HTTP client."""
import json
import unittest
import warnings

from mercadopago.config import RequestOptions

from tests.base_client_test import BaseClientTest


class TestPayment(BaseClientTest):
    """Test Module: Payment"""

    def test_get(self):
        fixture = self.load_fixture("payment_get.json")
        self.mock_get(fixture)
        result = self.sdk.payment().get(17014025134)
        self.assertEqual(200, result["status"])
        resp = result["response"]
        self.assertEqual(17014025134, resp["id"])
        self.assertEqual("approved", resp["status"])
        self.assertEqual("accredited", resp["status_detail"])
        self.assertEqual("visa", resp["payment_method_id"])
        self.assertEqual("credit_card", resp["payment_type_id"])
        self.assertEqual("BRL", resp["currency_id"])
        self.assertEqual(58.80, resp["transaction_amount"])
        self.assertTrue(resp["captured"])
        self.assertFalse(resp["binary_mode"])
        self.assertEqual(1, resp["installments"])
        self.assertEqual("aggregator", resp["processing_mode"])
        self.assertEqual("test_user@testuser.com", resp["payer"]["email"])
        self.assertIn("transaction_details", resp)
        self.assertIn("card", resp)
        self.assertEqual("503143", resp["card"]["first_six_digits"])
        self.assertEqual("6351", resp["card"]["last_four_digits"])
        self.mock_http.get.assert_called_once()

    def test_get_preserves_expanded_gateway_network_data(self):
        self.mock_get(
            {
                "expanded": {
                    "gateway": {
                        "reference": {
                            "network_data": {
                                "transaction_id": "ABC123",
                                "transaction_link_id": "550e8400",
                            }
                        }
                    }
                }
            }
        )

        result = self.sdk.payment().get(17014025134)

        network_data = result["response"]["expanded"]["gateway"]["reference"]["network_data"]
        self.assertEqual("ABC123", network_data["transaction_id"])
        self.assertEqual("550e8400", network_data["transaction_link_id"])

    def test_search(self):
        fixture = self.load_fixture("payment_search.json")
        self.mock_get(fixture)
        result = self.sdk.payment().search({"status": "approved"})
        self.assertEqual(200, result["status"])
        resp = result["response"]
        self.assertIn("results", resp)
        self.assertIn("paging", resp)
        self.assertEqual(1, resp["paging"]["total"])
        self.assertEqual(30, resp["paging"]["limit"])
        results = resp["results"]
        self.assertIsInstance(results, list)
        self.assertEqual(17014025134, results[0]["id"])
        self.assertEqual("approved", results[0]["status"])
        self.assertEqual("BRL", results[0]["currency_id"])
        self.mock_http.get.assert_called_once()

    def test_create(self):
        fixture = self.load_fixture("payment_create.json")
        self.mock_post(fixture, status=201)
        payment_object = {
            "transaction_amount": 58.80,
            "payment_method_id": "visa",
            "token": "token-001",
            "installments": 1,
            "payer": {"email": "test_user@testuser.com"},
        }
        result = self.sdk.payment().create(payment_object)
        self.assertEqual(201, result["status"])
        resp = result["response"]
        self.assertEqual(17014025134, resp["id"])
        self.assertEqual("pending", resp["status"])
        self.assertEqual("pending_waiting_payment", resp["status_detail"])
        self.assertEqual(58.80, resp["transaction_amount"])
        self.assertEqual("visa", resp["payment_method_id"])
        self.assertEqual("BRL", resp["currency_id"])
        self.assertFalse(resp["captured"])
        self.mock_http.post.assert_called_once()

    def test_create_with_notification_url_warns(self):
        fixture = self.load_fixture("payment_create.json")
        self.mock_post(fixture, status=201)
        payment_object = {
            "transaction_amount": 58.80,
            "payment_method_id": "visa",
            "token": "token-001",
            "installments": 1,
            "payer": {"email": "test_user@testuser.com"},
            "notification_url": "https://example.com/notifications",
        }
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            self.sdk.payment().create(payment_object)
        self.assertTrue(any(issubclass(w.category, DeprecationWarning) for w in caught))

    def test_update(self):
        fixture = self.load_fixture("payment_update.json")
        self.mock_put(fixture)
        result = self.sdk.payment().update(17014025134, {"status": "cancelled"})
        self.assertEqual(200, result["status"])
        resp = result["response"]
        self.assertEqual(17014025134, resp["id"])
        self.assertEqual("cancelled", resp["status"])
        self.assertIn("date_last_updated", resp)
        self.mock_http.put.assert_called_once()

    def test_cancel(self):
        fixture = self.load_fixture("payment_update.json")
        self.mock_put(fixture)
        result = self.sdk.payment().update(17014025134, {"status": "cancelled"})
        self.assertEqual(200, result["status"])
        resp = result["response"]
        self.assertEqual("cancelled", resp["status"])
        self.mock_http.put.assert_called_once()

    def test_capture(self):
        fixture = self.load_fixture("payment_get.json")
        self.mock_put(fixture)
        result = self.sdk.payment().capture(17014025134)
        self.assertEqual(200, result["status"])
        resp = result["response"]
        self.assertEqual(17014025134, resp["id"])
        self.assertEqual("approved", resp["status"])
        self.mock_http.put.assert_called_once()

    def test_capture_with_amount(self):
        fixture = self.load_fixture("payment_get.json")
        self.mock_put(fixture)
        result = self.sdk.payment().capture(17014025134, amount=50.0)
        self.assertEqual(200, result["status"])
        self.mock_http.put.assert_called_once()

    def test_create_raises_for_non_dict(self):
        with self.assertRaises(ValueError):
            self.sdk.payment().create("not-a-dict")

    def test_create_credential_on_file_mit_keeps_contract_fields(self):
        self.mock_post({"id": 20792195337, "status": "approved"})
        request_options = RequestOptions(
            access_token="TEST_TOKEN",
            custom_headers={"X-Expand-Response-Nodes": "gateway.reference"},
        )

        self.sdk.payment().create(
            {
                "transaction_amount": 100,
                "token": "CARD_TOKEN",
                "payment_method_id": "master",
                "payer": {"type": "customer", "id": "CUSTOMER_ID"},
                "point_of_interaction": {
                    "type": "CREDENTIAL_ON_FILE",
                    "sub_type": "recurring",
                    "transaction_data": {
                        "first_transaction": False,
                        "storage": "stored",
                        "transaction_initiator": "merchant",
                        "network_data": {
                            "transaction_id": "MDSKDILUR0909",
                            "transaction_link_id": "8fhc6lioSIexrqS6au-SPA",
                        },
                        "reference": {"id": "20792195335"},
                    },
                },
            },
            request_options,
        )

        call = self.mock_http.post.call_args.kwargs
        transaction_data = json.loads(call["data"])["point_of_interaction"]["transaction_data"]
        self.assertIs(False, transaction_data["first_transaction"])
        self.assertEqual("stored", transaction_data["storage"])
        self.assertEqual("merchant", transaction_data["transaction_initiator"])
        self.assertEqual("8fhc6lioSIexrqS6au-SPA", transaction_data["network_data"]["transaction_link_id"])
        self.assertEqual("20792195335", transaction_data["reference"]["id"])
        self.assertEqual("gateway.reference", call["headers"].get("X-Expand-Response-Nodes"))

    def test_create_returns_expanded_gateway_network_identifiers(self):
        self.mock_post(
            {
                "id": 20792195337,
                "point_of_interaction": None,
                "expanded": {
                    "gateway": {
                        "reference": {
                            "network_transaction_id": "MDSNGCVWM0917",
                            "network_transaction_link_id": "Io20sTh_QtWjHMkJ047gmw",
                        }
                    }
                },
            }
        )

        result = self.sdk.payment().create({"transaction_amount": 100})

        reference = result["response"]["expanded"]["gateway"]["reference"]
        self.assertEqual("MDSNGCVWM0917", reference["network_transaction_id"])
        self.assertEqual("Io20sTh_QtWjHMkJ047gmw", reference["network_transaction_link_id"])

    def test_create_credential_on_file_keeps_optional_location(self):
        self.mock_post({"id": 20792195338, "status": "approved"})

        self.sdk.payment().create(
            {
                "transaction_amount": 100,
                "point_of_interaction": {
                    "type": "CREDENTIAL_ON_FILE",
                    "sub_type": "unscheduled",
                    "location": {"state_id": "AR-B", "source": "collector"},
                    "transaction_data": {
                        "first_transaction": False,
                        "storage": "stored",
                        "transaction_initiator": "merchant",
                    },
                },
            }
        )

        body = json.loads(self.mock_http.post.call_args.kwargs["data"])
        self.assertEqual(
            {"state_id": "AR-B", "source": "collector"},
            body["point_of_interaction"]["location"],
        )

    def test_get_returns_point_of_interaction_location(self):
        self.mock_get(
            {
                "id": 20792195338,
                "point_of_interaction": {
                    "type": "CREDENTIAL_ON_FILE",
                    "location": {"state_id": "AR-B", "source": "collector"},
                },
            }
        )

        result = self.sdk.payment().get(20792195338)

        location = result["response"]["point_of_interaction"]["location"]
        self.assertEqual("AR-B", location["state_id"])
        self.assertEqual("collector", location["source"])


if __name__ == "__main__":
    unittest.main()

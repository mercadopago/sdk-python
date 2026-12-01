"""Order resource for the MercadoPago Orders API.

Wraps ``/v1/orders`` endpoints covering the full order lifecycle: creation,
retrieval, search, processing, capture, cancellation, refund, and
transaction management.

`API reference
<https://www.mercadopago.com/developers/en/reference/online-payments/checkout-api/create-order/post>`_
"""
from dataclasses import is_dataclass

from mercadopago.core import MPBase
from mercadopago.pagination.iterator import search_auto_paging_iter as _paging_iter
from mercadopago.resources.order_create import order_request_to_dict


class Order(MPBase):
    """Manages orders and their associated transactions.

    An order groups one or more payment transactions and supports a
    two-step (authorise then capture) flow as well as direct processing.

    Automatic Payments (AP) — supported keys for ``stored_credential`` dict:

    .. code-block:: python

        "stored_credential": {
            "payment_initiator": str,      # "cardholder" | "merchant"
            "reason": str,                 # "recurring" | "installment" | "unscheduled"
            "store_payment_method": bool,
            "first_payment": bool,
            "prev_transaction_ref": str,   # ID of the previous transaction in the series.
                                           # Required from the second charge onwards.
        }

    Supported keys for ``automatic_payments`` dict:

    .. code-block:: python

        "automatic_payments": {
            "payment_profile_id": str,     # Stored payment profile ID.
            "retries": int,                # Max retry attempts on failure.
            "schedule_date": str,          # ISO 8601 scheduled charge date.
            "due_date": str,               # ISO 8601 payment due date.
        }

    Supported keys for ``subscription_data`` dict:

    .. code-block:: python

        "subscription_data": {
            "invoice_id": str,             # ID of the invoice being paid.
            "billing_date": str,           # ISO 8601 billing date.
            "subscription_sequence": {
                "number": int,             # Current payment number in the series.
                "total": int,              # Total payments in the subscription.
            },
            "invoice_period": {
                "type": str,               # "monthly" | "daily" | "yearly".
                "period": int,             # Number of period units.
            },
        }

    Supported keys for ``integration_data`` dict (root of order request):

    .. code-block:: python

        "integration_data": {
            "integrator_id": str,          # Certified integrator ID.
            "platform_id": str,            # Platform ID assigned by MercadoPago.
            "corporation_id": str,         # Corporation ID for multi-account setups.
            "sponsor": {
                "id": str,                 # MercadoPago user ID of the sponsor.
            },
        }
    """

    def search(self, filters=None, request_options=None):
        """Searches orders matching the given filters.

        Args:
            filters: Query-string parameters (e.g. ``external_reference``).
            request_options: Per-call configuration overrides.

        Returns:
            dict: Paginated list of matching orders.

        Reference: https://www.mercadopago.com/developers/en/reference/online-payments/checkout-api/search-order/get
        """
        return self._get(uri="/v1/orders", filters=filters,
                         request_options=request_options)

    def create(self, order_object, request_options=None):
        """Creates a new order.

        Accepts either a plain ``dict`` (the historical, dynamic route) or an
        :class:`~mercadopago.resources.order_create.OrderCreateRequest` typed
        dataclass. When a dataclass is passed it is converted to a ``dict`` with
        ``None`` fields omitted, producing the same JSON body as the dict route
        (DD-3). The dict route is unchanged and fully backward compatible.

        Args:
            order_object: Dict describing the order (items, transactions,
                payer, etc.), or an ``OrderCreateRequest`` dataclass instance.
            request_options: Per-call configuration overrides.

        Raises:
            ValueError: If *order_object* is neither a ``dict`` nor a dataclass
                instance.

        Returns:
            dict: Created order including its ``id``.

        Reference: https://www.mercadopago.com/developers/en/reference/online-payments/checkout-api/create-order/post
        """
        if is_dataclass(order_object) and not isinstance(order_object, type):
            order_object = order_request_to_dict(order_object)
        elif not isinstance(order_object, dict):
            raise ValueError("Param order_object must be a Dictionary or an OrderCreateRequest")

        return self._post(uri="/v1/orders", data=order_object, request_options=request_options)

    def get(self, order_id, request_options=None):
        """Retrieves a single order by its ID.

        Args:
            order_id: String identifier of the order.
            request_options: Per-call configuration overrides.

        Raises:
            ValueError: If *order_id* is not a ``str``.

        Returns:
            dict: Full order object.

        Reference: https://www.mercadopago.com/developers/en/reference/online-payments/checkout-api/get-order/get
        """

        if not isinstance(order_id, str):
            raise ValueError("Param order_id must be a string")

        return self._get(
            uri="/v1/orders/" + self._path_param(order_id),
            request_options=request_options,
        )

    def process(self, order_id, request_options=None):
        """Processes (executes payment for) an existing order.

        Triggers the payment flow for all transactions attached to the
        order.  The *order_id* is the value returned by :meth:`create`.

        Args:
            order_id: String identifier of the order to process.
            request_options: Per-call configuration overrides.

        Raises:
            ValueError: If *order_id* is not a ``str``.

        Returns:
            dict: Processed order with updated transaction statuses.

        Reference: https://www.mercadopago.com/developers/en/reference/online-payments/checkout-api/process-order/post
        """

        if not isinstance(order_id, str):
            raise ValueError("Param order_id must be a string")

        return self._post(
            uri=f"/v1/orders/{self._path_param(order_id)}/process",
            request_options=request_options,
        )

    def simulate_status(self, order_id, status_object, request_options=None):
        """Simulates a Point order's final status using test credentials.

        Args:
            order_id: String identifier of the Point order.
            status_object: Dict with the desired ``status`` and any
                status-dependent payment method or detail fields.
            request_options: Per-call configuration overrides.

        Raises:
            ValueError: If *order_id* is not a ``str`` or *status_object*
                is not a ``dict``.

        Returns:
            dict: Response with status 204 and no content on success.
        """
        if not isinstance(order_id, str):
            raise ValueError("Param order_id must be a string")
        if not isinstance(status_object, dict):
            raise ValueError("Param status_object must be a Dictionary")

        return self._post(
            uri=f"/v1/orders/{self._path_param(order_id)}/events",
            data=status_object,
            request_options=request_options,
        )

    def cancel(self, order_id, request_options=None):
        """Cancels an existing order.

        Only orders that have not yet been fully captured can be cancelled.

        Args:
            order_id: String identifier of the order.
            request_options: Per-call configuration overrides.

        Raises:
            ValueError: If *order_id* is not a ``str``.

        Returns:
            dict: Order cancellation response.

        Reference: https://www.mercadopago.com/developers/en/reference/online-payments/checkout-api/cancel-order/post
        """
        if not isinstance(order_id, str):
            raise ValueError("Param order_id must be a string")

        return self._post(
            uri=f"/v1/orders/{self._path_param(order_id)}/cancel",
            request_options=request_options,
        )

    def capture(self, order_id, request_options=None):
        """Captures a previously authorised order.

        Used in two-step payment flows where the order was created with
        ``capture=false``.

        Args:
            order_id: String identifier of the order to capture.
            request_options: Per-call configuration overrides.

        Raises:
            ValueError: If *order_id* is not a ``str``.

        Returns:
            dict: Captured order with updated transaction statuses.

        Reference: https://www.mercadopago.com/developers/en/reference/online-payments/checkout-api/capture-order/post
        """

        if not isinstance(order_id, str):
            raise ValueError("Param order_id must be a string")

        return self._post(
            uri=f"/v1/orders/{self._path_param(order_id)}/capture",
            request_options=request_options,
        )

    def create_transaction(self, order_id, transaction_object, request_options=None):
        """Adds a payment transaction to an existing order.

        Args:
            order_id: Identifier of the parent order.
            transaction_object: Dict with transaction details (payment
                method, amount, token, etc.).
            request_options: Per-call configuration overrides.

        Raises:
            ValueError: If *transaction_object* is not a ``dict``.
            Exception: If the API does not return HTTP 201.

        Returns:
            dict: Created transaction response.
        """
        if not isinstance(transaction_object, dict):
            raise ValueError("Param transaction_object must be a Dictionary")

        return self._post(
            uri=f"/v1/orders/{self._path_param(order_id)}/transactions",
            data=transaction_object,
            request_options=request_options,
        )

    def update_transaction(
        self, order_id, transaction_id, transaction_object, request_options=None
    ):
        """Updates a transaction within an order.

        Args:
            order_id: Identifier of the parent order.
            transaction_id: Identifier of the transaction to update.
            transaction_object: Dict with the fields to modify.
            request_options: Per-call configuration overrides.

        Raises:
            ValueError: If *transaction_object* is not a ``dict``.
            Exception: If the API does not return HTTP 200.

        Returns:
            dict: Updated transaction response.
        """
        if not isinstance(transaction_object, dict):
            raise ValueError("Param transaction_object must be a Dictionary")

        return self._put(
            uri=f"/v1/orders/{self._path_param(order_id)}"
            f"/transactions/{self._path_param(transaction_id)}",
            data=transaction_object,
            request_options=request_options,
        )

    def refund_transaction(self, order_id, transaction_object=None, request_options=None):
        """Refunds an order's transactions.

        For a Checkout API or Point partial refund, pass a dict with
        a ``transactions`` array containing payment ``id`` and ``amount``
        entries, for example
        ``{"transactions": [{"id": "PAY-123", "amount": "25.00"}]}``.
        Checkout Pro split refunds instead use ``splits`` entries
        with an integer ``user_id`` and optional ``amount``; Split 1:N
        refunds use ``splits`` entries with a string ``receiver_id`` and
        optional ``amount``. Pass ``None`` (the default) for a bodyless
        full refund. The supplied dict is forwarded unchanged.

        Args:
            order_id: Identifier of the order to refund.
            transaction_object: Optional dict containing
                a ``transactions`` array for Checkout API/Point or ``splits``
                for Checkout Pro/Split 1:N partial refunds. Omit for a
                bodyless full refund.
            request_options: Per-call configuration overrides.

        Raises:
            ValueError: If *transaction_object* is provided but not a ``dict``.

        Returns:
            dict: Refund confirmation response.

        Reference: https://www.mercadopago.com/developers/en/reference/online-payments/checkout-api/refund-order/post
        """
        if transaction_object is not None and not isinstance(transaction_object, dict):
            raise ValueError("Param transaction_object must be a Dictionary")

        return self._post(
            uri=f"/v1/orders/{self._path_param(order_id)}/refund",
            data=transaction_object,
            request_options=request_options,
        )

    def refund(self, order_id, refund_object=None, request_options=None):
        """Refunds an order.

        Alias for :meth:`refund_transaction` that matches the Orders API
        endpoint name while keeping the existing method for backwards
        compatibility.

        Args:
            order_id: Identifier of the order to refund.
            refund_object: Optional dict for partial refund details.
            request_options: Per-call configuration overrides.

        Returns:
            dict: Refund confirmation response.
        """
        return self.refund_transaction(order_id, refund_object, request_options)

    def delete_transaction(self, order_id, transaction_id, request_options=None):
        """Removes a transaction from an order.

        Only transactions that have not been processed can be deleted.

        Args:
            order_id: Identifier of the parent order.
            transaction_id: Identifier of the transaction to remove.
            request_options: Per-call configuration overrides.

        Raises:
            ValueError: If *order_id* or *transaction_id* is not a ``str``.
            Exception: If the API does not return HTTP 204.

        Returns:
            dict: Empty response with status 204 on success.
        """
        if not isinstance(order_id, str) or not isinstance(transaction_id, str):
            raise ValueError("Params order_id and transaction_id must be strings")

        return self._delete(
            uri=f"/v1/orders/{self._path_param(order_id)}"
            f"/transactions/{self._path_param(transaction_id)}",
            request_options=request_options,
        )

    def search_auto_paging_iter(self, filters=None, request_options=None, limit=100):
        """Lazily yields all items matching *filters* across all pages."""
        return _paging_iter(self.search, filters, request_options, limit)

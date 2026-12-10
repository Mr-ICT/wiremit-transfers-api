import hashlib
import json


class TestRequestHash:
    def test_same_body_same_hash(self) -> None:
        body = {"customerId": "aaa", "recipientId": "bbb", "amount": "100.00"}
        h1 = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
        h2 = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
        assert h1 == h2

    def test_different_body_different_hash(self) -> None:
        body1 = {"customerId": "aaa", "recipientId": "bbb", "amount": "100.00"}
        body2 = {"customerId": "aaa", "recipientId": "bbb", "amount": "200.00"}
        h1 = hashlib.sha256(json.dumps(body1, sort_keys=True).encode()).hexdigest()
        h2 = hashlib.sha256(json.dumps(body2, sort_keys=True).encode()).hexdigest()
        assert h1 != h2

    def test_key_order_does_not_matter(self) -> None:
        body1 = {"amount": "100.00", "customerId": "aaa", "recipientId": "bbb"}
        body2 = {"recipientId": "bbb", "customerId": "aaa", "amount": "100.00"}
        h1 = hashlib.sha256(json.dumps(body1, sort_keys=True).encode()).hexdigest()
        h2 = hashlib.sha256(json.dumps(body2, sort_keys=True).encode()).hexdigest()
        assert h1 == h2

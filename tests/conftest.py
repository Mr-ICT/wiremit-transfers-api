import pytest

from app.main import create_app
from tests.support.envelope import EnvelopeClient, envelope_client


@pytest.fixture
def api_client() -> EnvelopeClient:
    """The real app behind a client that checks the envelope on every response (R9, R10).

    No `with` block, so the lifespan (settings, database engine) does not run; tests that need
    the database start it themselves.
    """
    return envelope_client(create_app())

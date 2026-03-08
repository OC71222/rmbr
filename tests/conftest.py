import os
import pytest
from unittest.mock import MagicMock, patch

os.environ.setdefault("MONGODB_URI", "mongodb://localhost:27017/test")
os.environ.setdefault("OPENAI_API_KEY", "sk-test")


@pytest.fixture
def mock_collection():
    with patch("db.db._get_collection") as mock:
        collection = MagicMock()
        mock.return_value = collection
        yield collection


@pytest.fixture
def mock_embed():
    with patch("db.db.embed_task") as mock:
        mock.return_value = [0.1] * 1536
        yield mock

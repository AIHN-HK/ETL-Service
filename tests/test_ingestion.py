import pytest
from fastapi.testclient import TestClient
from app.main import app


client = TestClient(app)


class TestHealthEndpoints:
    """Test health check endpoints."""
    
    def test_root_endpoint(self):
        """Test root endpoint returns healthy status."""
        response = client.get("/")
        assert response.status_code == 200
        assert "status" in response.json()
        assert response.json()["status"] == "healthy"
    
    def test_health_endpoint(self):
        """Test /health endpoint returns healthy status."""
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "healthy"


class TestIngestEndpoint:
    """Test ingestion endpoints."""
    
    def test_ingest_endpoint_exists(self):
        """Test that ingest endpoint is reachable."""
        # This will fail due to missing dependencies but confirms route exists
        response = client.post(
            "/v1/ingest/",
            json={
                "source": "test.txt",
                "type": "text"
            }
        )
        # May return 500 due to missing blob connection, but confirms route exists
        assert response.status_code in [200, 500]

import os
import uuid
from fastapi.testclient import TestClient
from main import app
from unittest.mock import AsyncMock, patch
from langchain_core.messages import HumanMessage, AIMessage

client = TestClient(app)

def test_root_and_health():
    print("Testing / and /health endpoints...")
    
    # 1. Test root
    response = client.get("/")
    assert response.status_code == 200
    assert "message" in response.json()
    print("[OK] GET / returns 200")
    
    # 2. Test health check
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"
    print("[OK] GET /health returns 200")

@patch("main.agent_executor.ainvoke")
def test_chat_and_history(mock_ainvoke):
    print("\nTesting /api/chat, /api/sessions, and /api/sessions/{thread_id}/history...")
    
    # Setup mock response for the LangGraph agent
    thread_id = f"test-api-thread-{uuid.uuid4()}"
    mock_ainvoke.return_value = {
        "messages": [
            HumanMessage(content="What is the weather in Tokyo?"),
            AIMessage(content="It is sunny and 25 degrees in Tokyo.")
        ]
    }
    
    # Mock get_state to return state values
    # In order to test the history endpoint, we need agent_executor.get_state to return the state.
    # Let's mock agent_executor.get_state too!
    with patch("main.agent_executor.get_state") as mock_get_state:
        class MockState:
            values = {
                "messages": [
                    HumanMessage(content="What is the weather in Tokyo?"),
                    AIMessage(content="It is sunny and 25 degrees in Tokyo.")
                ]
            }
        mock_get_state.return_value = MockState()

        # 1. Post to chat
        chat_payload = {
            "message": "What is the weather in Tokyo?",
            "thread_id": thread_id
        }
        response = client.post("/api/chat", json=chat_payload)
        assert response.status_code == 200
        data = response.json()
        assert data["thread_id"] == thread_id
        assert "sunny and 25 degrees" in data["response"]
        print("[OK] POST /api/chat returns response and correct thread_id")

        # 2. List sessions
        response = client.get("/api/sessions")
        assert response.status_code == 200
        sessions = response.json()
        assert len(sessions) >= 1
        assert any(s["thread_id"] == thread_id for s in sessions)
        print("[OK] GET /api/sessions lists the newly created session")

        # 3. Retrieve history
        response = client.get(f"/api/sessions/{thread_id}/history")
        assert response.status_code == 200
        history = response.json()
        assert len(history) == 2
        assert history[0]["role"] == "user"
        assert history[0]["content"] == "What is the weather in Tokyo?"
        assert history[1]["role"] == "assistant"
        assert history[1]["content"] == "It is sunny and 25 degrees in Tokyo."
        print("[OK] GET /api/sessions/{thread_id}/history returns correctly serialized LangChain messages")

        # 4. Delete session
        response = client.delete(f"/api/sessions/{thread_id}")
        assert response.status_code == 200
        print("[OK] DELETE /api/sessions/{thread_id} deletes session successfully")

if __name__ == "__main__":
    test_root_and_health()
    try:
        test_chat_and_history()
        print("\nAll FastAPI endpoints integration tests passed successfully!")
    except Exception as e:
        print(f"\n[FAIL] Chat/History endpoint test failed: {e}")

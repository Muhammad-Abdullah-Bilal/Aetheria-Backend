import os
import uuid
from dotenv import load_dotenv
from database import create_or_update_session, get_sessions, delete_session, use_mongodb

# Load variables
load_dotenv()

def test_storage():
    print("Verifying Storage Status...")
    if use_mongodb:
        print("[OK] MongoDB Persistence is active.")
    else:
        print("[INFO] Operating in In-Memory fallback mode (MongoDB was unavailable).")
        
    print("\nTesting Session CRUD Operations...")
    test_id = f"test-thread-{uuid.uuid4()}"
    
    # 1. Create session
    try:
        session = create_or_update_session(test_id, title="Test Weather Session")
        print(f"[OK] Created session: {session['thread_id']} | Title: {session['title']}")
    except Exception as e:
        print(f"[FAIL] Failed to create session: {e}")
        return False
        
    # 2. Get sessions
    try:
        sessions = get_sessions()
        test_session_found = any(s['thread_id'] == test_id for s in sessions)
        if test_session_found:
            print(f"[OK] Retrieved sessions list containing our test session! Total sessions: {len(sessions)}")
        else:
            print("[FAIL] Test session not found in list.")
            return False
    except Exception as e:
        print(f"[FAIL] Failed to retrieve sessions: {e}")
        return False
        
    # 3. Update session
    try:
        updated = create_or_update_session(test_id, title="Updated Test Weather Session")
        print(f"[OK] Updated session title: {updated['title']}")
    except Exception as e:
        print(f"[FAIL] Failed to update session: {e}")
        return False
        
    # 4. Delete session
    try:
        delete_session(test_id)
        sessions_after = get_sessions()
        test_session_found = any(s['thread_id'] == test_id for s in sessions_after)
        if not test_session_found:
            print("[OK] Deleted session metadata and checkpointer entries successfully!")
        else:
            print("[FAIL] Session was not deleted.")
            return False
    except Exception as e:
        print(f"[FAIL] Failed to delete session: {e}")
        return False
        
    print("\nAll database/session operations tests passed successfully!")
    return True

if __name__ == "__main__":
    test_storage()

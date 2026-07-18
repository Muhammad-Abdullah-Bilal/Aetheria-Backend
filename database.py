import os
import logging
from datetime import datetime
from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import ServerSelectionTimeoutError
from langgraph.checkpoint.mongodb import MongoDBSaver
from langgraph.checkpoint.memory import MemorySaver

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Load environment variables from .env
load_dotenv()

MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
MONGODB_DB_NAME = os.getenv("MONGODB_DB_NAME", "weather_agent_db")

# Connection variables
use_mongodb = False
checkpointer = None
sessions_collection = None
db = None
_in_memory_sessions = {}

# Try connecting to MongoDB with a short timeout
try:
    logger.info(f"Connecting to MongoDB at {MONGODB_URI}...")
    client = MongoClient(MONGODB_URI, serverSelectionTimeoutMS=2000)
    # Trigger a connection attempt
    client.admin.command('ping')
    
    db = client[MONGODB_DB_NAME]
    checkpointer = MongoDBSaver(client, db_name=MONGODB_DB_NAME)
    sessions_collection = db["chat_sessions"]
    use_mongodb = True
    logger.info("✔ MongoDB connection successful. Using MongoDB for state persistence.")
except (ServerSelectionTimeoutError, Exception) as e:
    logger.warning(
        f"⚠️ MongoDB connection failed: {e}.\n"
        f"Falling back to in-memory checkpointer (MemorySaver) and session storage. "
        f"Chat sessions will NOT persist across server restarts."
    )
    use_mongodb = False
    checkpointer = MemorySaver()

def create_or_update_session(thread_id: str, title: str = None) -> dict:
    """
    Creates a new chat session metadata entry or updates an existing one's updated_at timestamp.
    If title is provided, updates the title.
    """
    now = datetime.utcnow()
    
    if use_mongodb and sessions_collection is not None:
        update_data = {
            "updated_at": now
        }
        set_on_insert = {
            "created_at": now
        }
        
        if title:
            update_data["title"] = title
        else:
            set_on_insert["title"] = "Chat Session"

        session = sessions_collection.find_one_and_update(
            {"thread_id": thread_id},
            {
                "$set": update_data,
                "$setOnInsert": set_on_insert
            },
            upsert=True,
            return_document=True
        )
        return session
    else:
        # In-memory storage fallback
        if thread_id not in _in_memory_sessions:
            _in_memory_sessions[thread_id] = {
                "thread_id": thread_id,
                "title": title or "Chat Session",
                "created_at": now,
                "updated_at": now
            }
        else:
            _in_memory_sessions[thread_id]["updated_at"] = now
            if title:
                _in_memory_sessions[thread_id]["title"] = title
        return _in_memory_sessions[thread_id]

def get_sessions() -> list:
    """
    Retrieves all chat sessions sorted by updated_at descending.
    """
    if use_mongodb and sessions_collection is not None:
        sessions = list(sessions_collection.find({}, {"_id": 0}).sort("updated_at", -1))
        # Format datetime objects to ISO strings
        for session in sessions:
            if "created_at" in session:
                session["created_at"] = session["created_at"].isoformat()
            if "updated_at" in session:
                session["updated_at"] = session["updated_at"].isoformat()
        return sessions
    else:
        # In-memory fallback: sort by updated_at descending
        sessions = sorted(_in_memory_sessions.values(), key=lambda s: s["updated_at"], reverse=True)
        formatted_sessions = []
        for s in sessions:
            formatted_sessions.append({
                "thread_id": s["thread_id"],
                "title": s["title"],
                "created_at": s["created_at"].isoformat(),
                "updated_at": s["updated_at"].isoformat()
            })
        return formatted_sessions

def delete_session(thread_id: str):
    """
    Deletes the session metadata and all related checkpoint states.
    """
    if use_mongodb and db is not None:
        sessions_collection.delete_one({"thread_id": thread_id})
        db["checkpoints"].delete_many({"thread_id": thread_id})
        db["checkpoint_writes"].delete_many({"thread_id": thread_id})
    else:
        # In-memory deletion
        if thread_id in _in_memory_sessions:
            del _in_memory_sessions[thread_id]
        # For MemorySaver, the checkpoints are stored in memory and will naturally clear
        # on restart. There is no need for manual deletion from MemorySaver.

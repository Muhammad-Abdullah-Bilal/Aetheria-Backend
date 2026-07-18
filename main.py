import os
import uuid
import logging
from typing import Optional, List, Dict, Any
import uvicorn
from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Import database helpers and agent executor
from database import create_or_update_session, get_sessions, delete_session, db, use_mongodb
from agent import agent_executor

app = FastAPI(
    title="Weather Agent API",
    description="A FastAPI backend for the Weather Agent powered by LangChain, LangGraph, and MongoDB",
    version="0.1.0",
)

# Enable CORS for frontend integration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify actual frontend origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Print database status
if use_mongodb:
    logger.info("✔ Successfully initialized database with MongoDB persistence.")
else:
    logger.warning("⚠️ Database initialized in IN-MEMORY MODE (MongoDB connection failed).")

# Pydantic Schemas
class ChatRequest(BaseModel):
    message: str = Field(..., description="The user message to send to the weather agent")
    thread_id: Optional[str] = Field(None, description="The unique session ID. If not provided, a new one will be created.")

class ChatResponse(BaseModel):
    response: str = Field(..., description="The agent's reply")
    thread_id: str = Field(..., description="The session ID associated with this chat")

class SessionResponse(BaseModel):
    thread_id: str
    title: str
    created_at: str
    updated_at: str

class MessageHistoryItem(BaseModel):
    role: str = Field(..., description="The role of the sender: user, assistant, system, or tool")
    content: str = Field(..., description="The text content of the message")
    name: Optional[str] = Field(None, description="The name of the tool (applicable only for tool messages)")

@app.get("/")
async def root():
    return {
        "message": "Welcome to the Weather Agent API",
        "status": "running",
        "docs_url": "/docs"
    }

@app.get("/health")
async def health_check():
    return {"status": "healthy"}

@app.post("/api/chat", response_model=ChatResponse)
async def chat_endpoint(request: ChatRequest):
    """
    Sends a message to the weather agent, running it through the LangGraph ReAct executor.
    Maintains conversational history by associating it with a thread_id.
    """
    # 1. Generate or validate thread_id
    is_new_session = False
    thread_id = request.thread_id
    if not thread_id or thread_id.strip() == "":
        thread_id = str(uuid.uuid4())
        is_new_session = True
        
    logger.info(f"Received message for thread_id {thread_id}: {request.message}")
    
    # 2. Derive a user-friendly title if this is a new session
    title = None
    if is_new_session:
        title = request.message[:35] + ("..." if len(request.message) > 35 else "")
    
    # Create or update session metadata
    try:
        create_or_update_session(thread_id, title=title)
    except Exception as e:
        logger.error(f"Error updating session metadata: {e}")
        # We don't crash the request if metadata update fails, but log it

    # 3. Invoke the LangGraph agent
    config = {"configurable": {"thread_id": thread_id}}
    input_state = {"messages": [("user", request.message)]}
    
    try:
        # Run agent graph
        response_state = await agent_executor.ainvoke(input_state, config=config)
        
        # The agent returns the state dictionary with the updated list of messages
        messages = response_state.get("messages", [])
        if not messages:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Agent finished with empty messages."
            )
            
        # Get final response text (last message in sequence, which should be the AI response)
        final_msg = messages[-1]
        response_text = final_msg.content
        
        # Update updated_at timestamp in the session metadata
        create_or_update_session(thread_id)
        
        return ChatResponse(
            response=response_text,
            thread_id=thread_id
        )
        
    except Exception as e:
        logger.error(f"Agent execution error: {e}")
        # Provide a descriptive error message to the user, suggesting API key issue if appropriate
        error_detail = str(e)
        if "API_KEY" in error_detail or "API key" in error_detail or "APIKey" in error_detail or "apiKey" in error_detail:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="OpenAI API authentication failed. Please make sure OPENAI_API_KEY is correctly set in backend/.env file."
            )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Agent execution failed: {error_detail}"
        )

@app.get("/api/sessions", response_model=List[SessionResponse])
async def list_sessions():
    """
    Returns a list of all active chat sessions sorted by latest activity first.
    Useful for populating the frontend sidebar.
    """
    try:
        sessions = get_sessions()
        return sessions
    except Exception as e:
        logger.error(f"Failed to fetch sessions: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve chat sessions: {str(e)}"
        )

@app.get("/api/sessions/{thread_id}/history", response_model=List[MessageHistoryItem])
async def get_session_history(thread_id: str):
    """
    Fetches the message history for a given session/thread from the LangGraph checkpointer.
    Converts LangChain messages into standard role/content JSON items for the frontend.
    """
    config = {"configurable": {"thread_id": thread_id}}
    
    try:
        state = agent_executor.get_state(config)
        
        # If no state or messages exist, return empty list
        if not state or not state.values:
            return []
            
        messages = state.values.get("messages", [])
        
        formatted_messages = []
        for msg in messages:
            # Determine role from class name or fields
            cls_name = msg.__class__.__name__
            name = getattr(msg, "name", None)
            
            if cls_name == "HumanMessage":
                role = "user"
            elif cls_name == "AIMessage":
                role = "assistant"
            elif cls_name == "SystemMessage":
                role = "system"
            elif cls_name == "ToolMessage":
                role = "tool"
            else:
                # Fallback role checks
                role = getattr(msg, "type", "assistant")
                if role not in ["user", "assistant", "system", "tool"]:
                    role = "assistant"
                    
            formatted_messages.append(
                MessageHistoryItem(
                    role=role,
                    content=msg.content,
                    name=name
                )
            )
            
        return formatted_messages
        
    except Exception as e:
        logger.error(f"Failed to retrieve history for thread {thread_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch history: {str(e)}"
        )

@app.delete("/api/sessions/{thread_id}")
async def delete_session_endpoint(thread_id: str):
    """
    Deletes a session and clears all its conversation history from MongoDB.
    """
    try:
        delete_session(thread_id)
        return {"message": "Session and history successfully deleted."}
    except Exception as e:
        logger.error(f"Failed to delete session {thread_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete session: {str(e)}"
        )

if __name__ == "__main__":
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)

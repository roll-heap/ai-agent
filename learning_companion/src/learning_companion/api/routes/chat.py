from fastapi import Request, APIRouter
from langchain_core.messages import HumanMessage
from pydantic import BaseModel

chat_route = APIRouter()

class ChatRequest(BaseModel):
    message: str

@chat_route.post("/chat")
async def chat(request:Request, chat_vo: ChatRequest):
    tutor_graph = request.app.state.tutor_graph
    result = await tutor_graph.ainvoke(
        {
            "messages":[
                HumanMessage(content=chat_vo.message)
            ]
        },
        config={
            "configurable":{
                "thread_id":"test-thread-001"
            }
        }
    )
    return {"response": result["messages"][-1].content}
from fastapi import Request, APIRouter
from langchain_core.messages import HumanMessage

route = APIRouter()

@route.get("/test/model")
async def test_model(request:Request):
    chat_model = request.app.state.chat_model
    response = await chat_model.ainvoke(
        [HumanMessage(content="你好，请简单介绍一下自己。")]
    )
    return {"response": response.content}
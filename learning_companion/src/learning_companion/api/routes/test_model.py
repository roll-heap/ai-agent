from fastapi import Request
from langchain_core.messages import HumanMessage

from learning_companion.main import app


@app.get("/test/model")
async def test_model(request:Request):
    chat_model = request.app.state.chat_model
    response = await chat_model.ainvoke(
        [HumanMessage(content="你好，请简单介绍一下自己。")]
    )
    return {"response": response.content}
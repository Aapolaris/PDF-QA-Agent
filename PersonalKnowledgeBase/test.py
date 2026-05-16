import json
import asyncio

async def intent_recognition(query: str):
    """use llm to recognize the intent of the query, return 'qa' or 'summarize'"""
    from prompts.intent import intent_prompt
    from config import llm

    prompt = intent_prompt.invoke({'query': query}).to_messages()[0].content
    resp = await llm.ainvoke(prompt)
    print(f"LLM response for intent recognition:\n {resp.content}")
    try:
        data = json.loads(resp.content)
        intent = data["intent"]
    except Exception as e:
        print(f"意图识别失败, 错误: {e}")
        intent = "qa"  # default to qa if parsing fails
    return intent

if __name__ == '__main__':
    while True:
        query = input("请输入查询 (输入 'q' 退出): ")
        if query.lower() == 'q':
            break
        intent = asyncio.run(intent_recognition(query))
        print(f"识别到的意图: {intent}")
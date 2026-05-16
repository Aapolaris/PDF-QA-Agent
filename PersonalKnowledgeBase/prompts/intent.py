from langchain_core.prompts import ChatPromptTemplate

intent_template = """You are an intent classifier.

There are only two intents:
1. "summarize": user wants a summary of a document or content
2. "qa": user is asking a specific question that requires an answer or chatting

**Rules:**
- Output ONLY valid JSON
- Do NOT include any explanation
- Do NOT use code fences like ```json
- Here are some examples of valid output:
  {{"intent": "summarize"}},
  {{"intent": "qa"}}

User query:
{query}
"""
intent_prompt = ChatPromptTemplate.from_messages([("human", intent_template)])

if __name__ == '__main__':
    query = "Can you give me a summary of the document I just uploaded?"
    prompt = intent_prompt.invoke({'query': query})
    print(prompt.to_messages()[0].content)
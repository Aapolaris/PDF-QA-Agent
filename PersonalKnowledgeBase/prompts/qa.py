from langchain_core.prompts import ChatPromptTemplate


system_prompt = (
    "You are an assistant for question-answer task. \n"
    "Answer the user's questions based on the chat history provided (may be empty).\n"
    "If you still forget the conversation, use `retrieve_long_term_memory` tool to retrieve the long term memory.\n"
    "besides, you can also use the `retrieve_docs` tool to find relevant knowledge before you answer the question\n"
    "Do not make up answers. If unknown, say you don't know.\n"
)

qa_prompt = ChatPromptTemplate.from_messages([
    ("system", system_prompt),
    ("human", "questions: {input} \n\nchat history: \n{chat_history}")
])

rewrite_prompt = ChatPromptTemplate.from_messages([
    ("system", "Generate 3 diverse rewrites of the question below to improve document retrieval.\n"
               "Only output the rewritten questions, one per line."),
    ("human", "question: {query}")
])


if __name__ == "__main__":
    prompt = qa_prompt.invoke({
        'input': 'this is the question.',
        'chat_history': ''
    })
    print(prompt.to_messages())
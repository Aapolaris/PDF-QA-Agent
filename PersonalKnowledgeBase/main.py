import asyncio

from langchain_core.messages import HumanMessage, AIMessage
from langchain_community.retrievers import BM25Retriever

from logger import logger
from config import llm, embeddings, args
from ingestion.get_file_chunks import ingest_file_chunks
from graphs.orchestrator import build_orchestrator
from utils.database_operation import create_chroma_for_docs, save_conversation_to_mysql


async def chat(query: str, session_id: str):
    session = args.SESSIONS[session_id]
    app_agent = session['app_agent']
    state = {
        'task': "",
        "query": query,
        "contents": session['docs'],
        "final_answer": '',
        "final_summary": '',
        "history": session.get("history", []),
    }
    config = {'configurable': {'thread_id': session_id}}
    result = await app_agent.ainvoke(state, config)
    return result


async def main():
    # 1. 提取pdf内容
    session_id = "test"
    docs = ingest_file_chunks(args.pdf_file_path)
    vector_store = create_chroma_for_docs(docs, session_id)
    bm25 = BM25Retriever.from_documents(docs, k=args.retrieve_num)

    # 2. 获取agent
    app = build_orchestrator(session_id)

    session = {
        "vector_store": vector_store,
        "bm25_retriever": bm25,
        "app_agent": app,
        "docs": docs,
        "history": [],
        "metadatas": {"filename": args.pdf_file_path},
    }
    args.SESSIONS[session_id] = session

    query = ""
    while query != "q":
        query = input("human: ")
        if query == "q":
            break
        logger.warning(f"Processing your query: {query}")

        result = await chat(query, session_id)

        if result['task'] == 'summarize':
            answer = result['final_summary']
            logger.warning(f"Summary Agent: {answer}")
        else:
            answer = result['final_answer']
            logger.warning(f"QA Agent: {answer}")

        session['history'] = session.get('history', []) + [
            HumanMessage(content=query),
            AIMessage(content=answer),
        ]
        result = save_conversation_to_mysql(session_id, session)
        if result is not None:
            session['vector_store'] = result
            args.SESSION[session_id] = session


if __name__ == '__main__':
    asyncio.run(main())


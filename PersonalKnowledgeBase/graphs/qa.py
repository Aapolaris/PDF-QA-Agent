from prompts.qa import rewrite_prompt
from logger import logger
from config import llm, get_vector_store, args
from ingestion.get_file_chunks import ingest_file_chunks

from langchain_core.tools import tool
from langgraph.checkpoint.memory import MemorySaver
from langgraph.prebuilt import create_react_agent
from langchain_community.retrievers import BM25Retriever

session_id = None
retrieved_docs = {}
to_rrf = []


def rrf_rerank(lists: list, k=60):
    """Rerank: 对多路召回结果进行融合排序"""
    rrf_scores = {}
    for rank_list in lists:
        for rank, item in enumerate(rank_list, start=1):
            if item in rrf_scores:
                rrf_scores[item] += 1 / (k + rank)
            else:
                rrf_scores[item] = 1 / (k + rank)
    sorted_items = sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True)
    result = [{"score": score, "document_id": item, "index": i} for i, (item, score) in enumerate(sorted_items)]
    return result


def _preprocess_data(a_list):
    """把检索到的列表[Document(...)...]整理成rrf_rerank要求的形式，并把检索到的文档存储以便于后面将Document按重排后的顺序排列"""
    global retrieved_docs
    sub_list = []
    for doc in a_list:
        idx = doc.metadata['document_id']
        sub_list.append(idx)
        retrieved_docs[idx] = doc
    return sub_list


async def rewrite_query(query: str):
    """let llm rewrite the query to improve the retrieve performance"""
    prompt = rewrite_prompt.invoke({"query": query})
    result = await llm.ainvoke(prompt.to_messages())
    result = result.split('\n')
    logger.info(f"Rewriting query {result}")
    return result


def hybrid_recall(query: str, search_type: str="documents"):
    """Use hybrid-recall (Dense+Sparse) to retrieve relevant documents """
    # dense recall
    vector_store = args.SESSIONS[session_id]['vector_store']
    dense_recall_docs = vector_store.similarity_search(query, k=args.retrieve_num,
                                                       filter={"type": search_type})  # 取前k个最相似的文档(ANN，似乎默认是HNSW)

    # sparse recall
    bm25 = args.SESSIONS[session_id]['bm25_retriever']
    sparse_recall_docs = bm25.invoke(query)

    # 融合排序
    global to_rrf
    dense = _preprocess_data(dense_recall_docs)
    to_rrf.append(dense)
    logger.info(f"Tool [retrieve_docs]: 密集召回的文档编号：{dense}")
    sparse = _preprocess_data(sparse_recall_docs)
    to_rrf.append(sparse)
    logger.info(f"Tool [retrieve_docs]: 稀疏召回的文档编号：{sparse}")


@tool(response_format='content')
def retrieve_docs(query: str):
    """ retrieve information in passage related to the query """
    logger.info(f"QA Agent is using tool: [retrieve_docs]: ")

    global to_rrf
    global retrieved_docs
    to_rrf = []
    retrieved_docs = {}

    # queries = await rewrite_query(query)
    hybrid_recall(query, "documents")

    rrf_results = rrf_rerank(to_rrf)
    logger.info(f"Tool [retrieve_docs]: 融合排序结果：{rrf_results}")
    retrieved_contents = []
    for data in rrf_results[:args.retrieve_num]:
        retrieved_contents.append(retrieved_docs[data['document_id']].page_content)

    answer = "\n\n".join(retrieved_contents)
    logger.info(f"Tool [retrieve_docs]: The tool completed with {answer[:20]}...")

    return answer


@tool(response_format='content')
def retrieve_long_term_memory(query: str):
    """retrieve the long term memory related to the query """
    logger.info(f"QA Agent is using tool: [retrieve_long_term_memory]: ")
    vector_store = args.SESSIONS[session_id]['vector_store']
    retrieved = vector_store.similarity_search(query, k=2, filter={"type": "long-term-memory"})
    retrieved_contents = "\n\n".join(
        f"the key information about the long term memory:\n\n{content}"
        for content in retrieved
    )
    return retrieved_contents


def build_qa_agent(ID=None, test=True):
    global session_id
    session_id = ID
    if args.for_test:
        memory = MemorySaver()
        agent_executor = create_react_agent(llm, [retrieve_docs, retrieve_long_term_memory], memory)
    else:
        agent_executor = create_react_agent(llm, [retrieve_docs, retrieve_long_term_memory])

    return agent_executor


def main(session_id):
    # app = build_qa_agent(session_id)
    # config = {"configurable": {'thread_id': '0001'}}
    # for event in app.stream(
    #         {"messages": [{"role": "user", "content": 'how to select k in k-means algorithm'}]},
    #         stream_mode="values",
    #         config=config,
    # ):
    #     event["messages"][-1].pretty_print()

    app = create_react_agent(llm, [retrieve_docs, retrieve_long_term_memory])

    while True:
        query = input("Human: ")
        if query == "q":
            break
        result = app.invoke({'messages': [{'role': 'user', 'content': query}]})
        for message in result['messages']:
            message.pretty_print()


def test_tool(bm25, vector_store):
    while True:
        query = input("human: ")
        if query == 'q':
            break

        dense_recall_docs = vector_store.similarity_search(query, k=2, filter={"type": "documents"})  # 取连两个最相似的文档
        sparse_recall_docs = bm25.invoke(query)
        print(f"密集召回：{len(dense_recall_docs)}   稀疏召回：{len(sparse_recall_docs)}")

        retrieved_results = {}
        to_rrf = []
        dense = []
        print(dense_recall_docs)
        print(sparse_recall_docs)
        for doc in dense_recall_docs:
            idx = doc.metadata['document_id']
            dense.append(idx)
            retrieved_results[idx] = doc.page_content
        to_rrf.append(dense)
        print(dense)
        sparse = []
        for doc in sparse_recall_docs:
            idx = doc.metadata['document_id']
            sparse.append(idx)
            retrieved_results[idx] = doc.page_content
        to_rrf.append(sparse)
        print(sparse)
        rrf_docs = rrf_rerank(to_rrf)
        print(f"融合排序后：{rrf_docs}")
        results = []
        for data in rrf_docs:
            results.append(retrieved_results[data['document_id']])


if __name__ == '__main__':
    docs = ingest_file_chunks('../data/example.docx')
    print(f"docs: {docs}")
    vector_store = get_vector_store()
    _ = vector_store.add_documents(docs)
    bm25 = BM25Retriever.from_documents(docs)
    session_id = "test"
    args.SESSIONS[session_id] = {
        "vector_store": vector_store,
        "bm25_retriever": bm25,
        "app_agent": None,
        "docs": docs,
        "history": [],
        "metadatas": {"filename": args.pdf_file_path},
    }
    # test_tool(bm25, vector_store)
    main(session_id)
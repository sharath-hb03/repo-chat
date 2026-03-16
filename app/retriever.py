from groq import Groq
from django.conf import settings
from app.indexer import get_embedding_model, get_chroma_client


def retrieve_relevant_chunks(repo_id, question, top_k=5):
    model = get_embedding_model()
    question_embedding = model.encode([question]).tolist()[0]

    client = get_chroma_client()
    collection_name = f"repo_{repo_id}"
    collection = client.get_collection(collection_name)

    results = collection.query(
        query_embeddings=[question_embedding],
        n_results=top_k,
    )

    chunks = []
    if results and results['documents']:
        for doc, meta in zip(results['documents'][0], results['metadatas'][0]):
            chunks.append({
                'content': doc,
                'file_path': meta.get('file_path', 'unknown'),
            })

    return chunks


def build_prompt(question, chunks, chat_history):
    context_parts = []
    for chunk in chunks:
        context_parts.append(f"File: {chunk['file_path']}\n\n{chunk['content']}")

    context = "\n\n---\n\n".join(context_parts)

    system_prompt = f"""You are a code assistant that answers questions about a specific Git repository.
You have been given relevant code snippets from the repository.
Answer the user's question based ONLY on the provided code snippets.
If the answer is not in the provided code, say so clearly.
When referencing code, always mention the file path.
If the question asks for code, show the relevant snippet in a code block.

Here are the relevant code snippets from the repository:

{context}"""

    messages = [{"role": "system", "content": system_prompt}]

    for msg in chat_history:
        messages.append({"role": msg.role, "content": msg.content})

    messages.append({"role": "user", "content": question})

    return messages


def ask_question(repo_id, question, chat_history):
    chunks = retrieve_relevant_chunks(repo_id, question)

    messages = build_prompt(question, chunks, chat_history)

    client = Groq(api_key=settings.GROQ_API_KEY)

    response = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=messages,
        max_tokens=1024,
        temperature=0.2,
    )

    answer = response.choices[0].message.content
    return answer

import os
import shutil
import git
import chromadb
from sentence_transformers import SentenceTransformer
from django.conf import settings

ALLOWED_EXTENSIONS = {
    '.py', '.js', '.ts', '.jsx', '.tsx', '.java', '.go',
    '.cpp', '.c', '.h', '.hpp', '.cs', '.rb', '.php',
    '.html', '.css', '.scss', '.json', '.md', '.yaml',
    '.yml', '.toml', '.sh', '.sql', '.rs', '.swift', '.kt'
}

SKIP_DIRS = {
    'node_modules', '.git', '__pycache__', 'dist', 'build',
    '.next', 'venv', 'env', '.env', 'vendor', 'target',
    '.idea', '.vscode', 'coverage', '.pytest_cache'
}

CHUNK_SIZE = 500
CHUNK_OVERLAP = 50

embedding_model = None


def get_embedding_model():
    global embedding_model
    if embedding_model is None:
        embedding_model = SentenceTransformer('all-MiniLM-L6-v2')
    return embedding_model


def get_chroma_client():
    client = chromadb.PersistentClient(path=str(settings.CHROMA_DIR))
    return client


def clone_repo(url, repo_id):
    repo_path = settings.REPOS_DIR / str(repo_id)
    if repo_path.exists():
        shutil.rmtree(repo_path)
    git.Repo.clone_from(url, repo_path)
    return repo_path


def get_all_files(repo_path):
    all_files = []
    for root, dirs, files in os.walk(repo_path):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for file in files:
            file_path = os.path.join(root, file)
            _, ext = os.path.splitext(file)
            if ext.lower() in ALLOWED_EXTENSIONS:
                all_files.append(file_path)
    return all_files


def read_file(file_path):
    try:
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            return f.read()
    except Exception:
        return None


def split_into_chunks(text, chunk_size=CHUNK_SIZE, overlap=CHUNK_OVERLAP):
    words = text.split()
    chunks = []
    start = 0
    while start < len(words):
        end = start + chunk_size
        chunk = ' '.join(words[start:end])
        chunks.append(chunk)
        start = end - overlap
        if start >= len(words):
            break
    return chunks


def index_repo(repo_id, url):
    repo_path = clone_repo(url, repo_id)

    all_files = get_all_files(repo_path)

    all_chunks = []
    all_metadatas = []
    all_ids = []

    chunk_counter = 0
    for file_path in all_files:
        content = read_file(file_path)
        if not content or len(content.strip()) == 0:
            continue

        relative_path = os.path.relpath(file_path, repo_path)
        chunks = split_into_chunks(content)

        for i, chunk in enumerate(chunks):
            if len(chunk.strip()) < 20:
                continue
            all_chunks.append(chunk)
            all_metadatas.append({
                'file_path': relative_path,
                'chunk_index': i,
                'repo_id': str(repo_id),
            })
            all_ids.append(f"repo_{repo_id}_chunk_{chunk_counter}")
            chunk_counter += 1

    if not all_chunks:
        raise Exception("No readable code files found in this repository.")

    model = get_embedding_model()
    embeddings = model.encode(all_chunks, show_progress_bar=False).tolist()

    client = get_chroma_client()
    collection_name = f"repo_{repo_id}"

    try:
        client.delete_collection(collection_name)
    except Exception:
        pass

    collection = client.create_collection(collection_name)

    batch_size = 100
    for i in range(0, len(all_chunks), batch_size):
        collection.add(
            documents=all_chunks[i:i+batch_size],
            embeddings=embeddings[i:i+batch_size],
            metadatas=all_metadatas[i:i+batch_size],
            ids=all_ids[i:i+batch_size],
        )

    return chunk_counter

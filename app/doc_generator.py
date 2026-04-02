import os
from groq import Groq
from django.conf import settings
from app.indexer import get_chroma_client, SKIP_DIRS, get_embedding_model


def get_folder_structure(repo_id):
    repo_path = settings.REPOS_DIR / str(repo_id)
    if not repo_path.exists():
        return "Repository files not found on disk."

    lines = []
    for root, dirs, files in os.walk(repo_path):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        level = len(os.path.relpath(root, repo_path).split(os.sep))
        if os.path.relpath(root, repo_path) == '.':
            level = 0
        indent = '    ' * level
        folder_name = os.path.basename(root)
        if level == 0:
            lines.append(f"{repo_path.name}/")
        else:
            lines.append(f"{indent}{folder_name}/")
        sub_indent = '    ' * (level + 1)
        for file in sorted(files):
            lines.append(f"{sub_indent}{file}")

    return '\n'.join(lines[:200])


def get_all_chunks_from_chroma(repo_id):
    client = get_chroma_client()
    collection_name = f"repo_{repo_id}"
    collection = client.get_collection(collection_name)

    total = collection.count()
    results = collection.get(
        limit=min(total, 300),
        include=['documents', 'metadatas'],
    )

    chunks_by_file = {}
    for doc, meta in zip(results['documents'], results['metadatas']):
        file_path = meta.get('file_path', 'unknown')
        if file_path not in chunks_by_file:
            chunks_by_file[file_path] = []
        chunks_by_file[file_path].append(doc)

    return chunks_by_file


def get_relevant_chunks_for_query(repo_id, query, top_k=10):
    model = get_embedding_model()
    query_embedding = model.encode([query]).tolist()[0]

    client = get_chroma_client()
    collection_name = f"repo_{repo_id}"
    collection = client.get_collection(collection_name)

    total = collection.count()
    n_results = min(top_k, total)

    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=n_results,
    )

    chunks = []
    if results and results['documents']:
        for doc, meta in zip(results['documents'][0], results['metadatas'][0]):
            chunks.append({
                'content': doc,
                'file_path': meta.get('file_path', 'unknown'),
            })

    return chunks


def call_groq(prompt):
    client = Groq(api_key=settings.GROQ_API_KEY)
    response = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[{"role": "user", "content": prompt}],
        max_tokens=2000,
        temperature=0.2,
    )
    return response.choices[0].message.content


def generate_level1(repo_id, repo_name):
    folder_structure = get_folder_structure(repo_id)
    chunks_by_file = get_all_chunks_from_chroma(repo_id)
    file_list = list(chunks_by_file.keys())
    file_list_str = '\n'.join(file_list[:100])

    code_sections = []
    for file_path, chunks in list(chunks_by_file.items())[:15]:
        combined = ' '.join(chunks[:2])[:600]
        code_sections.append(f"File: {file_path}\n{combined}")
    code_context = '\n\n'.join(code_sections)

    prompt = f"""You are a software architect writing a high-level design document for a codebase.

Repository: {repo_name}

Folder structure:
{folder_structure}

Files in repository:
{file_list_str}

Code samples:
{code_context}

First, detect what type of project this is based on the files and code. It could be:
- backend (Django, Flask, Express, Spring, etc.)
- frontend (React, Vue, Angular, Next.js, etc.)
- fullstack (both frontend and backend)
- library or other

Then write a high-level design document using the appropriate sections for the project type.

For BACKEND projects use:
# {repo_name} — High Level Design

## Project Type
backend

## Overview
(2-3 sentences about what this system does)

## Modules
(List each major module/app and what it does)

## Models
(List all models/entities — names only, grouped by module)

## Services & Key Functions
(List main service files or key functions)

## APIs & Endpoints
(List the main routes or endpoints)

## Data Flow
(How a typical request flows through the system)

---

For FRONTEND projects use:
# {repo_name} — High Level Design

## Project Type
frontend

## Overview
(2-3 sentences about what this app does)

## Pages & Routes
(List each page/route and what it shows)

## Components
(List the main components grouped by feature/page)

## State Management
(How is state managed? Redux, Context, Zustand, local state?)

## API Integration
(What external APIs or backend endpoints does this frontend call?)

## Data Flow
(How does data flow from user action to UI update?)

---

For FULLSTACK projects include all sections from both above.

Only write what you can actually see in the code. Be concise and technical."""

    return call_groq(prompt)


def generate_level2(repo_id, repo_name, query):
    chunks = get_relevant_chunks_for_query(repo_id, query, top_k=10)

    code_context = '\n\n'.join([
        f"File: {c['file_path']}\n{c['content']}"
        for c in chunks
    ])

    prompt = f"""You are a software architect writing a detailed design document for a specific class or component.

Repository: {repo_name}
Looking for: {query}

Relevant code from the repository:
{code_context}

Based on the code above, identify what "{query}" is — it could be:
- A Django/database Model
- A Python class or service
- A React/Vue/Angular component
- A utility module or helper class

Then write a detailed LLD using the appropriate format:

If it is a BACKEND CLASS or MODEL:
## Class: {query}

### Purpose
(What is this class responsible for?)

### File Location
(Which file is this defined in?)

### Attributes
(List each attribute with type and what it stores)

### Relationships
(Extends, ForeignKeys, OneToOne, ManyToMany relationships)

### Key Methods
(Method names with one-line description each)

### Usage
(Where and how is this used in the codebase?)

---

If it is a FRONTEND COMPONENT:
## Component: {query}

### Purpose
(What does this component render and why?)

### File Location
(Which file is this defined in?)

### Props
(List each prop with type and what it does)

### State
(List internal state variables and what they track)

### Hooks Used
(Which React hooks or custom hooks does this use and why?)

### Child Components
(Which components does it render inside itself?)

### Events & Callbacks
(What user interactions does it handle?)

### Data Flow
(Where does its data come from? What does it pass down?)

---

If you cannot find "{query}" in the provided code, say so clearly and suggest similar names you did find."""

    return call_groq(prompt)
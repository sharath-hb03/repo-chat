from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.core.paginator import Paginator
from django.views.decorators.http import require_POST

from app.models import Repo, ChatMessage
from app.forms import RegisterForm, LoginForm, RepoForm
from app.indexer import index_repo
from app.retriever import ask_question
from app.doc_generator import generate_level1, generate_level2


def landing(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    return render(request, 'app/landing.html')


def register_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    form = RegisterForm()
    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            return redirect('dashboard')

    return render(request, 'app/register.html', {'form': form})


def login_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    form = LoginForm()
    if request.method == 'POST':
        form = LoginForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            return redirect('dashboard')

    return render(request, 'app/login.html', {'form': form})


def logout_view(request):
    logout(request)
    return redirect('landing')


@login_required
def dashboard(request):
    repos = Repo.objects.filter(user=request.user)
    paginator = Paginator(repos, 10)
    page_number = request.GET.get('page', 1)
    page_obj = paginator.get_page(page_number)

    form = RepoForm()
    return render(request, 'app/dashboard.html', {'page_obj': page_obj, 'form': form})


@login_required
def add_repo(request):
    if request.method != 'POST':
        return redirect('dashboard')

    form = RepoForm(request.POST)
    if not form.is_valid():
        repos = Repo.objects.filter(user=request.user)
        paginator = Paginator(repos, 10)
        page_obj = paginator.get_page(1)
        return render(request, 'app/dashboard.html', {'page_obj': page_obj, 'form': form})

    url = form.cleaned_data['url']
    repo_name = url.rstrip('/').split('/')[-1]

    repo = Repo.objects.create(
        user=request.user,
        url=url,
        name=repo_name,
        status=Repo.STATUS_INDEXING,
    )

    try:
        index_repo(repo.id, url)
        repo.status = Repo.STATUS_READY
        repo.save()
    except Exception as e:
        repo.status = Repo.STATUS_FAILED
        repo.error_message = str(e)
        repo.save()
        return redirect('dashboard')

    return redirect('chat', repo_id=repo.id)


@login_required
def delete_repo(request, repo_id):
    repo = get_object_or_404(Repo, id=repo_id, user=request.user)

    try:
        from app.indexer import get_chroma_client
        import shutil
        from django.conf import settings

        client = get_chroma_client()
        try:
            client.delete_collection(f"repo_{repo_id}")
        except Exception:
            pass

        repo_path = settings.REPOS_DIR / str(repo_id)
        if repo_path.exists():
            shutil.rmtree(repo_path)
    except Exception:
        pass

    repo.delete()
    return redirect('dashboard')


@login_required
def chat(request, repo_id):
    repo = get_object_or_404(Repo, id=repo_id, user=request.user)
    messages = ChatMessage.objects.filter(repo=repo)

    all_repos = Repo.objects.filter(user=request.user)
    paginator = Paginator(all_repos, 10)
    page_number = request.GET.get('page', 1)
    page_obj = paginator.get_page(page_number)

    return render(request, 'app/chat.html', {
        'repo': repo,
        'messages': messages,
        'page_obj': page_obj,
    })


@login_required
@require_POST
def send_message(request, repo_id):
    repo = get_object_or_404(Repo, id=repo_id, user=request.user)

    if repo.status != Repo.STATUS_READY:
        return JsonResponse({'error': 'Repository is not ready yet.'}, status=400)

    question = request.POST.get('message', '').strip()
    if not question:
        return JsonResponse({'error': 'Message cannot be empty.'}, status=400)

    ChatMessage.objects.create(repo=repo, role=ChatMessage.ROLE_USER, content=question)

    all_messages = list(ChatMessage.objects.filter(repo=repo).order_by('created_at'))
    chat_history = all_messages[:-1]

    try:
        answer = ask_question(repo.id, question, chat_history)
    except Exception as e:
        answer = f"Sorry, I encountered an error: {str(e)}"

    ChatMessage.objects.create(repo=repo, role=ChatMessage.ROLE_ASSISTANT, content=answer)

    return JsonResponse({'answer': answer})


@login_required
@require_POST
def lld_level1(request, repo_id):
    repo = get_object_or_404(Repo, id=repo_id, user=request.user)

    try:
        content = generate_level1(repo.id, repo.name)
        return JsonResponse({'content': content})
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


@login_required
@require_POST
def lld_level2(request, repo_id):
    repo = get_object_or_404(Repo, id=repo_id, user=request.user)

    query = request.POST.get('query', '').strip()
    if not query:
        return JsonResponse({'error': 'Please enter a class or component name.'}, status=400)

    try:
        content = generate_level2(repo.id, repo.name, query)
        return JsonResponse({'content': content})
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)
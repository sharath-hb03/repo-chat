from django.urls import path
from app import views

urlpatterns = [
    path('', views.landing, name='landing'),
    path('register/', views.register_view, name='register'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('repo/add/', views.add_repo, name='add_repo'),
    path('repo/<int:repo_id>/delete/', views.delete_repo, name='delete_repo'),
    path('chat/<int:repo_id>/', views.chat, name='chat'),
    path('chat/<int:repo_id>/send/', views.send_message, name='send_message'),
    path('chat/<int:repo_id>/lld/level1/', views.lld_level1, name='lld_level1'),
    path('chat/<int:repo_id>/lld/level2/', views.lld_level2, name='lld_level2'),
]